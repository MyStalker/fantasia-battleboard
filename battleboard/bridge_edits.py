"""Compile restricted bridge token edits into ordinary encounter operations."""

from copy import deepcopy

from . import schema
from .operations import apply_operation, require_record
from .player_view import is_public
from .rulesets import LEGACY_RULESET


VISIBILITY_FIELDS = ("token", "name", "portrait", "hp", "ac", "altitude")
POSITION_FIELDS = {"x", "y", "absolute_z_ft", "support", "footprint"}
EDIT_FIELDS = POSITION_FIELDS | {"name", "kind", "hide_name", "out_of_combat", "hp", "ac", "visibility",
                                 "portrait_asset_id", "portrait_crop"}
STAT_FIELDS = {"hp", "ac", "absolute_z_ft", "support"}
STAT_VISIBILITY = {"hp", "ac", "altitude"}
HIDDEN_REVIEW_FIELDS = STAT_FIELDS | {f"visibility.{field}" for field in STAT_VISIBILITY}
MAX_EDITS = 24


def token_view(state, token):
    portrait_id = token.get("portrait_asset_id")
    kind = token.get("kind", "character")
    legacy = schema.ruleset_for(state).ID == LEGACY_RULESET
    stat_fields = STAT_FIELDS if legacy else (STAT_FIELDS - {"ac"}) | {"height_ft", "mystaria_resources", "mystaria_stats"}
    visibility_fields = VISIBILITY_FIELDS if legacy else tuple(field for field in VISIBILITY_FIELDS if field != "ac")
    return {
        **{field: token[field] for field in ("id", "name", "x", "y", "footprint")},
        "kind": kind,
        "out_of_combat": token.get("out_of_combat", False),
        **({field: token.get(field) for field in stat_fields} if kind == "character" else {}),
        **({"hide_name": token.get("hide_name", False)} if kind == "object" else {}),
        "portrait_asset_id": portrait_id,
        "portrait_crop": token.get("portrait_crop"),
        "visibility": {field: token.get("visibility", {}).get(field) for field in visibility_fields
                       if kind == "character" or field not in STAT_VISIBILITY},
        "player_portrait": bool(portrait_id and is_public(token, "token") and is_public(token, "portrait")
                                and is_public(state["assets"].get(portrait_id, {}), "asset")),
    }


def review_fields(state, token):
    view = token_view(state, token)
    view.pop("id")
    visibility = view.pop("visibility")
    portrait_id = view.pop("portrait_asset_id")
    crop = view.pop("portrait_crop")
    if not portrait_id:
        view.pop("player_portrait")
    return {
        **view,
        **{f"visibility.{field}": value for field, value in visibility.items()},
        "portrait": {"id": portrait_id, "crop": crop} if portrait_id else None,
        "active_turn": True if state["combat"]["turn_token_id"] == token["id"] else None,
    }


def review_changes(before, after):
    old = {token["id"]: token for token in before["tokens"]}
    new = {token["id"]: token for token in after["tokens"]}
    changes = []
    for token_id in old.keys() | new.keys():
        previous, current = old.get(token_id), new.get(token_id)
        previous_fields = review_fields(before, previous) if previous else {}
        current_fields = review_fields(after, current) if current else {}
        if "object" in (previous_fields.get("kind"), current_fields.get("kind")):
            for field in HIDDEN_REVIEW_FIELDS:
                previous_fields.pop(field, None)
                current_fields.pop(field, None)
        fields = {
            field: {"before": previous_fields.get(field), "after": current_fields.get(field)}
            for field in previous_fields.keys() | current_fields.keys()
            if previous_fields.get(field) != current_fields.get(field)
        }
        if fields:
            changes.append({
                "token_id": token_id, "token_name": (previous or current)["name"],
                "action": "create" if previous is None else "delete" if current is None else "update",
                "fields": fields,
            })
    return sorted(changes, key=lambda change: change["token_id"])


def apply_token_fields(token, changes, state, staged, path):
    changes = dict(changes)
    visibility = changes.pop("visibility", {})
    schema.visibility({"visibility": visibility}, path, VISIBILITY_FIELDS)
    object_token = changes.get("kind", token.get("kind")) == "object"
    if "hide_name" in changes and not object_token:
        raise schema.ValidationError(f"{path}.hide_name: only object tokens can hide their names on maps")
    if object_token and (
        STAT_FIELDS & changes.keys() or STAT_VISIBILITY & visibility.keys()
    ):
        raise schema.ValidationError(f"{path}: object tokens do not use combat stats, altitude, or support")
    old_id = token.get("portrait_asset_id")
    new_id = changes.get("portrait_asset_id", old_id)
    if new_id is not None:
        schema.identifier(new_id, f"{path}.portrait_asset_id")
    old_asset = state["assets"].get(old_id, {})
    if new_id != old_id:
        shared = (is_public(token, "portrait") and is_public(old_asset, "asset") if old_id
                  else token.get("visibility", {}).get("portrait") != "dm")
        visibility = {"portrait": "player" if shared else "dm", **visibility}
        changes.setdefault("portrait_crop", None)
    token.update(changes)
    if visibility:
        token["visibility"] = {**token.get("visibility", {}), **visibility}
    if new_id is None:
        if token.get("portrait_crop") is not None:
            raise schema.ValidationError(f"{path}.portrait_crop: choose a portrait first")
        return None

    asset = state["assets"].get(new_id) or staged.get(new_id)
    if asset is None or asset["kind"] != "portrait":
        raise schema.ValidationError(f"{path}.portrait_asset_id: unknown portrait {new_id!r}")
    if visibility.get("portrait") == "player":
        asset = {**asset, "visibility": {**asset.get("visibility", {}), "asset": "player"}}
    if state["assets"].get(new_id) != asset:
        return {"type": "put_asset", "asset_id": new_id, "asset": asset}
    return None


def compile_edits(state, edits, staged):
    """Validate proposed edits and build the matching engine operations and DM diff."""
    entries = schema.items(edits, "operations", MAX_EDITS)
    if not edits:
        raise schema.ValidationError("operations: expected at least one token edit")
    candidate = deepcopy(state)
    legacy = schema.ruleset_for(state).ID == LEGACY_RULESET
    commands = []

    def emit(operation):
        apply_operation(candidate, deepcopy(operation), path)
        commands.append(operation)

    for index, edit in entries:
        path = f"operations[{index}]"
        kind = edit.get("type") if isinstance(edit, dict) else None
        if kind == "add_token":
            schema.fields(edit, path, {"type", "token"})
            fields = edit["token"]
            required = {"id", "name", "x", "y"}
            schema.fields(fields, f"{path}.token", required, EDIT_FIELDS)
            token = {
                **{field: fields[field] for field in required},
                "absolute_z_ft": 0, "support": "ground", "footprint": {"w": 1, "h": 1},
                "visibility": dict.fromkeys((field for field in VISIBILITY_FIELDS if legacy or field != "ac"), "player"),
            }
            changes = {field: value for field, value in fields.items() if field not in required}
            asset = apply_token_fields(token, changes, candidate, staged, path)
            if asset:
                emit(asset)
            emit({"type": "add_token", "token": token})
        elif kind == "remove_token":
            schema.fields(edit, path, {"type", "token_id"})
            token_id = edit["token_id"]
            if candidate["combat"]["turn_token_id"] == token_id:
                emit({"type": "set_combat", "combat": {**candidate["combat"], "turn_token_id": None},
                      "dm_confirmed": True})
            emit(edit)
        elif kind == "update_token":
            schema.fields(edit, path, {"type", "token_id", "changes"})
            old = require_record(candidate["tokens"], edit["token_id"], "token", f"{path}.token_id")
            token = deepcopy(old)
            changes = edit["changes"]
            schema.fields(changes, f"{path}.changes", set(), EDIT_FIELDS | {"hp_delta"})
            changes = dict(changes)
            if "hp_delta" in changes:
                if not legacy:
                    raise schema.ValidationError("Mystaria: record a DM-adjudicated final Health value; damage routing is not implemented")
                delta = changes.pop("hp_delta")
                schema.integer(delta, f"{path}.hp_delta", -2_000_000, 2_000_000)
                hp = token.get("hp")
                if "hp" in changes or hp is None or hp["current"] is None:
                    raise schema.ValidationError(f"{path}.hp_delta: requires current HP and no explicit HP values")
                changes["hp"] = {"current": hp["current"] + delta}
            for field, defaults in (("hp", {"current": None, "max": None}), ("footprint", {})):
                if field in changes:
                    schema.fields(changes[field], f"{path}.{field}", set(), (token.get(field) or defaults).keys())
                    changes[field] = {**(token.get(field) or defaults), **changes[field]}
            asset = apply_token_fields(token, changes, candidate, staged, path)
            if asset:
                emit(asset)
            schema.validate_token(token, f"{path}.changes", candidate["arena"], candidate["assets"])
            if any(old.get(field) != token.get(field) for field in POSITION_FIELDS):
                position = {"x": token["x"], "y": token["y"], "z_ft": token["absolute_z_ft"]}
                position.update({field: token[field] for field in ("footprint", "support")
                                 if old.get(field) != token.get(field)})
                emit({"type": "move_token", "token_id": token["id"], "position": position})
            properties = {field: value for field, value in token.items()
                          if field in (EDIT_FIELDS - POSITION_FIELDS) and old.get(field) != value}
            if old.get("portrait_asset_id") != token.get("portrait_asset_id"):
                properties.update(portrait_asset_id=token.get("portrait_asset_id"),
                                  portrait_crop=token.get("portrait_crop"), visibility=token["visibility"])
            if properties:
                emit({"type": "set_token_properties", "token_id": token["id"],
                      "properties": properties, "dm_confirmed": True})
        else:
            raise schema.ValidationError(f"{path}.type: expected add_token, update_token, or remove_token")

    schema.validate_state(candidate)
    diff = review_changes(state, candidate)
    if not diff:
        raise schema.ValidationError("The edit has no visible token changes")
    return candidate, commands, diff
