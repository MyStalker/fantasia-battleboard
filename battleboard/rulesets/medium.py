"""Current HP/d20 fire, ash and reviewed material transformations.

One managed record is a discrete five-foot tile of actual material. A record
is an adjudicated battlefield fact, not permission to cast or spend resources.
"""
from copy import deepcopy

from .. import schema
from . import statuses, named_status

OP = "update_mystaria_medium"
PHASES = ("fire","hot_ash","cold_ash","puddle","ice","water","steam","smoke")
MAX_LOG = 128
MAX_EXPOSURES = 1000
COLORS = {"fire":"#e85b28","hot_ash":"#a85c35","cold_ash":"#777b82",
          "puddle":"#52a7bd","ice":"#add8ed","water":"#377bac","steam":"#d6dce0","smoke":"#9ca2a6"}
METHODS = ("record","extinguish","cool","age","round_fire","expose","douse","remove","visibility")


def properties(phase):
    if phase=="fire":
        return {"category":"hazardous_surface","hazard":"Fire exposure requires DM review"}
    if phase=="hot_ash":
        return {"category":"hazardous_surface","movement_cost_multiplier":2,"traversable":True,
                "hazard":"Hot Ash: half eligible Burning exposure; adjudicate once per creature turn"}
    if phase=="cold_ash":
        return {"category":"ordinary","movement_cost_multiplier":2,"traversable":True}
    if phase in ("puddle","water"):
        return {"category":"shallow_water"}
    if phase=="ice":
        return {"category":"ice"}
    if phase=="smoke":
        return {"category":"smoke"}
    return {"category":"ordinary"}  # steam is not automatically smoke


def validate_region(region, path, arena):
    m=region["mystaria_medium"]
    schema.fields(m,path+".mystaria_medium",{"phase","source_power","ash_age_seconds"})
    phase=m["phase"]
    if phase not in PHASES:
        raise schema.ValidationError("Unknown managed medium phase")
    if arena["feet_per_square"]!=5 or region["width"]!=1 or region["height"]!=1 or region.get("shape")!="rectangle":
        raise schema.ValidationError("Managed medium uses one aligned five-foot rectangle")
    for axis in ("x","y"):
        if int(region[axis])!=region[axis]:
            raise schema.ValidationError("Managed medium must be tile-aligned")
    if any(k in region for k in ("paint_layer","height_ft","tactical")):
        raise schema.ValidationError("Managed medium is distinct from paint layers and physical volumes")
    if region.get("terrain_properties")!=properties(phase) or region.get("color")!=COLORS[phase]:
        raise schema.ValidationError("Managed medium terrain properties follow its actual phase")
    if region.get("visibility",{}).get("terrain") not in ("dm","player"):
        raise schema.ValidationError("Explicit medium visibility required")
    if m["source_power"] is not None:
        if phase not in ("fire","hot_ash"):
            raise schema.ValidationError("Only eligible fire/Hot Ash stores source Power")
        schema.number(m["source_power"],"reviewed source offensive Spell Power",.000001,statuses.MAX_POINTS)
    age=m["ash_age_seconds"]
    if phase=="hot_ash":
        schema.number(age,"Hot Ash elapsed seconds",0,60)
        if age>=60:
            raise schema.ValidationError("Ash at least one minute old is Cold Ash")
    elif age is not None:
        raise schema.ValidationError("Only Hot Ash has an active cooling clock")


def slots(state):
    """Separate material layers; no implicit interaction with generic artwork."""
    grouped={}
    for r in state["terrain"]:
        m=r.get("mystaria_medium")
        if m is None:
            continue
        key=(r["x"],r["y"],r["elevation_ft"])
        phases=grouped.setdefault(key,set())
        phase=m["phase"]
        if phase in phases and phase!="smoke":
            raise schema.ValidationError("Duplicate managed medium phase on the same physical tile")
        if ((phase=="fire" and phases & {"hot_ash","puddle","water","ice"})
                or ("fire" in phases and phase in ("hot_ash","puddle","water","ice"))):
            raise schema.ValidationError("Resolve fire/water/ice/Hot Ash contact explicitly; incompatible managed phases cannot coexist")
        if phase in ("hot_ash","cold_ash") and phases & {"hot_ash","cold_ash"}:
            raise schema.ValidationError("Reconcile actual ash deposits before adding another ash state to this tile")
        phases.add(phase)


def set_phase(r,phase,*,power=None,age=None):
    r["mystaria_medium"]={"phase":phase,"source_power":power,"ash_age_seconds":age}
    r["terrain_properties"]=properties(phase)
    r["color"]=COLORS[phase]


def get_tile(state, ident):
    schema.identifier(ident,"medium tile ID")
    r=next((r for r in state["terrain"] if r["id"]==ident and "mystaria_medium" in r),None)
    if r is None:
        raise schema.ValidationError("Choose an exact existing managed medium tile")
    return r


def tile_ids(state, value):
    seen=set()
    result=[]
    for _,ident in schema.items(value,"medium tile IDs",1000):
        r=get_tile(state,ident)
        if ident in seen:
            raise schema.ValidationError("Duplicate medium tile ID")
        seen.add(ident)
        result.append(r)
    if not result:
        raise schema.ValidationError("Choose at least one medium tile")
    return result


def actual_burning(token):
    matches=[t for t in token.get("mystaria_statuses",[]) if t["id"]=="burning" or t["name"].strip().casefold()=="burning"
             or (t.get("named_effect") or {}).get("profile")=="burning"]
    if len(matches)>1:
        raise schema.ValidationError("Reconcile duplicate Burning tracks before applying environmental effects")
    return matches[0] if matches else None


def expose(state, data, reason, path):
    from ..operations import require_record
    schema.fields(data,path,{"token_id","tile_id","visibility"})
    token=require_record(state["tokens"],data["token_id"],"token",path)
    round_number=state["combat"]["round"]
    if token.get("kind")=="object" or round_number is None or state["combat"]["turn_token_id"]!=token["id"]:
        raise schema.ValidationError("Reviewed automatic terrain exposure is on the affected creature's current turn")
    key={"round":round_number,"token_id":token["id"]}
    exposure=state.setdefault("mystaria_fire_exposures",[])
    if key in exposure:
        raise schema.ValidationError("Burning terrain exposure is already recorded for this creature turn")
    if len(exposure)>=MAX_EXPOSURES:
        raise schema.ValidationError("Exposure ledger is full; finish the encounter rather than silently prune coverage")
    tile=get_tile(state,data["tile_id"])
    m=tile["mystaria_medium"]
    if m["phase"] not in ("fire","hot_ash") or m["source_power"] is None:
        raise schema.ValidationError("Only actual fire or Hot Ash with known eligible source Power has automated buildup; adjudicate natural/unknown exposure manually")
    amount=m["source_power"]*(.5 if m["phase"]=="hot_ash" else 1)
    track=actual_burning(token)
    if track and track["mode"]!="default":
        raise schema.ValidationError("Review custom Burning thresholds manually")
    status_id=track["id"] if track else "burning"
    name=track["name"] if track else "Burning"
    statuses.apply(state,{"type":"apply_mystaria_status","token_id":token["id"],"status_id":status_id,
                  "name":name,"source":f"Reviewed terrain exposure ({m['phase']})", "application":{"amount":amount},
                  "thresholds":None,"visibility":data["visibility"],"reason":reason,"dm_confirmed":True},path)
    after=actual_burning(token)
    if after["severity"] and "named_effect" not in after:
        # On-victim-turn initial application/upgrade timing remains unresolved.
        # Null blocks automated tick/advance until the DM chooses the phase.
        named_status.apply(state,{"type":"set_mystaria_named_effect","token_id":token["id"],
                           "status_id":status_id,"profile":"burning","part":None,"location":None,
                           "burning_next":None,"reason":"Review actual on-turn Burning timing; "+reason[:430],
                           "dm_confirmed":True},path)
    exposure.append(key)
    return token["id"],[tile["id"]],amount


def douse(state,data,reason,path):
    from ..operations import require_record
    schema.fields(data,path,{"token_id"})
    token=require_record(state["tokens"],data["token_id"],"token",path)
    track=actual_burning(token)
    if token.get("kind")=="object" or track is None or not (track["buildup"] or track["severity"]):
        raise schema.ValidationError("Choose a creature with actual Burning buildup or active Burning")
    # Actual counter already performed and reviewed; no free action/medium or
    # automatic consumption of a second puddle implied. Clear both clocks.
    amount=track["buildup"]
    for kind in ("clear_buildup","end_effect"):
        statuses.apply(state,{"type":"edit_mystaria_status","token_id":token["id"],"status_id":track["id"],
                      "kind":kind,"reason":reason,"dm_confirmed":True},path)
    return token["id"],[],amount


def record_event(state,method,ids,token,amount,reason):
    log=state.get("mystaria_medium_log",[])
    seq=log[-1]["sequence"]+1 if log else 1
    entry={"sequence":seq,"round":state["combat"]["round"],"kind":method,
           "tile_ids":ids,"token_id":token,"amount":amount,"reason":reason}
    state["mystaria_medium_log"]=(log+[entry])[-MAX_LOG:]


def add_tile(state,item,path,rule):
    schema.fields(item,path,{"id","x","y","elevation_ft","phase","source_power","ash_age_seconds","visibility"})
    if item["phase"] not in PHASES:
        raise schema.ValidationError("Unknown medium phase")
    if any(r["id"]==item["id"] for r in state["terrain"]):
        raise schema.ValidationError("Record a new tile; do not replace existing material")
    r={k:item[k] for k in ("id","x","y","elevation_ft")}
    r.update(width=1,height=1,shape="rectangle",visibility={"terrain":item["visibility"]})
    set_phase(r,item["phase"],power=item["source_power"],age=item["ash_age_seconds"])
    schema.validate_terrain(r,path,state["arena"],rule)
    state["terrain"].append(r)
    return r["id"]


def fire_round(state,data,path,rule):
    """Review once at actual beginning of round. No inferred fuel/ignition,
    spread direction, rounding, steam/smoke lifetime or spell damage."""
    schema.fields(data,path,{"new_fire_tiles","smoke_tiles","spread_rounding","smoke_basis"})
    rnd=state["combat"]["round"]
    if rnd is None:
        raise schema.ValidationError("Record a numbered combat round before fire production")
    rounds=state.setdefault("mystaria_fire_rounds",[])
    if rnd in rounds:
        raise schema.ValidationError("Fire spread/smoke production already recorded for this round")
    if len(rounds)>=MAX_EXPOSURES:
        raise schema.ValidationError("Fire round ledger full; finish encounter rather than prune coverage")
    count=sum(r.get("mystaria_medium",{}).get("phase")=="fire" for r in state["terrain"])
    if not count:
        raise schema.ValidationError("No actual managed Fire at the start of this reviewed round")
    fresh=list(schema.items(data["new_fire_tiles"],"new genuine fire tiles",1000))
    smoke=list(schema.items(data["smoke_tiles"],"new smoke tiles",1000))
    rounding=data["spread_rounding"]
    if rounding not in ("down","up","exact") or rounding=="exact" and count%4:
        raise schema.ValidationError("Explicitly select DM down/up rounding when the 25% growth count is fractional")
    cap=(count+3)//4 if rounding=="up" else count//4
    if len(fresh)>cap:
        raise schema.ValidationError("Fire growth exceeds reviewed 25% maximum; only actual eligible fuel may ignite")
    basis=data["smoke_basis"]
    if basis not in ("starting_fire","including_new_fire"):
        raise schema.ValidationError("Explicitly review smoke production timing relative to spread")
    if len(smoke)!=count+(len(fresh) if basis=="including_new_fire" else 0):
        raise schema.ValidationError("Record exactly one smoke unit per actual fire tile in the reviewed phase")
    ids=[]
    for phase, group in (("fire",fresh),("smoke",smoke)):
        for _,placement in group:
            schema.fields(placement,path,{"id","x","y","elevation_ft","visibility"})
            ids.append(add_tile(state,{**placement,"phase":phase,"source_power":None,"ash_age_seconds":None},path,rule))
    rounds.append(rnd)
    return ids,len(smoke)


def apply(state,operation,path):
    rule=schema.require_capability(state,"environmental_media")
    schema.fields(operation,path,{"type","method","inputs","reason","dm_confirmed"})
    if operation["dm_confirmed"] is not True:
        raise schema.ValidationError("Explicit DM confirmation required for material changes")
    method, data, reason=operation["method"],operation["inputs"],operation["reason"]
    schema.text(reason,"actual material/contact/action ruling",500)
    if method not in METHODS:
        raise schema.ValidationError("Unknown environmental medium operation")
    ids=[];token=None;amount=None
    if method=="record":
        schema.fields(data,path,{"tiles"})
        for _,item in schema.items(data["tiles"],"recorded medium tiles",1000):
            ids.append(add_tile(state,item,path,rule))
        if not ids:
            raise schema.ValidationError("Record at least one actual tile")
    elif method=="extinguish":
        schema.fields(data,path,{"fire_id","method","counter_id"})
        r=get_tile(state,data["fire_id"])
        if r["mystaria_medium"]["phase"]!="fire":
            raise schema.ValidationError("Only active Fire can be extinguished")
        kind=data["method"];ids=[r["id"]]
        if kind=="dry":
            if data["counter_id"] is not None:
                raise schema.ValidationError("Dry extinguishing has no water/ice source")
            set_phase(r,"hot_ash",power=r["mystaria_medium"]["source_power"],age=0)
        elif kind in ("puddle","ice"):
            counter=get_tile(state,data["counter_id"])
            if counter["mystaria_medium"]["phase"]!=kind:
                raise schema.ValidationError("Use one actual unspent qualifying puddle or ice tile")
            # DM confirms actual legal contact/transfer. Keep both IDs, source
            # no longer available; no second automatic reaction from meltwater.
            counter.update({axis:r[axis] for axis in ("x","y","elevation_ft")})
            set_phase(counter,"steam" if kind=="puddle" else "water")
            set_phase(r,"cold_ash");ids.append(counter["id"])
        else:
            raise schema.ValidationError("Choose dry, puddle or ice extinguishing")
    elif method=="cool":
        schema.fields(data,path,{"tile_ids"})
        for r in tile_ids(state,data["tile_ids"]):
            if r["mystaria_medium"]["phase"]!="hot_ash":
                raise schema.ValidationError("Heat absorption requires actual Hot Ash")
            set_phase(r,"cold_ash");ids.append(r["id"])
    elif method=="age":
        schema.fields(data,path,{"seconds"})
        amount=data["seconds"]
        schema.number(amount,"actual elapsed in-world seconds",.000001,1_000_000_000)
        for r in state["terrain"]:
            m=r.get("mystaria_medium")
            if m and m["phase"]=="hot_ash":
                ids.append(r["id"])
                age=m["ash_age_seconds"]+amount
                if age>=60:
                    set_phase(r,"cold_ash")
                else:
                    m["ash_age_seconds"]=age
        if not ids:
            raise schema.ValidationError("No Hot Ash clock to advance")
    elif method=="round_fire":
        ids,amount=fire_round(state,data,path,rule)
    elif method=="expose":
        token,ids,amount=expose(state,data,reason,path)
    elif method=="douse":
        token,ids,amount=douse(state,data,reason,path)
    elif method=="remove":
        schema.fields(data,path,{"tile_ids","positional_correction"})
        if type(data["positional_correction"]) is not bool:
            raise schema.ValidationError("Explicitly identify corrections versus actual removed material")
        for r in tile_ids(state,data["tile_ids"]):
            if r["mystaria_medium"]["phase"]=="fire" and not data["positional_correction"]:
                raise schema.ValidationError("Use extinguish to remove actual Fire; only an explicit correction can remove its record")
            state["terrain"].remove(r);ids.append(r["id"])
    else:
        schema.fields(data,path,{"tile_ids","visibility"})
        if data["visibility"] not in ("dm","player"):
            raise schema.ValidationError("Choose explicit visibility")
        for r in tile_ids(state,data["tile_ids"]):
            r["visibility"]={"terrain":data["visibility"]};ids.append(r["id"])
    slots(state)
    record_event(state,method,ids,token,amount,reason)


def reset_for_new_combat(state,before,after):
    if before["round"] is None and after["round"] is not None:
        for field in ("mystaria_fire_exposures","mystaria_fire_rounds"):
            if field in state:
                state[field]=[]


def validate_state(state):
    slots(state)
    rounds=set()
    for _,rnd in schema.items(state.get("mystaria_fire_rounds",[]),"reviewed fire rounds",MAX_EXPOSURES):
        schema.integer(rnd,"fire production round",1,schema.MAX_REVISION)
        if rnd in rounds:raise schema.ValidationError("Duplicate fire production round")
        rounds.add(rnd)
    seen=set()
    for _,e in schema.items(state.get("mystaria_fire_exposures",[]),"fire exposures",MAX_EXPOSURES):
        schema.fields(e,"fire exposure",{"round","token_id"})
        schema.integer(e["round"],"exposure round",1,schema.MAX_REVISION)
        schema.identifier(e["token_id"],"exposure token")
        key=e["round"],e["token_id"]
        if key in seen:
            raise schema.ValidationError("Duplicate terrain exposure for creature turn")
        seen.add(key)
    previous=0
    for _,e in schema.items(state.get("mystaria_medium_log",[]),"environmental medium log",MAX_LOG):
        schema.fields(e,"medium event",{"sequence","round","kind","tile_ids","token_id","amount","reason"})
        schema.integer(e["sequence"],"medium event sequence",previous+1,schema.MAX_REVISION)
        previous=e["sequence"]
        if e["round"] is not None:
            schema.integer(e["round"],"medium event round",1,schema.MAX_REVISION)
        if e["kind"] not in METHODS:
            raise schema.ValidationError("Unknown medium event kind")
        for _,ident in schema.items(e["tile_ids"],"medium event IDs",1000):
            schema.identifier(ident,"medium event tile")
        if e["token_id"] is not None:
            schema.identifier(e["token_id"],"medium event target")
        if e["amount"] is not None:
            schema.number(e["amount"],"medium event amount",0,1_000_000_000)
        schema.text(e["reason"],"medium event ruling",500)


def tactical_terrain(state):
    """Do not put newly tracked private offensive Power in existing PNG metadata."""
    terrain=deepcopy(state["terrain"])
    for r in terrain:
        if "mystaria_medium" in r:
            r["mystaria_medium"]["source_power"]=None
    return terrain
