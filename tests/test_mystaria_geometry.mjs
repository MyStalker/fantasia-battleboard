import assert from "node:assert/strict";
import {test} from "node:test";
import {measureBodyGeometry, waterBed} from "../battleboard/web/geometry.js";
import {localGround, sideBounds, sideTokenText} from "../battleboard/web/side-view.js";
import {regionColor} from "../battleboard/web/renderer.js";

const arena = {width_squares: 18, height_squares: 13, feet_per_square: 5};
const token = (z, fields = {}) => ({x: 3.5, y: 3.5, footprint: {w: 1, h: 1}, absolute_z_ft: z, height_ft: 5, ...fields});
const lake = {x: 1, y: 1, width: 5, height: 5, elevation_ft: 0,
  terrain_properties: {category: "deep_water", water_depth_ft: 15}};

test("geometry measures actual stacked volumes, not PF diagonals or default reach", () => {
  const diver = token(-10), walker = token(10), flyer = token(20);
  assert.equal(measureBodyGeometry(diver, walker, arena).bodyGapFeet, 15);
  assert.equal(measureBodyGeometry(walker, flyer, arena).bodyGapFeet, 5);
  assert.equal(measureBodyGeometry(diver, flyer, arena).bodyOverlap, false);
  assert.equal(measureBodyGeometry(diver, token(-9), arena).bodyOverlap, true);
  const unknown = measureBodyGeometry(token(20, {height_ft: null}), diver, arena);
  assert.equal(unknown.spatialFeet, 30);
  assert.equal(unknown.elevationFeet, -30);
  assert.equal(unknown.bodyGapFeet, null);
  const diagonal = measureBodyGeometry(walker, token(10, {x: 6.5, y: 7.5}), arena);
  assert.equal(diagonal.feet, 25);
  assert.equal(diagonal.measurement, "geometric_only");
});

test("water bed, surface and a platform above it stay distinct", () => {
  const bridge = {...lake, elevation_ft: 10, terrain_properties: {category: "platform"}};
  assert.equal(waterBed(lake), -15);
  assert.equal(localGround(token(-10), [lake, bridge]), -15);
  assert.equal(localGround(token(10), [lake, bridge]), 10);
  assert.ok(sideBounds({arena, terrain: [lake, bridge], tokens: []}).bottom <= -15);
  assert.equal(regionColor(lake), "#377bac");
  assert.match(sideTokenText(token(-10, {support: "submerged", name: "Diver"}), [lake, bridge], 5), /Submerged/);
  const unknown = {...lake, terrain_properties: {category: "shallow_water", water_depth_ft: null}};
  assert.equal(waterBed(unknown), null);
  assert.equal(localGround(token(-1), [unknown]), null);
  assert.match(sideTokenText(token(-1, {support: "swimming", name: "Swimmer"}), [unknown], 5), /Local ground unknown/);
});
test("temporary zones extend side-view bounds without becoming supporting terrain", () => {
  const state={arena:{width_squares:18,height_squares:13,feet_per_square:5},terrain:[],tokens:[],
    mystaria_zones:[{id:"zone",x:1,y:1,width:2,height:2,elevation_ft:50,height_ft:20}]};
  assert.equal(sideBounds(state).top,75);
  assert.equal(localGround(token(55),state.terrain),0);
});
