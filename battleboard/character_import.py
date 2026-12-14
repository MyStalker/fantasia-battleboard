"""Reviewed current-canon character snapshot to independent encounter token.

Never read/write the source file, infer a stat or convert historical wounds/SPD.
"""
from copy import deepcopy

from . import schema
from .rulesets.resources import blank_pool, blank_resources, validate_pair, validate_stats

OP = "import_mystaria_character"
FORMAT = "mystaria-battleboard-character-v1"


def validate_reference(ref, path):
    schema.fields(ref, path, {"character_id", "source", "revision"})
    schema.identifier(ref["character_id"], f"{path}.character_id")
    schema.text(ref["source"], f"{path}.source", 500)
    schema.text(ref["revision"], f"{path}.revision", 160)


def pair(raw, path):
    schema.fields(raw, path, set(), {"current", "max"})
    return {"current": raw.get("current"), "max": raw.get("max")}


def pool(raw, path):
    return {**blank_pool(), **pair(raw, path)}


def apply(state, operation, path):
    from .operations import apply_operation
    schema.require_capability(state, "reviewed_character_import")
    schema.fields(operation, path, {"type", "token_id", "snapshot", "placement", "dm_confirmed"})
    if operation["dm_confirmed"] is not True:
        raise schema.ValidationError("Review the character snapshot before importing")
    raw, place = operation["snapshot"], operation["placement"]
    schema.fields(raw, "character snapshot", {"format", "ruleset", "character_ref", "name"},
                  {"stats", "health", "personal_mana", "shimmer", "qualifying_hero", "reserves"})
    if raw["format"] != FORMAT or raw["ruleset"] != state["ruleset"]:
        raise schema.ValidationError("Import requires a reviewed snapshot for this exact current Mystaria ruleset; no legacy conversion")
    ref = raw["character_ref"]
    validate_reference(ref, "character reference")
    if any((t.get("mystaria_character_ref", {}).get("source"), t.get("mystaria_character_ref", {}).get("character_id"))
           == (ref["source"], ref["character_id"]) for t in state["tokens"]):
        raise schema.ValidationError("This character source already has a token here; reconcile it manually rather than overwrite")
    schema.fields(place, "placement", {"x", "y", "z_ft", "player_character"},
                  {"footprint", "height_ft", "support", "portrait_asset_id"})
    if type(place["player_character"]) is not bool:
        raise schema.ValidationError("Explicitly classify whether this token is a player character")
    if place["player_character"] and any(t.get("player_character") for t in state["tokens"]):
        raise schema.ValidationError("This encounter already has a player character; reconcile PC identity manually")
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
    token = {"id":operation["token_id"], "name":raw["name"], "kind":"character",
             "x":place["x"], "y":place["y"], "absolute_z_ft":place["z_ft"],
             "footprint":place.get("footprint", {"w":1,"h":1}),
             "player_character":place["player_character"], "visibility":{"token":"dm"},
             "mystaria_character_ref":deepcopy(ref), "mystaria_stats":deepcopy(stats),
             "hp":pair(raw.get("health", {}), "Health"), "mystaria_resources":resources}
    for field in ("height_ft", "support", "portrait_asset_id"):
        if field in place:
            token[field] = place[field]
    validate_pair(token["hp"], "Health", whole=True)
    # Existing add_token validation handles the full schema and art reference.
    schema.validate_token(token, path, state["arena"], state["assets"])
    schema.validate_ruleset_token(token, path, schema.ruleset_for(state))
    apply_operation(state, {"type":"add_token", "token":token}, path)
