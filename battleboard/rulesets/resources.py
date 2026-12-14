"""Explicit Mystaria combatant snapshots and DM-adjudicated resource operations.

No damage routing, spell empowerment, regeneration or automatic incapacity.
"""
from copy import deepcopy

from .. import schema

MAX_RESOURCE = 1_000_000
MAX_RESERVES = 24
MAX_LOG = 128
SYSTEM_IDS = ("health", "shimmer", "personal_mana")
KINDS = ("enchantment", "implement", "external_mana", "other")
GUARD_STATES = (None, "dormant", "active", "broken", "unavailable")
STAT_FIELDS = ("str", "dex", "end", "int", "skl", "accuracy_bonus", "physical_attack",
               "magical_attack", "technological_attack", "agility", "poise", "armor",
               "armor_penetration", "physical_damage", "magical_damage", "energy_resistance",
               "movement_proficiency", "movement_ft", "channel_limit", "reflex", "initiative_modifier")
NOTE_FIELDS = ("equipment_defenses", "abilities")
OP_TYPES = frozenset({"set_mystaria_resources", "set_mystaria_stats", "adjust_mystaria_resource",
                     "record_shimmer_break"})


def blank_pool():
    return {"current": None, "max": None, "visibility": "dm", "show_bar": True}


def blank_resources():
    return {"qualifying_hero": None, "health_bar": True, "shimmer": {**blank_pool(), "state": None},
            "personal_mana": blank_pool(), "reserves": [], "break_hours_remaining": None,
            "knockout_count": None, "unconscious": None, "unconscious_hours_remaining": None}


def nullable_bool(value, path):
    if value is not None and type(value) is not bool:
        raise schema.ValidationError(f"{path}: expected true, false or null")


def validate_pair(pair, path, *, whole=False):
    check = schema.integer if whole else schema.number
    if pair["max"] is not None:
        check(pair["max"], f"{path}.max", 0, MAX_RESOURCE)
    if pair["current"] is not None:
        check(pair["current"], f"{path}.current", 0, pair["max"] if pair["max"] is not None else MAX_RESOURCE)


def validate_pool(pool, path, *, whole=False, extra=()):
    schema.fields(pool, path, {"current", "max", "visibility", "show_bar", *extra})
    validate_pair(pool, path, whole=whole)
    if pool["visibility"] not in ("dm", "player") or type(pool["show_bar"]) is not bool:
        raise schema.ValidationError(f"{path}: invalid visibility or bar setting")


def validate_resources(value, hp, path):
    schema.fields(value, path, set(blank_resources()), {"hp_knockout"})
    nullable_bool(value["qualifying_hero"], f"{path}.qualifying_hero")
    nullable_bool(value["unconscious"], f"{path}.unconscious")
    if "hp_knockout" in value and type(value["hp_knockout"]) is not bool:
        raise schema.ValidationError("HP knockout marker must be boolean")
    if value.get("hp_knockout"):
        count, remaining = value["knockout_count"], value["unconscious_hours_remaining"]
        if (value["qualifying_hero"] is not True or value["unconscious"] is not True or type(count) is not int
                or count < 1 or type(remaining) not in (int,float) or not 0 < remaining <= (1 if count == 1 else 8)):
            raise schema.ValidationError("Tracked HP knockout requires an unconscious Hero with known count and lawful remaining hours")
    if type(value["health_bar"]) is not bool:
        raise schema.ValidationError(f"{path}.health_bar: expected boolean")
    guard = value["shimmer"]
    validate_pool(guard, f"{path}.shimmer", whole=True, extra=("state",))
    if guard["state"] not in GUARD_STATES:
        raise schema.ValidationError(f"{path}.shimmer: unknown guard state")
    if guard["state"] == "broken" and guard["current"] != 0:
        raise schema.ValidationError("A broken Shimmer Guard has no remaining reserve; explicitly record 0")
    if value["qualifying_hero"] is False:
        if any(guard[key] not in (0, None) for key in ("current", "max")) or guard["state"] not in (None, "unavailable"):
            raise schema.ValidationError("Nonqualifying characters do not have a Hero Shimmer Reserve")
    if value["qualifying_hero"] is True and hp.get("max") is not None and guard["max"] is not None:
        if guard["max"] != hp["max"]:
            raise schema.ValidationError("A qualifying Hero's known Shimmer maximum must equal maximum ordinary Health")
    validate_pool(value["personal_mana"], f"{path}.personal_mana")
    seen = set(SYSTEM_IDS)
    for i, pool in schema.items(value["reserves"], f"{path}.reserves", MAX_RESERVES):
        pool_path = f"{path}.reserves[{i}]"
        validate_pool(pool, pool_path, extra=("id", "label", "kind"))
        schema.identifier(pool["id"], f"{pool_path}.id")
        schema.text(pool["label"], f"{pool_path}.label", 80)
        if pool["id"] in seen:
            raise schema.ValidationError("Reserve IDs must be distinct and not reserved system IDs")
        seen.add(pool["id"])
        if pool["kind"] not in KINDS:
            raise schema.ValidationError(f"{pool_path}.kind: unknown reserve type")
    if value["knockout_count"] is not None:
        schema.integer(value["knockout_count"], f"{path}.knockout_count", 0, MAX_RESOURCE)
    for field in ("break_hours_remaining", "unconscious_hours_remaining"):
        if value[field] is not None:
            schema.number(value[field], f"{path}.{field}", 0, MAX_RESOURCE)


def validate_stats(stats, path):
    schema.fields(stats, path, set(), {"level", *STAT_FIELDS, *NOTE_FIELDS})
    for field, value in stats.items():
        if value is None:
            continue
        if field in NOTE_FIELDS:
            schema.text(value, f"{path}.{field}", 2000)
        elif field == "level":
            schema.integer(value, f"{path}.level", 1, 100)
        else:
            lower = 0 if field in ("armor", "armor_penetration", "physical_damage", "magical_damage",
                                  "movement_ft", "channel_limit", "energy_resistance") else -MAX_RESOURCE
            schema.number(value, f"{path}.{field}", lower, MAX_RESOURCE)


def pool_map(token):
    resources = token.get("mystaria_resources") or blank_resources()
    hp = token.get("hp") or {"current": None, "max": None}
    return {"health": hp, "shimmer": resources["shimmer"], "personal_mana": resources["personal_mana"],
            **{p["id"]: p for p in resources["reserves"]}}


def threshold(token):
    resources = token.get("mystaria_resources") or blank_resources()
    hp, guard = token.get("hp") or {}, resources["shimmer"]
    if resources["qualifying_hero"] is not True or hp.get("max") is None or guard["max"] is None:
        return None
    # ceil(51% of full combined maximum), exact integer arithmetic.
    return (51 * (hp["max"] + guard["max"]) + 99) // 100


def guard_snapshot(token):
    r = token.get("mystaria_resources") or blank_resources()
    return {**{k: r[k] for k in ("qualifying_hero", "break_hours_remaining", "knockout_count",
                                  "unconscious", "unconscious_hours_remaining")},
            "state": r["shimmer"]["state"]}


def pair_or_none(pool):
    return {k: pool[k] for k in ("current", "max")} if pool is not None else None


def validate_log(events):
    for i, event in schema.items(events, "mystaria_resource_log", MAX_LOG):
        path = f"resource log[{i}]"
        schema.fields(event, path, {"token_id", "round", "type", "reason", "changes", "guard_before", "guard_after"}, {"emergency_break"})
        schema.identifier(event["token_id"], f"{path}.token_id")
        if event["round"] is not None:
            schema.integer(event["round"], f"{path}.round", 1, schema.MAX_REVISION)
        if event["type"] not in OP_TYPES or event["type"] == "set_mystaria_stats":
            raise schema.ValidationError(f"{path}: invalid resource event")
        schema.text(event["reason"], f"{path}.reason", 500)
        if "emergency_break" in event:
            if event["type"] != "record_shimmer_break":
                raise schema.ValidationError(f"{path}: emergency detail requires Break event")
            detail = event["emergency_break"]
            schema.fields(detail, f"{path}.emergency_break", {"threshold", "post_mitigation_damage", "negated_damage"})
            schema.integer(detail["threshold"], path, 1, MAX_RESOURCE * 2)
            schema.integer(detail["post_mitigation_damage"], path, detail["threshold"], MAX_RESOURCE * 2)
            if detail["negated_damage"] != detail["post_mitigation_damage"]:
                raise schema.ValidationError(f"{path}: ordinary emergency Break negates entire hit")
        for j, change in schema.items(event["changes"], f"{path}.changes", 2 * MAX_RESERVES + 3):
            schema.fields(change, f"{path}.changes[{j}]", {"resource_id", "before", "after"})
            schema.identifier(change["resource_id"], f"{path}.changes[{j}].resource_id")
            for when in ("before", "after"):
                pair = change[when]
                if pair is not None:
                    schema.fields(pair, f"{path}.{when}", {"current", "max"})
                    # Historical manual Health was allowed to be negative in old saves.
                    if change["resource_id"] == "health":
                        if pair["max"] is not None:
                            schema.integer(pair["max"], path, 0, MAX_RESOURCE)
                        if pair["current"] is not None:
                            schema.integer(pair["current"], path, -MAX_RESOURCE, pair["max"] if pair["max"] is not None else MAX_RESOURCE)
                    else:
                        validate_pair(pair, path, whole=change["resource_id"] == "shimmer")
        for field in ("guard_before", "guard_after"):
            guard = event[field]
            schema.fields(guard, path, {"qualifying_hero", "state", "break_hours_remaining", "knockout_count",
                                        "unconscious", "unconscious_hours_remaining"})
            nullable_bool(guard["qualifying_hero"], path)
            nullable_bool(guard["unconscious"], path)
            if guard["state"] not in GUARD_STATES:
                raise schema.ValidationError(f"{path}: invalid guard state")
            if guard["knockout_count"] is not None:
                schema.integer(guard["knockout_count"], path, 0, MAX_RESOURCE)
            for key in ("break_hours_remaining", "unconscious_hours_remaining"):
                if guard[key] is not None:
                    schema.number(guard[key], path, 0, MAX_RESOURCE)


def record(state, before, after, kind, reason, **detail):
    a, b = pool_map(before), pool_map(after)
    changes = []
    for resource_id in sorted(a.keys() | b.keys()):
        old, new = pair_or_none(a.get(resource_id)), pair_or_none(b.get(resource_id))
        if old != new:
            changes.append({"resource_id": resource_id, "before": old, "after": new})
    event = {"token_id": before["id"], "round": state["combat"]["round"], "type": kind, "reason": reason,
             "changes": changes, "guard_before": guard_snapshot(before), "guard_after": guard_snapshot(after), **detail}
    state["mystaria_resource_log"] = (state.get("mystaria_resource_log", []) + [event])[-MAX_LOG:]


def apply(state, operation, path):
    from ..operations import apply_operation, require_record
    schema.require_capability(state, "combatant_resources")
    if operation.get("dm_confirmed") is not True:
        raise schema.ValidationError("Explicit DM confirmation required for Mystaria resource/stat changes")
    kind = operation["type"]
    token = require_record(state["tokens"], operation.get("token_id"), "token", path)
    if token.get("kind", "character") != "character":
        raise schema.ValidationError("Mystaria combatant resources require a character token")
    before = deepcopy(token)
    if kind == "set_mystaria_stats":
        schema.fields(operation, path, {"type", "token_id", "statistics", "dm_confirmed"})
        validate_stats(operation["statistics"], "Mystaria statistics")
        props = {"mystaria_stats": deepcopy(operation["statistics"])}
    elif kind == "set_mystaria_resources":
        schema.fields(operation, path, {"type", "token_id", "resources", "reason", "dm_confirmed"}, {"hp"})
        hp = operation.get("hp", token.get("hp") or {"current": None, "max": None})
        if "hp" in operation:
            schema.fields(hp, "Health", {"current", "max"})
            validate_pair(hp, "Health", whole=True)
        updated_resources = deepcopy(operation["resources"])
        if not isinstance(updated_resources, dict):
            raise schema.ValidationError("Resources must be an object")
        if "hp_knockout" not in updated_resources and "hp_knockout" in (token.get("mystaria_resources") or {}):
            updated_resources["hp_knockout"] = token["mystaria_resources"]["hp_knockout"]
        validate_resources(updated_resources, hp, "Mystaria resources")
        props = {"mystaria_resources": updated_resources}
        if "hp" in operation:
            props["hp"] = deepcopy(hp)
    elif kind == "adjust_mystaria_resource":
        schema.fields(operation, path, {"type", "token_id", "resource_id", "delta", "reason", "dm_confirmed"})
        resource_id = operation["resource_id"]
        schema.identifier(resource_id, "resource_id")
        pool = pool_map(token).get(resource_id)
        if pool is None or pool["current"] is None or pool["max"] is None:
            raise schema.ValidationError("Adjustment requires a known current and maximum for that exact reserve")
        check = schema.integer if resource_id in ("health", "shimmer") else schema.number
        check(operation["delta"], "resource delta", -MAX_RESOURCE, MAX_RESOURCE)
        new_value = pool["current"] + operation["delta"]
        check(new_value, "resulting reserve", 0, pool["max"])
        if resource_id == "health":
            if operation["delta"] > 0 and (token.get("mystaria_resources") or {}).get("hp_knockout"):
                raise schema.ValidationError("Use HP-knockout recovery to apply healing and evaluate early awakening")
            props = {"hp": {"current": new_value, "max": pool["max"]}}
        else:
            r = deepcopy(token.get("mystaria_resources") or blank_resources())
            selected = r[resource_id] if resource_id in ("shimmer", "personal_mana") else next(x for x in r["reserves"] if x["id"] == resource_id)
            selected["current"] = new_value
            props = {"mystaria_resources": r}
    elif kind == "record_shimmer_break":
        schema.fields(operation, path, {"type", "token_id", "post_mitigation_damage", "reason", "dm_confirmed"})
        r = deepcopy(token.get("mystaria_resources") or blank_resources())
        trigger = threshold(token)
        guard = r["shimmer"]
        schema.integer(operation["post_mitigation_damage"], "post-mitigation ordinary attack damage", 1, MAX_RESOURCE * 2)
        if trigger is None or trigger <= 0 or guard["state"] != "dormant" or guard["current"] != guard["max"] or not guard["max"]:
            raise schema.ValidationError("Emergency ordinary-hit Break requires a qualifying Hero with a known intact dormant reserve")
        if operation["post_mitigation_damage"] < trigger:
            raise schema.ValidationError("Post-mitigation ordinary attack damage does not reach the emergency Break threshold")
        guard.update(current=0, state="broken")
        r["break_hours_remaining"] = 24
        props = {"mystaria_resources": r}
    else:
        raise schema.ValidationError("Unknown Mystaria resource operation")
    if kind != "set_mystaria_stats":
        schema.text(operation["reason"], "DM adjudication reason", 500)
    apply_operation(state, {"type": "set_token_properties", "token_id": token["id"],
                            "properties": props, "dm_confirmed": True}, path, _resource_update=True)
    if kind != "set_mystaria_stats":
        detail = {}
        if kind == "record_shimmer_break":
            damage = operation["post_mitigation_damage"]
            detail["emergency_break"] = {"threshold": trigger, "post_mitigation_damage": damage, "negated_damage": damage}
        record(state, before, token, kind, operation["reason"], **detail)


def public_resources(token):
    r = token.get("mystaria_resources")
    if not r:
        return None
    def project(pool):
        return {k: pool[k] for k in ("current", "max", "show_bar")}
    out = {"health_bar": r["health_bar"]}
    for field in ("shimmer", "personal_mana"):
        if r[field]["visibility"] == "player":
            out[field] = project(r[field])
    out["reserves"] = [{**project(p), "label": p["label"], "kind": p["kind"]}
                       for p in r["reserves"] if p["visibility"] == "player"]
    return out


def tactical_token(token):
    # Existing tactical recovery omits free-text private notes; preserve resource
    # values, identity, and guard state without adding the new descriptive notes.
    copy = deepcopy(token)
    for field in ("mystaria_statuses","mystaria_toxicity","mystaria_hex","mystaria_psychic"):
        copy.pop(field,None)
    copy.pop("mystaria_character_ref", None)
    if "mystaria_stats" in copy:
        copy["mystaria_stats"] = {k: v for k, v in copy["mystaria_stats"].items() if k not in NOTE_FIELDS}
    return {field: value for field, value in copy.items() if field not in ("portrait_asset_id", "portrait_crop", "notes")}
