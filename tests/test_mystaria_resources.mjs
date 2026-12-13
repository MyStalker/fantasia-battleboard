import assert from "node:assert/strict";
import {test} from "node:test";
import {blankResources,resourceRows,breakThreshold} from "../battleboard/web/resources.js";
import {layoutPlayerLabels} from "../battleboard/web/player-labels.js";

test("native independent bars retain unknown and zero without defaulting capacities",()=>{
  const r=blankResources(), token={hp:{current:0,max:310},mystaria_resources:r};
  r.qualifying_hero=true;r.shimmer.current=310;r.shimmer.max=310;
  r.personal_mana.current=0;r.personal_mana.max=null;
  r.reserves=[{id:"staff",label:"Staff",kind:"implement",current:3,max:9,show_bar:true}];
  const rows=resourceRows(token);
  assert.deepEqual(rows.map(x=>x.id),["health","shimmer","personal_mana","staff"]);
  assert.deepEqual(rows.map(x=>x.ratio),[0,1,null,1/3]);
  assert.equal(rows[2].text,"Mana 0/?");
  assert.equal(breakThreshold(token),317);
  r.health_bar=false;r.shimmer.show_bar=false;
  assert.deepEqual(resourceRows(token).map(x=>x.id),["personal_mana","staff"]);
  assert.deepEqual(resourceRows({hp:token.hp}),[]);
});
test("player labels allocate room only for projected visible reserves",()=>{
  const token={name:"Hero",x:3,y:4,footprint:{w:1,h:1},hp:{current:10,max:20},
    mystaria_resources:{health_bar:true,shimmer:{current:20,max:20,show_bar:true},reserves:[]}};
  const {labels}=layoutPlayerLabels({measureText:text=>({width:text.length*5})},[token],
    {left:0,top:0,unit:20,width:300,height:200});
  assert.deepEqual(labels[0].reserves.map(x=>x.label),["Health","Shimmer"]);
  assert.equal(labels[0].healthHeight,40);
  assert.deepEqual(labels[0].lines,["Hero"]);
});
