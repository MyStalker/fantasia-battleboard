import assert from "node:assert/strict";
import {Board} from "../battleboard/web/board.js";
import {test} from "node:test";
import {burstOrigin, burstRows, touchesBurst} from "../battleboard/web/effects.js";

const arena = {width_squares: 18, height_squares: 13, feet_per_square: 5};
const effect = (radius_ft) => ({x: 8, y: 6, radius_ft});
const token = (x, y, w = 1, h = 1) => ({x, y, height_ft: 0, footprint: {w, h}});
const covered = (rows, x, y) => rows.some((row) => row.y === y && row.left <= x && x <= row.right);

test("expired bursts stop drawing and highlighting and return when a round is reversed", () => {
  const permanent = {...effect(10), id: "permanent"};
  const timed = {...effect(10), id: "timed", expires_at_round: 2};
  const board = {state: {schema_version: 1, effects: [permanent, timed], combat: {elapsed_rounds: 2}}, dragPosition: () => null};
  assert.deepEqual(Board.prototype.effectsForView.call(board), [permanent]);
  board.state.combat.elapsed_rounds = 1;
  assert.deepEqual(Board.prototype.effectsForView.call(board), [permanent, timed]);
});

test("directional templates highlight the same squares they draw", () => {
  for (const shape of ["cone", "line"]) {
    for (const direction_deg of [0, 30, 45, 90, 155, 180, 225, 270, 315]) {
      const template = {...effect(20), shape, direction_deg};
      const rows = [...burstRows(template, arena)];
      assert.ok(rows.length);
      for (let y = 0; y < arena.height_squares; y++) {
        for (let x = 0; x < arena.width_squares; x++) {
          assert.equal(touchesBurst(token(x + .5, y + .5), template, 5), covered(rows, x, y));
        }
      }
    }
  }
  const line = {...effect(20), shape: "line", direction_deg: 0};
  assert.equal(touchesBurst(token(10.5, 5.5), line, 5), true);
  assert.equal(touchesBurst(token(10.5, 6.5), line, 5), false);
  assert.equal(touchesBurst(token(6.5, 5.5), line, 5), false);
});

test("bursts count from a grid intersection to the far edge of each square", () => {
  for (const [radius, count] of [[4, 0], [5, 4], [10, 12], [15, 24], [20, 44]]) {
    const rows = [...burstRows(effect(radius), arena)];
    assert.equal(rows.reduce((sum, row) => sum + row.right - row.left + 1, 0), count);
    for (let y = 0; y < arena.height_squares; y++) {
      for (let x = 0; x < arena.width_squares; x++) {
        assert.equal(touchesBurst(token(x + .5, y + .5), effect(radius), 5), covered(rows, x, y));
      }
    }
  }
});

test("large and freely positioned footprints need only overlap one covered square", () => {
  const burst = effect(5);
  assert.equal(touchesBurst(token(9.5, 6.5), burst, 5), false);
  assert.equal(touchesBurst(token(9.5, 6.5, 2, 1), burst, 5), true);
  assert.equal(touchesBurst(token(9.49, 6.5), burst, 5), true);
  assert.equal(touchesBurst(token(8.5, 7.5, 1, 2), burst, 5), true);
  assert.equal(touchesBurst(token(9.5, 7.5), effect(10), 5), false);
  assert.equal(touchesBurst(token(9.5, 7.5), effect(15), 5), true);
});

test("placement snaps to intersections, including edges, and clips covered squares to the board", () => {
  const view = {left: 20, top: 30, unit: 10, columns: 18, rows: 13};
  assert.deepEqual(burstOrigin({x: 104, y: 87}, view), {x: 8, y: 6});
  assert.deepEqual(burstOrigin({x: 200, y: 160}, view), {x: 18, y: 13});
  assert.equal(burstOrigin({x: 19, y: 30}, view), null);
  const corner = {x: 0, y: 0, radius_ft: 5};
  assert.deepEqual([...burstRows(corner, arena)], [{y: 0, left: 0, right: 0}]);
  const scaled = {...arena, feet_per_square: 2.5};
  assert.equal([...burstRows(corner, scaled)].length, 2);
});

test("spherical bursts use the 3D grid distance and the token footprint at its elevation", () => {
  const burst = {...effect(10), center_z_ft: -2.5};
  const near = token(8.5, 6.5);
  for (const [offset, expected] of [[-10.01, false], [-10, true], [0, true], [10, true], [10.01, false]]) {
    assert.equal(touchesBurst({...near, absolute_z_ft: burst.center_z_ft + offset}, burst, 5), expected);
  }
  const diagonal = {...token(9.5, 7.5), absolute_z_ft: 7.5};
  assert.equal(touchesBurst(diagonal, {...burst, radius_ft: 15}, 5), true);
  assert.equal(touchesBurst(diagonal, {...burst, radius_ft: 14.99}, 5), false);
  assert.equal(touchesBurst({...near, absolute_z_ft: 100}, effect(10), 5), true);
  assert.equal(touchesBurst({...near, absolute_z_ft: 7.5}, {...effect(5), center_z_ft: 0}, 2.5), false);
  assert.deepEqual([...burstRows(burst, arena)], [...burstRows(effect(10), arena)]);
});

test("a sphere can touch a tall token whose base is outside its radius", () => {
  const burst = {...effect(5), center_z_ft: 20};
  const near = token(8.5, 6.5);
  assert.equal(touchesBurst({...near, height_ft: 15}, burst, 5), true);
  assert.equal(touchesBurst({...near, height_ft: 14.9}, burst, 5), false);
});
