"""Resolve one ordinary Mystaria direct physical attack from DM-supplied values."""
from copy import deepcopy
from math import floor

from .. import schema
from . import actions, resources

OP = "resolve_mystaria_direct_attack"
MAX_LOG = 128
LIMIT = resources.MAX_RESOURCE
INPUTS = {"d20", "confirmation_d20", "attack_bonus", "agility", "raw_damage", "armor", "armor_penetration"}
ROUTES = ("no_damage", "ordinary_health", "activate_shimmer", "active_shimmer", "emergency_break", "dm_ruling")


def calculate(inputs, commitment):
    """Use actual effective Attack/Agility and final raw weapon damage; no sheet derivation."""
    schema.fields(inputs, "direct attack", INPUTS)
    if not isinstance(commitment, str) or commitment not in actions.ATTACKS:
        raise schema.ValidationError("Direct attack requires a committed Quick or Full Attack")
    roll = inputs["d20"]
    confirmation = inputs["confirmation_d20"]
    schema.integer(roll, "attack d20", 1, 20)
    if roll == 20:
        schema.integer(confirmation, "natural 20 requires confirmation d20", 1, 20)
    elif confirmation is not None:
        raise schema.ValidationError("Only a natural 20 needs a confirmation die")
    for field in ("attack_bonus", "agility"):
        schema.number(inputs[field], field, -LIMIT, LIMIT)
    for field in ("raw_damage", "armor_penetration"):
        schema.integer(inputs[field], field, 0, LIMIT)
    schema.number(inputs["armor"], "applicable armor", 0, LIMIT)
    adjustment = -2 if commitment == "quick_attack" else 0
    bonus = inputs["attack_bonus"] + adjustment
    defense = 10 + inputs["agility"]
    total = roll + bonus
    confirmation_total = confirmation + bonus if confirmation is not None else None
    hit = roll == 20 or (roll != 1 and total >= defense)
    critical = roll == 20 and (confirmation == 20 or (confirmation != 1 and confirmation_total >= defense))
    effective_armor = max(0, inputs["armor"] - inputs["armor_penetration"])
    post_armor = floor(max(0, inputs["raw_damage"] - effective_armor)) if hit else 0
    return {"attack_modifier": adjustment, "attack_total": total, "defense": defense,
            "confirmation_total": confirmation_total, "hit": hit, "critical": critical,
            "effective_armor": effective_armor, "post_armor": post_armor,
            "damage": post_armor * (2 if critical else 1)}


def routing(token, damage):
    """Only route branches supported by the current direct-hit rules."""
    r = token.get("mystaria_resources") or resources.blank_resources()
    hp, guard = token.get("hp", {}), r["shimmer"]
    current, maximum = hp.get("current"), hp.get("max")
    threshold = resources.threshold(token)
    intact = (threshold is not None and threshold > 0 and guard["state"] == "dormant"
              and guard["current"] == guard["max"] and bool(guard["max"]))
    if damage == 0:
        return "no_damage", "The attack deals zero HP damage"
    if intact and current is not None and current >= 0 and damage >= threshold:
        return "emergency_break", "Intact dormant Guard negates the entire ordinary hit"
    if current is None or maximum is None or current < 0:
        return "dm_ruling", "Record current and maximum ordinary Health or adjudicate this hit manually"
    if guard["state"] == "active":
        if current != 0:
            return "dm_ruling", "Health has been restored with an active reserve; review the routing"
        if guard["current"] is not None and guard["max"] is not None and damage < guard["current"]:
            return "active_shimmer", "The active reserve absorbs the hit"
        return "dm_ruling", "Active reserve is unknown or this hit may exhaust it; adjudicate the outcome"
    if damage < current:
        # Combined maximum for a qualifying Hero is twice ordinary maximum.
        # A hit smaller than current ordinary Health cannot meet its Break threshold.
        return "ordinary_health", "Ordinary Health absorbs the hit"
    if intact and current == damage:
        return "activate_shimmer", "Exact ordinary Health exhaustion activates the intact reserve"
    if intact:
        return "dm_ruling", "Excess on the hit that activates Shimmer requires a DM ruling"
    return "dm_ruling", "The hit reaches zero ordinary Health or the Guard is uncertain; adjudicate the outcome"


def resource_snapshot(token):
    r = token.get("mystaria_resources") or resources.blank_resources()
    return {"health": token.get("hp", {}).get("current"), "shimmer": r["shimmer"]["current"],
            "guard_state": r["shimmer"]["state"], "break_hours_remaining": r["break_hours_remaining"]}


def apply_route(state, target, damage, route, note, path):
    token_id = target["id"]
    common = {"token_id": token_id, "dm_confirmed": True, "reason": note}
    if route == "ordinary_health":
        op = {**common, "type": "adjust_mystaria_resource", "resource_id": "health", "delta": -damage}
    elif route == "active_shimmer":
        op = {**common, "type": "adjust_mystaria_resource", "resource_id": "shimmer", "delta": -damage}
    elif route == "emergency_break":
        op = {**common, "type": "record_shimmer_break", "post_mitigation_damage": damage}
    elif route == "activate_shimmer":
        r = deepcopy(target["mystaria_resources"])
        r["shimmer"]["state"] = "active"
        op = {**common, "type": "set_mystaria_resources", "hp": {**target["hp"], "current": 0}, "resources": r}
    else:
        return
    resources.apply(state, op, path)


def apply(state, operation, path, *, preview):
    from ..operations import require_record
    schema.require_capability(state, "direct_physical_attack")
    schema.fields(operation, path, {"type", "token_id", "action_id", "target_token_id",
                                    "inputs", "damage_mode", "reason", "dm_confirmed"})
    if operation["dm_confirmed"] is not True:
        raise schema.ValidationError("Direct attack resolution requires explicit DM confirmation")
    schema.text(operation["reason"], "direct attack resolution note", 500)
    mode = operation["damage_mode"]
    if mode not in ("automatic", "manual"):
        raise schema.ValidationError("Choose automatic routing or DM-recorded manual resolution")
    turn = actions.require_workable_turn(state, operation["token_id"])
    schema.identifier(operation["action_id"], "action_id")
    a = next((a for a in turn["actions"] if a["id"] == operation["action_id"]), None)
    if a is None or a["status"] != "committed" or a["kind"] not in actions.ATTACKS:
        raise schema.ValidationError("Resolve an exact committed Quick or Full Attack; resume interrupted attacks first")
    target = require_record(state["tokens"], operation["target_token_id"], "target", path)
    if target.get("kind") == "object" or target["id"] == turn["token_id"] or target.get("out_of_combat"):
        raise schema.ValidationError("Choose a different in-combat character as target")
    math = calculate(operation["inputs"], a["kind"])
    damage = math["damage"]
    route, routing_note = routing(target, damage)
    blocked = mode == "automatic" and route == "dm_ruling"
    if blocked and not preview:
        raise schema.ValidationError(routing_note)
    pre = resource_snapshot(target)
    if not blocked:
        if mode == "automatic":
            apply_route(state, target, damage, route, operation["reason"], path)
        actions.apply(state, {"type": "transition_mystaria_action", "token_id": turn["token_id"],
                             "action_id": a["id"], "status": "resolved", "reason": operation["reason"],
                             "dm_confirmed": True}, path)
    log = state.setdefault("mystaria_attack_log", [])
    sequence = (log[-1]["sequence"] if log else 0) + 1
    record = {"sequence": sequence, "round": turn["round"], "token_id": turn["token_id"],
              "action_id": a["id"], "target_token_id": target["id"], "commitment": a["kind"],
              "inputs": deepcopy(operation["inputs"]), "calculation": math, "route": route,
              "routing_note": routing_note, "damage_mode": mode, "reason": operation["reason"],
              "before": pre, "after": resource_snapshot(target), "awaiting_ruling": blocked}
    state["mystaria_attack_log"] = (log + [record])[-MAX_LOG:]


def validate_log(log):
    previous = 0
    for _, entry in schema.items(log, "Mystaria direct attack log", MAX_LOG):
        schema.fields(entry, "direct attack receipt", {"sequence", "round", "token_id", "action_id",
                      "target_token_id", "commitment", "inputs", "calculation", "route", "routing_note",
                      "damage_mode", "reason", "before", "after", "awaiting_ruling"})
        schema.integer(entry["sequence"], "sequence", previous + 1, schema.MAX_REVISION)
        previous = entry["sequence"]
        schema.integer(entry["round"], "round", 1, schema.MAX_REVISION)
        for field in ("token_id", "action_id", "target_token_id"):
            schema.identifier(entry[field], field)
        if entry["calculation"] != calculate(entry["inputs"], entry["commitment"]):
            raise schema.ValidationError("Direct attack receipt calculation disagrees with its inputs")
        if entry["route"] not in ROUTES or entry["damage_mode"] not in ("automatic", "manual"):
            raise schema.ValidationError("Unknown attack routing")
        awaiting = entry["damage_mode"] == "automatic" and entry["route"] == "dm_ruling"
        if type(entry["awaiting_ruling"]) is not bool or entry["awaiting_ruling"] != awaiting:
            raise schema.ValidationError("Invalid attack ruling flag")
        for field in ("reason", "routing_note"):
            schema.text(entry[field], field, 500)
        for field in ("before", "after"):
            r = entry[field]
            schema.fields(r, field, {"health", "shimmer", "guard_state", "break_hours_remaining"})
            for key in ("health", "shimmer"):
                if r[key] is not None:
                    schema.integer(r[key], key, -LIMIT if key == "health" else 0, LIMIT)
            if r["guard_state"] not in resources.GUARD_STATES:
                raise schema.ValidationError("Invalid receipt guard state")
            if r["break_hours_remaining"] is not None:
                schema.number(r["break_hours_remaining"], "Break hours", 0, LIMIT)
