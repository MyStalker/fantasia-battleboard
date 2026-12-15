// Presentation-only workspace state and summaries. No encounter commands:
// docks, focus and panel navigation never spend resources or select actions.
import {usesMystaria,usesPathfinder} from "./rulesets.js";
import {actionBudget} from "./actions.js";
import {allPools} from "./resources.js";

const COMMON_PANELS=["tokens","arena","terrain"];
const MYSTARIA_PANELS=["combatant","actions","statuses","movement","targeting","journal","environment","medium","zones"];
const TOKEN_PANELS=["tokens","combatant","actions","statuses","movement","targeting","environment","journal"];
export function availablePanels(state) {
  if(usesMystaria(state))return [...COMMON_PANELS,...MYSTARIA_PANELS];
  if(usesPathfinder(state))return [...COMMON_PANELS,"effects"];
  return [...COMMON_PANELS];
}
export const panelAvailable=(state,panel)=>availablePanels(state).includes(panel);
export function tokenSelectionPanel(state,current,keepPanel=false) {
  if(!panelAvailable(state,current))return "tokens";
  if(keepPanel)return current;
  return usesMystaria(state)&&TOKEN_PANELS.includes(current)?current:"tokens";
}

export function initialDocks(){return {inspector:true,initiative:false,restore:null};}
export function transitionDocks(current,action,open) {
  if(action==="focus"){
    if(current.restore)return {...current.restore,restore:null};
    return {inspector:false,initiative:false,restore:{inspector:current.inspector,initiative:current.initiative}};
  }
  if(action!=="inspector"&&action!=="initiative")throw new Error("Unknown workspace dock");
  // An explicit dock request while focused leaves focus mode and only opens
  // the requested dock, rather than reopening panes the DM didn't request.
  return {inspector:current.inspector,initiative:current.initiative,
          [action]:open??!current[action],restore:null};
}

export function renderDockVisibility(layout,{inspector,initiative,inspectorToggle,initiativeToggle,focusToggle}) {
  inspector.hidden=!layout.inspector;
  initiative.hidden=!layout.initiative;
  inspectorToggle.setAttribute("aria-expanded",String(layout.inspector));
  initiativeToggle.setAttribute("aria-expanded",String(layout.initiative));
  focusToggle.setAttribute("aria-pressed",String(Boolean(layout.restore)));
  focusToggle.textContent=layout.restore?"Restore panels":"Focus map";
}

const value=v=>v==null?"?":String(v);
function poolChip(id,label,pool){
  const current=pool?.current??null,max=pool?.max??null;
  return {id,label,text:value(current)+"/"+value(max),
    ratio:current!=null&&max!=null&&max>0?Math.max(0,Math.min(1,current/max)):null};
}
export function selectedContext(state,token) {
  if(!token)return {kind:"No selection",pools:[],reserves:0};
  const active=token.id===state?.combat?.turn_token_id&&state?.combat?.round!=null;
  const flags=[token.kind==="object"?"Object":token.player_character===true?"Player character":token.player_character===false?"NPC":"Control unspecified"];
  if(active)flags.push("Active turn");
  if(token.out_of_combat)flags.push("Out of combat");
  if(token.kind==="object")return {kind:flags.join(" · "),pools:token.hp?[poolChip("health",usesPathfinder(state)?"HP":"Health",token.hp)]:[],reserves:0};
  if(usesMystaria(state)){
    const pools=allPools(token);
    return {kind:flags.join(" · "),pools:pools.slice(0,3).map(p=>poolChip(p.id,p.id==="personal_mana"?"Personal mana":p.label,p)),
      reserves:pools.length-3};
  }
  if(usesPathfinder(state))return {kind:flags.join(" · "),pools:[poolChip("health","HP",token.hp),
    {id:"defense",label:"AC",text:value(token.ac),ratio:null}],reserves:0};
  return {kind:flags.join(" · "),pools:[],reserves:0};
}

export function turnContext(state) {
  const combat=state?.combat;
  if(!combat||combat.round==null)return {text:"Combat not started",blocked:false};
  const actor=(state.tokens??[]).find(t=>t.id===combat.turn_token_id);
  let text=`Round ${combat.round} · ${actor?actor.name+"’s turn":"No active turn"}`,blocked=false;
  if(usesMystaria(state)&&actor){
    const budget=actionBudget(state);
    if(budget){
      text+=` · ${budget.remaining} action${budget.remaining===1?"":"s"} remaining`;
      if(budget.blocked||budget.closed){
        text+=budget.closed?" · turn closed":" · decision / action pending";
        blocked=true;
      }
    }else text+=" · action ledger not initialized";
  }
  return {text,blocked};
}

export function renderSelectedContext(container,state,token) {
  const context=selectedContext(state,token),make=(tag,cls,text)=>{
    const el=document.createElement(tag);if(cls)el.className=cls;if(text!==undefined)el.textContent=text;return el;
  };
  const summary=make("p","context-kind",context.kind);
  const chips=make("div","context-pools");
  for(const pool of context.pools){
    const chip=make("div","context-pool");
    chip.dataset.pool=pool.id;
    const label=make("span","context-pool-label",pool.label),number=make("strong","context-pool-value",pool.text);
    chip.append(label,number);
    if(pool.ratio!==null){
      const track=make("span","context-pool-track");
      track.setAttribute("aria-hidden","true");
      const fill=make("span","context-pool-fill");fill.style.width=`${pool.ratio*100}%`;
      track.append(fill);chip.append(track);
    }
    chips.append(chip);
  }
  container.replaceChildren(summary);
  if(context.pools.length)container.append(chips);
  if(context.reserves)container.append(make("p","context-reserves",`${context.reserves} separate equipment / other reserve${context.reserves===1?"":"s"} · inspect in Combatant`));
}
