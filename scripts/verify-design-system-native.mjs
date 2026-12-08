import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { mkdir, mkdtemp, writeFile } from "node:fs/promises";
import { createServer } from "node:net";
import { join, resolve } from "node:path";
import { setTimeout as delay } from "node:timers/promises";

const [, , binary, manifest] = process.argv;
assert.ok(
  binary && manifest,
  "Pass a native development executable and an existing simulation manifest",
);
const output = resolve("artifacts/design-system-v0.12.1");
await mkdir(output, { recursive: true });
const runtime = await mkdtemp(join(output, "runtime-"));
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
    HODOS_ENGINE_PYTHON: resolve("engine/.venv/Scripts/python.exe"),
    WEBVIEW2_USER_DATA_FOLDER: join(runtime, "webview"),
    WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS: `--remote-debugging-address=127.0.0.1 --remote-debugging-port=${port}`,
  },
  stdio: "ignore",
});

async function until(action, name) {
  for (let attempt = 0; attempt < 150; attempt++) {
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
          item.type === "page" && item.url.startsWith("http://127.0.0.1:1420/"),
      );
      return target;
    } catch {
      return false;
    }
  }, "native WebView2 development app");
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
  await click("[data-workspace=project]");
  await visible(".project-metrics");
  assert.deepEqual(
    await read(
      '[...document.querySelectorAll(".project-metrics dd")].map(node => Number(node.textContent))',
    ),
    [1, 106, 106, 106, 377],
  );
  await visible(".study-overview-map");
  await screenshot("shell-en-dark-1536x960", 1536, 960);
  await click("[data-workspace=settings]");
  await click('a[href="/?design-system"]');
  await visible("[data-design-showcase]");
  await screenshot("controls-en-dark-1536x960", 1536, 960);
  await click(".ui-menu summary");
  await read('document.querySelector(".ui-menu-items button").focus()');
  await key("Escape", 27);
  assert.equal(
    await read(
      'document.activeElement.matches(".ui-menu summary") && !document.querySelector(".ui-menu").open',
    ),
    true,
  );
  await click(".ui-action[data-variant=destructive]");
  await visible("dialog[open]");
  await key("Escape", 27);
  assert.equal(await read('document.querySelector("dialog").open'), false);
  await read('document.querySelector("#ds-view-controls").focus()');
  await key("ArrowRight", 39);
  await visible(".ds-charts");
  assert.equal(
    await read(
      'document.querySelector("#ds-view").getAttribute("aria-labelledby")',
    ),
    "ds-view-charts",
  );
  await screenshot("charts-en-dark-1920x1080", 1920, 1080);
  await send("Emulation.setDeviceMetricsOverride", {
    width: 1280,
    height: 720,
    deviceScaleFactor: 1,
    mobile: false,
  });
  await click("#ds-view-layout");
  await visible("[role=separator]");
  await read('document.querySelector("[role=separator]").focus()');
  await key("ArrowRight", 39);
  assert.equal(
    await read(
      'document.querySelector("[role=separator]").getAttribute("aria-valuenow")',
    ),
    "65",
  );
  const box = await read(
    '(() => { const separator = document.querySelector("[role=separator]"); separator.scrollIntoView({block:"nearest"}); const r = separator.getBoundingClientRect(); return { x: r.x + r.width / 2, y: r.y + 30 } })()',
  );
  assert.equal(
    await read(
      `document.elementFromPoint(${box.x},${box.y})?.getAttribute('role')`,
    ),
    "separator",
  );
  await send("Input.dispatchMouseEvent", { type: "mouseMoved", ...box });
  await send("Input.dispatchMouseEvent", {
    type: "mousePressed",
    ...box,
    button: "left",
    buttons: 1,
    clickCount: 1,
  });
  await send("Input.dispatchMouseEvent", {
    type: "mouseMoved",
    x: box.x - 140,
    y: box.y,
    buttons: 1,
  });
  await send("Input.dispatchMouseEvent", {
    type: "mouseReleased",
    x: box.x - 140,
    y: box.y,
    button: "left",
    clickCount: 1,
  });
  const pointerResized =
    Number(
      await read(
        'document.querySelector("[role=separator]").getAttribute("aria-valuenow")',
      ),
    ) < 65;
  await screenshot("split-en-dark-2560x1440", 2560, 1440);

  await settings("fr", "light");
  await visible("[data-design-showcase]");
  assert.equal(await read("document.documentElement.lang"), "fr");
  await screenshot("controls-fr-light-1280x720", 1280, 720);
  await click("#ds-view-charts");
  await screenshot("charts-fr-light-1536x960", 1536, 960);
  await settings("ko", "dark");
  await visible("[data-design-showcase]");
  assert.equal(await read("document.documentElement.lang"), "ko");
  await screenshot("controls-ko-dark-1920x1080", 1920, 1080);
  assert.ok(pointerResized, "Pointer drag changed the split width");
  console.log(
    "Native keyboard focus, dialog dismissal, pointer resize, project restoration and zero horizontal overflow passed.",
  );
} finally {
  socket?.close();
  app.kill();
}
