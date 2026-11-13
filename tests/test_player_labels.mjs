import assert from "node:assert/strict";
import {test} from "node:test";
import {layoutPlayerLabels} from "../battleboard/web/player-labels.js";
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
