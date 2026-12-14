const el=id=>document.getElementById(id);
const num=f=>f.value===""?null:f.valueAsNumber;
const find=(token,profile)=>token?.mystaria_statuses?.find(t=>t.advanced_effect?.profile===profile);
export function advancedSummary(token,state) {
  const erosion=find(token,"erosion"),sonic=find(token,"sonic"),m=sonic?.advanced_effect;
  const fraction=[1,.75,.5][erosion?.severity??0],base=token?.mystaria_stats?.energy_resistance;
  const hp=token?.hp,hero=token?.mystaria_resources?.qualifying_hero;
  const effective=typeof hero==="boolean"&&Number.isFinite(hp?.current)&&(!hero||Number.isFinite(hp?.max))?Math.max(hp.current,hero?hp.max/4:hp.current):null;
  const sensors=!sonic?.buildup?false:effective!=null&&effective>0?sonic.buildup>=effective/2:null;
  const timed=(token?.mystaria_statuses??[]).filter(t=>t.advanced_effect?.turns_remaining>0);
  const review=t=>state?.combat?.turn_token_id===token?.id?t.advanced_effect.reviews.find(r=>r.round===state.combat.round):null;
  return {fraction,base,er:base==null?null:base*fraction,sensors,deafened:!!m?.deafened,
    pressure:m?.deafened||sonic?.severity===1||m?.turns_remaining>0&&sonic.buildup>=sonic.thresholds.standard?2:0,
    blocked:timed.some(t=>t.advanced_effect.reviews.some(r=>r.mode==="blocked"&&!r.complete)),
    awaiting:state?.combat?.turn_token_id===token?.id&&timed.some(t=>!review(t)),
    timed:timed.map(t=>({name:t.name,remaining:t.advanced_effect.turns_remaining,review:review(t)}))};
}
export function turnModes(track) {
  if(!track?.advanced_effect?.turns_remaining)return [];
  if(track.advanced_effect.profile==="sonic"||track.severity===2&&track.advanced_effect.turns_remaining===3)
    return [["blocked","Actual Stun — ordinary action/movement blocked"],["defer","Not yet an affected turn (DM timing)"]];
  if(track.severity===1)return [["loss","Record actual one-action forfeiture"],["loss_manual","Actual loss already adjudicated; no second charge"],["no_loss","No loss due this reviewed turn"],["defer","Not yet affected (DM timing)"]];
  return [["blocked","Actual paralysis blocks ordinary action/movement"],["manual","Actual subsequent paralysis adjudicated manually"],["defer","Not yet affected (DM timing)"]];
}
function textSummary(token,state) {
  if(!token)return "Select a creature.";
  const a=advancedSummary(token,state),tracks=token.mystaria_statuses?.filter(t=>t.advanced_effect)??[];
  if(!tracks.length)return "No managed advanced status tracks.";
  const lines=tracks.map(t=>`${t.name} · buildup ${t.buildup} · severity ${t.severity} · thresholds ${t.thresholds.standard}/${t.thresholds.advanced}`);
  lines.push(`Erosion ER multiplier ×${a.fraction}${a.er==null?" · base unknown":` · recorded ${a.base} → ${a.er} (unrounded reference)`}`);
  lines.push(`Sonic · ${a.deafened?"Deafened":"hearing not auto-restricted"} · ${a.pressure} PP before counters · Acoustic Sensor interference: ${a.sensors==null?"unknown":a.sensors?"scrambled":"not indicated"}`);
  for(const t of a.timed)lines.push(`${t.name} · ${t.remaining} affected turn(s) remaining · ${t.review?.mode??"DM turn review required"}`);
  return lines.join("\n");
}
export function createAdvancedStatusPanel({request,change,markDraft}){
  const form=el("advanced-status-form"),f=form.elements,result=el("advanced-status-result"),button=el("advanced-status-confirm");
  let state,token,approved,generation=0;
  const invalidate=()=>{generation++;approved=null;button.disabled=true;result.textContent="";};
  const show=(id,yes)=>{const node=el(id);node.hidden=!yes;for(const q of node.querySelectorAll("input,select,textarea"))q.disabled=!yes;};
  function update(){
    const m=f.method.value,profile=f.profile.value,track=find(token,profile);
    show("advanced-profile",!["transfer","heal_sonic"].includes(m));
    show("advanced-contact",m==="apply");
    show("advanced-amount",m==="apply"&&f.application_method.value==="amount");
    show("advanced-power",m==="apply"&&f.application_method.value==="power");
    el("advanced-power-note").textContent=profile==="erosion"?"Ordinary outgoing Power.":"Advanced incapacitating: halve outgoing status Power before delivery/critical.";
    show("advanced-transfer",m==="transfer");
    show("advanced-source",["apply","transfer"].includes(m));
    show("advanced-turn",m==="review_turn");
    const choices=turnModes(track);const prev=f.turn_mode.value;
    f.turn_mode.replaceChildren(...choices.map(([v,label])=>new Option(label,v)));
    if(choices.some(([v])=>v===prev))f.turn_mode.value=prev;
    show("advanced-manual-loss",m==="review_turn"&&f.turn_mode.value==="loss_manual");
    show("advanced-reduce",m==="reduce");
    show("advanced-clocks",m==="clocks");
    show("advanced-heal",m==="heal_sonic");
    show("advanced-manualize",m==="manualize");
    if(m==="heal_sonic"&&!find(token,"sonic")?.advanced_effect.turns_remaining)f.stun_resolution.value="end";
    show("advanced-visibility",["apply","transfer","visibility"].includes(m));
  }
  form.oninput=e=>{
    invalidate();
    if(e.target===f.profile){
      const track=find(token,f.profile.value);
      f.buildup_due.value=track?.buildup_due_round??"";
      f.active_due.value=track?.active_due_round??"";
      f.visibility.value=track?.visibility??"dm";
    }
    if(e.target===f.method&&f.method.value==="heal_sonic")f.stun_resolution.value=find(token,"sonic")?.advanced_effect.turns_remaining?"preserve":"end";
    update();markDraft();
  };
  form.onsubmit=async e=>{
    e.preventDefault();if(!state||!token)return;invalidate();
    const gen=generation,expected_revision=state.revision,method=f.method.value,profile=f.profile.value;
    let inputs={profile};
    if(method==="apply")inputs={profile,source:f.source.value.trim(),visibility:f.visibility.value,
      application:f.application_method.value==="amount"?{amount:num(f.amount)}:{power:num(f.power),delivery:f.delivery.value,incapacitating:profile!=="erosion",critical:f.critical.checked}};
    else if(method==="transfer")inputs={destination:f.destination.value,delivered_buildup:num(f.delivered),source:f.source.value.trim(),visibility:f.visibility.value,base_er:num(f.base_er)};
    else if(method==="review_turn")inputs={profile,mode:f.turn_mode.value,action_id:f.turn_mode.value==="loss"?crypto.randomUUID():f.turn_mode.value==="loss_manual"?f.prior_loss_id.value.trim()||null:null};
    else if(method==="reduce")inputs={profile,amount:num(f.reduction)};
    else if(method==="clocks")inputs={profile,buildup_due_round:num(f.buildup_due),active_due_round:num(f.active_due)};
    else if(method==="heal_sonic")inputs={profile:"sonic",remaining_buildup:num(f.remaining_buildup),stun_resolution:f.stun_resolution.value};
    else if(method==="visibility")inputs={profile,visibility:f.visibility.value};
    else if(method==="manualize")inputs={profile,manual_effect:f.manual_effect.value.trim(),active_due_round:num(f.manual_due)};
    const operation={type:"update_mystaria_advanced_status",token_id:token.id,method,inputs,reason:f.reason.value.trim(),dm_confirmed:true};
    try {
      const response=await request("/api/commands",{encounter_id:state.encounter_id,expected_revision,request_id:crypto.randomUUID(),operations:[operation],preview_only:true});
      if(gen!==generation||state.revision!==expected_revision||token.id!==operation.token_id)return;
      const after=response.state.tokens.find(t=>t.id===operation.token_id);
      const lines=[textSummary(after,response.state)];
      const events=response.state.mystaria_status_log??[],last=state.mystaria_status_log?.at(-1)?.sequence??0;
      for(const evt of events.filter(e=>e.sequence>last)){
        lines.push(`${evt.status_id} · ${evt.before?.buildup??0} → ${evt.after?.buildup??0} buildup · tier ${evt.before?.severity??0} → ${evt.after?.severity??0}`);
        if(evt.transfer)lines.push(`Transfer ${evt.transfer.delivered_before_transfer} + ${evt.transfer.transferred} = ${evt.transfer.combined}; ER ref ×${evt.transfer.er_multiplier}`);
      }
      if(method==="review_turn"&&inputs.mode==="loss")lines.push("One actual Lightning action forfeited from shared budget.");
      result.textContent=lines.join("\n");
      approved={operation,expected_revision};button.disabled=false;
    }catch(error){if(gen===generation)result.textContent=error.message;}
  };
  button.onclick=()=>{const p=approved;if(!p||p.expected_revision!==state.revision)return;invalidate();change([p.operation],"Reviewed advanced status recorded",p.expected_revision);};
  return (selected,board)=>{
    const fresh=board.encounter_id!==state?.encounter_id||board.revision!==state?.revision||selected?.id!==token?.id;
    state=board;token=selected?.kind==="object"?null:selected;
    if(!fresh)return;
    invalidate();form.hidden=!token;
    el("advanced-status-summary").textContent=textSummary(token,state);
    if(token){
      const a=advancedSummary(token,state);
      if(a.awaiting){el("advanced-status-panel").open=true;f.method.value="review_turn";f.profile.value=a.timed.find(t=>!t.review).name.toLowerCase();}
      const track=find(token,f.profile.value);f.buildup_due.value=track?.buildup_due_round??"";f.active_due.value=track?.active_due_round??"";
      update();
    }
  };
}
