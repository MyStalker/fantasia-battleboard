import {STAT_FIELDS} from "./resources.js";

const FORMAT="mystaria-battleboard-character-v1";
const fields=[...STAT_FIELDS,["equipment_defenses","Equipment defenses (DM notes)"],["abilities","Abilities (DM notes)"]];
const has=(obj,key)=>Object.prototype.hasOwnProperty.call(obj??{},key);
const byId=id=>document.getElementById(id);
const node=(tag,text)=>{const e=document.createElement(tag);if(text!==undefined)e.textContent=text;return e;};
const valueText=v=>v===null||v===undefined?"Unknown":String(v);

// Display only candidates actually supplied by the sheet; the engine validates
// the full snapshot and the final live token before preview/commit.
export function reconciliationChoices(token,snapshot,ruleset) {
  const ref=token?.mystaria_character_ref, incoming=snapshot?.character_ref;
  if(!ref||!incoming||token.kind==="object"||ref.source!==incoming.source||ref.character_id!==incoming.character_id)
    throw new Error("Select the exact imported character and matching source identity.");
  if(snapshot.format!==FORMAT||snapshot.ruleset?.id!==ruleset?.id||snapshot.ruleset?.version!==ruleset?.version||ruleset?.id!=="mystaria")
    throw new Error("Use a reviewed snapshot for this exact current Mystaria ruleset.");
  const candidates=[], omitted=[];
  function add(id,label,live,incoming) {
    if(live!==incoming) candidates.push({id,label,before:live,after:incoming});
  }
  if(has(snapshot,"name")) add("name","Name",token.name,snapshot.name);
  for(const [key,label] of fields)
    if(has(snapshot.stats,key)) add("stats."+key,label,token.mystaria_stats?.[key]??null,snapshot.stats[key]);
  for(const [key,label] of [["health","Health"],["shimmer","Shimmer"],["personal_mana","Personal mana"]]) {
    if(!has(snapshot[key],"max")) continue;
    const live=key==="health"?token.hp:token.mystaria_resources?.[key];
    if(!live) omitted.push(label+" pool is not present on the token; use manual controls.");
    else add("max."+key,label+" maximum",live.max,snapshot[key].max);
  }
  for(const incoming of (snapshot.reserves??[])) {
    const live=token.mystaria_resources?.reserves?.find(p=>p.id===incoming.id);
    if(!live||live.kind!==incoming.kind) {
      omitted.push("Reserve "+String(incoming.id)+" is new or has a changed kind; manage it manually.");
      continue;
    }
    for(const key of ["label","max"]) if(has(incoming,key))
      add("reserve."+incoming.id+"."+key,live.label+" · "+(key==="max"?"maximum":"label"),live[key],incoming[key]);
  }
  return {candidates,omitted};
}

export function createCharacterReconciliation({request,change,markDraft}) {
  const panel=byId("character-reconcile-panel"),form=byId("character-reconcile-form"),
    choices=byId("character-reconcile-choices"),compare=byId("character-reconcile-compare"),
    preview=byId("character-reconcile-preview"),confirm=byId("character-reconcile-confirm"),
    result=byId("character-reconcile-result"),note=byId("character-reconcile-note"),text=form.elements.snapshot;
  let activeToken,activeState,identity,revision,generation=0,comparison=null,approved=null;
  const invalidatePreview=()=>{
    generation++;approved=null;confirm.disabled=true;result.textContent="";
  };
  const clearComparison=()=>{
    invalidatePreview();comparison=null;choices.replaceChildren();note.textContent="";preview.disabled=true;
  };
  const selected=()=>[...choices.querySelectorAll('input[type="checkbox"]:checked')].map(e=>e.value);
  function render(token,state) {
    const next=[state.encounter_id,token?.id].join("/");
    const shown=state.ruleset?.id==="mystaria"&&Boolean(token?.mystaria_character_ref)&&token.kind!=="object";
    panel.hidden=!shown;
    if(identity!==next){text.value="";panel.open=false;clearComparison();}
    else if(revision!==state.revision) clearComparison();
    identity=next;revision=state.revision;activeToken=token;activeState=state;
  }
  text.addEventListener("input",()=>{markDraft();clearComparison();});
  compare.addEventListener("click",()=>{
    clearComparison();
    try {
      const snapshot=JSON.parse(text.value);
      const diff=reconciliationChoices(activeToken,snapshot,activeState.ruleset);
      comparison={snapshot,encounter:activeState.encounter_id,token:activeToken.id,revision};
      for(const field of diff.candidates){
        const checkbox=node("input");checkbox.type="checkbox";checkbox.value=field.id;
        const label=node("label");label.className="toggle";
        const copy=node("span",field.label+": "+valueText(field.before)+" → "+valueText(field.after));
        label.append(checkbox,copy);choices.append(label);
      }
      note.textContent=[diff.candidates.length?"Select only the fields the DM has approved.":"No eligible changed fields.",
                        ...diff.omitted].join(" ");
    } catch(error){note.textContent=error.message;}
  });
  choices.addEventListener("change",()=>{
    markDraft();invalidatePreview();preview.disabled=!comparison||selected().length===0;
  });
  form.addEventListener("submit",async event=>{
    event.preventDefault();invalidatePreview();
    if(!comparison||!selected().length||comparison.revision!==revision||comparison.token!==activeToken?.id)return;
    const ticket=generation,base=comparison;
    const operation={type:"reconcile_mystaria_character",token_id:base.token,snapshot:base.snapshot,
      selected_fields:selected(),dm_confirmed:true};
    try {
      const proposed=await request("/api/commands",{request_id:crypto.randomUUID(),encounter_id:base.encounter,
        expected_revision:base.revision,operations:[operation],preview_only:true});
      if(ticket!==generation||revision!==base.revision||activeToken?.id!==base.token||activeState.encounter_id!==base.encounter)return;
      const token=proposed.state.tokens.find(t=>t.id===base.token);
      if(!token?.mystaria_character_ref?.latest_review)throw new Error("No verified review in proposed token.");
      approved={operation,revision:base.revision,encounter:base.encounter,token:base.token};
      const actual=reconciliationChoices(activeToken,base.snapshot,activeState.ruleset).candidates
        .filter(c=>operation.selected_fields.includes(c.id));
      result.textContent=actual.map(c=>c.label+": "+valueText(c.before)+" → "+valueText(c.after)).join("\n")
        +"\nLive current resources, Guard state, conditions, actions, position and initiative remain unchanged."
        +"\nSource revision reviewed: "+token.mystaria_character_ref.latest_review.revision;
      confirm.disabled=false;
    } catch(error){if(ticket===generation)result.textContent=error.message;}
  });
  confirm.addEventListener("click",()=>{
    if(!approved||revision!==approved.revision||activeToken?.id!==approved.token||activeState.encounter_id!==approved.encounter)return;
    const review=approved;clearComparison();
    change([review.operation],"Selected character fields reconciled; encounter state preserved",review.revision);
  });
  return render;
}
