"""Confirmed falling damage and HP-related Hero knockout/recovery (Codex C8)."""
from copy import deepcopy
from decimal import Decimal, ROUND_FLOOR

from .. import schema
from . import direct_attack, resources

FALL = "resolve_mystaria_fall"
KNOCKOUT = "record_mystaria_hp_knockout"
RECOVER = "recover_mystaria_hp_knockout"
REST = "reset_mystaria_knockout_count"
OP_TYPES = frozenset({FALL, KNOCKOUT, RECOVER, REST})
MAX_LOG = 128
LIMIT = resources.MAX_RESOURCE
KO_LABEL = "HP knockout (unconscious)"
FALL_KO_LABEL = "HP knockout (unconscious and helpless)"


def calculate_fall(feet, deep_water):
    schema.number(feet, "effective uncontrolled fall (ft)", 0, LIMIT)
    if type(deep_water) is not bool:
        raise schema.ValidationError("Confirm whether the landing is in sufficiently deep water")
    distance = Decimal(str(feet))
    uncapped = 3 * max(Decimal(0), distance - 10)
    capped = min(Decimal(1500), uncapped)
    reduction = 100 if deep_water else 0
    damage = int(max(Decimal(0), capped - reduction).to_integral_value(rounding=ROUND_FLOOR))
    return {"effective_uncontrolled_ft": feet, "raw_damage": float(uncapped), "capped_damage": float(capped),
            "water_reduction": reduction, "damage": damage}


def snapshot(token):
    r = token.get("mystaria_resources") or resources.blank_resources()
    return {**direct_attack.resource_snapshot(token), "health_max": token.get("hp", {}).get("max"),
            "knockout_count": r["knockout_count"], "unconscious": r["unconscious"],
            "unconscious_hours_remaining": r["unconscious_hours_remaining"],
            "hp_knockout": r.get("hp_knockout", False)}


def validate_input(kind, inputs):
    if kind == FALL:
        schema.fields(inputs, "fall inputs", {"uncontrolled_ft", "deep_water", "damage_mode"})
        if inputs["damage_mode"] not in ("automatic", "manual"):
            raise schema.ValidationError("Choose automatic routing or DM-adjudicated fall")
        calculate_fall(inputs["uncontrolled_ft"], inputs["deep_water"])
    elif kind == KNOCKOUT:
        schema.fields(inputs, "HP knockout inputs", {"alive_confirmed"})
        if inputs["alive_confirmed"] is not True:
            raise schema.ValidationError("DM must confirm actual HP-related defeat and survival")
    elif kind == RECOVER:
        schema.fields(inputs, "HP knockout recovery inputs", {"elapsed_hours", "healing_hp", "alive_confirmed"})
        schema.number(inputs["elapsed_hours"], "elapsed knockout hours", 0, LIMIT)
        schema.integer(inputs["healing_hp"], "actual ordinary HP healing", 0, LIMIT)
        if inputs["alive_confirmed"] is not True:
            raise schema.ValidationError("Confirm survival and eligibility for HP-knockout recovery")
    elif kind == REST:
        schema.fields(inputs, "rest inputs", {"qualifying_long_rest"})
        if inputs["qualifying_long_rest"] is not True:
            raise schema.ValidationError("Confirm the completed qualifying long rest")
    else:
        raise schema.ValidationError("Unknown fall/recovery operation")


def condition_name(condition):
    return condition if isinstance(condition, str) else condition["name"]


def conditions_for_ko(token, falling):
    current = deepcopy(token.get("conditions", []))
    names = {condition_name(c).strip().casefold() for c in current}
    if falling and "prone" not in names:
        current.append({"name": "Prone", "icon": "prone"})
    current.append({"name": FALL_KO_LABEL if falling else KO_LABEL})
    return current


def write_resources(state, target, hp, r, reason, path, conditions=None):
    resources.apply(state, {"type":"set_mystaria_resources", "token_id":target["id"], "hp":hp,
                           "resources":r, "reason":reason, "dm_confirmed":True}, path)
    if conditions is not None:
        from ..operations import apply_operation
        apply_operation(state, {"type":"set_token_properties","token_id":target["id"],
                                "properties":{"conditions":conditions},"dm_confirmed":True}, path)


def knockout(r):
    if r["knockout_count"] is None or r["knockout_count"] >= LIMIT:
        raise schema.ValidationError("Record the actual prior HP-related knockout count since qualifying long rest")
    if r["unconscious"] is not False or r.get("hp_knockout", False):
        raise schema.ValidationError("Confirm the Hero is conscious before recording a new HP-related knockout")
    r["knockout_count"] += 1
    r["hp_knockout"] = True
    r["unconscious"] = True
    r["unconscious_hours_remaining"] = 1 if r["knockout_count"] == 1 else 8


def fall_route(target, damage):
    r = target.get("mystaria_resources") or resources.blank_resources()
    hp, guard = target.get("hp", {}), r["shimmer"]
    maximum, current = hp.get("max"), hp.get("current")
    if not damage:
        return "no_damage", "No HP damage after controlled descent/cushioning and water"
    if r["unconscious"] is True:
        return "dm_ruling", "A further impact on an unconscious character requires DM adjudication of survival"
    intact = (r["qualifying_hero"] is True and maximum is not None and maximum > 0
              and current is not None and 0 < current <= maximum
              and guard["state"] == "dormant" and guard["max"] == maximum
              and guard["current"] == maximum)
    if intact and (damage >= maximum or damage >= resources.threshold(target)):
        if r["knockout_count"] is None or r["knockout_count"] >= LIMIT or r["unconscious"] is not False:
            return "dm_ruling", "Fall-induced Break requires the known prior HP-knockout count and conscious state"
        return "fall_break", "Fall-specific dormant Guard rescue: survive at zero ordinary HP, lose reserve, prone and knocked out"
    return direct_attack.routing(target, damage, emergency_break=False)


def apply(state, operation, path, *, preview):
    from ..operations import require_record
    schema.require_capability(state, "fall_and_recovery")
    common = {"type", "token_id", "reason", "dm_confirmed", "inputs"}
    schema.fields(operation, path, common)
    if operation["dm_confirmed"] is not True:
        raise schema.ValidationError("Explicit DM confirmation required")
    reason = operation["reason"]
    schema.text(reason, "DM fall/recovery adjudication", 500)
    kind, inputs = operation["type"], operation["inputs"]
    validate_input(kind, inputs)
    target = require_record(state["tokens"], operation["token_id"], "token", path)
    if target.get("kind","character") != "character":
        raise schema.ValidationError("Resolve character falls here; object impacts require DM adjudication")
    before = snapshot(target)
    r = deepcopy(target.get("mystaria_resources") or resources.blank_resources())
    hp = deepcopy(target.get("hp") or {"current":None,"max":None})
    detail = {}
    awaiting = False
    if kind == FALL:
        detail = calculate_fall(inputs["uncontrolled_ft"], inputs["deep_water"])
        damage = detail["damage"]
        route, note = fall_route(target, damage)
        if inputs["damage_mode"] == "manual":
            route, note = "manual", "DM records calculation only; separately adjudicate actual impact, resources and conditions"
        elif route == "dm_ruling":
            if not preview:
                raise schema.ValidationError(note)
            awaiting = True
        elif route == "fall_break":
            knockout(r)
            r["shimmer"].update(current=0,state="broken")
            r["break_hours_remaining"] = 24
            hp["current"] = 0
            write_resources(state,target,hp,r,reason,path,conditions_for_ko(target,True))
        else:
            direct_attack.apply_route(state,target,damage,route,reason,path)
    elif kind == KNOCKOUT:
        guard = r["shimmer"]
        if (r["qualifying_hero"] is not True or hp["max"] is None or hp["max"] <= 0 or hp["current"] != 0
                or guard["state"] not in ("active","broken") or guard["current"] != 0 or guard["max"] != hp["max"]):
            raise schema.ValidationError("Confirm actual Hero HP defeat after all Shimmer protection is exhausted; zero ordinary HP alone is not knockout")
        knockout(r)
        write_resources(state,target,hp,r,reason,path,conditions_for_ko(target,False))
        route,note = "hp_knockout", "DM-confirmed surviving HP-related defeat; start knockout clock"
    elif kind == RECOVER:
        if (not r.get("hp_knockout") or r["qualifying_hero"] is not True or r["unconscious"] is not True
                or not r["knockout_count"] or r["unconscious_hours_remaining"] is None
                or hp["max"] is None or hp["max"] <= 0 or hp["current"] is None or hp["current"] < 0):
            raise schema.ValidationError("Recovery requires a tracked HP-related Hero knockout, known count, clock and Health")
        remaining = max(Decimal(0), Decimal(str(r["unconscious_hours_remaining"])) - Decimal(str(inputs["elapsed_hours"])))
        healing = min(inputs["healing_hp"],hp["max"]-hp["current"])
        hp["current"] += healing
        early = (hp["max"]+3)//4
        floor = (hp["max"]+9)//10
        natural = remaining == 0
        first_early = r["knockout_count"] == 1 and hp["current"] >= early
        if natural:
            hp["current"] = max(hp["current"],floor)
        awake = natural or first_early
        r["unconscious_hours_remaining"] = 0 if awake else float(remaining)
        conditions = None
        if awake:
            r["unconscious"] = False
            r["hp_knockout"] = False
            conditions = [c for c in target.get("conditions",[]) if condition_name(c) not in (KO_LABEL,FALL_KO_LABEL)]
        detail = {"healing_applied":healing, "first_wake_threshold":early, "natural_wake_floor":floor}
        route = "natural_wake" if natural else "early_wake" if first_early else "knockout_continues"
        note = "Natural awakening floor applied" if natural else "First knockout healing threshold reached" if first_early else "Healing retained; knockout clock continues"
        write_resources(state,target,hp,r,reason,path,conditions)
    else:
        if r["qualifying_hero"] is not True or r["unconscious"] is not False or r.get("hp_knockout"):
            raise schema.ValidationError("Qualifying long rest must be confirmed for a conscious Hero; unconscious time is not rest")
        r["knockout_count"] = 0
        write_resources(state,target,hp,r,reason,path)
        route,note = "count_reset", "Qualifying long rest resets count only; Shimmer, healing and mana rest effects remain independent"
    old = state.get("mystaria_recovery_log",[])
    seq = old[-1]["sequence"]+1 if old else 1
    schema.integer(seq,"recovery receipt sequence",1,schema.MAX_REVISION)
    receipt = {"sequence":seq,"round":state["combat"]["round"],"token_id":target["id"],"type":kind,
               "inputs":deepcopy(inputs),"calculation":detail,"route":route,"note":note,"reason":reason,
               "before":before,"after":snapshot(target),"awaiting_ruling":awaiting}
    state["mystaria_recovery_log"] = (old+[receipt])[-MAX_LOG:]


def validate_log(log):
    previous=0
    for i, entry in schema.items(log,"Mystaria fall/recovery receipts",MAX_LOG):
        path=f"recovery receipt[{i}]"
        schema.fields(entry,path,{"sequence","round","token_id","type","inputs","calculation","route","note","reason","before","after","awaiting_ruling"})
        schema.integer(entry["sequence"],path,previous+1,schema.MAX_REVISION)
        previous=entry["sequence"]
        if entry["round"] is not None:
            schema.integer(entry["round"],path,1,schema.MAX_REVISION)
        schema.identifier(entry["token_id"],path)
        validate_input(entry["type"],entry["inputs"])
        if entry["type"] == FALL:
            if entry["calculation"] != calculate_fall(entry["inputs"]["uncontrolled_ft"],entry["inputs"]["deep_water"]):
                raise schema.ValidationError("Fall calculation receipt disagrees with inputs")
            if entry["route"] not in (*direct_attack.ROUTES,"fall_break","manual") or entry["route"] == "emergency_break":
                raise schema.ValidationError("Invalid fall route")
        elif entry["type"] == RECOVER:
            detail = entry["calculation"]
            schema.fields(detail,path,{"healing_applied","first_wake_threshold","natural_wake_floor"})
            for value in detail.values():
                schema.integer(value,path,0,LIMIT)
            if entry["route"] not in ("natural_wake","early_wake","knockout_continues"):
                raise schema.ValidationError("Invalid recovery route")
        elif entry["calculation"] != {} or entry["route"] != ("hp_knockout" if entry["type"]==KNOCKOUT else "count_reset"):
            raise schema.ValidationError("Invalid knockout/rest receipt")
        if type(entry["awaiting_ruling"]) is not bool or entry["awaiting_ruling"] != (entry["route"]=="dm_ruling"):
            raise schema.ValidationError("Invalid fall ruling flag")
        for field in ("reason","note"):
            schema.text(entry[field],path,500)
        for field in ("before","after"):
            r = entry[field]
            schema.fields(r,path,{"health","health_max","shimmer","guard_state","break_hours_remaining",
                                  "knockout_count","unconscious","unconscious_hours_remaining","hp_knockout"})
            for key in ("health","health_max","shimmer","knockout_count"):
                if r[key] is not None:
                    schema.integer(r[key],path,-LIMIT if key=="health" else 0,LIMIT)
            for key in ("break_hours_remaining","unconscious_hours_remaining"):
                if r[key] is not None:
                    schema.number(r[key],path,0,LIMIT)
            resources.nullable_bool(r["unconscious"],path)
            if type(r["hp_knockout"]) is not bool or r["guard_state"] not in resources.GUARD_STATES:
                raise schema.ValidationError("Invalid recovery snapshot")
