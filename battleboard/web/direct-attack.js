import {advancedSummary} from "./advanced-status.js";
import {activeActionTurn} from "./actions.js";

const element = id => document.getElementById(id);
const inputNumber = field => field.value === "" ? null : field.valueAsNumber;

function damageLines(inputs, calculation) {
  if (!Object.hasOwn(inputs, "energy")) {
    return [
      `Raw ${inputs.raw_damage} · armor ${inputs.armor} − AP ${inputs.armor_penetration} → effective armor ${calculation.effective_armor}`,
      `Post-armor ${calculation.post_armor} · final damage ${calculation.damage}`,
    ];
  }
  const lines = [];
  if (inputs.physical) {
    const p = inputs.physical;
    const c = calculation.physical;
    lines.push(`Physical ${p.raw_damage} · armor ${p.armor} − AP ${p.armor_penetration} → effective armor ${c.effective_armor} · after armor ${c.post_armor}`);
  }
  if (inputs.energy) {
    const e = inputs.energy;
    const er = e.energy_resistance == null ? "" : ` · ER reference ${e.energy_resistance}`;
    const note = e.defense_note ? ` · ${e.defense_note}` : "";
    lines.push(`Energy ${e.raw_damage}${er} · after defenses ${calculation.energy.post_defense ?? "DM ruling needed"}${note}`);
  }
  lines.push(`After defenses ${calculation.post_defense ?? "?"} · final damage ${calculation.damage ?? "?"}`);
  return lines;
}

function pressureLines(pressure) {
  if (!pressure) return [];
  const trapped = pressure.trapped ? " · Trapped from Pressure" : "";
  const reflex = pressure.reflex_after == null ? "" : ` · Reflex ${pressure.reflex_before} → ${pressure.reflex_after}`;
  return [`Pressure ${pressure.net} net → ${pressure.effective} effective · Agility ${pressure.agility_before} → ${pressure.agility_after}${reflex}${trapped}`];
}

export function describeManeuver(receipt) {
  const c = receipt.calculation, i = receipt.inputs;
  const outcome = c.success ? "Succeeded" : "Failed";
  const defense = c.defense_basis === "equal" ? "Agility and Poise tied" : c.defense_basis === "poise" ? "Poise" : "Agility";
  return [
    `${receipt.maneuver} · ${outcome} · d20 ${i.d20} + Attack ${i.attack_bonus} + commitment (${c.attack_modifier}) = ${c.attack_total} vs ${c.defense}`,
    `Agility ${c.agility_used} · Poise ${i.poise} · defense uses ${defense}`,
    ...pressureLines(c.pressure),
    `Eligibility · ${receipt.eligibility}`,
    ...(receipt.awaiting_ruling ? ["Confirm the effect before applying."] : []),
    ...(receipt.outcome ? [`DM effect · ${receipt.outcome}`] : []),
    ...(receipt.condition ? [`Condition · ${receipt.condition}${receipt.condition_added ? "" : " (already present)"}`] : []),
  ].join("\n");
}

export function describeAttack(receipt) {
  const c = receipt.calculation, i = receipt.inputs;
  const hit = c.hit ? (c.critical ? "Confirmed critical" : "Hit") : "Miss";
  return [
    `${hit} · d20 ${i.d20} + Attack ${i.attack_bonus} + commitment (${c.attack_modifier}) = ${c.attack_total} vs ${c.defense}`,
    ...(i.confirmation_d20 == null ? [] : [
      `Confirmation ${i.confirmation_d20} → ${c.confirmation_total} vs ${c.defense}`
    ]),
    ...pressureLines(c.pressure),
    ...damageLines(i, c),
    receipt.routing_note,
    ...(receipt.damage_mode === "manual" && receipt.reason ? [`DM adjudication · ${receipt.reason}`] : []),
    `Health ${receipt.before.health ?? "?"} → ${receipt.after.health ?? "?"} · Shimmer ${receipt.before.shimmer ?? "?"} → ${receipt.after.shimmer ?? "?"}`,
  ].join("\n");
}

export function createDirectAttackPanel({request, change, markDraft}) {
  const form = element("direct-attack-form");
  const output = element("direct-attack-result");
  const apply = element("direct-attack-apply");
  const previewButton = element("direct-attack-preview");
  const physicalFields = element("direct-physical-fields");
  const energyFields = element("direct-energy-fields");
  const maneuverFields = element("direct-maneuver-fields");
  const hpFields = element("direct-hp-routing");
  let state, action, turn, preview, draftSequence = 0;
  let suggestedAttack = null;

  function invalidate() {
    draftSequence++;
    preview = null;
    apply.disabled = true;
    output.textContent = "";
  }

  function updateTarget() {
    const target = state?.tokens.find(t => t.id === form.elements.target_token_id.value);
    form.elements.agility.value = target?.mystaria_stats?.agility ?? "";
    form.elements.poise.value = target?.mystaria_stats?.poise ?? "";
    form.elements.net_pressure.value = "";
    form.elements.reflex.value = target?.mystaria_stats?.reflex ?? "";
    updatePressure();
    form.elements.armor.value = "";
    form.elements.armor.placeholder = target?.mystaria_stats?.armor == null
      ? "Supply applicable armor" : `Recorded armor ${target.mystaria_stats.armor}; confirm coverage`;
    form.elements.energy_resistance.value = "";
    form.elements.energy_after_defense.value = "";
    form.elements.energy_defense_note.value = "";
    form.elements.energy_resistance.placeholder = target?.mystaria_stats?.energy_resistance == null
      ? "Optional effective value" : `Recorded ER ${target.mystaria_stats.energy_resistance}; confirm applicability`;
    const erosion=advancedSummary(target);
    if(erosion.fraction!==1)form.elements.energy_resistance.placeholder=erosion.er==null?
      `Erosion ×${erosion.fraction}; base ER unknown; review effective ER`:
      `Erosion ER reference ${erosion.er} (unrounded); confirm applicable effective ER`;
    updateEnergyNote();
  }

  function updateEnergyNote() {
    form.elements.energy_defense_note.required = !energyFields.disabled && form.elements.energy_after_defense.value !== "";
  }

  function updateDelivery() {
    const mode = form.elements.delivery.value;
    const control = mode === "maneuver";
    physicalFields.hidden = physicalFields.disabled = mode === "energy" || control;
    energyFields.hidden = energyFields.disabled = mode === "physical" || control;
    maneuverFields.hidden = maneuverFields.disabled = !control;
    hpFields.hidden = hpFields.disabled = control;
    apply.textContent = control ? "Confirm maneuver" : "Confirm attack";
    const stats = state.tokens.find(t => t.id === turn?.token_id)?.mystaria_stats;
    const nextSuggestion = mode === "physical" ? stats?.physical_attack : mode === "energy" ? stats?.magical_attack : null;
    const attack = form.elements.attack_bonus;
    if (attack.value === "" || inputNumber(attack) === suggestedAttack) attack.value = nextSuggestion ?? "";
    suggestedAttack = nextSuggestion ?? null;
    if (!energyFields.disabled && form.elements.energy_raw_damage.value === "" && Number.isInteger(stats?.magical_damage)) {
      form.elements.energy_raw_damage.value = stats.magical_damage;
    }
    updateEnergyNote();
    updateRoll();
  }

  function updatePressure() {
    const explicit = form.elements.net_pressure.value !== "";
    element("direct-reflex-field").hidden = !explicit;
    form.elements.reflex.disabled = !explicit;
  }

  function readRoll(fields) {
    const roll = Object.fromEntries(["d20", "attack_bonus", "agility"].map(name => [name, inputNumber(fields[name])]));
    const net = inputNumber(fields.net_pressure);
    if (net == null) return roll;
    return {...roll, net_pressure: net, reflex: inputNumber(fields.reflex)};
  }

  function readAttackInputs(fields) {
    const roll = readRoll(fields);
    roll.confirmation_d20 = roll.d20 === 20 ? inputNumber(fields.confirmation_d20) : null;
    const physical = physicalFields.disabled ? null : Object.fromEntries(["raw_damage", "armor", "armor_penetration"]
      .map(name => [name, inputNumber(fields[name])]));
    if (energyFields.disabled) return {...roll, ...physical};
    const energy = {
      raw_damage: inputNumber(fields.energy_raw_damage),
      energy_resistance: inputNumber(fields.energy_resistance),
      after_defense: inputNumber(fields.energy_after_defense),
      defense_note: fields.energy_defense_note.value.trim() || null,
    };
    return {...roll, physical, energy};
  }

  function updateRoll() {
    const threat = maneuverFields.disabled && form.elements.d20.valueAsNumber === 20;
    element("direct-confirmation-field").hidden = !threat;
    form.elements.confirmation_d20.disabled = !threat;
    form.elements.confirmation_d20.required = threat;
  }

  form.addEventListener("input", () => {
    invalidate();
    updateRoll();
    updatePressure();
    updateEnergyNote();
    markDraft();
  });
  form.elements.target_token_id.addEventListener("change", updateTarget);
  form.elements.delivery.addEventListener("change", updateDelivery);

  form.addEventListener("submit", async event => {
    event.preventDefault();
    if (!action || !turn) return;
    const fields = form.elements;
    const control = !maneuverFields.disabled;
    const common = {token_id: turn.token_id, action_id: action.id, target_token_id: fields.target_token_id.value,
      dm_confirmed: true};
    const operation = control
      ? {...common, type: "resolve_mystaria_maneuver", maneuver: fields.maneuver.value,
          inputs: {...readRoll(fields), poise: inputNumber(fields.poise)}, eligibility: fields.eligibility.value.trim(),
          outcome: fields.maneuver_outcome.value.trim() || null, condition: fields.maneuver_condition.value.trim() || null}
      : {...common, type: "resolve_mystaria_direct_attack", inputs: readAttackInputs(fields),
          damage_mode: fields.damage_mode.value, reason: fields.reason.value.trim()};
    const revision = state.revision;
    const encounter = state.encounter_id;
    const sequence = ++draftSequence;
    previewButton.disabled = apply.disabled = true;
    output.textContent = "Calculating…";
    try {
      const result = await request("/api/commands", {encounter_id: encounter, expected_revision: revision,
        request_id: crypto.randomUUID(), operations: [operation], preview_only: true});
      if (state.revision !== revision || state.encounter_id !== encounter || sequence !== draftSequence) return;
      const receipt = (control ? result.state.mystaria_maneuver_log : result.state.mystaria_attack_log).at(-1);
      output.textContent = control ? describeManeuver(receipt) : describeAttack(receipt);
      if (!receipt.awaiting_ruling) {
        preview = {operation, revision, control};
        apply.disabled = false;
      }
    } catch (error) {
      if (sequence === draftSequence) output.textContent = error.message;
    } finally {
      previewButton.disabled = false;
    }
  });

  apply.addEventListener("click", () => {
    if (!preview) return;
    const approval = preview;
    apply.disabled = true;
    change([approval.operation], approval.control ? "Maneuver resolved" : "Direct attack resolved", approval.revision);
  });

  return function render(board) {
    state = board;
    turn = activeActionTurn(state);
    action = turn?.actions.find(a => a.status === "committed" && ["quick_attack", "full_attack"].includes(a.kind));
    const actor = state.tokens.find(t => t.id === turn?.token_id);
    const targets = state.tokens.filter(t => t.id !== actor?.id && t.kind !== "object" && !t.out_of_combat);
    form.hidden = !action || !!turn?.hold || actor?.mystaria_resources?.unconscious === true || targets.length === 0;
    invalidate();
    const last = state.mystaria_attack_log?.at(-1);
    const summary = element("direct-attack-last");
    summary.hidden = !last;
    summary.textContent = last ? `Last direct attack\n${describeAttack(last)}` : "";
    const lastManeuver = state.mystaria_maneuver_log?.at(-1);
    const maneuverSummary = element("direct-maneuver-last");
    maneuverSummary.hidden = !lastManeuver;
    maneuverSummary.textContent = lastManeuver ? `Last control maneuver\n${describeManeuver(lastManeuver)}` : "";
    if (form.hidden) return;
    form.reset();
    form.elements.target_token_id.replaceChildren(...targets.map(t => new Option(`${t.name} · ${t.id}`, t.id)));
    const stats = actor?.mystaria_stats;
    suggestedAttack = null;
    updateDelivery();
    form.elements.raw_damage.value = Number.isInteger(stats?.physical_damage) ? stats.physical_damage : "";
    form.elements.armor_penetration.value = Number.isInteger(stats?.armor_penetration) ? stats.armor_penetration : "";
    updateTarget();
    updateRoll();
  };
}
