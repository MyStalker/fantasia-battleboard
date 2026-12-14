"""Build the allowlisted, self-contained snapshot for player rendering."""

from base64 import b64encode

from .rulesets.resources import public_resources
from .rulesets.statuses import player_badges
from .schema import ValidationError
from .initiative import initiative_order


MAX_SHARED_ART = 32 * 1024 * 1024


def is_public(record, field):
    visibility = record.get("visibility")
    return isinstance(visibility, dict) and visibility.get(field) == "player"


def player_view(state, load_art, *, side=False, hp_mode=None):
    arena = state["arena"]
    view = {
        "arena": {field: arena[field] for field in ("width_squares", "height_squares", "feet_per_square")},
        "terrain": [],
        "tokens": [],
        "assets": {},
    }
    aliases = {}
    hp_changes = {
        "turn": state.get("turn_hp", {}),
        "round": state.get("completed_cycle_hp", {}),
    }.get(hp_mode, state.get("trail_hp", state.get("turn_hp", {})))
    total_bytes = 0

    def approved_art(asset_id, kind):
        nonlocal total_bytes
        asset = state["assets"].get(asset_id)
        if not asset or asset.get("kind") != kind or not is_public(asset, "asset"):
            return None
        if asset_id not in aliases:
            try:
                raw = load_art(asset["filename"])
            except (OSError, ValidationError) as error:
                raise ValidationError("Could not load approved artwork for the player preview") from error
            total_bytes += len(raw)
            if total_bytes > MAX_SHARED_ART:
                raise ValidationError("Approved artwork exceeds 32 MB. Reveal fewer images for this export.")
            alias = f"art-{len(aliases) + 1}"
            aliases[asset_id] = alias
            view["assets"][alias] = b64encode(raw).decode("ascii")
        return aliases[asset_id]

    if is_public(arena, "background"):
        background = approved_art(arena.get("background_asset_id"), "background")
        if background:
            view["arena"]["background_asset_id"] = background
    if side and arena.get("side_map") and is_public(arena, "side_map"):
        side_map = arena["side_map"]
        art = approved_art(side_map["asset_id"], "side-map")
        if art:
            view["arena"]["side_map"] = {"asset_id": art, "bottom_ft": side_map["bottom_ft"],
                                         "top_ft": side_map["top_ft"]}

    for region in state["terrain"]:
        if is_public(region, "terrain"):
            public_region = {field: region[field] for field in
                             ("x", "y", "width", "height", "elevation_ft", "shape", "color", "tactical") if field in region}
            if "mystaria_medium" in region:
                public_region["mystaria_medium"]={"phase":region["mystaria_medium"]["phase"]}
            view["terrain"].append(public_region)
            if side and "height_ft" in region:
                public_region["height_ft"] = region["height_ft"]

    if "mystaria_zones" in state:
        view["mystaria_zones"] = [{field:z[field] for field in
                                  ("x","y","width","height","elevation_ft","height_ft","shape","color") if field in z}
                                 for z in state["mystaria_zones"] if is_public(z,"terrain")]

    public_tokens = {}
    for token in state["tokens"]:
        if not is_public(token, "token"):
            continue
        public_token = {
            "x": token["x"], "y": token["y"],
            "footprint": {axis: token["footprint"][axis] for axis in ("w", "h")},
        }
        if token.get("out_of_combat"):
            public_token["out_of_combat"] = True
        object_token = token.get("kind") == "object"
        hide_name = object_token and token.get("hide_name", False)
        if not hide_name and is_public(token, "name"):
            public_token["name"] = token["name"]
        if object_token:
            public_token["kind"] = "object"
            if hide_name:
                public_token["hide_name"] = True
        else:
            if is_public(token, "conditions"):
                elapsed = state["combat"].get("elapsed_rounds", 0)
                conditions = []
                for condition in token.get("conditions", []):
                    record = {"name": condition} if isinstance(condition, str) else condition
                    expires = record.get("expires_at_round")
                    if expires is not None and expires <= elapsed:
                        continue
                    badge = {"name": record["name"]}
                    if "icon" in record:
                        badge["icon"] = record["icon"]
                    if expires is not None and record.get("show_countdown", True):
                        badge["count"] = expires - elapsed
                    conditions.append(badge)
                conditions.extend(player_badges(token))
                if conditions:
                    public_token["conditions"] = conditions
            if "ac" in token and is_public(token, "ac"):
                public_token["ac"] = token["ac"]
            if token.get("hp") is not None and is_public(token, "hp"):
                public_token["hp"] = {field: token["hp"][field] for field in ("current", "max")}
                if token["id"] in hp_changes:
                    public_token["hp_change"] = {field: hp_changes[token["id"]][field]
                                                 for field in ("lost", "gained", "end_hp")
                                                 if field in hp_changes[token["id"]]}
            if state.get("ruleset", {}).get("id") == "mystaria":
                public_token["mystaria_resources"] = public_resources(token) or {"health_bar": True, "reserves": []}
            if is_public(token, "altitude"):
                public_token["absolute_z_ft"] = token["absolute_z_ft"]
                public_token["support"] = token.get("support")
                if side and "height_ft" in token:
                    public_token["height_ft"] = token["height_ft"]
        if is_public(token, "portrait"):
            portrait = approved_art(token.get("portrait_asset_id"), "portrait")
            if portrait:
                public_token["portrait_asset_id"] = portrait
                if token.get("portrait_crop") is not None:
                    public_token["portrait_crop"] = {field: token["portrait_crop"][field] for field in ("x", "y", "zoom")}
        view["tokens"].append(public_token)
        public_tokens[token["id"]] = public_token

    round_number = state["combat"]["round"]
    active = state["combat"]["turn_token_id"]
    order = initiative_order(state)
    if active is not None and not any(token["id"] == active for token in order):
        token = next((token for token in state["tokens"] if token["id"] == active and
                      token.get("kind") != "object"), None)
        if token is not None:
            order.insert(0, token)
    index = next((index for index, token in enumerate(order) if token["id"] == active), 0)
    entries = []
    for token in order[index:] + order[:index]:
        public_token = public_tokens.get(token["id"])
        if public_token is not None:
            entry = {
                "name": token["name"] if is_public(token, "name") else "Unnamed token",
                "initiative": token.get("initiative") if is_public(token, "initiative") else None,
                "active": token["id"] == active,
            }
            for field in ("portrait_asset_id", "portrait_crop"):
                if field in public_token:
                    entry[field] = public_token[field]
            entries.append(entry)
    if entries or round_number is not None:
        view["initiative"] = {"round": round_number, "entries": entries,
                              "hidden_turn": active is not None and not any(row["active"] for row in entries)}
    tokens = {token["id"]: token for token in state["tokens"]}
    moves = []
    for move in state.get("movement", []):
        token = tokens.get(move["token_id"])
        if not move["public"] or move["token_id"] not in public_tokens or token.get("kind") == "object":
            continue
        extra = move["public_difficult_extra_ft"]
        vertical = move["vertical_ft"] if is_public(token, "altitude") else 0
        moves.append({
            "name": public_tokens[move["token_id"]].get("name", "Unnamed token"),
            "from": {axis: move["from"][axis] for axis in ("x", "y")},
            "to": {axis: move["to"][axis] for axis in ("x", "y")},
            "movement_ft": round(move["horizontal_ft"] + extra + vertical, 6),
            "difficult_extra_ft": extra,
        })
        if side and is_public(token, "altitude"):
            for endpoint in ("from", "to"):
                moves[-1][endpoint]["absolute_z_ft"] = move[endpoint]["absolute_z_ft"]
    if moves:
        view["movement"] = moves
    effects = []
    for effect in state.get("effects", []):
        if (is_public(effect, "effect") and
                effect.get("expires_at_round", float("inf")) > state["combat"].get("elapsed_rounds", 0)):
            effects.append({field: effect[field] for field in
                            ("x", "y", "radius_ft", "shape", "direction_deg", "center_z_ft") if field in effect})
    if effects:
        view["effects"] = effects
    return view
