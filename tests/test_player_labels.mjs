import assert from "node:assert/strict";
import {test} from "node:test";
import {layoutPlayerLabels} from "../battleboard/web/player-labels.js";

test("crowded labels keep all visible values and occupy distinct boxes", () => {
  const view = {left: 8, top: 8, unit: 12, width: 420, height: 160};
  const tokens = Array.from({length: 20}, (_, index) => ({
    name: `Combatant ${index}`, x: 15, y: 5, footprint: {w: 1, h: 1},
    hp: {current: 120, max: 140}, ac: 24, absolute_z_ft: 30,
    conditions: [{name: "Poison", icon: "poison", count: 4}, {name: "Prone", icon: "prone"}],
  }));
  const {labels, height} = layoutPlayerLabels({measureText: text => ({width: text.length * 5})}, tokens, view);
  assert.equal(labels.length, tokens.length);
  assert.ok(height > view.height);
  for (const [index, box] of labels.entries()) {
    assert.deepEqual(box.lines, [tokens[index].name, "HP 120/140 · AC 24 · 30 ft"]);
    assert.deepEqual(box.badgeRows.flat().map(({badge}) => badge), tokens[index].conditions);
    assert.ok(box.y + box.h <= height);
    for (const other of labels.slice(0, index)) {
      assert.ok(box.x + box.w <= other.x || other.x + other.w <= box.x ||
        box.y + box.h <= other.y || other.y + other.h <= box.y);
    }
  }
});
