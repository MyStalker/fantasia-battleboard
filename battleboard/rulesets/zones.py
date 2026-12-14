"""DM-configured temporary battlefield volumes, separate from terrain."""
from .. import schema

OP_TYPES = frozenset({"put_mystaria_zone", "remove_mystaria_zone"})
EXTRA = {"name", "source_token_id", "expires_at_elapsed_round"}


def validate_zone(zone, path, arena, rule):
    if not isinstance(zone,dict) or "name" not in zone or "paint_layer" in zone or "mystaria_medium" in zone:
        raise schema.ValidationError(f"{path}: provide a named zone")
    schema.text(zone["name"], f"{path}.name")
    if zone.get("source_token_id") is not None:
        schema.identifier(zone["source_token_id"], f"{path}.source_token_id")
    if zone.get("expires_at_elapsed_round") is not None:
        schema.integer(zone["expires_at_elapsed_round"], f"{path}.expires_at_elapsed_round", 1, schema.MAX_REVISION)
    schema.validate_terrain({key:value for key,value in zone.items() if key not in EXTRA}, path, arena, rule)


def validate(state):
    rule = schema.require_capability(state, "battlefield_zones")
    ids = set()
    for i, zone in schema.items(state["mystaria_zones"], "Mystaria zones", 1000):
        validate_zone(zone, f"Mystaria zones[{i}]", state["arena"], rule)
        if zone["id"] in ids:
            raise schema.ValidationError("Duplicate temporary zone ID")
        ids.add(zone["id"])


def apply(state, operation, path):
    from ..operations import find_record, require_record
    rule = schema.require_capability(state, "battlefield_zones")
    if operation.get("dm_confirmed") is not True:
        raise schema.ValidationError("Explicit DM confirmation required for temporary zones")
    zones = state.setdefault("mystaria_zones", [])
    if operation["type"] == "put_mystaria_zone":
        schema.fields(operation,path,{"type","zone","dm_confirmed"})
        zone = operation["zone"]
        validate_zone(zone, path, state["arena"], rule)
        deadline = zone.get("expires_at_elapsed_round")
        if deadline is not None and deadline <= state["combat"].get("elapsed_rounds",0):
            raise schema.ValidationError("Zone expiry must be after the current elapsed round")
        existing = find_record(zones, zone["id"])
        if existing is None:
            zones.append(zone)
        else:
            zones[zones.index(existing)] = zone
    else:
        schema.fields(operation,path,{"type","zone_id","dm_confirmed"})
        zones.remove(require_record(zones,operation["zone_id"],"temporary zone",path))


def expire_configured(state, previous_elapsed):
    """Only remove a zone at an explicitly DM-entered elapsed-round deadline."""
    elapsed = state["combat"].get("elapsed_rounds", 0)
    if elapsed <= previous_elapsed or "mystaria_zones" not in state:
        return
    state["mystaria_zones"] = [z for z in state["mystaria_zones"]
                               if z.get("expires_at_elapsed_round") is None or z["expires_at_elapsed_round"] > elapsed]
