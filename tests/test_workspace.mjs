import assert from "node:assert/strict";
import {test} from "node:test";
import {availablePanels,panelAvailable,tokenSelectionPanel,initialDocks,transitionDocks,
  renderDockVisibility,selectedContext,turnContext} from "../battleboard/web/workspace.js";

const mystaria={schema_version:2,ruleset:{id:"mystaria",version:"hpd20-2026-12-12-c8"}};
const pf1e={schema_version:2,ruleset:{id:"pf1e",version:"legacy-1"}};

test("ruleset-aware panel groups preserve every supported panel and never expose PF Effects in Mystaria",()=>{
  assert.deepEqual(new Set(availablePanels(mystaria)),new Set(["tokens","arena","terrain","combatant","actions","statuses","movement","targeting","journal","environment","medium","zones"]));
  for(const state of [pf1e,{schema_version:1}])
    assert.deepEqual(new Set(availablePanels(state)),new Set(["tokens","arena","terrain","effects"]));
  assert.equal(panelAvailable(mystaria,"effects"),false);
  assert.equal(panelAvailable(pf1e,"movement"),false);
  assert.equal(panelAvailable({schema_version:2,ruleset:{id:"mystaria",version:"old"}},"actions"),false);
});

test("token selection preserves Mystaria combat tools and explicit picker selection; wrong ruleset falls back",()=>{
  for(const panel of ["tokens","combatant","actions","statuses","movement","targeting","environment","journal"])
    assert.equal(tokenSelectionPanel(mystaria,panel),panel);
  assert.equal(tokenSelectionPanel(mystaria,"terrain"),"tokens");
  assert.equal(tokenSelectionPanel(mystaria,"terrain",true),"terrain");
  assert.equal(tokenSelectionPanel(pf1e,"effects"),"tokens");
  assert.equal(tokenSelectionPanel(pf1e,"effects",true),"effects");
  assert.equal(tokenSelectionPanel(pf1e,"movement",true),"tokens");
  assert.equal(tokenSelectionPanel(mystaria,"effects",true),"tokens");
});

test("map-focus hides both docks and restores the exact previous layout without mutating it",()=>{
  for(const before of [
    initialDocks(),
    transitionDocks(initialDocks(),"initiative",true),
    transitionDocks(transitionDocks(initialDocks(),"inspector",false),"initiative",true)
  ]){
    const original=structuredClone(before);
    const focused=transitionDocks(before,"focus");
    assert.equal(focused.inspector,false);assert.equal(focused.initiative,false);
    assert.deepEqual(focused.restore,{inspector:before.inspector,initiative:before.initiative});
    assert.deepEqual(transitionDocks(focused,"focus"),before);
    assert.deepEqual(before,original);
  }
});

test("opening an individual dock from focus does not reopen the other or change a draft",()=>{
  const focused=transitionDocks(transitionDocks(initialDocks(),"initiative",true),"focus");
  const inspector=transitionDocks(focused,"inspector");
  assert.deepEqual(inspector,{inspector:true,initiative:false,restore:null});
  const initiative=transitionDocks(focused,"initiative");
  assert.deepEqual(initiative,{inspector:false,initiative:true,restore:null});
  const elem=()=>({hidden:false,attributes:{},textContent:"",setAttribute(k,v){this.attributes[k]=v;}});
  const els={inspector:elem(),initiative:elem(),inspectorToggle:elem(),initiativeToggle:elem(),focusToggle:elem()};
  els.initiative.formDraft={score:"17"};
  els.inspector.activePanel="actions";
  renderDockVisibility(focused,els);
  assert.equal(els.inspector.hidden,true);assert.equal(els.initiative.hidden,true);
  assert.equal(els.focusToggle.attributes["aria-pressed"],"true");
  assert.equal(els.inspectorToggle.attributes["aria-expanded"],"false");
  assert.equal(els.focusToggle.textContent,"Restore panels");
  renderDockVisibility(transitionDocks(focused,"focus"),els);
  assert.equal(els.inspector.hidden,false);assert.equal(els.initiative.hidden,false);
  assert.equal(els.focusToggle.attributes["aria-pressed"],"false");
  assert.equal(els.focusToggle.textContent,"Focus map");
  assert.deepEqual(els.initiative.formDraft,{score:"17"});
  assert.equal(els.inspector.activePanel,"actions");
});

test("private context shows independent Mystaria pools and unknowns, never PF AC in Mystaria",()=>{
  const token={id:"t",player_character:true,ac:99,hp:{current:70,max:100},mystaria_resources:{
    health_bar:true,shimmer:{current:0,max:100},personal_mana:{current:null,max:20},
    reserves:[{id:"implement",kind:"implement",current:2,max:4,label:"Independent"}]}};
  const ctx=selectedContext({...mystaria,combat:{round:2,turn_token_id:"t"}},token);
  assert.equal(ctx.kind,"Player character · Active turn");
  assert.deepEqual(ctx.pools.map(p=>[p.label,p.text,p.ratio]),[["Health","70/100",.7],["Shimmer","0/100",0],["Personal mana","?/20",null]]);
  assert.equal(ctx.reserves,1);
  assert.deepEqual(selectedContext(mystaria,{id:"n",player_character:false}).pools.map(p=>p.text),["?/?","?/?","?/?"]);
  assert.equal(selectedContext(mystaria,null).kind,"No selection");
  assert.deepEqual(selectedContext(pf1e,token).pools.map(p=>[p.label,p.text]),[["HP","70/100"],["AC","99"]]);
  assert.equal(selectedContext(mystaria,{id:"object",kind:"object"}).pools.length,0);
});

test("turn ribbon reports actual initiative and only initialized Mystaria action budgets",()=>{
  assert.deepEqual(turnContext({...mystaria,combat:{round:null,turn_token_id:null}}),{text:"Combat not started",blocked:false});
  const base={...mystaria,tokens:[{id:"actor",name:"Guard"}],combat:{round:3,turn_token_id:"actor"}};
  assert.match(turnContext(base).text,/action ledger not initialized/);
  const turn={round:3,token_id:"actor",prior_actions:0,prior_offensive_attack:false,
    actions:[{kind:"item",spent:true,cost:1,status:"resolved"}],hold:null,closed:false};
  const tracked={...base,mystaria_actions:{turns:[turn]}};
  assert.deepEqual(turnContext(tracked),{text:"Round 3 · Guard’s turn · 1 action remaining",blocked:false});
  const held={...tracked,mystaria_actions:{turns:[{...turn,hold:"DM ruling"}]}};
  assert.equal(turnContext(held).blocked,true);
  assert.match(turnContext(held).text,/decision \/ action pending/);
  assert.equal(turnContext({...pf1e,tokens:base.tokens,combat:base.combat}).text,"Round 3 · Guard’s turn");
});
