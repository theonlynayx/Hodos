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
  });

  await message('Network.enable');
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
  assert.equal(visible.version, '0.3.0.dev0');
  const shot = await message('Page.captureScreenshot', { format: 'png' });
  writeFileSync(join(profile, 'hodos.png'), Buffer.from(shot.data, 'base64'));

  await evaluate("document.querySelector('[data-workspace=models]').click()");
  await until(() => responses.get('/v1/model-lab') === 200, 10_000, 'the authenticated Model Lab request');
  await until(() => evaluate("document.querySelectorAll('.lab-group').length === 3"),
    5000, 'the rendered Model Lab catalog');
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
    await until(() => evaluate("document.querySelectorAll('.studio-controls select')[0]?.options.length > 1"),
      10000, 'registered models in the Analysis Studio');
    await evaluate(`(() => {
      const [model, device] = document.querySelectorAll('.studio-controls select');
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
      const input = document.querySelectorAll('.studio-options input[type=number]')[1];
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
    const text = await evaluate("document.querySelector('.panel[aria-labelledby=engine-heading]')?.innerText").catch(() => null);
    console.error(JSON.stringify({ observedResponses: Object.fromEntries(responses), enginePanel: text }));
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
