// Windows acceptance check against the actual Tauri executable and WebView2.
import assert from 'node:assert/strict';
import { spawn, spawnSync } from 'node:child_process';
import { copyFileSync, existsSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, renameSync, writeFileSync } from 'node:fs';
import { createServer, isIP } from 'node:net';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { setTimeout as delay } from 'node:timers/promises';
import { verifyAnnotations, verifyReopenedAnnotations } from './annotation-desktop.mjs';

const root = fileURLToPath(new URL('../', import.meta.url));
const executable = join(root, 'cache/tauri-target/debug/hodos.exe');
const interpreter = join(root, 'engine/.venv/Scripts/python.exe');
const projectRestart = process.env.HODOS_NATIVE_PROJECT_RESTART;
const detectorId = process.env.HODOS_NATIVE_DETECTOR ?? 'coco2017-yolo11n-stability-probe';
const detectionDevice = process.env.HODOS_NATIVE_DETECTOR ? 'cuda' : 'cpu';
const maskDevice = process.env.HODOS_NATIVE_CUDA_MASKS === '1' ? 'cuda' : 'cpu';
const semanticId = process.env.HODOS_NATIVE_SEMANTIC ?? 'kitti-segformer-b0-main';
const sceneDetectorId = process.env.HODOS_NATIVE_SCENE_DETECTOR ?? 'coco2017-yolo11n-main';
const expectedOrigin = 'http://tauri.localhost';
assert.equal(process.platform, 'win32', 'This check requires an interactive Windows session.');
assert.ok(existsSync(executable), 'Build the embedded desktop with node scripts/hodos.mjs check.');
const profile = mkdtempSync(join(root, 'cache', 'native-runtime-'));
const reservation = createServer();
await new Promise((resolve) => reservation.listen(0, '127.0.0.1', resolve));
const port = reservation.address().port;
await new Promise((resolve) => reservation.close(resolve));

function powershell(script) {
  const result = spawnSync(
    'powershell.exe',
    ['-NoProfile', '-NonInteractive', '-Command', script],
    { cwd: root, encoding: 'utf8', windowsHide: true, timeout: 10000 },
  );
  assert.equal(result.status, 0, result.stderr || result.error?.message);
  return result.stdout.trim();
}

async function until(check, timeout, description) {
  const end = Date.now() + timeout;
  while (Date.now() < end) {
    const result = await check();
    if (result) return result;
    await delay(200);
  }
  throw new Error(`Timed out waiting for ${description}`);
}

const app = spawn(executable, [], {
  cwd: root,
  env: {
    ...process.env,
    HODOS_ENGINE_PYTHON: interpreter,
    HODOS_WORKSPACE: root,
    WEBVIEW2_USER_DATA_FOLDER: profile,
    WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS:
      `--remote-debugging-address=127.0.0.1 --remote-debugging-port=${port}`,
  },
  stdio: ['ignore', 'ignore', 'inherit'],
  windowsHide: true,
});

const exited = new Promise((resolve, reject) => {
  app.once('error', reject);
  app.once('exit', (code) => resolve(code));
});
void exited.catch(() => {});
let socket;
let enginePort;
const responses = new Map();
const requests = new Map();
const pending = new Map();
const errors = [];
let id = 0;

function message(method, params = {}) {
  const key = ++id;
  return new Promise((resolve, reject) => {
    const timer = setTimeout(() => {
      pending.delete(key);
      reject(new Error(`WebView2 did not answer ${method}`));
    }, 5000);
    pending.set(key, { resolve, reject, timer, method });
    socket.send(JSON.stringify({ id: key, method, params }));
  });
}

async function evaluate(expression) {
  const output = await message('Runtime.evaluate', { expression, returnByValue: true });
  assert.ok(!output.exceptionDetails, 'WebView2 evaluation failed');
  return output.result.value;
}

try {
  const debuggerUrl = await until(async () => {
    try {
      if (app.exitCode !== null) return null;
      const response = await fetch(`http://127.0.0.1:${port}/json/list`, {
        signal: AbortSignal.timeout(1500),
      });
      const targets = await response.json();
      return targets.find((target) => target.type === 'page' &&
        new URL(target.url).origin === expectedOrigin)?.webSocketDebuggerUrl;
    } catch {
      return null;
    }
  }, 25_000, 'the Hodos page in WebView2');

  const debuggerAddress = new URL(debuggerUrl);
  assert.ok(['127.0.0.1', 'localhost'].includes(debuggerAddress.hostname));
  socket = new WebSocket(debuggerUrl);
  await new Promise((resolve, reject) => {
    socket.addEventListener('open', resolve, { once: true });
    socket.addEventListener('error', reject, { once: true });
  });
  socket.addEventListener('message', ({ data }) => {
    const event = JSON.parse(data);
    if (event.id) {
      const entry = pending.get(event.id);
      if (!entry) return;
      clearTimeout(entry.timer);
      pending.delete(event.id);
      if (event.error) entry.reject(new Error(`${entry.method}: ${event.error.message}`));
      else entry.resolve(event.result);
    }
    if (event.method === 'Network.requestWillBeSent') {
      const { request, requestId } = event.params;
      const address = new URL(request.url);
      if (address.hostname === '127.0.0.1' && /^\/v1\/(health|version|capabilities|model-lab)$/.test(address.pathname)) {
        requests.set(requestId, request.method);
      }
    }
    if (event.method === 'Network.responseReceived' && requests.get(event.params.requestId) === 'GET') {
      const response = event.params.response;
      const address = new URL(response.url);
      if (address.hostname === '127.0.0.1' && /^\/v1\/(health|version|capabilities|model-lab)$/.test(address.pathname)) {
        responses.set(address.pathname, response.status);
        enginePort = Number(address.port);
      }
    }
    if (event.method === 'Runtime.exceptionThrown') {
      const details = event.params.exceptionDetails;
      errors.push(details.exception?.description ?? details.text);
    }
  });

  await message('Network.enable');
  await message('Runtime.enable');
  await until(
    () => evaluate("document.querySelectorAll('.details dt').length >= 6"),
    40_000,
    'the rendered application and initial engine capabilities',
  );
  responses.clear();
  await evaluate("document.querySelector('.panel .icon-button').click()");
  await until(() => ['/v1/health', '/v1/version', '/v1/capabilities'].every((path) => responses.get(path) === 200),
    35_000, 'three authenticated engine responses');
  await until(() => evaluate("document.querySelectorAll('.details dt').length >= 6"),
    5000, 'rendered engine capabilities');
  const visible = await evaluate(`({
    origin: location.origin,
    title: document.querySelector('h1').textContent,
    engine: document.querySelector('.status-pill').className,
    capabilityRows: document.querySelectorAll('.details dt').length,
    version: document.querySelector('.details dd')?.textContent,
    width: innerWidth,
    height: innerHeight,
  })`);
  assert.equal(visible.origin, expectedOrigin);
  assert.match(visible.engine, /\bconnected\b/);
  assert.ok(visible.capabilityRows >= 6);
  assert.equal(visible.version, '0.11.0.dev0');
  const shot = await message('Page.captureScreenshot', { format: 'png' });
  writeFileSync(join(profile, 'hodos.png'), Buffer.from(shot.data, 'base64'));

  let projectEvidence;
  if (projectRestart) {
    const expected = JSON.parse(readFileSync(projectRestart, 'utf8'));
    await until(() => evaluate("Boolean(document.querySelector('[data-active-project]'))"), 10_000, 'active project automatically reopened after restart');
    await evaluate("document.querySelector('[data-workspace=project]').click()");
    await until(() => evaluate("Boolean(document.querySelector('[data-project-history] button'))"), 10_000, 'committed analysis history after restart');
    assert.equal(await evaluate("document.querySelector('[data-project-state]').dataset.projectState"), expected.id);
    await evaluate("document.querySelector('[data-project-history] button').click()");
    await until(() => evaluate("Boolean(document.querySelector('[data-analysis-status=completed]') && document.querySelector('[data-analysis-frame]'))"), 10_000, 'restarted saved scene');
    const restartShot = await message('Page.captureScreenshot', { format: 'png' });
    writeFileSync(join(profile, 'project-restart.png'), Buffer.from(restartShot.data, 'base64'));
    if (expected.annotations) {
      await verifyReopenedAnnotations({ evaluate, until, annotation: expected.annotations });
      const reopened = await message('Page.captureScreenshot', { format: 'png' });
      writeFileSync(join(profile, 'annotation-restart.png'), Buffer.from(reopened.data, 'base64'));
    }
    await evaluate("document.querySelector('[data-workspace=project]').click()");
    await evaluate("document.querySelector('[data-project-close]').click()");
    await until(() => evaluate("Boolean(document.querySelector('[data-project-state=closed]'))"), 10_000, 'close verification project after restart');
    projectEvidence = { restart: true, id: expected.id, screenshot: join(profile, 'project-restart.png'),
      annotationRestart: Boolean(expected.annotations) };
  }

  await evaluate("document.querySelector('[data-workspace=models]').click()");
  await until(() => responses.get('/v1/model-lab') === 200, 10_000, 'the authenticated Model Lab request');
  await until(() => evaluate("document.querySelectorAll('.lab-group').length === 3"),
    15000, 'the rendered Model Lab catalog');
  const lab = await evaluate(`({
    records: document.querySelectorAll('.lab-record').length,
    pilot: document.querySelector('.lab-panel').textContent.includes('coco2017-yolo11n-pilot'),
    metrics: document.querySelector('.lab-panel').textContent.includes('mAP50'),
  })`);
  if (existsSync(join(root, 'artifacts/registry/models/coco2017-yolo11n-pilot.json'))) {
    assert.ok(lab.pilot && lab.metrics && lab.records >= 3);
  }
  const labShot = await message('Page.captureScreenshot', { format: 'png' });
  writeFileSync(join(profile, 'model-lab.png'), Buffer.from(labShot.data, 'base64'));

  if (!projectRestart && await evaluate("Boolean(document.querySelector('[data-active-project]'))")) {
    assert.equal(await evaluate("document.querySelector('[data-active-project]').textContent"), 'Native portable research verification');
    await evaluate("document.querySelector('[data-workspace=project]').click()");
    await evaluate("document.querySelector('[data-project-close]').click()");
    await until(() => evaluate("Boolean(document.querySelector('[data-project-state=closed]'))"), 10000, 'close a previous verification project');
  }

  let studio = {};
  const imageFixture = join(root, 'data/public-demo/paris-rain.jpg');
  const videoFixture = join(root, 'data/public-demo/urban-moving.mp4');
  if (!projectRestart && existsSync(imageFixture) && existsSync(videoFixture)) {
    await evaluate("document.querySelector('[data-workspace=studio]').click()");
    await until(() => evaluate("document.querySelector('[data-analysis-model]')?.options.length > 1"),
      10000, 'registered models in the Analysis Studio');
    await evaluate(`(() => {
      const model = document.querySelector('[data-analysis-model]');
      const device = document.querySelector('[data-analysis-device]');
      const requested = [...model.options].find(o => o.value === ${JSON.stringify(detectorId)});
      if (!requested) throw Error('Missing trained engineering checkpoint');
      model.value = requested.value;
      model.dispatchEvent(new Event('change', { bubbles: true }));
      device.value = ${JSON.stringify(detectionDevice)};
      device.dispatchEvent(new Event('change', { bubbles: true }));
    })()`);

    async function choose(path) {
      const document = await message('DOM.getDocument');
      const { nodeId } = await message('DOM.querySelector', {
        nodeId: document.root.nodeId, selector: '.studio-file input[type=file]',
      });
      await message('DOM.setFileInputFiles', { nodeId, files: [path] });
      await until(() => evaluate("document.querySelector('.studio-media img, .studio-media video')?.src.startsWith('blob:')"),
        5000, 'a real local media preview');
    }

    async function start() {
      await evaluate("document.querySelector('.studio-action.primary').click()");
    }

    await choose(imageFixture);
    await evaluate("document.querySelector('.studio-controls input[type=checkbox]').click()");
    await start();
    await until(() => evaluate("document.querySelector('[data-analysis-status=completed]') && document.querySelectorAll('.studio-detections .lab-record').length > 0"),
      60_000, 'completed native image inference with detections');
    const imageBoxes = await evaluate("document.querySelectorAll('.studio-detections .lab-record').length");
    const overlay = await evaluate(`(() => {
      const canvas = document.querySelector('.studio-overlay');
      return canvas.getContext('2d').getImageData(0, 0, canvas.width, canvas.height)
        .data.some((value, index) => index % 4 === 3 && value > 0);
    })()`);
    assert.equal(overlay, true);
    const studioShot = await message('Page.captureScreenshot', { format: 'png' });
    writeFileSync(join(profile, 'analysis-studio.png'), Buffer.from(studioShot.data, 'base64'));

    const downloads = join(profile, 'downloads');
    mkdirSync(downloads);
    await message('Browser.setDownloadBehavior', { behavior: 'allow', downloadPath: downloads })
      .catch(() => message('Page.setDownloadBehavior', { behavior: 'allow', downloadPath: downloads }));
    await evaluate("document.querySelector('.studio-review .icon-button').click()");
    const saved = await until(() => readdirSync(downloads).find((file) => file.endsWith('.json')),
      10000, 'exported analysis JSON');
    const exported = JSON.parse(readFileSync(join(downloads, saved), 'utf8'));
    assert.equal(exported.schema_version, 1);
    assert.equal(exported.model.id, detectorId);
    assert.equal(exported.runtime.device, detectionDevice);
    await select('[data-analysis-device]', 'cpu');
    assert.equal(exported.frames[0].detections.length, imageBoxes);

    await choose(videoFixture);
    await until(() => evaluate("Boolean(document.querySelector('.studio-media video'))"),
      5000, 'switching the preview to a different media file');
    const hasOverlay = () => evaluate(`(() => {
      const canvas = document.querySelector('.studio-overlay');
      return canvas.getContext('2d').getImageData(0, 0, canvas.width, canvas.height)
        .data.some((value, index) => index % 4 === 3 && value > 0);
    })()`);
    assert.equal(await hasOverlay(), false);
    await choose(imageFixture);
    await until(hasOverlay, 10_000, 'artifact overlay restored after checking the media SHA-256');
    await choose(videoFixture);
    await start();
    await until(() => evaluate("Boolean(document.querySelector('[data-analysis-status=completed]') && document.querySelector('.studio-review select option:nth-child(3)'))"),
      60_000, 'completed native video inference across multiple frames');
    const videoFrames = await evaluate("document.querySelectorAll('.studio-review select option').length");

    await evaluate(`(() => {
      const input = document.querySelector('[data-analysis-sample]');
      Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set.call(input, '20');
      input.dispatchEvent(new Event('input', { bubbles: true }));
    })()`);
    await start();
    await until(() => evaluate("Boolean(document.querySelector('[data-analysis-status=running]'))"),
      15000, 'the second real video analysis running');
    await evaluate("document.querySelector('.studio-action:not(.primary)').click()");
    await until(() => evaluate("Boolean(document.querySelector('[data-analysis-status=cancelled]'))"),
      15000, 'video cancellation in the Studio');
    studio = { detectorId, detectionDevice, imageBoxes, overlay, exported: true, relinkVerified: true, videoFrames, cancellation: true,
      screenshot: join(profile, 'analysis-studio.png') };

    async function select(selector, value) {
      await evaluate(`(() => {
        const field = document.querySelector(${JSON.stringify(selector)});
        field.value = ${JSON.stringify(value)};
        field.dispatchEvent(new Event('change', { bubbles: true }));
      })()`);
    }

    async function number(selector, value) {
      await evaluate(`(() => {
        const input = document.querySelector(${JSON.stringify(selector)});
        Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set.call(input, ${JSON.stringify(value)});
        input.dispatchEvent(new Event('input', { bubbles: true }));
      })()`);
    }

    async function configure(task, model) {
      await select('[data-analysis-task]', task);
      await until(() => evaluate(`[...document.querySelector('[data-analysis-model]').options]
        .some(item => item.value === ${JSON.stringify(model)})`), 5000, `model ${model}`);
      await select('[data-analysis-model]', model);
      await evaluate("document.querySelector('.studio-controls > .studio-check input').click()");
    }

    async function draw(kind, points) {
      await evaluate(`document.querySelector('[data-geometry-add=${kind}]').click()`);
      await until(() => evaluate("Boolean(document.querySelector('.studio-geometry-capture'))"),
        5000, 'interactive geometry surface');
      for (const [x, y] of points) {
        await evaluate(`(() => {
          const canvas = document.querySelector('.studio-geometry-capture');
          const rect = canvas.getBoundingClientRect();
          canvas.dispatchEvent(new MouseEvent('click', {
            bubbles: true, clientX: rect.left + rect.width * ${x}, clientY: rect.top + rect.height * ${y},
          }));
        })()`);
      }
      await evaluate("document.querySelector('[data-geometry-save]').click()");
    }

    const streetClip = join(root, 'data/public-demo/shibuya-stationary.mp4');
    if (existsSync(streetClip) && existsSync(join(root, 'artifacts/registry/models/coco2017-yolo11n-seg-main.json'))
      && existsSync(join(root, 'artifacts/registry/models/kitti-segformer-b0-main.json'))) {
      await choose(streetClip);
      await configure('track_instance', 'coco2017-yolo11n-seg-main');
      await select('[data-analysis-device]', maskDevice);
      await select('[data-analysis-camera]', 'stationary');
      await number('[data-analysis-sample]', '5');
      await number('[data-analysis-confidence]', '0.15');
      await draw('line', [[0.05, 0.925], [0.98, 0.925]]);
      await draw('region', [[0.25, 0.86], [0.40, 0.86], [0.40, 0.925], [0.25, 0.925]]);
      assert.equal(await evaluate("document.querySelectorAll('.studio-geometry-item').length"), 2);
      await start();
      await until(() => evaluate("Boolean(document.querySelector('[data-analysis-status=completed]') && document.querySelector('[data-tracking-result] select option:nth-child(2)'))"),
        120_000, 'ByteTrack objects from trained instance inference in a real video');
      const rows = await evaluate("document.querySelectorAll('[data-tracking-result] select option').length - 1");
      assert.ok(rows > 0);
      assert.equal(await hasOverlay(), true);
      const beforeTrackExport = new Set(readdirSync(downloads));
      await evaluate("document.querySelector('.studio-review .icon-button').click()");
      const trackingFile = await until(
        () => readdirSync(downloads).find((file) => file.endsWith('.json') && !beforeTrackExport.has(file)),
        10000, 'exported native tracking and region evidence',
      );
      const trackingExport = JSON.parse(readFileSync(join(downloads, trackingFile), 'utf8'));
      assert.equal(trackingExport.runtime.device, maskDevice);
      const nativeTrackingEvents = Object.fromEntries(
        ['crossing', 'entry', 'exit'].map((kind) => [kind,
          trackingExport.tracking.events.filter((event) => event.kind === kind).length]),
      );
      assert.ok(Object.values(nativeTrackingEvents).every((count) => count > 0));
      const longest = [...trackingExport.tracking.tracks].sort((a, b) => b.trajectory.length - a.trajectory.length)[0];
      assert.ok(longest.trajectory.some((point) => point.continuous));
      await select('[data-tracking-result] select', String(longest.id));
      await select('[data-analysis-frame]', String(longest.trajectory.at(-1).frame_index));
      assert.equal(await hasOverlay(), true);
      const trackingShot = await message('Page.captureScreenshot', { format: 'png' });
      writeFileSync(join(profile, 'tracking-instance.png'), Buffer.from(trackingShot.data, 'base64'));

      await choose(imageFixture);
      await configure('instance', 'coco2017-yolo11n-seg-main');
      await select('[data-analysis-device]', maskDevice);
      const maskStarted = performance.now();
      await start();
      await until(() => evaluate("Boolean(document.querySelector('[data-analysis-status=completed]') && document.querySelector('.studio-detections .lab-record'))"),
        60_000, 'trained native image instance masks');
      const maskSeconds = (performance.now() - maskStarted) / 1000;
      await evaluate("document.querySelector('.studio-layer-controls input[type=checkbox]').click()");
      assert.equal(await hasOverlay(), true, 'Instance mask remains visible with boxes disabled');
      const instanceShot = await message('Page.captureScreenshot', { format: 'png' });
      writeFileSync(join(profile, 'instance.png'), Buffer.from(instanceShot.data, 'base64'));

      const beforeMaskExport = new Set(readdirSync(downloads));
      await evaluate("document.querySelector('.studio-review .icon-button').click()");
      const instanceFile = await until(
        () => readdirSync(downloads).find((file) => file.endsWith('.json') && !beforeMaskExport.has(file)),
        10000, 'exported instance raster analysis',
      );
      const instance = JSON.parse(readFileSync(join(downloads, instanceFile), 'utf8'));
      assert.equal(instance.runtime.device, maskDevice);
      assert.equal(instance.model.id, 'coco2017-yolo11n-seg-main');
      const masks = instance.frames[0].detections.map((item) => item.mask_raster).filter(Boolean);
      assert.ok(masks.length > 0);
      assert.ok(masks.every((mask) => mask.encoding === 'row-rle-v1'
        && mask.counts.reduce((sum, run) => sum + run, 0) === mask.width * mask.height));
      const rasterAlignment = await evaluate(`(() => {
        const canvas = document.querySelector('.studio-overlay');
        const { width, height } = canvas;
        const pixels = canvas.getContext('2d').getImageData(0, 0, width, height).data;
        const expected = new Uint16Array(width * height);
        const nearBoundary = new Uint8Array(width * height);
        for (const { width: w, height: h, counts } of ${JSON.stringify(masks)}) {
          const dx = width / w, dy = height / h;
          let start = 0;
          for (let run = 0; run < counts.length; run += 1) {
            const end = start + counts[run];
            if (run % 2 === 1) {
              while (start < end) {
                const col = start % w, row = Math.floor(start / w);
                const length = Math.min(end - start, w - col);
                for (let y = Math.floor(row * dy); y < Math.ceil((row + 1) * dy); y += 1) {
                  for (let x = Math.floor(col * dx); x < Math.ceil((col + length) * dx); x += 1) {
                    if (x < width && y < height) {
                      const at = y * width + x;
                      if (x >= col * dx && x + 1 <= (col + length) * dx
                        && y >= row * dy && y + 1 <= (row + 1) * dy) expected[at] += 1;
                      else nearBoundary[at] = 1;
                    }
                  }
                }
                start += length;
              }
            }
            start = end;
          }
        }
        let interior = 0, overlap = 0, missing = 0, outside = 0;
        for (let i = 0; i < expected.length; i += 1) {
          const alpha = pixels[i * 4 + 3];
          if (expected[i]) {
            interior += 1;
            if (expected[i] >= 2) overlap += 1;
            if (!alpha) missing += 1;
          } else if (!nearBoundary[i] && alpha > 10) outside += 1;
        }
        return { interior, overlap, missing, outside };
      })()`);
      assert.ok(rasterAlignment.interior > 0);
      assert.ok(rasterAlignment.missing / rasterAlignment.interior < 0.01);
      assert.ok(rasterAlignment.outside / rasterAlignment.interior < 0.01);
      await configure('semantic', semanticId);
      await select('[data-analysis-device]', maskDevice);
      const semanticStarted = performance.now();
      await start();
      await until(() => evaluate("Boolean(document.querySelector('[data-analysis-status=completed]') && document.querySelector('.studio-semantic-overlay')?.naturalWidth > 0)"),
        60_000, 'native semantic mask from trained SegFormer');
      const semanticSeconds = (performance.now() - semanticStarted) / 1000;
      const semanticAlignment = await evaluate(`(() => {
        const source = document.querySelector('.studio-media img:not(.studio-semantic-overlay)').getBoundingClientRect();
        const overlay = document.querySelector('.studio-semantic-overlay').getBoundingClientRect();
        return ['left', 'top', 'width', 'height'].every(key => Math.abs(source[key] - overlay[key]) < 2);
      })()`);
      assert.equal(semanticAlignment, true);
      const beforeSemanticExport = new Set(readdirSync(downloads));
      await evaluate("document.querySelector('.studio-review .icon-button').click()");
      const semanticFile = await until(
        () => readdirSync(downloads).find((file) => file.endsWith('.json') && !beforeSemanticExport.has(file)),
        10000, 'exported semantic analysis',
      );
      const semanticExport = JSON.parse(readFileSync(join(downloads, semanticFile), 'utf8'));
      assert.equal(semanticExport.runtime.device, maskDevice);
      assert.equal(semanticExport.model.id, semanticId);
      assert.equal(semanticExport.frames[0].semantic.encoding, 'indexed-png-base64');
      assert.ok(semanticExport.frames[0].semantic.observed_canonical_ids.length > 0);
      const semanticShot = await message('Page.captureScreenshot', { format: 'png' });
      writeFileSync(join(profile, 'semantic.png'), Buffer.from(semanticShot.data, 'base64'));
      studio = { ...studio, trackedIdentities: rows, geometry: 2, instanceMasks: true,
        maskDevice, masks: masks.length, rasterAlignment, maskSeconds, instanceFile,
        semanticMasks: true, semanticId, semanticFile, semanticSeconds, semanticAlignment,
        phaseEOutput: profile };

      await configure('scene', 'coco2017-yolo11n-seg-main');
      await select('[data-analysis-device]', maskDevice);
      await select('[data-scene-detector]', sceneDetectorId);
      await evaluate("document.querySelector('.studio-controls > .studio-check input').click()");
      await start();
      await until(() => evaluate("Boolean(document.querySelector('[data-analysis-status=completed]') && document.querySelector('[data-scene-mask=current]') && document.querySelector('.studio-semantic-overlay')?.naturalWidth > 0)"),
        60000, 'native synchronized still-image scene fusion');
      assert.equal(await hasOverlay(), true);
      const selectable = await evaluate("document.querySelector('[data-scene-observation] option:nth-child(2)')?.value");
      assert.ok(selectable);
      await select('[data-scene-observation]', selectable);
      await until(() => evaluate("Boolean(document.querySelector('[data-scene-observation-detail]'))"),
        5000, 'selected scene relationship');
      const sceneShot = await message('Page.captureScreenshot', { format: 'png' });
      writeFileSync(join(profile, 'scene.png'), Buffer.from(sceneShot.data, 'base64'));
      const beforeSceneExport = new Set(readdirSync(downloads));
      await evaluate("document.querySelector('.studio-review .icon-button').click()");
      const sceneFile = await until(
        () => readdirSync(downloads).find((file) => file.endsWith('.json') && !beforeSceneExport.has(file)),
        10000, 'version 3 scene export',
      );
      const sceneExport = JSON.parse(readFileSync(join(downloads, sceneFile), 'utf8'));
      assert.equal(sceneExport.schema_version, 3);
      assert.equal(sceneExport.runtime.device, maskDevice);
      assert.ok(sceneExport.frames[0].detections.some((item) => item.mask_raster));
      assert.equal(Object.keys(sceneExport.scene.models).length, 3);
      assert.equal(sceneExport.frames[0].scene.semantic.origin.source_sha256, sceneExport.source.sha256);
      assert.ok(sceneExport.frames[0].scene.objects.some((object) => object.association === 'matched'));

      await choose(streetClip);
      await select('[data-analysis-camera]', 'stationary');
      await number('[data-analysis-sample]', '5');
      await draw('region', [[0.08, 0.76], [0.92, 0.76], [0.92, 0.998], [0.08, 0.998]]);
      await draw('line', [[0.5, 0.7], [0.5, 0.998]]);
      await start();
      await until(() => evaluate("Boolean(document.querySelector('[data-analysis-status=running]'))"),
        15000, 'native scene job in progress');
      await until(() => evaluate("Boolean(document.querySelector('[data-analysis-status=completed]') && document.querySelector('[data-scene-event]') && document.querySelector('[data-analysis-frame]'))"),
        120000, 'native video tracking, semantic fusion and temporal observations');
      await evaluate(`(() => {
        const video = document.querySelector('.studio-media video');
        video.pause();
        video.currentTime = 0.1;
      })()`);
      await until(() => evaluate("!document.querySelector('.studio-semantic-overlay')"),
        5000, 'scene overlay hidden between sampled source frames');
      const second = await evaluate("document.querySelector('[data-analysis-frame] option:nth-child(2)').value");
      await select('[data-analysis-frame]', second);
      await until(() => evaluate("Boolean(document.querySelector('[data-scene-mask=aged]') && document.querySelector('.studio-semantic-overlay')?.naturalWidth > 0)"),
        5000, 'explicit aged mask aligned at sampled video timestamp');
      const aligned = await evaluate(`(() => {
        const video = document.querySelector('.studio-media video').getBoundingClientRect();
        const mask = document.querySelector('.studio-semantic-overlay').getBoundingClientRect();
        return ['left', 'top', 'width', 'height'].every(key => Math.abs(video[key] - mask[key]) < 2);
      })()`);
      assert.equal(aligned, true);
      const existingFiles = new Set(readdirSync(downloads));
      await evaluate("document.querySelector('.studio-review .icon-button').click()");
      const fixedFile = await until(
        () => readdirSync(downloads).find((file) => file.endsWith('.json') && !existingFiles.has(file)),
        10000, 'fixed scene export',
      );
      const fixedScene = JSON.parse(readFileSync(join(downloads, fixedFile), 'utf8'));
      assert.equal(fixedScene.scene.models.detector.id, sceneDetectorId);
      assert.equal(fixedScene.tracking.algorithm, 'ByteTrack');
      assert.ok(fixedScene.tracking.tracks.some((track) =>
        track.trajectory.some((point) => point.continuous)));
      assert.ok(fixedScene.configuration.tracking.lines.length > 0);
      assert.ok(fixedScene.configuration.tracking.regions.length > 0);
      await choose(videoFixture);
      await select('[data-analysis-camera]', 'mobile');
      await number('[data-analysis-sample]', '20');
      await start();
      await until(() => evaluate("Boolean(document.querySelector('[data-analysis-status=running]'))"),
        15000, 'mobile scene job ready to cancel');
      await evaluate("document.querySelector('[data-analysis-cancel]').click()");
      await until(() => evaluate("Boolean(document.querySelector('[data-analysis-status=cancelled]'))"),
        20000, 'scene cancellation in the native Studio');
      await evaluate("document.querySelector('[data-workspace=analytics]').click()");
      await until(() => evaluate(`Boolean(Array.from(document.querySelectorAll('[data-analytics-job] option')).find(e => e.value === ${JSON.stringify(fixedScene.id)}))`),
        10000, 'saved fixed scene listed in Analytics');
      await select('[data-analytics-job]', fixedScene.id);
      await until(() => evaluate("Boolean(document.querySelector('[data-analytics-timeline]') && document.querySelector('[data-analytics-heatmap] line'))"),
        20000, 'native analytics timeline and heatmap');
      const direction = await evaluate("Array.from(document.querySelectorAll('[data-analytics-indicator] option')).find(e => e.value.startsWith('directional.'))?.value");
      assert.ok(direction);
      await select('[data-analytics-indicator]', direction);
      assert.ok(await evaluate("Boolean(document.querySelector('[data-analytics-detail]'))"));
      for (const format of ['json', 'csv']) {
        await evaluate(`document.querySelector('[data-analytics-export=${format}]').click()`);
        const name = `hodos-analytics-${fixedScene.id}.${format}`;
        const file = await until(() => readdirSync(downloads).find((item) => item === name), 15000, 'native analytics export');
        const data = readFileSync(join(downloads, file), 'utf8');
        if (format === 'json') {
          const analytics = JSON.parse(data);
          assert.equal(analytics.source_analysis_id, fixedScene.id);
          assert.ok(analytics.indicators.some((row) => row.id === direction && row.eligible_seconds > 0));
        } else {
          assert.match(data, /eligible_seconds/);
          assert.ok(data.includes(direction));
        }
      }
      const analyticsShot = await message('Page.captureScreenshot', { format: 'png' });
      writeFileSync(join(profile, 'analytics.png'), Buffer.from(analyticsShot.data, 'base64'));
      await evaluate("document.querySelector('[data-workspace=risk]').click()");
      await until(() => evaluate(`Boolean(Array.from(document.querySelectorAll('[data-risk-job] option')).find(e => e.value === ${JSON.stringify(fixedScene.id)}))`), 10000, 'saved scene available to assessment');
      await select('[data-risk-job]', fixedScene.id);
      await evaluate("document.querySelector('[data-risk-run]').click()");
      await until(() => evaluate("Boolean(document.querySelector('[data-risk-summary]') && document.querySelector('[data-risk-quality]'))"), 15000, 'native baseline priority and quality');
      await evaluate("document.querySelector('[data-risk-weight=T]').closest('details').open = true");
      await number('[data-risk-weight=T]', '30');
      await number('[data-risk-weight=I]', '25');
      await evaluate("document.querySelector('[data-risk-run]').click()");
      await until(() => evaluate("Boolean(document.querySelector('[data-risk-status=ready]') && document.querySelector('[data-risk-summary]'))"), 15000, 'native revised assessment');
      await select('[data-risk-indicator]', 'curb');
      assert.ok(await evaluate("Boolean(document.querySelector('[data-risk-detail]'))"));
      await evaluate("document.querySelector('[data-risk-sensitivity] button:last-of-type').click()");
      assert.ok(await evaluate("Boolean(document.querySelector('[data-risk-scenario=missing_high]'))"));
      for (const format of ['json', 'csv']) {
        await evaluate(`document.querySelector('[data-risk-export=${format}]').click()`);
        const name = `hodos-assessment-${fixedScene.id}.${format}`;
        const file = await until(() => readdirSync(downloads).find((item) => item === name), 15000, 'native risk export');
        const data = readFileSync(join(downloads, file), 'utf8');
        if (format === 'json') {
          const assessment = JSON.parse(data);
          assert.equal(assessment.source_analysis_id, fixedScene.id);
          assert.equal(assessment.configuration.dimension_weights.T, 0.30);
          assert.equal(assessment.srri.value, null);
          assert.equal(assessment.sensitivity.length, 6);
        } else {
          assert.match(data, /aggregate,SRRI/);
          assert.match(data, /aggregate,DQI/);
        }
      }
      await evaluate("document.querySelector('[data-risk-summary]').scrollIntoView({block:'start'})");
      const riskShot = await message('Page.captureScreenshot', { format: 'png' });
      writeFileSync(join(profile, 'risk.png'), Buffer.from(riskShot.data, 'base64'));
      const geographicEvidence = join(root, 'artifacts/geography/verification/jinju-summary.json');
      let spatial = {};
      if (existsSync(geographicEvidence)) {
        const geography = JSON.parse(readFileSync(geographicEvidence, 'utf8'));
        const roads = JSON.parse(readFileSync(join(root, 'artifacts/geography/verification/jinju-roads.geojson'), 'utf8'));
        const road = roads.features.filter((item) => item.geometry.type === 'LineString')
          .sort((a, b) => b.properties.length_m - a.properties.length_m)[0];
        const [p, q] = road.geometry.coordinates;
        const anchor = [(p[0] + q[0]) / 2, (p[1] + q[1]) / 2];
        await evaluate("document.querySelector('[data-workspace=map]').click()");
        await until(() => evaluate(`Boolean(Array.from(document.querySelectorAll('[data-geo-site] option')).find(e => e.value === ${JSON.stringify(geography.site_id)}))`), 20000, 'persisted school listed');
        await select('[data-geo-site]', geography.site_id);
        await until(() => evaluate("Boolean(document.querySelector('[data-geo-summary]') && document.querySelector('[data-geo-segment]'))"), 15000, 'cached study area and road segments');
        await until(() => evaluate("Boolean(document.querySelector('[data-geo-map=maplibre] canvas') || document.querySelector('.geo-svg-map polyline'))"), 25000, 'native vector map renderer');
        const mapRenderer = await evaluate("document.querySelector('[data-geo-map]').dataset.geoMap");
        await evaluate("document.querySelector('[data-geo-acquire]').click()");
        await until(() => evaluate("Boolean(document.querySelector('[data-geo-notice=cached]'))"), 15000, 'road acquisition reuses cache');
        await select('[data-geo-layer]', 'metadata');
        await select('[data-geo-segment]', road.id);
        await until(() => evaluate("Boolean(document.querySelector('[data-geo-inspect]'))"), 10000, 'geographic segment inspection');
        await evaluate("document.querySelector('[data-geo-observation]').open = true");
        await select('[data-geo-analysis]', fixedScene.id);
        await select('[data-geo-method]', 'illustrative');
        await number('[data-geo-observation-point=lon]', String(anchor[0]));
        await number('[data-geo-observation-point=lat]', String(anchor[1]));
        await number('[data-geo-observation-source]', 'Illustrative UI fixture. No Jinju field media.');
        await evaluate("document.querySelector('[data-geo-link]').click()");
        await until(() => evaluate("Boolean(document.querySelector('[data-geo-notice=observation_saved]'))"), 20000, 'explicit illustrative association');
        for (const [format, extension] of [['area', 'geojson'], ['roads', 'geojson'], ['assessments', 'geojson'], ['project', 'json'], ['csv', 'csv']]) {
          await evaluate(`document.querySelector('[data-geo-export=${format}]').click()`);
          const name = `hodos-${geography.site_id}-${format}.${extension}`;
          const file = await until(() => readdirSync(downloads).find((item) => item === name), 15000, 'native geographic export');
          const data = readFileSync(join(downloads, file), 'utf8');
          if (extension === 'geojson') {
            const result = JSON.parse(data);
            assert.equal(result.type, 'FeatureCollection');
            assert.ok(result.features.length > 0);
            if (format === 'assessments') {
              assert.ok(result.features.some((item) => item.properties.method === 'illustrative'));
              assert.ok(result.features.find((item) => item.id === road.id).properties.srri === null);
            }
          } else if (format === 'project') {
            assert.equal(JSON.parse(data).site.id, geography.site_id);
          } else {
            assert.match(data, /srri_lower,srri_upper/);
            assert.match(data, /unobserved/);
          }
        }
        await evaluate("document.querySelector('.geo-map-panel').scrollIntoView({block:'start'})");
        const mapShot = await message('Page.captureScreenshot', { format: 'png' });
        writeFileSync(join(profile, 'geography.png'), Buffer.from(mapShot.data, 'base64'));
        await evaluate("document.querySelector('[data-geo-create]').open = true");
        await number('[data-geo-field=label]', 'Native coordinate confirmation check');
        await number('[data-geo-field=lon]', String(geography.location[0]));
        await number('[data-geo-field=lat]', String(geography.location[1]));
        await number('[data-geo-field=source]', 'Native synthetic study-site registration check');
        await evaluate("document.querySelector('[data-geo-confirm]').click()");
        await evaluate("document.querySelector('[data-geo-save]').click()");
        await until(() => evaluate("Boolean(document.querySelector('[data-geo-notice=site_saved]'))"), 10000, 'native coordinate confirmation creates site');
        spatial = { mapVerified: true, mapRenderer, mapSite: geography.site_id, mapSegment: road.id };

        async function workspace(name) {
          await evaluate(`document.querySelector('[data-workspace=${name}]').click()`);
        }
        async function click(selector) {
          await until(() => evaluate(`Boolean(document.querySelector(${JSON.stringify(selector)}) && !document.querySelector(${JSON.stringify(selector)}).disabled)`), 10000, selector);
          await evaluate(`document.querySelector(${JSON.stringify(selector)}).click()`);
        }
        const waitElement = (selector, label) => until(() => evaluate(`Boolean(document.querySelector(${JSON.stringify(selector)}))`), 20000, label);
        async function screenshot(name) {
          const capture = await message('Page.captureScreenshot', { format: 'png' });
          writeFileSync(join(profile, name), Buffer.from(capture.data, 'base64'));
        }
        await workspace('project');
        await waitElement('[data-project-state=closed]', 'no unrelated active project');
        await number('[data-project-name]', 'Native portable research verification');
        await click('[data-project-save]');
        await waitElement('[data-active-project]', 'native project creation');
        let projectPath = await evaluate("document.querySelector('[data-project-path]').textContent.split(' · ')[0]");
        const projectId = await evaluate("document.querySelector('[data-project-state]').dataset.projectState");
        await waitElement(`[data-project-adopt-site="${geography.site_id}"]`, 'cached geography adoption choice');
        await evaluate("document.querySelector('[data-project-adopt-site]').closest('details').open = true");
        await click(`[data-project-adopt-site="${geography.site_id}"]`);
        await waitElement('[data-project-message=projectUpdated]', 'project geography reused');
        const original = join(profile, 'licensed-stationary.mp4');
        const replacement = join(profile, 'relocated-stationary.mp4');
        copyFileSync(streetClip, original);
        await workspace('media');
        await number('[data-project-media-path]', original);
        await number('[data-project-media-source]', 'Emran Kassim. CC BY 2.0. 14 s excerpt. https://commons.wikimedia.org/wiki/File:Shibuya_Crossing.ogv');
        await click('[data-project-media-import]');
        await waitElement('[data-project-media-state=verified]', 'licensed public clip linked to project');
        await screenshot('project-media.png');
        await workspace('project');
        await waitElement(`[data-project-adopt-analysis="${fixedScene.id}"]`, 'saved trained scene available for adoption');
        await evaluate("document.querySelector('[data-project-adopt-analysis]').closest('details').open = true");
        await click(`[data-project-adopt-analysis="${fixedScene.id}"]`);
        await waitElement('[data-project-history] button', 'project history includes adopted trained analysis');
        await screenshot('project-history.png');
        await workspace('analytics');
        await waitElement(`[data-analytics-job] option[value="${fixedScene.id}"]`, 'project analytics job is scoped');
        await select('[data-analytics-job]', fixedScene.id);
        await waitElement('[data-analytics-timeline]', 'project analytics computed from saved scene');
        await workspace('risk');
        await waitElement(`[data-risk-job] option[value="${fixedScene.id}"]`, 'project Risk job is scoped');
        await select('[data-risk-job]', fixedScene.id);
        await click('[data-risk-run]');
        await waitElement('[data-risk-summary]', 'project SRRI and independent DQI inspection');
        await workspace('map');
        await waitElement(`[data-geo-segment] option[value="${road.id}"]`, 'project spatial map with cached segments');
        await select('[data-geo-segment]', road.id);
        await evaluate("document.querySelector('[data-geo-observation]').open = true");
        await waitElement(`[data-geo-analysis] option[value="${fixedScene.id}"]`, 'project saved scene available to link');
        await select('[data-geo-analysis]', fixedScene.id);
        await select('[data-geo-method]', 'illustrative');
        await number('[data-geo-observation-point=lon]', String(anchor[0]));
        await number('[data-geo-observation-point=lat]', String(anchor[1]));
        await number('[data-geo-observation-source]', 'Licensed public Shibuya demonstration. Illustrative association only.');
        await click('[data-geo-link]');
        await waitElement('[data-geo-notice=observation_saved]', 'project illustrative association');
        await workspace('recommendations');
        await waitElement(`[data-rec-segment] option[value="${road.id}"]`, 'project recommendation road list');
        await select('[data-rec-segment]', road.id);
        await click('[data-rec-generate]');
        await waitElement('[data-rec-rule=collect_observations]', 'unobserved segment recommendation');
        await screenshot('project-recommendations.png');
        await workspace('project');
        for (const format of ['json', 'csv', 'md']) {
          await click(`[data-project-report=${format}]`);
          await until(() => existsSync(join(downloads, `hodos-research.${format}`)), 15000, 'native project research download');
        }
        const report = JSON.parse(readFileSync(join(downloads, 'hodos-research.json'), 'utf8'));
        assert.equal(report.project.id, projectId);
        assert.ok(report.analytics.some((item) => item.source_analysis_id === fixedScene.id));
        assert.ok(report.assessments.some((item) => item.source_analysis_id === fixedScene.id));
        assert.equal(report.sites[0].observations[0].method, 'illustrative');
        assert.equal(report.sites[0].segment_assessments.find((item) => item.segment_id === road.id).srri, null);
        assert.equal(report.recommendations[0].rule, 'collect_observations');
        await click('[data-project-save]');
        await waitElement('[data-project-message=projectUpdated]', 'native save');
        await click('[data-project-close]');
        await waitElement('[data-project-state=closed]', 'native close');
        const moved = `${projectPath}-relocated`;
        renameSync(projectPath, moved);
        projectPath = moved;
        await number('[data-project-open-path]', join(moved, 'project.hodos'));
        await click('[data-project-open]');
        await waitElement(`[data-project-state="${projectId}"]`, 'project reopened from relocated manifest');
        renameSync(original, replacement);
        await workspace('media');
        await waitElement('[data-project-media-state=missing]', 'missing media reported after relocation');
        await number('[data-project-relink-path]', replacement);
        await click('[data-project-media-relink]');
        await waitElement('[data-project-media-state=verified]', 'relocated media hash validated in UI');
        let annotations;
        const pressKey = async (key, shift = false) => {
          const codes = { ' ': 32, ArrowLeft: 37, ArrowUp: 38, ArrowRight: 39, ArrowDown: 40, '2': 50, Escape: 27, Tab: 9 };
          const code = key === ' ' ? 'Space' : key === '2' ? 'Digit2' : key;
          for (const type of ['keyDown', 'keyUp']) {
            await message('Input.dispatchKeyEvent', {
              type, key, code, windowsVirtualKeyCode: codes[key], modifiers: shift ? 8 : 0,
            });
          }
        };
        if (process.env.HODOS_NATIVE_ANNOTATIONS === '1') {
          await workspace('models');
          annotations = await verifyAnnotations({ evaluate, until, select, number, downloads, screenshot, pressKey });
        }
        await workspace('project');
        await click('[data-project-backup]');
        await waitElement('[data-project-message=projectBackupSaved]', 'backup created in native application');
        const backupName = readdirSync(join(projectPath, 'backups')).find((file) => file.endsWith('.hodos.zip'));
        assert.ok(backupName);
        await click('[data-project-archive]');
        await waitElement('[data-project-message=projectArchiveSaved]', 'portable native archive ready');
        const archive = join(downloads, 'hodos-portable.hodos.zip');
        await until(() => existsSync(archive), 15000, 'portable native download');
        for (const [file, mediaState] of [[archive, 'missing'], [join(projectPath, 'backups', backupName), 'verified']]) {
          await click('[data-project-close]');
          await waitElement('[data-project-state=closed]', 'close before restoration');
          await number('[data-project-archive-path]', file);
          await click('[data-project-import]');
          await waitElement(`[data-project-state="${projectId}"]`, 'portable or backup restore in a new directory');
          await waitElement('[data-project-history] button', 'restoration includes trained scene');
          await workspace('media');
          await waitElement(`[data-project-media-state=${mediaState}]`, 'restored media state');
          await workspace('project');
        }
        projectEvidence = {
          id: projectId, analysisId: fixedScene.id, mapSite: geography.site_id, mapSegment: road.id,
          recommendation: report.recommendations[0].rule, researchId: report.configuration_id,
          runtimePath: profile, relocation: true, relink: true, portable: true, backup: true, annotations,
        };
        writeFileSync(join(profile, 'project-restart-input.json'), JSON.stringify(projectEvidence));
      }
      studio = { ...studio, sceneModels: Object.keys(sceneExport.scene.models).length,
        sceneExport: true, sceneObservation: true, sceneProgress: true, sceneAlignment: aligned,
        sceneBetweenSamplesHidden: true, sceneCancellation: true, analyticsVerified: true,
        analyticsId: fixedScene.id, riskVerified: true, nativeTrackingEvents, trackingFile,
        nativeFixedSceneFile: fixedFile,
        sceneDetectorId, ...spatial };
    }
  }

  const nodes = powershell(`
    $pending = @(${app.pid})
    $pythonIds = @()
    while ($pending.Count -gt 0) {
      $next = @()
      foreach ($parent in $pending) {
        $children = @(Get-CimInstance Win32_Process -Filter "ParentProcessId = $parent" |
          Where-Object { $_.Name -in 'python.exe','pythonw.exe' })
        $next += @($children | ForEach-Object ProcessId)
      }
      $pythonIds += $next
      $pending = $next
    }
    $pythonIds -join ','
  `);
  const ids = nodes.split(',').filter(Boolean).map(Number);
  assert.ok(ids.length >= 1 && ids.every(Number.isInteger), 'Expected supervised Python processes');
  const listener = powershell(`
    @(Get-NetTCPConnection -State Listen -LocalPort ${enginePort} |
      ForEach-Object LocalAddress) -join ','
  `).split(',');
  assert.ok(listener.length > 0 && listener.every((address) => isIP(address) && address === '127.0.0.1'));
  const unauthorized = await fetch(`http://127.0.0.1:${enginePort}/v1/health`);
  assert.equal(unauthorized.status, 401);

  assert.equal(powershell(`(Get-Process -Id ${app.pid}).CloseMainWindow()`), 'True');
  await until(() => app.exitCode !== null, 12_000, 'orderly desktop shutdown');
  assert.equal(await exited, 0);
  await until(
    () => powershell(`@(Get-Process -Id ${ids.join(',')} -ErrorAction SilentlyContinue).Count`) === '0',
    5000,
    'engine process cleanup',
  );
  await assert.rejects(
    fetch(`http://127.0.0.1:${enginePort}/v1/health`, { signal: AbortSignal.timeout(1500) }),
  );
  console.log(JSON.stringify({
    ...visible, lab, studio, project: projectEvidence, responses: Object.fromEntries(responses), listener,
    unauthenticatedStatus: unauthorized.status, stoppedPythonProcesses: ids.length,
    screenshot: join(profile, 'hodos.png'), modelLabScreenshot: join(profile, 'model-lab.png'),
  }));
} catch (error) {
  if (socket?.readyState === WebSocket.OPEN) {
    const text = await evaluate("document.querySelector('main')?.innerText.slice(0, 1800)").catch(() => null);
    console.error(JSON.stringify({ observedResponses: Object.fromEntries(responses), workspace: text, errors }));
  }
  throw error;
} finally {
  socket?.close();
  if (app.exitCode === null && app.pid) {
    try {
      powershell(`[void](Get-Process -Id ${app.pid} -ErrorAction SilentlyContinue).CloseMainWindow()`);
      await until(() => app.exitCode !== null, 3000, 'desktop cleanup');
    } catch {
      app.kill();
    }
  }
}
