import {Board} from "./board.js";
import {makePlayerPng} from "./player.js";
import {drawPortrait, regionColor} from "./renderer.js";

const element = (id) => document.getElementById(id);
const tokenForm = element("token-form");
const arenaForm = element("arena-form");
const terrainForm = element("terrain-form");
const cropForm = element("crop-form");
const tokenSharing = element("token-sharing-form");
const playerDialog = element("player-dialog");
const bridgeDialog = element("bridge-dialog");
const tokenShareFields = ["name", "portrait", "hp", "ac", "altitude"];
let state, key, selectedToken, selectedTerrain, busy = false;

const board = new Board(element("board"), {
  select: (kind, id) => (kind === "token" ? selectToken(id) : selectRegion(id)),
  move: (kind, target, position, revision) => {
    if (kind === "token") {
      const operation = {type: "move_token", token_id: target.id, position: {...position, z_ft: target.absolute_z_ft}};
      return change([operation], "Token moved", revision);
    }
    return change([{type: "put_terrain", terrain: {...target, ...position}}], "Region moved", revision);
  },
  artChanged: renderPortrait,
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
    body: contentType === "application/json" ? JSON.stringify(body) : body,
  };
  const response = await fetch(path, options);
  const data = await response.json();
  if (!response.ok) {
    if (data.state) {
      state = data.state;
      render();
    }
    throw new Error(data.error || "The editor could not complete the request.");
  }
  return data;
}

async function edit(action) {
  if (busy || !state) return;
  busy = true;
  try {
    await action();
  } catch (error) {
    status(error.message, true);
  } finally {
    busy = false;
  }
}

async function commit(operations, message, expectedRevision, after) {
  const result = await request("/api/commands", {
    encounter_id: state.encounter_id, request_id: crypto.randomUUID(), expected_revision: expectedRevision,
    operations,
  });
  state = result.state;
  if (after) after();
  render();
  status(message);
}

function change(operations, message, revision = state?.revision, after) {
  return edit(() => commit(operations, message, revision, after));
}

function showPanel(name) {
  for (const button of document.querySelectorAll("[data-panel]")) {
    const active = button.dataset.panel === name;
    button.setAttribute("aria-pressed", active);
    element(button.dataset.panel).hidden = !active;
  }
}

function selectToken(id) {
  if (selectedToken !== id) {
    selectedToken = id;
    render();
  }
  showPanel("tokens");
}

function selectRegion(id) {
  if (selectedTerrain !== id) {
    selectedTerrain = id;
    render();
  }
  showPanel("terrain");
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
  for (const field of tokenShareFields) {
    tokenSharing.elements[field].disabled = !visible;
  }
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

function renderPortrait() {
  const token = currentToken();
  const preview = element("portrait-preview");
  const image = token ? board.image(token.portrait_asset_id) : null;
  preview.hidden = !image;
  if (image) {
    const ctx = preview.getContext("2d");
    ctx.clearRect(0, 0, preview.width, preview.height);
    drawPortrait(ctx, image, token.portrait_crop, 0, 0, preview.width, preview.height);
  }
}

function render() {
  const {arena, terrain, tokens, revision} = state;
  selectedToken = tokens.find(({id}) => id === selectedToken)?.id ?? tokens[0]?.id;
  selectedTerrain = terrain.find(({id}) => id === selectedTerrain)?.id ?? terrain[0]?.id;
  const token = currentToken();
  const region = terrain.find(({id}) => id === selectedTerrain);
  element("board-size").textContent = `${arena.width_squares} × ${arena.height_squares} squares · ${arena.feet_per_square} ft/sq`;
  element("revision").textContent = `Revision ${revision}`;
  options(element("token-list"), tokens, selectedToken, (item) => item.name);
  element("empty-tokens").hidden = Boolean(token);
  tokenForm.hidden = element("portrait-tools").hidden = !token;
  element("token-sharing").hidden = !token;
  if (token) {
    assign(tokenForm, {name: token.name, x: token.x, y: token.y, z: token.absolute_z_ft,
      w: token.footprint.w, h: token.footprint.h, support: token.support,
      hp: token.hp?.current, max: token.hp?.max, ac: token.ac});
    cropForm.hidden = !token.portrait_asset_id;
    assign(cropForm, {x: (token.portrait_crop?.x ?? .5) * 100,
      y: (token.portrait_crop?.y ?? .5) * 100, zoom: token.portrait_crop?.zoom ?? 1});
    tokenSharing.elements.token.checked = classified(token, "token");
    for (const field of tokenShareFields) {
      tokenSharing.elements[field].checked = field === "portrait" && token.portrait_asset_id
        ? sharesArtwork(token, field, token.portrait_asset_id) : classified(token, field);
    }
    updateTokenShareFields();
  }
  assign(arenaForm, arenaFields(arena));
  element("clear-background").disabled = !arena.background_asset_id;
  const background = element("share-background");
  background.disabled = !arena.background_asset_id;
  background.checked = sharesArtwork(arena, "background", arena.background_asset_id);
  options(element("terrain-list"), terrain, selectedTerrain,
    (item, index) => `Region ${index + 1} · ${item.elevation_ft} ft`);
  element("empty-terrain").hidden = Boolean(region);
  terrainForm.hidden = !region;
  if (region) {
    assign(terrainForm, {...Object.fromEntries(terrainFields.map((name) => [name, region[name]])),
      shape: region.shape ?? "rectangle", color: regionColor(region)});
    terrainForm.elements.custom_color.checked = Boolean(region.color);
    terrainForm.elements.share_region.checked = classified(region, "terrain");
    updateRegionShape();
  }
  board.update(state, selectedToken, selectedTerrain);
  renderPortrait();
}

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
element("token-list").addEventListener("change", (event) => selectToken(event.target.value));
element("terrain-list").addEventListener("change", (event) => selectRegion(event.target.value));

element("add-token").addEventListener("click", () => {
  if (!state) return;
  const occupied = new Set(state.tokens.map(({x, y}) => `${Math.floor(x)},${Math.floor(y)}`));
  const {width_squares: width, height_squares: height} = state.arena;
  let slot = 0;
  while (slot < width * height - 1 && occupied.has(`${slot % width},${Math.floor(slot / width)}`)) slot++;
  const id = crypto.randomUUID();
  const visibility = Object.fromEntries(["token", ...tokenShareFields].map((field) => [field, "player"]));
  const token = {id, name: "New token", x: slot % width + .5, y: Math.floor(slot / width) + .5,
    absolute_z_ft: 0, support: "ground", footprint: {w: 1, h: 1}, visibility};
  change([{type: "add_token", token}], "Token added", state.revision, () => { selectedToken = id; });
});

tokenForm.addEventListener("submit", (event) => {
  event.preventDefault();
  const {name, x, y, z, w, h, support, hp, max, ac} =
    values(tokenForm, ["name", "x", "y", "z", "w", "h", "support", "hp", "max", "ac"]);
  const move = {type: "move_token", token_id: selectedToken,
    position: {x, y, z_ft: z, support: support || null, footprint: {w, h}}};
  const properties = {name, hp: {current: hp, max}, ac};
  change([move, {...tokenProperties(properties), dm_confirmed: true}], "Token saved");
});

tokenSharing.elements.token.addEventListener("change", updateTokenShareFields);
tokenSharing.addEventListener("submit", (event) => {
  event.preventDefault();
  const token = currentToken();
  const visible = tokenSharing.elements.token.checked;
  const visibility = setClassification(token, "token", visible);
  for (const field of tokenShareFields) {
    const input = tokenSharing.elements[field];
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
}

terrainForm.elements.shape.addEventListener("change", updateRegionShape);
terrainForm.elements.color.addEventListener("input", () => { terrainForm.elements.custom_color.checked = true; });
terrainForm.elements.custom_color.addEventListener("change", (event) => {
  if (!event.target.checked) terrainForm.elements.color.value = regionColor({elevation_ft: terrainForm.elements.elevation_ft.valueAsNumber});
});

element("add-terrain").addEventListener("click", () => {
  if (!state) return;
  const id = crypto.randomUUID();
  const terrain = {id, x: 0, y: 0, width: Math.min(2, state.arena.width_squares),
    height: Math.min(2, state.arena.height_squares), elevation_ft: 5, visibility: {terrain: "player"}};
  change([{type: "put_terrain", terrain}], "Terrain region added", state.revision, () => { selectedTerrain = id; });
});
terrainForm.addEventListener("submit", (event) => {
  event.preventDefault();
  const previous = state.terrain.find(({id}) => id === selectedTerrain);
  const terrain = {...previous, ...values(terrainForm, terrainFields)};
  if (terrainForm.elements.shape.value === "circle") {
    terrain.shape = "circle";
    terrain.height = terrain.width;
  } else {
    delete terrain.shape;
  }
  if (terrainForm.elements.custom_color.checked) terrain.color = terrainForm.elements.color.value;
  else delete terrain.color;
  terrain.visibility = setClassification(previous, "terrain", terrainForm.elements.share_region.checked);
  change([{type: "put_terrain", terrain}], "Terrain region saved");
});
element("remove-terrain").addEventListener("click", () =>
  change([{type: "remove_terrain", terrain_id: selectedTerrain}], "Terrain region removed"));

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

for (const kind of ["portrait", "background"]) {
  element(kind + "-file").addEventListener("change", (event) => {
    const file = event.target.files[0];
    event.target.value = "";
    if (!file || !state) return;
    const portrait = kind === "portrait";
    const record = portrait ? currentToken() : state.arena;
    const previousArt = portrait ? record.portrait_asset_id : record.background_asset_id;
    const shared = previousArt ? sharesArtwork(record, kind, previousArt) : record.visibility?.[kind] !== "dm";
    const visibility = setClassification(record, kind, shared);
    const revision = state.revision;
    edit(async () => {
      status("Preparing image…");
      const png = await prepareImage(file);
      const {id, asset} = await request("/api/art?kind=" + kind, png, "image/png");
      const link = portrait ? tokenProperties({portrait_asset_id: id, portrait_crop: null, visibility}, record.id)
        : {type: "set_arena", changes: {background_asset_id: id, visibility}};
      const existingAsset = state.assets[id];
      const operations = [link];
      if (shared) operations.unshift(approveAsset(id, existingAsset ?? asset));
      else if (!existingAsset) operations.unshift({type: "put_asset", asset_id: id, asset});
      await commit(operations, portrait ? "Portrait saved" : "Background saved", revision);
    });
  });
}

for (const action of ["undo", "redo"]) {
  element(action).addEventListener("click", () => edit(async () => {
    const result = await request("/api/" + action,
      {encounter_id: state.encounter_id, expected_revision: state.revision});
    state = result.state;
    render();
    status(action === "undo" ? "Change undone" : "Change redone");
  }));
}
document.addEventListener("keydown", (event) => {
  if (playerDialog.open || bridgeDialog.open || event.defaultPrevented || event.isComposing || !event.ctrlKey ||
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
element("grid").addEventListener("change", (event) => { board.grid = event.target.checked; board.draw(); });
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

const playerImage = element("player-image");
const playerDownload = element("download-player");
const playerStatus = element("player-status");
let previewUrl;
let previewGeneration = 0;

element("open-player").addEventListener("click", async () => {
  if (!state || busy || playerDialog.open) return;
  const generation = ++previewGeneration;
  playerStatus.textContent = "Building player preview…";
  playerDialog.showModal();
  try {
    const view = await request("/api/player-preview",
      {encounter_id: state.encounter_id, expected_revision: state.revision});
    const png = await makePlayerPng(view, board.grid);
    if (generation !== previewGeneration || !playerDialog.open) return;
    previewUrl = URL.createObjectURL(png);
    playerImage.src = previewUrl;
    await playerImage.decode();
    if (generation !== previewGeneration || !playerDialog.open) return;
    playerDownload.href = previewUrl;
    playerImage.hidden = playerDownload.hidden = false;
    playerStatus.textContent = view.tokens.length || view.terrain.length || view.arena.background_asset_id
      ? "" : "Nothing has been marked visible. The preview shows the empty arena.";
  } catch (error) {
    if (generation === previewGeneration && playerDialog.open) playerStatus.textContent = error.message;
  }
});
element("close-player").addEventListener("click", () => playerDialog.close());
playerDialog.addEventListener("close", () => {
  previewGeneration++;
  if (previewUrl) URL.revokeObjectURL(previewUrl);
  previewUrl = undefined;
  playerImage.hidden = playerDownload.hidden = true;
  playerImage.removeAttribute("src");
  playerDownload.removeAttribute("href");
});

const bridgeList = element("bridge-proposals");
const bridgeStatus = element("bridge-status");
const acceptAllBridge = element("accept-all-bridge");
const refreshBridge = element("refresh-bridge");
let displayedProposals = [];

const bridgeFields = {
  name: "Name", x: "X", y: "Y", absolute_z_ft: "Altitude (ft)", support: "Support",
  footprint: "Width × depth", hp: "HP (current / max)", ac: "AC", portrait: "Portrait",
  "visibility.token": "Token visibility", "visibility.name": "Name visibility",
  "visibility.portrait": "Portrait visibility", "visibility.hp": "HP visibility",
  "visibility.ac": "AC visibility", "visibility.altitude": "Altitude visibility",
  player_portrait: "Portrait in player view", active_turn: "Active turn",
};

function bridgeValue(field, value) {
  if (field.startsWith("visibility.")) {
    return value === "player" ? "Player" : value === "dm" ? "DM only" : "Hidden by default";
  }
  if (value === null) return "—";
  if (field === "footprint") return `${value.w} × ${value.h}`;
  if (field === "hp") return `${value.current ?? "—"} / ${value.max ?? "—"}`;
  if (typeof value === "boolean") return value ? "Yes" : "No";
  return String(value);
}

function showBridgePortrait(parent, label, portrait) {
  const figure = document.createElement("figure");
  const caption = document.createElement("figcaption");
  caption.textContent = portrait ? label : `${label} · No portrait`;
  figure.append(caption);
  parent.append(figure);
  if (!portrait) return;

  fetch("/api/bridge-portrait?id=" + encodeURIComponent(portrait.id), {headers: {"X-Battleboard-Key": key}})
    .then((response) => {
      if (!response.ok) throw new Error("Portrait preview unavailable");
      return response.blob();
    })
    .then(createImageBitmap)
    .then((image) => {
      const canvas = document.createElement("canvas");
      canvas.width = canvas.height = 128;
      canvas.setAttribute("aria-label", label + " portrait");
      try {
        drawPortrait(canvas.getContext("2d"), image, portrait.crop, 0, 0, canvas.width, canvas.height);
        figure.prepend(canvas);
      } finally {
        image.close();
      }
    })
    .catch(() => { caption.textContent += " · Preview unavailable"; });
}

function renderBridgeChange(change) {
  const section = document.createElement("div");
  section.className = "bridge-change";
  const name = document.createElement("strong");
  const verb = {create: "Create", delete: "Delete", update: "Edit"}[change.action];
  name.textContent = `${verb} ${change.token_name}`;
  name.title = change.token_id;
  if (state.tokens.some((token) => token.id !== change.token_id && token.name === change.token_name)) {
    name.textContent += ` (${change.token_id})`;
  }
  const details = document.createElement("ul");
  for (const [field, label] of Object.entries(bridgeFields)) {
    const values = change.fields[field];
    if (!values || field === "portrait" || (field === "name" && change.action !== "update")) continue;
    const before = bridgeValue(field, values.before);
    const after = bridgeValue(field, values.after);
    const item = document.createElement("li");
    const value = change.action === "create" ? after : change.action === "delete" ? before : `${before} → ${after}`;
    item.textContent = `${label} · ${value}`;
    details.append(item);
  }
  section.append(name, details);
  if (change.fields.portrait) {
    const portraits = document.createElement("div");
    portraits.className = "bridge-portraits";
    if (change.action !== "create") showBridgePortrait(portraits, "Before", change.fields.portrait.before);
    if (change.action !== "delete") showBridgePortrait(portraits, "After", change.fields.portrait.after);
    section.append(portraits);
  }
  return section;
}

function setBridgeControls() {
  refreshBridge.disabled = busy;
  acceptAllBridge.disabled = busy || displayedProposals.length === 0;
  for (const button of bridgeList.querySelectorAll("button")) button.disabled = busy;
}

async function loadBridgeProposals() {
  const {proposals} = await request("/api/bridge-review");
  displayedProposals = proposals;
  bridgeList.replaceChildren();
  if (!proposals.length) {
    const empty = document.createElement("p");
    empty.textContent = "No proposals awaiting review.";
    bridgeList.append(empty);
  }
  for (const proposal of proposals) {
    const card = document.createElement("section");
    card.className = "bridge-proposal";
    card.append(...proposal.changes.map(renderBridgeChange));
    const actions = document.createElement("div");
    actions.className = "row";
    for (const [decision, label] of [["approve", "Approve proposal"], ["reject", "Reject proposal"]]) {
      const button = document.createElement("button");
      button.textContent = label;
      if (decision === "approve") button.className = "primary";
      button.addEventListener("click", () => reviewBridge("/api/bridge-review", {
        request_id: proposal.request_id, decision,
      }));
      actions.append(button);
    }
    card.append(actions);
    bridgeList.append(card);
  }
  setBridgeControls();
}

async function withBridgeControls(action) {
  if (busy) return;
  busy = true;
  setBridgeControls();
  try {
    await action();
  } catch (error) {
    bridgeStatus.textContent = error.message;
  } finally {
    busy = false;
    setBridgeControls();
  }
}

function refreshBridgeProposals() {
  return withBridgeControls(async () => {
    bridgeStatus.textContent = "";
    await loadBridgeProposals();
  });
}

function reviewBridge(path, body) {
  return withBridgeControls(async () => {
    try {
      const result = await request(path, body);
      state = result.state;
      render();
      const outcomes = {applied: "Proposal applied.", rejected: "Proposal rejected.",
        stale: "The board changed. Ask for a fresh proposal.", expired: "This proposal expired. Ask for a fresh one."};
      bridgeStatus.textContent = result.proposals
        ? `Applied ${result.proposals.length} proposal${result.proposals.length === 1 ? "" : "s"}.`
        : outcomes[result.proposal.status];
    } catch (error) {
      await loadBridgeProposals();
      throw error;
    }
    await loadBridgeProposals();
  });
}

element("open-bridge").addEventListener("click", () => {
  if (busy || bridgeDialog.open) return;
  displayedProposals = [];
  bridgeList.replaceChildren();
  bridgeDialog.showModal();
  refreshBridgeProposals();
});
refreshBridge.addEventListener("click", refreshBridgeProposals);
acceptAllBridge.addEventListener("click", () => reviewBridge("/api/bridge-review-all", {
  request_ids: displayedProposals.map((proposal) => proposal.request_id),
}));
element("close-bridge").addEventListener("click", () => bridgeDialog.close());

try {
  const bootstrap = await request("/api/state");
  ({state, key} = bootstrap);
  element("open-bridge").hidden = !bootstrap.bridge_enabled;
  render();
  status("Encounter ready");
} catch (error) {
  status(error.message, true);
}
