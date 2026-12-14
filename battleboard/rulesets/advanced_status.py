"""Reviewed current HP/d20 Erosion, Lightning and Sonic status exceptions.

All contact, delivery, action/medium requirements and open timing are confirmed
by the DM. The numerical status resolver never overwrites base statistics.
"""
from copy import deepcopy

from .. import schema
from . import statuses

OP = "update_mystaria_advanced_status"
PROFILES = ("erosion","lightning","sonic")
NAMES = {"erosion":"Erosion","lightning":"Lightning","sonic":"Sonic"}
REVIEW_MODES = ("defer","loss","loss_manual","no_loss","blocked","manual")
MAX_REVIEWS = 1000


def find(token,profile):
    return next((t for t in token.get("mystaria_statuses",[])
                 if (t.get("advanced_effect") or {}).get("profile")==profile),None)


def matching(token,profile):
    matches=[t for t in token.get("mystaria_statuses",[]) if matches_profile(t,profile)]
    if len(matches)>1:
        raise schema.ValidationError("Reconcile duplicate status tracks before applying a managed effect")
    return matches[0] if matches else None


def matches_profile(t,profile):
    return (t["id"]==profile or t["name"].strip().casefold()==profile
            or (t.get("advanced_effect") or {}).get("profile")==profile
            or (t.get("named_effect") or {}).get("profile")==profile)


def guard_generic(token,op,track):
    if track and "advanced_effect" in track:
        raise schema.ValidationError("Use Advanced Status controls for this managed status; generic edits cannot bypass its lifecycle")
    if op["type"]=="apply_mystaria_status":
        for profile in PROFILES:
            if find(token,profile) is not None and (op["status_id"]==profile or str(op.get("name","")).strip().casefold()==profile):
                raise schema.ValidationError("Use the existing managed status, not a duplicate generic pool")


def metadata(profile):
    return {"profile":profile,"turns_remaining":0,"deafened":False,"loss_recorded":False,"reviews":[]}


def validate(track):
    m=track["advanced_effect"]
    schema.fields(m,"managed advanced effect",{"profile","turns_remaining","deafened","loss_recorded","reviews"})
    profile=m["profile"]
    if profile not in PROFILES or track["mode"]!="default" or track["id"]!=profile or track["name"]!=NAMES[profile]:
        raise schema.ValidationError("Invalid managed advanced status identity")
    if track["thresholds"]["advanced"]!=2*track["thresholds"]["standard"] or "named_effect" in track or "environmental_burial" in track:
        raise schema.ValidationError("Managed elemental effects have current unified 1×/2× thresholds")
    schema.integer(m["turns_remaining"],"remaining reviewed affected turns",0,3 if profile=="lightning" else 1 if profile=="sonic" else 0)
    if type(m["deafened"]) is not bool or m["deafened"] and profile!="sonic":
        raise schema.ValidationError("Only Sonic has persistent Deafened")
    if type(m["loss_recorded"]) is not bool or m["loss_recorded"] and profile!="lightning":
        raise schema.ValidationError("Only standard Lightning records lost actions")
    keys=set();uncompleted=0
    for _,r in schema.items(m["reviews"],"affected turn reviews",MAX_REVIEWS):
        schema.fields(r,"affected turn review",{"round","mode","complete"})
        schema.integer(r["round"],"affected round",1,schema.MAX_REVISION)
        if (r["round"] in keys or r["mode"] not in REVIEW_MODES or type(r["complete"]) is not bool):
            raise schema.ValidationError("Invalid or duplicate affected-turn review")
        keys.add(r["round"]);uncompleted+=not r["complete"]
        if (profile=="erosion" or profile=="sonic" and r["mode"] not in ("defer","blocked")
                or profile=="lightning" and r["mode"] not in REVIEW_MODES):
            raise schema.ValidationError("Invalid status-specific review")
    if uncompleted>1 or uncompleted and not m["turns_remaining"]:
        raise schema.ValidationError("Unfinished review requires one live timed condition")
    if profile=="lightning":
        if m["turns_remaining"]:
            if track["severity"]==1 and any(r["mode"] not in ("defer","loss","loss_manual","no_loss") for r in m["reviews"]) or track["severity"]==2 and (m["loss_recorded"] or any(r["mode"] not in ("defer","blocked","manual") for r in m["reviews"])):
                raise schema.ValidationError("Lightning reviewed modes must match its triggered severity")
            if track["severity"] not in (1,2) or track["buildup"]!=0 or track["active_due_round"] is not None:
                raise schema.ValidationError("Triggered Lightning has separate three-turn clock and zero buildup")
        elif track["severity"]!=0:
            raise schema.ValidationError("Lightning severity is active only during its triggered clock")
    if profile=="sonic":
        if bool(m["deafened"] or m["turns_remaining"])!=(track["severity"]==2):
            raise schema.ValidationError("Sonic tracks independent Stun and persistent Deafened")
        if (m["deafened"] or m["turns_remaining"]) and track["active_due_round"] is not None:
            raise schema.ValidationError("Deafened does not expire by an ordinary status clock")


def replace(state,token,before,after,kind,reason,**detail):
    tracks=token.get("mystaria_statuses",[])
    updated=[after if before is not None and t["id"]==before["id"] else t for t in tracks]
    if before is None and after is not None:updated.append(after)
    updated=[t for t in updated if t is not None]
    statuses.validate_tracks(updated,"updated status tracks")
    token["mystaria_statuses"]=updated
    key=(after or before)["id"]
    statuses.record(state,token,key,kind,reason,before,after,**detail)


def contact(state,token,profile,application,source,visibility,reason,path):
    old=matching(token,profile)
    if old and "advanced_effect" not in old:
        raise schema.ValidationError("Existing manual status needs explicit DM reconciliation before managed automation")
    m=deepcopy(old["advanced_effect"]) if old else metadata(profile)
    if profile=="sonic" and m["deafened"]:
        raise schema.ValidationError("Deafened by Sonic prevents further Sonic condition, not physical Sonic damage")
    if profile=="sonic" and m["turns_remaining"]:
        raise schema.ValidationError("Review reapplication during a remaining independent Stun manually")
    if profile=="lightning" and m["turns_remaining"]:
        raise schema.ValidationError("Reapplication during triggered Lightning is unresolved; finish or manually adjudicate the existing condition")
    if isinstance(application,dict) and "power" in application and application.get("incapacitating")!=(profile in ("lightning","sonic")):
        raise schema.ValidationError("Use the advanced-incapacitating half Power rule for Sonic/Lightning, not Erosion; or supply the actual reviewed delivered buildup")
    op={"type":"apply_mystaria_status","token_id":token["id"],"status_id":profile,"name":NAMES[profile],
        "source":source,"application":application,"thresholds":None,"visibility":visibility,"reason":reason,"dm_confirmed":True}
    new=statuses.add_contact(state,token,old,op,managed_lightning=(profile=="lightning"))
    if profile=="lightning" and new["severity"]:
        m=metadata(profile)
        m["turns_remaining"]=3
        new.update(buildup=0,buildup_due_round=None,active_due_round=None)
    elif profile=="sonic" and new["severity"]==2:
        m=metadata(profile)
        m.update(turns_remaining=1,deafened=True)
        new["active_due_round"]=None
    new["advanced_effect"]=m
    replace(state,token,old,new,"elemental_apply",reason)
    return new


def er_fraction(token):
    t=find(token,"erosion")
    return (1,.75,.5)[t["severity"]] if t else 1


def sensor_state(token):
    t=find(token,"sonic")
    if t is None or not t["buildup"]:
        return False
    try:
        h=statuses.default_thresholds(token)["standard"]
    except schema.ValidationError:
        return None
    return t["buildup"]>=.5*h


def pressure_contribution(token):
    t=find(token,"sonic")
    if not t:return 0
    m=t["advanced_effect"]
    return 2 if m["deafened"] or t["severity"]==1 or m["turns_remaining"] and t["buildup"]>=t["thresholds"]["standard"] else 0


def reviewed_block(token):
    return any(r["mode"]=="blocked" and not r["complete"] for t in token.get("mystaria_statuses",[])
               for r in (t.get("advanced_effect") or {}).get("reviews",[]))


def timed(token):
    return [t for t in token.get("mystaria_statuses",[]) if (t.get("advanced_effect") or {}).get("turns_remaining",0)>0]


def get_review(track,round_number):
    return next((r for r in track["advanced_effect"]["reviews"] if r["round"]==round_number),None)


def require_turn_review(state,token):
    if state["combat"]["round"] is None or state["combat"]["turn_token_id"]!=token["id"]:
        return
    for t in timed(token):
        r=get_review(t,state["combat"]["round"])
        if r is None:
            raise schema.ValidationError(f"Review {t['name']} timing in Advanced Status before committing actions or paid movement")
        if r["mode"]=="blocked":
            raise schema.ValidationError(f"Reviewed {t['name']} incapacitation prevents ordinary actions/movement")


def summary(token,state=None):
    tracks=[t for t in token.get("mystaria_statuses",[]) if "advanced_effect" in t]
    if not tracks:return None
    fraction=er_fraction(token)
    base=(token.get("mystaria_stats") or {}).get("energy_resistance")
    return {"token_id":token["id"],"erosion_er_multiplier":fraction,"recorded_er":base,
            "er_unrounded_reference":base*fraction if base is not None else None,
            "sonic_pressure_before_counters":pressure_contribution(token),
            "acoustic_sensors_scrambled":sensor_state(token),
            "deafened":bool(find(token,"sonic") and find(token,"sonic")["advanced_effect"]["deafened"]),
            "timed": [{"status_id":t["id"],"severity":t["severity"],"remaining_turns":t["advanced_effect"]["turns_remaining"],
                       "current_review":get_review(t,state["combat"]["round"]) if state is not None and state["combat"]["turn_token_id"]==token["id"] else None}
                      for t in timed(token)]}


def review_turn(state,token,track,inputs,reason):
    from . import actions
    schema.fields(inputs,"status turn review",{"profile","mode","action_id"})
    round_number=state["combat"]["round"]
    if round_number is None or state["combat"]["turn_token_id"]!=token["id"]:
        raise schema.ValidationError("Review only this affected creature's actual current turn")
    m=track["advanced_effect"];profile=m["profile"];mode=inputs["mode"]
    if not m["turns_remaining"] or get_review(track,round_number) is not None:
        raise schema.ValidationError("No pending affected turn or this turn has already been reviewed")
    if len(m["reviews"])>=MAX_REVIEWS:
        raise schema.ValidationError("Affected-turn review ledger full; reconcile before continuing")
    if profile=="sonic":
        allowed=("defer","blocked")
    elif track["severity"]==1:
        allowed=("defer","loss","loss_manual","no_loss")
    elif m["turns_remaining"]==3:
        allowed=("defer","blocked")
    else:
        allowed=("defer","blocked","manual")
    if profile=="lightning" and track["severity"]==1 and mode=="no_loss" and m["turns_remaining"]==1 and not m["loss_recorded"]:
        raise schema.ValidationError("Standard Lightning must record its actual lost action before its three-turn trigger expires")
    if mode not in allowed:
        raise schema.ValidationError("Choose the actual allowed status phase: timing defer, standard Lightning loss/no-loss, Stun, or reviewed subsequent paralysis")
    t=actions.current_turn(state)
    if (t and (t["closed"] or actions.pending(t) or t["hold"] is not None)):
        raise schema.ValidationError("Resolve/cancel pending actions and reactions before reviewing the restriction")
    if mode=="loss":
        actions.forfeit_status_action(state,token["id"],inputs["action_id"],reason)
    elif mode=="loss_manual":
        if t is None:
            raise schema.ValidationError("Adopt the exact current action turn with actual prior forfeiture first")
        action_id=inputs["action_id"]
        if action_id is None:
            if t["prior_actions"]<1:
                raise schema.ValidationError("No prior recorded expenditure to classify as the actual lost action")
        else:
            schema.identifier(action_id,"previously recorded actual forfeiture")
            if not any(a["id"]==action_id and a["kind"] in ("other","status_forfeit") and a["cost"]==1 and a["spent"] and a["status"]=="resolved" for a in t["actions"]):
                raise schema.ValidationError("Reference the exact resolved one-action nonoffensive loss already accounted for")
    elif inputs["action_id"] is not None:
        raise schema.ValidationError("Only actual Lightning action loss has a forfeited action ID")
    new=deepcopy(track)
    new["advanced_effect"]["reviews"].append({"round":round_number,"mode":mode,"complete":False})
    if mode in ("loss","loss_manual"):new["advanced_effect"]["loss_recorded"]=True
    replace(state,token,track,new,"elemental_review",reason)


def finish_turn(state,next_combat):
    old=state["combat"]
    if old["round"] is None or (old["round"],old["turn_token_id"])==(next_combat["round"],next_combat["turn_token_id"]):
        return
    token=next((t for t in state["tokens"] if t["id"]==old["turn_token_id"]),None)
    if token is None:return
    for track in timed(token):
        r=get_review(track,old["round"])
        if r is None:
            # An explicit encounter termination retains the pending condition;
            # ordinary advancement cannot silently skip its required review.
            if next_combat["round"] is None:continue
            raise schema.ValidationError(f"Review {track['name']} affected turn before advancing")
        if r["complete"]:continue
        new=deepcopy(track);m=new["advanced_effect"];report=get_review(new,old["round"])
        report["complete"]=True
        if r["mode"]!="defer":
            m["turns_remaining"]-=1
        if m["turns_remaining"]==0:
            if m["profile"]=="lightning":new["severity"]=0
            elif not m["deafened"]:new["severity"]=min(1,statuses.severity(new["buildup"],new["thresholds"]))
        replace(state,token,track,new,"elemental_turn_end","DM-reviewed affected turn boundary")


def new_combat(state,next_combat):
    if state["combat"]["round"] is not None or next_combat["round"] is None:return
    for token in state["tokens"]:
        for track in list(token.get("mystaria_statuses",[])):
            if "advanced_effect" in track and track["advanced_effect"]["reviews"]:
                new=deepcopy(track);new["advanced_effect"]["reviews"]=[]
                replace(state,token,track,new,"elemental_review","New combat: retain unresolved duration; old turn review IDs cleared")


def transfer(state,token,inputs,reason,path):
    from . import named_status
    schema.fields(inputs,"Erosion transfer",{"destination","delivered_buildup","source","visibility","base_er"})
    dest=inputs["destination"]
    if dest not in ("lightning","freeze"):
        raise schema.ValidationError("Erosion transfers only on qualifying Lightning or Freeze contact")
    old=find(token,"erosion")
    if old is None or old["buildup"]<=0:
        raise schema.ValidationError("No managed accumulated Erosion to consume")
    round_number=state["combat"]["round"]
    if old["clock_review"] or any(old[key] is not None and (round_number is None or round_number>=old[key]) for key in ("buildup_due_round","active_due_round")):
        raise schema.ValidationError("Review current Erosion buildup and active clocks before transferring")
    base=inputs["base_er"]
    if base is not None:schema.number(base,"applicable ER before Erosion",0,statuses.MAX_POINTS)
    delivered=inputs["delivered_buildup"]
    schema.number(delivered,"reviewed delivered buildup before transferred Erosion",.000001,statuses.MAX_POINTS)
    combined=delivered+old["buildup"]
    schema.number(combined,"combined reviewed buildup",.000001,statuses.MAX_POINTS)
    fraction=er_fraction(token)
    receipt={"destination":dest,"transferred":old["buildup"],"delivered_before_transfer":delivered,
             "combined":combined,"er_multiplier":fraction,"base_er":base,"er_unrounded_reference":base*fraction if base is not None else None}
    # Remove source first; engine transaction rolls back if destination fails.
    replace(state,token,old,None,"elemental_transfer",reason,transfer=receipt)
    if dest=="lightning":
        contact(state,token,dest,{"amount":combined},inputs["source"],inputs["visibility"],reason,path)
    else:
        track=matching(token,"freeze")
        if track and track["mode"]!="default":
            raise schema.ValidationError("Review custom Freeze thresholds before transferring")
        ident=track["id"] if track else "freeze"
        name=track["name"] if track else "Freeze"
        statuses.apply(state,{"type":"apply_mystaria_status","token_id":token["id"],"status_id":ident,"name":name,
                              "source":inputs["source"],"application":{"amount":combined},"thresholds":None,
                              "visibility":inputs["visibility"],"reason":reason,"dm_confirmed":True},path)
        updated=matching(token,"freeze")
        if updated["severity"] and "named_effect" not in updated:
            named_status.apply(state,{"type":"set_mystaria_named_effect","token_id":token["id"],"status_id":ident,
                                      "profile":"freeze","part":None,"location":None,"burning_next":None,
                                      "reason":reason,"dm_confirmed":True},path)


def counter(state,token,track,method,data,reason):
    m=track["advanced_effect"];profile=m["profile"]
    if method=="heal_sonic":
        schema.fields(data,"magical hearing recovery",{"profile","remaining_buildup","stun_resolution"})
        if profile!="sonic" or not m["deafened"]:
            raise schema.ValidationError("Only actual Sonic Deafened needs qualifying magical healing")
        # Exact buildup-clearing edge is unresolved. Require the adjudicated
        # residual pool, not an implicit full reset or automatic reactivation.
        thresholds=statuses.default_thresholds(token)
        amount=data["remaining_buildup"]
        schema.number(amount,"reviewed remaining Sonic buildup",0,track["buildup"])
        if amount>=thresholds["advanced"]:
            raise schema.ValidationError("Reconcile remaining buildup below the advanced threshold; no automatic re-trigger on healing")
        new=deepcopy(track);new["thresholds"]=thresholds
        new.update(buildup=amount,severity=statuses.severity(amount,thresholds))
        # The source leaves healing/Stun sequencing open. Record explicit
        # author/DM choice for early healing rather than implying a free clear.
        resolution=data["stun_resolution"]
        if resolution not in ("preserve","end") or not m["turns_remaining"] and resolution!="end":
            raise schema.ValidationError("Confirm whether the independently triggered Stun persists after healing")
        if m["turns_remaining"] and resolution=="preserve":
            new["advanced_effect"]["deafened"]=False
            new["severity"]=2
        else:
            new["advanced_effect"]=metadata(profile)
        if amount==0:new["buildup_due_round"]=None
        replace(state,token,track,new,"elemental_heal",reason)
        return
    if method=="manualize":
        schema.fields(data,"explicit manual reconciliation",{"profile","manual_effect","active_due_round"})
        schema.text(data["manual_effect"],"actual manually adjudicated restrictions and remaining timing",500)
        statuses.optional_round(data["active_due_round"],"manual active review round")
        if not track["severity"] and data["active_due_round"] is not None:
            raise schema.ValidationError("No active effect to assign a manual clock")
        new=deepcopy(track)
        new.pop("advanced_effect")
        new.update(mode="custom",effect=data["manual_effect"],active_due_round=data["active_due_round"])
        # Preserve actual pool, severity and previous buildup clock. The DM
        # explicitly takes responsibility for unresolved remaining effects.
        replace(state,token,track,new,"elemental_counter",reason)
        return
    if method=="remove_inactive":
        schema.fields(data,"inactive record removal",{"profile"})
        if track["buildup"] or track["severity"] or m["turns_remaining"] or m["deafened"]:
            raise schema.ValidationError("Only an empty inactive managed track can be removed")
        replace(state,token,track,None,"elemental_counter",reason)
        return
    if method=="visibility":
        schema.fields(data,"status visibility",{"profile","visibility"})
        op={"kind":"set_visibility","visibility":data["visibility"]}
    elif method=="reduce":
        schema.fields(data,"actual status counter",{"profile","amount"})
        op={"kind":"reduce","amount":data["amount"]}
    elif method=="clear_buildup":
        schema.fields(data,"actual buildup expiry/clear",{"profile"})
        op={"kind":"clear_buildup"}
    elif method=="end_effect":
        schema.fields(data,"reviewed active expiry",{"profile"})
        if m["turns_remaining"] or m["deafened"]:
            raise schema.ValidationError("Triggered Lightning/Stun uses affected turns; Deafened needs magical healing")
        op={"kind":"end_effect"}
    elif method=="clocks":
        schema.fields(data,"reviewed independent clocks",{"profile","buildup_due_round","active_due_round"})
        if (m["turns_remaining"] or m["deafened"]) and data["active_due_round"] is not None:
            raise schema.ValidationError("Timed trigger/Deafened cannot be cleared by generic active clocks")
        op={"kind":"set_clocks","buildup_due_round":data["buildup_due_round"],"active_due_round":data["active_due_round"]}
    else:
        raise schema.ValidationError("Unknown reviewed status counter")
    new=statuses.edit_track(token,track,{"type":"edit_mystaria_status","token_id":token["id"],"status_id":track["id"],
                           **op,"reason":reason,"dm_confirmed":True})
    if m["deafened"] or m["turns_remaining"]:
        new["severity"]=track["severity"]  # buildup removal is not healing/trigger expiry
    replace(state,token,track,new,"elemental_counter",reason)


def apply(state,operation,path):
    from ..operations import require_record
    schema.require_capability(state,"advanced_status_effects")
    schema.fields(operation,path,{"type","token_id","method","inputs","reason","dm_confirmed"})
    if operation["dm_confirmed"] is not True:
        raise schema.ValidationError("Explicit DM confirmation required")
    token=require_record(state["tokens"],operation["token_id"],"token",path)
    if token.get("kind")=="object":
        raise schema.ValidationError("Choose a character token for statuses")
    reason=operation["reason"];schema.text(reason,"actual status ruling",500)
    data=operation["inputs"];method=operation["method"]
    if not isinstance(data,dict):
        raise schema.ValidationError("Expected reviewed status inputs")
    if method=="transfer":
        transfer(state,token,data,reason,path);return
    profile=data.get("profile")
    if profile not in PROFILES:
        raise schema.ValidationError("Choose Erosion, Lightning or Sonic")
    if method=="apply":
        schema.fields(data,path,{"profile","application","source","visibility"})
        contact(state,token,profile,data["application"],data["source"],data["visibility"],reason,path)
    else:
        track=find(token,profile)
        if track is None:raise schema.ValidationError("Choose an existing managed advanced status")
        if method=="review_turn":review_turn(state,token,track,data,reason)
        else:counter(state,token,track,method,data,reason)


def validate_state(state):
    for token in state["tokens"]:
        for track in token.get("mystaria_statuses",[]):
            m=track.get("advanced_effect")
            if m is None:continue
            for r in m["reviews"]:
                if not r["complete"] and (state["combat"]["round"]!=r["round"] or state["combat"]["turn_token_id"]!=token["id"]):
                    raise schema.ValidationError("Unfinished advanced status review must belong to current affected turn")
