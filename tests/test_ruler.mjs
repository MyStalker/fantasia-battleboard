import assert from "node:assert/strict";
import {test} from "node:test";
import {measurePath, rulerPoint} from "../battleboard/web/ruler.js";

const point = (x, y) => ({x: x + .5, y: y + .5});

test("PF1e cardinal and diagonal distance fixtures", () => {
  const fixtures = [
    [0, 0, 0], [1, 0, 5], [0, 6, 30], [1, 1, 5], [2, 2, 15],
    [3, 3, 20], [4, 4, 30], [5, 5, 35], [4, 2, 25], [2, 4, 25],
    [-4, -2, 25], [-2, 4, 25], [4, -2, 25], [100, 100, 750],
  ];
  for (const [x, y, expected] of fixtures) {
    const from = point(10, 10), to = point(10 + x, 10 + y);
    assert.equal(measurePath([from, to], 5).feet, expected, `delta (${x}, ${y})`);
    assert.equal(measurePath([to, from], 5).feet, expected, "reverse direction");
  }
});

test("diagonal parity survives straight legs, turns, and repeated waypoints", () => {
  const path = [point(0, 0), point(1, 1), point(2, 1), point(2, 1), point(1, 2), point(2, 3)];
  const result = measurePath(path, 5);
  assert.equal(result.diagonals, 3);
  assert.equal(result.straight, 1);
  assert.equal(result.feet, 25);
  assert.deepEqual(result.segments.map(({feet}) => feet), [5, 5, 0, 10, 5]);
  assert.deepEqual(result.segments.map(({totalFeet}) => totalFeet), [5, 10, 10, 20, 25]);
});

test("splitting a diagonal into waypoints keeps the same total", () => {
  const direct = [point(0, 0), point(6, 6)];
  const split = [point(0, 0), point(1, 1), point(3, 3), point(4, 4), point(6, 6)];
  assert.equal(measurePath(direct, 5).feet, 45);
  assert.equal(measurePath(split, 5).feet, 45);
});

test("route distance includes retracing and honors the arena scale", () => {
  const loop = [point(0, 0), point(1, 1), point(0, 0)];
  assert.equal(measurePath(loop, 5).feet, 15);
  assert.equal(measurePath(loop, 10).feet, 30);
  assert.equal(measurePath(loop, 2.5).feet, 7.5);
  assert.equal(measurePath([], 5).feet, 0);
  assert.equal(measurePath([point(0, 0)], 5).feet, 0);
});

test("ruler endpoints follow the grid under pan and zoom and clamp at the arena edge", () => {
  const view = {left: -50, top: 20, unit: 25, columns: 18, rows: 13};
  assert.deepEqual(rulerPoint({x: -50, y: 20}, view), point(0, 0));
  assert.deepEqual(rulerPoint({x: 0, y: 70}, view), point(2, 2));
  assert.equal(rulerPoint({x: -51, y: 20}, view), null);
  assert.equal(rulerPoint({x: 400, y: 20}, view), null);
  assert.deepEqual(rulerPoint({x: -999, y: 999}, view, true), point(0, 12));
});
