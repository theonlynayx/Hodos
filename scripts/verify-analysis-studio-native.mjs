import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import {
  copyFile,
  mkdir,
  mkdtemp,
  readFile,
  writeFile,
} from "node:fs/promises";
import { createServer } from "node:net";
import { dirname, join, resolve } from "node:path";
import { setTimeout as delay } from "node:timers/promises";

const [, , binary, manifest] = process.argv;
assert.ok(
  binary && manifest,
  "Pass an embedded Windows executable and an existing simulation manifest",
);
const output = resolve("artifacts/studio-v0.12.2");
await mkdir(output, { recursive: true });
const runtime = await mkdtemp(join(output, "runtime-"));

for (const id of [
  "coco2017-yolo11n-main",
  "coco2017-yolo11n-seg-main",
  "kitti-segformer-b0-main",
]) {
  const registered = "artifacts/registry/models/" + id + ".json";
  const model = JSON.parse(await readFile(registered, "utf8"));
  for (const entry of [
    registered,
    model.weight_path,
    "artifacts/registry/experiments/" + model.experiment_id + ".json",
  ]) {
    const destination = join(runtime, entry);
    await mkdir(dirname(destination), { recursive: true });
    await copyFile(entry, destination);
  }
}
await mkdir(join(runtime, "configs"));
await copyFile(
  "configs/scene-detector-preference.json",
  join(runtime, "configs/scene-detector-preference.json"),
);

const reservation = createServer();
await new Promise((done) => reservation.listen(0, "127.0.0.1", done));
const { port } = reservation.address();
await new Promise((done) => reservation.close(done));
const app = spawn(resolve(binary), [], {
  cwd: runtime,
  env: {
    ...process.env,
    HODOS_WORKSPACE: runtime,
    HODOS_GEOCODER_KIND: "offline",
    YOLO_CONFIG_DIR: join(runtime, "ultralytics"),
    HODOS_ENGINE_PYTHON: resolve("engine/.venv/Scripts/python.exe"),
    WEBVIEW2_USER_DATA_FOLDER: join(runtime, "webview"),
    WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS: `--remote-debugging-address=127.0.0.1 --remote-debugging-port=${port}`,
  },
  stdio: "ignore",
});

async function until(action, name, seconds = 30) {
  for (let attempt = 0; attempt < seconds * 5; attempt++) {
    if (await action()) return;
    await delay(200);
  }
  throw new Error(`Timed out waiting for ${name}`);
}

let socket;
try {
  let target;
  await until(async () => {
    try {
      const response = await fetch(`http://127.0.0.1:${port}/json/list`);
      target = (await response.json()).find(
        (item) =>
          item.type === "page" &&
          /^https?:\/\/tauri\.localhost(?:\/|$)/.test(item.url),
      );
      return target;
    } catch {
      return false;
    }
  }, "native WebView2 desktop app");
  const endpoint = new URL(target.webSocketDebuggerUrl);
  assert.equal(endpoint.hostname, "127.0.0.1");
  socket = new WebSocket(endpoint);
  await new Promise((done, reject) => {
    socket.addEventListener("open", done, { once: true });
    socket.addEventListener("error", reject, { once: true });
  });
  let id = 0;
  const pending = new Map();
  socket.addEventListener("message", ({ data }) => {
    const reply = JSON.parse(data);
    pending.get(reply.id)?.(reply);
  });
  function send(method, params = {}) {
    return new Promise((done, reject) => {
      const key = ++id;
      const timer = setTimeout(() => {
        pending.delete(key);
        reject(new Error(method));
      }, 10000);
      pending.set(key, (reply) => {
        clearTimeout(timer);
        pending.delete(key);
        if (reply.error) reject(new Error(`${method}: ${reply.error.message}`));
        else done(reply.result);
      });
      socket.send(JSON.stringify({ id: key, method, params }));
    });
  }
  async function read(expression) {
    const reply = await send("Runtime.evaluate", {
      expression,
      returnByValue: true,
      awaitPromise: true,
    });
    assert.ok(!reply.exceptionDetails, "WebView evaluation failed");
    return reply.result.value;
  }
  const query = (selector) =>
    `document.querySelector(${JSON.stringify(selector)})`;
  const visible = (selector) =>
    until(() => read(`Boolean(${query(selector)})`), selector);
  async function click(selector) {
    await visible(selector);
    await read(`${query(selector)}.click()`);
  }
  async function key(name, code) {
    for (const type of ["keyDown", "keyUp"])
      await send("Input.dispatchKeyEvent", {
        type,
        key: name,
        code: name,
        windowsVirtualKeyCode: code,
      });
  }
  async function settings(locale, theme) {
    await read(
      `localStorage.setItem('hodos.theme',${JSON.stringify(theme)}); localStorage.setItem('hodos.language',${JSON.stringify(locale)})`,
    );
    await send("Page.reload");
  }
  async function screenshot(name, width, height) {
    await send("Emulation.setDeviceMetricsOverride", {
      width,
      height,
      deviceScaleFactor: 1,
      mobile: false,
    });
    await delay(300);
    const size = await read(
      '({ width: innerWidth, height: innerHeight, overflow: Math.max(0,document.querySelector("main").scrollWidth - document.querySelector("main").clientWidth) })',
    );
    assert.deepEqual(size, { width, height, overflow: 0 });
    const shot = await send("Page.captureScreenshot", { format: "png" });
    await writeFile(
      join(output, `${name}.png`),
      Buffer.from(shot.data, "base64"),
    );
    console.log(name, JSON.stringify(size));
  }

  await visible(".status-pill.connected");
  const opened = await read(`(async () => {
    const connection = await window.__TAURI_INTERNALS__.invoke('engine_connection');
    const response = await fetch('http://127.0.0.1:' + connection.port + '/v1/projects/lifecycle/open', {
      method:'POST', headers: { Authorization: 'Bearer '+connection.token, 'Content-Type':'application/json' },
      body: JSON.stringify({path:${JSON.stringify(resolve(manifest))}}),
    });
    return response.status;
  })()`);
  assert.equal(opened, 200);
  await settings("en", "dark");
  await visible("[data-project-kind=simulation]");
  await click("[data-workspace=studio]");
  const photo = "portland-crossing.jpg";
  const fixed = "shibuya-stationary.mp4";
  const mobile = "mot17-05-mobile-pedestrians.mp4";
  async function openMedia(name) {
    const card = `.media-select:has(strong[title=${JSON.stringify(name)}])`;
    await click(card);
    await until(
      () =>
        read(
          `Boolean(${query("#studio-preview")}?.title===${JSON.stringify(name)} && ${query("[data-studio-restore=verified]")})`,
        ),
      `the verified saved result for ${name}`,
    );
  }
  async function select(selector, value) {
    await until(
      () =>
        read(
          `[...${query(selector)}?.options ?? []].some(option=>option.value===${JSON.stringify(value)})`,
        ),
      selector,
    );
    await read(
      `(() => { const select=${query(selector)};select.value=${JSON.stringify(value)};select.dispatchEvent(new Event('change',{bubbles:true})); })()`,
    );
  }

  if (process.argv[4] === "viewer-only") {
    await openMedia(photo);
    await until(
      () =>
        read('document.querySelector(".studio-media img")?.naturalWidth > 0'),
      "decoded source image",
    );
    const fitted = await read(
      'document.querySelector(".studio-media").getBoundingClientRect().width',
    );
    const actualSelector = ".studio-review [aria-pressed][data-variant=ghost]";
    await click(actualSelector);
    await until(
      () =>
        read(
          `document.querySelector('.studio-media').getBoundingClientRect().width > ${fitted}`,
        ),
      "actual source size",
    );
    const alignment = await read(`(() => {
      const image = document.querySelector('.studio-media img');
      const semantics = document.querySelector('.studio-semantic-overlay');
      const overlay = document.querySelector('.studio-overlay');
      const bounds = image.getBoundingClientRect();
      return bounds.width === image.naturalWidth && [overlay, semantics].every(layer => {
        if (!layer) return false;
        const rect = layer.getBoundingClientRect();
        return Math.abs(rect.width - bounds.width) < 1 && Math.abs(rect.height - bounds.height) < 1 && Math.abs(rect.x - bounds.x) < 1 && Math.abs(rect.y - bounds.y) < 1;
      }) && getComputedStyle(semantics).objectFit === 'fill';
    })()`);
    assert.equal(
      alignment,
      true,
      "Photo, boxes, and semantic mask align at actual size",
    );
    assert.equal(
      await read(
        'document.querySelector("[data-studio-viewport]").dataset.pannable',
      ),
      "true",
    );
    await read(
      'document.querySelector("[data-studio-viewport]").scrollLeft = 100',
    );
    assert.ok(
      await read(
        'document.querySelector("[data-studio-viewport]").scrollLeft > 0',
      ),
    );
    await click('[aria-label="Expand viewer"]');
    assert.equal(
      await read(
        `${query('[aria-label="Expand viewer"]')}.getAttribute('aria-pressed')`,
      ),
      "true",
    );
    await click('[aria-label="Expand viewer"]');
    await click(actualSelector);
    await until(
      () =>
        read(
          `document.querySelector('.studio-media').getBoundingClientRect().width < ${fitted + 2}`,
        ),
      "fitted preview after restoring side panes",
    );
    await screenshot("photo-fit-after-actual-1536x960", 1536, 960);
    console.log(
      "Native portrait source size, fit, scroll panning, expand and mask alignment passed.",
    );
    process.exitCode = 0;
  } else if (process.argv[4] === "reopen-only") {
    const [completed, cancelled] = process.argv.slice(5);
    for (const [id, status] of [
      [completed, "completed"],
      [cancelled, "cancelled"],
    ]) {
      await visible(
        `[data-studio-batch-job="${id}"][data-job-status="${status}"]`,
      );
    }
    await click(`[data-studio-batch-job="${completed}"] button:first-child`);
    await click("#studio-inspector-results");
    await visible("[data-studio-restore=verified]");
    await visible("[data-studio-summary]");
    await until(
      () =>
        read(
          'document.querySelector("main").textContent.includes("Analytics and assessment are saved")',
        ),
      "reopened downstream status",
    );
    await screenshot("cuda-reopened-results-1536x960", 1536, 960);
    await click(
      ".studio-result-detail .analytics-controls button:nth-of-type(2)",
    );
    await until(
      () =>
        read(
          `${query("[data-risk-job]")}?.value === ${JSON.stringify(completed)}`,
        ),
      "same CUDA analysis in Risk Assessment",
    );
    await click("[data-workspace=studio]");
    await visible("[data-studio-restore=verified]");
    await click(
      ".studio-result-detail .analytics-controls button:nth-of-type(3)",
    );
    await until(
      () =>
        read(
          `${query("[data-geo-analysis]")}?.value === ${JSON.stringify(completed)}`,
        ),
      "same CUDA analysis in the geographic observation form",
    );
    console.log(
      "Reopened completed CUDA analysis, cancelled queue entry and persisted downstream status.",
    );
  } else {
    if (process.argv[4] !== "cuda-only") {
      await openMedia(photo);
      await until(
        () =>
          read(
            'Boolean(document.querySelector(".studio-media img")?.naturalWidth && document.querySelector("[data-overlay-frame]"))',
          ),
        "decoded photograph and aligned evidence",
      );
      assert.equal(
        await read(
          'document.querySelector("[data-studio-summary]").innerText.includes("Analyzed / decoded frames")',
        ),
        false,
      );
      await screenshot("photo-1536x960", 1536, 960);
      await openMedia(fixed);
      await until(
        () =>
          read(
            'document.querySelectorAll("[data-studio-filmstrip] img").length >= 4',
          ),
        "decoded filmstrip",
      );
      await click("[data-studio-filmstrip] button:nth-child(3)");
      await until(
        () =>
          read(
            'document.querySelector("[data-studio-filmstrip] button:nth-child(3)")?.getAttribute("aria-pressed") === "true"',
          ),
        "aligned seek to a saved frame",
      );
      await until(
        () =>
          read(
            'Math.abs(document.querySelector(".studio-media video").currentTime) > 1',
          ),
        "native seek position",
      );
      const alignment = await read(
        `(() => { const video=document.querySelector('.studio-media video'), layer=document.querySelector('.studio-overlay'); const v=video.getBoundingClientRect(), l=layer.getBoundingClientRect(); return Math.abs(v.width-l.width)<1 && Math.abs(v.height-l.height)<1 && Math.abs(v.width/v.height-video.videoWidth/video.videoHeight)<0.02; })()`,
      );
      assert.equal(alignment, true);
      await click('[aria-label="Play"]');
      await until(
        () =>
          read(
            'document.querySelector(".studio-media video")?.paused === false',
          ),
        "playback",
      );
      await click('[aria-label="Pause"]');
      await until(
        () =>
          read(
            'document.querySelector(".studio-media video")?.paused === true',
          ),
        "pause",
      );
      await click("[data-studio-filmstrip] button:nth-child(3)");
      await until(
        () => read('Boolean(document.querySelector("[data-overlay-frame]"))'),
        "analyzed-frame evidence",
      );
      const layer =
        ".studio-layer-controls label:has(input):nth-of-type(3) input";
      await visible(layer);
      const before = await read(`${query(layer)}.checked`);
      await click(layer);
      assert.equal(await read(`${query(layer)}.checked`), !before);
      await click(layer);
      const divider = ".studio-inner-split > [role=separator]";
      await read(`${query(divider)}.focus()`);
      const original = Number(
        await read(`${query(divider)}.getAttribute('aria-valuenow')`),
      );
      await key("ArrowLeft", 37);
      assert.equal(
        Number(await read(`${query(divider)}.getAttribute('aria-valuenow')`)),
        original - 3,
      );
      await screenshot("stationary-results-1536x960", 1536, 960);
      await click("#studio-inspector-configuration");
      await screenshot("configuration-1536x960", 1536, 960);
      await click(
        ".studio-configuration details:has([data-analysis-camera]) > summary",
      );
      await read(
        'document.querySelector(".studio-geometry-controls")?.scrollIntoView({block:"nearest"})',
      );
      await screenshot("tracking-geometry-1920x1080", 1920, 1080);
      await click("#studio-inspector-history");
      await screenshot("history-1536x960", 1536, 960);
      await openMedia(mobile);
      await visible("[data-studio-summary]");
      await screenshot("mobile-results-1536x960", 1536, 960);
      await click(".studio-result-detail button:first-of-type");
      await until(
        () =>
          read(
            'document.querySelector("[data-workspace=analytics]")?.getAttribute("aria-current") === "page"',
          ),
        "downstream Analytics",
      );
      await click("[data-workspace=studio]");
      await visible("[data-studio-restore=verified]");
      console.log(
        "Verified photo, stationary and mobile restoration, actual playback and seek, overlay alignment, divider and downstream context.",
      );
      await settings("fr", "light");
      await visible("[data-project-kind=simulation]");
      await click("[data-workspace=studio]");
      await openMedia(photo);
      await screenshot("studio-fr-light-1280x720", 1280, 720);
      await settings("ko", "dark");
      await visible("[data-project-kind=simulation]");
      await click("[data-workspace=studio]");
      await openMedia(fixed);
      await screenshot("studio-ko-dark-1920x1080", 1920, 1080);
      await settings("en", "dark");
      await visible("[data-project-kind=simulation]");
      await click("[data-workspace=studio]");
    }

    await openMedia(mobile);
    await click("#studio-inspector-configuration");
    await select("[data-analysis-task]", "scene");
    await select("[data-analysis-model]", "coco2017-yolo11n-seg-main");
    await click(
      ".studio-configuration details:has([data-analysis-device]) > summary",
    );
    await select("[data-analysis-device]", "cuda");
    await read(
      `[...document.querySelectorAll('.studio-configuration label')].find(row => row.textContent.includes('Use the selected experimental models')).querySelector('input').click()`,
    );
    const batchCard = (name) =>
      `.studio-library-items li:has(strong[title=${JSON.stringify(name)}]) [data-studio-batch-media]`;
    await click(batchCard(mobile));
    await click(batchCard(fixed));
    await until(
      () =>
        read(
          'document.querySelectorAll("[data-studio-batch-media]:checked").length === 2',
        ),
      "two selected batch assets",
    );
    await until(
      () =>
        read(
          'document.querySelector("[data-studio-queue-batch]")?.disabled === false',
        ),
      "available CUDA batch action",
    );
    await click("[data-studio-queue-batch]");
    await until(
      () =>
        read(
          'document.querySelectorAll("[data-studio-batch-job]").length === 2',
        ),
      "two queued jobs",
    );
    const jobs = await read(
      'Array.from(document.querySelectorAll("[data-studio-batch-job]"), node => node.dataset.studioBatchJob)',
    );
    await click(
      `[data-studio-batch-job="${jobs[1]}"] [data-studio-batch-cancel]`,
    );
    await click(`[data-studio-batch-job="${jobs[0]}"] button:first-child`);
    await until(
      () =>
        read(
          'Boolean(document.querySelector("[data-analysis-status=running]"))',
        ),
      "active CUDA processing",
    );
    await screenshot("active-cuda-1536x960", 1536, 960);
    await until(
      () =>
        read(
          `Boolean(${query(`[data-studio-batch-job="${jobs[0]}"][data-job-status=completed]`)} && ${query(`[data-studio-batch-job="${jobs[1]}"][data-job-status=cancelled]`)})`,
        ),
      "completed and cancelled job pair",
      180,
    );
    await click("#studio-inspector-results");
    await until(
      () =>
        read(
          'document.querySelector("main").textContent.includes("Analytics and assessment are saved")',
        ),
      "persisted downstream results",
    );
    await send("Page.reload");
    await visible("[data-project-kind=simulation]");
    await click("[data-workspace=studio]");
    await until(
      () =>
        read(
          `Boolean(${query(`[data-studio-batch-job="${jobs[0]}"][data-job-status=completed]`)})`,
        ),
      "reopened batch",
    );
    await click(`[data-studio-batch-job="${jobs[0]}"] button:first-child`);
    await visible("[data-studio-restore=verified]");
    await visible("[data-studio-summary]");
    console.log(
      "CUDA batch completed, queued member cancelled, saved downstream products and native reopening passed.",
      JSON.stringify(jobs),
    );
  }
} finally {
  socket?.close();
  app.kill();
}
