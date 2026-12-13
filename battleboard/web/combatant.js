import {allPools, blankResources, breakThreshold, STAT_FIELDS} from "./resources.js";

const byId = id => document.getElementById(id);
const node = (tag, text) => { const e = document.createElement(tag); if (text != null) e.textContent = text; return e; };
const number = e => e.value === "" ? null : e.valueAsNumber;
const tri = e => e.value === "" ? null : e.value === "true";
const select = (name, choices, value) => {
  const e=node("select"); e.name=name;
  for (const [v,label] of choices) e.add(new Option(label,v));
  e.value=value??""; return e;
};
const input = (name,type,value,{min,step,maxLength,required}={}) => {
  const e=node("input"); e.name=name; e.type=type;
  if(type==="checkbox") e.checked=!!value; else e.value=value??"";
  if(min!=null)e.min=min;
  if(step!=null)e.step=step;
  if(maxLength)e.maxLength=maxLength;
  if(required)e.required=true;
  return e;
};
const label = (title,e) => {const l=node("label",title); l.append(e); return l;};
const yesNo=[["","Unknown"],["true","Yes"],["false","No"]];
const visibility=[["dm","DM only"],["player","Player visible"]];
const guardStates=[["","Unknown"],["dormant","Dormant"],["active","Active"],["broken","Broken"],["unavailable","Unavailable"]];
const numeric=(name,v,whole=false,min=0)=>input(name,"number",v,{min,step:whole?1:"any"});
const find=(parent,name)=>parent.querySelector(`[name="${name}"]`);
const poolFields=(parent,p,whole=false)=>{
  parent.append(label("Current",numeric("current",p.current,whole)),label("Maximum",numeric("max",p.max,whole)),
    label("Visibility",select("visibility",visibility,p.visibility)),label("Show token bar",input("show_bar","checkbox",p.show_bar)));
};
function readPool(parent) {
  return {current:number(find(parent,"current")),max:number(find(parent,"max")),
    visibility:find(parent,"visibility").value,show_bar:find(parent,"show_bar").checked};
}
function group(title) { const g=node("fieldset"); g.append(node("legend",title)); return g; }

export function createCombatantPanel({change,markDraft}) {
  const resourceForm=byId("combatant-resources-form"), statForm=byId("combatant-stats-form"),
    adjustForm=byId("combatant-adjust-form"), breakForm=byId("combatant-break-form"), details=byId("combatant-details");
  let selected,revision,extra,health,shimmer,mana,guard;
  const draft=()=>markDraft();
  for (const f of [resourceForm,statForm,adjustForm,breakForm]) f.addEventListener("input",draft);
  function addReserve(p) {
    const row=group("Independent reserve"); row.className="reserve-row"; row.dataset.id=p.id;
    row.append(label("Label",input("label","text",p.label,{maxLength:80,required:true})),
      label("Reserve type",select("kind",[["enchantment","Enchantment"],["implement","Implement"],
        ["external_mana","Other mana source"],["other","Other resource"]],p.kind)));
    poolFields(row,p);
    const remove=node("button","Remove reserve"); remove.type="button";
    remove.onclick=()=>{row.remove();draft();}; row.append(remove);
    extra.append(row);
  }
  const reason = f => f.elements.reason.value.trim();
  const operation=(type,fields)=>change([{type,token_id:selected.id,dm_confirmed:true,...fields}],
    "Mystaria combatant updated",revision);
  resourceForm.onsubmit=e=>{
    e.preventDefault();
    const resources={qualifying_hero:tri(find(guard,"qualifying_hero")),health_bar:find(health,"health_bar").checked,
      shimmer:{...readPool(shimmer),state:find(shimmer,"state").value||null},personal_mana:readPool(mana),
      reserves:[...extra.children].map(row=>({...readPool(row),id:row.dataset.id,label:find(row,"label").value.trim(),kind:find(row,"kind").value})),
      break_hours_remaining:number(find(guard,"break_hours_remaining")),knockout_count:number(find(guard,"knockout_count")),
      unconscious:tri(find(guard,"unconscious")),unconscious_hours_remaining:number(find(guard,"unconscious_hours_remaining"))};
    operation("set_mystaria_resources",{resources,hp:{current:number(find(health,"current")),max:number(find(health,"max"))},reason:reason(resourceForm)});
  };
  statForm.onsubmit=e=>{
    e.preventDefault();
    const statistics=Object.fromEntries(STAT_FIELDS.map(([field])=>[field,number(statForm.elements[field])]));
    for (const field of ["equipment_defenses","abilities"]) statistics[field]=statForm.elements[field].value.trim()||null;
    operation("set_mystaria_stats",{statistics});
  };
  adjustForm.onsubmit=e=>{e.preventDefault();operation("adjust_mystaria_resource",{resource_id:adjustForm.elements.resource_id.value,
    delta:number(adjustForm.elements.delta),reason:reason(adjustForm)});};
  breakForm.onsubmit=e=>{e.preventDefault();operation("record_shimmer_break",{post_mitigation_damage:number(breakForm.elements.damage),
    reason:reason(breakForm)});};
  return function render(token,state) {
    selected=token; revision=state.revision;
    details.hidden=!token||token.kind==="object";
    byId("combatant-selected").textContent=details.hidden?"Select a character token.":`${token.name} · ${token.id}`;
    if(details.hidden)return;
    const r=token.mystaria_resources??blankResources();
    const summary=byId("combatant-summary"); summary.replaceChildren();
    for(const p of allPools({...token,mystaria_resources:r})) {
      const line=node("div",`${p.label}: ${p.current??"?"} / ${p.max??"?"}`);line.style.color=p.color;summary.append(line);
    }
    const last=[...(state.mystaria_resource_log??[])].reverse().find(e=>e.token_id===token.id);
    byId("combatant-last").textContent=last?`Latest resource event: ${last.reason} · ${last.changes.map(c=>`${c.resource_id}: ${c.before?.current??"?"} → ${c.after?.current??"?"}`).join("; ")}${last.emergency_break? ` · Negated ${last.emergency_break.negated_damage} damage (threshold ${last.emergency_break.threshold})`:""}`:"No recorded resource changes.";
    health=group("Ordinary Health"); health.append(label("Current",numeric("current",token.hp?.current,true)),
      label("Maximum",numeric("max",token.hp?.max,true)),label("Show token bar",input("health_bar","checkbox",r.health_bar)));
    shimmer=group("Shimmer Reserve"); poolFields(shimmer,r.shimmer,true); shimmer.append(label("Guard state",select("state",guardStates,r.shimmer.state)));
    const match=node("button","Set Shimmer maximum to Health maximum"); match.type="button";
    match.onclick=()=>{find(shimmer,"max").value=find(health,"max").value;draft();}; shimmer.append(match);
    mana=group("Personal mana");poolFields(mana,r.personal_mana);
    guard=group("Guard and incapacitation (manual)");guard.append(label("Qualifying Hero",select("qualifying_hero",yesNo,String(r.qualifying_hero??""))),
      label("Break hours remaining",numeric("break_hours_remaining",r.break_hours_remaining)),
      label("Knockouts recorded",numeric("knockout_count",r.knockout_count,true)),
      label("Unconscious",select("unconscious",yesNo,String(r.unconscious??""))),
      label("Unconscious hours remaining",numeric("unconscious_hours_remaining",r.unconscious_hours_remaining)));
    extra=node("div");
    for (const p of r.reserves)addReserve(p);
    const add=node("button","Add independent reserve");add.type="button";add.onclick=()=>{
      if(extra.children.length>=24)return;addReserve({id:crypto.randomUUID(),label:"New reserve",kind:"enchantment",current:null,max:null,visibility:"dm",show_bar:true});draft();};
    byId("combatant-resource-fields").replaceChildren(health,shimmer,mana,guard,extra,add);
    const stats=token.mystaria_stats??{};
    const sf=byId("combatant-stat-fields");sf.replaceChildren(...STAT_FIELDS.map(([field,title])=>label(title,numeric(field,stats[field],field==="level",field==="level"?1:-1000000))));
    for(const [field,title] of [["equipment_defenses","Equipment defenses (DM notes)"],["abilities","Racial, supernatural and other abilities (DM notes)"]]){
      const e=node("textarea");e.name=field;e.value=stats[field]??"";e.maxLength=2000;sf.append(label(title,e));
    }
    for (const form of [resourceForm,adjustForm,breakForm]) form.elements.reason.value="";
    const picker=adjustForm.elements.resource_id;picker.replaceChildren();
    for(const p of allPools({...token,mystaria_resources:r}))if(p.current!=null&&p.max!=null)picker.add(new Option(p.label,p.id));
    adjustForm.elements.delta.value="";adjustForm.querySelector("button").disabled=!picker.options.length;
    breakForm.elements.damage.value="";
    const threshold=breakThreshold(token);
    byId("combatant-break-threshold").textContent=threshold==null?"Threshold unknown; supply approved Health, Shimmer and Hero eligibility.":`Emergency threshold: ${threshold} post-mitigation damage. Dormant intact guard only; negates that ordinary hit, not falling/status damage.`;
    breakForm.querySelector("button").disabled=threshold==null||threshold<=0||r.shimmer.state!=="dormant"||r.shimmer.current!==r.shimmer.max;
  };
}
