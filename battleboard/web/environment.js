import {activeActionTurn,isOffense,actionBudget} from "./actions.js";

const el=id=>document.getElementById(id);
const value=e=>e.value===""?null:e.valueAsNumber;
const node=(tag,text)=>{const e=document.createElement(tag);if(text!=null)e.textContent=text;return e;};
const label=(title,input)=>{const e=node("label",title);e.append(input);return e;};
const input=(name,type,min,step)=>{const e=node("input");e.type=type;e.name=name;e.required=true;if(min!=null)e.min=min;if(step!=null)e.step=step;return e;};
const select=(name,choices)=>{const e=node("select");e.name=name;e.required=true;setOptions(e,choices);return e;};
function setOptions(e,choices,preferred=e.value){
  e.replaceChildren(...choices.map(([v,t])=>new Option(t,v)));
  if(choices.some(([v])=>v===preferred))e.value=preferred;
}
const field=(id,on)=>{el(id).hidden=!on;el(id).disabled=!on;};
const control=(row,name)=>row.querySelector(`[name="${name}"]`);
const scales=[["","No actual restraint"],["minor","Minor"],["substantial","Substantial"],["room","Room"],["building","Building"],["monumental","Monumental"]];

export function describeImpact(receipt) {
  const c=receipt.calculation;
  const lines=[];
  if(c.falling_object_fall)lines.push(`Drop ×${c.velocity_multiplier} · velocity Attack ${c.velocity_attack_penalty} · commitment ${c.commitment_attack_penalty}`,
    `Separate falling participant calculation: ${c.falling_object_fall.damage} HP at this distance (adjudicate actual cushioning/landing separately; not added to victim collision)`);
  for(const [i,row] of c.target_results.entries()){
    const r=receipt.routes[i];
    lines.push(`${row.token_id} · ${row.outcome} · check ${row.check_total??"ineligible"} vs ${row.check_defense??"—"} · impact ${row.raw_damage} → ${row.after_armor} after armor → ${row.damage} damage`,
      `Health ${r.before.health??"?"} → ${r.after.health??"?"} · Shimmer ${r.before.shimmer??"?"} → ${r.after.shimmer??"?"} · ${r.note}`,
      `Actual Burial candidate: ${row.burial_buildup} (separate DM-confirmed application and threshold timing)`);
  }
  if(receipt.awaiting_ruling)lines.push("Resolve the unapproved damage routing before applying this impact.");
  return lines.join("\n");
}

export function describeBurial(event,before,after,budget) {
  const b=event.before,a=event.after;
  return [event.reason,`Buildup ${b?.buildup??0} → ${a?.buildup??0} · tier ${b?.severity??0} → ${a?.severity??0}`,
    `Thresholds ${a?.thresholds.standard??"?"} / ${a?.thresholds.advanced??"?"} · no automatic buildup expiry`,
    `Health ${before?.hp?.current??"?"} → ${after?.hp?.current??"?"} · Shimmer ${before?.mystaria_resources?.shimmer?.current??"?"} → ${after?.mystaria_resources?.shimmer?.current??"?"}`,
    ...(budget?[ `Current actor actions remaining: ${budget.remaining}` ]:[])].join("\n");
}

export function createEnvironmentPanel({request,change,markDraft}) {
  const impact=el("impact-form"), burial=el("burial-form"), victims=el("impact-victims");
  const impactConfirm=el("impact-confirm"),buryConfirm=el("burial-confirm");
  const impactResult=el("impact-result"),buryResult=el("burial-result");
  let board, selected, reviewed=null, generation=0;
  function invalidate() {
    reviewed=null;generation++;
    impactConfirm.disabled=buryConfirm.disabled=true;
    impactResult.textContent=buryResult.textContent="";
  }
  function characters(){return board?.tokens?.filter(t=>t.kind!=="object")??[];}
  function choices(){return characters().map(t=>[t.id,t.name]);}
  function addVictim(id=selected?.id) {
    if(!board || victims.children.length>=50)return;
    const row=node("fieldset");row.append(node("legend","Affected creature"));
    const creature=select("token_id",[["","Choose exact victim"],...choices()]);
    if(characters().some(t=>t.id===id&&!Array.from(victims.children).some(r=>control(r,"token_id").value===id)))creature.value=id;
    const can=input("can_check","checkbox");can.required=false;can.checked=true;
    const d20=input("d20","number",1,1);d20.max=20;
    const defense=input("defense","number",null,"any"),pp=input("net_pressure","number",0,1);
    const armor=input("armor","number",0,"any"),raw=input("natural_raw_damage","number",0,"any");
    const outcome=select("outcome",[["","Confirm outcome"]]);
    const debris=select("scale",scales);debris.required=false;
    const density=select("density",[["thin","Thin"],["medium","Medium"],["dense","Dense"]]);density.value="medium";
    const why=input("eligibility","text");why.maxLength=500;
    row.append(label("Creature",creature),label("Eligible avoidance (area only)",can),label("Actual d20",d20),
      label("Actual pre-Pressure defense (Agility individual / Reflex area)",defense),label("Net Pressure after counters (explicit 0 if none)",pp),
      label("Applicable target AR",armor),label("DM natural raw impact (natural area only)",raw),
      label("Actual result",outcome),label("Actual restraining debris (optional)",debris),label("Density",density),
      label("Actual eligibility, geometry, escape/cover or impact ruling",why));
    const remove=node("button","Remove victim");remove.type="button";remove.onclick=()=>{row.remove();invalidate();markDraft();updateImpact();};row.append(remove);
    victims.append(row);updateImpact();
  }
  function updateImpact(){
    const mode=impact.elements.mode.value,natural=mode==="natural_area",single=mode==="aimed_individual";
    field("impact-aimed",!natural);field("impact-natural",natural);
    const turn=activeActionTurn(board),action=turn?.actions.find(a=>isOffense(a)&&a.status==="committed");
    el("impact-actor").textContent=natural?"Natural hazard; no offensive action consumed."
      :action?`Exact committed attack: ${turn.token_id} / ${action.id}`:"Commit a lawful Quick or Full Attack in Actions first.";
    el("impact-add-victim").disabled=single||victims.children.length>=50;
    for(const row of victims.children){
      const can=control(row,"can_check");
      if(single)can.checked=true;
      can.disabled=single;
      for(const name of ["d20","defense","net_pressure"])control(row,name).disabled=!can.checked;
      control(row,"natural_raw_damage").disabled=!natural;
      control(row,"density").disabled=!control(row,"scale").value;
      const allowed=single?[["","Confirm hit or miss"],["full","Hit"],["miss","Miss"]]
        :can.checked?[["","Confirm actual benefit"],["full","Full impact (failed or no reachable protection)"],["escape","Reach actual safety"],["cover","Genuine reachable cover"],["strong_cover","Actual sufficient cover"]]:[["full","Ineligible; full impact"]];
      setOptions(control(row,"outcome"),allowed);
    }
  }
  function chooseBurial(){
    const t=characters().find(t=>t.id===burial.elements.token_id.value);
    const track=t?.mystaria_statuses?.find(s=>s.environmental_burial);
    el("burial-current").textContent=track?`Buried: tier ${track.severity}, ${track.buildup} buildup; last reviewed H ${track.thresholds.standard}`:"No dedicated environmental Burial.";
    const current=t?.hp?.current,maximum=t?.hp?.max,hero=t?.mystaria_resources?.qualifying_hero;
    const h=track?.thresholds.standard??(current!=null&&hero!=null&&(!hero||maximum!=null)?Math.max(current,hero?maximum/4:0):null);
    burial.elements.effective_hp.value=h>0?h:"";
    burial.elements.effective_str.value=t?.mystaria_stats?.str??"";
  }
  function updateBurial(){
    const m=burial.elements.method.value;
    field("burial-threshold",m!=="break");
    field("burial-new",m==="apply");
    field("burial-struggle",m==="struggle");
    field("burial-clearance",m==="debris_damage"||m==="material_cleared");
    field("burial-decision",["struggle","ally_rescue","break"].includes(m));
  }
  impact.addEventListener("input",()=>{invalidate();markDraft();updateImpact();});
  impact.elements.mode.addEventListener("change",()=>{if(impact.elements.mode.value==="aimed_individual")while(victims.children.length>1)victims.lastElementChild.remove();updateImpact();});
  el("impact-add-victim").onclick=()=>{addVictim();invalidate();markDraft();};
  burial.addEventListener("input",()=>{invalidate();markDraft();updateBurial();});
  burial.elements.token_id.addEventListener("change",chooseBurial);
  async function preview(operation,isImpact) {
    invalidate();
    const expected_revision=board.revision,encounter_id=board.encounter_id,id=generation;
    const output=isImpact?impactResult:buryResult;
    try {
      const response=await request("/api/commands",{request_id:crypto.randomUUID(),encounter_id,expected_revision,operations:[operation],preview_only:true});
      if(id!==generation||board.revision!==expected_revision||board.encounter_id!==encounter_id)return;
      const state=response.state;
      if(isImpact){
        const receipt=state.mystaria_impact_log.at(-1);
        output.textContent=describeImpact(receipt);
        if(receipt.awaiting_ruling)return;
      }else {
        const event=state.mystaria_status_log.at(-1);
        output.textContent=describeBurial(event,board.tokens.find(t=>t.id===operation.token_id),state.tokens.find(t=>t.id===operation.token_id),actionBudget(state));
      }
      reviewed={operation,expected_revision,isImpact};(isImpact?impactConfirm:buryConfirm).disabled=false;
    }catch(e){if(id===generation)output.textContent=e.message;}
  }
  impact.onsubmit=e=>{
    e.preventDefault();if(!board)return;
    const f=impact.elements,mode=f.mode.value,natural=mode==="natural_area";
    const turn=activeActionTurn(board),action=turn?.actions.find(a=>isOffense(a)&&a.status==="committed");
    if(!natural&&!action){impactResult.textContent="Commit an actual attack first.";return;}
    const targets=Array.from(victims.children).map(row=>{
      const get=name=>control(row,name),can=get("can_check").checked,scale=get("scale").value;
      return {token_id:get("token_id").value,d20:can?value(get("d20")):null,defense:can?value(get("defense")):null,net_pressure:can?value(get("net_pressure")):null,
        can_check:can,armor:value(get("armor")),natural_raw_damage:natural?value(get("natural_raw_damage")):null,
        outcome:get("outcome").value,debris:scale?{scale,density:get("density").value}:null,eligibility:get("eligibility").value.trim()};
    });
    preview({type:"resolve_mystaria_environmental_impact",dm_confirmed:true,actor_token_id:natural?null:turn.token_id,
      action_id:natural?null:action.id,falling_token_id:natural?null:f.falling_token_id.value||null,reason:f.reason.value.trim(),
      inputs:{mode,fall_ft:natural?null:value(f.fall_ft),surface_ar:natural?null:value(f.surface_ar),
        object_deep_water:natural?null:f.object_deep_water.value==="true",attack_bonus:natural?null:value(f.attack_bonus),
        hazard_dc:natural?value(f.hazard_dc):null,damage_mode:f.damage_mode.value,targets}},true);
  };
  burial.onsubmit=e=>{
    e.preventDefault();if(!board)return;
    const f=burial.elements,method=f.method.value,h=value(f.effective_hp);
    let type,inputs;
    if(method==="apply"){
      type="apply_mystaria_burial";inputs={scale:f.scale.value,density:f.density.value,protection:f.protection.value,effective_hp:h,source:f.source.value.trim(),visibility:f.visibility.value};
    }else if(method==="break"){
      type="break_mystaria_burial";inputs={player_decision_confirmed:f.player_decision_confirmed.checked};
    }else{
      type="counter_mystaria_burial";inputs={method,effective_hp:h};
      if(method==="struggle"||method==="ally_rescue"){
        inputs.action_id=crypto.randomUUID();inputs.player_decision_confirmed=f.player_decision_confirmed.checked;
        if(method==="struggle")inputs.effective_str=value(f.effective_str);
        else inputs.actor_token_id=board.combat.turn_token_id;
      }else inputs.amount=value(f.amount);
    }
    preview({type,token_id:f.token_id.value,inputs,reason:f.reason.value.trim(),dm_confirmed:true},false);
  };
  for(const [btn,isImpact] of [[impactConfirm,true],[buryConfirm,false]])btn.onclick=()=>{
    const plan=reviewed;if(!plan||plan.isImpact!==isImpact||plan.expected_revision!==board.revision)return;
    invalidate();change([plan.operation],"Environmental consequence recorded",plan.expected_revision);
  };
  return (token,state)=>{
    const sameEncounter=board?.encounter_id===state.encounter_id;
    const fresh=!sameEncounter||state.revision!==board?.revision;
    const priorBurial=burial.elements.token_id.value;
    const changed=selected?.id!==token?.id;
    board=state;selected=token;
    if(fresh){
      invalidate();
      setOptions(impact.elements.falling_token_id,[["","Not represented on board"],...state.tokens.map(t=>[t.id,t.name])]);
      victims.replaceChildren();addVictim();
      setOptions(burial.elements.token_id,[["","Choose creature"],...choices()],sameEncounter&&!changed&&characters().some(t=>t.id===priorBurial)?priorBurial:characters().some(t=>t.id===token?.id)?token.id:"");
      chooseBurial();updateBurial();
    }else if(changed&&characters().some(t=>t.id===token?.id)){
      invalidate();burial.elements.token_id.value=token.id;chooseBurial();
    }
    updateImpact();
  };
}
