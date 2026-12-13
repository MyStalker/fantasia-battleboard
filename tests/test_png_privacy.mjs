import assert from "node:assert/strict";
import {test} from "node:test";
import {makePlayerPng} from "../battleboard/web/player.js";
import {embedBackup} from "../battleboard/web/png-backup.js";
import {buildRecapZip} from "../battleboard/web/recap.js";

// Stub only the canvas drawing surface/encoder (not the real export or ZIP code).
// Browser/Windows download testing is a separate release gate.
const clean = Buffer.from(
  "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+aGioAAAAASUVORK5CYII=", "base64");
const secret = "PRIVATE_TEST_TOKEN";
const backup = {version: 1, state: {tokens: [{name: secret}]}};
const snapshot = {
  arena: {width_squares: 4, height_squares: 4, feet_per_square: 5},
  assets: {}, tokens: [], terrain: [], backup,
};

test("player renderer never embeds recovery payload, even with old backup option", async () => {
  const prev = globalThis.document;
  const ctx = new Proxy({measureText: text => ({width: String(text).length * 6})}, {get(target, field) {
    return target[field] ?? (() => {});
  }});
  globalThis.document = {createElement: () => ({
    getContext: () => ctx,
    toBlob: callback => callback(new Blob([clean], {type: "image/png"})),
  })};
  try {
    for (const side of [false, true]) {
      const png = await makePlayerPng(snapshot, true, true, {side, backup: true});
      assert.deepEqual(Buffer.from(await png.arrayBuffer()), clean);
    }
    const zip = await buildRecapZip(["turn-1", "turn-2"], () => makePlayerPng(snapshot, true));
    const raw = Buffer.from(await zip.arrayBuffer());
    assert.equal(raw.includes(Buffer.from(secret)), false);
    assert.equal(raw.includes(Buffer.from("Fantasia Battleboard")), false);
    // Stored ZIP entries must be exactly the output of the metadata-free renderer.
    let cursor = 0;
    for (let i = 0; i < 2; i++) {
      assert.equal(raw.readUInt32LE(cursor), 0x04034b50);
      const length = raw.readUInt32LE(cursor + 18);
      const start = cursor + 30 + raw.readUInt16LE(cursor + 26) + raw.readUInt16LE(cursor + 28);
      assert.deepEqual(raw.subarray(start, start + length), clean);
      cursor = start + length;
    }
  } finally {
    if (prev === undefined) delete globalThis.document;
    else globalThis.document = prev;
  }
});

test("the separate explicit recovery encoder still preserves tactical metadata", async () => {
  const dm = Buffer.from(await embedBackup(new Blob([clean]), backup).arrayBuffer());
  assert.ok(dm.includes(Buffer.from("iTXtFantasia Battleboard")));
  assert.ok(dm.includes(Buffer.from(secret)));
  assert.ok(!clean.includes(Buffer.from(secret)));
});
