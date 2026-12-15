import test from "node:test";
import assert from "node:assert/strict";
import {reconciliationChoices} from "../battleboard/web/character-reconciliation.js";
const ruleset={id:"mystaria",version:"hpd20-current"};
const ref={source:"reviewed source",character_id:"synthetic",revision:"r1"};
const token={id:"token",name:"Original",mystaria_character_ref:ref,mystaria_stats:{str:10,agility:5},
  hp:{current:5,max:10},mystaria_resources:{shimmer:{current:3,max:10},personal_mana:{current:1,max:3},
  reserves:[{id:"gear.1",kind:"enchantment",label:"Old",max:4,current:2}]}};
function snapshot(extra={}){return {format:"mystaria-battleboard-character-v1",ruleset,
  character_ref:{...ref,revision:"r2"},name:"Original",...extra};}
test("comparison includes only explicit changed profile fields and maxima; unknown is explicit",()=>{
  const raw=snapshot({name:"New",stats:{str:12,agility:null},health:{max:20,current:18},
    personal_mana:{current:2},reserves:[{id:"gear.1",kind:"enchantment",label:"New gear",max:6,current:6}]});
  const result=reconciliationChoices(token,raw,ruleset);
  assert.deepEqual(result.candidates.map(c=>c.id),["name","stats.str","stats.agility","max.health","reserve.gear.1.label","reserve.gear.1.max"]);
  assert.equal(result.candidates[2].after,null);
  assert.equal(result.omitted.length,0);
});
test("comparison never implies reserve creation, removal or kind change",()=>{
  const raw=snapshot({reserves:[{id:"gear.1",kind:"implement",label:"Different kind",max:10},
    {id:"new",kind:"enchantment",label:"New",max:2}]});
  const result=reconciliationChoices(token,raw,ruleset);
  assert.deepEqual(result.candidates,[]);
  assert.equal(result.omitted.length,2);
});
test("comparison rejects wrong source and historical or Pathfinder ruleset",()=>{
  assert.throws(()=>reconciliationChoices(token,snapshot({character_ref:{...ref,character_id:"other"}}),ruleset),/exact imported/);
  assert.throws(()=>reconciliationChoices(token,snapshot({ruleset:{id:"mystaria",version:"old"}}),ruleset),/current Mystaria/);
  assert.throws(()=>reconciliationChoices(token,snapshot(),{id:"pf1e"}),/current Mystaria/);
});
