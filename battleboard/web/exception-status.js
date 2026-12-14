const el=id=>document.getElementById(id);
const METHODS={toxicity:[["gain","Record active or residual contribution"],["tick","Review end-turn HP damage"],["cleanse","Remove actual active effects"],["rest","Qualifying rest / sleep"],["afterglow","Record actual Lovefeeding"],["transfer_afterglow","Transfer whole Afterglow"],["age","Advance actual Afterglow time"],["release_donor","DM-approved donor reset"],["visibility","Visibility"]],
  hex:[["expose","Record actual acute exposure"],["reduce","Reduce actual acute buildup"],["drain","Record reviewed MP drain / HP outcome"],["treat","Record highest effective treatment"],["resolve_crisis","Resolve actual medical crisis D100"],["close_crisis","Close actual resolved crisis"],["chronic","Reconcile separate chronic burden / inoculation"],["visibility","Visibility"]],
  psychic:[["contact","Qualifying buildup contact (optional release)"],["release","Record actual triggering release"],["reduce","Actual buildup reduction"],["elapse","Advance actual active duration"],["wake","Actual lawful waking"],["break_charm","Break Charm after qualifying attack"],["end","Review actual ending"],["clock","Review independent buildup clock"],["confusion","Record qualifying Confusion D3"],["visibility","Visibility"],["remove_inactive","Remove empty inactive track"]]};
const PHASES=["confusion","anger","fear","charm","sleep"];
const V=[["dm","DM only"],["player","Player-visible"]];
const title=s=>s?.replaceAll("_"," ").replace(/^./,c=>c.toUpperCase())??"";
const threshold=t=>{const h=t?.hp,r=t?.mystaria_resources;if(typeof r?.qualifying_hero!=="boolean"||!Number.isFinite(h?.current)||r.qualifying_hero&&!Number.isFinite(h?.max))return null;const n=r.qualifying_hero?Math.max(h.current,h.max/4):h.current;return n>0?n:null;};
export function exceptionSummary(t){
  const tox=t?.mystaria_toxicity,hex=t?.mystaria_hex,psy=t?.mystaria_psychic??[],h=threshold(t);
  const raw=tox?(tox.active??[]).reduce((s,x)=>s+x.amount,0)+tox.residual:0;
  const effective=tox?Math.max(0,raw-tox.afterglow.points):0;
  const severity=!effective?0:h==null?null:effective>=2*h?2:effective>=h?1:0;
  return {toxicity:tox?{raw,effective,severity,h,tick:!effective?0:h==null?null:Math.max(0,effective-2*h)}:null,
    hex:hex??null,psychic:psy,incapacitated:!!hex?.crisis?.open||psy.some(x=>x.profile==="sleep"&&x.severity>0)};
}
export function exceptionBadges(t){
  const s=exceptionSummary(t),out=[];
  if(s.toxicity?.severity)out.push({name:`Toxicity ${s.toxicity.severity===1?"I":"II"}`,icon:"poison"});
  if(s.hex?.crisis?.open||s.hex?.stage)out.push({name:s.hex.crisis?.open?"Hex Coma":["","Hexed I","Hexed II","Hex Sickness","Hex Coma"][s.hex.stage],icon:"sparkle"});
  for(const x of s.psychic)if(x.severity)out.push({name:`${title(x.profile)} ${x.severity===1?"I":"II"}`,icon:"sparkle"});
  return out;
}
function describe(t){
  if(!t)return "Select a creature.";
  const a=exceptionSummary(t),lines=[];
  if(a.toxicity){
    lines.push(`Toxicity ${a.toxicity.effective} effective (${a.toxicity.raw} raw − Afterglow ${t.mystaria_toxicity.afterglow.points}) · effective HP ${a.toxicity.h??"unknown"} · severity ${a.toxicity.severity??"unknown"} · end-turn raw excess ${a.toxicity.tick??"review"}`);
    lines.push(`Residual ${t.mystaria_toxicity.residual} · Afterglow ${t.mystaria_toxicity.afterglow.seconds_remaining}s remaining`);
    for(const x of t.mystaria_toxicity.active)lines.push(`${x.name} · ${x.amount} · ${x.persists_sleep?"persists sleep":"ordinary ongoing"} · ID ${x.id}`);
  }
  if(a.hex){
    lines.push(`Hex ${a.hex.buildup} / threshold ${a.hex.threshold??"unknown"} · ${["Below I","Hexed I","Hexed II","Hex Sickness","Hex Coma"][a.hex.stage]} · separate chronic particles ${a.hex.burden_particles??"unknown"}, inoculation ${a.hex.inoculation??"unknown"}`);
    if(a.hex.crisis){const c=a.hex.crisis,r=10+Math.min(40,c.quality*10);lines.push(`Crisis ${c.id} · ${c.open?"open":"closed"} · Q${c.quality} · recovery/transformation/death ${r}/50/${50-r}% · ${c.outcome??"unresolved"}`);}
  }
  for(const p of a.psychic){
    lines.push(`${title(p.profile)} from ${p.source_token_id} · buildup ${p.buildup} · thresholds ${p.threshold}/${4*p.threshold} · released tier ${p.severity} · buildup review ${p.clock_review?"required":p.buildup_due_round??"unset"} · ${p.duration?`${p.duration.remaining} ${p.duration.unit}`:"inactive"}`);
    if(p.profile==="charm"&&p.severity===1)lines.push("−2 Attack, ×0.8 attack Power only when attacking actual charmer; no side switch.");
    if(p.severity&&["sleep","charm"].includes(p.profile)&&(p.profile==="sleep"||p.severity===2))lines.push("Mental Finisher eligibility only; actual declaration/defenses remain separate.");
  }
  return lines.join("\n")||"No managed Toxicity, acute Hex or mental pools.";
}
export function buildExceptionOperation(family,method,t,v){
  const reason=v.reason.trim(),n=k=>v[k]===""||v[k]==null?null:Number(v[k]),b=k=>!!v[k],s=k=>v[k]??"";
  let inputs={};
  const profile=s("profile"),vis=s("visibility")||"dm";
  if(family==="toxicity"){
    if(method==="gain"){
      const basis=s("basis")==="recipe"?{kind:"recipe",category:s("category"),quality:n("quality")}:{kind:s("basis"),value:n("value")};
      inputs={contribution:s("contribution"),effect_id:s("contribution")==="active"?crypto.randomUUID():null,name:s("name"),basis,persists_sleep:s("contribution")==="active"&&b("persists_sleep"),damage_hp:n("damage_hp"),damage_mode:s("damage_mode"),visibility:vis};
    }else if(method==="tick")inputs={damage_hp:n("damage_hp"),damage_mode:s("damage_mode")};
    else if(method==="cleanse"){let ids=v.effect_ids??[];if(s("cleanse_method")==="purgation")ids=[...ids].reverse();inputs={method:s("cleanse_method"),effect_ids:ids,budget:n("budget")};}
    else if(method==="rest")inputs={sleep:b("sleep")};
    else if(method==="afterglow")inputs={donor_token_id:s("donor"),actual_mp_drained:n("mp")};
    else if(method==="transfer_afterglow")inputs={recipient_token_id:s("recipient")};
    else if(method==="age")inputs={seconds:n("seconds")};
    else if(method==="release_donor")inputs={donor_token_id:s("donor")};
    else inputs={visibility:vis};
  }else if(family==="hex"){
    if(method==="expose"){const basis=s("basis")==="ambient"?{kind:"ambient",tier:n("tier"),minutes:n("tier")===3?n("minutes"):null}:{kind:s("basis"),value:n("value")};inputs={basis,threshold:n("threshold"),environmental:b("environmental"),crisis_id:crypto.randomUUID(),visibility:vis};}
    else if(method==="reduce")inputs={amount:n("reduction"),threshold:n("threshold")};
    else if(method==="drain"){const mana_drains=s("drains").trim().split(/\n/).filter(x=>x.trim()).map(line=>{const p=line.split(",").map(x=>x.trim());if(p.length!==2||!p[0]||!p[1]||!Number.isFinite(Number(p[1])))throw new Error("Use exact pool ID,amount pairs.");return{resource_id:p[0],amount:Number(p[1])};});inputs={eligible_pool_ids:v.pools??[],mana_drains,health_damage:n("health_damage"),damage_mode:"manual"};}
    else if(method==="treat")inputs={quality:n("quality")};
    else if(method==="resolve_crisis")inputs={d100:n("d100")};
    else if(method==="close_crisis")inputs={exceptional_treatment:b("exceptional")};
    else if(method==="chronic")inputs={burden_particles:n("burden"),inoculation:n("inoculation")};
    else inputs={visibility:vis};
  }else{
    inputs={profile};
    const duration={unit:s("unit"),remaining:n("duration")};
    if(method==="contact")inputs={profile,source_token_id:s("source"),threshold:n("threshold"),application:{amount:n("amount")},release:b("release"),duration:b("release")?duration:null,extended:b("release")&&b("extended"),visibility:vis};
    else if(method==="release")inputs={profile,duration,extended:b("extended")};
    else if(method==="reduce")inputs={profile,amount:n("reduction"),threshold:n("threshold")};
    else if(method==="elapse")inputs={profile,unit:s("unit"),amount:n("duration")};
    else if(method==="break_charm")inputs={profile,attacker_token_id:s("attacker"),actual_ally:b("actual_ally")};
    else if(method==="clock")inputs={profile,buildup_due_round:n("due"),clear_buildup:b("clear_buildup"),end_active:b("end_active")};
    else if(method==="confusion")inputs={profile,action_id:s("action_id"),d3:n("d3"),intended_token_id:s("intended")||null,alternate_token_id:s("alternate")||null};
    else if(method==="visibility")inputs={profile,visibility:vis};
  }
  return {type:`update_mystaria_${family==="psychic"?"psychic":family==="hex"?"hex":"toxicity"}`,token_id:t.id,method,inputs,reason,dm_confirmed:true};
}
export function createExceptionPanel({request,change,markDraft}){
  const form=el("exception-status-form"),fields=el("exception-status-fields"),result=el("exception-status-result"),confirm=el("exception-status-confirm"),f=form.elements;
  let state,token,plan,generation=0;
  const invalidate=()=>{generation++;plan=null;confirm.disabled=true;result.textContent="";};
  const select=(k,label,choices,multi=false,initial=null)=>{
    const field=document.createElement("select");field.name=k;field.multiple=multi;if(multi)field.size=4;
    for(const [value,text] of choices)field.append(new Option(text,String(value)));
    if(initial!=null)field.value=String(initial);return attach(label,field);
  };
  const attach=(label,field)=>{const l=document.createElement("label");l.append(document.createTextNode(label),field);fields.append(l);return field;};
  const input=(k,label,value="",type="number")=>{const x=document.createElement("input");x.name=k;x.type=type;if(type==="number")x.step="any";x.value=value??"";return attach(label,x);};
  const box=(k,label)=>{const x=document.createElement("input");x.type="checkbox";x.name=k;return attach(label,x);};
  const area=(k,label)=>{const x=document.createElement("textarea");x.name=k;x.rows=3;return attach(label,x);};
  const visibility=()=>select("visibility","Visibility",V);
  const damageFields=()=>{input("damage_hp","Reviewed actual ordinary HP damage (blank = preview only)");select("damage_mode","Actual HP routing",[["automatic","Apply reviewed ordinary HP damage (non-knockout)"],["manual","Already DM-adjudicated; no additional HP mutation"]]);};
  const durationFields=()=>{select("unit","Duration unit",[["rounds","Rounds"],["seconds","Actual seconds"]]);input("duration","Actual duration (Confusion/Anger/Fear 1 or 3 rounds; Charm 3; Sleep up to 3 rounds or 60s)");box("extended","Final triggering spell legally paid extra Duration");};
  function methods(){const m=f.method.value;f.method.replaceChildren(...METHODS[f.family.value].map(([v,t])=>new Option(t,v)));if(METHODS[f.family.value].some(([v])=>v===m))f.method.value=m;}
  function draw(){
    fields.replaceChildren();if(!token)return;
    const family=f.family.value,m=f.method.value,t=token,others=[["","Choose a creature"],...state.tokens.filter(x=>x.id!==t.id&&x.kind!=="object").map(x=>[x.id,x.name])];
    const all=[["","None / no valid target"],...state.tokens.map(x=>[x.id,x.name])];
    if(family==="toxicity"){
      if(m==="gain"){
        select("contribution","Contribution",[["active","Ongoing effect"],["residual","Instant residue"]]);input("name","Actual effect name","","text");
        select("basis","Actual dose basis",[["reviewed","DM-reviewed points"],["actual_healing","Half actual magical Health restored"],["healing_potion","Half unmodified base healing"],["mana_potion","4× unmodified base MP restoration"],["painkiller","Half unmodified base Shimmer restoration"],["recipe","Approved base recipe category & Quality"]]);
        input("value","Value (actual or unmodified base; unused for recipe)");select("category","Recipe category",["light","standard","heavy","extreme"].map(x=>[x,title(x)]));input("quality","Recipe Quality I–V",1);box("persists_sleep","Actual special Mutagen persists through sleep");damageFields();visibility();
      }else if(m==="tick")damageFields();
      else if(m==="cleanse"){select("cleanse_method","Actual counter",[["purgation","Purgation (newest first)"],["bloodwash","Bloodwash (oldest first)"],["cleanse","Eligible Cleanse"]]);select("effect_ids","Actual whole ongoing contributions",(t.mystaria_toxicity?.active??[]).map(x=>[x.id,`${x.name} · ${x.amount}`]),true);input("budget","Actual reviewed removal capacity");}
      else if(m==="rest")box("sleep","Actual qualifying sleep (also ends ordinary ongoing effects)");
      else if(m==="afterglow"){select("donor","Actual distinct donor",others);input("mp","Actual eligible MP already drained");}
      else if(m==="transfer_afterglow")select("recipient","Actual whole-Afterglow recipient",others);
      else if(m==="age")input("seconds","Actual elapsed in-world seconds");
      else if(m==="release_donor")select("donor","Actual donor ID (DM-approved reset scope)",(t.mystaria_toxicity?.used_donors??[]).map(id=>[id,state.tokens.find(x=>x.id===id)?.name??id]));
      else visibility();
    }else if(family==="hex"){
      if(m==="expose"){select("basis","Actual exposure basis",[["points","Reviewed acute points"],["particles","Actual rapidly absorbed particles ×10"],["cloud","Eligible cloud Spell Power"],["ambient","Actual effective Haze tier"]]);input("value","Actual value (unused for ambient)");input("tier","Effective Haze 0–5",0);input("minutes","Actual minutes (Haze III only)");input("threshold","Actual applicable Hex threshold",t.mystaria_hex?.threshold??threshold(t));box("environmental","Once-per-affected-turn environmental exposure");visibility();}
      else if(m==="reduce"){input("reduction","Actual eligible acute reduction");input("threshold","Applicable Hex threshold",t.mystaria_hex?.threshold??threshold(t));}
      else if(m==="drain"){const r=t.mystaria_resources,choices=[["personal_mana",`Personal mana · ${r?.personal_mana?.current??"unknown"}`],...(r?.reserves??[]).filter(x=>["enchantment","implement"].includes(x.kind)).map(x=>[x.id,`${x.label} · ${x.current??"unknown"} · ID ${x.id}`])];select("pools","Every actual applicable mana pool",choices,true);area("drains","Actual drains, one exact pool_id,amount per line");input("health_damage","Actual separately adjudicated HP damage after pools exhausted",0);}
      else if(m==="treat")input("quality","Highest effective treatment Quality I–V",1);
      else if(m==="resolve_crisis")input("d100","Actual one medical outcome D100");
      else if(m==="close_crisis")box("exceptional","Actual exceptional treatment resolved crisis without conventional outcome roll");
      else if(m==="chronic"){input("burden","Separately adjudicated chronic burden particles",t.mystaria_hex?.burden_particles);input("inoculation","Actual inoculation tier 0–V",t.mystaria_hex?.inoculation);}
      else visibility();
    }else{
      select("profile","Mental profile",PHASES.map(x=>[x,title(x)]),false,m==="wake"?"sleep":m==="break_charm"?"charm":m==="confusion"?"confusion":null);
      if(m==="contact"){select("source","Actual Psychic source",others);input("threshold","Actual applicable mental threshold",threshold(t));input("amount","Actual delivered buildup (after applicable modifiers)");box("release","Release actual status on this qualifying contact");durationFields();visibility();}
      else if(m==="release")durationFields();
      else if(m==="reduce"){input("reduction","Actual qualified reduction");input("threshold","Actual applicable mental threshold",threshold(t));}
      else if(m==="elapse"){select("unit","Actual duration unit",[["rounds","Rounds"],["seconds","Seconds"]]);input("duration","Actual elapsed");}
      else if(m==="break_charm"){select("attacker","Actual provoking attacker",others);box("actual_ally","Actual charmer's ally (attack already resolved)");}
      else if(m==="clock"){input("due","Reviewed buildup expiry round (blank unset)");box("clear_buildup","Clear actual expired buildup");box("end_active","DM rules active condition ends too");}
      else if(m==="confusion"){input("action_id","Exact actual qualifying action ID","","text");input("d3","Actual D3");select("intended","Actual intended target",all);select("alternate","Psychic-chosen actual valid alternate (D3=1 only)",all);}
      else if(m==="visibility")visibility();
    }
  }
  f.family.onchange=()=>{invalidate();methods();draw();markDraft();};
  f.method.onchange=()=>{invalidate();draw();markDraft();};
  form.oninput=()=>{invalidate();markDraft();};
  form.onsubmit=async e=>{
    e.preventDefault();if(!token||!state)return;invalidate();const gen=generation,expected_revision=state.revision;
    try{
      const values={reason:f.reason.value};
      for(const x of fields.querySelectorAll("input,select,textarea"))values[x.name]=x.type==="checkbox"?x.checked:x.multiple?[...x.selectedOptions].map(o=>o.value):x.value;
      const operation=buildExceptionOperation(f.family.value,f.method.value,token,values);
      const response=await request("/api/commands",{encounter_id:state.encounter_id,expected_revision,request_id:crypto.randomUUID(),operations:[operation],preview_only:true});
      if(gen!==generation||state.revision!==expected_revision)return;
      const after=response.state.tokens.find(x=>x.id===operation.token_id);const lines=[describe(after)];
      if(f.family.value==="toxicity"){const c=response.state.mystaria_toxicity_log.at(-1).calculation;lines.push(`Dose ${c.dose??"—"} · half-gain reference ${c.full_gain_half_reference??"—"} · end-turn reference ${c.end_turn_reference??"—"} · reviewed HP ${c.reviewed_hp_damage??"pending"}`);if(c.awaiting_ruling){lines.push("Review actual damage or knockout routing before applying.");result.textContent=lines.join("\n");return;}}
      if(f.family.value==="psychic"&&f.method.value==="confusion")lines.push("Reviewed outcome: "+response.state.mystaria_psychic_log.at(-1).confusion_outcome+". No target/action execution inferred.");
      result.textContent=lines.join("\n");plan={operation,expected_revision};confirm.disabled=false;
    }catch(error){if(gen===generation)result.textContent=error.message;}
  };
  confirm.onclick=()=>{const p=plan;if(!p||p.expected_revision!==state.revision)return;invalidate();change([p.operation],"Reviewed status exception recorded",p.expected_revision);};
  return (selected,board)=>{
    const fresh=state?.encounter_id!==board.encounter_id||state?.revision!==board.revision||token?.id!==selected?.id;
    token=selected?.kind==="object"?null:selected;state=board;if(!fresh)return;
    invalidate();form.hidden=!token;el("exception-status-summary").textContent=describe(token);methods();draw();
  };
}
