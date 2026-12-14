import assert from "node:assert/strict";
import {test} from "node:test";
import {describeImpact,describeBurial} from "../battleboard/web/environment.js";
import {namedRestrictions} from "../battleboard/web/statuses.js";

test("impact description separates victim collision, dropped participant and Burial",()=>{
  const result=describeImpact({calculation:{falling_object_fall:{damage:720},velocity_multiplier:2,
      velocity_attack_penalty:-2,commitment_attack_penalty:-2,target_results:[{token_id:"victim",outcome:"cover",
        check_total:17,check_defense:11,raw_damage:120,after_armor:100,damage:50,burial_buildup:375}]},
    routes:[{before:{health:300,shimmer:0},after:{health:250,shimmer:0},note:"Ordinary Health"}],
    awaiting_ruling:false});
  assert.match(result,/Separate falling participant calculation: 720/);
  assert.match(result,/after armor → 50 damage/);
  assert.match(result,/Burial candidate: 375/);
});
test("Buried tier I contributes half movement and two Pressure, tier II blocks ordinary actions",()=>{
  const token={mystaria_statuses:[{severity:1,named_effect:{profile:"buried"}}]};
  assert.deepEqual(namedRestrictions(token),{incapacitated:false,halves:1,pressure:2});
  token.mystaria_statuses[0].severity=2;
  assert.equal(namedRestrictions(token).incapacitated,true);
  token.mystaria_statuses[0].severity=1;
  token.mystaria_statuses.push({severity:1,named_effect:{profile:"freeze"}});
  assert.equal(namedRestrictions(token).halves,2);
  assert.equal(namedRestrictions(token).pressure,4);
});
test("Burial receipt describes persistent thresholds and remaining action budget",()=>{
  const text=describeBurial({reason:"Actual clearance",before:{buildup:300,severity:2},after:{
    buildup:190,severity:1,thresholds:{standard:100,advanced:200}}},
    {hp:{current:100},mystaria_resources:{shimmer:{current:100}}},{hp:{current:100},mystaria_resources:{shimmer:{current:100}}},{remaining:0});
  assert.match(text,/300 → 190/);
  assert.match(text,/no automatic buildup expiry/);
  assert.match(text,/actions remaining: 0/);
});
