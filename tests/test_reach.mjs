import assert from "node:assert/strict";
import {test} from "node:test";
import {measureRange, rangeIsWithinReach, reachRows, tokenSquares} from "../battleboard/web/reach.js";

const arena = {width_squares: 30, height_squares: 25, feet_per_square: 5};
const token = (x, y, w = 1, h = 1, reach_ft = 5) => ({x, y, absolute_z_ft: 0, height_ft: 0, footprint: {w, h}, reach_ft});
const covered = (rows, x, y) => rows.some((row) => row.y === y && row.left <= x && x <= row.right);

test("range measures from the nearest squares of rectangular and overlapping footprints", () => {
  const source = token(6, 8, 2, 4);
  const target = token(11, 8.5, 2, 1);
  const measurement = measureRange(source, target, arena);
  assert.equal(measurement.feet, 20);
  assert.deepEqual(measurement.segments[0].from, {x: 6.5, y: 8.5});
  assert.deepEqual(measurement.segments[0].to, {x: 10.5, y: 8.5});
  assert.equal(measureRange(target, source, arena).feet, 20);
  assert.equal(measureRange(source, token(6.5, 8.5), arena).feet, 0);
});

test("off-grid footprints round to whole squares and stay within the map", () => {
  assert.deepEqual(tokenSquares(token(5.49, 6.51), arena), {left: 5, right: 5, top: 6, bottom: 6});
  assert.deepEqual(tokenSquares(token(29.3, 24.4, 1.4, 1.2), arena), {left: 28, right: 29, top: 23, bottom: 24});
});

test("range reports signed elevation and distance directly above or below a footprint", () => {
  const source = {...token(6, 8, 2, 2), absolute_z_ft: -10};
  const target = {...token(6.5, 8.5), absolute_z_ft: 12.5};
  const up = measureRange(source, target, arena);
  const down = measureRange(target, source, arena);
  assert.deepEqual([up.feet, up.elevationFeet, up.spatialFeet], [0, 22.5, 22.5]);
  assert.deepEqual([down.feet, down.elevationFeet, down.spatialFeet], [0, -22.5, 22.5]);
});

test("3D range uses one diagonal count across all axes and retains horizontal grid distances", () => {
  const source = token(2.5, 2.5);
  const target = token(4.5, 4.5);
  for (const [absolute_z_ft, distance] of [[0, 15], [5, 15], [10, 15], [12.5, 17.5], [15, 20]]) {
    const result = measureRange(source, {...target, absolute_z_ft}, arena);
    assert.equal(result.feet, 15);
    assert.equal(result.spatialFeet, distance);
  }
  const aboveAndAhead = {...token(4.5, 2.5), absolute_z_ft: 7.5};
  assert.equal(measureRange(source, aboveAndAhead, arena).spatialFeet, 12.5);
  const scaled = {...arena, feet_per_square: 2.5};
  assert.equal(measureRange(source, {...target, absolute_z_ft: 5}, scaled).spatialFeet, 7.5);
});

test("natural reach includes the Paizo second-diagonal exception on a five-foot grid", () => {
  for (const reach of [5, 10, 12, 15]) {
    const source = token(8, 8, 2, 2, reach);
    const target = token(10.5, 10.5);
    const measurement = measureRange(source, target, arena);
    assert.equal(measurement.feet, 15);
    assert.equal(rangeIsWithinReach(source, measurement, arena), reach >= 10);
    const rows = [...reachRows(source, arena)];
    assert.equal(covered(rows, 10, 10), reach >= 10);
    assert.equal(covered(rows, 9, 9), true);
    assert.equal(covered(rows, 8, 8), false);
  }
});

test("melee reach checks stacked tokens above and below an elevated source", () => {
  const source = {...token(6.5, 8.5), absolute_z_ft: 20};
  for (const [height, expected] of [[50, false], [25, true], [15, true], [14.5, false]]) {
    const target = {...source, absolute_z_ft: height};
    assert.equal(rangeIsWithinReach(source, measureRange(source, target, arena), arena), expected);
    const rows = [...reachRows(source, arena, 0, arena.height_squares - 1, height - source.absolute_z_ft)];
    assert.equal(covered(rows, 6, 8), expected);
  }
});

test("height extends reach upward and Range still measures base-to-base", () => {
  const source = {...token(6.5, 8.5), height_ft: 15};
  const target = {...token(6.5, 8.5), absolute_z_ft: 20};
  const range = measureRange(source, target, arena);
  assert.equal(range.spatialFeet, 20);
  assert.equal(range.reachFeet, 5);
  assert.equal(rangeIsWithinReach(source, range, arena), true);
  assert.equal(rangeIsWithinReach(source, measureRange(source, {...target, absolute_z_ft: 20.1}, arena), arena), false);
});

test("elevated reach overlays match target checks across the grid", () => {
  const source = {...token(8, 8, 2, 2, 10), absolute_z_ft: 20};
  for (const scale of [5, 2.5]) {
    const grid = {...arena, feet_per_square: scale};
    for (const elevation of [-10, -7.5, 2.5, 10, 10.5]) {
      const rows = [...reachRows(source, grid, 0, grid.height_squares - 1, elevation)];
      for (let y = 0; y < grid.height_squares; y++) {
        for (let x = 0; x < grid.width_squares; x++) {
          const target = {...token(x + .5, y + .5), absolute_z_ft: 20 + elevation};
          const range = measureRange(source, target, grid);
          assert.equal(covered(rows, x, y), rangeIsWithinReach(source, range, grid));
        }
      }
    }
  }
  const elevatedDiagonal = {...token(10.5, 10.5), absolute_z_ft: 25};
  assert.equal(rangeIsWithinReach(source, measureRange(source, elevatedDiagonal, arena), arena), false);
});

test("fifty-foot reach extends ten squares from the edge and clips to the arena", () => {
  const source = token(6, 8, 2, 2, 50);
  const rows = [...reachRows(source, arena)];
  assert.equal(covered(rows, 16, 8), true);
  assert.equal(covered(rows, 17, 8), false);
  assert.equal(covered(rows, 0, 8), true);
  assert.ok(rows.every(({y, left, right}) => y >= 0 && y < 25 && left >= 0 && right < 30));
  const target = token(16.5, 8.5);
  const distance = measureRange(source, target, arena);
  assert.equal(distance.feet, 50);
  assert.equal(rangeIsWithinReach(source, distance, arena), true);
});

test("zero reach uses the occupied square and custom grid scales use their own feet per square", () => {
  assert.deepEqual([...reachRows(token(4.5, 4.5, 1, 1, 0), arena)], [{y: 4, left: 4, right: 4}]);
  const scaled = {...arena, feet_per_square: 2.5};
  const source = token(4.5, 4.5, 1, 1, 5), target = token(6.5, 6.5);
  const distance = measureRange(source, target, scaled);
  assert.equal(distance.feet, 7.5);
  assert.equal(rangeIsWithinReach(source, distance, scaled), false);
  assert.equal(covered([...reachRows(source, scaled)], 6, 6), false);
});
