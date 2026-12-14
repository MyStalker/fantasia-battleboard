import assert from "node:assert/strict";
import {test} from "node:test";
import {activeActionTurn,actionBudget,commitmentPreview} from "../battleboard/web/actions.js";

test("Quick and Full display canon modifiers and supplied caps",()=>{
  assert.deepEqual(commitmentPreview("quick_attack",5),{cost:1,attackModifier:-2,channelCap:2,channelFraction:.5});
  assert.equal(commitmentPreview("quick_attack",1,true).channelCap,1);
  assert.equal(commitmentPreview("quick_attack",0,true).channelCap,0);
  assert.equal(commitmentPreview("quick_attack",null).channelCap,null);
  assert.deepEqual(commitmentPreview("full_attack",6),{cost:2,attackModifier:0,channelCap:6,channelFraction:1});
  assert.equal(commitmentPreview("item",null),null);
});
test("shared budget, pending/closed flags and legacy empty turns",()=>{
  const state={combat:{round:1,turn_token_id:"actor"}};
  assert.equal(activeActionTurn(state),null);
  assert.equal(actionBudget(state),null);
  const t={round:1,token_id:"actor",prior_actions:0,prior_offensive_attack:false,
    actions:[{kind:"quick_attack",status:"interrupted",spent:true,cost:1}],hold:null,closed:false};
  state.mystaria_actions={enabled:true,turns:[t]};
  state.mystaria_movement={turns:[{round:1,token_id:"actor",movement_actions:1,other_actions:1}]};
  assert.deepEqual(actionBudget(state),{remaining:0,nonmovement:1,movement:1,offensive:true,blocked:true,closed:false});
  t.actions[0].status="cancelled";t.closed=true;
  assert.deepEqual(actionBudget(state),{remaining:0,nonmovement:1,movement:1,offensive:true,blocked:false,closed:true});
});

test("prepared reactions identify earlier spent preparations and the exact held attack",async()=>{
  const {preparedReactions}=await import("../battleboard/web/actions.js");
  const prep={id:"guard",kind:"prepare_defense",status:"resolved",spent:true};
  const attack={id:"strike",kind:"quick_attack",status:"committed",spent:true};
  const turn={round:2,token_id:"npc",hold:null,actions:[attack],closed:false};
  const state={combat:{round:2,turn_token_id:"npc"},tokens:[{id:"npc"},{id:"hero",player_character:true}],
    mystaria_actions:{turns:[{round:1,token_id:"hero",closed:true,actions:[prep]},turn]}};
  const ready=preparedReactions(state);
  assert.equal(ready.attack.id,"strike");
  assert.equal(ready.candidates[0].token.id,"hero");
  prep.reaction={status:"pending"};turn.hold="Prepared defense reaction pending";
  assert.equal(preparedReactions(state).candidates.length,0);
  assert.equal(preparedReactions(state).pending.action.id,"guard");
  prep.reaction.status="resolved";turn.hold=null;
  assert.equal(preparedReactions(state).pending,undefined);
  assert.equal(preparedReactions(state).candidates.length,0);
});
