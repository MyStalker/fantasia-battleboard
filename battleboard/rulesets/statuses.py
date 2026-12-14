"""Mystaria default status bookkeeping and DM-defined exceptions."""
import re
from copy import deepcopy

from .. import schema
from .resources import MAX_RESOURCE

OP_TYPES = frozenset({"apply_mystaria_status", "edit_mystaria_status"})
EDIT_KINDS = ("reduce", "ally_counter", "clear_buildup", "end_effect", "set_clocks", "set_visibility", "remove")
MAX_TRACKS = 24
MAX_LOG = 128
MAX_POINTS = 2 * MAX_RESOURCE
STATUS_ID = re.compile(r"[a-z0-9][a-z0-9_-]{0,63}")
CUSTOM_ONLY = {"toxicity", "hex", "hexed", "lightning", "charm"}


def identifier(value):
    if not isinstance(value, str) or STATUS_ID.fullmatch(value) is None:
        raise schema.ValidationError("Status ID must be 1–64 lowercase letters, digits, hyphens or underscores")


def optional_round(value, path):
    if value is not None:
        schema.integer(value, path, 1, schema.MAX_REVISION)


def validate_thresholds(value):
    schema.fields(value, "status thresholds", {"standard", "advanced"})
    schema.number(value["standard"], "standard threshold", .000001, MAX_POINTS)
    schema.number(value["advanced"], "advanced threshold", value["standard"], MAX_POINTS)
    if value["advanced"] == value["standard"]:
        raise schema.ValidationError("Advanced threshold must exceed standard threshold")


def default_thresholds(token):
    hp = token.get("hp", {})
    current, maximum = hp.get("current"), hp.get("max")
    hero = (token.get("mystaria_resources") or {}).get("qualifying_hero")
    if current is None or hero is None or hero and maximum is None:
        raise schema.ValidationError("Default thresholds need known ordinary Health and Hero eligibility; supply DM thresholds otherwise")
    effective = max(current, maximum / 4) if hero else current
    if effective <= 0:
        raise schema.ValidationError("Use DM thresholds at zero effective status Health")
    thresholds = {"standard": effective, "advanced": 2 * effective}
    validate_thresholds(thresholds)
    return thresholds


def severity(points, thresholds):
    if points >= thresholds["advanced"]:
        return 2
    return 1 if points >= thresholds["standard"] else 0


def amount_for(application, *, mode):
    schema.fields(application, "status application", set(), {"amount", "power", "delivery", "incapacitating", "critical"})
    if "amount" in application:
        schema.fields(application, "DM-adjudicated buildup", {"amount"})
        amount = application["amount"]
    else:
        schema.fields(application, "default buildup", {"power", "delivery", "incapacitating", "critical"})
        if mode != "default":
            raise schema.ValidationError("Use the actual DM-adjudicated buildup amount for a custom status")
        schema.number(application["power"], "lawful status Power", .000001, MAX_POINTS)
        if application["delivery"] not in ("damaging", "pure"):
            raise schema.ValidationError("Choose damaging or pure status delivery")
        if type(application["incapacitating"]) is not bool or type(application["critical"]) is not bool:
            raise schema.ValidationError("Explicitly classify advanced incapacitation and critical eligibility")
        amount = application["power"] * (3 if application["delivery"] == "pure" else 1)
        if application["incapacitating"]:
            amount *= .5
        if application["critical"]:
            amount *= 2
    schema.number(amount, "delivered status buildup", .000001, MAX_POINTS)
    return amount


def validate_track(track, path):
    schema.fields(track, path, {"id", "name", "mode", "visibility", "buildup", "severity",
                                "thresholds", "buildup_due_round", "active_due_round", "source", "effect", "clock_review"}, {"named_effect", "environmental_burial", "advanced_effect"})
    if "named_effect" in track:
        from .named_status import validate
        validate(track["named_effect"])
        if track["severity"] == 0:
            raise schema.ValidationError("Named mechanics apply only to an active effect")
    identifier(track["id"])
    schema.text(track["name"], f"{path}.name", 80)
    schema.text(track["source"], f"{path}.source", 300)
    if track["effect"] is not None:
        schema.text(track["effect"], f"{path}.effect", 500)
    if type(track["clock_review"]) is not bool:
        raise schema.ValidationError("Invalid status clock review flag")
    if track["mode"] not in ("default", "custom") or track["visibility"] not in ("dm", "player"):
        raise schema.ValidationError("Unknown status mode or visibility")
    schema.number(track["buildup"], "tracked buildup", 0, MAX_POINTS)
    schema.integer(track["severity"], "active severity", 0, 2)
    validate_thresholds(track["thresholds"])
    for field in ("buildup_due_round", "active_due_round"):
        optional_round(track[field], field)
    if track["buildup"] == 0 and track["buildup_due_round"] is not None:
        raise schema.ValidationError("Only nonzero buildup has an expiry clock")
    if track["severity"] == 0 and track["active_due_round"] is not None:
        raise schema.ValidationError("Only an active effect has an active duration")
    if "environmental_burial" in track:
        if track["environmental_burial"] is not True or track["id"] != "buried" or track["name"] != "Buried" or track["mode"] != "custom":
            raise schema.ValidationError("Invalid environmental Buried identity")
        if track["buildup_due_round"] is not None or track["active_due_round"] is not None or track["clock_review"]:
            raise schema.ValidationError("Environmental Burial remains until actual debris is cleared")
        if track["thresholds"]["advanced"] != 2 * track["thresholds"]["standard"]:
            raise schema.ValidationError("Buried thresholds must be 1× and 2× reviewed effective status HP")
        if (track["severity"] > 0 and (track.get("named_effect") or {}).get("profile") != "buried"
                or track["severity"] != severity(track["buildup"],track["thresholds"])):
            raise schema.ValidationError("Environmental Burial requires its corresponding named severity")
    elif (track.get("named_effect") or {}).get("profile") == "buried":
        raise schema.ValidationError("Buried profile requires dedicated environmental track")

    if "advanced_effect" in track:
        from .advanced_status import validate
        validate(track)


def validate_tracks(tracks, path):
    ids = set()
    for i, track in schema.items(tracks, path, MAX_TRACKS):
        validate_track(track, f"{path}[{i}]")
        if track["id"] in ids:
            raise schema.ValidationError("Duplicate status track for token")
        ids.add(track["id"])


    from .advanced_status import matches_profile
    for t in tracks:
        if "advanced_effect" in t and sum(matches_profile(other,t["advanced_effect"]["profile"]) for other in tracks)!=1:
            raise schema.ValidationError("Managed advanced status cannot overlap a duplicate manual track")


def validate_log(log):
    previous = 0
    for i, e in schema.items(log, "Mystaria status log", MAX_LOG):
        path = f"status event[{i}]"
        schema.fields(e, path, {"sequence", "round", "token_id", "status_id", "kind", "reason", "before", "after"}, {"transfer"})
        schema.integer(e["sequence"], path, previous + 1, schema.MAX_REVISION)
        previous = e["sequence"]
        optional_round(e["round"], path)
        schema.identifier(e["token_id"], path)
        identifier(e["status_id"])
        if e["kind"] not in ("apply", "named_effect", *EDIT_KINDS, "burial_apply", "burial_reduce", "burial_break", "elemental_apply", "elemental_review", "elemental_turn_end", "elemental_counter", "elemental_heal", "elemental_transfer"):
            raise schema.ValidationError("Unknown status event type")
        schema.text(e["reason"], path, 500)
        if "transfer" in e:
            if e["kind"]!="elemental_transfer" or e["status_id"]!="erosion":
                raise schema.ValidationError("Transfer receipt requires consumed Erosion")
            d=e["transfer"]
            schema.fields(d,"Erosion transfer receipt",{"destination","transferred","delivered_before_transfer","combined","er_multiplier","base_er","er_unrounded_reference"})
            if d["destination"] not in ("lightning","freeze") or d["er_multiplier"] not in (1,.75,.5):
                raise schema.ValidationError("Invalid Erosion transfer receipt")
            for k in ("transferred","delivered_before_transfer","combined"):
                schema.number(d[k],k,.000001,MAX_POINTS)
            if abs(d["combined"]-d["transferred"]-d["delivered_before_transfer"])>1e-6:
                raise schema.ValidationError("Transferred buildup receipt disagrees")
            if d["base_er"] is None:
                if d["er_unrounded_reference"] is not None:raise schema.ValidationError("Unknown ER reference cannot be inferred")
            else:
                schema.number(d["base_er"],"base ER",0,MAX_POINTS)
                schema.number(d["er_unrounded_reference"],"unrounded ER",0,MAX_POINTS)
                if abs(d["er_unrounded_reference"]-d["base_er"]*d["er_multiplier"])>1e-6:
                    raise schema.ValidationError("ER reference disagrees with Erosion")
        elif e["kind"]=="elemental_transfer":
            raise schema.ValidationError("Transfer receipt is required")
        for when in ("before", "after"):
            track = e[when]
            if track is not None:
                validate_track(track, f"{path}.{when}")
                if track["id"] != e["status_id"]:
                    raise schema.ValidationError("Status event ID does not match its snapshot")


def add_contact(state, token, track, op, *, managed_lightning=False):
    schema.fields(op, "status application operation", {"type", "token_id", "status_id", "name", "source",
                  "application", "thresholds", "visibility", "reason", "dm_confirmed"},
                  {"custom_buildup_due_round", "active_due_round", "effect"})
    mode = "default" if op["thresholds"] is None else "custom"
    if track and (track["mode"] != mode or track["name"] != op["name"]):
        raise schema.ValidationError("Keep the existing track's name and threshold mode, or remove it before starting a new track")
    schema.text(op["name"], "status name", 80)
    schema.text(op["source"], "qualifying status source", 300)
    if mode == "default" and (op["status_id"] in CUSTOM_ONLY or op["name"].strip().casefold() in CUSTOM_ONLY) and not (managed_lightning and op["status_id"]=="lightning" and op["name"]=="Lightning"):
        raise schema.ValidationError("This named effect needs DM-defined thresholds and clocks")
    round_number = state["combat"]["round"]
    if track and track["clock_review"]:
        raise schema.ValidationError("Review carried status clocks before adding buildup")
    if track and track["buildup_due_round"] is not None and (
            round_number is None or round_number >= track["buildup_due_round"]):
        raise schema.ValidationError("Previous buildup is due for review; confirm the clock or clear expired buildup first")
    amount = amount_for(op["application"], mode=mode)
    if mode == "default":
        if "custom_buildup_due_round" in op or round_number is None:
            raise schema.ValidationError("Default buildup needs a current round and uses a three-round review window")
        thresholds = default_thresholds(token)
        due = round_number + 3
    else:
        thresholds = deepcopy(op["thresholds"])
        validate_thresholds(thresholds)
        due = op.get("custom_buildup_due_round", track["buildup_due_round"] if track else None)
        optional_round(due, "custom buildup review round")
        if due is not None and (round_number is None or due <= round_number):
            raise schema.ValidationError("Enter a future buildup review round, or leave it unset")
    points = (track["buildup"] if track else 0) + amount
    tier = max(track["severity"] if track else 0, severity(points, thresholds))
    active_due = op.get("active_due_round", track["active_due_round"] if track else None)
    return {"id": op["status_id"], "name": op["name"], "source": op["source"], "mode": mode,
            "visibility": op["visibility"], "buildup": points, "severity": tier, "thresholds": thresholds,
            "buildup_due_round": due, "active_due_round": active_due, "clock_review": False,
            "effect": op.get("effect", track["effect"] if track else None)}


def edit_track(token, track, operation):
    schema.fields(operation, "status edit operation", {"type", "token_id", "status_id", "kind", "reason", "dm_confirmed"},
                  {"amount", "visibility", "buildup_due_round", "active_due_round"})
    if track is None:
        raise schema.ValidationError("No status with that ID on this combatant")
    kind = operation["kind"]
    if kind not in EDIT_KINDS:
        raise schema.ValidationError("Unknown status edit")
    options = {"reduce": {"amount"}, "set_visibility": {"visibility"},
               "set_clocks": {"buildup_due_round", "active_due_round"}}.get(kind, set())
    present = operation.keys() & {"amount", "visibility", "buildup_due_round", "active_due_round"}
    if (not present <= options or kind in ("reduce", "set_visibility") and present != options
            or kind == "set_clocks" and not present):
        raise schema.ValidationError("Status edit fields do not match the requested edit")
    if kind == "remove":
        return None
    result = deepcopy(track)
    if kind in ("reduce", "ally_counter"):
        thresholds = default_thresholds(token) if track["mode"] == "default" else track["thresholds"]
        if kind == "ally_counter":
            if track["mode"] != "default" or track["severity"] == 0:
                raise schema.ValidationError("An ordinary ally counter requires an eligible active default status")
            amount = thresholds["standard"] * (.5 if track["severity"] == 1 else .25)
        else:
            amount = operation["amount"]
        schema.number(amount, "status reduction", .000001, MAX_POINTS)
        if track["buildup"] <= 0:
            raise schema.ValidationError("No tracked buildup remains; judge the active effect separately")
        result["buildup"] = max(0, track["buildup"] - amount)
        result["thresholds"] = thresholds
        result["severity"] = min(track["severity"], severity(result["buildup"], thresholds))
    elif kind == "clear_buildup":
        result["buildup"] = 0
    elif kind == "end_effect":
        result["severity"] = 0
    elif kind == "set_visibility":
        result["visibility"] = operation["visibility"]
    elif kind == "set_clocks":
        if track["clock_review"] and any(track[name] is not None and name not in present
                                         for name in ("buildup_due_round", "active_due_round")):
            raise schema.ValidationError("Review both carried status clocks")
        result["clock_review"] = False
        for name in present:
            result[name] = operation[name]
        return result
    if result["buildup"] == 0:
        result["buildup_due_round"] = None
    if result["severity"] == 0:
        result["active_due_round"] = None
    if result["buildup_due_round"] is None and result["active_due_round"] is None:
        result["clock_review"] = False
    return result


def apply(state, operation, path):
    from ..operations import require_record
    schema.require_capability(state, "status_buildup")
    if operation.get("dm_confirmed") is not True:
        raise schema.ValidationError("Explicit DM confirmation required for status changes")
    token = require_record(state["tokens"], operation.get("token_id"), "token", path)
    if token.get("kind") == "object":
        raise schema.ValidationError("Use a character token for status buildup")
    key = operation.get("status_id")
    identifier(key)
    schema.text(operation.get("reason"), "status ruling", 500)
    tracks = token.get("mystaria_statuses", [])
    track = next((t for t in tracks if t["id"] == key), None)
    from .advanced_status import guard_generic
    guard_generic(token,operation,track)
    if operation["type"]=="apply_mystaria_status":
        keys={key,str(operation.get("name","")).strip().casefold()}
        if ("toxicity" in keys and "mystaria_toxicity" in token
                or keys & {"hex","hexed"} and "mystaria_hex" in token
                or any(t["profile"] in keys for t in token.get("mystaria_psychic",[]))):
            raise schema.ValidationError("Use the managed status exception, not a duplicate manual status")
    if track and track.get("environmental_burial") and not (operation["type"] == "edit_mystaria_status" and operation.get("kind") == "set_visibility"):
        raise schema.ValidationError("Use dedicated Burial reduction/Break operations; ordinary clocks/spell buildup do not clear debris")
    if operation["type"] == "apply_mystaria_status" and (key == "buried" or str(operation.get("name","")).strip().casefold() == "buried"):
        raise schema.ValidationError("Use dedicated environmental Burial application")
    if operation["type"] == "apply_mystaria_status":
        after = add_contact(state, token, track, operation)
        kind = "apply"
    else:
        after = edit_track(token, track, operation)
        kind = operation["kind"]
    from .named_status import sync_tier
    sync_tier(state, token, track, after)
    updated = [t if t["id"] != key else after for t in tracks] if track else tracks + [after]
    updated = [t for t in updated if t is not None]
    validate_tracks(updated, "updated status tracks")
    token["mystaria_statuses"] = updated
    record(state, token, key, kind, operation["reason"], track, after)


def record(state, token, key, kind, reason, before, after, **detail):
    events = state.get("mystaria_status_log", [])
    sequence = events[-1]["sequence"] + 1 if events else 1
    event = {"sequence": sequence, "round": state["combat"]["round"], "token_id": token["id"], "status_id": key,
             "kind": kind, "reason": reason, "before": deepcopy(before), "after": deepcopy(after), **deepcopy(detail)}
    state["mystaria_status_log"] = (events + [event])[-MAX_LOG:]


def player_badges(token):
    from .exception_summary import badges
    return badges(token,public=True)+[{"name": "Deafened" if (t.get("advanced_effect") or {}).get("deafened") else f"{t['name']} {'I' if t['severity'] == 1 else 'II'}", "icon": "sparkle"}
            for t in token.get("mystaria_statuses", []) if t["severity"] and t["visibility"] == "player"]


def review_carried_clocks(state, next_combat):
    previous = state["combat"]["round"]
    current = next_combat["round"]
    if previous is None or current is not None and current >= previous:
        return
    for token in state["tokens"]:
        for track in token.get("mystaria_statuses", []):
            if track["buildup_due_round"] is not None or track["active_due_round"] is not None:
                track["clock_review"] = True
