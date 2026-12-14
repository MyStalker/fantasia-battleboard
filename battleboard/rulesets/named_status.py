"""Approved Burning cadence and Freeze/Binding restrictions."""
from copy import deepcopy

from .. import schema
from . import direct_attack, resources

OP = "set_mystaria_named_effect"
PROFILES = ("burning", "freeze", "binding", "buried")
PARTS = ("arm", "leg", "mouth", "eyes")
MAX_LOG = 128


def validate(profile):
    schema.fields(profile, "named status", {"profile", "part", "location", "burning_next"})
    name = profile["profile"]
    if name not in PROFILES:
        raise schema.ValidationError("Choose Burning, Freeze, Binding or Buried")
    if name == "binding":
        if profile["part"] not in PARTS:
            raise schema.ValidationError("Choose an actual arm, leg, mouth or eyes")
        schema.text(profile["location"], "actual bound location", 120)
    elif profile["part"] is not None or profile["location"] is not None:
        raise schema.ValidationError("Only Binding chooses a body part")
    count = profile["burning_next"]
    if count is not None:
        if name != "burning":
            raise schema.ValidationError("Only Burning has a tick phase")
        schema.integer(count, "proper turn ends until Burning tick", 1, 2)


def active(token, name):
    return next((t for t in token.get("mystaria_statuses", []) if t["severity"] > 0
                 and (t.get("named_effect") or {}).get("profile") == name), None)


def restrictions(token):
    from .advanced_status import pressure_contribution, reviewed_block
    from .hex_status import coma
    from .psychic_status import asleep
    freeze, binding, buried = active(token, "freeze"), active(token, "binding"), active(token, "buried")
    part = binding["named_effect"]["part"] if binding else None
    incapable = bool((freeze and freeze["severity"] == 2) or (binding and binding["severity"] == 2) or (buried and buried["severity"] == 2))
    half = int(bool(freeze and freeze["severity"] == 1)) + int(bool(binding and binding["severity"] == 1 and part == "leg")) + int(bool(buried and buried["severity"] == 1))
    pressure = 2 * int(bool(freeze and freeze["severity"] == 1)) + int(bool(binding and binding["severity"] == 1 and part == "leg")) + 2 * int(bool(buried and buried["severity"] == 1))
    return {"incapacitated": incapable or reviewed_block(token) or coma(token) or asleep(token), "half_movement_sources": half, "pressure_contributions": pressure + pressure_contribution(token),
            "binding_location": binding["named_effect"]["location"] if binding and binding["severity"] == 1 else None,
            "binding_part": part if binding and binding["severity"] == 1 else None}


def movement_limit(token, allowance):
    r = restrictions(token)
    if r["incapacitated"]:
        return 0
    if r["half_movement_sources"] > 1:
        return None
    return allowance / 2 if r["half_movement_sources"] else allowance


def sync_tier(state, token, before, after):
    if not after or not before or "named_effect" not in before:
        return
    if after["severity"] == 0:
        after.pop("named_effect", None)
        return
    profile = deepcopy(before["named_effect"])
    if profile["profile"] == "burning" and before["severity"] != after["severity"]:
        if before["severity"] == 2 and after["severity"] == 1 and state["combat"]["turn_token_id"] != token["id"]:
            profile["burning_next"] = 1
        else:
            profile["burning_next"] = None
    after["named_effect"] = profile


def apply(state, op, path):
    from ..operations import require_record
    from .statuses import identifier, record
    schema.require_capability(state, "named_status_effects")
    schema.fields(op, path, {"type", "token_id", "status_id", "profile", "part", "location",
                             "burning_next", "reason", "dm_confirmed"})
    if op["dm_confirmed"] is not True:
        raise schema.ValidationError("Confirm the named status effect")
    schema.text(op["reason"], "named effect ruling", 500)
    identifier(op["status_id"])
    token = require_record(state["tokens"], op["token_id"], "token", path)
    track = next((t for t in token.get("mystaria_statuses", []) if t["id"] == op["status_id"]), None)
    if track is None or not track["severity"]:
        raise schema.ValidationError("Choose an active status track")
    profile = {k: op[k] for k in ("profile", "part", "location", "burning_next")}
    validate(profile)
    name = profile["profile"]
    if name == "buried" or track.get("environmental_burial"):
        raise schema.ValidationError("Use dedicated environmental Burial operations")
    matching = {track["id"].lower(), track["name"].strip().casefold()}
    if name not in matching and (name != "binding" or "jestercraft binding" not in matching):
        raise schema.ValidationError("Named automation must match the actual status")
    other = active(token, name)
    if other is not None and other["id"] != track["id"]:
        raise schema.ValidationError("This combatant already has that named effect")
    old = track.get("named_effect")
    if old and (old["profile"], old["part"], old["location"]) != (name, profile["part"], profile["location"]):
        raise schema.ValidationError("The same active Binding retains its original actual part")
    previous = deepcopy(track)
    track["named_effect"] = profile
    record(state, token, track["id"], "named_effect", op["reason"], previous, track)


def note_turn(state, token, kind, note, amount=None, before=None, after=None):
    entries = state.get("mystaria_turn_effect_log", [])
    sequence = 1 + (entries[-1]["sequence"] if entries else 0)
    entry = {"sequence": sequence, "round": state["combat"]["round"], "token_id": token["id"],
             "effect": "burning", "kind": kind, "note": note, "damage": amount,
             "before": before, "after": after}
    state["mystaria_turn_effect_log"] = (entries + [entry])[-MAX_LOG:]


def end_turn(state, token, op, path, *, preview):
    """Return false in a preview that needs a ruling before the boundary."""
    track = active(token, "burning")
    if track is None:
        return True
    manual = op.get("burning_manual_note")
    proper = op.get("burning_proper_turn")
    if proper is not None and type(proper) is not bool:
        raise schema.ValidationError("Proper turn must be an explicit boolean")
    if manual is not None:
        schema.text(manual, "DM-adjudicated Burning damage", 500)
    profile = track["named_effect"]
    due = profile["burning_next"]
    state_round = state["combat"]["round"]

    def blocked(reason, damage=None):
        if not preview:
            raise schema.ValidationError(reason)
        note_turn(state, token, "needs_ruling", reason, damage)
        return False

    if track["clock_review"] or (track["active_due_round"] is not None and state_round >= track["active_due_round"]):
        return blocked("Review Burning's carried or due active clock before ending the turn")
    if proper is None and (restrictions(token)["incapacitated"]
                            or (token.get("mystaria_resources") or {}).get("unconscious") is True):
        return blocked("Confirm whether the incapacitated actor took a proper turn for Burning")
    if proper is False:
        if manual:
            raise schema.ValidationError("A skipped proper turn cannot also resolve a manual tick")
        note_turn(state, token, "skipped", "DM recorded that this was not a proper turn")
        return True
    if due is None:
        return blocked("Set the next Burning tick phase using the Statuses panel")
    if due > 1:
        if manual:
            raise schema.ValidationError("Burning is not due on this proper turn")
        profile["burning_next"] -= 1
        note_turn(state, token, "wait", "Burning is between ticks")
        return True
    maximum = token.get("hp", {}).get("max")
    damage = (maximum + 2) // 3 if maximum is not None else None
    before = direct_attack.resource_snapshot(token)
    if manual:
        kind, text = "manual", manual
    else:
        if damage is None:
            return blocked("Burning needs known maximum ordinary Health or a DM-resolved tick")
        route, text = direct_attack.routing(token, damage, emergency_break=False)
        if route == "dm_ruling":
            return blocked(text, damage)
        direct_attack.apply_route(state, token, damage, route, "Burning at the end of the proper turn", path)
        kind = "tick"
    profile["burning_next"] = 2 if track["severity"] == 1 else 1
    note_turn(state, token, kind, text, damage, before, direct_attack.resource_snapshot(token))
    return True


def validate_log(log):
    previous = 0
    for index, e in schema.items(log, "Mystaria turn effects", MAX_LOG):
        path = f"turn effect[{index}]"
        schema.fields(e, path, {"sequence", "round", "token_id", "effect", "kind", "note", "damage", "before", "after"})
        schema.integer(e["sequence"], path, previous + 1, schema.MAX_REVISION)
        previous = e["sequence"]
        schema.integer(e["round"], path, 1, schema.MAX_REVISION)
        schema.identifier(e["token_id"], path)
        schema.text(e["note"], path, 500)
        if e["effect"] != "burning" or e["kind"] not in ("tick", "manual", "needs_ruling", "wait", "skipped"):
            raise schema.ValidationError("Invalid named turn effect receipt")
        if e["damage"] is not None:
            schema.integer(e["damage"], path, 0, resources.MAX_RESOURCE)
        for field in ("before", "after"):
            snapshot = e[field]
            if snapshot is None:
                continue
            schema.fields(snapshot, path, {"health", "shimmer", "guard_state", "break_hours_remaining"})
            for pool in ("health", "shimmer"):
                if snapshot[pool] is not None:
                    schema.integer(snapshot[pool], pool, -resources.MAX_RESOURCE if pool == "health" else 0,
                                   resources.MAX_RESOURCE)
            if snapshot["guard_state"] not in resources.GUARD_STATES:
                raise schema.ValidationError("Unknown recorded Shimmer state")
            if snapshot["break_hours_remaining"] is not None:
                schema.number(snapshot["break_hours_remaining"], path, 0, resources.MAX_RESOURCE)
