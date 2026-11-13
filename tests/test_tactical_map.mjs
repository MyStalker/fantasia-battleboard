import assert from "node:assert/strict";
import {test} from "node:test";
import {sightStatus} from "../battleboard/web/tactical-map.js";

test("wall geometry distinguishes cover, full obstruction, and flight above it", () => {
  const source = {x: 1, y: 2, absolute_z_ft: 0, footprint: {w: 1, h: 1}};
  const target = {...source, x: 5};
  const wall = {x: 3, y: 1, width: .1, height: 2, elevation_ft: 0, height_ft: 5, tactical: "wall"};
  assert.equal(sightStatus(source, target, [wall], 5).label, "Sight blocked");
  assert.equal(sightStatus(source, target, [{...wall, height: 1}], 5).label, "Cover");
  assert.equal(sightStatus({...source, absolute_z_ft: 10}, {...target, absolute_z_ft: 10}, [wall], 5).label, "Clear sight");
});
