import assert from "node:assert/strict";
import {test} from "node:test";
import {localGround, sideBounds, sideMarkers, sideTokenText} from "../battleboard/web/side-view.js";

test("equal altitudes share a side-view baseline and retain local ground and support", () => {
  const terrain = [{x: 5, y: 2, width: 4, height: 4, elevation_ft: 20}];
  const sentinel = {name: "Sentinel", x: 6, y: 4, absolute_z_ft: 20, support: "terrain", footprint: {w: 1}};
  const wyvern = {name: "Wyvern", x: 6, y: 9, absolute_z_ft: 20, support: "air", footprint: {w: 2}, height_ft: 10};
  assert.equal(sideTokenText(sentinel, terrain, 5), "Sentinel · 5 ft tall · 20 ft altitude · 0 ft above local ground · Elevated terrain");
  assert.equal(sideTokenText(wyvern, terrain, 5), "Wyvern · 10 ft tall · 20 ft altitude · 20 ft above local ground · Flying");
  const markers = sideMarkers([sentinel, wyvern], {left: 10, top: 10, upper: 30, unit: 20}, 5);
  assert.deepEqual(markers.map(({x, foot}) => [x, foot]), [[130, 50], [130, 50]]);
  assert.deepEqual(markers.map(({height, width}) => [height, width]), [[20, 20], [40, 40]]);
  assert.equal(sideTokenText({...wyvern, kind: "object", hide_name: true}, terrain, 5), "Object · 10 ft tall · 20 ft altitude");
});

test("terrain uses its top-down shape and the highest surface below the token", () => {
  const terrain = [{x: 2, y: 2, width: 4, height: 4, shape: "circle", elevation_ft: -10},
    {x: 3, y: 3, width: 2, height: 2, elevation_ft: -5}];
  assert.equal(localGround({x: 2.1, y: 2.1, absolute_z_ft: 0}, terrain), 0);
  assert.equal(localGround({x: 4, y: 4, absolute_z_ft: -6}, terrain), -10);
  assert.equal(localGround({x: 4, y: 4, absolute_z_ft: -5}, terrain), -5);
});

test("fit includes configured map elevations and tokens beyond the image", () => {
  const arena = {feet_per_square: 5, side_map: {bottom_ft: -30, top_ft: 50}};
  assert.deepEqual(sideBounds({arena, terrain: [], tokens: []}), {bottom: -30, top: 50});
  const tokens = [{absolute_z_ft: 80}], terrain = [{elevation_ft: -40}];
  assert.deepEqual(sideBounds({arena, terrain, tokens}), {bottom: -45, top: 90});
});
