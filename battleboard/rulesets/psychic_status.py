"""Current reviewed mental buildup and release; no automatic player agency."""
from copy import deepcopy
from .. import schema
from . import statuses

OP="update_mystaria_psychic"
PROFILES=("confusion","anger","fear","charm","sleep")
METHODS=("contact","release","reduce","elapse","wake","break_charm","end","clock","confusion","visibility","remove_inactive")
LIMIT=statuses.MAX_POINTS


def find(token,profile):
    return next((x for x in token.get("mystaria_psychic",[]) if x["profile"]==profile),None)


def severity(amount,h):
    return 2 if amount>=4*h else 1 if amount>=h else 0


def asleep(token):
    t=find(token,"sleep")
    return bool(t and t["severity"])


def summary(token):
    tracks=token.get("mystaria_psychic")
    if not tracks:return None
    return {"token_id":token["id"],"tracks":[{**deepcopy(t),"qualified_tier":severity(t["buildup"],t["threshold"]),
             "charm_accuracy_against_source":-2 if t["profile"]=="charm" and t["severity"]==1 else None,
             "charm_attack_power_multiplier_against_source":.8 if t["profile"]=="charm" and t["severity"]==1 else None,
             "mental_finisher_eligible":bool(t["severity"] and (t["profile"]=="sleep" or t["profile"]=="charm" and t["severity"]==2))}
             for t in tracks]}


def base_duration(profile,tier):
    if profile=="sleep":return {"unit":"rounds" if tier==1 else "seconds","remaining":3 if tier==1 else 60}
    return {"unit":"rounds","remaining":3 if profile=="charm" or tier==2 else 1}


def duration(profile,tier,value,extended):
    schema.fields(value,"actual approved duration",{"unit","remaining"})
    if type(extended) is not bool:raise schema.ValidationError("Explicitly identify paid duration modification")
    if value["unit"] not in ("rounds","seconds"):raise schema.ValidationError("Choose actual in-world rounds or seconds; no conversion inferred")
    schema.number(value["remaining"],"reviewed duration",.000001,1_000_000_000)
    base=base_duration(profile,tier)
    if not extended:
        if value["unit"]!=base["unit"] or (value["remaining"]>base["remaining"] if profile=="sleep" else value["remaining"]!=base["remaining"]):
            raise schema.ValidationError("Use approved base duration (Sleep up to its limit) or confirm actual legally paid triggering-spell Duration modifier")
    return deepcopy(value)


def validate_track(t,path):
    schema.fields(t,path,{"profile","source_token_id","threshold","buildup","severity","duration","buildup_due_round","clock_review","visibility","confusion_reviews"})
    if t["profile"] not in PROFILES:raise schema.ValidationError("Unknown mental profile")
    schema.identifier(t["source_token_id"],"actual psychic source")
    schema.number(t["threshold"],"reviewed psychic threshold",.000001,LIMIT/4)
    schema.number(t["buildup"],"psychic buildup",0,LIMIT)
    schema.integer(t["severity"],"released mental severity",0,2)
    if bool(t["severity"])!=bool(t["duration"]):raise schema.ValidationError("Only active mental effect has duration")
    if t["duration"]:
        schema.fields(t["duration"],"reviewed remaining duration",{"unit","remaining"})
        if t["duration"]["unit"] not in ("rounds","seconds"):raise schema.ValidationError("Unknown duration unit")
        schema.number(t["duration"]["remaining"],"actual remaining duration",.000001,1_000_000_000)
    statuses.optional_round(t["buildup_due_round"],"buildup review clock")
    if type(t["clock_review"]) is not bool:raise schema.ValidationError("Invalid carried mental buildup clock")
    if not t["buildup"] and t["buildup_due_round"] is not None:raise schema.ValidationError("Empty buildup has no clock")
    if t["visibility"] not in ("dm","player"):raise schema.ValidationError("Explicit mental visibility required")
    ids=set()
    for _,r in schema.items(t["confusion_reviews"],"qualifying Confusion action reviews",1000):
        schema.fields(r,path,{"action_id","d3","intended_token_id","alternate_token_id"})
        schema.identifier(r["action_id"],"exact qualifying action")
        if r["action_id"] in ids or t["profile"]!="confusion":raise schema.ValidationError("Duplicate or non-Confusion action review")
        ids.add(r["action_id"]);schema.integer(r["d3"],"actual D3",1,3)
        for key in ("intended_token_id","alternate_token_id"):
            if r[key] is not None:schema.identifier(r[key],"reviewed target")


def validate_tracks(tracks,path):
    seen=set()
    for _,t in schema.items(tracks,path,len(PROFILES)):
        validate_track(t,path)
        if t["profile"] in seen:raise schema.ValidationError("Duplicate managed mental status")
        seen.add(t["profile"])


def release(t,data):
    q=severity(t["buildup"],t["threshold"])
    if q==0:raise schema.ValidationError("Mental release requires actual qualifying 1× threshold")
    t["severity"]=q;t["duration"]=duration(t["profile"],q,data["duration"],data["extended"])


def apply(state,op,path):
    from ..operations import require_record
    schema.require_capability(state,"status_exceptions")
    schema.fields(op,path,{"type","token_id","method","inputs","reason","dm_confirmed"})
    if op["dm_confirmed"] is not True:raise schema.ValidationError("Confirm actual mental status ruling")
    token=require_record(state["tokens"],op["token_id"],"character",path)
    if token.get("kind")=="object":raise schema.ValidationError("Mental status requires actual creature")
    data=op["inputs"];method=op["method"]
    if not isinstance(data,dict):raise schema.ValidationError("Expected mental status inputs")
    profile=data.get("profile")
    if profile not in PROFILES:raise schema.ValidationError("Choose known mental status")
    if any(t["id"]==profile or t["name"].casefold()==profile for t in token.get("mystaria_statuses",[])):
        raise schema.ValidationError("Reconcile the manual mental track before using managed release")
    reason=op["reason"];schema.text(reason,"actual Psychic ruling",500)
    track=find(token,profile);before=deepcopy(track)
    rnd=state["combat"]["round"];detail=None
    if method=="contact":
        schema.fields(data,path,{"profile","source_token_id","threshold","application","release","duration","extended","visibility"})
        source=require_record(state["tokens"],data["source_token_id"],"actual psychic source",path)
        if source["id"]==token["id"] or source.get("kind")=="object":raise schema.ValidationError("Confirm distinct actual psychic source")
        if track and track["source_token_id"]!=source["id"] and (track["buildup"] or track["severity"]):
            raise schema.ValidationError("Competing psychic sources require DM reconciliation, not implicit pool merging")
        if track and (track["clock_review"] or track["buildup_due_round"] is not None and (rnd is None or rnd>=track["buildup_due_round"])):
            raise schema.ValidationError("Review carried/due mental buildup before adding contact")
        if rnd is None:raise schema.ValidationError("Use current combat round or manual out-of-combat psychic adjudication")
        schema.number(data["threshold"],"actual applicable mental threshold",.000001,LIMIT/4)
        if isinstance(data["application"],dict) and "power" in data["application"] and data["application"].get("incapacitating")!=(profile in ("charm","sleep")):
            raise schema.ValidationError("Charm/Sleep use half applicable status Power; other mental profiles use ordinary Power or actual reviewed delivery")
        amount=statuses.amount_for(data["application"],mode="default")
        if type(data["release"]) is not bool or type(data["extended"]) is not bool:raise schema.ValidationError("Explicitly confirm release and duration")
        if track is None:
            track={"profile":profile,"source_token_id":source["id"],"threshold":data["threshold"],"buildup":0,"severity":0,
                   "duration":None,"buildup_due_round":None,"clock_review":False,"visibility":data["visibility"],"confusion_reviews":[]}
            token.setdefault("mystaria_psychic",[]).append(track)
        track.update(source_token_id=source["id"],threshold=data["threshold"],buildup=track["buildup"]+amount,buildup_due_round=rnd+3,visibility=data["visibility"])
        # Mere buildup does not activate/promote a released status.
        if data["release"]:release(track,data)
        elif data["duration"] is not None or data["extended"]:raise schema.ValidationError("Buildup-only contact does not grant active duration")
    else:
        if track is None:raise schema.ValidationError("Choose an existing managed mental track")
        if method=="release":
            schema.fields(data,path,{"profile","duration","extended"})
            if track["clock_review"] or track["buildup_due_round"] is not None and (rnd is None or rnd>=track["buildup_due_round"]):raise schema.ValidationError("Review buildup clock before release")
            release(track,data)
        elif method=="reduce":
            schema.fields(data,path,{"profile","amount","threshold"})
            schema.number(data["amount"],"actual delivered eligible reduction",.000001,track["buildup"])
            schema.number(data["threshold"],"reviewed applicable mental threshold",.000001,LIMIT/4)
            track["buildup"]-=data["amount"];track["threshold"]=data["threshold"]
            track["severity"]=min(track["severity"],severity(track["buildup"],track["threshold"]))
            if not track["severity"]:track["duration"]=None
            if not track["buildup"]:track.update(buildup_due_round=None,clock_review=False)
        elif method=="elapse":
            schema.fields(data,path,{"profile","unit","amount"})
            d=track["duration"]
            if not d or d["unit"]!=data["unit"]:raise schema.ValidationError("Advance actual reviewed active duration in its own unit")
            schema.number(data["amount"],"actual elapsed duration",.000001,1_000_000_000)
            d["remaining"]-=data["amount"]
            if d["remaining"]<=0:track.update(severity=0,duration=None)
        elif method=="wake":
            schema.fields(data,path,{"profile"})
            if profile!="sleep" or not track["severity"]:raise schema.ValidationError("Confirm actual lawful awakening of active Sleep")
            track.update(severity=0,duration=None)
        elif method=="break_charm":
            schema.fields(data,path,{"profile","attacker_token_id","actual_ally"})
            if profile!="charm" or not track["severity"]:raise schema.ValidationError("Choose active Charm")
            require_record(state["tokens"],data["attacker_token_id"],"actual provoking attacker",path)
            if type(data["actual_ally"]) is not bool or (data["attacker_token_id"]!=track["source_token_id"] and not data["actual_ally"]):
                raise schema.ValidationError("Only actual resolved attack by charmer or ally breaks Charm")
            track.update(severity=0,duration=None)
        elif method=="end":
            schema.fields(data,path,{"profile"});track.update(severity=0,duration=None)
        elif method=="clock":
            schema.fields(data,path,{"profile","buildup_due_round","clear_buildup","end_active"})
            if type(data["clear_buildup"]) is not bool or type(data["end_active"]) is not bool:raise schema.ValidationError("Confirm actual buildup expiry separately from active condition")
            statuses.optional_round(data["buildup_due_round"],"reviewed buildup clock")
            track["buildup_due_round"]=data["buildup_due_round"];track["clock_review"]=False
            if data["clear_buildup"]:track.update(buildup=0,buildup_due_round=None)
            if data["end_active"]:track.update(severity=0,duration=None)
        elif method=="confusion":
            schema.fields(data,path,{"profile","action_id","d3","intended_token_id","alternate_token_id"})
            if profile!="confusion" or not track["severity"]:raise schema.ValidationError("Choose actual qualifying action under active Confusion")
            if rnd is None or state["combat"]["turn_token_id"]!=token["id"]:raise schema.ValidationError("Review actual qualifying action on affected creature's turn")
            schema.identifier(data["action_id"],"exact actual action")
            from .actions import current_turn
            action_turn=current_turn(state)
            if action_turn and not any(a["id"]==data["action_id"] for a in action_turn["actions"]):
                raise schema.ValidationError("Review exact tracked qualifying action ID")
            if any(r["action_id"]==data["action_id"] for r in track["confusion_reviews"]):raise schema.ValidationError("Action already has a reviewed Confusion die")
            schema.integer(data["d3"],"actual D3",1,3)
            for key in ("intended_token_id","alternate_token_id"):
                if data[key] is not None:require_record(state["tokens"],data[key],"actual target",path)
            if data["d3"]!=1 and data["alternate_token_id"] is not None:raise schema.ValidationError("Only D3=1 has psychic-chosen alternate target")
            if data["d3"]==1 and data["alternate_token_id"] is not None and data["alternate_token_id"]==data["intended_token_id"]:
                raise schema.ValidationError("Alternate target must differ from intended target")
            entry={k:data[k] for k in ("action_id","d3","intended_token_id","alternate_token_id")}
            track["confusion_reviews"].append(entry)
            detail="redirect_reviewed" if data["d3"]==1 and data["alternate_token_id"] is not None else "harmless_failure_or_direction" if data["d3"]==1 else "wasted" if data["d3"]==2 else "intended"
        elif method=="visibility":
            schema.fields(data,path,{"profile","visibility"});track["visibility"]=data["visibility"]
        elif method=="remove_inactive":
            schema.fields(data,path,{"profile"})
            if track["buildup"] or track["severity"]:raise schema.ValidationError("Only empty inactive mental track may be removed")
            token["mystaria_psychic"].remove(track);track=None
        else:raise schema.ValidationError("Unknown mental status operation")
    validate_tracks(token["mystaria_psychic"],path)
    log=state.get("mystaria_psychic_log",[])
    state["mystaria_psychic_log"]=(log+[{"sequence":log[-1]["sequence"]+1 if log else 1,"round":rnd,"token_id":token["id"],
        "method":method,"profile":profile,"reason":reason,"before":before,"after":deepcopy(track),"confusion_outcome":detail}])[-128:]


def validate_log(log):
    prev=0
    for _,e in schema.items(log,"mental receipts",128):
        schema.fields(e,"mental receipt",{"sequence","round","token_id","method","profile","reason","before","after","confusion_outcome"})
        schema.integer(e["sequence"],"mental sequence",prev+1,schema.MAX_REVISION);prev=e["sequence"]
        if e["round"] is not None:schema.integer(e["round"],"mental round",1,schema.MAX_REVISION)
        schema.identifier(e["token_id"],"mental token");schema.text(e["reason"],"mental ruling",500)
        if e["profile"] not in PROFILES or e["method"] not in METHODS or e["confusion_outcome"] not in (None,"redirect_reviewed","harmless_failure_or_direction","wasted","intended"):
            raise schema.ValidationError("Invalid mental receipt")
        for k in ("before","after"):
            if e[k] is not None:validate_track(e[k],k)


def review_carried_clocks(state,next_combat):
    old=state["combat"]["round"];new=next_combat["round"]
    if old is None or new is not None and new>=old:return
    for token in state["tokens"]:
        for track in token.get("mystaria_psychic",[]):
            if track["buildup_due_round"] is not None:track["clock_review"]=True
