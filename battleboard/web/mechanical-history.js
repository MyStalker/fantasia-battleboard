// DM-only presentation of the authoritative committed-revision journal.
// This module formats stored receipts; it never rolls, resolves or advances.
const byId=id=>document.getElementById(id);
const value=v=>v==null?"?":String(v);
const human=v=>value(v).replaceAll("_"," ");
const equal=(a,b)=>JSON.stringify(a??null)===JSON.stringify(b??null);
const safeText=(v,max=180)=>{const s=value(v);return s.length>max?s.slice(0,max)+"…":s;};
const pool=p=>value(p?.current)+"/"+value(p?.max);
const pos=t=>[t.x,t.y,t.absolute_z_ft].map(value).join(", ");
const label=t=>safeText(t?.name??t?.id??"Unknown");
const conditions=t=>(t?.conditions??[]).map(c=>typeof c==="string"?c:c.name).join(", ")||"none";
const groupLabels={
  status_events:"Status",turn_effects:"Turn effect",recovery_events:"Recovery",
  environmental_impacts:"Environmental impact",medium_events:"Field media",toxicity_events:"Toxicity",
  hex_events:"Hex",psychic_events:"Psychic",advanced_statuses:"Advanced status",status_exceptions:"Status exception",
  terrain:"Terrain",effects:"Effect",mystaria_zones:"Zone",prepared_reactions:"Prepared reaction"
};

function resourceChanges(before,after){
  const lines=[];
  const br=before.mystaria_resources??{},ar=after.mystaria_resources??{};
  for(const [name,a,b] of [["Health",before.hp,after.hp],["Shimmer",br.shimmer,ar.shimmer],
    ["Personal mana",br.personal_mana,ar.personal_mana]]){
    if(pool(a)!==pool(b))lines.push(name+" "+pool(a)+" → "+pool(b));
  }
  if(br.shimmer?.state!==ar.shimmer?.state)lines.push("Guard "+human(br.shimmer?.state)+" → "+human(ar.shimmer?.state));
  const old=new Map((br.reserves??[]).map(p=>[p.id,p])),next=new Map((ar.reserves??[]).map(p=>[p.id,p]));
  for(const id of new Set([...old.keys(),...next.keys()])){
    const a=old.get(id),b=next.get(id),name=safeText(b?.label??a?.label??id);
    if(!a||!b)lines.push(name+(a?" removed":" added")+(b?" "+pool(b):""));
    else if(pool(a)!==pool(b))lines.push(name+" "+pool(a)+" → "+pool(b));
  }
  return lines;
}
function tokenLines(change){
  const a=change.before,b=change.after;
  if(!a||!b)return [`${label(a??b)} [${value(change.id)}] ${a?"removed":"added"}`];
  const parts=resourceChanges(a,b);
  if(a.name!==b.name)parts.push("name "+label(a)+" → "+label(b));
  if(pos(a)!==pos(b))parts.push("position "+pos(a)+" → "+pos(b));
  if(a.support!==b.support)parts.push("support "+human(a.support)+" → "+human(b.support));
  if(a.initiative!==b.initiative)parts.push("initiative "+value(a.initiative)+" → "+value(b.initiative));
  if(!equal(a.conditions,b.conditions))parts.push("conditions "+safeText(conditions(a))+" → "+safeText(conditions(b)));
  if(a.out_of_combat!==b.out_of_combat)parts.push(b.out_of_combat?"out of combat":"in combat");
  for(const [key,name] of [["mystaria_statuses","status tracks"],["mystaria_toxicity","Toxicity"],
    ["mystaria_hex","Hex"],["mystaria_psychic","psychic status"],["mystaria_stats","profile statistics"],
    ["mystaria_character_ref","source review"],["visibility","visibility"],["notes","DM notes"]])
    if(!equal(a[key],b[key]))parts.push(name+" changed");
  return [`${label(b)} [${value(change.id)}]: ${parts.length?parts.join("; "):"token properties changed (see exact receipt)"}`];
}
const combatLabel=c=>c?.round==null?"No active round":`Round ${c.round} · ${value(c.turn_token_id)}`;

// Always distinguish calculated damage from actual token resource changes.
// IDs are historical receipt IDs, not a guess from renamed live tokens.
export function summarizeEvent(entry,maxLines=24){
  if(entry.incomplete)return ["Coverage gap: "+entry.incomplete];
  const c=entry.changes??{},lines=[];
  if(entry.type==="undo"||entry.type==="redo")lines.push(`Compensating ${entry.type}: restored revision ${value(entry.restored_revision)}`);
  if(c.combat)lines.push("Initiative: "+combatLabel(c.combat.before)+" → "+combatLabel(c.combat.after));
  for(const r of c.direct_attacks??[]){
    const calc=r.calculation??{};
    const result=calc.hit===true?(calc.critical===true?"critical hit":"hit"):calc.hit===false?"miss":"unresolved";
    const exact=["health","shimmer","guard_state"].filter(k=>!equal(r.before?.[k],r.after?.[k]))
      .map(k=>human(k)+" "+value(r.before?.[k])+" → "+value(r.after?.[k]));
    lines.push(`${value(r.token_id)} → ${value(r.target_token_id)}: ${result}; d20 ${value(r.inputs?.d20)}, attack total ${value(calc.attack_total)} vs ${value(calc.defense)}; calculated damage ${value(calc.damage)}; ${human(r.damage_mode)} routing: ${human(r.route)}${r.awaiting_ruling?" · awaiting DM ruling":""}${exact.length?"; receipt changes: "+exact.join(", "):""}`);
  }
  for(const r of c.maneuvers??[]){
    const calc=r.calculation??{};
    lines.push(`${value(r.token_id)} → ${value(r.target_token_id)}: ${human(r.maneuver)} ${calc.success===true?"success":calc.success===false?"failed":"unresolved"}; ${value(calc.attack_total)} vs ${value(calc.defense)}${r.outcome?"; "+safeText(r.outcome):""}${r.awaiting_ruling?" · awaiting DM ruling":""}`);
  }
  for(const t of c.tokens??[])lines.push(...tokenLines(t));
  for(const e of c.mystaria_actions?.events??[])
    lines.push(`Action #${value(e.sequence)} · ${value(e.token_id)} · ${human(e.kind)}${e.action_id?" ("+value(e.action_id)+")":""}${e.reason?" · "+safeText(e.reason):""}`);
  if(c.mystaria_actions?.after?.current_turn){
    const t=c.mystaria_actions.after.current_turn;
    lines.push(`Active action ledger: ${value(t.token_id)} · ${value(t.remaining_actions)} remaining${t.blocked?" · pending decision/action":""}`);
  }
  if(c.mystaria_movement){
    const t=c.mystaria_movement.after?.current_turn;
    lines.push(t?`Movement ledger: ${value(t.token_id)} · ${value(t.spent_ft)} ft spent · ${value(t.remaining_ft)} ft remaining`:"Movement ledger changed; no active movement commitment");
  }
  for(const e of c.resource_events??[]){
    const exact=(e.changes??[]).map(p=>value(p.resource_id)+" "+(p.before?pool(p.before):"absent")+" → "+(p.after?pool(p.after):"absent"));
    const emergency=e.emergency_break?` · Shimmer Break negated recorded damage ${value(e.emergency_break.negated_damage)}`:"";
    lines.push(`Resource event: ${value(e.token_id)} · ${human(e.type)}${exact.length?" · "+exact.join("; "):""}${emergency}${e.reason?" · "+safeText(e.reason):""}`);
  }
  if(c.npc_plan?.after){
    const p=c.npc_plan.after;
    lines.push(`NPC plan ${human(p.status)} · next step ${value(p.next_step)} · ${safeText(p.stop_reason)}`);
  }else if(c.npc_plan)lines.push("NPC plan checkpoint restored/removed");
  for(const [key,label] of Object.entries(groupLabels)){
    for(const e of c[key]??[]){
      const details=key==="status_events"?["buildup","severity","active_due_round","buildup_due_round"]
        .filter(k=>!equal(e.before?.[k],e.after?.[k])).map(k=>human(k)+" "+value(e.before?.[k])+" → "+value(e.after?.[k])):[];
      lines.push(label+": "+[e.token_id??e.defender_token_id??e.id,e.status_id??null,(e.type??e.kind)!=null?human(e.type??e.kind):null,...details,e.reason??e.note]
        .filter(v=>v!=null).map(v=>safeText(v)).join(" · "));
    }
  }
  if(c.arena)lines.push("Arena properties changed");
  const ops=(entry.operations??[]).map(o=>human(o.type));
  if(ops.length)lines.push("Ordered operations: "+ops.join(" → "));
  if(!lines.length)lines.push("Committed revision; see exact mechanical receipt.");
  return lines.length>maxLines?[...lines.slice(0,maxLines),`… ${lines.length-maxLines} more summary lines; expand exact receipt for complete coverage.`]:lines;
}

export function formatDMHandoff(doc,{confirmed=true}={}){
  const lines=[confirmed?"# DM-only mechanical handoff (compact report)":"# Proposed DM-only handoff — not confirmed","",
    "Not player-facing narration. All covered revisions are listed; grouped summaries are not exact operation detail. The full verified JSON document is authoritative.","",
    "Encounter: "+value(doc.encounter_id),"Handoff: "+value(doc.handoff_id),
    "Previous: "+(doc.previous_handoff_id??"none"),
    `Coverage: after revision ${doc.after_revision} through ${doc.through_revision} (inclusive)`,
    "Boundary: "+combatLabel(doc.combat),"","## Ordered committed revisions"];
  for(const entry of doc.events??[]){
    lines.push("",`### Revision ${entry.revision} (${entry.type})`,...summarizeEvent(entry,Infinity).map(x=>"- "+x));
  }
  lines.push("",confirmed?"## Confirmed combatant snapshot":"## Proposed handoff combatant snapshot");
  const exceptions=new Map((doc.status_exceptions??[]).map(e=>[e.token_id,e]));
  for(const token of doc.tokens??[]){
    const r=token.mystaria_resources??{};
    const items=[`Health ${pool(token.hp)}`,`Shimmer ${pool(r.shimmer)}`,`Personal mana ${pool(r.personal_mana)}`];
    for(const p of r.reserves??[])items.push(safeText(p.label??p.id)+" "+pool(p));
    if(token.conditions?.length)items.push("conditions "+safeText(conditions(token)));
    for(const track of token.mystaria_statuses??[])if(track.buildup||track.severity)
      items.push(`${safeText(track.name??track.id)} buildup ${value(track.buildup)}, severity ${value(track.severity)}`);
    const exception=exceptions.get(token.id);
    if(exception?.toxicity)items.push(`Toxicity ${value(exception.toxicity.toxicity)}, severity ${value(exception.toxicity.severity)}`);
    if(exception?.hex)items.push(`Hex buildup ${value(exception.hex.buildup)}, stage ${value(exception.hex.stage)}${exception.hex.crisis?.open?" (crisis pending)":""}`);
    for(const track of exception?.psychic?.tracks??[])if(track.buildup||track.severity)
      items.push(`${human(track.profile)} buildup ${value(track.buildup)}, severity ${value(track.severity)}`);
    if(token.out_of_combat)items.push("out of combat");
    lines.push("- "+label(token)+" ["+value(token.id)+"]: "+items.join("; ")+"; position "+pos(token));
  }
  if(doc.actions?.current_turn){
    const t=doc.actions.current_turn;
    lines.push("",`Tracked active action ledger: ${value(t.token_id)} · ${value(t.remaining_actions)} remaining${t.blocked?" · decision/action pending":""}`);
  }
  if(doc.movement?.current_turn){
    const t=doc.movement.current_turn;
    lines.push(`Tracked movement: ${value(t.token_id)} · ${value(t.spent_ft)} ft spent · ${value(t.remaining_ft)} ft remaining`);
  }
  if(doc.npc_plan)lines.push(`NPC plan: ${human(doc.npc_plan.status)} · next step ${value(doc.npc_plan.next_step)} · ${safeText(doc.npc_plan.stop_reason)}`);
  return lines.join("\n")+"\n";
}

export function sameScope(expected,response){
  return expected!=null&&response?.encounter_id===expected.encounter_id&&response.revision===expected.revision;
}
export function handoffReviewMatches(scope,after,result){
  const d=result?.document;
  return !!scope&&!!d&&result?.status==="preview"&&d.encounter_id===scope.encounter_id&&
    d?.through_revision===scope?.revision&&d?.after_revision===after&&
    typeof result.preview_digest==="string"&&/^[a-f0-9]{64}$/.test(result.preview_digest);
}

const el=(tag,text,cls)=>{
  const n=document.createElement(tag);if(text!==undefined)n.textContent=text;if(cls)n.className=cls;return n;
};
function renderEntries(parent,events){
  const rows=events.map(entry=>{
    const card=el("article",undefined,"journal-entry");
    card.append(el("h3",`Revision ${entry.revision} · ${human(entry.type)}`));
    const list=el("ul");
    for(const line of summarizeEvent(entry))list.append(el("li",line));
    card.append(list);
    const detail=el("details");detail.append(el("summary","Exact private receipt"));
    let pre=null;
    detail.addEventListener("toggle",()=>{
      if(detail.open&&!pre){
        pre=el("pre",JSON.stringify(entry,null,2),"journal-exact");
        detail.append(pre);
      }
    });
    card.append(detail);
    if(entry.incomplete)card.classList.add("journal-gap");
    return card;
  });
  parent.replaceChildren(...rows);
  if(!rows.length)parent.append(el("p","No committed entries in this page."));
}
function download(text,name,type){
  const url=URL.createObjectURL(new Blob([text],{type}));
  const link=el("a");link.href=url;link.download=name;link.click();
  setTimeout(()=>URL.revokeObjectURL(url),1000);
}

export function createMechanicalHistoryPanel({request}) {
  const pageForm=byId("journal-page-form"),afterInput=pageForm.elements.after_revision,
    pageNote=byId("journal-page-note"),events=byId("journal-events"),next=byId("journal-next"),previous=byId("journal-previous"),
    recent=byId("journal-recent"),beginning=byId("journal-beginning"),
    statusNote=byId("handoff-checkpoint"),refresh=byId("handoff-refresh"),
    handoffForm=byId("handoff-form"),handoffAfter=handoffForm.elements.after_revision,
    baseline=handoffForm.elements.baseline_reviewed,baselineLabel=byId("handoff-baseline"),
    preview=byId("handoff-preview"),confirm=byId("handoff-confirm"),previewNote=byId("handoff-result"),
    previewReport=byId("handoff-preview-report"),rawPreview=byId("handoff-preview-exact"),
    recordPanel=byId("handoff-record-panel"),recordForm=byId("handoff-record-form"),recordID=recordForm.elements.handoff_id,
    recordNote=byId("handoff-record-note"),recordReport=byId("handoff-record-report"),
    copy=byId("handoff-copy"),downloadButton=byId("handoff-download");
  let scope=null,visible=false,mode="recent",page=null,back=[],checkpoint=null,approval=null,confirmed=null;
  let pageTicket=0,statusTicket=0,reviewTicket=0,recordTicket=0;
  const bound=()=>scope?{encounter_id:scope.encounter_id,expected_revision:scope.revision}:null;
  const current=s=>sameScope(scope,s);
  const cursor=input=>input.value===""?NaN:input.valueAsNumber;
  const validCursor=n=>Number.isSafeInteger(n)&&n>=0&&n<=scope?.revision;

  function invalidateReview(){
    reviewTicket++;approval=null;confirm.disabled=true;previewNote.textContent="";
    previewReport.textContent="";rawPreview.textContent="";
  }
  function clearRecord(){
    recordTicket++;confirmed=null;copy.disabled=downloadButton.disabled=true;
    recordReport.textContent="";recordNote.textContent="";
  }
  function reviewAvailability(){
    const after=cursor(handoffAfter),hasLatest=!!checkpoint?.last_confirmed,needsBaseline=!hasLatest&&after>0;
    baselineLabel.hidden=!needsBaseline;
    preview.disabled=!checkpoint?.boundary.eligible||!validCursor(after)||
      (hasLatest&&checkpoint.last_confirmed.through_revision!==after)||
      (hasLatest&&after===scope.revision)||(needsBaseline&&!baseline.checked);
  }
  async function loadPage(after,{trail=null}={}){
    if(!scope||!validCursor(after)){pageNote.textContent="Enter a valid revision cursor.";return;}
    const ticket=++pageTicket,s=scope,body={...bound(),after_revision:after,limit:10};
    pageNote.textContent="Loading committed revisions…";next.disabled=previous.disabled=true;
    try {
      const response=await request("/api/mechanical-events",body);
      if(ticket!==pageTicket||!current(s))return;
      if(!sameScope(scope,response)||response.after_revision!==after)throw Error("Journal response scope/cursor mismatch");
      page=response;
      if(trail!==null)back=trail;
      afterInput.value=after;
      const notes=[`Board revision ${response.revision}. Exclusive cursor ${after} → ${response.next_after_revision}. ${response.events.length} retained entries.`,
        response.has_more?"More revisions available.":"End of this range.",
        response.complete?"This page has no reported gaps; earlier coverage is not implied.":"INCOMPLETE HISTORY — review reported gaps."];
      for(const g of response.gaps??[])notes.push(`Gap ${g.from_revision}–${g.through_revision}: ${g.reason}`);
      pageNote.textContent=notes.join("\n");
      pageNote.classList.toggle("journal-gap",!response.complete);
      renderEntries(events,response.events);
      next.disabled=!response.has_more;
      previous.disabled=back.length===0;
    } catch(error){
      if(ticket!==pageTicket||!current(s))return;
      page=null;events.replaceChildren();pageNote.textContent=error.message;
    }
  }
  async function loadCheckpoint(){
    if(!scope)return;
    const ticket=++statusTicket,s=scope,oldID=checkpoint?.last_confirmed?.handoff_id;
    checkpoint=null;invalidateReview();preview.disabled=true;statusNote.textContent="Checking local handoff checkpoint…";
    try{
      const response=await request("/api/handoff-status",bound());
      if(ticket!==statusTicket||!current(s))return;
      if(!sameScope(scope,response))throw Error("Handoff checkpoint scope mismatch");
      checkpoint=response;
      const latest=response.last_confirmed;
      if(oldID&&oldID!==latest?.handoff_id)clearRecord();
      handoffAfter.disabled=!!latest;handoffAfter.value=latest?latest.through_revision:cursor(handoffAfter)||0;
      recordID.placeholder=latest?.handoff_id??"Confirmed handoff ID";
      const b=response.boundary;
      const boundary=b.kind==="player_decision"?"Player decision":b.kind==="decision_hold"?"Recorded decision hold":
        b.kind==="no_active_round"?"No active round":"NPC turn — do not confirm a handoff yet";
      statusNote.textContent=[`Current revision ${response.revision} · ${boundary}${b.token_name?" · "+b.token_name:""}`,
        b.hold?"Hold: "+b.hold:"",
        latest?`Last confirmed through revision ${latest.through_revision} · ${latest.handoff_id}`:"No confirmed handoff. Initial cursor defaults to 0.",
        `Earliest retained journal cursor: ${response.earliest_cursor}`,
        latest&&latest.through_revision>response.revision?"Confirmed cursor is ahead of this recovered board; reconcile before proceeding.":"",
        response.suggested_after_revision<response.earliest_cursor?"History before the earliest retained cursor needs explicit DM reconciliation; do not silently skip it.":""].filter(Boolean).join("\n");
      reviewAvailability();
    }catch(error){if(ticket===statusTicket&&current(s)){statusNote.textContent=error.message;preview.disabled=true;}}
  }
  async function loadRecord(id){
    if(!scope)return;
    clearRecord();
    const s=scope,ticket=recordTicket;
    recordNote.textContent="Reading verified confirmed handoff…";
    try{
      const response=await request("/api/handoff-record",{...bound(),...(id?{handoff_id:id}:{})});
      if(ticket!==recordTicket||!current(s))return;
      if(!sameScope(scope,response)||response.record?.document?.encounter_id!==scope.encounter_id||
        (id&&response.record.document.handoff_id!==id))throw Error("Confirmed handoff identity mismatch");
      confirmed=response.record;
      recordID.value=confirmed.document.handoff_id;
      recordNote.textContent=`Verified local handoff · revisions after ${confirmed.document.after_revision} through ${confirmed.document.through_revision}. DM only.`;
      recordReport.textContent=formatDMHandoff(confirmed.document);
      recordPanel.open=true;
      copy.disabled=downloadButton.disabled=false;
    }catch(error){if(ticket===recordTicket&&current(s))recordNote.textContent=error.message;}
  }
  function render(state,show){
    const s=state?.ruleset?.id==="mystaria"?{encounter_id:state.encounter_id,revision:state.revision}:null;
    const changed=!sameScope(scope,s),opened=show&&!visible;
    const sameEncounter=s?.encounter_id===scope?.encounter_id;
    visible=show&&!!s;
    if(changed){
      scope=s;pageTicket++;statusTicket++;invalidateReview();clearRecord();page=null;back=[];checkpoint=null;
      events.replaceChildren();pageNote.textContent="";statusNote.textContent="";next.disabled=previous.disabled=preview.disabled=true;
      recordID.value="";baseline.checked=false;baselineLabel.hidden=true;handoffAfter.value=0;handoffAfter.disabled=false;
      if(!scope)return;
      afterInput.max=handoffAfter.max=scope.revision;
      if(!sameEncounter)mode="recent";
      afterInput.value=mode==="recent"?Math.max(0,scope.revision-10):Math.min(cursor(afterInput)||0,scope.revision);
    }
    if(visible&&(changed||opened)){
      if(!page)void loadPage(cursor(afterInput),{trail:[]});
      void loadCheckpoint();
    }
  }
  afterInput.addEventListener("input",()=>{pageTicket++;mode="manual";page=null;back=[];next.disabled=previous.disabled=true;events.replaceChildren();pageNote.textContent="Load the requested revision range.";});
  pageForm.addEventListener("submit",e=>{e.preventDefault();mode="manual";void loadPage(cursor(afterInput),{trail:[]});});
  recent.addEventListener("click",()=>{mode="recent";void loadPage(Math.max(0,scope.revision-10),{trail:[]});});
  beginning.addEventListener("click",()=>{mode="manual";void loadPage(0,{trail:[]});});
  next.addEventListener("click",()=>{
    if(page?.has_more){mode="manual";void loadPage(page.next_after_revision,{trail:[...back,page.after_revision]});}
  });
  previous.addEventListener("click",()=>{
    if(back.length){mode="manual";void loadPage(back.at(-1),{trail:back.slice(0,-1)});}
  });
  refresh.addEventListener("click",()=>void loadCheckpoint());
  handoffAfter.addEventListener("input",()=>{baseline.checked=false;invalidateReview();reviewAvailability();});
  baseline.addEventListener("change",()=>{invalidateReview();reviewAvailability();});
  handoffForm.addEventListener("submit",async e=>{
    e.preventDefault();invalidateReview();
    if(preview.disabled||!checkpoint)return;
    const after=cursor(handoffAfter),s=scope,ticket=reviewTicket;
    const body={...bound(),after_revision:after,baseline_reviewed:baseline.checked,preview_only:true};
    preview.disabled=true;previewNote.textContent="Reviewing exact handoff coverage…";
    try{
      const result=await request("/api/mechanical-handoff",body);
      if(ticket!==reviewTicket||!current(s))return;
      if(result.status==="incomplete"){
        if(!sameScope(scope,result))throw Error("Handoff coverage scope mismatch");
        previewNote.textContent="INCOMPLETE — cannot confirm. "+(result.gaps??[]).map(g=>`Revision ${g.from_revision}–${g.through_revision}: ${g.reason}`).join("\n");
        return;
      }
      if(!handoffReviewMatches(scope,after,result))throw Error("Handoff preview scope/cursor/digest mismatch");
      approval={scope:s,body:{...body,preview_only:false,dm_confirmed:true,preview_digest:result.preview_digest}};
      previewNote.textContent="Review the proposed consolidated mechanical handoff before confirming.";
      previewReport.textContent=formatDMHandoff(result.document,{confirmed:false});
      rawPreview.textContent=JSON.stringify(result.document,null,2);
      confirm.disabled=false;
    }catch(error){if(ticket===reviewTicket&&current(s))previewNote.textContent=error.message;}
    finally{if(ticket===reviewTicket&&current(s))reviewAvailability();}
  });
  confirm.addEventListener("click",async()=>{
    if(!approval||!current(approval.scope))return;
    const selected=approval,ticket=reviewTicket;
    confirm.disabled=preview.disabled=true;
    try{
      const result=await request("/api/mechanical-handoff",selected.body);
      if(ticket!==reviewTicket||!current(selected.scope))return;
      if(result.status!=="confirmed"||result.through_revision!==scope.revision||!(/^[a-f0-9]{64}$/).test(result.handoff_id))
        throw Error("Handoff confirmation was not verified");
      await loadCheckpoint();
      if(!current(selected.scope))return;
      previewNote.textContent="Confirmed and verified locally. No initiative advancement or GitHub publication.";
      await loadRecord(result.handoff_id);
    }catch(error){
      if(ticket===reviewTicket&&current(selected.scope)){
        previewNote.textContent=error.message+" · If the response was lost, retry this identical reviewed handoff or refresh the checkpoint.";
        confirm.disabled=false;reviewAvailability();
      }
    }
  });
  recordID.addEventListener("input",clearRecord);
  recordForm.addEventListener("submit",e=>{e.preventDefault();void loadRecord(recordID.value.trim());});
  copy.addEventListener("click",async()=>{
    if(!confirmed)return;
    const selected=confirmed;
    try{await navigator.clipboard.writeText(formatDMHandoff(selected.document));if(confirmed===selected)recordNote.textContent="Copied private compact DM report.";}
    catch{if(confirmed===selected)recordNote.textContent="Clipboard unavailable; download the verified full JSON instead.";}
  });
  downloadButton.addEventListener("click",()=>{
    if(!confirmed)return;
    download(JSON.stringify(confirmed,null,2)+"\n",`dm-handoff-${confirmed.document.handoff_id}.json`,"application/json");
  });
  return render;
}
