import {advancedSummary} from "./advanced-status.js";
import {exceptionSummary} from "./exception-status.js";
import {namedRestrictions} from "./statuses.js";
import {activeMovement} from "./movement.js";

export function activeActionTurn(state) {
  const c=state?.combat;
  return state?.mystaria_actions?.turns.find(t=>t.round===c?.round && t.token_id===c?.turn_token_id)??null;
}
export const isOffense=a=>a.kind==="quick_attack"||a.kind==="full_attack";
export const isPending=a=>["proposed","committed","interrupted"].includes(a.status);
export function actionBudget(state) {
  const t=activeActionTurn(state), movement=activeMovement(state);
  if(!t)return null;
  const used=t.prior_actions+t.actions.filter(a=>a.spent).reduce((n,a)=>n+a.cost,0);
  return {remaining:t.closed?0:2-used-(movement?.movement_actions??0), nonmovement:used,
    movement:movement?.movement_actions??0,offensive:t.prior_offensive_attack||t.actions.some(a=>a.spent&&isOffense(a)),
    blocked:!!t.hold||t.actions.some(isPending),closed:t.closed};
}
export function commitmentPreview(kind,full,minimum=false) {
  if (kind!=="quick_attack"&&kind!=="full_attack") return null;
  const quick=kind==="quick_attack";
  const cap=full==null?null:Math.max(quick&&minimum&&full>=1?1:0,Math.floor(full*(quick ? 0.5 : 1)));
  return {cost:quick?1:2,attackModifier:quick?-2:0,channelCap:cap,channelFraction:quick ? 0.5 : 1};
}

export function preparedReactions(state) {
  const active=activeActionTurn(state);
  const attack=active?.actions.find(a=>isOffense(a)&&a.status==="committed");
  const all=(state?.mystaria_actions?.turns??[]).flatMap(t=>t.actions
    .filter(a=>a.kind==="prepare_defense"&&a.status==="resolved"&&a.spent)
    .map(a=>({turn:t,action:a,token:state.tokens.find(token=>token.id===t.token_id)})));
  return {attack,pending:all.find(r=>r.action.reaction?.status==="pending"),
    candidates:attack&&!active.hold?all.filter(r=>r.token&&r.token.kind!=="object"&&!r.token.out_of_combat&&r.token.mystaria_resources?.unconscious!==true&&!namedRestrictions(r.token).incapacitated&&
      r.turn.closed&&r.turn.token_id!==active.token_id&&r.turn.round<=active.round&&!r.action.reaction):[]};
}

const el=id=>document.getElementById(id);
const value=e=>e.value===""?null:e.valueAsNumber;
const transitionButtons={proposed:["committed","cancelled"],committed:["resolved","interrupted","cancelled"],interrupted:["committed","resolved","cancelled"]};

export function createActionsPanel({change,markDraft}) {
  const begin=el("actions-begin-form"), proposal=el("actions-propose-form"), hold=el("actions-hold-form");
  const trigger=el("prepared-trigger-form"), resolve=el("prepared-resolve-form");
  let state, actor, reactions;
  function reactionFields(record) {
    return {token_id:record.turn.token_id,preparation_round:record.turn.round,preparation_action_id:record.action.id};
  }
  trigger.onsubmit=e=>{e.preventDefault();const r=reactions.candidates[Number(trigger.elements.preparation.value)];
    if(!r||!reactions.attack)return;
    change([{type:"trigger_mystaria_prepared_defense",dm_confirmed:true,...reactionFields(r),
      attacker_token_id:actor.id,attack_action_id:reactions.attack.id,reason:trigger.elements.reason.value.trim()}],
      "Prepared defense · attack paused",state.revision);};
  resolve.onsubmit=e=>{e.preventDefault();const r=reactions.pending;if(!r)return;
    change([{type:"resolve_mystaria_prepared_defense",dm_confirmed:true,...reactionFields(r),
      outcome:resolve.elements.outcome.value,player_decision_complete:resolve.elements.player_complete.checked,
      reason:resolve.elements.reason.value.trim()}],"Prepared defense adjudicated · attack released",state.revision);};
  for(const f of [trigger,resolve])f.addEventListener("input",markDraft);
  function send(type,fields,msg) {
    if(!actor)return;
    return change([{type,token_id:actor.id,dm_confirmed:true,...fields}],msg,state.revision);
  }
  function updateProposal(){
    const x=proposal.elements, kind=x.kind.value;
    const preview=commitmentPreview(kind,value(x.full_channel_limit),x.minimum_one_mp.checked);
    x.cost.disabled=!!preview;
    if(preview)x.cost.value=preview.cost;
    el("action-channel-fields").hidden=!preview;
    x.full_channel_limit.disabled=!preview;
    x.minimum_one_mp.disabled=kind!=="quick_attack";
    el("action-trigger-field").hidden=kind!=="prepare_defense";
    x.trigger.disabled=kind!=="prepare_defense";x.trigger.required=kind==="prepare_defense";
    el("action-commitment-preview").textContent=preview?
      `Attack modifier: ${preview.attackModifier}; ${preview.channelFraction*100}% applicable Channel Limit${preview.channelCap==null?" (unknown)":` · ${preview.channelCap} MP maximum for this commitment`}. Ordinary weapon damage unchanged.`:
      "DM enters the approved nonoffensive action cost.";
  }
  for(const f of [begin,proposal,hold])f.addEventListener("input",markDraft);
  proposal.addEventListener("input",updateProposal);
  begin.onsubmit=e=>{e.preventDefault();const x=begin.elements;
    send("begin_mystaria_action_turn",{prior_actions:value(x.prior_actions),prior_offensive_attack:x.prior_offensive_attack.value==="yes",reason:x.reason.value.trim()},"Action turn initialized");};
  proposal.onsubmit=e=>{e.preventDefault();const x=proposal.elements,kind=x.kind.value;
    send("propose_mystaria_action",{action:{id:crypto.randomUUID(),kind,cost:value(x.cost),description:x.description.value.trim(),
      trigger:kind==="prepare_defense"?x.trigger.value.trim():null,full_channel_limit:isOffense({kind})?value(x.full_channel_limit):null,
      minimum_one_mp:kind==="quick_attack"&&x.minimum_one_mp.checked}},"Action proposed; nothing spent");};
  hold.onsubmit=e=>{e.preventDefault();send("set_mystaria_turn_hold",{hold:hold.elements.hold.value.trim(),reason:"DM recorded unresolved decision/reaction"},"Turn held");};
  el("actions-clear-hold").onclick=()=>send("set_mystaria_turn_hold",{hold:null,reason:"DM confirmed decision/reaction complete"},"Hold cleared");
  el("action-transition-note").addEventListener("input",markDraft);
  return function render(s){
    state=s;actor=s.tokens.find(t=>t.id===s.combat.turn_token_id);
    reactions=preparedReactions(s);
    trigger.hidden=!reactions.candidates.length||!!reactions.pending;
    trigger.elements.preparation.replaceChildren(...reactions.candidates.map((r,i)=>new Option(
      `${r.token.name} · round ${r.turn.round} · ${r.action.description} · trigger: ${r.action.trigger}`,i)));
    trigger.elements.reason.value="";
    resolve.hidden=!reactions.pending;
    resolve.elements.reason.value="";
    resolve.elements.player_complete.checked=false;
    resolve.elements.player_complete.required=!!reactions.pending?.token?.player_character;
    el("prepared-pending").textContent=reactions.pending?
      `${reactions.pending.token?.name??reactions.pending.turn.token_id}: ${reactions.pending.action.description} · ${reactions.pending.action.reaction.trigger_reason}`:
      (!reactions.candidates.length?"No unadjudicated preparation listed for this committed attack.":"Select only a currently eligible trigger.");
    const t=activeActionTurn(s), b=actionBudget(s), m=activeMovement(s);
    el("actions-active").textContent=actor?`Round ${s.combat.round} · ${actor.name}`:"Start combat using Initiative, or select the active initiative entry.";
    el("actions-budget").textContent=b?`${b.remaining} / 2 actions remaining · ${b.movement} movement · ${b.nonmovement} other · offensive commitment ${b.offensive?"spent":"available"}${b.closed?" · Closed":""}`:
      "No tracked action turn yet. An existing turn must be adopted with prior spending classified; new combat started through Initiative tracks automatically.";
    begin.hidden=!actor||!!t;
    if(actor&&!t){begin.elements.prior_actions.value=m?.other_actions??0;begin.elements.prior_actions.readOnly=!!m;begin.elements.prior_offensive_attack.value="";begin.elements.reason.value="";}
    const needsReview=advancedSummary(actor,s).awaiting;
    const tox=exceptionSummary(actor).toxicity;
    const needsToxicity=!!tox&&(tox.tick==null||tox.tick>0)&&!actor?.mystaria_toxicity?.reviewed_turns.includes(s.combat.round);
    el("actions-review-status").hidden=!needsReview&&!needsToxicity;
    el("actions-review-status").textContent=needsReview?"Review affected status turn":"Review Toxicity end-turn damage";
    const awake=(actor?.mystaria_resources?.unconscious!==true)&&!namedRestrictions(actor).incapacitated&&!needsReview;
    proposal.hidden=!t||b.closed||b.blocked||!awake||b.remaining===0;
    if(!proposal.hidden){
      proposal.elements.kind.value=b.offensive?"item":"quick_attack";
      proposal.elements.kind.querySelector('[value="quick_attack"]').disabled=b.offensive||b.remaining<1;
      proposal.elements.kind.querySelector('[value="full_attack"]').disabled=b.offensive||b.remaining<2;
      proposal.elements.description.value="";proposal.elements.trigger.value="";
      proposal.elements.full_channel_limit.value="";proposal.elements.minimum_one_mp.checked=false;proposal.elements.cost.value=1;updateProposal();
    }
    hold.hidden=!t||b.closed||!!t.hold;
    hold.elements.hold.value="";
    el("actions-hold-status").textContent=t?.hold?`Paused: ${t.hold}`:b?.blocked?"Finish the unresolved action before advancing.":"";
    el("actions-clear-hold").hidden=!t?.hold||!!reactions.pending;
    el("action-transition-note").value="";
    const list=el("action-records");list.replaceChildren();
    for(const a of t?.actions??[]){
      const row=document.createElement("li"),title=document.createElement("strong");
      title.textContent=`${a.description} · ${a.status} · ${a.cost} action(s)${a.spent?" spent":""}`;row.append(title);
      const p=document.createElement("p"), preview=commitmentPreview(a.kind,a.full_channel_limit,a.minimum_one_mp);
      p.textContent=[a.trigger?`Prepared trigger: ${a.trigger}`:"", preview?`Attack ${preview.attackModifier} · CL ${preview.channelCap==null?`${preview.channelFraction*100}% (unknown)`:preview.channelCap}`:""].filter(Boolean).join(" · ");
      if(p.textContent)row.append(p);
      if(!t.closed)for(const status of transitionButtons[a.status]??[]){
        const btn=document.createElement("button");btn.type="button";
        btn.textContent={committed:a.spent?"Resume":"Commit",resolved:"Resolve (manual)",interrupted:"Interrupt",cancelled:"Cancel"}[status];
        btn.disabled=!!reactions.pending||status==="committed"&&(!awake||!!t.hold);
        btn.onclick=()=>send("transition_mystaria_action",{action_id:a.id,status,reason:el("action-transition-note").value.trim()||`DM marked ${status}`},`Action ${status}`);
        row.append(btn);
      }
      list.append(row);
    }
    const last=s.mystaria_actions?.events.at(-1);
    el("action-latest-event").textContent=last?`Latest action event: ${last.kind} · ${last.reason}`:"";
  };
}
