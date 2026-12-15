import {activeNamed, createStatusesPanel, namedRestrictions} from "./statuses.js";
import {actionBudget,createActionsPanel} from "./actions.js";
import {createDirectAttackPanel} from "./direct-attack.js";
import {createCombatantPanel} from "./combatant.js";
import {createCharacterReconciliation} from "./character-reconciliation.js";
import {createEnvironmentPanel} from "./environment.js";
import {createMediumPanel} from "./medium.js";
import {createAdvancedStatusPanel, advancedSummary} from "./advanced-status.js";
import {createExceptionPanel} from "./exception-status.js";
import {Board} from "./board.js";
import {createMechanicalHistoryPanel} from "./mechanical-history.js";
import {availablePanels, panelAvailable, tokenSelectionPanel, initialDocks, transitionDocks, renderDockVisibility, turnContext, renderSelectedContext} from "./workspace.js";
import {usesPathfinder, usesMystaria, rulesetLabel, tokenSharingFields} from "./rulesets.js";
import {badgeWidth, conditionBadges, conditionIcon, drawConditionBadge} from "./conditions.js";
import {makePlayerPng} from "./player.js";
import {buildRecapZip} from "./recap.js";
import {drawPortrait, regionColor, tokenOutline} from "./renderer.js";
import {formatDistance} from "./ruler.js";
import {terrainColors} from "./geometry.js";
import {activeMovement, parseWaypoints, geometricLength, describeTraversal} from "./movement.js";
import {DEFAULT_REACH_FT} from "./reach.js";
import {sideSupport, sideTokenText} from "./side-view.js";
import {movementText} from "./tactical-map.js";

const element = (id) => document.getElementById(id);
const tokenForm = element("token-form");
const arenaForm = element("arena-form");
const sideMapForm = element("side-map-form");
const terrainForm = element("terrain-form");
const effectForm = element("effect-form");
const cropForm = element("crop-form");
const tokenSharing = element("token-sharing-form");
const playerDialog = element("player-dialog");
const historyDialog = element("history-dialog");
const historySteps = element("history-steps");
const historyStatus = element("history-status");
const initiativePanel = element("initiative-panel");
const initiativeForm = element("initiative-form");
const conditionForm = element("condition-form");
const tokenShareFields = ["name", "portrait", "hp", "ac", "altitude", "initiative", "conditions"];
const tokenStatShareFields = ["hp", "ac", "altitude", "initiative", "conditions"];
let editingCondition = null;
let state, key, selectedToken, selectedTerrain, busy = false;
let selectedEffect = "";
let undoCount = 0, redoCount = 0, draft = false, syncing = false;
let initiativeOrder = [];
let activePanel="tokens", docks=initialDocks(), initiativeRenderKey=null, inspectorScroll=0, initiativeScroll=0;
const movementPolicyForm = element("movement-policy-form");
const movementTurnForm = element("movement-turn-form");
const movementActionsForm = element("movement-actions-form");
const movementPathForm = element("movement-path-form");
let movementPreview = null;
let movementDraftRevision = 0;
let movementRenderIdentity = null;
let movementPathOwner = null;
const renderMedium = createMediumPanel({request,change,markDraft:()=>{draft=true;}});
const renderEnvironment = createEnvironmentPanel({request,change,markDraft:()=>{draft=true;}});
const renderCombatant = createCombatantPanel({request,change,markDraft:()=>{draft=true;}});
const renderActions = createActionsPanel({change,markDraft:()=>{draft=true;}});
const renderDirectAttack = createDirectAttackPanel({request,change,markDraft:()=>{draft=true;}});
const renderExceptions = createExceptionPanel({request,change,markDraft:()=>{draft=true;}});
const renderAdvancedStatus = createAdvancedStatusPanel({request,change,markDraft:()=>{draft=true;}});
const renderStatuses = createStatusesPanel({request,change,markDraft:()=>{draft=true;}});
const renderMechanicalHistory=createMechanicalHistoryPanel({request});


for (const form of [tokenForm, arenaForm, sideMapForm, terrainForm, cropForm, tokenSharing, conditionForm]) {
  form.addEventListener("input", () => { draft = true; });
}

const board = new Board(element("board"), {
  paintCaptured: captureTerrainPaint,
  select: (kind, id) => {
    if (kind === "token" && element("movement-plan-drag").checked) {
      if (id !== selectedToken) status("Select the intended movement token before capturing waypoints.", true);
      return;
    }
    return kind === "token" ? selectToken(id) : selectRegion(id);
  },
  move: (kind, target, position, revision) => {
    if (kind === "token") {
      if (usesMystaria(state) && element("movement-plan-drag").checked) {
        if (target.id !== selectedToken) return status("Dragging another token is disabled during path planning.", true);
        const input = movementPathForm.elements.waypoints;
        const next = [position.x, position.y, position.absolute_z_ft ?? target.absolute_z_ft].join(", ");
        input.value = [input.value.trim(), next].filter(Boolean).join("\n");
        invalidateMovementPreview();
        status("Waypoint captured. No position or movement budget changed.");
        return;
      }
      const {absolute_z_ft = target.absolute_z_ft, support, x, y} = position;
      const operation = {type: "move_token", token_id: target.id,
        position: {x, y, z_ft: absolute_z_ft, ...(support !== undefined && {support})}};
      return change([operation], usesPathfinder(state) ? "Token moved" : "Position corrected (no movement spent)", revision);
    }
    if (kind === "region" && target.mystaria_medium) return status("Managed material tiles use Fire / Ash controls.",true);
    if (kind === "region" && target.paint_layer) return status("Painted cells keep their grid coordinates; use brush/erase.",true);
    if (kind === "effect") return change([{type: "put_effect", effect: {...target, ...position}}], "Burst moved", revision);
    return change([{type: "put_terrain", terrain: {...target, ...position}}], "Region moved", revision);
  },
  artChanged: () => { renderPortrait(); drawInitiativePortraits(); },
  placeEffect: placeBurst,
  placeToken: addToken,
  sideDetails: (token) => {
    const help = element("board-help");
    const message = board.placeTokenKind ? "Click to place at X and elevation. Esc cancels."
      : board.measureMode === "burst" ? measureHelp.burst
      : sideTokenText(token, state.terrain, state.arena.feet_per_square);
    if (help.textContent !== message) help.textContent = message;
  },
  measured: (measurement, active) => {
    const output = element("ruler-distance");
    const unit = measurement.squares === 1 ? "movement square" : "movement squares";
    const text = active ? `PF1e ${formatDistance(measurement.feet)} · ${measurement.squares} ${unit}` : "";
    if (output.textContent !== text) output.textContent = text;
    element("clear-ruler").disabled = !active;
  },
  rangeMeasured: (measurement, withinReach, hasSource, outOfCombat, sight) => {
    const output = element("range-distance");
    let text = hasSource ? "Select a target" : "";
    if (measurement) {
      const {feet, elevationFeet, spatialFeet} = measurement;
      const elevation = (elevationFeet > 0 ? "+" : "") + formatDistance(elevationFeet);
      text = `Horizontal ${formatDistance(feet)} · ${measurement.measurement === "geometric_only" ? "3D base distance" : "Projectile"} ${formatDistance(spatialFeet)} · Elevation ${elevation}`;
      if (measurement.measurement === "geometric_only") {
        text += ` · Body gap ${measurement.bodyGapFeet == null ? "unknown (height needed)" : formatDistance(measurement.bodyGapFeet)} · No reach ruling`;
      }
      if (outOfCombat) text += " · Out of combat";
      else if (withinReach !== null) text += withinReach ? " · Within reach" : " · Out of reach";
      if (sight) text += " · " + sight;
    }
    if (output.textContent !== text) output.textContent = text;
  },
});

function status(message, error = false) {
  const output = element("status");
  output.textContent = message;
  output.classList.toggle("error", error);
}

async function request(path, body, contentType = "application/json") {
  const headers = key ? {"X-Battleboard-Key": key} : {};
  const options = body === undefined ? {headers} : {
    method: "POST", headers: {...headers, "Content-Type": contentType},
    body: contentType === "application/json" && !(body instanceof Blob) ? JSON.stringify(body) : body,
  };
  const response = await fetch("." + path, options);
  const data = await response.json();
  if (!response.ok) {
    if (data.state) {
      acceptEditorView(data);
      render();
    }
    throw new Error(data.error || "The editor could not complete the request.");
  }
  return data;
}

const diceDialog = element("dice-dialog");
let pendingRoll;

function diceText(roll) {
  const sign = roll.modifier < 0 ? "−" : "+";
  const modifier = roll.modifier ? ` ${sign} ${Math.abs(roll.modifier)}` : "";
  return `${roll.formula} [${roll.dice.join(", ")}]${modifier} = ${roll.total}`;
}

async function refreshDiceLog() {
  const {entries} = await request("/api/dice");
  element("dice-log").replaceChildren(...entries.map(entry => {
    const item = document.createElement("li");
    const details = document.createElement("details");
    const summary = document.createElement("summary");
    const result = entry.result;
    const date = new Date(entry.time).toLocaleString();
    const lines = entry.kind === "attack" ? [
      `Attack: ${diceText(result.attack)} vs AC ${result.attack.target}`,
      ...(result.confirmation ? [`Confirmation: ${diceText(result.confirmation)} vs AC ${result.confirmation.target} (${result.confirmation.success ? "confirmed" : "failed"})`] : []),
      ...(result.save ? [`Save: ${diceText(result.save)} vs DC ${result.save.target}`] : []),
      ...result.damage_rolls.flatMap(part => part.rolls.map(roll => `${part.type}: ${diceText(roll)}`)),
      ...result.damage_by_type.map(part => `${part.type}: ${part.rolled} rolled, ${part.after_save} after save, ${part.reduced} blocked, +${part.vulnerability_bonus} vulnerability = ${part.total}`),
    ] : result.rolls.map(roll => `${roll.label ? roll.label + ": " : ""}${diceText(roll)}`);
    const headline = entry.kind === "attack"
      ? `${result.label || "Attack"} · ${result.outcome} · ${result.total_damage} damage`
      : lines.join(" · ");
    summary.textContent = `${date} · ${entry.source} · ${headline}`;
    details.append(summary);
    for (const line of lines) {
      const paragraph = document.createElement("p");
      paragraph.textContent = line;
      details.append(paragraph);
    }
    item.append(details);
    return item;
  }));
}

function reportDiceError(error) {
  element("dice-status").textContent = error.message;
}

element("open-dice").addEventListener("click", () => {
  if (!key) return;
  diceDialog.showModal();
  refreshDiceLog().catch(reportDiceError);
});
element("close-dice").addEventListener("click", () => diceDialog.close());
element("refresh-dice").addEventListener("click", () => refreshDiceLog().catch(reportDiceError));
for (const button of diceDialog.querySelectorAll("[data-die]")) {
  button.addEventListener("click", () => { element("dice-formula").value = `1d${button.dataset.die}`; });
}
element("dice-form").addEventListener("submit", async event => {
  event.preventDefault();
  const button = element("roll-dice");
  if (button.disabled) return;
  const argumentsForRoll = {rolls: [{formula: element("dice-formula").value, label: element("dice-label").value}]};
  if (!pendingRoll || JSON.stringify(pendingRoll.arguments) !== JSON.stringify(argumentsForRoll)) {
    pendingRoll = {request_id: crypto.randomUUID(), arguments: argumentsForRoll};
  }
  button.disabled = true;
  try {
    const receipt = await request("/api/dice", pendingRoll);
    pendingRoll = undefined;
    element("dice-status").textContent = diceText(receipt.result.rolls[0]);
    await refreshDiceLog();
  } catch (error) {
    reportDiceError(error);
  } finally {
    button.disabled = false;
  }
});

function showHypothetical(preview) {
  const output = element("hypothetical-status");
  board.hypothetical = preview?.effect ?? null;
  output.hidden = element("clear-hypothetical").hidden = !preview;
  output.textContent = preview
    ? `Hypothetical · ${preview.hits.map(({name}) => name).join(", ") || "No tokens in range"}` : "";
}

function acceptEditorView(view) {
  showHypothetical(view.hypothetical);
  state = view.state;
  undoCount = view.undo_count;
  redoCount = view.redo_count;
  initiativeOrder = view.initiative_order ?? [];
}

async function edit(action) {
  if (busy || !state) return;
  busy = true;
  try {
    await action();
  } catch (error) {
    status(error.message, true);
    if (!initiativePanel.hidden) element("initiative-status").textContent = error.message;
  } finally {
    busy = false;
  }
}

async function commit(operations, message, expectedRevision, after) {
  const result = await request("/api/commands", {
    encounter_id: state.encounter_id, request_id: crypto.randomUUID(), expected_revision: expectedRevision,
    operations,
  });
  acceptEditorView(result);
  if (after) after();
  render();
  element("initiative-status").textContent = "";
  status(message);
}

function change(operations, message, revision = state?.revision, after) {
  return edit(() => commit(operations, message, revision, after));
}

function showPanel(name) {
  if(!panelAvailable(state,name))return;
  const changed=activePanel!==name;
  activePanel=name;
  if(changed)inspectorScroll=0;
  if (name !== "targeting") clearTargeting();
  if (name !== "terrain") clearTerrainPaint();
  if (name !== "movement") {
    element("movement-plan-drag").checked = false;
    board.movementPlan = null;
    movementPreview = null;
    movementDraftRevision++;
    element("movement-commit").disabled = true;
    board.draw();
  }
  for (const button of document.querySelectorAll("[data-panel]")) {
    const active = button.dataset.panel === name;
    button.setAttribute("aria-pressed", active);
    element(button.dataset.panel).hidden = !active;
  }
  if(changed)element("editor-inspector-body").scrollTop=0;
  if (name !== "effects" && board.measureMode === "burst") setMeasureMode(null);
  if (name === "effects" || board.effectOptions) {
    board.effectOptions = name === "effects" ? effectOptions() : null;
    board.draw();
  }
  renderMechanicalHistory(state,activePanel==="journal"&&docks.inspector);
}

function selectToken(id,{keepPanel=false}={}) {
  if (selectedToken !== id) {
    selectedToken = id;
    render();
  }
  const next=tokenSelectionPanel(state,activePanel,keepPanel);
  if(next!==activePanel)showPanel(next);
}

function selectRegion(id) {
  if (selectedTerrain !== id) {
    clearTerrainPaint();
    selectedTerrain = id;
    render();
  }
  if(state.terrain.find(r=>r.id===id)?.mystaria_medium){
    showPanel("medium");
    const select=element("medium-form").elements.tiles;
    for(const option of select.options)option.selected=option.value===id;
    select.dispatchEvent(new Event("input",{bubbles:true}));
  }else showPanel("terrain");
}

function currentToken() {
  return state?.tokens.find(({id}) => id === selectedToken);
}

function classified(record, field) {
  return record?.visibility?.[field] === "player";
}

function setClassification(record, field, shared) {
  return {...record.visibility, [field]: shared ? "player" : "dm"};
}

function sharesArtwork(record, field, assetId) {
  return classified(record, field) && classified(state.assets[assetId], "asset");
}

function approveAsset(assetId, asset = state.assets[assetId]) {
  return {type: "put_asset", asset_id: assetId,
    asset: {...asset, visibility: setClassification(asset, "asset", true)}};
}

function updateTokenShareFields() {
  const visible = tokenSharing.elements.token.checked;
  const token = currentToken();
  const object = token?.kind === "object";
  for (const field of tokenShareFields) {
    const hidden = object && tokenStatShareFields.includes(field) || field === "ac" && !usesPathfinder(state);
    tokenSharing.elements[field].disabled = !visible || hidden || (field === "name" && object && token.hide_name);
    if (tokenStatShareFields.includes(field)) element("share-token-" + field).hidden = hidden;
  }
}

function updateTokenKind() {
  const object = tokenForm.elements.kind.value === "object";
  element("object-hide-name").hidden = !object;
  element("player-character").hidden = object;
  tokenForm.elements.hide_name.disabled = !object;
  for (const id of ["token-support", "token-combat"]) element(id).hidden = object;
  for (const field of ["support", "hp", "max"]) tokenForm.elements[field].disabled = object;
  for (const field of ["ac", "reach"]) {
    element("token-" + field + "-field").hidden = !usesPathfinder(state);
    tokenForm.elements[field === "reach" ? "reach_ft" : field].disabled = object || !usesPathfinder(state);
  }
  renderPortrait();
}

function assign(form, values) {
  for (const [name, value] of Object.entries(values)) form.elements.namedItem(name).value = value ?? "";
}

function values(form, names) {
  return Object.fromEntries(names.map((name) => {
    const input = form.elements.namedItem(name);
    return [name, input.type === "number" ? (input.value === "" ? null : input.valueAsNumber) : input.value];
  }));
}

function options(select, list, selected, label) {
  select.replaceChildren(...list.map((item, index) => new Option(label(item, index), item.id)));
  select.hidden = list.length === 0;
  select.value = selected ?? "";
}

function updateCombat(changes, message) {
  change([{type: "set_combat", combat: {...state.combat, ...changes}, dm_confirmed: true}], message);
}

function renderInitiative() {
  initiativeRenderKey=`${state.encounter_id}/${state.revision}`;
  const {combat, tokens} = state;
  const {round, turn_token_id} = combat;
  const activeIndex = initiativeOrder.indexOf(turn_token_id);
  const byId = new Map(tokens.map((token) => [token.id, token]));
  const indexes = new Map(initiativeOrder.map((id, index) => [id, index]));
  const combatants = tokens.filter((token) => token.kind !== "object" && !token.out_of_combat);
  const picker = initiativeForm.elements.token_id;
  const selected = combatants.find(({id}) => id === picker.value) ??
    combatants.find(({id}) => id === selectedToken) ?? combatants[0];
  options(picker, combatants, selected?.id, (token) => token.name);
  initiativeForm.hidden = !selected;
  initiativeForm.elements.score.value = selected?.initiative ?? "";
  element("remove-initiative").disabled = selected?.initiative == null ||
    (usesMystaria(state) && state.mystaria_actions?.enabled && selected.id === turn_token_id);
  const native=usesMystaria(state);
  const nativeForm=element("mystaria-initiative-form");
  nativeForm.hidden=!native||!selected;
  if(native&&selected) {
    nativeForm.elements.agility.value=selected.mystaria_stats?.agility??"";
    nativeForm.elements.d20.value="";
    nativeForm.elements.context_modifier.value=0;
  }
  const budget=native?actionBudget(state):null;
  const burningUI=element("initiative-burning");
  const burning=native&&activeNamed(byId.get(turn_token_id),"burning");
  burningUI.hidden=burningUI.disabled=!burning;
  element("initiative-burning-proper").value="";
  element("initiative-burning-manual").value="";

  const actionStatus=element("initiative-action-status");
  actionStatus.hidden=!native;
  actionStatus.textContent=budget?`${budget.remaining} actions remaining${budget.blocked?" · unresolved action or hold":""}`:
    round===null?"Start activates the unified Mystaria action ledger. Resolve tied scores with manual order.":"Adopt this existing turn in Actions before advancing.";
  element("initiative-round").textContent = round === null ? "Combat ready" :
    `Round ${round} · ${byId.get(turn_token_id)?.name ?? "No active turn"}`;
  if (!initiativeOrder.length) element("initiative-round").textContent = "Add an initiative score to start.";
  element("sort-initiative").disabled = initiativeOrder.length < 2;
  element("confirm-mystaria-order").hidden = !native;
  element("confirm-mystaria-order").disabled = initiativeOrder.length < 2;
  element("previous-turn").disabled = (native && state.mystaria_actions?.enabled) || activeIndex < 0 || (round === 1 && activeIndex === 0);
  element("next-turn").disabled = !initiativeOrder.length || (native && (budget?.blocked || (turn_token_id!=null&&!budget)));
  element("next-turn").textContent = round === null ? "Start combat" : "Next turn";
  element("end-combat").disabled = round === null || !!budget?.blocked;
  const start = Math.max(0, activeIndex);
  const displayed = [...initiativeOrder.slice(start), ...initiativeOrder.slice(0, start)];
  const rows = displayed.map((id) => {
    const token = byId.get(id);
    const row = document.createElement("li");
    if (id === turn_token_id) row.setAttribute("aria-current", "true");
    if (token.portrait_asset_id && classified(token, "token") && sharesArtwork(token, "portrait", token.portrait_asset_id)) {
      const portrait = document.createElement("canvas");
      portrait.width = portrait.height = 72;
      portrait.dataset.token = id;
      portrait.setAttribute("aria-hidden", "true");
      row.append(portrait);
    }
    const label = document.createElement("span");
    label.textContent = [token.name, token.initiative, ...(id === turn_token_id ? ["Current turn"] : [])].join(" · ");
    const badges = document.createElement("span");
    badges.className = "condition-badges";
    badges.append(...conditionBadges(token.kind === "object" ? [] : token.conditions, state.combat.elapsed_rounds).map(conditionCanvas));
    label.append(badges);
    row.append(label);
    const index = indexes.get(id);
    for (const [delta, symbol, direction] of [[-1, "↑", "earlier"], [1, "↓", "later"]]) {
      const button = document.createElement("button");
      button.type = "button";
      button.textContent = symbol;
      button.setAttribute("aria-label", `Move ${token.name} ${direction} in the round`);
      button.disabled = index + delta < 0 || index + delta >= initiativeOrder.length;
      button.addEventListener("click", () => {
        const order = [...initiativeOrder];
        [order[index], order[index + delta]] = [order[index + delta], order[index]];
        updateCombat({order}, "Turn order saved");
      });
      row.append(button);
    }
    return row;
  });
  element("initiative-order").replaceChildren(...rows);
  drawInitiativePortraits();
}

function drawInitiativePortraits() {
  if (initiativePanel.hidden) return;
  for (const canvas of initiativePanel.querySelectorAll("canvas[data-token]")) {
    const token = state.tokens.find(({id}) => id === canvas.dataset.token);
    if (!token || !classified(token, "token") || !sharesArtwork(token, "portrait", token.portrait_asset_id)) continue;
    const image = board.image(token.portrait_asset_id);
    if (image) drawPortrait(canvas.getContext("2d"), image, token.portrait_crop, 0, 0, canvas.width, canvas.height);
  }
}

function applyDocks(next) {
  const wasInitiative=docks.initiative,wasInspector=docks.inspector;
  const inspectorBody=element("editor-inspector-body");
  if(wasInspector&&!next.inspector)inspectorScroll=inspectorBody.scrollTop;
  if(wasInitiative&&!next.initiative)initiativeScroll=initiativePanel.scrollTop;
  docks=next;
  renderDockVisibility(docks,{inspector:element("editor-inspector"),initiative:initiativePanel,
    inspectorToggle:element("toggle-inspector"),initiativeToggle:element("open-initiative"),
    focusToggle:element("focus-map")});
  if(docks.inspector&&!wasInspector)inspectorBody.scrollTop=inspectorScroll;
  if(docks.initiative&&!wasInitiative&&state){
    // Restore the same DOM, including any uncommitted form inputs, if the
    // board hasn't changed. Render fresh mechanics only after a revision change.
    if(initiativeRenderKey!==`${state.encounter_id}/${state.revision}`){
      renderInitiative();initiativePanel.scrollTop=0;
    }else{
      drawInitiativePortraits();initiativePanel.scrollTop=initiativeScroll;
    }
  }
  renderMechanicalHistory(state,activePanel==="journal"&&docks.inspector);
}
function toggleInitiative(open) {
  applyDocks(transitionDocks(docks,"initiative",open));
}
element("toggle-inspector").addEventListener("click",()=>{
  applyDocks(transitionDocks(docks,"inspector"));
});
element("focus-map").addEventListener("click",()=>{
  applyDocks(transitionDocks(docks,"focus"));
});
element("open-mechanical-log").addEventListener("click",()=>{
  if(!usesMystaria(state))return;
  if(!docks.inspector)applyDocks(transitionDocks(docks,"inspector",true));
  showPanel("journal");
});
element("select-active-token").addEventListener("click",()=>{
  if(state?.combat.turn_token_id)selectToken(state.combat.turn_token_id,{keepPanel:true});
});
const encounterMenu=element("encounter-menu"),mapOptions=element("map-options");
for(const menu of [encounterMenu,mapOptions]){
  menu.addEventListener("keydown",event=>{
    if(event.key==="Escape"&&menu.open){
      event.stopPropagation();menu.open=false;menu.querySelector("summary").focus();
    }
  });
}
document.addEventListener("pointerdown",event=>{
  for(const menu of [encounterMenu,mapOptions])if(menu.open&&!menu.contains(event.target))menu.open=false;
});
encounterMenu.addEventListener("click",event=>{
  if(event.target.closest("button"))encounterMenu.open=false;
});

element("open-initiative").addEventListener("click", () => {
  toggleInitiative(initiativePanel.hidden);
});
element("close-initiative").addEventListener("click", () => {
  toggleInitiative(false);
  element("open-initiative").focus();
});
initiativeForm.elements.token_id.addEventListener("change", renderInitiative);
initiativeForm.elements.score.addEventListener("input", () => { draft = true; });
function saveInitiativeScore(initiative) {
  const token_id = initiativeForm.elements.token_id.value;
  const token = state.tokens.find(({id}) => id === token_id);
  if (!token) return;
  const properties = {initiative};
  if (initiative !== null && token.visibility?.initiative === undefined) {
    properties.visibility = setClassification(token, "initiative", true);
  }
  const operations = [{type: "set_token_properties", token_id, properties, dm_confirmed: true}];
  change(operations, initiative === null ? "Combatant removed" : "Initiative saved");
}
initiativeForm.addEventListener("submit", (event) => {
  event.preventDefault();
  saveInitiativeScore(initiativeForm.elements.score.valueAsNumber);
});
element("mystaria-initiative-form").addEventListener("submit",event=>{
  event.preventDefault();
  const f=event.currentTarget;
  change([{type:"record_mystaria_initiative",token_id:initiativeForm.elements.token_id.value,d20:f.elements.d20.valueAsNumber,
    agility:f.elements.agility.valueAsNumber,context_modifier:f.elements.context_modifier.valueAsNumber,reason:"DM supplied initiative roll",dm_confirmed:true}],"Initiative roll recorded");
});
element("actions-open-initiative").addEventListener("click",()=>toggleInitiative(true));
element("remove-initiative").addEventListener("click", () => saveInitiativeScore(null));
element("confirm-mystaria-order").addEventListener("click", () => updateCombat({order: [...initiativeOrder]}, "DM confirmed displayed order"));
element("sort-initiative").addEventListener("click", () => updateCombat({order: []}, "Turn order sorted"));
element("end-combat").addEventListener("click", () => updateCombat({round: null, turn_token_id: null}, "Combat ended"));
for (const [id, step] of [["previous-turn", -1], ["next-turn", 1]]) {
  element(id).addEventListener("click", async () => {
    const {round, turn_token_id} = state.combat;
    if (usesMystaria(state) && step===1) {
      const actor=state.tokens.find(t=>t.id===turn_token_id);
      const complete=actor?.player_character===true;
      if(complete&&!window.confirm("Confirm the player has finished their decision and all required reactions."))return;
      const operation={type:"advance_mystaria_turn",token_id:turn_token_id,player_decision_complete:complete,
        reason:"DM confirmed initiative advance",dm_confirmed:true};
      const revision=state.revision, encounter=state.encounter_id;
      if(activeNamed(actor,"burning")) {
        if(busy)return;
        const proper=element("initiative-burning-proper").value;
        const manual=element("initiative-burning-manual").value.trim();
        if(proper)operation.burning_proper_turn=proper==="true";
        if(manual)operation.burning_manual_note=manual;
        busy=true;
        try {
          const candidate=await request("/api/commands",{encounter_id:encounter,expected_revision:revision,
            request_id:crypto.randomUUID(),operations:[operation],preview_only:true});
          if(state.revision!==revision||state.encounter_id!==encounter)return;
          const effect=candidate.state.mystaria_turn_effect_log.at(-1);
          if(effect.kind==="needs_ruling"){element("initiative-status").textContent=effect.note;return;}
          if(effect.kind==="tick"||effect.kind==="manual") {
            const hp=effect.after?.health??"?", shimmer=effect.after?.shimmer??"?";
            if(!window.confirm(`Burning · ${effect.damage??"DM"} HP damage. ${effect.note}. Resulting Health ${hp}, Shimmer ${shimmer}. Advance?`))return;
          }
        } catch(error) {
          element("initiative-status").textContent=error.message;
          return;
        } finally {busy=false;}
      }
      change([operation],"Turn advanced",revision);
      return;
    }
    const index = initiativeOrder.indexOf(turn_token_id);
    const length = initiativeOrder.length;
    const next = index < 0 ? 0 : (index + step + length) % length;
    const wrap = index >= 0 && (index + step < 0 || index + step >= length);
    updateCombat({round: (round ?? 1) + (wrap ? step : 0), turn_token_id: initiativeOrder[next]}, "Turn saved");
  });
}

function renderPortrait() {
  const token = currentToken();
  const preview = element("portrait-preview");
  const image = token ? board.image(token.portrait_asset_id) : null;
  preview.hidden = !image;
  if (image) {
    const ctx = preview.getContext("2d");
    ctx.clearRect(0, 0, preview.width, preview.height);
    const scale = Math.min(preview.width / token.footprint.w, preview.height / token.footprint.h);
    const width = Math.max(16, token.footprint.w * scale), height = Math.max(16, token.footprint.h * scale);
    const x = preview.width / 2, y = preview.height / 2;
    ctx.save();
    tokenOutline(ctx, tokenForm.elements.kind.value, x, y, width, height);
    ctx.clip();
    drawPortrait(ctx, image, token.portrait_crop, x - width / 2, y - height / 2, width, height);
    ctx.restore();
  }
}

function remainingRounds(record) {
  return record.expires_at_round === undefined ? null
    : Math.max(0, record.expires_at_round - (state.combat.elapsed_rounds ?? 0));
}

function conditionLabel(condition) {
  if (typeof condition === "string") return condition;
  const rounds = remainingRounds(condition);
  return rounds === null ? condition.name
    : `${condition.name} (${rounds === 0 ? "expired" : rounds === 1 ? "1 round" : rounds + " rounds"})`;
}

function conditionCanvas(badge) {
  const canvas = document.createElement("canvas");
  const ctx = canvas.getContext("2d");
  canvas.width = badgeWidth(ctx, badge);
  canvas.height = 16;
  canvas.title = badge.count == null ? badge.name : `${badge.name} · ${badge.count} rounds remaining`;
  canvas.setAttribute("role", "img");
  canvas.setAttribute("aria-label", canvas.title);
  ctx.textBaseline = "middle";
  drawConditionBadge(ctx, badge, 0, 0);
  return canvas;
}

function editCondition(condition, index = null) {
  editingCondition = index;
  conditionForm.reset();
  const icon = condition ? conditionIcon(condition) : "poison";
  const picker = conditionForm.elements.condition_icon;
  picker.value = icon;
  conditionForm.elements.condition_name.value = condition
    ? (typeof condition === "string" ? condition : condition.name) : picker.selectedOptions[0].textContent;
  const rounds = condition ? remainingRounds(condition) : null;
  conditionForm.elements.condition_rounds.value = rounds ?? "";
  conditionForm.elements.condition_rounds.min = rounds === 0 ? 0 : 1;
  conditionForm.elements.show_countdown.checked = condition?.show_countdown !== false;
  element("save-condition").textContent = condition ? "Save condition" : "Add condition";
  element("cancel-condition").hidden = !condition;
}

function renderConditions(token) {
  element("token-conditions").hidden = !token || token.kind === "object";
  editCondition();
  element("condition-list").replaceChildren(...(token?.conditions ?? []).map((condition, index) => {
    const row = document.createElement("li");
    const label = document.createElement("span");
    label.textContent = conditionLabel(condition);
    const remove = document.createElement("button");
    remove.type = "button";
    remove.textContent = "Remove";
    remove.setAttribute("aria-label", `Remove ${label.textContent}`);
    remove.addEventListener("click", () => saveConditions(token.conditions.filter((_, i) => i !== index)));
    const edit = document.createElement("button");
    edit.type = "button";
    edit.textContent = "Edit";
    edit.setAttribute("aria-label", `Edit ${label.textContent}`);
    edit.addEventListener("click", () => editCondition(condition, index));
    const badge = conditionBadges([condition], state.combat.elapsed_rounds)[0];
    if (badge) row.append(conditionCanvas(badge));
    row.append(label, edit, remove);
    return row;
  }));
}

function saveConditions(conditions) {
  const token = currentToken();
  const properties = {conditions};
  if (token.visibility?.conditions === undefined && !token.conditions?.length && conditions.length) {
    properties.visibility = setClassification(token, "conditions", true);
  }
  change([{...tokenProperties(properties), dm_confirmed: true}], "Conditions saved");
}

conditionForm.addEventListener("submit", (event) => {
  event.preventDefault();
  const token = currentToken();
  const {condition_name, condition_rounds, condition_icon} = values(conditionForm, ["condition_name", "condition_rounds", "condition_icon"]);
  const name = condition_name.trim();
  if (!token || token.kind === "object" || !name) return;
  const conditions = token.conditions ?? [];
  if (editingCondition === null && conditions.length >= 100) return status("Remove a condition before adding another.", true);
  const condition = {name, icon: condition_icon, show_countdown: conditionForm.elements.show_countdown.checked};
  if (usesPathfinder(state) && condition_rounds !== null) condition.expires_at_round = condition_rounds === 0
    ? conditions[editingCondition].expires_at_round : (state.combat.elapsed_rounds ?? 0) + condition_rounds;
  const updated = [...conditions];
  updated[editingCondition ?? updated.length] = condition;
  saveConditions(updated);
});
element("cancel-condition").addEventListener("click", () => editCondition());
conditionForm.elements.condition_icon.addEventListener("change", event => {
  const name = conditionForm.elements.condition_name;
  const presets = [...event.target.options].map(option => option.textContent);
  if (!name.value.trim() || presets.includes(name.value)) name.value = event.target.selectedOptions[0].textContent;
});

function render() {
  draft = false;
  const {arena, terrain, tokens, revision} = state;
  const legacy = usesPathfinder(state);
  element("ruleset-label").textContent = rulesetLabel(state);
  const allowed=availablePanels(state);
  for(const button of document.querySelectorAll("[data-panel]"))button.hidden=!allowed.includes(button.dataset.panel);
  element("terrain-paint-panel").hidden=!usesMystaria(state);
  element("open-mechanical-log").hidden=!usesMystaria(state);
  if (paintDraft?.revision!==state.revision) clearTerrainPaint();
  if(!allowed.includes(activePanel))showPanel("tokens");
  element("current-hp-label").textContent = legacy ? "Current HP" : "Current Health";
  element("max-hp-label").textContent = legacy ? "Max HP" : "Max Health";
  element("condition-duration-field").hidden = !legacy;
  element("condition-countdown-field").hidden = !legacy;
  conditionForm.elements.condition_rounds.disabled = !legacy;
  conditionForm.elements.show_countdown.disabled = !legacy;
  selectedToken = tokens.find(({id}) => id === selectedToken)?.id ?? tokens[0]?.id;
  selectedTerrain = terrain.find(({id}) => id === selectedTerrain)?.id ?? terrain[0]?.id;
  const token = currentToken();
  renderZones();
  renderCharacterImport(token);
  renderCharacterReconciliation(token,state);
  renderTargeting(token);
  renderConditions(token);
  renderMovementPanel();
  if (!legacy) {renderCombatant(token,state);renderActions(state);renderDirectAttack(state);renderStatuses(token,state);renderAdvancedStatus(token,state);renderExceptions(token,state);renderEnvironment(token,state);renderMedium(state,token);}
  const region = terrain.find(({id}) => id === selectedTerrain);
  element("board-size").textContent = `${arena.width_squares} × ${arena.height_squares} squares · ${arena.feet_per_square} ft/sq`;
  element("revision").textContent = `Revision ${revision}`;
  const recap = element("movement-recap");
  const latestMove = state.movement?.at(-1);
  recap.hidden = !latestMove;
  element("clear-trails").disabled = !latestMove &&
    !Object.keys(state.dm_trail_hp ?? state.dm_turn_hp ?? state.turn_hp ?? {}).length;
  recap.textContent = latestMove ? movementText({...latestMove,
    name: tokens.find(({id}) => id === latestMove.token_id)?.name ?? "Token"}) : "";
  element("undo").disabled = !undoCount;
  element("redo").disabled = !redoCount;
  element("open-history").disabled = !undoCount;
  element("open-initiative").disabled = false;
  const active=tokens.find(({id})=>id===state.combat.turn_token_id);
  const turn=element("current-turn"),turnInfo=turnContext(state);
  turn.hidden=false;turn.textContent=turnInfo.text;
  turn.classList.toggle("turn-blocked",turnInfo.blocked);
  element("toggle-inspector").disabled=false;
  element("focus-map").disabled=false;
  element("select-active-token").disabled=!active||active.id===selectedToken;
  renderSelectedContext(element("selected-context"),state,token);
  element("side-view").disabled = false;
  element("ruler").disabled = board.side || !legacy;
  element("range").disabled = board.side || !(legacy || usesMystaria(state));
  element("ruler").hidden = !legacy;
  element("range").hidden = !(legacy || usesMystaria(state));
  element("range").textContent = legacy ? "Range" : "Distance (geometry)";
  for (const option of tokenForm.elements.support.querySelectorAll("[data-mystaria]")) option.hidden = option.disabled = legacy;
  element("mystaria-terrain-fields").hidden = element("mystaria-terrain-fields").disabled = legacy;
  element("pf-terrain-type").hidden = !legacy;
  terrainForm.elements.tactical.disabled = !legacy;
  if (!legacy) element("board-help").textContent = "Drag for position correction. Use Movement to plan and commit paid movement. Alt-drag pans.";
  const depth = element("side-depth");
  depth.max = arena.height_squares;
  if (!Number.isFinite(board.sideDepth)) board.sideDepth = Math.floor(arena.height_squares / 2) + .5;
  board.sideDepth = Math.min(board.sideDepth, arena.height_squares);
  depth.value = board.sideDepth;
  options(element("token-list"), tokens, selectedToken, (item) => item.name);
  element("use-range-token").disabled = !token;
  element("empty-tokens").hidden = Boolean(token);
  tokenForm.hidden = element("portrait-tools").hidden = !token;
  element("token-sharing").hidden = !token;
  if (token) {
    assign(tokenForm, {name: token.name, notes: token.notes, kind: token.kind ?? "character", x: token.x, y: token.y, z: token.absolute_z_ft,
      w: token.footprint.w, h: token.footprint.h, height_ft: token.height_ft, support: token.support,
      hp: token.hp?.current, max: token.hp?.max, ac: token.ac, reach_ft: token.reach_ft ?? DEFAULT_REACH_FT});
    tokenForm.elements.hide_name.checked = token.hide_name === true;
    tokenForm.elements.out_of_combat.checked = token.out_of_combat === true;
    tokenForm.elements.player_character.checked = token.player_character === true;
    cropForm.hidden = !token.portrait_asset_id;
    assign(cropForm, {x: (token.portrait_crop?.x ?? .5) * 100,
      y: (token.portrait_crop?.y ?? .5) * 100, zoom: token.portrait_crop?.zoom ?? 1});
    tokenSharing.elements.token.checked = classified(token, "token");
    for (const field of tokenShareFields) {
      tokenSharing.elements[field].checked = field === "portrait" && token.portrait_asset_id
        ? sharesArtwork(token, field, token.portrait_asset_id) : classified(token, field);
    }
    updateTokenShareFields();
    updateTokenKind();
  }
  assign(arenaForm, arenaFields(arena));
  sideMapForm.hidden = !arena.side_map;
  if (arena.side_map) {
    const {bottom_ft, top_ft} = arena.side_map;
    assign(sideMapForm, {bottom_ft, top_ft});
    sideMapForm.elements.share_side_map.checked = sharesArtwork(arena, "side_map", arena.side_map.asset_id);
  }
  element("clear-background").disabled = !arena.background_asset_id;
  const background = element("share-background");
  background.disabled = !arena.background_asset_id;
  background.checked = sharesArtwork(arena, "background", arena.background_asset_id);
  options(element("terrain-list"), terrain, selectedTerrain,
    (item, index) => item.mystaria_medium? `${item.mystaria_medium.phase.replaceAll("_"," ")} [${item.x},${item.y}] · ${item.elevation_ft} ft (Fire / Ash)`: item.paint_layer?`${item.paint_layer} [${item.x},${item.y}] · ${item.elevation_ft} ft`:`${item.shape === "circle" ? "Circle" : "Rectangle"} ${index + 1} · ${item.elevation_ft} ft`);
  element("empty-terrain").hidden = Boolean(region);
  terrainForm.hidden = !region || !!region.mystaria_medium;
  if (region && !region.mystaria_medium) {
    assign(terrainForm, {...Object.fromEntries(terrainFields.map((name) => [name, region[name]])),
      shape: region.shape ?? "rectangle", color: regionColor(region),
      tactical: region.tactical ?? "normal", height_ft: region.height_ft ?? 5});
    const props = region.terrain_properties ?? {category: "ordinary"};
    if (!legacy) {
      assign(terrainForm, {category: props.category, water_depth_ft: props.water_depth_ft,
        movement_cost_multiplier: props.movement_cost_multiplier,
        traversable: props.traversable == null ? "" : String(props.traversable),
        blocks_sight: props.blocks_sight == null ? "" : String(props.blocks_sight),
        blocks_effect: props.blocks_effect == null ? "" : String(props.blocks_effect),
        cover: props.cover, hazard: props.hazard, height_ft: region.height_ft});
      for (const option of terrainForm.elements.required_modes.options) option.selected = (props.required_modes ?? []).includes(option.value);
    }
    terrainForm.elements.custom_color.checked = Boolean(region.color && (legacy || region.color !== terrainColors[props.category]));
    terrainForm.elements.share_region.checked = classified(region, "terrain");
    for(const key of ["x","y","width","height"])terrainForm.elements[key].readOnly=!!region.paint_layer;
    terrainForm.elements.shape.disabled=!!region.paint_layer;
    updateRegionShape();
  }
  if (legacy) renderEffects();
  else board.effectOptions = null;
  board.update(state, selectedToken, selectedTerrain);
  if (!initiativePanel.hidden) renderInitiative();
  renderMechanicalHistory(state,activePanel==="journal"&&docks.inspector);
  renderPortrait();
}

const paintForm=element("terrain-paint-form");
let paintDraft=null;
function clearTerrainPaint(){
  paintDraft=null;board.paintMode=null;board.paintSelection=[];
  element("terrain-paint-apply").disabled=true;element("terrain-paint-status").textContent="";
  board.draw();
}
function captureTerrainPaint(tiles,revision,overflow){
  if(!paintDraft||revision!==paintDraft.revision||state.revision!==revision||!tiles.length){
    clearTerrainPaint();
    if(overflow)element("terrain-paint-status").textContent="Select no more than 1000 tiles.";
    return;
  }
  paintDraft.operation.tiles=tiles;
  const brush=paintDraft.operation.brush;
  element("terrain-paint-status").textContent=`${paintDraft.operation.action==="paint"?"Paint":"Erase"} ${tiles.length} tile(s) on ${paintDraft.operation.layer_id}${brush?` · ${brush.terrain_properties.category} · ${brush.visibility?.terrain==="player"?"player-visible":"DM-only"}`:""} · revision ${revision}. Review and apply.`;
  element("terrain-paint-apply").disabled=false;
}
paintForm.addEventListener("input",()=>{clearTerrainPaint();draft=true;});
paintForm.onsubmit=event=>{
  event.preventDefault();
  if(!usesMystaria(state)||board.side||board.pointer)return status("Switch to overhead view before capturing terrain.",true);
  if(!setMeasureMode(null))return;
  const f=paintForm.elements,action=f.action.value;
  const operation={type:"paint_mystaria_tiles",dm_confirmed:true,layer_id:f.layer.value.trim(),action};
  if(action==="paint"){
    const source=state.terrain.find(r=>r.id===selectedTerrain);
    if(!source)return status("Add or select a saved terrain region as the paint template.",true);
    if(source.mystaria_medium)return status("Use Fire / Ash to record managed material, not the generic brush.",true);
    operation.brush={elevation_ft:source.elevation_ft,terrain_properties:source.terrain_properties??{category:"ordinary"}};
    for(const key of ["color","visibility","height_ft"])if(key in source)operation.brush[key]=structuredClone(source[key]);
  }
  paintDraft={revision:state.revision,operation};board.paintMode=f.capture.value;board.paintSelection=[];
  element("terrain-paint-status").textContent=f.capture.value==="rectangle"?"Drag opposite rectangle corners to preview fill.":"Drag across tiles to preview a brush stroke.";
  element("terrain-paint-apply").disabled=true;board.draw();
};
element("terrain-paint-cancel").onclick=clearTerrainPaint;
element("terrain-paint-apply").onclick=()=>{
  const plan=paintDraft;if(!plan||!plan.operation.tiles?.length||state.revision!==plan.revision)return;
  clearTerrainPaint();change([plan.operation],"Terrain layer updated",plan.revision);
};

const zoneForm=element("zone-form");
let selectedZone=null;
function renderZones(){
  const zones=state.mystaria_zones??[];
  selectedZone=zones.find(z=>z.id===selectedZone)?.id??zones[0]?.id;
  options(element("zone-list"),zones,selectedZone,z=>z.name);
  const zone=zones.find(z=>z.id===selectedZone);
  zoneForm.hidden=!zone;
  element("zone-clock").textContent=`Elapsed rounds: ${state.combat.elapsed_rounds??0}. Optional expiry is an explicit elapsed-round deadline, not a spell-duration rule.`;
  if(!zone)return;
  const properties=zone.terrain_properties??{};
  const cat=properties.category??"ordinary";
  if(![...zoneForm.elements.category.options].some(option=>option.value===cat))zoneForm.elements.category.add(new Option(cat,cat));
  assign(zoneForm,{...Object.fromEntries(["name","x","y","width","height","elevation_ft"].map(field=>[field,zone[field]])),shape:zone.shape??"rectangle",color:zone.color??"#ac83ec",
    category:properties.category??"ordinary",blocks_sight:properties.blocks_sight==null?"":String(properties.blocks_sight),
    blocks_effect:properties.blocks_effect==null?"":String(properties.blocks_effect),cover:properties.cover,hazard:properties.hazard,
    expiry:zone.expires_at_elapsed_round,height_ft:zone.height_ft});
  zoneForm.elements.shared.checked=zone.visibility?.terrain==="player";
}
element("zone-list").onchange=event=>{selectedZone=event.target.value;renderZones();};
element("zone-add").onclick=()=>{
  if(!usesMystaria(state))return;
  const id=crypto.randomUUID(),width=Math.min(2,state.arena.width_squares),height=Math.min(2,state.arena.height_squares);
  const zone={id,name:"New effect",x:0,y:0,width,height,elevation_ft:0,shape:"rectangle",color:"#ac83ec",
    visibility:{terrain:"dm"},terrain_properties:{category:"ordinary"}};
  change([{type:"put_mystaria_zone",zone,dm_confirmed:true}],"Temporary zone created",state.revision,()=>{selectedZone=id;});
};
zoneForm.addEventListener("input",()=>{draft=true;});
zoneForm.onsubmit=event=>{
  event.preventDefault();
  const old=state.mystaria_zones?.find(z=>z.id===selectedZone);
  if(!old)return;
  const f=zoneForm.elements,v=values(zoneForm,["name","shape","x","y","width","height","elevation_ft","height_ft","color","category","cover","hazard","expiry"]);
  const {name,shape,x,y,width,height,elevation_ft,height_ft,color,category,cover,hazard,expiry}=v;
  const zone={...old,name,shape,x,y,width,height:shape==="circle"?width:height,elevation_ft,color,
    visibility:{terrain:f.shared.checked?"player":"dm"},terrain_properties:{...old.terrain_properties,category,
      blocks_sight:f.blocks_sight.value===""?null:f.blocks_sight.value==="true",
      blocks_effect:f.blocks_effect.value===""?null:f.blocks_effect.value==="true",cover:cover||null,hazard:hazard||null}};
  if(height_ft==null)delete zone.height_ft;else zone.height_ft=height_ft;
  if(expiry==null)delete zone.expires_at_elapsed_round;else zone.expires_at_elapsed_round=expiry;
  if(!["shallow_water","deep_water"].includes(category))delete zone.terrain_properties.water_depth_ft;
  change([{type:"put_mystaria_zone",zone,dm_confirmed:true}],"Temporary zone saved");
};
element("zone-delete").onclick=()=>{if(selectedZone)change([{type:"remove_mystaria_zone",zone_id:selectedZone,dm_confirmed:true}],"Temporary zone removed");};
element("zone-preview").onclick=()=>{
  const z=state.mystaria_zones?.find(item=>item.id===selectedZone);if(!z)return;
  if(z.height_ft==null)return status("Set the actual vertical extent first (unknown height cannot define an exact area).",true);
  const a={shape:z.shape??"rectangle",bottom_ft:z.elevation_ft,top_ft:z.elevation_ft+z.height_ft};
  if(a.shape==="circle")Object.assign(a,{center:[z.x+z.width/2,z.y+z.height/2],radius_ft:z.width*state.arena.feet_per_square/2});
  else Object.assign(a,{from:[z.x,z.y],to:[z.x+z.width,z.y+z.height]});
  showPanel("targeting");targetingAreaForm.elements.area.value=JSON.stringify(a);showTargeting({area:a});
};

const renderCharacterReconciliation=createCharacterReconciliation({request,change,markDraft:()=>{draft=true;}});
const characterImportForm=element("character-import-form");
let characterImportPreview=null, characterImportEncounter=null, characterImportGeneration=0;
function resetCharacterImport() {
  characterImportGeneration++;
  characterImportPreview=null;
  element("character-import-result").textContent="";
  element("character-import-commit").disabled=true;
}
function renderCharacterImport(token) {
  const native=usesMystaria(state);
  element("character-import-panel").hidden=!native;
  const ref=token?.mystaria_character_ref;
  element("character-source").hidden=!native||!ref;
  element("character-source").textContent=ref?`Source: ${ref.character_id} · ${ref.source} · imported revision ${ref.revision}${ref.latest_review?` · last partial review ${ref.latest_review.revision}`:""}`:"";
  if (characterImportPreview?.revision!==state.revision) resetCharacterImport();
  if (native && characterImportEncounter!==state.encounter_id) {
    characterImportEncounter=state.encounter_id;
    const f=characterImportForm.elements;
    f.snapshot.value=JSON.stringify({format:"mystaria-battleboard-character-v1",ruleset:state.ruleset,
      character_ref:{character_id:"reviewed-character-id",source:"reviewed-sheet-reference",revision:"reviewed-source-revision"},
      name:"Reviewed name",stats:{},health:{current:null,max:null}},null,2);
    f.x.value=state.arena.width_squares/2;f.y.value=state.arena.height_squares/2;f.z.value=0;f.player_character.value="";
    resetCharacterImport();
  }
}
characterImportForm.addEventListener("input",()=>{draft=true;resetCharacterImport();});
characterImportForm.addEventListener("submit",async event=>{
  event.preventDefault();
  resetCharacterImport();
  const generation=characterImportGeneration;
  try {
    const f=characterImportForm.elements, revision=state.revision, id=crypto.randomUUID();
    const operation={type:"import_mystaria_character",token_id:id,dm_confirmed:true,snapshot:JSON.parse(f.snapshot.value),
      placement:{x:f.x.valueAsNumber,y:f.y.valueAsNumber,z_ft:f.z.valueAsNumber,player_character:f.player_character.value==="yes"}};
    const result=await request("/api/commands",{request_id:crypto.randomUUID(),encounter_id:state.encounter_id,
      expected_revision:revision,operations:[operation],preview_only:true});
    if (generation!==characterImportGeneration||revision!==state.revision) return;
    const token=result.state.tokens.find(t=>t.id===id);
    characterImportPreview={revision,operation};
    element("character-import-result").textContent=JSON.stringify(token,null,2);
    element("character-import-commit").disabled=false;
  } catch(error) {
    if(generation===characterImportGeneration) element("character-import-result").textContent=error.message;
  }
});
element("character-import-commit").addEventListener("click",()=>{
  const approved=characterImportPreview;
  if(!approved||approved.revision!==state.revision)return;
  resetCharacterImport();
  change([approved.operation],"Reviewed character imported as private token",approved.revision,()=>{selectedToken=approved.operation.token_id;});
});

const targetingPathForm = element("targeting-path-form");
const targetingAreaForm = element("targeting-area-form");
let targetingIdentity = null, targetingGeneration = 0;
function clearTargeting() {
  targetingGeneration++;
  board.targeting = null;
  element("targeting-result").textContent = "";
  board.draw();
}
function renderTargeting(token) {
  const identity = [state.encounter_id, state.revision, token?.id].join(":");
  if (identity !== targetingIdentity) clearTargeting();
  targetingIdentity = identity;
  element("targeting-source").textContent = token?.name || "Select a source";
  const targets = state.tokens.filter(({id}) => id !== token?.id);
  const chosen = targets.find(t=>t.id===targetingPathForm.elements.target.value)?.id ?? targets[0]?.id;
  options(targetingPathForm.elements.target, targets, chosen, item => item.name);
  targetingPathForm.querySelector("button[type=submit]").disabled = !token || !targets.length;
}
async function showTargeting(args) {
  const identity = targetingIdentity, generation = ++targetingGeneration;
  try {
    const result = await request("/api/targeting", {encounter_id:state.encounter_id,expected_revision:state.revision,...args});
    if (generation !== targetingGeneration || identity !== targetingIdentity || element("targeting").hidden) return;
    board.targeting = result;
    const lines = [`Revision ${result.revision} · geometry only`];
    if (result.path) {
      const p = result.path;
      for (const [name, obstruction] of Object.entries(p.configured_obstructions ?? {})) {
        if(obstruction.intersecting.length) lines.push(`${name}: configured volume intersects ${obstruction.intersecting.join(", ")}`);
        if(obstruction.uncertain_extent.length) lines.push(`${name}: extent unresolved ${obstruction.uncertain_extent.join(", ")}`);
      }
      lines.push(`Sightline ${formatDistance(p.sightline_ft)} · body gap ${p.geometry.body_gap_ft == null ? "unknown" : formatDistance(p.geometry.body_gap_ft)}`);
      for (const item of p.terrain_contacts) { lines.push(`${item.terrain_id ?? item.zone_id} · ${item.category} · ${item.contact} · sight: ${item.blocks_sight ?? "unknown"} · effect: ${item.blocks_effect ?? "unknown"} · cover: ${item.cover ?? "unknown"}`);
        if(item.water) lines.push(`  Water surface ${item.water.surface_ft} ft · bed ${item.water.bed_ft ?? "unknown"} · path in water ${item.water.path_distance_ft == null ? "unknown" : formatDistance(item.water.path_distance_ft)}`);
      }
      lines.push(p.smoke ? `Confirmed smoke: ${p.smoke.attack_modifier} Attack${p.smoke.smoke_prevents_sight_and_direct_attack ? " · blocks sight and direct attacks" : ""}` : "Smoke not adjudicated.");
    }
    if (result.area) for (const candidate of result.area.candidates) {
      lines.push(`${state.tokens.find(t=>t.id===candidate.token_id)?.name ?? candidate.token_id} · ${candidate.contact}${candidate.out_of_combat ? " · out of combat" : ""}`);
    }
    if (result.area && !result.area.candidates.length) lines.push("No footprint candidates.");
    lines.push("DM determines legal targeting.");
    element("targeting-result").textContent = lines.join("\n");
    board.draw();
  } catch (error) {if (generation === targetingGeneration) {clearTargeting();element("targeting-result").textContent = error.message;}}
}
targetingPathForm.addEventListener("submit", event => {
  event.preventDefault();
  const f = targetingPathForm.elements, source = currentToken(), target = state.tokens.find(t=>t.id===f.target.value);
  if (!source || !target) return;
  try {
    const path = {source_token_id:source.id,target_token_id:target.id,source_z_ft:source.absolute_z_ft+f.source_offset.valueAsNumber,
      target_z_ft:target.absolute_z_ft+f.target_offset.valueAsNumber};
    if (f.tiles.value.trim()) path.smoke = {tiles:JSON.parse(f.tiles.value),endpoint_tiles:JSON.parse(f.endpoints.value || "[]"),
      smoke_sense:f.smoke_sense.checked,dm_confirmed:true};
    showTargeting({path});
  } catch (error) {clearTargeting();element("targeting-result").textContent = error.message;}
});
targetingAreaForm.addEventListener("submit", event => {
  event.preventDefault();
  try {showTargeting({area:JSON.parse(targetingAreaForm.elements.area.value)});}
  catch (error) {clearTargeting();element("targeting-result").textContent=error.message;}
});
for (const form of [targetingPathForm,targetingAreaForm]) form.addEventListener("input",clearTargeting);
element("targeting-clear").addEventListener("click",clearTargeting);

function movementTurnLabel(turn, actor) {
  const restrictions=namedRestrictions(actor);
  const effect=restrictions.incapacitated?" · Incapacitated":restrictions.halves>1?" · DM ruling needed for overlapping movement limits":
    restrictions.halves?" · Half movement":"";
  const pressure=restrictions.pressure?` · ${restrictions.pressure} status PP before counters`:"";
  if (!turn) return "No movement commitment for the active turn"+effect+pressure+".";
  const cap=restrictions.incapacitated?0:restrictions.halves===1?turn.allowance_ft/2:turn.allowance_ft;
  return `${turn.commitment.replaceAll("_", " ")} · ${formatDistance(turn.spent_ft)} spent / ${formatDistance(cap)} · ${formatDistance(Math.max(0, cap - turn.spent_ft))} remaining · ${2-turn.movement_actions-turn.other_actions} actions remaining${effect}${pressure}`;
}

function invalidateMovementPreview() {
  movementPreview = null;
  movementDraftRevision++;
  element("movement-commit").disabled = true;
  element("movement-preview-result").textContent = "Preview the current route before committing.";
  element("movement-geometry-result").textContent = "";
  const token = currentToken();
  board.movementPlan = null;
  if (usesMystaria(state) && token && !element("movement").hidden) {
    try {
      const points = [{x: token.x, y: token.y, z_ft: token.absolute_z_ft},
        ...parseWaypoints(movementPathForm.elements.waypoints.value)];
      board.movementPlan = {points, caption: `Plan · ${formatDistance(geometricLength(points, state.arena.feet_per_square))} geometry`};
    } catch (_) { /* Incomplete waypoints are not committed or drawn. */ }
  }
  draft = true;
  board.draw();
}

function renderMovementPanel() {
  if (!usesMystaria(state)) return;
  const identity = `${state.encounter_id}/${state.revision}/${selectedToken}`;
  if (movementRenderIdentity !== identity) {
    movementRenderIdentity = identity;
    if (movementPathOwner !== selectedToken) {
      movementPathForm.elements.waypoints.value = "";
      movementPathOwner = selectedToken;
    }
    movementPreview = null;
    movementDraftRevision++;
    board.movementPlan = null;
    element("movement-commit").disabled = true;
    element("movement-preview-result").textContent = "";
    element("movement-geometry-result").textContent = "";
  }
  const policy = state.mystaria_movement?.policy ?? {distance_method:"manual", ordinary_action_cost:null,
    ruling:"Unresolved; use explicit DM adjudication"};
  assign(movementPolicyForm, policy);
  const actor = state.tokens.find(token => token.id === state.combat.turn_token_id);
  const turn = activeMovement(state);
  element("movement-budget").textContent = `Active: ${actor?.name ?? "No combatant"}. ${movementTurnLabel(turn,actor)}`;
  movementTurnForm.hidden = !!turn;
  element("movement-begin").disabled = !actor || actor.out_of_combat || actor.kind === "object";
  const tracked=state.mystaria_actions?.enabled===true,budget=actionBudget(state);
  movementActionsForm.hidden = !turn || tracked;
  movementTurnForm.elements.other_actions.readOnly=tracked;
  if(tracked) {
    movementTurnForm.elements.other_actions.value=budget?.nonmovement??0;
    if(!budget || budget.blocked || budget.closed || namedRestrictions(actor).incapacitated)element("movement-begin").disabled=true;
  }
  if (turn) {
    assign(movementActionsForm, {other_actions: turn.other_actions});
    movementActionsForm.elements.other_actions.max = 2 - turn.movement_actions;
  }
  element("movement-select-active").disabled = !actor;
  updateMovementPathKind();
}

function updateMovementPathKind() {
  const paid = movementPathForm.elements.kind.value === "paid";
  element("movement-mode-field").hidden = !paid;
  element("movement-cost-fields").hidden = !paid;
  movementPathForm.elements.mode.disabled = !paid;
  movementPathForm.elements.cost_ft.disabled = !paid;
  movementPathForm.elements.retreat.disabled = !paid;
  element("movement-inspect").disabled = !currentToken() || currentToken()?.kind === "object";
  element("movement-preview").disabled = !currentToken() || (paid && (advancedSummary(currentToken(),state).awaiting || advancedSummary(currentToken(),state).blocked ||
    (!activeMovement(state) || state.combat.turn_token_id !== selectedToken || (state.mystaria_actions?.enabled && (!actionBudget(state) || actionBudget(state).blocked || actionBudget(state).closed)))));
}

element("actions-review-status").addEventListener("click",()=>{
  if(state?.combat.turn_token_id){
    selectToken(state.combat.turn_token_id);showPanel("statuses");
    if(advancedSummary(currentToken(),state).awaiting)element("advanced-status-panel").open=true;
    else{
      element("exception-status-panel").open=true;
      const f=element("exception-status-form").elements;
      f.family.value="toxicity";f.family.dispatchEvent(new Event("change"));
      f.method.value="tick";f.method.dispatchEvent(new Event("change"));
    }
  }
});
element("movement-select-active").addEventListener("click", () => {
  if (state?.combat.turn_token_id) {
    selectToken(state.combat.turn_token_id);
    showPanel("movement");
  }
});
movementPolicyForm.addEventListener("submit", event => {
  event.preventDefault();
  const {distance_method, ordinary_action_cost, ruling} = values(movementPolicyForm,
    ["distance_method", "ordinary_action_cost", "ruling"]);
  change([{type:"set_movement_policy", policy:{distance_method, ordinary_action_cost:
    ordinary_action_cost === "" ? null : Number(ordinary_action_cost), ruling:ruling.trim()},
    dm_confirmed:true}], "Movement ruling recorded");
});
movementTurnForm.addEventListener("submit", event => {
  event.preventDefault();
  const {commitment, effective_proficiency, override_ft, ruling, other_actions} =
    values(movementTurnForm, ["commitment","effective_proficiency","override_ft","ruling","other_actions"]);
  change([{type:"begin_movement_turn", token_id:state.combat.turn_token_id, commitment,
    base:{effective_proficiency, override_ft, ruling:ruling.trim() || null},
    other_actions, dm_confirmed:true}], "Movement allowance committed");
});
movementActionsForm.addEventListener("submit", event => {
  event.preventDefault();
  change([{type:"set_movement_other_actions", token_id:state.combat.turn_token_id,
    other_actions:movementActionsForm.elements.other_actions.valueAsNumber, dm_confirmed:true}], "Other actions recorded");
});
movementPathForm.addEventListener("input", () => {
  if (state) {
    updateMovementPathKind();
    invalidateMovementPreview();
  }
});
movementPathForm.elements.kind.addEventListener("change", updateMovementPathKind);
async function inspectMovement(operation, revision, generation) {
  const movement = {token_id:operation.token_id,path:operation.path,mode:operation.mode};
  if ("support" in operation) movement.support = operation.support;
  const response = await request("/api/targeting", {encounter_id:state.encounter_id, expected_revision:revision, movement});
  if (generation !== movementDraftRevision || state.revision !== revision || selectedToken !== operation.token_id)
    throw new Error("Board or path changed; inspect again.");
  element("movement-geometry-result").textContent = describeTraversal(response.movement, formatDistance);
}
element("movement-inspect").addEventListener("click", async () => {
  if (busy || !state || !currentToken()) return;
  invalidateMovementPreview();
  const generation = movementDraftRevision;
  try {
    const f = movementPathForm.elements;
    const op = {token_id:selectedToken,path:parseWaypoints(f.waypoints.value),
      mode:f.kind.value === "paid" ? f.mode.value : f.kind.value};
    if (f.support.value) op.support = f.support.value === "unknown" ? null : f.support.value;
    busy = true;
    await inspectMovement(op,state.revision,generation);
  } catch(error) {
    if(generation === movementDraftRevision) element("movement-geometry-result").textContent=error.message;
  } finally {busy=false;}
});
movementPathForm.addEventListener("submit", async event => {
  event.preventDefault();
  if (busy || !state) return;
  movementPreview = null;
  element("movement-commit").disabled = true;
  const result = element("movement-preview-result");
  try {
    const input = values(movementPathForm, ["kind","mode","support","waypoints","ruling","cost_ft"]);
    const paid = input.kind === "paid";
    const operation = {type:paid ? "spend_movement":"displace_token", token_id:selectedToken,
      path:parseWaypoints(input.waypoints), mode:paid ? input.mode : input.kind,
      ruling:input.ruling.trim(), dm_confirmed:true};
    if (input.support) operation.support = input.support === "unknown" ? null : input.support;
    if (paid) {
      operation.cost_ft = input.cost_ft;
      operation.retreat = movementPathForm.elements.retreat.checked;
    }
    const command = {encounter_id:state.encounter_id, expected_revision:state.revision,
      request_id:crypto.randomUUID(), operations:[operation]};
    const draftRevision = movementDraftRevision;
    busy = true;
    await inspectMovement(operation,command.expected_revision,draftRevision);
    const response = await request("/api/commands", {...command, preview_only:true});
    if (draftRevision !== movementDraftRevision || state.revision !== command.expected_revision || selectedToken !== operation.token_id) throw new Error("Board or selected token changed; preview again.");
    const latest = response.state.mystaria_movement.events.at(-1);
    const turn = activeMovement(response.state);
    const candidates = latest.terrain_candidates.map(id => {
      const region = state.terrain.find(item => item.id === id);
      return `${region?.terrain_properties?.category ?? "region"} (${id})`;
    });
    result.textContent = `${formatDistance(latest.geometric_ft)} geometry · ${formatDistance(latest.cost_ft)} spent (${latest.cost_source}). ${turn ? movementTurnLabel(turn,state.tokens.find(t=>t.id===state.combat.turn_token_id)) : ""}`
      + (candidates.length ? ` Potential terrain contacts: ${candidates.join(", ")}. Not a collision or traversal ruling.` : "")
      + (latest.first_retreat_tile_exempt ? " Double Dash: first retreat tile ZOC exemption only; later constraints remain." : "")
      + " Commit only after confirming actual path legality.";
    board.movementPlan = {points:latest.path, caption:paid ? `Preview: ${formatDistance(latest.cost_ft)} cost` : input.kind};
    board.draw();
    movementPreview = command;
    element("movement-commit").disabled = false;
  } catch (error) {
    result.textContent = error.message;
  } finally {
    busy = false;
  }
});
element("movement-commit").addEventListener("click", async () => {
  const command = movementPreview;
  if (!command || busy || command.expected_revision !== state?.revision) return;
  busy = true;
  element("movement-commit").disabled = true;
  try {
    const response = await request("/api/commands", command);
    movementPathForm.elements.waypoints.value = "";
    element("movement-plan-drag").checked = false;
    acceptEditorView(response);
    render();
    status("Approved movement committed");
  } catch (error) {
    element("movement-preview-result").textContent = error.message;
  } finally {
    movementPreview = null;
    busy = false;
  }
});

function arenaFields(arena) {
  const {width_squares, height_squares, feet_per_square} = arena;
  return {width_squares, height_squares, feet_per_square};
}

function tokenProperties(properties, tokenId = selectedToken) {
  return {type: "set_token_properties", token_id: tokenId, properties};
}

for (const button of document.querySelectorAll("[data-panel]")) {
  button.addEventListener("click", () => showPanel(button.dataset.panel));
}
element("token-list").addEventListener("change", (event) => selectToken(event.target.value,{keepPanel:true}));
element("use-range-token").addEventListener("click", () => board.chooseRangeToken(selectedToken));
element("terrain-list").addEventListener("change", (event) => selectRegion(event.target.value));

function addToken(kind, position) {
  if (!state) return;
  const occupied = new Set(state.tokens.map(({x, y}) => `${Math.floor(x)},${Math.floor(y)}`));
  const {width_squares: width, height_squares: height} = state.arena;
  let slot = 0;
  while (slot < width * height - 1 && occupied.has(`${slot % width},${Math.floor(slot / width)}`)) slot++;
  const id = crypto.randomUUID();
  const visibility = Object.fromEntries(["token", ...tokenSharingFields(state, tokenShareFields)].map((field) => [field, "player"]));
  const token = {id, kind, name: kind === "object" ? "New object" : "New token",
    x: slot % width + .5, y: Math.floor(slot / width) + .5,
    absolute_z_ft: 0, support: "ground", footprint: {w: 1, h: 1}, visibility, ...position};
  if (position) token.support = usesPathfinder(state) ? sideSupport(token, state.terrain) : null;
  change([{type: "add_token", token}], kind === "object" ? "Object added" : "Token added",
    state.revision, () => { selectedToken = id; board.placeTokenKind = null; });
}

for (const [button, kind] of [["add-token", "character"], ["add-object", "object"]]) {
  element(button).addEventListener("click", () => {
    if (!board.side) return addToken(kind);
    if (!setMeasureMode(null)) return;
    board.placeTokenKind = kind;
    board.draw();
  });
}
tokenForm.elements.kind.addEventListener("change", updateTokenKind);
tokenForm.addEventListener("submit", (event) => {
  event.preventDefault();
  const {name, kind, x, y, z, w, h, height_ft, support, hp, max, ac, reach_ft} =
    values(tokenForm, ["name", "kind", "x", "y", "z", "w", "h", "height_ft", "support", "hp", "max", "ac", "reach_ft"]);
  const object = kind === "object";
  const position = {x, y, z_ft: z, footprint: {w, h}};
  if (!object) position.support = support || null;
  const move = {type: "move_token", token_id: selectedToken,
    position};
  const properties = {name, kind, height_ft, notes: tokenForm.elements.notes.value.trim(),
    out_of_combat: tokenForm.elements.out_of_combat.checked,
    player_character: !object && tokenForm.elements.player_character.checked,
    ...(object ? {hide_name: tokenForm.elements.hide_name.checked} : {hp: {current: hp, max}, ...(usesPathfinder(state) ? {ac, reach_ft} : {})})};
  change([move, {...tokenProperties(properties), dm_confirmed: true}], "Token saved");
});

tokenSharing.elements.token.addEventListener("change", updateTokenShareFields);
tokenSharing.addEventListener("submit", (event) => {
  event.preventDefault();
  const token = currentToken();
  const visible = tokenSharing.elements.token.checked;
  const visibility = setClassification(token, "token", visible);
  for (const field of tokenSharingFields(state, tokenShareFields)) {
    const input = tokenSharing.elements[field];
    if (token.kind === "object" && tokenStatShareFields.includes(field)) continue;
    visibility[field] = input.checked ? "player" : "dm";
  }
  const operations = [tokenProperties({visibility})];
  if (visible && visibility.portrait === "player" && token.portrait_asset_id) {
    operations.unshift(approveAsset(token.portrait_asset_id));
  }
  change(operations, "Token visibility saved");
});

element("remove-token").addEventListener("click", () => {
  const token = currentToken();
  if (!token || !window.confirm(`Remove ${token.name} from the encounter?`)) return;
  const operations = [];
  if (state.combat.turn_token_id === selectedToken) {
    operations.push({type: "set_combat", combat: {...state.combat, turn_token_id: null}, dm_confirmed: true});
  }
  operations.push({type: "remove_token", token_id: selectedToken});
  change(operations, "Token removed");
});

arenaForm.addEventListener("submit", (event) => {
  event.preventDefault();
  const changes = values(arenaForm, Object.keys(arenaFields(state.arena)));
  change([{type: "set_arena", changes}], "Arena saved");
});

element("share-background").addEventListener("change", (event) => {
  const {arena} = state;
  const shared = event.target.checked;
  const operations = [{type: "set_arena", changes: {visibility: setClassification(arena, "background", shared)}}];
  if (shared) operations.unshift(approveAsset(arena.background_asset_id));
  change(operations, "Background visibility saved");
});

const terrainFields = ["x", "y", "width", "height", "elevation_ft"];
function updateRegionShape() {
  const circle = terrainForm.elements.shape.value === "circle";
  element("region-width-label").textContent = circle ? "Diameter · sq" : "Width · sq";
  element("region-depth").hidden = circle;
  terrainForm.elements.height.disabled = circle;
  const legacy = usesPathfinder(state);
  const blocking = ["wall", "obstacle"].includes(terrainForm.elements.tactical.value);
  const water = ["deep_water", "shallow_water"].includes(terrainForm.elements.category.value);
  element("terrain-height").hidden = terrainForm.elements.height_ft.disabled = legacy ? !blocking : water;
  terrainForm.elements.height_ft.required = legacy && blocking;
  element("terrain-height-label").textContent = legacy ? "Blocking height · ft" : "Physical height above surface · ft";
  element("water-depth-field").hidden = terrainForm.elements.water_depth_ft.disabled = legacy || !water;
  element("terrain-elevation-label").textContent = !legacy && water ? "Water surface elevation · ft" : "Elevation · ft";
}

terrainForm.elements.shape.addEventListener("change", updateRegionShape);
terrainForm.elements.tactical.addEventListener("change", updateRegionShape);
terrainForm.elements.category.addEventListener("change", () => {
  updateRegionShape();
  if (!terrainForm.elements.custom_color.checked) terrainForm.elements.color.value = terrainColors[terrainForm.elements.category.value];
});
terrainForm.elements.color.addEventListener("input", () => { terrainForm.elements.custom_color.checked = true; });
terrainForm.elements.custom_color.addEventListener("change", (event) => {
  if (!event.target.checked) terrainForm.elements.color.value = usesPathfinder(state)
    ? regionColor({elevation_ft: terrainForm.elements.elevation_ft.valueAsNumber}) : terrainColors[terrainForm.elements.category.value];
});

function addRegion(shape) {
  if (!state) return;
  const id = crypto.randomUUID();
  const width = Math.min(2, state.arena.width_squares);
  const height = Math.min(2, state.arena.height_squares);
  const diameter = Math.min(width, height);
  const terrain = {id, shape, x: 0, y: 0,
    width: shape === "circle" ? diameter : width, height: shape === "circle" ? diameter : height,
    elevation_ft: usesPathfinder(state) ? 5 : 0, visibility: {terrain: "player"},
    ...(usesMystaria(state) && {terrain_properties: {category: "ordinary"}, color: terrainColors.ordinary})};
  change([{type: "put_terrain", terrain}], "Terrain region added", state.revision, () => { selectedTerrain = id; });
}
element("add-terrain").addEventListener("click", () => addRegion("rectangle"));
element("add-circle").addEventListener("click", () => addRegion("circle"));
terrainForm.addEventListener("submit", (event) => {
  event.preventDefault();
  const previous = state.terrain.find(({id}) => id === selectedTerrain);
  const terrain = {...previous, ...values(terrainForm, terrainFields)};
  terrain.shape = terrainForm.elements.shape.value;
  if (usesPathfinder(state)) terrain.tactical = terrainForm.elements.tactical.value;
  else {
    delete terrain.tactical;
    const fields = values(terrainForm, ["category", "water_depth_ft", "movement_cost_multiplier", "traversable",
      "blocks_sight", "blocks_effect", "cover", "hazard"]);
    const properties = {category: fields.category};
    if (!terrainForm.elements.water_depth_ft.disabled) properties.water_depth_ft = fields.water_depth_ft;
    if (fields.movement_cost_multiplier !== null) properties.movement_cost_multiplier = fields.movement_cost_multiplier;
    for (const name of ["traversable", "blocks_sight", "blocks_effect"]) {
      if (fields[name] !== "") properties[name] = fields[name] === "true";
    }
    for (const name of ["cover", "hazard"]) if (fields[name].trim()) properties[name] = fields[name].trim();
    const modes = [...terrainForm.elements.required_modes.selectedOptions].map(option => option.value);
    if (modes.length) properties.required_modes = modes;
    terrain.terrain_properties = properties;
  }
  if (!terrainForm.elements.height_ft.disabled && terrainForm.elements.height_ft.value !== "") terrain.height_ft = terrainForm.elements.height_ft.valueAsNumber;
  else delete terrain.height_ft;
  if (terrain.shape === "circle") terrain.height = terrain.width;
  if (terrainForm.elements.custom_color.checked) terrain.color = terrainForm.elements.color.value;
  else if (usesMystaria(state)) terrain.color = terrainColors[terrain.terrain_properties.category];
  else delete terrain.color;
  terrain.visibility = setClassification(previous, "terrain", terrainForm.elements.share_region.checked);
  change([{type: "put_terrain", terrain}], "Terrain region saved");
});
element("remove-terrain").addEventListener("click", () =>
  change([{type: "remove_terrain", terrain_id: selectedTerrain}], "Terrain region removed"));

function effectOptions() {
  const {radius_ft, highlight_tokens, shape, center_z_ft, rounds_remaining, direction_deg, share_effect} = effectForm.elements;
  const spherical = shape.value === "sphere";
  element("effect-elevation").hidden = center_z_ft.disabled = !spherical;
  const directional = ["cone", "line"].includes(shape.value);
  element("effect-direction").hidden = direction_deg.disabled = !directional;
  if (![radius_ft, center_z_ft, rounds_remaining, direction_deg].every(field => field.validity.valid)) return null;
  const rounds = rounds_remaining.valueAsNumber;
  const expires_at_round = rounds === 0 ? state.effects.find(({id}) => id === selectedEffect)?.expires_at_round
    : (state.combat.elapsed_rounds ?? 0) + rounds;
  return {...(selectedEffect && {id: selectedEffect}),
    ...(spherical && {center_z_ft: center_z_ft.valueAsNumber}),
    ...(directional && {shape: shape.value, direction_deg: direction_deg.valueAsNumber}),
    ...(Number.isFinite(expires_at_round) && {expires_at_round}),
    radius_ft: radius_ft.valueAsNumber, highlight_tokens: highlight_tokens.checked,
    visibility: {effect: share_effect.checked ? "player" : "dm"}};
}

function renderEffects(reset = false) {
  const effects = state?.effects ?? [];
  const effect = effects.find(({id}) => id === selectedEffect);
  if (effect || reset || selectedEffect) {
    effectForm.elements.radius_ft.value = effect?.radius_ft ?? 20;
    effectForm.elements.shape.value = effect?.shape ?? (effect?.center_z_ft === undefined ? "flat" : "sphere");
    effectForm.elements.direction_deg.value = effect?.direction_deg ?? 0;
    effectForm.elements.center_z_ft.value = effect?.center_z_ft ?? 0;
    effectForm.elements.highlight_tokens.checked = effect?.highlight_tokens !== false;
    effectForm.elements.share_effect.checked = classified(effect, "effect");
    effectForm.elements.rounds_remaining.value = effect ? remainingRounds(effect) ?? "" : "";
  }
  effectForm.elements.rounds_remaining.min = effect && remainingRounds(effect) === 0 ? 0 : 1;
  selectedEffect = effect?.id ?? "";
  const select = element("effect-list");
  select.replaceChildren(new Option("New burst", ""), ...effects.map((item, index) =>
    new Option(`${item.shape ?? (item.center_z_ft === undefined ? "Burst" : "Sphere")} ${index + 1} · ${formatDistance(item.radius_ft)} at (${item.x}, ${item.y})${remainingRounds(item) === 0 ? " · Expired" : ""}`, item.id)));
  select.value = selectedEffect;
  element("remove-effect").hidden = !effect;
  updateEffectButton();
  board.effectOptions = element("effects").hidden ? null : effectOptions();
}

function updateEffectButton() {
  const button = element("save-effect");
  if (board.measureMode === "burst") button.textContent = "Cancel placement";
  else button.textContent = selectedEffect ? "Save template" : "Place template";
}

function placeBurst(origin) {
  if (!effectForm.reportValidity() || selectedEffect) return;
  const effect = {id: crypto.randomUUID(), ...effectOptions(), ...origin};
  return change([{type: "put_effect", effect}], "Burst placed", state.revision, () => {
    selectedEffect = effect.id;
    setMeasureMode(null);
  });
}

element("effect-list").addEventListener("change", (event) => {
  if (board.measureMode === "burst") setMeasureMode(null);
  selectedEffect = event.target.value;
  renderEffects(true);
  board.draw();
});
effectForm.addEventListener("input", () => {
  if (selectedEffect) draft = true;
  board.effectOptions = effectOptions();
  board.draw();
});
effectForm.addEventListener("submit", (event) => {
  event.preventDefault();
  if (!state || busy) return;
  if (selectedEffect) {
    const {x, y} = state.effects.find(({id}) => id === selectedEffect);
    change([{type: "put_effect", effect: {x, y, ...effectOptions()}}], "Burst saved");
  } else {
    setMeasureMode(board.measureMode === "burst" ? null : "burst");
  }
});
element("remove-effect").addEventListener("click", () =>
  change([{type: "remove_effect", effect_id: selectedEffect}], "Burst removed", state.revision, () => {
    selectedEffect = "";
    renderEffects(true);
  }));

cropForm.addEventListener("submit", (event) => {
  event.preventDefault();
  const {x, y, zoom} = values(cropForm, ["x", "y", "zoom"]);
  change([tokenProperties({portrait_crop: {x: x / 100, y: y / 100, zoom}})], "Portrait crop saved");
});
element("clear-portrait").addEventListener("click", () => {
  const token = currentToken();
  const visibility = setClassification(token, "portrait", sharesArtwork(token, "portrait", token.portrait_asset_id));
  change([tokenProperties({portrait_asset_id: null, portrait_crop: null, visibility})], "Portrait cleared");
});
element("clear-background").addEventListener("click", () => {
  const {arena} = state;
  const visibility = setClassification(arena, "background", sharesArtwork(arena, "background", arena.background_asset_id));
  change([{type: "set_arena", changes: {background_asset_id: null, visibility}}], "Background cleared");
});

sideMapForm.addEventListener("submit", (event) => {
  event.preventDefault();
  const {bottom_ft, top_ft} = values(sideMapForm, ["bottom_ft", "top_ft"]);
  if (top_ft <= bottom_ft) return status("Top elevation must be above bottom elevation.", true);
  const side_map = {...state.arena.side_map, bottom_ft, top_ft};
  const shared = sideMapForm.elements.share_side_map.checked;
  const operations = [{type: "set_arena", changes: {side_map, visibility: setClassification(state.arena, "side_map", shared)}}];
  if (shared) operations.unshift(approveAsset(side_map.asset_id));
  change(operations, "Side map saved");
});
element("clear-side-map").addEventListener("click", () =>
  change([{type: "set_arena", changes: {side_map: null}}], "Side map cleared"));

async function prepareImage(file) {
  if (file.size > 32 * 1024 * 1024) throw new Error("Choose an image under 32 MB.");
  const image = await createImageBitmap(file);
  try {
    const scale = Math.min(1, 2048 / Math.max(image.width, image.height));
    const canvas = document.createElement("canvas");
    canvas.width = Math.max(1, Math.round(image.width * scale));
    canvas.height = Math.max(1, Math.round(image.height * scale));
    canvas.getContext("2d").drawImage(image, 0, 0, canvas.width, canvas.height);
    const png = await new Promise((resolve) => canvas.toBlob(resolve, "image/png"));
    if (!png) throw new Error("The browser could not convert this image.");
    return png;
  } finally {
    image.close();
  }
}

for (const kind of ["portrait", "background", "side-map"]) {
  element(kind + "-file").addEventListener("change", (event) => {
    const file = event.target.files[0];
    event.target.value = "";
    if (!file || !state) return;
    const portrait = kind === "portrait";
    const sideMap = kind === "side-map";
    const record = portrait ? currentToken() : state.arena;
    if (!record) return;
    const previousArt = portrait ? record.portrait_asset_id : record.background_asset_id;
    const shared = !sideMap && (previousArt ? sharesArtwork(record, kind, previousArt) : record.visibility?.[kind] !== "dm");
    const visibility = setClassification(record, kind, shared);
    const revision = state.revision;
    edit(async () => {
      status("Preparing image…");
      const png = await prepareImage(file);
      const {id, asset} = await request("/api/art?kind=" + kind, png, "image/png");
      let link;
      if (portrait) link = tokenProperties({portrait_asset_id: id, portrait_crop: null, visibility}, record.id);
      else if (sideMap) {
        const side_map = {...(record.side_map ?? {bottom_ft: 0, top_ft: record.feet_per_square * 6}), asset_id: id};
        link = {type: "set_arena", changes: {side_map}};
      } else link = {type: "set_arena", changes: {background_asset_id: id, visibility}};
      const existingAsset = state.assets[id];
      const operations = [link];
      if (shared) operations.unshift(approveAsset(id, existingAsset ?? asset));
      else if (!existingAsset) operations.unshift({type: "put_asset", asset_id: id, asset});
      await commit(operations, {portrait: "Portrait saved", background: "Background saved", "side-map": "Side map saved"}[kind], revision);
    });
  });
}

function populateHistorySteps() {
  const selected = Number(historySteps.value) || 1;
  historySteps.replaceChildren(...Array.from({length: undoCount}, (_, index) => {
    const count = index + 1;
    return new Option(`Last ${count} ${count === 1 ? "change" : "changes"}`, count);
  }));
  historySteps.value = Math.min(selected, undoCount);
  element("undo-selected").disabled = !undoCount;
}

async function restoreHistory(action, steps) {
  try {
    const result = await request("/api/" + action,
      {encounter_id: state.encounter_id, expected_revision: state.revision, steps});
    acceptEditorView(result);
    render();
    historyDialog.close();
    status(action === "redo" ? "Change redone" : steps === 1 ? "Change undone" : `${steps} changes undone`);
  } catch (error) {
    if (!historyDialog.open) throw error;
    populateHistorySteps();
    historyStatus.textContent = error.message;
  }
}

for (const action of ["undo", "redo"]) {
  element(action).addEventListener("click", () => edit(() => restoreHistory(action, 1)));
}
element("open-history").addEventListener("click", () => {
  if (busy || !undoCount) return;
  historySteps.value = "";
  populateHistorySteps();
  historyStatus.textContent = "";
  historyDialog.showModal();
});
element("close-history").addEventListener("click", () => historyDialog.close());
element("history-form").addEventListener("submit", (event) => {
  event.preventDefault();
  edit(() => restoreHistory("undo", Number(historySteps.value)));
});
document.addEventListener("keydown", (event) => {
  if (playerDialog.open || historyDialog.open || event.defaultPrevented || event.isComposing || !event.ctrlKey ||
      event.altKey || event.shiftKey || event.metaKey) return;
  const field = event.target;
  if (field instanceof HTMLElement && (field.isContentEditable ||
      field.matches("textarea, input:not([type=checkbox], [type=radio], [type=color], [type=file])"))) return;
  const key = event.key.toLowerCase();
  const action = key === "z" ? "undo" : key === "x" ? "redo" : null;
  if (!action) return;
  event.preventDefault();
  if (!event.repeat) element(action).click();
});
const measureHelp = {
  ruler: "Drag between squares. Shift-drag extends the path. Esc exits. Alt-drag pans.",
  range: "Pick a source and target on the map or in Tokens. Esc exits. Alt-drag pans.",
  burst: "Move to preview the burst. Click a grid intersection to place it. Esc cancels.",
};

function setMeasureMode(mode) {
  if (mode && !usesPathfinder(state) && !(mode === "range" && usesMystaria(state))) return false;
  if ((board.side && mode && mode !== "burst") || !board.setMeasureMode(mode)) return false;
  clearTerrainPaint();
  board.placeTokenKind = null;
  for (const tool of ["ruler", "range"]) {
    element(tool).setAttribute("aria-pressed", mode === tool);
    element(tool + "-distance").hidden = mode !== tool;
  }
  element("clear-ruler").hidden = mode !== "ruler";
  element("use-range-token").hidden = mode !== "range";
  updateEffectButton();
  if (board.side) board.draw();
  else element("board-help").textContent = usesPathfinder(state)
    ? measureHelp[mode] ?? "Drag to move. Hover a character for reach. Alt-drag to pan."
    : "Drag for manual positioning (no movement spent). Alt-drag pans.";
  return true;
}

element("side-view").addEventListener("click", () => {
  if (!setMeasureMode(null)) return;
  board.side = !board.side;
  element("side-view").setAttribute("aria-pressed", board.side);
  element("ruler").disabled = board.side || !usesPathfinder(state);
  element("range").disabled = board.side || !(usesPathfinder(state) || usesMystaria(state));
  element("snap-region").disabled = board.side;
  element("side-depth-label").hidden = !board.side;
  element("board").setAttribute("aria-label", board.side
    ? "Side view of the battlefield along the X axis. Select tokens for elevation details."
    : "Battlefield map. Edit exact positions in the Tokens and Terrain panels.");
  setMeasureMode(null);
  board.fit();
});

for (const tool of ["ruler", "range"]) {
  element(tool).addEventListener("click", () => setMeasureMode(board.measureMode === tool ? null : tool));
}
element("clear-ruler").addEventListener("click", () => board.clearRuler());
window.addEventListener("keydown", (event) => {
  if (event.key === "Escape" && (board.measureMode || board.placeTokenKind || paintDraft) && !playerDialog.open && !historyDialog.open && !newEncounterDialog.open) {
    setMeasureMode(null);
  }
});
element("side-depth").addEventListener("input", (event) => {
  if (!event.target.validity.valid || !Number.isFinite(event.target.valueAsNumber)) return;
  board.sideDepth = event.target.valueAsNumber;
  board.draw();
});

element("grid").addEventListener("change", (event) => { board.grid = event.target.checked; board.draw(); });
element("show-trails").addEventListener("change", (event) => { board.showTrails = event.target.checked; board.draw(); });
element("clear-trails").addEventListener("click", () => change([{type: "clear_movement"}], "Movement trails cleared"));
for (const kind of ["token", "region"]) {
  const button = element("snap-" + kind);
  const preference = "battleboard.snap." + kind;
  try { board.snap[kind] = localStorage.getItem(preference) === "true"; } catch { /* Optional browser storage. */ }
  button.setAttribute("aria-pressed", board.snap[kind]);
  button.addEventListener("click", () => {
    board.snap[kind] = !board.snap[kind];
    button.setAttribute("aria-pressed", board.snap[kind]);
    try { localStorage.setItem(preference, board.snap[kind]); } catch { /* Keep the current view preference. */ }
  });
}
element("fit").addEventListener("click", () => board.fit());
element("zoom-in").addEventListener("click", () => board.changeZoom(1.25));
element("zoom-out").addEventListener("click", () => board.changeZoom(.8));

const presetsDialog = element("presets-dialog");
const presetKind = element("preset-kind");
const presetFolder = element("preset-folder");
const presetItem = element("preset-item");
const presetStatus = element("preset-status");
const loadPreset = element("load-preset");
const savePreset = element("save-preset");
const presetLink = element("open-preset-copy");
let presetGeneration = 0;

function presetRequest(action, args = {}) {
  return request("/api/presets/" + action, {kind: presetKind.value, folder: presetFolder.value, ...args});
}

async function browsePresets(folder = presetFolder.value) {
  const generation = ++presetGeneration;
  const kind = presetKind.value;
  loadPreset.disabled = savePreset.disabled = true;
  savePreset.textContent = kind === "token" ? "Export selected token" : "Export encounter";
  try {
    const {folders, entries} = await presetRequest("list", {folder});
    if (generation !== presetGeneration) return;
    presetFolder.replaceChildren(new Option("Root folder", ""), ...folders.map(name => new Option(name, name)));
    presetFolder.value = folder;
    presetItem.replaceChildren(...entries.map(({name, id}) => new Option(name, id)));
    loadPreset.disabled = !entries.length;
    savePreset.disabled = kind === "token" && !selectedToken;
    presetStatus.textContent = entries.length ? "" : "This folder is empty.";
  } catch (error) {
    if (generation === presetGeneration) presetStatus.textContent = error.message;
  }
}

element("open-presets").addEventListener("click", () => {
  if (!state || busy) return;
  presetLink.hidden = true;
  presetsDialog.showModal();
  browsePresets("");
});
element("close-presets").addEventListener("click", () => presetsDialog.close());
presetKind.addEventListener("change", () => browsePresets(""));
presetFolder.addEventListener("change", () => browsePresets());
savePreset.addEventListener("click", async () => {
  savePreset.disabled = true;
  const name = element("preset-name").value.trim();
  const folder = element("preset-target").value.trim() || presetFolder.value;
  try {
    const saved = await presetRequest("save", {folder, ...(name && {name}),
      ...(presetKind.value === "token" && {token_id: selectedToken})});
    await browsePresets(folder);
    presetItem.value = saved.id;
    presetStatus.textContent = `Saved ${saved.name}.`;
  } catch (error) {
    presetStatus.textContent = error.message;
    savePreset.disabled = false;
  }
});
let importingPreset = false;
const browsePresetFiles = element("browse-preset-files");

async function importPreset(load) {
  if (importingPreset) return;
  importingPreset = true;
  loadPreset.disabled = browsePresetFiles.disabled = true;
  presetLink.hidden = true;
  try {
    const loaded = await load();
    if (loaded.token_id) {
      const latest = await request("/api/state");
      acceptEditorView(latest);
      selectedToken = loaded.token_id;
      showPanel("tokens");
      render();
      presetsDialog.close();
      status(`Placed ${loaded.name} at the center of the board.`);
    } else {
      presetLink.href = loaded.url;
      presetLink.hidden = false;
      presetStatus.textContent = "Imported an editable copy.";
    }
  } catch (error) {
    presetStatus.textContent = error.message;
  } finally {
    importingPreset = false;
    browsePresetFiles.disabled = false;
    loadPreset.disabled = !presetItem.value;
  }
}

loadPreset.addEventListener("click", () => importPreset(() => presetRequest("load", {
  id: presetItem.value, ...(presetKind.value === "token" && {expected_revision: state.revision}),
})));

function importPresetFile(file) {
  if (!file) return;
  if (/\.json$/i.test(file.name)) {
    importPreset(() => request("/api/import-token-file?revision=" + state.revision, file, "application/json"));
  } else if (/\.zip$/i.test(file.name)) {
    importPreset(() => request("/api/import-encounter-bundle", file, "application/zip"));
  } else {
    presetStatus.textContent = "Choose a token JSON or encounter ZIP.";
  }
}

const presetFiles = element("preset-files");
const presetDrop = element("preset-drop");
browsePresetFiles.addEventListener("click", () => presetFiles.click());
presetFiles.addEventListener("change", () => {
  importPresetFile(presetFiles.files[0]);
  presetFiles.value = "";
});
presetsDialog.addEventListener("dragover", event => event.preventDefault());
presetsDialog.addEventListener("drop", event => event.preventDefault());
presetDrop.addEventListener("drop", event => {
  event.preventDefault();
  if (event.dataTransfer.files.length === 1) importPresetFile(event.dataTransfer.files[0]);
  else presetStatus.textContent = "Drop one preset file at a time.";
});

const downloadBundle = element("download-encounter-bundle");
downloadBundle.addEventListener("click", async () => {
  downloadBundle.disabled = true;
  presetStatus.textContent = "Preparing encounter ZIP…";
  try {
    const response = await fetch("./api/encounter-bundle", {headers: {"X-Battleboard-Key": key}});
    if (!response.ok) throw new Error((await response.json()).error);
    const url = URL.createObjectURL(await response.blob());
    const link = document.createElement("a");
    link.href = url;
    link.download = "battleboard-encounter.zip";
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 30000);
    presetStatus.textContent = "Encounter ZIP ready.";
  } catch (error) {
    presetStatus.textContent = error.message;
  } finally {
    downloadBundle.disabled = false;
  }
});

element("clear-hypothetical").addEventListener("click", async () => {
  try {
    await request("/api/hypothetical", {clear: true});
    showHypothetical(null);
    board.draw();
  } catch (error) {
    status(error.message, true);
  }
});

// Used by the local headless renderer for the same revision and burst returned to chat.
export async function captureHypothetical(revision, effect) {
  if (state?.revision !== revision || !board.hypothetical ||
      Object.keys(effect).some(key => effect[key] !== board.hypothetical[key])) {
    throw new Error("The board or preview changed before capture.");
  }
  await Promise.all([...board.artwork.values()].map(image => image.decode().catch(() => {})));
  if (state.revision !== revision || !board.hypothetical ||
      Object.keys(effect).some(key => effect[key] !== board.hypothetical[key])) {
    throw new Error("The board or preview changed before capture.");
  }
  board.draw();
  return board.canvas.toDataURL("image/jpeg", 0.86).split(",")[1];
}

const restorePngFile = element("restore-png-file");
element("restore-png").addEventListener("click", () => restorePngFile.click());
restorePngFile.addEventListener("change", async () => {
  const file = restorePngFile.files[0];
  if (!file) return;
  restorePngFile.value = "";
  const button = element("restore-png");
  button.disabled = true;
  try {
    const recovered = await request("/api/restore-png", file, "image/png");
    status("PNG recovered.");
    const link = element("open-recovered");
    link.href = recovered.url;
    link.hidden = false;
  } catch (error) {
    status(error.message, true);
  } finally {
    button.disabled = false;
  }
});

const newEncounterDialog = element("new-encounter-dialog");
const newEncounterForm = element("new-encounter-form");
element("new-encounter").addEventListener("click", () => {
  if (!state || busy) return;
  newEncounterForm.reset();
  element("new-encounter-status").textContent = "";
  element("open-new-encounter").hidden = true;
  newEncounterDialog.showModal();
});
element("close-new-encounter").addEventListener("click", () => newEncounterDialog.close());
newEncounterForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const button = element("create-encounter");
  if (button.disabled) return;
  button.disabled = true;
  element("open-new-encounter").hidden = true;
  const message = element("new-encounter-status");
  message.textContent = "Creating separate encounter…";
  try {
    const result = await request("/api/new-encounter",
      values(newEncounterForm, ["ruleset", "width_squares", "height_squares"]));
    const link = element("open-new-encounter");
    link.href = result.url;
    link.hidden = false;
    message.textContent = "Created. The current board is unchanged; open the separate encounter.";
  } catch (error) {
    message.textContent = error.message;
  } finally {
    button.disabled = false;
  }
});

const playerImage = element("player-image");
const playerDownload = element("download-player");
const playerStatus = element("player-status");
let previewUrl;
let previewGeneration = 0;

element("open-player").addEventListener("click", async () => {
  if (!state || busy || playerDialog.open) return;
  element("player-map-view").value = board.side ? "side" : "overhead";
  playerDialog.showModal();
  await Promise.all([renderPlayerPreview(), loadRecapRounds()]);
});

async function renderPlayerPreview() {
  const generation = ++previewGeneration;
  playerImage.hidden = playerDownload.hidden = true;
  if (previewUrl) URL.revokeObjectURL(previewUrl);
  previewUrl = undefined;
  playerStatus.textContent = "Building player preview…";
  try {
    const mapView = element("player-map-view").value;
    element("player-crop").disabled = mapView === "side";
    const view = await request("/api/player-preview", {encounter_id: state.encounter_id,
      expected_revision: state.revision, view: mapView});
    const png = await makePlayerPng(view, board.grid, board.showTrails,
      {crop: element("player-crop").checked, legend: element("player-legend").checked, side: mapView === "side"});
    if (generation !== previewGeneration || !playerDialog.open) return;
    previewUrl = URL.createObjectURL(png);
    playerImage.src = previewUrl;
    await playerImage.decode();
    if (generation !== previewGeneration || !playerDialog.open) return;
    playerDownload.href = previewUrl;
    playerImage.hidden = playerDownload.hidden = false;
    playerStatus.textContent = view.tokens.length || view.terrain.length || view.effects?.length || view.arena.background_asset_id
      ? "" : "Nothing has been marked visible. The preview shows the empty arena.";
  } catch (error) {
    if (generation === previewGeneration && playerDialog.open) playerStatus.textContent = error.message;
  }
}
for (const id of ["player-crop", "player-legend", "player-map-view"]) {
  element(id).addEventListener("change", renderPlayerPreview);
}
const recapControls = element("recap-controls");
const recapScope = element("recap-scope");
const recapStatus = element("recap-status");
const recapBuild = element("build-recap");
const recapDownload = element("download-recap");
let recapUrl, recapGeneration = 0;

function clearRecapDownload() {
  if (recapUrl) URL.revokeObjectURL(recapUrl);
  recapUrl = undefined;
  recapDownload.hidden = true;
  recapDownload.removeAttribute("href");
}

function recapRequest(body, boardState = state) {
  return request("/api/player-recap", {encounter_id: boardState.encounter_id,
    expected_revision: boardState.revision, ...body});
}

async function loadRecapRounds() {
  const generation = ++recapGeneration;
  recapBuild.disabled = true;
  recapStatus.textContent = "Checking recorded turns…";
  recapScope.replaceChildren(new Option("Entire combat", "combat"));
  try {
    const recap = await recapRequest({});
    if (generation !== recapGeneration || !playerDialog.open) return;
    recap.rounds.forEach(({turns, finished}, index) => {
      const label = `Round ${index + 1}${finished ? "" : " (in progress)"} · ${turns} ${turns === 1 ? "turn" : "turns"}`;
      recapScope.add(new Option(label, index + 1));
    });
    recapStatus.textContent = !recap.rounds.length ? "No recorded turns yet."
      : recap.from_start ? "" : "This combat began before recording was available. Earlier turns are missing.";
    recapBuild.disabled = !recap.rounds.length;
  } catch (error) {
    if (generation === recapGeneration) recapStatus.textContent = error.message;
  }
}

recapControls.addEventListener("change", clearRecapDownload);
for (const id of ["player-map-view", "player-crop", "player-legend"]) {
  element(id).addEventListener("change", clearRecapDownload);
}
recapBuild.addEventListener("click", async () => {
  const generation = recapGeneration;
  clearRecapDownload();
  recapBuild.disabled = true;
  const scope = recapScope.value === "combat" ? "combat" : Number(recapScope.value);
  const cadence = element("recap-cadence").value;
  const view = element("player-map-view").value;
  const settings = {side: view === "side", crop: element("player-crop").checked,
    legend: element("player-legend").checked};
  const {grid, showTrails} = board;
  const boardState = state;
  const controls = [...recapControls.querySelectorAll("select"), ...["player-map-view", "player-crop", "player-legend"]
    .map(element)];
  const prior = controls.map(control => control.disabled);
  controls.forEach(control => { control.disabled = true; });
  try {
    recapStatus.textContent = "Preparing sequence…";
    const {frames} = await recapRequest({scope, cadence}, boardState);
    const zip = await buildRecapZip(frames, async (frame) => {
      if (generation !== recapGeneration || !playerDialog.open) throw new Error("Export closed");
      recapStatus.textContent = `Rendering image ${frame + 1} of ${frames.length}…`;
      const snapshot = await recapRequest({scope, cadence, view, frame}, boardState);
      return makePlayerPng(snapshot, grid, showTrails, settings);
    });
    if (generation !== recapGeneration || !playerDialog.open) return;
    recapUrl = URL.createObjectURL(zip);
    recapDownload.href = recapUrl;
    recapDownload.download = `battleboard-${scope === "combat" ? "combat" : "round-" + scope}-by-${cadence}-${view}.zip`;
    recapDownload.hidden = false;
    recapStatus.textContent = `${frames.length} ${frames.length === 1 ? "image" : "images"} ready.`;
  } catch (error) {
    if (generation === recapGeneration) recapStatus.textContent = error.message;
  } finally {
    if (generation === recapGeneration) {
      controls.forEach((control, index) => { control.disabled = prior[index]; });
      recapBuild.disabled = false;
    }
  }
});

element("close-player").addEventListener("click", () => playerDialog.close());
playerDialog.addEventListener("close", () => {
  previewGeneration++;
  recapGeneration++;
  for (const id of ["recap-scope", "recap-cadence", "player-map-view", "player-legend"]) element(id).disabled = false;
  clearRecapDownload();
  if (previewUrl) URL.revokeObjectURL(previewUrl);
  previewUrl = undefined;
  playerImage.hidden = playerDownload.hidden = true;
  playerImage.removeAttribute("src");
  playerDownload.removeAttribute("href");
});

function canSync() {
  return state && !document.hidden && !busy && !draft && !board.pointer &&
    !historyDialog.open && !playerDialog.open && !presetsDialog.open && !newEncounterDialog.open &&
    !document.activeElement?.matches("form :is(input, select, textarea)");
}

async function syncBoard() {
  if (syncing || !canSync()) return;
  syncing = true;
  const revision = state.revision;
  try {
    const latest = await request("/api/state?after_revision=" + revision);
    if (!canSync() || state.revision !== revision) return;
    key = latest.key;
    if (latest.state) {
      acceptEditorView(latest);
      render();
      status("Board updated");
    } else {
      const effect = latest.hypothetical?.effect ?? null;
      if (JSON.stringify(effect) !== JSON.stringify(board.hypothetical)) {
        showHypothetical(latest.hypothetical);
        board.draw();
      }
    }
  } catch {
    // Keep the current board visible and retry when the editor is available.
  } finally {
    syncing = false;
  }
}

try {
  const bootstrap = await request("/api/state");
  key = bootstrap.key;
  acceptEditorView(bootstrap);
  render();
  status("Encounter ready");
  if (bootstrap.bridge_enabled) {
    setInterval(syncBoard, 1500);
    document.addEventListener("visibilitychange", syncBoard);
  }
} catch (error) {
  status(error.message, true);
}
