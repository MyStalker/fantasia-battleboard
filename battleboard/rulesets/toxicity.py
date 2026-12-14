"""Current HP-era Toxicity: distinct ongoing contributions, residue, Afterglow.

DM supplies actual qualifying effects and resolves open damage/knockout timing.
All automatic damage is ordinary HP only, never ordinary-attack Guard routing.
"""
from copy import deepcopy
from math import floor, ceil
from .. import schema
from . import statuses, resources

OP="update_mystaria_toxicity"
LIMIT=statuses.MAX_POINTS
MAX_ITEMS=1000
LADDER={"light":(40,60,80,100,120),"standard":(80,120,160,200,240),
        "heavy":(120,180,240,300,360),"extreme":(160,240,320,400,480)}
METHODS=("gain","tick","cleanse","rest","afterglow","transfer_afterglow","age","release_donor","visibility")


def blank():
    return {"active":[],"residual":0,"afterglow":{"points":0,"seconds_remaining":0},
            "used_donors":[],"reviewed_turns":[],"visibility":"dm"}


def total(data):
    return sum(x["amount"] for x in data["active"])


def effective(data):
    return max(0,total(data)+data["residual"]-data["afterglow"]["points"])


def hp_threshold(token):
    try:return statuses.default_thresholds(token)["standard"]
    except schema.ValidationError:return None


def summary(token):
    data=token.get("mystaria_toxicity")
    if data is None:return None
    t=effective(data);h=hp_threshold(token)
    sev=0 if not t else None if h is None else statuses.severity(t,{"standard":h,"advanced":2*h})
    return {"token_id":token["id"],"active":total(data),"residual":data["residual"],"afterglow":data["afterglow"]["points"],
            "afterglow_seconds":data["afterglow"]["seconds_remaining"],"toxicity":t,"effective_hp":h,
            "severity":sev,"end_turn_damage_unrounded":0 if not t else None if h is None else max(0,t-2*h)}


def validate(data,path):
    schema.fields(data,path,{"active","residual","afterglow","used_donors","reviewed_turns","visibility"})
    schema.number(data["residual"],path+".residual",0,LIMIT)
    ids=set()
    for _,item in schema.items(data["active"],"ongoing Toxicity contributions",MAX_ITEMS):
        schema.fields(item,path,{"id","name","amount","persists_sleep"})
        schema.identifier(item["id"],"contribution id")
        if item["id"] in ids:raise schema.ValidationError("Duplicate Toxicity contribution")
        ids.add(item["id"])
        schema.text(item["name"],"actual ongoing effect",160)
        schema.number(item["amount"],"active Toxicity contribution",.000001,LIMIT)
        if type(item["persists_sleep"]) is not bool:raise schema.ValidationError("Explicitly identify actual persistent Mutagen effect")
    schema.number(total(data)+data["residual"],"total raw Toxicity",0,LIMIT)
    a=data["afterglow"]
    schema.fields(a,"Afterglow",{"points","seconds_remaining"})
    schema.number(a["points"],"Afterglow points",0,LIMIT)
    schema.number(a["seconds_remaining"],"Afterglow seconds",0,600)
    if bool(a["points"])!=bool(a["seconds_remaining"]):raise schema.ValidationError("Afterglow points and lifetime disagree")
    for field in ("used_donors","reviewed_turns"):
        seen=set()
        for _,v in schema.items(data[field],field,MAX_ITEMS):
            if field=="used_donors":schema.identifier(v,"actual donor ID")
            else:schema.integer(v,"reviewed Toxicity turn",1,schema.MAX_REVISION)
            if v in seen:raise schema.ValidationError("Duplicate Toxicity review/donor")
            seen.add(v)
    if data["visibility"] not in ("dm","player"):raise schema.ValidationError("Choose explicit Toxicity visibility")


def dose(basis):
    if not isinstance(basis,dict):raise schema.ValidationError("Provide actual dose basis")
    kind=basis.get("kind")
    if kind=="recipe":
        schema.fields(basis,"approved base recipe",{"kind","category","quality"})
        if basis["category"] not in LADDER:raise schema.ValidationError("Choose approved Toxicity category")
        schema.integer(basis["quality"],"recipe Quality",1,5)
        return LADDER[basis["category"]][basis["quality"]-1]
    schema.fields(basis,"Toxicity dose basis",{"kind","value"})
    if kind not in ("reviewed","actual_healing","healing_potion","mana_potion","painkiller"):
        raise schema.ValidationError("Choose an approved base or DM-reviewed actual dose")
    schema.number(basis["value"],"actual or unmodified base value",0,LIMIT)
    return basis["value"]*({"reviewed":1,"actual_healing":.5,"healing_potion":.5,"mana_potion":4,"painkiller":.5}[kind])


def damage(state,token,hp,mode,reason,path,*,preview):
    if mode not in ("automatic","manual"):raise schema.ValidationError("Choose reviewed automatic ordinary HP or already adjudicated manual damage")
    if hp is None:
        if not preview:raise schema.ValidationError("Review actual Toxicity HP damage first (including explicit zero)")
        return True
    schema.integer(hp,"reviewed ordinary HP damage",0,resources.MAX_RESOURCE)
    if mode=="manual" or hp==0:return False
    current=(token.get("hp") or {}).get("current")
    if current is None or hp>=current:
        if not preview:raise schema.ValidationError("Toxicity reaching zero HP or unknown Health needs actual DM knockout/Guard adjudication")
        return True
    resources.apply(state,{"type":"adjust_mystaria_resource","token_id":token["id"],"resource_id":"health",
                           "delta":-hp,"reason":reason,"dm_confirmed":True},path)
    return False


def note(state,method,token,reason,calculation):
    log=state.get("mystaria_toxicity_log",[])
    event={"sequence":log[-1]["sequence"]+1 if log else 1,"round":state["combat"]["round"],"token_id":token["id"],
           "method":method,"reason":reason,"calculation":calculation}
    state["mystaria_toxicity_log"]=(log+[event])[-128:]


def validate_log(log):
    prev=0
    for _,e in schema.items(log,"Toxicity receipts",128):
        schema.fields(e,"Toxicity receipt",{"sequence","round","token_id","method","reason","calculation"})
        schema.integer(e["sequence"],"Toxicity sequence",prev+1,schema.MAX_REVISION);prev=e["sequence"]
        if e["round"] is not None:schema.integer(e["round"],"Toxicity round",1,schema.MAX_REVISION)
        schema.identifier(e["token_id"],"Toxicity token");schema.text(e["reason"],"Toxicity ruling",500)
        if e["method"] not in METHODS:raise schema.ValidationError("Unknown Toxicity receipt")
        c=e["calculation"]
        schema.fields(c,"Toxicity calculation",{"before_t","after_t","threshold_hp","dose","full_gain_half_reference",
                                             "end_turn_reference","reviewed_hp_damage","damage_mode","awaiting_ruling","removed_ids","other_token_id"})
        for key in ("before_t","after_t","threshold_hp","dose","full_gain_half_reference","end_turn_reference"):
            if c[key] is not None:schema.number(c[key],key,0,LIMIT*4)
        if c["reviewed_hp_damage"] is not None:schema.integer(c["reviewed_hp_damage"],"damage",0,resources.MAX_RESOURCE)
        if c["damage_mode"] not in (None,"automatic","manual") or type(c["awaiting_ruling"]) is not bool:
            raise schema.ValidationError("Invalid Toxicity damage ruling")
        for _,ident in schema.items(c["removed_ids"],"removed active contributions",MAX_ITEMS):schema.identifier(ident,"contribution id")
        if c["other_token_id"] is not None:schema.identifier(c["other_token_id"],"other token ID")


def apply(state,op,path,*,preview):
    from ..operations import require_record
    schema.require_capability(state,"status_exceptions")
    schema.fields(op,path,{"type","token_id","method","inputs","reason","dm_confirmed"})
    if op["dm_confirmed"] is not True:raise schema.ValidationError("Confirm actual Toxicity effect")
    token=require_record(state["tokens"],op["token_id"],"character",path)
    if token.get("kind")=="object":raise schema.ValidationError("Toxicity requires a character")
    if any(t["id"]=="toxicity" or t["name"].casefold()=="toxicity" for t in token.get("mystaria_statuses",[])):
        raise schema.ValidationError("Reconcile existing manual Toxicity track before using managed pool")
    reason=op["reason"];schema.text(reason,"Toxicity ruling",500)
    method,data=op["method"],op["inputs"]
    t=token.setdefault("mystaria_toxicity",blank())
    calc={"before_t":effective(t),"after_t":None,"threshold_hp":hp_threshold(token),"dose":None,
          "full_gain_half_reference":None,"end_turn_reference":None,"reviewed_hp_damage":None,"damage_mode":None,
          "awaiting_ruling":False,"removed_ids":[],"other_token_id":None}
    if method=="gain":
        schema.fields(data,path,{"contribution","effect_id","name","basis","persists_sleep","damage_hp","damage_mode","visibility"})
        amount=dose(data["basis"])
        schema.number(amount,"dose Toxicity",0,LIMIT)
        schema.text(data["name"],"actual effect name",160)
        if data["contribution"]=="active":
            schema.identifier(data["effect_id"],"effect ID")
            if bool(amount)==False:raise schema.ValidationError("Only actual positive ongoing Toxicity is tracked")
            if any(x["id"]==data["effect_id"] for x in t["active"]):raise schema.ValidationError("Use a distinct actual ongoing effect ID")
            if type(data["persists_sleep"]) is not bool:raise schema.ValidationError("Confirm actual sleep persistence")
            t["active"].append({"id":data["effect_id"],"name":data["name"],"amount":amount,"persists_sleep":data["persists_sleep"]})
        elif data["contribution"]=="residual":
            if data["effect_id"] is not None or data["persists_sleep"] is not False:raise schema.ValidationError("Residual is not an active effect")
            t["residual"]+=amount
        else:raise schema.ValidationError("Choose active or residual contribution")
        t["visibility"]=data["visibility"]
        calc.update(dose=amount,full_gain_half_reference=amount/2 if calc["threshold_hp"] is None or effective(t)>=calc["threshold_hp"] else 0)
        # Exact full-vs-excess, Afterglow suppression and ordering unresolved.
        # User records reviewed actual damage; no candidate is silently applied.
        calc["reviewed_hp_damage"]=data["damage_hp"]
        calc["damage_mode"]=data["damage_mode"]
        calc["awaiting_ruling"]=damage(state,token,data["damage_hp"],data["damage_mode"],reason,path,preview=preview)
    elif method=="tick":
        schema.fields(data,path,{"damage_hp","damage_mode"})
        rnd=state["combat"]["round"]
        if rnd is None or state["combat"]["turn_token_id"]!=token["id"]:raise schema.ValidationError("Review Toxicity on actual affected current turn")
        if rnd in t["reviewed_turns"]:raise schema.ValidationError("Toxicity already reviewed this creature turn")
        h=calc["threshold_hp"]
        calc["end_turn_reference"]=None if h is None else max(0,effective(t)-2*h)
        ref=calc["end_turn_reference"]
        if data["damage_mode"]=="automatic" and data["damage_hp"] is not None:
            if ref is None or data["damage_hp"] not in (floor(ref),ceil(ref)):
                raise schema.ValidationError("Automatic end-turn damage requires reviewed rounding of the approved excess; use manual adjudication for exceptions")
        calc["reviewed_hp_damage"]=data["damage_hp"];calc["damage_mode"]=data["damage_mode"]
        calc["awaiting_ruling"]=damage(state,token,data["damage_hp"],data["damage_mode"],reason,path,preview=preview)
        if not calc["awaiting_ruling"]:t["reviewed_turns"].append(rnd)
    elif method=="cleanse":
        schema.fields(data,path,{"method","effect_ids","budget"})
        how=data["method"];schema.number(data["budget"],"actual qualifying removal budget",0,LIMIT)
        ids=[]
        for _,ident in schema.items(data["effect_ids"],"actual active effect IDs",MAX_ITEMS):
            schema.identifier(ident,"active effect ID")
            if ident in ids:raise schema.ValidationError("Duplicate active effect ID")
            ids.append(ident)
        byid={x["id"]:x for x in t["active"]}
        if not ids or any(ident not in byid for ident in ids):raise schema.ValidationError("Select actual whole active contributions")
        order=[x["id"] for x in t["active"]]
        if how=="purgation":order.reverse()
        if how in ("purgation","bloodwash") and ids!=order[:len(ids)]:
            raise schema.ValidationError("Purgation removes newest first; Bloodwash oldest first")
        if how not in ("purgation","bloodwash","cleanse"):raise schema.ValidationError("Unknown reviewed active counter")
        if sum(byid[i]["amount"] for i in ids)>data["budget"]:raise schema.ValidationError("Selected whole contributions exceed actual budget; partial removal awaits ruling")
        t["active"]=[x for x in t["active"] if x["id"] not in ids];calc["removed_ids"]=ids
    elif method=="rest":
        schema.fields(data,path,{"sleep"})
        if type(data["sleep"]) is not bool:raise schema.ValidationError("Distinguish qualifying rest from actual sleep")
        if data["sleep"]:
            calc["removed_ids"]=[x["id"] for x in t["active"] if not x["persists_sleep"]]
            t["active"]=[x for x in t["active"] if x["persists_sleep"]]
        t["residual"]=0
    elif method=="afterglow":
        schema.fields(data,path,{"donor_token_id","actual_mp_drained"})
        donor=require_record(state["tokens"],data["donor_token_id"],"actual donor",path)
        if donor["id"]==token["id"] or donor.get("kind")=="object" or donor["id"] in t["used_donors"]:
            raise schema.ValidationError("Use distinct actual eligible donor; once-per-target reset scope remains DM reviewed")
        schema.number(data["actual_mp_drained"],"actual eligible MP drained",.000001,LIMIT/5)
        t["used_donors"].append(donor["id"]);t["afterglow"]={"points":5*data["actual_mp_drained"],"seconds_remaining":600}
        calc["other_token_id"]=donor["id"]
    elif method=="transfer_afterglow":
        schema.fields(data,path,{"recipient_token_id"})
        recipient=require_record(state["tokens"],data["recipient_token_id"],"recipient",path)
        if recipient["id"]==token["id"] or recipient.get("kind")=="object" or not t["afterglow"]["points"]:
            raise schema.ValidationError("Transfer actual existing whole Afterglow to distinct recipient")
        if any(x["id"]=="toxicity" or x["name"].casefold()=="toxicity" for x in recipient.get("mystaria_statuses",[])):
            raise schema.ValidationError("Reconcile recipient's manual Toxicity first")
        dest=recipient.setdefault("mystaria_toxicity",blank());dest["afterglow"]=deepcopy(t["afterglow"])
        t["afterglow"]={"points":0,"seconds_remaining":0};calc["other_token_id"]=recipient["id"]
    elif method=="age":
        schema.fields(data,path,{"seconds"})
        schema.number(data["seconds"],"actual elapsed in-world seconds",.000001,1_000_000_000)
        if not t["afterglow"]["points"]:raise schema.ValidationError("No Afterglow to age")
        t["afterglow"]["seconds_remaining"]=max(0,t["afterglow"]["seconds_remaining"]-data["seconds"])
        if not t["afterglow"]["seconds_remaining"]:t["afterglow"]["points"]=0
    elif method=="release_donor":
        schema.fields(data,path,{"donor_token_id"})
        if data["donor_token_id"] not in t["used_donors"]:raise schema.ValidationError("No recorded donor to release")
        t["used_donors"].remove(data["donor_token_id"])
    elif method=="visibility":
        schema.fields(data,path,{"visibility"});t["visibility"]=data["visibility"]
    else:raise schema.ValidationError("Unknown Toxicity method")
    calc["after_t"]=effective(t)
    validate(t,path);note(state,method,token,reason,calc)


def finish_turn(state,next_combat):
    old=state["combat"]
    if old["round"] is None or next_combat["round"] is None or (old["round"],old["turn_token_id"])==(next_combat["round"],next_combat["turn_token_id"]):return
    token=next((x for x in state["tokens"] if x["id"]==old["turn_token_id"]),None)
    if token is None or "mystaria_toxicity" not in token:return
    s=summary(token);d=token["mystaria_toxicity"]
    if old["round"] not in d["reviewed_turns"] and (s["end_turn_damage_unrounded"] is None or s["end_turn_damage_unrounded"]>0):
        raise schema.ValidationError("Review actual Toxicity end-turn damage before advancing; timing/rounding remain DM-controlled")


def new_combat(state,next_combat):
    if state["combat"]["round"] is None and next_combat["round"] is not None:
        for t in state["tokens"]:
            if "mystaria_toxicity" in t:t["mystaria_toxicity"]["reviewed_turns"]=[]
