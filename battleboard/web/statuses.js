import {advancedSummary} from "./advanced-status.js";
import {exceptionSummary} from "./exception-status.js";
const el = id => document.getElementById(id);
const number = field => field.value === "" ? null : field.valueAsNumber;
const title = severity => ["Buildup only", "Standard", "Advanced"][severity];

export function activeNamed(token, name) {
  return token?.mystaria_statuses?.find(t => t.severity > 0 && t.named_effect?.profile === name);
}

export function namedRestrictions(token) {
  const freeze = activeNamed(token, "freeze"), binding = activeNamed(token, "binding"), buried = activeNamed(token, "buried");
  const leg = binding?.severity === 1 && binding.named_effect.part === "leg";
  const frozen = freeze?.severity === 1, debris = buried?.severity === 1;
  return {incapacitated: freeze?.severity === 2 || binding?.severity === 2 || buried?.severity === 2 || advancedSummary(token).blocked || exceptionSummary(token).incapacitated,
    halves: Number(frozen) + Number(leg) + Number(debris), pressure: 2 * Number(frozen) + Number(leg) + 2 * Number(debris) + advancedSummary(token).pressure};
}

export function statusText(track, round) {
  const due = value => value == null ? "unset" : `round ${value}${round != null && round >= value ? " · review now" : ""}`;
  return [
    `${track.name} · ${title(track.severity)} · ${track.buildup} buildup · ${track.visibility === "dm" ? "DM-only" : "player label"}`,
    `Thresholds ${track.thresholds.standard} / ${track.thresholds.advanced} · buildup review ${due(track.buildup_due_round)} · active review ${due(track.active_due_round)}`,
    ...(track.advanced_effect ? ["Managed advanced elemental effect — use Advanced elemental statuses."] : []),
    ...(track.environmental_burial ? ["Persistent actual debris — use Impacts for Buried application and relief."] : []),
    ...(track.clock_review ? ["Review carried clocks before adding buildup."] : []),
    `Source · ${track.source}`,
    ...(track.effect ? [`DM effect · ${track.effect}`] : []),
    ...(track.named_effect?.profile === "burning" ? [
      `Burning next tick · ${track.named_effect.burning_next == null ? "DM phase ruling needed" : `${track.named_effect.burning_next} proper turn end(s)`}`
    ] : []),
    ...(track.named_effect?.profile === "binding" ? [`Original bound location · ${track.named_effect.location}`] : []),
  ].join("\n");
}

export function createStatusesPanel({request, change, markDraft}) {
  const apply = el("status-apply-form"), edit = el("status-edit-form"), review = el("status-preview-result");
  const commit = el("status-confirm"), named = el("status-named-form");
  let board, token, approved, generation = 0;

  function invalidate() {
    generation++;
    approved = null;
    commit.disabled = true;
    review.textContent = "";
  }

  function showFields(id, show) {
    const field = el(id);
    field.hidden = field.disabled = !show;
  }

  function applyFields() {
    const custom = apply.elements.mode.value === "custom";
    if (custom) apply.elements.buildup_method.value = "amount";
    apply.elements.buildup_method.disabled = custom;
    showFields("status-custom-fields", custom);
    const calculated = apply.elements.buildup_method.value === "power";
    showFields("status-power-fields", calculated);
    apply.elements.amount.disabled = calculated;
    el("status-amount-field").hidden = calculated;
  }

  function editFields() {
    const track = token?.mystaria_statuses?.find(t => t.id === edit.elements.status_id.value);
    for(const option of edit.elements.kind.options)
      option.disabled=!!track?.environmental_burial&&option.value!=="set_visibility";
    if(track?.environmental_burial)edit.elements.kind.value="set_visibility";
    const kind = edit.elements.kind.value;
    showFields("status-edit-clocks", kind === "set_clocks");
    showFields("status-edit-visibility", kind === "set_visibility");
    showFields("status-edit-reduce", kind === "reduce");
    edit.elements.buildup_due_round.value = track?.buildup_due_round ?? "";
    edit.elements.active_due_round.value = track?.active_due_round ?? "";
    edit.elements.visibility.value = track?.visibility ?? "dm";
  }

  function namedFields() {
    const burning = named.elements.profile.value === "burning";
    el("status-burning-field").hidden = !burning;
    named.elements.burning_next.disabled = !burning;
    showFields("status-binding-fields", named.elements.profile.value === "binding");
  }

  function selectNamedTrack() {
    const track = token?.mystaria_statuses?.find(t => t.id === named.elements.status_id.value);
    const f = named.elements, existing = track?.named_effect;
    const suggestion = track?.name.toLowerCase().includes("binding") ? "binding" : track?.id;
    f.profile.value = existing?.profile ?? (["burning","freeze","binding"].includes(suggestion) ? suggestion : "burning");
    f.burning_next.value = existing?.burning_next ?? "";
    f.part.value = existing?.part ?? "arm";
    f.location.value = existing?.location ?? "";
    namedFields();
  }

  named.elements.profile.addEventListener("change", namedFields);
  named.elements.status_id.addEventListener("change", selectNamedTrack);
  for (const form of [apply, edit, named]) form.addEventListener("input", () => { invalidate(); markDraft(); });
  apply.elements.mode.addEventListener("change", applyFields);
  apply.elements.buildup_method.addEventListener("change", applyFields);
  edit.elements.kind.addEventListener("change", editFields);
  edit.elements.status_id.addEventListener("change", editFields);

  async function preview(operation) {
    const revision = board.revision, encounter_id = board.encounter_id;
    const stamp = ++generation;
    approved = null;
    commit.disabled = true;
    review.textContent = "Checking status…";
    try {
      const result = await request("/api/commands", {encounter_id, expected_revision: revision,
        request_id: crypto.randomUUID(), operations: [operation], preview_only: true});
      if (stamp !== generation || revision !== board.revision || encounter_id !== board.encounter_id) return;
      const event = result.state.mystaria_status_log.at(-1);
      const lines = [];
      if (event.before) lines.push(`Before · ${event.before.buildup} buildup · ${title(event.before.severity)}`);
      lines.push(event.after ? statusText(event.after, board.combat.round) : "The track will be removed.");
      review.textContent = lines.join("\n");
      approved = {operation, revision};
      commit.disabled = false;
    } catch (error) {
      if (stamp === generation) review.textContent = error.message;
    }
  }

  apply.addEventListener("submit", event => {
    event.preventDefault();
    if (!token) return;
    const f = apply.elements;
    const custom = f.mode.value === "custom";
    const application = f.buildup_method.value === "amount" ? {amount: number(f.amount)} : {
      power: number(f.power), delivery: f.delivery.value, incapacitating: f.incapacitating.checked,
      critical: f.critical.checked};
    const operation = {type: "apply_mystaria_status", token_id: token.id, status_id: f.status_id.value.trim(),
      name: f.name.value.trim(), source: f.source.value.trim(), application,
      thresholds: custom ? {standard: number(f.standard), advanced: number(f.advanced)} : null,
      visibility: f.visibility.value, reason: f.reason.value.trim(), dm_confirmed: true};
    if (custom) operation.custom_buildup_due_round = number(f.custom_buildup_due_round);
    if (f.active_due_round.value !== "") operation.active_due_round = number(f.active_due_round);
    if (f.effect.value.trim()) operation.effect = f.effect.value.trim();
    preview(operation);
  });

  edit.addEventListener("submit", event => {
    event.preventDefault();
    if (!token) return;
    const f = edit.elements, kind = f.kind.value;
    const operation = {type: "edit_mystaria_status", token_id: token.id, status_id: f.status_id.value,
      kind, reason: f.reason.value.trim(), dm_confirmed: true};
    if (kind === "reduce") operation.amount = number(f.amount);
    if (kind === "set_visibility") operation.visibility = f.visibility.value;
    if (kind === "set_clocks") {
      operation.buildup_due_round = number(f.buildup_due_round);
      operation.active_due_round = number(f.active_due_round);
    }
    preview(operation);
  });

  named.addEventListener("submit", event => {
    event.preventDefault();
    if (!token) return;
    const f = named.elements, profile = f.profile.value;
    preview({type:"set_mystaria_named_effect",token_id:token.id,status_id:f.status_id.value,profile,
      burning_next:profile === "burning" && f.burning_next.value ? Number(f.burning_next.value) : null,
      part:profile === "binding" ? f.part.value : null,location:profile === "binding" ? f.location.value.trim() : null,
      reason:f.reason.value.trim(),dm_confirmed:true});
  });

  commit.addEventListener("click", () => {
    if (!approved) return;
    commit.disabled = true;
    change([approved.operation], "Status track updated", approved.revision);
  });

  return function render(selected, state) {
    board = state;
    token = selected?.kind === "object" ? null : selected;
    invalidate();
    const tracks = token?.mystaria_statuses ?? [];
    el("status-target").textContent = token ? `Selected · ${token.name}` : "Select a character token.";
    const list = el("status-tracks");
    list.replaceChildren();
    for (const track of tracks) {
      const row = document.createElement("li");
      const details = document.createElement("p");
      details.textContent = statusText(track, state.combat.round);
      const reuse = document.createElement("button");
      reuse.type = "button";
      reuse.textContent = "Add to this track";
      reuse.addEventListener("click", () => {
        invalidate();
        apply.reset();
        const f = apply.elements;
        f.status_id.value = track.id;
        f.name.value = track.name;
        f.mode.value = track.mode;
        f.visibility.value = track.visibility;
        f.effect.value = track.effect ?? "";
        if (track.mode === "custom") {
          f.standard.value = track.thresholds.standard;
          f.advanced.value = track.thresholds.advanced;
          f.custom_buildup_due_round.value = track.buildup_due_round ?? "";
        }
        applyFields();
        markDraft();
        f.source.focus();
      });
      row.append(details);
      if(!track.environmental_burial&&!track.advanced_effect)row.append(reuse);
      list.append(row);
    }
    apply.hidden = !token;
    edit.hidden = !tracks.some(t=>!t.advanced_effect);
    const active = tracks.filter(t => t.severity > 0 && !t.environmental_burial && (t.named_effect ||
      ["burning","freeze","binding","jestercraft binding"].includes(t.name.toLowerCase())));
    named.hidden = active.length === 0;
    named.reset();
    named.elements.status_id.replaceChildren(...active.map(t => new Option(t.name, t.id)));
    selectNamedTrack();
    apply.reset();
    edit.reset();
    edit.elements.status_id.replaceChildren(...tracks.filter(t=>!t.advanced_effect).map(t => new Option(t.name, t.id)));
    applyFields();
    editFields();
  };
}
