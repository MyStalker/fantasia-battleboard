"""Reviewed current-canon character profiles and explicit reconciliation.

Never read/write the sheet, infer a statistic, refill a pool or convert
historical wounds/SPD.
"""
from copy import deepcopy
import hashlib
import json

from . import schema
from .rulesets.resources import (blank_pool, blank_resources, validate_pair, validate_stats,
                                 validate_resources, STAT_FIELDS, NOTE_FIELDS)

OP = "import_mystaria_character"
RECONCILE = "reconcile_mystaria_character"
FORMAT = "mystaria-battleboard-character-v1"
CAPACITIES = ("health", "shimmer", "personal_mana")
MAX_FIELDS = 80


def validate_selection(fields):
    selected = list(schema.items(fields, "selected source fields", MAX_FIELDS))
    if not selected:
        raise schema.ValidationError("Select at least one explicitly supplied field")
    seen = set()
    for _, field in selected:
        if not isinstance(field, str) or len(field) > 155:
            raise schema.ValidationError("Invalid reconciliation field")
        if field in seen:
            raise schema.ValidationError("Do not select a field twice")
        seen.add(field)
        if field in ("name", *(f"stats.{key}" for key in ("level", *STAT_FIELDS, *NOTE_FIELDS)),
                     *(f"max.{key}" for key in CAPACITIES)):
            continue
        if field.startswith("reserve."):
            parts = field[len("reserve."):].rsplit(".", 1)
            if len(parts) == 2 and parts[1] in ("max", "label"):
                schema.identifier(parts[0], "reserve ID")
                continue
        raise schema.ValidationError(f"Field {field!r} is not eligible for reconciliation")


def validate_reference(ref, path, *, stored=False):
    schema.fields(ref, path, {"character_id", "source", "revision"}, {"latest_review"} if stored else set())
    schema.identifier(ref["character_id"], f"{path}.character_id")
    schema.text(ref["source"], f"{path}.source", 500)
    schema.text(ref["revision"], f"{path}.revision", 160)
    if "latest_review" in ref:
        from .storage import validate_bridge_digest
        review = ref["latest_review"]
        schema.fields(review, f"{path}.latest_review", {"revision", "selected_fields", "snapshot_digest"})
        schema.text(review["revision"], "last reviewed revision", 160)
        validate_selection(review["selected_fields"])
        validate_bridge_digest(review["snapshot_digest"], "reviewed snapshot digest")


def pair(raw, path):
    schema.fields(raw, path, set(), {"current", "max"})
    return {"current": raw.get("current"), "max": raw.get("max")}


def pool(raw, path):
    return {**blank_pool(), **pair(raw, path)}


def profile(state, raw):
    """Validate the entire incoming snapshot even if only a subset is selected."""
    schema.fields(raw, "character snapshot", {"format", "ruleset", "character_ref", "name"},
                  {"stats", "health", "personal_mana", "shimmer", "qualifying_hero", "reserves"})
    if raw["format"] != FORMAT or raw["ruleset"] != state["ruleset"]:
        raise schema.ValidationError("Import/reconciliation requires a reviewed snapshot for this exact current Mystaria ruleset; no legacy conversion")
    validate_reference(raw["character_ref"], "character reference")
    schema.text(raw["name"], "reviewed character name", 160)
    stats = raw.get("stats", {})
    validate_stats(stats, "reviewed statistics")
    resources = blank_resources()
    resources["qualifying_hero"] = raw.get("qualifying_hero")
    resources["personal_mana"] = pool(raw.get("personal_mana", {}), "personal mana")
    shimmer = raw.get("shimmer", {})
    schema.fields(shimmer, "Shimmer", set(), {"current", "max", "state"})
    resources["shimmer"] = {**blank_pool(), "current":shimmer.get("current"), "max":shimmer.get("max"), "state":shimmer.get("state")}
    for _, reserve in schema.items(raw.get("reserves", []), "equipment and other reserves", 24):
        schema.fields(reserve, "reserve", {"id", "kind", "label"}, {"current", "max"})
        resources["reserves"].append({**blank_pool(), "id":reserve["id"], "kind":reserve["kind"],
                                      "label":reserve["label"], "current":reserve.get("current"), "max":reserve.get("max")})
    hp = pair(raw.get("health", {}), "Health")
    validate_pair(hp, "Health", whole=True)
    validate_resources(resources, hp, "reviewed resources")
    return {"name":raw["name"], "mystaria_character_ref":deepcopy(raw["character_ref"]),
            "mystaria_stats":deepcopy(stats), "hp":hp, "mystaria_resources":resources}


def apply(state, operation, path):
    from .operations import apply_operation
    schema.require_capability(state, "reviewed_character_import")
    schema.fields(operation, path, {"type", "token_id", "snapshot", "placement", "dm_confirmed"})
    if operation["dm_confirmed"] is not True:
        raise schema.ValidationError("Review the character snapshot before importing")
    raw, place = operation["snapshot"], operation["placement"]
    reviewed = profile(state, raw)
    ref = reviewed["mystaria_character_ref"]
    if any((t.get("mystaria_character_ref", {}).get("source"), t.get("mystaria_character_ref", {}).get("character_id"))
           == (ref["source"], ref["character_id"]) for t in state["tokens"]):
        raise schema.ValidationError("This character source already has a token here; reconcile the exact token rather than overwrite")
    schema.fields(place, "placement", {"x", "y", "z_ft", "player_character"},
                  {"footprint", "height_ft", "support", "portrait_asset_id"})
    if type(place["player_character"]) is not bool:
        raise schema.ValidationError("Explicitly classify whether this token is a player character")
    if place["player_character"] and any(t.get("player_character") for t in state["tokens"]):
        raise schema.ValidationError("This encounter already has a player character; reconcile PC identity manually")
    token = {"id":operation["token_id"], "kind":"character",
             "x":place["x"], "y":place["y"], "absolute_z_ft":place["z_ft"],
             "footprint":place.get("footprint", {"w":1,"h":1}),
             "player_character":place["player_character"], "visibility":{"token":"dm"}, **reviewed}
    for field in ("height_ft", "support", "portrait_asset_id"):
        if field in place:
            token[field] = place[field]
    schema.validate_token(token, path, state["arena"], state["assets"])
    schema.validate_ruleset_token(token, path, schema.ruleset_for(state))
    apply_operation(state, {"type":"add_token", "token":token}, path)


def supplied(snapshot, key, field):
    value = snapshot.get(key, {})
    if field not in value:
        raise schema.ValidationError(f"Selected {key}.{field} was omitted from the reviewed snapshot")
    return value[field]


def reconcile(state, operation, path):
    from .operations import require_record
    schema.require_capability(state, "reviewed_character_import")
    schema.fields(operation, path, {"type", "token_id", "snapshot", "selected_fields", "dm_confirmed"})
    if operation["dm_confirmed"] is not True:
        raise schema.ValidationError("Explicitly review the selected source fields")
    raw = operation["snapshot"]
    reviewed = profile(state, raw)
    incoming_ref = reviewed["mystaria_character_ref"]
    token = require_record(state["tokens"], operation["token_id"], "token", f"{path}.token_id")
    ref = token.get("mystaria_character_ref")
    if token.get("kind") == "object" or not ref or any(ref[k] != incoming_ref[k] for k in ("source", "character_id")):
        raise schema.ValidationError("Reconciliation requires the exact imported character and source identity")
    fields = operation["selected_fields"]
    validate_selection(fields)
    candidate = deepcopy(token)
    live_resources = candidate.get("mystaria_resources")
    live_reserves = {p["id"]:p for p in (live_resources or {}).get("reserves", [])}
    incoming_reserves = {p["id"]:p for p in raw.get("reserves", [])}
    for field in fields:
        if field == "name":
            candidate["name"] = raw["name"]
        elif field.startswith("stats."):
            key = field[len("stats."):]
            candidate.setdefault("mystaria_stats", {})[key] = supplied(raw, "stats", key)
        elif field.startswith("max."):
            key = field[len("max."):]
            live = candidate.get("hp") if key == "health" else (live_resources or {}).get(key)
            if live is None:
                raise schema.ValidationError("Selected live resource is unavailable; reconcile it manually")
            live["max"] = supplied(raw, key, "max")
        else:
            reserve_id, key = field[len("reserve."):].rsplit(".", 1)
            live = live_reserves.get(reserve_id)
            incoming = incoming_reserves.get(reserve_id)
            if live is None or incoming is None or live["kind"] != incoming["kind"]:
                raise schema.ValidationError("Only an existing matching reserve ID and kind can be reconciled; manage new or removed reserves manually")
            if key not in incoming:
                raise schema.ValidationError(f"Selected reserve {key} was omitted from the reviewed snapshot")
            live[key] = incoming[key]
    # No automatic maximum/current clamping, guard changes, HP trail updates,
    # reclassification, initiative/action reallocations, or resource refills.
    if candidate == token:
        raise schema.ValidationError("Selected fields do not change the encounter token")
    if candidate.get("hp") is not None:
        validate_pair(candidate["hp"], "reconciled Health", whole=True)
    schema.validate_token(candidate, path, state["arena"], state["assets"])
    schema.validate_ruleset_token(candidate, path, schema.ruleset_for(state))
    candidate["mystaria_character_ref"]["latest_review"] = {
        "revision":incoming_ref["revision"],
        "selected_fields":sorted(fields),
        "snapshot_digest":hashlib.sha256(json.dumps(raw, ensure_ascii=False, sort_keys=True,
                                          separators=(",", ":"), allow_nan=False).encode()).hexdigest()}
    schema.validate_ruleset_token(candidate, path, schema.ruleset_for(state))
    token.clear()
    token.update(candidate)
