import assert from "node:assert/strict";
import {test} from "node:test";
import {drawHealthBar, layoutPlayerLabels} from "../battleboard/web/player-labels.js";

test("health bar shades the net change from starting HP", () => {
  const calls = [];
  const ctx = {fillRect(...rect) { calls.push([this.fillStyle, ...rect]); }};
  drawHealthBar(ctx, {current: 8, max: 20}, 0, 0, 100, 6, 2);
  assert.match(calls.at(-1)[0], /rgba\(255, 105, 105/);
  assert.equal(calls.at(-1)[1], 40);
  assert.ok(Math.abs(calls.at(-1)[3] - 20) < 1e-9);
  drawHealthBar(ctx, {current: 12, max: 20}, 0, 0, 100, 2, 6);
  assert.match(calls.at(-1)[0], /rgba\(122, 245, 134/);
  assert.equal(calls.at(-1)[1], 40);
});
import {playerMapLayout} from "../battleboard/web/player.js";

test("export crop zooms around the full visible footprint and preserves map coordinates", () => {
  const view = {arena: {width_squares: 40, height_squares: 30},
    tokens: [{x: 3, y: 5, footprint: {w: 6, h: 4}}]};
  const crop = playerMapLayout(view, 420, true);
  assert.ok(crop.unit > playerMapLayout(view, 420, false).unit);
  assert.equal(crop.clip.x, crop.left);
  assert.ok(crop.top + 3 * crop.unit >= crop.clip.y);
  assert.equal(playerMapLayout({...view, tokens: []}, 420, true).clip, undefined);
});

test("crowded labels keep all visible values and occupy distinct boxes", () => {
  const view = {left: 8, top: 8, unit: 12, width: 420, height: 160};
  const tokens = Array.from({length: 20}, (_, index) => ({
    name: `Combatant ${index}`, x: 15, y: 5, footprint: {w: 1, h: 1},
    hp: {current: 120, max: 140}, ac: 24, absolute_z_ft: 30,
    hp_change: {lost: 24, gained: 4},
    conditions: [{name: "Poison", icon: "poison", count: 4}, {name: "Prone", icon: "prone"}],
  }));
  const {labels, height} = layoutPlayerLabels({measureText: text => ({width: text.length * 5})}, tokens, view);
  assert.equal(labels.length, tokens.length);
  assert.ok(height > view.height);
  for (const [index, box] of labels.entries()) {
    assert.deepEqual(box.lines, [tokens[index].name, "HP 120/140 · AC 24 · 30 ft"]);
    assert.equal(box.hpDelta, "−24 HP · +4 HP");
    assert.deepEqual(box.badgeRows.flat().map(({badge}) => badge), tokens[index].conditions);
    assert.ok(box.y + box.h <= height);
    for (const other of labels.slice(0, index)) {
      assert.ok(box.x + box.w <= other.x || other.x + other.w <= box.x ||
        box.y + box.h <= other.y || other.y + other.h <= box.y);
    }
  }
});

test("export uses the wider map without scaling up compact ground-level nameplates", () => {
  const arena = {width_squares: 40, height_squares: 30};
  const token = {name: "Scout", x: 18, y: 14, footprint: {w: 1, h: 1},
    absolute_z_ft: 0, hp: {current: 16, max: 18}, ac: 15};
  const ctx = {measureText: text => ({width: text.length * 5})};
  const view = {arena, tokens: [token]};
  const compact = playerMapLayout(view, 760, false);
  const old = playerMapLayout(view, 420, false);
  const {labels: [label]} = layoutPlayerLabels(ctx, [token], compact);
  assert.ok(compact.unit > old.unit * 1.8);
  assert.equal(label.w, 88);
  assert.deepEqual(label.lines, ["Scout", "HP 16/18 · AC 15"]);
});
