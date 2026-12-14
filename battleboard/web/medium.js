const el=id=>document.getElementById(id);
const numeric=e=>e.value===""?null:Number(e.value);
const options=(field,choices)=>{const selected=new Set([...field.selectedOptions].map(o=>o.value));field.replaceChildren(...choices.map(([id,label])=>new Option(label,id)));for(const o of field.options)if(selected.has(o.value))o.selected=true;};
export function parseMediumTiles(text) {
  const points=text.trim().split(/\n/).filter(s=>s.trim()).map(s=>s.split(",").map(v=>v.trim()));
  if(!points.length||points.length>1000||points.some(p=>p.length!==2||p.some(v=>v===""||!Number.isInteger(Number(v))||Number(v)<0)))throw new Error("Enter 1–1000 nonnegative integer column,row pairs.");
  const coords=points.map(p=>p.map(Number));if(new Set(coords.map(p=>p.join(","))).size!==coords.length)throw new Error("Duplicate tiles.");
  return coords;
}
export function parsePlacements(text,visibility) {
  if(!text.trim())return [];
  const lines=text.trim().split(/\n/).filter(s=>s.trim());
  if(lines.length>1000)throw new Error("At most 1000 placements.");
  return lines.map(line=>{
    const p=line.split(",").map(v=>v.trim());
    if(p.length!==3||p.some(v=>v===""||!Number.isFinite(Number(v)))||p.slice(0,2).some(v=>!Number.isInteger(Number(v))||Number(v)<0))throw new Error("Enter column,row,Z feet for each actual placement.");
    return {id:crypto.randomUUID(),x:Number(p[0]),y:Number(p[1]),elevation_ft:Number(p[2]),visibility};
  });
}
export function describeMediumChange(before,after) {
  const old=new Map(before.terrain.map(r=>[r.id,r]));
  const now=new Map(after.terrain.map(r=>[r.id,r]));
  const lines=[];
  const phase=r=>r?.mystaria_medium? r.mystaria_medium.phase.replaceAll("_"," ")+(r.mystaria_medium.ash_age_seconds==null?"":` (${r.mystaria_medium.ash_age_seconds}s)`):"absent";
  for(const id of new Set([...old.keys(),...now.keys()])) {
    const a=old.get(id),b=now.get(id);
    if((a?.mystaria_medium||b?.mystaria_medium)&&JSON.stringify(a)!==JSON.stringify(b))
      lines.push(`${id} [${b?.x??a.x},${b?.y??a.y}] · ${phase(a)} → ${phase(b)} · ${b?.visibility?.terrain??"removed"}`);
  }
  const event=after.mystaria_medium_log?.at(-1);
  if(event?.kind==="expose"||event?.kind==="douse"){
    const token=after.tokens.find(t=>t.id===event.token_id),track=token?.mystaria_statuses?.find(t=>t.id==="burning"||t.name.toLowerCase()==="burning");
    lines.push(`${token?.name??event.token_id} · ${event.kind==="expose"?"exposure":"cleared"} ${event.amount} buildup · remaining ${track?.buildup??0} · tier ${track?.severity??0}`);
    if(track?.severity&&track.named_effect?.burning_next==null)lines.push("Review the next Burning tick phase in Statuses before ending the proper turn.");
  }
  return lines.join("\n")||"Reviewed material operation; no extra attack or damage inferred.";
}
export function createMediumPanel({request,change,markDraft}){
  const form=el("medium-form"),f=form.elements,result=el("medium-result"),confirm=el("medium-confirm");
  let board,reviewed,generation=0;
  const invalidate=()=>{generation++;reviewed=null;confirm.disabled=true;result.textContent="";};
  const show=(id,yes)=>{const n=el(id);n.hidden=!yes;for(const c of n.querySelectorAll("input,select,textarea"))c.disabled=!yes;};
  function update(){
    const m=f.method.value,p=f.phase.value;
    show("medium-create",m==="record");
    show("medium-power-field",m==="record"&&["fire","hot_ash"].includes(p));
    show("medium-age-field",m==="record"&&p==="hot_ash");
    show("medium-tiles",["extinguish","cool","expose","remove","visibility"].includes(m));
    show("medium-extinguish",m==="extinguish");
    f.counter.disabled=m!=="extinguish"||f.extinction.value==="dry";
    show("medium-seconds-field",m==="age");
    show("medium-round",m==="round_fire");
    show("medium-token-field",["expose","douse"].includes(m));
    show("medium-sharing-field",["record","round_fire","expose","visibility"].includes(m));
    show("medium-correction-field",m==="remove");
  }
  form.oninput=()=>{invalidate();update();markDraft();};
  form.onsubmit=async e=>{
    e.preventDefault();if(!board)return;
    invalidate();const gen=generation,expected_revision=board.revision,identity=board.encounter_id,method=f.method.value;
    try {
      const ids=[...f.tiles.selectedOptions].map(o=>o.value);
      let inputs;
      if(method==="record")inputs={tiles:parseMediumTiles(f.coordinates.value).map(([x,y])=>({id:crypto.randomUUID(),x,y,elevation_ft:numeric(f.elevation),phase:f.phase.value,source_power:["fire","hot_ash"].includes(f.phase.value)?numeric(f.power):null,ash_age_seconds:f.phase.value==="hot_ash"?numeric(f.age):null,visibility:f.visibility.value}))};
      else if(method==="extinguish"||method==="expose"){
        if(ids.length!==1)throw new Error("Select exactly one managed Fire or Hot Ash tile.");
        if(method==="extinguish")inputs={fire_id:ids[0],method:f.extinction.value,counter_id:f.extinction.value==="dry"?null:f.counter.value};
        else inputs={token_id:f.token.value,tile_id:ids[0],visibility:f.visibility.value};
      }else if(method==="cool")inputs={tile_ids:ids};
      else if(method==="age")inputs={seconds:numeric(f.seconds)};
      else if(method==="round_fire")inputs={new_fire_tiles:parsePlacements(f.new_fire.value,f.visibility.value),smoke_tiles:parsePlacements(f.new_smoke.value,f.visibility.value),spread_rounding:f.rounding.value,smoke_basis:f.smoke_basis.value};
      else if(method==="douse")inputs={token_id:f.token.value};
      else if(method==="visibility")inputs={tile_ids:ids,visibility:f.visibility.value};
      else inputs={tile_ids:ids,positional_correction:f.correction.checked};
      const operation={type:"update_mystaria_medium",method,inputs,reason:f.reason.value.trim(),dm_confirmed:true};
      const response=await request("/api/commands",{encounter_id:identity,expected_revision,request_id:crypto.randomUUID(),operations:[operation],preview_only:true});
      if(generation!==gen||board.revision!==expected_revision||board.encounter_id!==identity)return;
      result.textContent=describeMediumChange(board,response.state);reviewed={operation,expected_revision};confirm.disabled=false;
    }catch(error){if(gen===generation)result.textContent=error.message;}
  };
  confirm.onclick=()=>{
    const plan=reviewed;if(!plan||plan.expected_revision!==board.revision)return;
    invalidate();change([plan.operation],"Reviewed material operation applied",plan.expected_revision);
  };
  return (state,token)=>{
    const fresh=state.encounter_id!==board?.encounter_id||state.revision!==board?.revision;
    board=state;
    if(!fresh)return;
    invalidate();
    const media=state.terrain.filter(r=>r.mystaria_medium);
    const choices=media.map(r=>[r.id,`${r.mystaria_medium.phase.replaceAll("_"," ")} [${r.x},${r.y}] Z ${r.elevation_ft} · ${r.id}`]);
    options(f.tiles,choices);
    options(f.counter,[["","Choose actual unspent counter"],...choices.filter(([id])=>["puddle","ice"].includes(media.find(r=>r.id===id).mystaria_medium.phase))]);
    options(f.token,[["","Choose creature"],...state.tokens.filter(t=>t.kind!=="object").map(t=>[t.id,t.name])]);
    if(!f.token.value)f.token.value=state.combat.turn_token_id??token?.id??"";
    el("medium-summary").textContent=media.length?`${media.length} managed tiles · ${media.filter(r=>r.mystaria_medium.phase==="hot_ash").length} Hot Ash · active creature ${state.combat.turn_token_id??"none"}`:"No managed medium tiles.";
    update();
  };
}
