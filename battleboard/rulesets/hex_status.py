"""Reviewed acute Hexed stages, chronic burden and one-roll medical crises."""
from copy import deepcopy
from .. import schema
from . import statuses, resources

OP="update_mystaria_hex"
LIMIT=statuses.MAX_POINTS
METHODS=("expose","reduce","drain","treat","resolve_crisis","close_crisis","chronic","visibility")


def blank():
    return {"buildup":0,"threshold":None,"stage":0,"burden_particles":None,"inoculation":None,
            "crisis":None,"environmental_turns":[],"visibility":"dm"}


def stage(amount,h):
    return sum(amount>=h*m for m in (1,2,4,8)) if h else 0


def chances(quality):
    recovery=10+min(40,quality*10)
    return {"recovery":recovery,"transformation":50,"death":100-recovery-50}


def summary(token):
    d=token.get("mystaria_hex")
    if d is None:return None
    c=d["crisis"]
    return {"token_id":token["id"],"buildup":d["buildup"],"threshold":d["threshold"],
            "stage":d["stage"],"review_chronic_exposure":d["threshold"] is not None and d["buildup"]>=d["threshold"]*.5,
            "burden_particles":d["burden_particles"],"inoculation":d["inoculation"],"crisis":deepcopy(c),
            "crisis_chances":chances(c["quality"]) if c else None}


def coma(token):
    c=(token.get("mystaria_hex") or {}).get("crisis")
    return bool(c and c["open"])


def validate(d,path):
    schema.fields(d,path,{"buildup","threshold","stage","burden_particles","inoculation","crisis","environmental_turns","visibility"})
    schema.number(d["buildup"],"acute Hexed buildup",0,LIMIT)
    if d["threshold"] is not None:schema.number(d["threshold"],"applicable Hex status HP",.000001,LIMIT)
    if d["threshold"] is None and d["buildup"]:raise schema.ValidationError("Known buildup needs reviewed applicable threshold")
    schema.integer(d["stage"],"Hex medical stage",0,4)
    if d["stage"]!=stage(d["buildup"],d["threshold"]):raise schema.ValidationError("Hex stage disagrees with recorded threshold")
    if d["burden_particles"] is not None:schema.number(d["burden_particles"],"separate chronic Hex particles",0,LIMIT)
    if d["inoculation"] is not None:schema.integer(d["inoculation"],"actual inoculation tier",0,5)
    c=d["crisis"]
    if c is not None:
        schema.fields(c,"Hex medical crisis",{"id","open","quality","roll","outcome"})
        schema.identifier(c["id"],"crisis ID");schema.integer(c["quality"],"highest effective Quality",0,5)
        if type(c["open"]) is not bool:raise schema.ValidationError("Invalid medical crisis state")
        if c["roll"] is None:
            if c["outcome"] is not None:raise schema.ValidationError("Outcome without a reviewed crisis roll")
        else:
            schema.integer(c["roll"],"actual medical outcome d100",1,100)
            p=chances(c["quality"])
            expected="recovery" if c["roll"]<=p["recovery"] else "transformation" if c["roll"]<=p["recovery"]+50 else "death"
            if c["outcome"]!=expected:raise schema.ValidationError("Medical outcome disagrees with reviewed probability")
    if d["stage"]==4 and (not c or not c["open"]):raise schema.ValidationError("Coma threshold requires an open reviewed crisis")
    seen=set()
    for _,r in schema.items(d["environmental_turns"],"Hex environmental rounds",1000):
        schema.integer(r,"affected round",1,schema.MAX_REVISION)
        if r in seen:raise schema.ValidationError("Duplicate Hex environmental exposure")
        seen.add(r)
    if d["visibility"] not in ("dm","player"):raise schema.ValidationError("Select explicit Hex visibility")


def exposure(basis):
    if not isinstance(basis,dict):raise schema.ValidationError("Provide actual exposure basis")
    kind=basis.get("kind")
    if kind=="ambient":
        schema.fields(basis,"effective ambient Haze",{"kind","tier","minutes"})
        schema.integer(basis["tier"],"actual effective Haze tier",0,5)
        tier=basis["tier"]
        if tier==3:
            schema.number(basis["minutes"],"actual exposed minutes",.000001,LIMIT/5)
            return 5*basis["minutes"],True
        if basis["minutes"] is not None:raise schema.ValidationError("Haze IV/V exposure is per affected turn; no round-seconds conversion")
        return (0,0,0,0,10,40)[tier],True
    schema.fields(basis,"reviewed Hex exposure",{"kind","value"})
    if kind not in ("points","particles","cloud"):raise schema.ValidationError("Choose actual acute points, absorbed particles or known eligible cloud Power")
    schema.number(basis["value"],"actual exposure",0,LIMIT)
    return basis["value"]*(10 if kind=="particles" else 1),kind=="cloud"


def apply(state,op,path):
    from ..operations import require_record
    schema.require_capability(state,"status_exceptions")
    schema.fields(op,path,{"type","token_id","method","inputs","reason","dm_confirmed"})
    if op["dm_confirmed"] is not True:raise schema.ValidationError("Confirm actual Hex adjudication")
    token=require_record(state["tokens"],op["token_id"],"character",path)
    if token.get("kind")=="object":raise schema.ValidationError("Hex medical status requires a character")
    if any(t["id"] in ("hex","hexed") or t["name"].casefold() in ("hex","hexed") for t in token.get("mystaria_statuses",[])):
        raise schema.ValidationError("Reconcile existing manual Hex track before managed acute exposure")
    reason=op["reason"];schema.text(reason,"Hex ruling",500)
    method,inputs=op["method"],op["inputs"];d=token.setdefault("mystaria_hex",blank())
    before=deepcopy(d)
    if method=="expose":
        schema.fields(inputs,path,{"basis","threshold","environmental","crisis_id","visibility"})
        h=inputs["threshold"];schema.number(h,"reviewed applicable Hex-specific threshold",.000001,LIMIT)
        amount,environmental=exposure(inputs["basis"])
        if type(inputs["environmental"]) is not bool:raise schema.ValidationError("Explicitly classify actual environmental exposure")
        if environmental or inputs["environmental"]:
            rnd=state["combat"]["round"]
            # Ambient minutes out of combat are actual time, not inferred turns.
            if rnd is None:
                if inputs["basis"].get("kind")!="ambient" or inputs["basis"].get("tier") not in (0,1,2,3):
                    raise schema.ValidationError("Review per-turn environmental Hex during actual creature turn")
            else:
                if state["combat"]["turn_token_id"]!=token["id"]:raise schema.ValidationError("Use affected creature's actual turn for environmental Hex")
                if rnd in d["environmental_turns"]:raise schema.ValidationError("Hex environmental exposure already recorded this affected turn")
                if amount:d["environmental_turns"].append(rnd)
        if amount or d["threshold"] is None:
            d["buildup"]+=amount;d["threshold"]=h;d["stage"]=stage(d["buildup"],h)
        d["visibility"]=inputs["visibility"]
        if d["stage"]==4 and not coma(token):
            schema.identifier(inputs["crisis_id"],"fresh medical crisis ID")
            if d["crisis"] and d["crisis"]["id"]==inputs["crisis_id"]:raise schema.ValidationError("Use a distinct actual medical crisis ID")
            d["crisis"]={"id":inputs["crisis_id"],"open":True,"quality":0,"roll":None,"outcome":None}
    elif method=="reduce":
        schema.fields(inputs,path,{"amount","threshold"})
        schema.number(inputs["amount"],"actual acute reduction",.000001,d["buildup"])
        schema.number(inputs["threshold"],"reviewed threshold",.000001,LIMIT)
        d["buildup"]-=inputs["amount"];d["threshold"]=inputs["threshold"];d["stage"]=min(d["stage"],stage(d["buildup"],d["threshold"]))
        # Reevaluate on actual reduction only; cannot silently produce new
        # severity from a lower HP threshold. A new qualifying exposure rechecks.
        schema.integer(d["stage"],"Hex medical stage",0,4)
        if d["stage"]!=stage(d["buildup"],d["threshold"]):
            raise schema.ValidationError("Reduction cannot promote Hex; adjudicate the applicable threshold separately")
    elif method=="drain":
        schema.fields(inputs,path,{"eligible_pool_ids","mana_drains","health_damage","damage_mode"})
        if not d["stage"] and not coma(token):raise schema.ValidationError("No active Hex condition to drain")
        available=resources.pool_map(token)
        eligible=set()
        for _,ident in schema.items(inputs["eligible_pool_ids"],"actual eligible mana pools",25):
            schema.identifier(ident,"eligible pool ID")
            pool=available.get(ident)
            if ident in eligible or pool is None or ident!="personal_mana" and pool.get("kind") not in ("enchantment","implement"):
                raise schema.ValidationError("Identify actual distinct personal/applicable enchanted mana pools")
            eligible.add(ident)
        drained=set()
        for _,entry in schema.items(inputs["mana_drains"],"actual applicable mana pools",25):
            schema.fields(entry,path,{"resource_id","amount"})
            ident=entry["resource_id"];schema.identifier(ident,"reserve ID")
            if ident in drained or ident not in eligible:raise schema.ValidationError("Hex drains only distinct actual applicable mana pools")
            drained.add(ident)
            schema.number(entry["amount"],"actual adjudicated mana drain",.000001,resources.MAX_RESOURCE)
            # resources.pool rejects nonexistent/unknown reserves, and normal
            # validation prevents overdraw; no universal drain rule invented.
            resources.apply(state,{"type":"adjust_mystaria_resource","token_id":token["id"],"resource_id":ident,"delta":-entry["amount"],"reason":reason,"dm_confirmed":True},path)
        hp=inputs["health_damage"]
        schema.integer(hp,"actual reviewed Hex HP damage",0,resources.MAX_RESOURCE)
        if inputs["damage_mode"] not in ("manual","automatic"):raise schema.ValidationError("Choose actual reviewed HP routing")
        if hp:
            if any(resources.pool_map(token)[ident]["current"]!=0 for ident in eligible):
                raise schema.ValidationError("Actual reviewed eligible mana pools must be exhausted before Hex HP damage")
            # Which reserves are actually applicable, overflow/protection and
            # personal/enchanted ordering are open; record manual HP only.
            if inputs["damage_mode"]!="manual":raise schema.ValidationError("Hex HP overflow/routing remains DM-adjudicated; record actual HP separately")
        elif not drained and hp==0:raise schema.ValidationError("No actual drain or damage to record")
    elif method=="treat":
        schema.fields(inputs,path,{"quality"})
        c=d["crisis"]
        if not c or not c["open"] or c["roll"] is not None:raise schema.ValidationError("Choose an actual unresolved medical crisis")
        schema.integer(inputs["quality"],"actual effective treatment Quality",1,5)
        c["quality"]=max(c["quality"],inputs["quality"])
    elif method=="resolve_crisis":
        schema.fields(inputs,path,{"d100"})
        c=d["crisis"]
        if not c or not c["open"] or c["roll"] is not None:raise schema.ValidationError("Medical crisis already resolved or absent")
        schema.integer(inputs["d100"],"actual medical outcome d100",1,100)
        p=chances(c["quality"]);r=inputs["d100"]
        c.update(roll=r,outcome="recovery" if r<=p["recovery"] else "transformation" if r<=p["recovery"]+50 else "death")
        # No automatic mutation, character sheet change, HP or awakening.
    elif method=="close_crisis":
        schema.fields(inputs,path,{"exceptional_treatment"})
        c=d["crisis"]
        if type(inputs["exceptional_treatment"]) is not bool or not c or not c["open"] or d["stage"]==4:
            raise schema.ValidationError("Confirm actual resolved medical crisis below coma threshold")
        if c["roll"] is None and not inputs["exceptional_treatment"]:raise schema.ValidationError("Resolve outcome or document actual exceptional treatment")
        c["open"]=False
    elif method=="chronic":
        schema.fields(inputs,path,{"burden_particles","inoculation"})
        d["burden_particles"]=inputs["burden_particles"];d["inoculation"]=inputs["inoculation"]
        # Explicit known values only; no mapping combat buildup to particles,
        # and no automatic modification to persistent character statistics.
    elif method=="visibility":
        schema.fields(inputs,path,{"visibility"});d["visibility"]=inputs["visibility"]
    else:raise schema.ValidationError("Unknown Hex operation")
    validate(d,path)
    log=state.get("mystaria_hex_log",[])
    state["mystaria_hex_log"]=(log+[{"sequence":log[-1]["sequence"]+1 if log else 1,"round":state["combat"]["round"],"token_id":token["id"],
        "method":method,"reason":reason,"before":before,"after":deepcopy(d)}])[-128:]


def validate_log(log):
    previous=0
    for _,e in schema.items(log,"Hex receipts",128):
        schema.fields(e,"Hex receipt",{"sequence","round","token_id","method","reason","before","after"})
        schema.integer(e["sequence"],"Hex sequence",previous+1,schema.MAX_REVISION);previous=e["sequence"]
        if e["round"] is not None:schema.integer(e["round"],"Hex round",1,schema.MAX_REVISION)
        schema.identifier(e["token_id"],"Hex token");schema.text(e["reason"],"Hex ruling",500)
        if e["method"] not in METHODS:raise schema.ValidationError("Unknown Hex receipt")
        validate(e["before"],"prior Hex");validate(e["after"],"result Hex")


def new_combat(state,next_combat):
    if state["combat"]["round"] is None and next_combat["round"] is not None:
        for t in state["tokens"]:
            if "mystaria_hex" in t:t["mystaria_hex"]["environmental_turns"]=[]
