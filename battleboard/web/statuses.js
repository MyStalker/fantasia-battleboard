const el = id => document.getElementById(id);
const number = field => field.value === "" ? null : field.valueAsNumber;
const title = severity => ["Buildup only", "Standard", "Advanced"][severity];

export function statusText(track, round) {
  const due = value => value == null ? "unset" : `round ${value}${round != null && round >= value ? " · review now" : ""}`;
  return [
    `${track.name} · ${title(track.severity)} · ${track.buildup} buildup · ${track.visibility === "dm" ? "DM-only" : "player label"}`,
    `Thresholds ${track.thresholds.standard} / ${track.thresholds.advanced} · buildup review ${due(track.buildup_due_round)} · active review ${due(track.active_due_round)}`,
    ...(track.clock_review ? ["Review carried clocks before adding buildup."] : []),
    `Source · ${track.source}`,
    ...(track.effect ? [`DM effect · ${track.effect}`] : []),
  ].join("\n");
}

export function createStatusesPanel({request, change, markDraft}) {
  const apply = el("status-apply-form"), edit = el("status-edit-form"), review = el("status-preview-result");
  const commit = el("status-confirm");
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
    const kind = edit.elements.kind.value;
    showFields("status-edit-clocks", kind === "set_clocks");
    showFields("status-edit-visibility", kind === "set_visibility");
    showFields("status-edit-reduce", kind === "reduce");
    const track = token?.mystaria_statuses?.find(t => t.id === edit.elements.status_id.value);
    edit.elements.buildup_due_round.value = track?.buildup_due_round ?? "";
    edit.elements.active_due_round.value = track?.active_due_round ?? "";
    edit.elements.visibility.value = track?.visibility ?? "dm";
  }

  for (const form of [apply, edit]) form.addEventListener("input", () => { invalidate(); markDraft(); });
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
      row.append(details, reuse);
      list.append(row);
    }
    apply.hidden = !token;
    edit.hidden = tracks.length === 0;
    apply.reset();
    edit.reset();
    edit.elements.status_id.replaceChildren(...tracks.map(t => new Option(t.name, t.id)));
    applyFields();
    editFields();
  };
}
