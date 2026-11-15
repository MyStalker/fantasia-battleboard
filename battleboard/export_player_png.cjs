// Download the existing Player preview through a temporary headless Chrome session.
const {spawn} = require("node:child_process");
const fs = require("node:fs/promises");
const path = require("node:path");
const {setTimeout: delay} = require("node:timers/promises");

async function waitFor(check, message, stopped) {
  for (let attempt = 0; attempt < 100; attempt++) {
    if (stopped()) throw new Error(message);
    try {
      const result = await check();
      if (result) return result;
    } catch (error) {
      if (error.code !== "ENOENT") throw error;
    }
    await delay(100);
  }
  throw new Error(message);
}

async function connect(url) {
  const socket = new WebSocket(url);
  let sequence = 0;
  const pending = new Map();
  await new Promise((resolve, reject) => {
    socket.addEventListener("open", resolve, {once: true});
    socket.addEventListener("error", () => reject(new Error("Could not connect to headless Chrome")), {once: true});
  });
  socket.addEventListener("message", ({data}) => {
    const response = JSON.parse(data);
    const entry = pending.get(response.id);
    if (!entry) return;
    pending.delete(response.id);
    if (response.error) entry.reject(new Error(response.error.message));
    else entry.resolve(response.result);
  });
  socket.addEventListener("close", () => {
    for (const {reject} of pending.values()) reject(new Error("Chrome closed before the export finished"));
    pending.clear();
  });
  const send = (method, params = {}) => new Promise((resolve, reject) => {
    if (socket.readyState !== WebSocket.OPEN) throw new Error("Chrome disconnected");
    const id = ++sequence;
    pending.set(id, {resolve, reject});
    socket.send(JSON.stringify({id, method, params}));
  });
  const evaluate = async (expression) => {
    const {result, exceptionDetails} = await send("Runtime.evaluate", {expression, returnByValue: true, userGesture: true});
    if (exceptionDetails) throw new Error(exceptionDetails.exception?.description ?? exceptionDetails.text);
    return result.value;
  };
  return {send, evaluate, close: () => socket.close()};
}

async function exportPlayerPng(chromePath, directory, editorPort, encounterId, revision, recapJson, previewJson, playerView) {
  const recap = recapJson && JSON.parse(recapJson);
  const hypothetical = previewJson && JSON.parse(previewJson);
  if (typeof WebSocket !== "function") throw new Error("Player PNG export needs Node.js 22.4 or newer");
  const editor = `http://127.0.0.1:${editorPort}/`;
  async function checkBoard() {
    const response = await fetch(new URL("/api/state", editor), {signal: AbortSignal.timeout(4000)});
    if (!response.ok) throw new Error("Could not read the Battleboard editor");
    const {state} = await response.json();
    if (state?.encounter_id !== encounterId || state.revision !== revision) {
      throw new Error("The editor and bridge are on different encounters or revisions. Check the ports and try again.");
    }
  }
  await checkBoard();

  const profile = path.join(directory, "chrome");
  const chrome = spawn(chromePath, [
    "--headless=new", "--disable-gpu", "--disable-background-networking", "--no-first-run",
    "--remote-debugging-port=0", `--user-data-dir=${profile}`, "about:blank",
  ], {stdio: "ignore", windowsHide: true});
  let stopped = false;
  const exited = new Promise(resolve => {
    chrome.once("error", () => { stopped = true; resolve(); });
    chrome.once("exit", () => { stopped = true; resolve(); });
  });
  const watchdog = setTimeout(() => chrome.kill(), recap ? 90000 : 15000);
  let page;
  try {
    const until = (check, message) => waitFor(check, message, () => stopped);
    const port = await until(async () => (
      await fs.readFile(path.join(profile, "DevToolsActivePort"), "utf8")
    ).split(/\r?\n/)[0], "Chrome could not start for the PNG export");
    const targets = await (await fetch(`http://127.0.0.1:${port}/json/list`, {signal: AbortSignal.timeout(3000)})).json();
    page = await connect(targets.find(target => target.type === "page").webSocketDebuggerUrl);
    await page.send("Browser.setDownloadBehavior", {behavior: "allow", downloadPath: directory});
    if (hypothetical) await page.send("Emulation.setDeviceMetricsOverride",
      {width: 1080, height: 660, deviceScaleFactor: 1, mobile: false});
    await page.send("Page.navigate", {url: editor});
    await until(() => page.evaluate("document.querySelector('#status')?.textContent === 'Encounter ready'"),
      "Battleboard did not load in Chrome");
    if (hypothetical) {
      const response = await page.send("Runtime.evaluate", {
        expression: `(async () => (await import('/editor.js')).captureHypothetical(${revision},
          ${JSON.stringify(hypothetical)}))()`,
        awaitPromise: true, returnByValue: true,
      });
      if (response.exceptionDetails) {
        throw new Error(response.exceptionDetails.exception?.description ?? "Could not capture the board preview");
      }
      const jpeg = Buffer.from(response.result.value, "base64");
      if (jpeg.length > 512 * 1024 || jpeg.readUInt16BE(0) !== 0xffd8) {
        throw new Error("Invalid or oversized board preview image");
      }
      await fs.writeFile(path.join(directory, "hypothetical.jpg"), jpeg);
      return {};
    }
    if (recap) {
      const manifest = await page.send("Runtime.evaluate", {
        expression: `(async () => {
          const {makePlayerPng} = await import('/player.js');
          const {buildRecapZip} = await import('/recap.js');
          const board = await (await fetch('/api/state')).json();
          const body = ${JSON.stringify({...recap, encounter_id: encounterId, expected_revision: revision})};
          const post = async (selection) => {
            const response = await fetch('/api/player-recap', {method: 'POST',
              headers: {'Content-Type': 'application/json', 'X-Battleboard-Key': board.key},
              body: JSON.stringify(selection)});
            const data = await response.json();
            if (!response.ok) throw new Error(data.error);
            return data;
          };
          const coverage = await post({encounter_id: body.encounter_id, expected_revision: body.expected_revision});
          const {frames} = await post(body);
          const zip = await buildRecapZip(frames, async (frame) =>
            makePlayerPng(await post({...body, frame}), true, true, {side: body.view === 'side', legend: true}));
          const url = URL.createObjectURL(zip);
          const link = document.createElement('a');
          link.href = url;
          link.download = 'recap.zip';
          link.click();
          return {frames: frames.length, from_start: coverage.from_start, bytes: zip.size};
        })()`,
        awaitPromise: true, returnByValue: true, userGesture: true,
      });
      if (manifest.exceptionDetails) {
        throw new Error(manifest.exceptionDetails.exception?.description ?? manifest.exceptionDetails.text);
      }
      const result = manifest.result.value;
      const zip = path.join(directory, "recap.zip");
      await until(async () => (await fs.stat(zip)).size === result.bytes, "Chrome did not finish downloading the recap");
      await checkBoard();
      await fs.rename(zip, path.join(directory, "player-recap.zip"));
      return result;
    }

    if (playerView) {
      const capture = await page.send("Runtime.evaluate", {
        expression: `(async () => {
          const {makePlayerPng} = await import('/player.js');
          const board = await (await fetch('/api/state')).json();
          const response = await fetch('/api/player-preview', {method: 'POST',
            headers: {'Content-Type': 'application/json', 'X-Battleboard-Key': board.key},
            body: JSON.stringify(${JSON.stringify({encounter_id: encounterId, expected_revision: revision, view: playerView})})});
          const projection = await response.json();
          if (!response.ok) throw new Error(projection.error);
          const options = {side: ${playerView === "side"}, backup: false, resolution: 2};
          let png = await makePlayerPng(projection, true, true, options);
          if (png.size > 5 * 1024 * 1024) {
            png = await makePlayerPng(projection, true, true, {...options, resolution: 1});
          }
          return await new Promise((resolve, reject) => {
            const reader = new FileReader();
            reader.onload = () => resolve(reader.result.split(',')[1]);
            reader.onerror = reject;
            reader.readAsDataURL(png);
          });
        })()`, awaitPromise: true, returnByValue: true, userGesture: true,
      });
      if (capture.exceptionDetails) throw new Error(capture.exceptionDetails.exception?.description ?? "Player preview failed");
      const png = Buffer.from(capture.result.value, "base64");
      if (png.length > 5 * 1024 * 1024) throw new Error("Player preview exceeds the chat image size limit");
      await fs.writeFile(path.join(directory, "player.png"), png);
      await checkBoard();
      return {bytes: png.length};
    }
    await page.evaluate("document.querySelector('#open-player').click()");
    const preview = await until(() => page.evaluate(`(() => {
      const image = document.querySelector('#player-image');
      const download = document.querySelector('#download-player');
      const status = document.querySelector('#player-status').textContent;
      if (!download.hidden && download.href.startsWith('blob:') && download.href === image.src && image.naturalWidth) {
        return {filename: download.download, width: image.naturalWidth, height: image.naturalHeight};
      }
      if (status && !status.startsWith('Building player preview')) throw new Error(status);
      return null;
    })()`), "Player preview did not produce a PNG");
    await page.evaluate("document.querySelector('#download-player').click()");
    const download = path.join(directory, path.basename(preview.filename));
    const png = await until(() => fs.readFile(download), "Chrome did not finish downloading the PNG");
    if (png.length < 24 || png.subarray(0, 8).toString("hex") !== "89504e470d0a1a0a" ||
        png.readUInt32BE(16) !== preview.width || png.readUInt32BE(20) !== preview.height) {
      throw new Error("The downloaded PNG does not match Player preview");
    }
    await checkBoard();
    await fs.rename(download, path.join(directory, "player.png"));
    return {width: preview.width, height: preview.height};
  } finally {
    if (page) {
      await page.send("Browser.close").catch(() => {});
      page.close();
    }
    await Promise.race([exited, delay(1500, undefined, {ref: false})]);
    if (!stopped) chrome.kill();
    clearTimeout(watchdog);
  }
}

exportPlayerPng(...process.argv.slice(2).map((value, index) => index === 4 ? Number(value) : value))
  .then(result => console.log(JSON.stringify(result)))
  .catch(error => {
    console.error(error.message);
    process.exitCode = 1;
  });
