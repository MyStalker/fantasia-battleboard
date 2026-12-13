import {activeActionTurn} from "./actions.js";

const element = id => document.getElementById(id);
const inputNumber = field => field.value === "" ? null : field.valueAsNumber;

export function describeAttack(receipt) {
  const c = receipt.calculation, i = receipt.inputs;
  const hit = c.hit ? (c.critical ? "Confirmed critical" : "Hit") : "Miss";
  return [
    `${hit} · d20 ${i.d20} + Attack ${i.attack_bonus} + commitment (${c.attack_modifier}) = ${c.attack_total} vs ${c.defense}`,
    ...(i.confirmation_d20 == null ? [] : [
      `Confirmation ${i.confirmation_d20} → ${c.confirmation_total} vs ${c.defense}`
    ]),
    `Raw ${i.raw_damage} · armor ${i.armor} − AP ${i.armor_penetration} → effective armor ${c.effective_armor}`,
    `Post-armor ${c.post_armor} · final damage ${c.damage}`,
    receipt.damage_mode === "manual" ? `DM adjudication · ${receipt.routing_note}` : receipt.routing_note,
    `Health ${receipt.before.health ?? "?"} → ${receipt.after.health ?? "?"} · Shimmer ${receipt.before.shimmer ?? "?"} → ${receipt.after.shimmer ?? "?"}`,
  ].join("\n");
}

export function createDirectAttackPanel({request, change, markDraft}) {
  const form = element("direct-attack-form");
  const output = element("direct-attack-result");
  const apply = element("direct-attack-apply");
  const previewButton = element("direct-attack-preview");
  let state, action, turn, preview, draftSequence = 0;

  function invalidate() {
    draftSequence++;
    preview = null;
    apply.disabled = true;
    output.textContent = "";
  }

  function updateTarget() {
    const target = state?.tokens.find(t => t.id === form.elements.target_token_id.value);
    form.elements.agility.value = target?.mystaria_stats?.agility ?? "";
    form.elements.armor.value = "";
    form.elements.armor.placeholder = target?.mystaria_stats?.armor == null
      ? "Supply applicable armor" : `Recorded armor ${target.mystaria_stats.armor}; confirm coverage`;
  }

  function updateRoll() {
    const threat = form.elements.d20.valueAsNumber === 20;
    element("direct-confirmation-field").hidden = !threat;
    form.elements.confirmation_d20.disabled = !threat;
    form.elements.confirmation_d20.required = threat;
  }

  form.addEventListener("input", () => {
    invalidate();
    updateRoll();
    markDraft();
  });
  form.elements.target_token_id.addEventListener("change", updateTarget);

  form.addEventListener("submit", async event => {
    event.preventDefault();
    if (!action || !turn) return;
    const fields = form.elements;
    const inputs = Object.fromEntries(["d20", "confirmation_d20", "attack_bonus", "agility", "raw_damage",
      "armor", "armor_penetration"].map(field => [field, inputNumber(fields[field])]));
    if (inputs.d20 !== 20) inputs.confirmation_d20 = null;
    const operation = {type: "resolve_mystaria_direct_attack", token_id: turn.token_id, action_id: action.id,
      target_token_id: fields.target_token_id.value, inputs, damage_mode: fields.damage_mode.value,
      reason: fields.reason.value.trim(), dm_confirmed: true};
    const revision = state.revision;
    const encounter = state.encounter_id;
    const sequence = ++draftSequence;
    previewButton.disabled = apply.disabled = true;
    output.textContent = "Calculating…";
    try {
      const result = await request("/api/commands", {encounter_id: encounter, expected_revision: revision,
        request_id: crypto.randomUUID(), operations: [operation], preview_only: true});
      if (state.revision !== revision || state.encounter_id !== encounter || sequence !== draftSequence) return;
      const receipt = result.state.mystaria_attack_log.at(-1);
      output.textContent = describeAttack(receipt);
      if (!receipt.awaiting_ruling) {
        preview = {operation, revision};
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
    change([approval.operation], "Direct attack resolved", approval.revision);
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
    if (form.hidden) return;
    form.reset();
    form.elements.target_token_id.replaceChildren(...targets.map(t => new Option(`${t.name} · ${t.id}`, t.id)));
    const stats = actor?.mystaria_stats;
    form.elements.attack_bonus.value = stats?.physical_attack ?? "";
    form.elements.raw_damage.value = Number.isInteger(stats?.physical_damage) ? stats.physical_damage : "";
    form.elements.armor_penetration.value = Number.isInteger(stats?.armor_penetration) ? stats.armor_penetration : "";
    updateTarget();
    updateRoll();
  };
}
