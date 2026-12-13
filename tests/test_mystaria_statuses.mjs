import assert from "node:assert/strict";
import {test} from "node:test";
import {statusText} from "../battleboard/web/statuses.js";
import {tokenConditions} from "../battleboard/web/conditions.js";

test("status text reports independent deadlines and carried-clock review", () => {
  const text = statusText({name:"Freeze", severity:2, buildup:150, visibility:"dm", source:"Cold",
    thresholds:{standard:50, advanced:100}, buildup_due_round:4, active_due_round:8, clock_review:true}, 4);
  assert.match(text, /Advanced · 150 buildup/);
  assert.match(text, /buildup review round 4 · review now · active review round 8/);
  assert.match(text, /Review carried clocks/);
});
test("only active statuses become map badges and existing conditions remain", () => {
  assert.deepEqual(tokenConditions({conditions:["Prone"], mystaria_statuses:[
    {name:"Freeze",severity:2}, {name:"Burning",severity:0}]}), ["Prone", {name:"Freeze II",icon:"sparkle"}]);
  assert.deepEqual(tokenConditions({conditions:["Prone"]}), ["Prone"]);
});
