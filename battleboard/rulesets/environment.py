"""Reviewed fictional falling-object and collapse impact calculations.

Use only Codex C8 gameplay values. Geometry, natural impact magnitude,
actual escape/cover, actual debris restraint and sequencing remain DM decisions.
"""
from copy import deepcopy
from math import floor

from .. import schema
from . import actions, burial, direct_attack, named_status, recovery, resources

OP = "resolve_mystaria_environmental_impact"
MAX_TARGETS = 50
MAX_LOG = 128
LIMIT = resources.MAX_RESOURCE
MODES = ("aimed_individual","aimed_area","natural_area")
OUTCOMES = ("full","miss","escape","cover","strong_cover")


def drop_band(height):
    schema.number(height,"actual gameplay falling distance (ft)",10,LIMIT)
    return (4,-4) if height>=510 else (2,-2) if height>=250 else (1,0)


def calculate(inputs, commitment=None):
    schema.fields(inputs,"environmental impact",{"mode","fall_ft","surface_ar","object_deep_water",
                  "attack_bonus","hazard_dc","damage_mode","targets"})
    mode=inputs["mode"]
    if mode not in MODES or inputs["damage_mode"] not in ("automatic","manual"):
        raise schema.ValidationError("Choose aimed individual/area or natural area and a damage mode")
    aimed=mode!="natural_area"
    mult=penalty=commitment_penalty=None
    object_fall=None
    raw=None
    dc=None
    if aimed:
        mult,penalty=drop_band(inputs["fall_ft"])
        schema.number(inputs["surface_ar"],"actual colliding surface AR",0,LIMIT)
        schema.number(inputs["attack_bonus"],"applicable Attack before drop and commitment",-LIMIT,LIMIT)
        if inputs["hazard_dc"] is not None:
            raise schema.ValidationError("Only natural collapse uses a DM hazard DC")
        commitment_penalty=actions.attack_modifier(commitment)
        raw=max(20,2*inputs["surface_ar"])*mult
        object_fall=recovery.calculate_fall(inputs["fall_ft"],inputs["object_deep_water"])
        if mode=="aimed_area":
            dc=10+inputs["attack_bonus"]+penalty+commitment_penalty
    else:
        if commitment is not None or any(inputs[k] is not None for k in ("fall_ft","surface_ar","object_deep_water","attack_bonus")):
            raise schema.ValidationError("Natural hazard needs actual adjudicated raw impact, not high-velocity aimed-drop assumptions")
        schema.number(inputs["hazard_dc"],"DM-set hazard DC",-LIMIT,LIMIT)
        dc=inputs["hazard_dc"]
    seen=set()
    rows=[]
    for _,target in schema.items(inputs["targets"],"impact victims",MAX_TARGETS):
        schema.fields(target,"impact victim",{"token_id","d20","defense","net_pressure","can_check","armor",
                      "natural_raw_damage","outcome","debris","eligibility"})
        key=target["token_id"]
        schema.identifier(key,"impact target")
        if key in seen:
            raise schema.ValidationError("One qualifying impact check per distinct affected creature")
        seen.add(key)
        schema.text(target["eligibility"],"DM actual geometry, defense and clearance ruling",500)
        if type(target["can_check"]) is not bool or target["outcome"] not in OUTCOMES:
            raise schema.ValidationError("Confirm check eligibility and actual outcome")
        schema.number(target["armor"],"applicable target AR",0,LIMIT)
        if aimed:
            if target["natural_raw_damage"] is not None:
                raise schema.ValidationError("Only natural collapse has DM-specified raw damage per victim")
            target_raw=raw
        else:
            schema.number(target["natural_raw_damage"],"DM-adjudicated natural hazard raw impact",0,LIMIT*8)
            target_raw=target["natural_raw_damage"]
        total=defense=effective_pressure=None
        success=False
        outcome=target["outcome"]
        if mode=="aimed_individual" and not target["can_check"]:
            raise schema.ValidationError("Individual aimed drop requires a direct attack roll")
        if target["can_check"]:
            schema.integer(target["d20"],"actual d20",1,20)
            schema.number(target["defense"],"pre-Pressure Agility or Reflex",-LIMIT,LIMIT)
            schema.integer(target["net_pressure"],"DM net Pressure",0,LIMIT)
            effective_pressure=min(3,target["net_pressure"])
            adjusted=target["defense"]-2*effective_pressure
            if mode=="aimed_individual":
                total=target["d20"]+inputs["attack_bonus"]+penalty+commitment_penalty
                defense=10+adjusted
                success=actions.attack_hits(target["d20"],total,defense)
                if outcome != ("full" if success else "miss"):
                    raise schema.ValidationError("Individual drop hit/miss conflicts with its actual attack check")
            else:
                total=target["d20"]+adjusted
                defense=dc
                # Canon explicitly uses d20 + Reflex >= DC; not direct-attack natural-1/20 rules.
                success=total>=defense
                if outcome=="miss" or not success and outcome!="full":
                    raise schema.ValidationError("Failed area avoidance receives full applicable consequences")
        else:
            if any(target[k] is not None for k in ("d20","defense","net_pressure")) or outcome!="full":
                raise schema.ValidationError("Ineligible area avoidance must record no roll and full applicable impact")
            defense=dc
        protection={"full":1,"miss":0,"escape":0,"cover":.5,"strong_cover":0}[outcome]
        after_armor=max(0,target_raw-target["armor"])
        damage=floor(after_armor*protection)
        debris=target["debris"]
        buried=0
        if debris is not None:
            schema.fields(debris,"actual trapping debris",{"scale","density"})
            buried=burial.buildup(debris["scale"],debris["density"],"escape" if outcome=="miss" else outcome)
        rows.append({"token_id":key,"check_total":total,"check_defense":defense,"success":success,
                     "effective_pressure":effective_pressure,"outcome":outcome,"raw_damage":target_raw,
                     "after_armor":after_armor,"damage":damage,"burial_buildup":buried})
    if not rows or mode=="aimed_individual" and len(rows)!=1:
        raise schema.ValidationError("Individual drop requires one victim; an area needs at least one affected creature")
    return {"mode":mode,"velocity_multiplier":mult,"velocity_attack_penalty":penalty,
            "commitment_attack_penalty":commitment_penalty,"falling_object_fall":object_fall,"target_results":rows}


def apply(state,op,path,*,preview):
    from ..operations import require_record
    schema.require_capability(state,"environmental_impacts")
    schema.fields(op,path,{"type","actor_token_id","action_id","falling_token_id","inputs","reason","dm_confirmed"})
    if op["dm_confirmed"] is not True:
        raise schema.ValidationError("Explicit DM review required for environmental impact")
    schema.text(op["reason"],"actual impact origin, geometry and DM adjudication",500)
    inputs=op["inputs"]
    if not isinstance(inputs,dict):
        raise schema.ValidationError("Impact inputs must be an object")
    mode=inputs.get("mode")
    turn=action=None
    if mode in ("aimed_individual","aimed_area"):
        turn,action=actions.committed_offense(state,op["actor_token_id"],op["action_id"])
    elif op["actor_token_id"] is not None or op["action_id"] is not None:
        raise schema.ValidationError("Natural collapse does not consume an offensive action; no attacker or action ID")
    falling=op["falling_token_id"]
    if falling is not None:
        require_record(state["tokens"],falling,"actual falling object/creature",path)
    math=calculate(inputs,action["kind"] if action else None)
    resolved=[]
    blocked=False
    for target,row in zip(inputs["targets"],math["target_results"]):
        victim=require_record(state["tokens"],target["token_id"],"impact victim",path)
        if victim.get("kind","character")!="character" or victim["id"]==falling:
            raise schema.ValidationError("Choose distinct struck creatures; falling participant receives separate fall damage")
        if mode=="aimed_individual" and victim["id"]==op["actor_token_id"]:
            raise schema.ValidationError("Use a separate environmental adjudication for an individual self-impact")
        if mode!="aimed_individual":
            if target["can_check"] and (victim.get("mystaria_resources") or {}).get("unconscious") is True:
                raise schema.ValidationError("An unconscious victim cannot take an ordinary active Reflex avoidance check")
            if row["outcome"]=="escape" and named_status.restrictions(victim)["incapacitated"]:
                raise schema.ValidationError("An incapacitated victim cannot freely move to escape the footprint")
        if inputs["damage_mode"]=="manual":
            route,note="manual","DM records calculation only; actual damage and restraint adjudicated separately"
        elif row["damage"] and (victim.get("mystaria_resources") or {}).get("unconscious") is True:
            route,note="dm_ruling","Further impact on an unconscious creature requires survival adjudication"
        else:
            route,note=direct_attack.routing(victim,row["damage"])
        blocked=blocked or route=="dm_ruling"
        resolved.append({"token_id":victim["id"],"route":route,"note":note,
                         "before":direct_attack.resource_snapshot(victim)})
    if blocked and not preview:
        raise schema.ValidationError("Impact has unresolved damage routing; review every victim before applying")
    if not blocked:
        if inputs["damage_mode"]=="automatic":
            for row,result in zip(math["target_results"],resolved):
                victim=require_record(state["tokens"],row["token_id"],"impact victim",path)
                direct_attack.apply_route(state,victim,row["damage"],result["route"],op["reason"],path)
        if action:
            actions.apply(state,{"type":"transition_mystaria_action","token_id":turn["token_id"],"action_id":action["id"],
                                 "status":"resolved","reason":op["reason"],"dm_confirmed":True},path)
    for result in resolved:
        result["after"]=direct_attack.resource_snapshot(require_record(state["tokens"],result["token_id"],"impact victim",path))
    old=state.get("mystaria_impact_log",[])
    sequence=old[-1]["sequence"]+1 if old else 1
    schema.integer(sequence,"impact receipt sequence",1,schema.MAX_REVISION)
    entry={"sequence":sequence,"round":state["combat"]["round"],"actor_token_id":op["actor_token_id"],
           "action_id":op["action_id"],"falling_token_id":falling,"commitment":action["kind"] if action else None,
           "inputs":deepcopy(inputs),"calculation":math,"routes":resolved,"awaiting_ruling":blocked,"reason":op["reason"]}
    state["mystaria_impact_log"]=(old+[entry])[-MAX_LOG:]


def validate_log(log):
    previous=0
    for _,e in schema.items(log,"environmental impact receipts",MAX_LOG):
        schema.fields(e,"impact receipt",{"sequence","round","actor_token_id","action_id","falling_token_id","commitment",
                      "inputs","calculation","routes","awaiting_ruling","reason"})
        schema.integer(e["sequence"],"impact sequence",previous+1,schema.MAX_REVISION)
        previous=e["sequence"]
        if e["round"] is not None:
            schema.integer(e["round"],"impact round",1,schema.MAX_REVISION)
        for field in ("actor_token_id","action_id","falling_token_id"):
            if e[field] is not None:
                schema.identifier(e[field],field)
        if e["calculation"]!=calculate(e["inputs"],e["commitment"]):
            raise schema.ValidationError("Impact receipt calculation does not match supplied values")
        schema.text(e["reason"],"impact receipt reason",500)
        if not isinstance(e["routes"],list) or len(e["routes"])!=len(e["calculation"]["target_results"]):
            raise schema.ValidationError("Impact receipt route count differs from victims")
        for r,row in zip(e["routes"],e["calculation"]["target_results"]):
            schema.fields(r,"impact route",{"token_id","route","note","before","after"})
            if r["token_id"]!=row["token_id"] or r["route"] not in (*direct_attack.ROUTES,"manual"):
                raise schema.ValidationError("Invalid impact routing receipt")
            schema.text(r["note"],"impact route note",500)
            for when in ("before","after"):
                state=r[when]
                schema.fields(state,"impact resources",{"health","shimmer","guard_state","break_hours_remaining"})
                for field in ("health","shimmer"):
                    if state[field] is not None:
                        schema.integer(state[field],field,-LIMIT if field=="health" else 0,LIMIT)
                if state["guard_state"] not in resources.GUARD_STATES:
                    raise schema.ValidationError("Invalid impact reserve state")
                if state["break_hours_remaining"] is not None:
                    schema.number(state["break_hours_remaining"],when,0,LIMIT)
        if type(e["awaiting_ruling"]) is not bool or e["awaiting_ruling"]!=any(r["route"]=="dm_ruling" for r in e["routes"]):
            raise schema.ValidationError("Impact ruling flag contradicts routes")
