import assert from "node:assert/strict";
import {test} from "node:test";
import {exceptionSummary,exceptionBadges,buildExceptionOperation} from "../battleboard/web/exception-status.js";
test("Toxicity severity follows ordinary Health and Afterglow, no static threshold",()=>{
  const t={id:"t",hp:{current:100,max:100},mystaria_resources:{qualifying_hero:true},mystaria_toxicity:{active:[{amount:60}],residual:50,afterglow:{points:20}}};
  assert.equal(exceptionSummary(t).toxicity.effective,90);assert.equal(exceptionSummary(t).toxicity.severity,0);
  t.hp.current=40;assert.equal(exceptionSummary(t).toxicity.severity,2);assert.equal(exceptionSummary(t).toxicity.tick,10);
  assert.equal(exceptionBadges(t)[0].name,"Toxicity II");
});
test("Sleep and an open Hex coma guard ordinary actions independently",()=>{
  assert.equal(exceptionSummary({mystaria_psychic:[{profile:"sleep",severity:1}]}).incapacitated,true);
  assert.equal(exceptionSummary({mystaria_hex:{stage:1,crisis:{open:true}}}).incapacitated,true);
  assert.equal(exceptionSummary({mystaria_psychic:[{profile:"charm",severity:2}]}).incapacitated,false);
});
test("tick and explicit mental release commands preserve unknowns and actual units",()=>{
  const t={id:"t"};
  const tick=buildExceptionOperation("toxicity","tick",t,{reason:"DM preview",damage_hp:"",damage_mode:"automatic"});
  assert.equal(tick.inputs.damage_hp,null);
  const release=buildExceptionOperation("psychic","release",t,{reason:"DM release",profile:"sleep",unit:"seconds",duration:"60",extended:false});
  assert.deepEqual(release.inputs.duration,{unit:"seconds",remaining:60});
  assert.equal(release.inputs.extended,false);
});
