// Windows acceptance check against the actual Tauri executable and WebView2.
import assert from 'node:assert/strict';
import { spawn, spawnSync } from 'node:child_process';
import { existsSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, writeFileSync } from 'node:fs';
import { createServer, isIP } from 'node:net';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { setTimeout as delay } from 'node:timers/promises';

const root = fileURLToPath(new URL('../', import.meta.url));
const executable = join(root, 'cache/tauri-target/debug/hodos.exe');
const interpreter = join(root, 'engine/.venv/Scripts/python.exe');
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
  assert.equal(visible.version, '0.7.0.dev0');
  const shot = await message('Page.captureScreenshot', { format: 'png' });
  writeFileSync(join(profile, 'hodos.png'), Buffer.from(shot.data, 'base64'));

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

  let studio = {};
  const imageFixture = join(root, 'data/public-demo/paris-rain.jpg');
  const videoFixture = join(root, 'data/public-demo/urban-moving.mp4');
  if (existsSync(imageFixture) && existsSync(videoFixture)) {
    await evaluate("document.querySelector('[data-workspace=studio]').click()");
    await until(() => evaluate("document.querySelector('[data-analysis-model]')?.options.length > 1"),
      10000, 'registered models in the Analysis Studio');
    await evaluate(`(() => {
      const model = document.querySelector('[data-analysis-model]');
      const device = document.querySelector('[data-analysis-device]');
      const requested = [...model.options].find(o => o.value === 'coco2017-yolo11n-stability-probe');
      if (!requested) throw Error('Missing trained engineering checkpoint');
      model.value = requested.value;
      model.dispatchEvent(new Event('change', { bubbles: true }));
      device.value = 'cpu';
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
    studio = { imageBoxes, overlay, exported: true, relinkVerified: true, videoFrames, cancellation: true,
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
      const trackingShot = await message('Page.captureScreenshot', { format: 'png' });
      writeFileSync(join(profile, 'tracking-instance.png'), Buffer.from(trackingShot.data, 'base64'));

      await choose(imageFixture);
      await configure('instance', 'coco2017-yolo11n-seg-main');
      await start();
      await until(() => evaluate("Boolean(document.querySelector('[data-analysis-status=completed]') && document.querySelector('.studio-detections .lab-record'))"),
        60_000, 'trained native image instance masks');
      await evaluate("document.querySelector('.studio-layer-controls input[type=checkbox]').click()");
      assert.equal(await hasOverlay(), true, 'Instance mask remains visible with boxes disabled');
      const instanceShot = await message('Page.captureScreenshot', { format: 'png' });
      writeFileSync(join(profile, 'instance.png'), Buffer.from(instanceShot.data, 'base64'));

      await configure('semantic', 'kitti-segformer-b0-main');
      await start();
      await until(() => evaluate("Boolean(document.querySelector('[data-analysis-status=completed]') && document.querySelector('.studio-semantic-overlay')?.naturalWidth > 0)"),
        60_000, 'native semantic mask from trained SegFormer');
      const semanticShot = await message('Page.captureScreenshot', { format: 'png' });
      writeFileSync(join(profile, 'semantic.png'), Buffer.from(semanticShot.data, 'base64'));
      studio = { ...studio, trackedIdentities: rows, geometry: 2, instanceMasks: true,
        semanticMasks: true, phaseEOutput: profile };

      await configure('scene', 'coco2017-yolo11n-seg-main');
      await select('[data-scene-detector]', 'coco2017-yolo11n-main');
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
      studio = { ...studio, sceneModels: Object.keys(sceneExport.scene.models).length,
        sceneExport: true, sceneObservation: true, sceneProgress: true, sceneAlignment: aligned,
        sceneBetweenSamplesHidden: true, sceneCancellation: true, analyticsVerified: true, analyticsId: fixedScene.id, riskVerified: true };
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
    ...visible, lab, studio, responses: Object.fromEntries(responses), listener,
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
