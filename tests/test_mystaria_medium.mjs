import assert from "node:assert/strict";
import {test} from "node:test";
import {parseMediumTiles,describeMediumChange} from "../battleboard/web/medium.js";
test("managed media coordinates are whole unique tiles",()=>{
  assert.deepEqual(parseMediumTiles("4,5\n6, 7"),[[4,5],[6,7]]);
  assert.throws(()=>parseMediumTiles("1,5\n1,5"));
  assert.throws(()=>parseMediumTiles("1.5,5"));
  assert.throws(()=>parseMediumTiles("1,"));
});
test("material preview reports phases and open Burning timing",()=>{
  const tile={id:"a",x:4,y:5,visibility:{terrain:"dm"},mystaria_medium:{phase:"fire",ash_age_seconds:null}};
  const before={terrain:[tile]},after={terrain:[{...tile,mystaria_medium:{phase:"hot_ash",ash_age_seconds:0}}],tokens:[]};
  assert.match(describeMediumChange(before,after),/fire → hot ash \(0s\)/);
  after.mystaria_medium_log=[{kind:"expose",amount:40,token_id:"t"}];
  after.tokens=[{id:"t",name:"Synthetic",mystaria_statuses:[{id:"burning",name:"Burning",buildup:120,severity:1,named_effect:{burning_next:null}}]}];
  assert.match(describeMediumChange(before,after),/Review the next Burning tick phase/);
});
