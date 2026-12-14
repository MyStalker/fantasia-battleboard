import assert from "node:assert/strict";
import {test} from "node:test";
import {advancedSummary,turnModes} from "../battleboard/web/advanced-status.js";
const make=(profile,severity,buildup,remaining=0,deafened=false,reviews=[])=>({name:profile,severity,buildup,thresholds:{standard:100,advanced:200},advanced_effect:{profile,turns_remaining:remaining,deafened,reviews}});
test("status summary exposes unrounded ER, sonic pressure and sensors separately",()=>{
  const t={id:"t",hp:{current:100,max:100},mystaria_resources:{qualifying_hero:false},mystaria_stats:{energy_resistance:101},mystaria_statuses:[make("erosion",1,100),make("sonic",0,50)]};
  const a=advancedSummary(t);
  assert.equal(a.er,75.75);assert.equal(a.sensors,true);assert.equal(a.pressure,0);
  t.mystaria_statuses[1]=make("sonic",2,0,0,true);
  assert.equal(advancedSummary(t).pressure,2);assert.equal(advancedSummary(t).sensors,false);
});
test("review modes fit actual trigger, no inferred paralysis",()=>{
  const t={id:"t",mystaria_statuses:[make("lightning",2,0,3)]};
  const s={combat:{round:1,turn_token_id:"t"}};
  assert.equal(advancedSummary(t,s).awaiting,true);
  assert.deepEqual(turnModes(t.mystaria_statuses[0]).map(x=>x[0]),["blocked","defer"]);
  t.mystaria_statuses[0].advanced_effect.turns_remaining=2;
  assert.ok(turnModes(t.mystaria_statuses[0]).some(x=>x[0]==="manual"));
  t.mystaria_statuses[0].advanced_effect.reviews=[{round:1,mode:"blocked",complete:false}];
  assert.equal(advancedSummary(t,s).awaiting,false);
  assert.equal(advancedSummary(t,s).blocked,true);
});
