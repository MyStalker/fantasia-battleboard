import test from "node:test";
import assert from "node:assert/strict";
import {summarizeEvent,formatDMHandoff,sameScope,handoffReviewMatches,createMechanicalHistoryPanel} from "../battleboard/web/mechanical-history.js";

const scope={encounter_id:"synthetic",revision:3};
const id="a".repeat(64),digest="b".repeat(64);
const token={id:"hero",name:"Synthetic Hero",x:2,y:3,absolute_z_ft:0,hp:{current:70,max:100},
  mystaria_resources:{shimmer:{current:50,max:100,state:"active"},personal_mana:{current:null,max:20},
  reserves:[{id:"gem",label:"Gem",current:2,max:4}]}};
const attackEvent={revision:3,from_revision:2,type:"batch",operations:[{type:"resolve_mystaria_direct_attack"},{type:"advance_mystaria_turn"}],
  changes:{combat:{before:{round:1,turn_token_id:"npc"},after:{round:1,turn_token_id:"hero"}},
    direct_attacks:[{token_id:"npc",target_token_id:"hero",inputs:{d20:18},calculation:{hit:true,critical:false,attack_total:21,defense:16,damage:25},damage_mode:"automatic",route:"active_shimmer",before:{health:70,shimmer:50,guard_state:"active"},after:{health:70,shimmer:25,guard_state:"active"},awaiting_ruling:false}],
    tokens:[{id:"hero",before:token,after:{...token,mystaria_resources:{...token.mystaria_resources,shimmer:{current:25,max:100,state:"active"}}}}],
    mystaria_actions:{events:[{sequence:2,token_id:"npc",kind:"resolved",action_id:"a",reason:"Reviewed synthetic attack"}],after:{current_turn:{token_id:"hero",remaining_actions:2,blocked:false}}}}};
const doc={encounter_id:scope.encounter_id,after_revision:0,through_revision:scope.revision,handoff_id:id,previous_handoff_id:null,
  combat:{round:1,turn_token_id:"hero"},events:[attackEvent],tokens:[{...token,mystaria_statuses:[{name:"Burning",buildup:5,severity:1}]}],
  movement:{current_turn:{token_id:"hero",spent_ft:5,remaining_ft:25}},status_exceptions:[{token_id:"hero",toxicity:{toxicity:12,severity:0}}]};
const preview={status:"preview",document:doc,preview_digest:digest};

test("compact event summary distinguishes exact calculated damage from actual separate resource changes",()=>{
  const text=summarizeEvent(attackEvent).join("\n");
  assert.match(text,/Round 1 · npc → Round 1 · hero/);
  assert.match(text,/npc → hero: hit; d20 18, attack total 21 vs 16; calculated damage 25/);
  assert.match(text,/Shimmer 50\/100 → 25\/100/);
  assert.doesNotMatch(text,/Health.*→/);
  assert.match(text,/receipt changes: shimmer 50 → 25/);
  assert.match(text,/Action #2 · npc · resolved/);
  assert.match(summarizeEvent({type:"batch",changes:{resource_events:[{token_id:"hero",type:"adjust_mystaria_resource",changes:[{resource_id:"personal_mana",before:{current:5,max:10},after:{current:3,max:10}}],reason:"Actual expenditure"}]}}).join(" "),/personal_mana 5\/10 → 3\/10/);
  assert.match(text,/Ordered operations: resolve mystaria direct attack → advance mystaria turn/);
  const unknown={...attackEvent,changes:{direct_attacks:[{...attackEvent.changes.direct_attacks[0],calculation:{hit:true,damage:null},awaiting_ruling:true}]}};
  assert.match(summarizeEvent(unknown).join(" "),/calculated damage \?.*awaiting DM ruling/);
  assert.match(summarizeEvent({type:"undo",restored_revision:1,operations:[],changes:{}})[0],/Compensating undo: restored revision 1/);
  assert.deepEqual(summarizeEvent({type:"recover",incomplete:"Lost event range"}),["Coverage gap: Lost event range"]);
  assert.match(summarizeEvent(attackEvent,1).at(-1),/more summary lines/);
});

test("confirmed report carries exact ID, coverage, boundary, independent pools and no implied player sharing",()=>{
  const text=formatDMHandoff(doc);
  assert.match(text,/DM-only mechanical handoff/);
  assert.match(formatDMHandoff(doc,{confirmed:false}),/Proposed DM-only handoff — not confirmed/);
  assert.match(text,/Not player-facing narration/);
  assert.match(text,new RegExp(id));
  assert.match(text,/Coverage: after revision 0 through 3 \(inclusive\)/);
  assert.match(text,/Revision 3 \(batch\)/);
  assert.match(text,/Health 70\/100; Shimmer 50\/100; Personal mana \?\/20; Gem 2\/4/);
  assert.match(text,/Burning buildup 5, severity 1/);
  assert.match(text,/Toxicity 12, severity 0/);
  assert.match(text,/Movement:|Tracked movement: hero · 5 ft spent · 25 ft remaining/);
  assert.equal(sameScope(scope,{encounter_id:"synthetic",revision:3}),true);
  assert.equal(sameScope(scope,{encounter_id:"different",revision:3}),false);
  assert.equal(handoffReviewMatches(scope,0,preview),true);
  assert.equal(handoffReviewMatches({...scope,revision:4},0,preview),false);
  assert.equal(handoffReviewMatches(scope,1,preview),false);
  assert.equal(handoffReviewMatches(scope,0,{...preview,preview_digest:"wrong"}),false);
});

class Element {
  constructor(){this.textContent="";this.children=[];this.events={};this._value="";this.checked=false;this.disabled=false;this.hidden=false;
    this.classList={add(){},toggle(){}};this.elements={};}
  get value(){return this._value;}
  set value(v){this._value=String(v);}
  get valueAsNumber(){return this.value===""?NaN:Number(this.value);}
  append(...items){this.children.push(...items)}
  replaceChildren(...items){this.children=items}
  addEventListener(type,fn){this.events[type]=fn}
  async emit(type){return this.events[type]?.({preventDefault(){}});}
}
function harness(request){
  const saved=globalThis.document,map=new Map();
  const get=id=>{if(!map.has(id))map.set(id,new Element());return map.get(id);};
  get("journal-page-form").elements.after_revision=new Element();
  const form=get("handoff-form");
  form.elements.after_revision=new Element();form.elements.baseline_reviewed=new Element();
  get("handoff-record-form").elements.handoff_id=new Element();
  globalThis.document={getElementById:get,createElement:()=>new Element()};
  const render=createMechanicalHistoryPanel({request});
  return {get,form,render,restore:()=>{if(saved===undefined)delete globalThis.document;else globalThis.document=saved;}};
}
const flush=()=>new Promise(resolve=>setImmediate(resolve));
const board=revision=>({encounter_id:"synthetic",revision,ruleset:{id:"mystaria",version:"hpd20-current"}});
const page=(body,entries=[])=>({encounter_id:body.encounter_id,revision:body.expected_revision,after_revision:body.after_revision,
  earliest_cursor:0,next_after_revision:body.expected_revision,has_more:false,complete:true,gaps:[],events:entries});
const status=(body,latest=null)=>({encounter_id:body.encounter_id,revision:body.expected_revision,earliest_cursor:0,
  boundary:{kind:"player_decision",eligible:true,token_name:"Synthetic Hero"},last_confirmed:latest});

test("editor journal validates fresh approval, discards a stale preview and uses identical confirmed package",async()=>{
  const calls=[];let last=null,confirmedDoc=null;
  const h=harness(async(path,body)=>{
    calls.push({path,body});
    if(path==="/api/mechanical-events")return page(body,[attackEvent]);
    if(path==="/api/handoff-status")return status(body,last);
    if(path==="/api/mechanical-handoff"&&body.preview_only)return {...preview,document:{...doc,through_revision:body.expected_revision,after_revision:body.after_revision}};
    if(path==="/api/mechanical-handoff"){
      confirmedDoc={...doc,through_revision:body.expected_revision,after_revision:body.after_revision};
      last={handoff_id:id,through_revision:body.expected_revision,after_revision:body.after_revision};
      return {status:"confirmed",handoff_id:id,through_revision:body.expected_revision};
    }
    if(path==="/api/handoff-record")return {encounter_id:body.encounter_id,revision:body.expected_revision,record:{version:1,document:confirmedDoc,preview_digest:digest}};
    throw Error("unexpected path");
  });
  try{
    h.render(board(3),true);await flush();
    assert.equal(h.get("handoff-confirm").disabled,true);
    assert.equal(h.get("handoff-preview").disabled,false);
    await h.form.emit("submit");
    assert.equal(h.get("handoff-confirm").disabled,false);
    h.render(board(4),true);await flush();
    assert.equal(h.get("handoff-confirm").disabled,true);
    await h.get("handoff-confirm").emit("click");
    assert.equal(calls.filter(c=>c.path==="/api/mechanical-handoff"&&c.body.preview_only===false).length,0);
    // Initial nonzero cursor must be explicitly reviewed.
    h.form.elements.after_revision.value=1;await h.form.elements.after_revision.emit("input");
    assert.equal(h.get("handoff-preview").disabled,true);
    h.form.elements.baseline_reviewed.checked=true;await h.form.elements.baseline_reviewed.emit("change");
    assert.equal(h.get("handoff-preview").disabled,false);
    await h.form.emit("submit");
    assert.equal(h.get("handoff-confirm").disabled,false);
    await h.get("handoff-confirm").emit("click");
    const applied=calls.find(c=>c.path==="/api/mechanical-handoff"&&c.body.preview_only===false).body;
    assert.equal(applied.expected_revision,4);
    assert.equal(applied.after_revision,1);
    assert.equal(applied.preview_digest,digest);
    assert.equal(applied.dm_confirmed,true);
    assert.equal(applied.baseline_reviewed,true);
    assert.equal(h.get("handoff-download").disabled,false);
    assert.equal(h.get("handoff-record-panel").open,true);
    assert.equal(h.get("handoff-copy").disabled,false);
    assert.match(h.get("handoff-record-report").textContent,/after revision 1 through 4/);
    h.get("handoff-record-form").elements.handoff_id.value="different";
    await h.get("handoff-record-form").elements.handoff_id.emit("input");
    assert.equal(h.get("handoff-copy").disabled,true);
    assert.equal(h.get("handoff-download").disabled,true);
  }finally{h.restore();}
});

test("late journal response from a prior revision cannot replace the current page",async()=>{
  let resolveOld;
  const h=harness(async(path,body)=>{
    if(path==="/api/handoff-status")return status(body);
    if(path==="/api/mechanical-events"&&body.expected_revision===3)
      return new Promise(resolve=>{resolveOld=()=>resolve(page(body,[attackEvent]));});
    return page(body,[]);
  });
  try{
    h.render(board(3),true);await flush();
    h.render(board(4),true);await flush();
    assert.match(h.get("journal-page-note").textContent,/Board revision 4/);
    resolveOld();await flush();
    assert.match(h.get("journal-page-note").textContent,/Board revision 4/);
  }finally{h.restore();}
});
