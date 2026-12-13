import assert from "node:assert/strict";
import {test} from "node:test";
import {Board} from "../battleboard/web/board.js";
import {rulesetLabel, usesPathfinder, tokenSharingFields} from "../battleboard/web/rulesets.js";

const pf1e = {schema_version: 2, ruleset: {id: "pf1e", version: "legacy-1"}};
const mystaria = {schema_version: 2, ruleset: {id: "mystaria", version: "hpd20-2026-12-12-c8"}};

test("legacy and tagged Pathfinder retain their tools; Mystaria/unknown never fall back", () => {
  for (const state of [{schema_version: 1}, pf1e]) {
    assert.equal(usesPathfinder(state), true);
    assert.equal(rulesetLabel(state), "Pathfinder 1e");
    assert.deepEqual(tokenSharingFields(state, ["hp", "ac", "portrait"]), ["hp", "ac", "portrait"]);
  }
  for (const state of [mystaria, {schema_version: 2, ruleset: {id: "pf1e", version: "future"}}, {schema_version: 2}]) {
    assert.equal(usesPathfinder(state), false);
    assert.deepEqual(tokenSharingFields(state, ["hp", "ac", "portrait"]), ["hp", "portrait"]);
    const board = {state};
    assert.equal(Board.prototype.setMeasureMode.call(board, "ruler"), false);
    if (state !== mystaria) assert.equal(Board.prototype.setMeasureMode.call(board, "range"), false);
    else {
      const geometryBoard = {state, canvas: {classList: {toggle: () => {}}}, clearRuler: () => {}};
      assert.equal(Board.prototype.setMeasureMode.call(geometryBoard, "range"), true);
      assert.equal(geometryBoard.measureMode, "range");
    }
    assert.equal(Board.prototype.setMeasureMode.call(board, "burst"), false);
    assert.deepEqual(Board.prototype.effectsForView.call(board), []);
    // Calling the guarded paths never invokes the legacy canvas/tactical methods.
  }
  assert.equal(rulesetLabel(mystaria), "Mystaria · Manual board");
});
