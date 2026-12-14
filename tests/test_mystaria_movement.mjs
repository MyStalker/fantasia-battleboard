import assert from "node:assert/strict";
import {test} from "node:test";
import {activeMovement, parseWaypoints, geometricLength, describeTraversal} from "../battleboard/web/movement.js";

test("movement input uses ordered explicit XYZ waypoints", () => {
  const points = parseWaypoints("2.5, 3.5, 0\n5.5, 7.5, 0\n5.5, 7.5, 10");
  assert.equal(geometricLength(points, 5), 35);
  assert.throws(() => parseWaypoints("2, 3"));
  assert.throws(() => parseWaypoints("1, 2, Infinity"));
  assert.throws(() => parseWaypoints("1,,3"));
  assert.throws(() => parseWaypoints(""));
});
test("only the active round/token budget is displayed", () => {
  const state = {combat: {round: 2, turn_token_id:"hero"}, mystaria_movement: {turns: [
    {round:1, token_id:"hero", spent_ft:30}, {round:2, token_id:"enemy", spent_ft:10},
    {round:2, token_id:"hero", spent_ft:5}
  ]}};
  assert.equal(activeMovement(state).spent_ft, 5);
  state.combat.round = 1;
  assert.equal(activeMovement(state).spent_ft, 30);
  state.combat.round = 3;
  assert.equal(activeMovement(state), null);
});

test("private path report distinguishes water, restricted terrain and unknowns", () => {
  const report = describeTraversal({geometric_ft:10,configured_walk_cost_ft:null,teleport_destination_only:true,
    terrain_contacts:[{terrain_id:"pool",category:"water",segments:[{contact:"unknown_vertical_extent"}]}],
    water_positions:[{terrain_id:"pool",start:null,destination:{relation:"unknown_bed",surface_ft:0,bed_ft:null,entire_footprint_in_water_region:false}}],
    body_contacts:[{token_id:"target",segments:[{contact:"volume_overlap"}]}],
    configured_restrictions:["wall"],review_required:["DM water"]}, n=>n+" ft");
  assert.match(report,/teleport destination only/);
  assert.match(report,/bed unknown/);
  assert.match(report,/partial footprint/);
  assert.match(report,/Body target/);
  assert.match(report,/Configured restriction: wall/);
  assert.doesNotMatch(report,/Configured planar cost/);
});
