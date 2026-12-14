"""Current environmental Buried rules; physical clearance and timing remain DM-adjudicated."""
from copy import deepcopy

from .. import schema
from . import actions, resources, statuses

APPLY = "apply_mystaria_burial"
COUNTER = "counter_mystaria_burial"
BREAK = "break_mystaria_burial"
OP_TYPES = frozenset({APPLY, COUNTER, BREAK})
SCALES = {"minor":100,"substantial":300,"room":750,"building":1500,"monumental":3000}
DENSITY = {"thin":.5,"medium":1,"dense":2}
KEY = "buried"


def buildup(scale, density, protection):
    if not isinstance(scale,str) or not isinstance(density,str) or scale not in SCALES or density not in DENSITY or protection not in ("full","cover","escape","strong_cover"):
        raise schema.ValidationError("Select actual debris scale, density and adjudicated protection")
    factor = {"full":1,"cover":.5,"escape":0,"strong_cover":0}[protection]
    # Preserve exact fractional buildup; canon leaves rounding open.
    return SCALES[scale] * DENSITY[density] * factor


def profile():
    return {"profile":"buried","part":None,"location":None,"burning_next":None}


def reviewed_thresholds(hp):
    schema.number(hp,"DM-reviewed effective status HP",.000001,statuses.MAX_POINTS/2)
    return {"standard":hp,"advanced":2*hp}


def get_track(token):
    return next((t for t in token.get("mystaria_statuses",[]) if t["id"] == KEY),None)


def store(state,token,before,after,kind,reason):
    updated = [t for t in token.get("mystaria_statuses",[]) if t["id"] != KEY]
    if after is not None:
        updated.append(after)
    statuses.validate_tracks(updated,"environmental Buried status")
    token["mystaria_statuses"] = updated
    statuses.record(state,token,KEY,kind,reason,before,after)


def resize(track, points, thresholds, *, no_promotion=False):
    result = deepcopy(track)
    result["buildup"] = max(0,points)
    result["thresholds"] = thresholds
    tier = statuses.severity(result["buildup"],thresholds)
    if no_promotion and tier > track["severity"]:
        raise schema.ValidationError("This reviewed threshold would promote Burial during reduction; use the last confirmed H or adjudicate new qualifying Burial")
    result["severity"] = tier
    if tier:
        result["named_effect"] = profile()
    else:
        result.pop("named_effect",None)
    return result


def apply(state,op,path):
    from ..operations import require_record
    schema.require_capability(state,"environmental_impacts")
    schema.fields(op,path,{"type","token_id","inputs","reason","dm_confirmed"})
    if op["dm_confirmed"] is not True:
        raise schema.ValidationError("Explicit DM confirmation required for Burial")
    schema.text(op["reason"],"actual physical restraint/clearance ruling",500)
    token = require_record(state["tokens"],op["token_id"],"Buried character",path)
    if token.get("kind","character") != "character":
        raise schema.ValidationError("Buried tracks actual restrained characters, not objects")
    before = get_track(token)
    if any(t["id"] != KEY and t["name"].strip().casefold() == "buried" for t in token.get("mystaria_statuses",[])):
        raise schema.ValidationError("Review and reconcile existing manual Buried tracks before applying dedicated environmental rules")
    if before is not None and not before.get("environmental_burial"):
        raise schema.ValidationError("Existing manual Buried track requires review/removal before using dedicated environmental mechanics")
    inputs = op["inputs"]
    if op["type"] == APPLY:
        schema.fields(inputs,path,{"scale","density","protection","effective_hp","source","visibility"})
        amount = buildup(inputs["scale"],inputs["density"],inputs["protection"])
        if amount <= 0:
            raise schema.ValidationError("No restraint survived the escape or sufficient cover")
        thresholds = reviewed_thresholds(inputs["effective_hp"])
        schema.text(inputs["source"],"actual trapping debris source",300)
        if inputs["visibility"] not in ("dm","player"):
            raise schema.ValidationError("Choose Burial visibility")
        track = {"id":KEY,"name":"Buried","source":inputs["source"],"mode":"custom","visibility":inputs["visibility"],
                 "buildup":0,"severity":0,"thresholds":thresholds,"buildup_due_round":None,"active_due_round":None,
                 "clock_review":False,"effect":"Environmental physical restraint; no ongoing crushing damage",
                 "environmental_burial":True}
        points = (before["buildup"] if before else 0) + amount
        # As with ordinary buildup, new qualifying contact cannot reduce an
        # existing severity merely because effective status HP changed.
        after = resize(track,points,thresholds)
        if before and after["severity"] < before["severity"]:
            raise schema.ValidationError("New Burial would reduce an existing tier; adjudicate threshold timing before applying")
        store(state,token,before,after,"burial_apply",
              f"Burial +{amount:g}; H={thresholds['standard']:g}. {op['reason']}"[:500])
        return
    if before is None or before["buildup"] <= 0:
        raise schema.ValidationError("No physical Burial buildup to counter")
    if op["type"] == BREAK:
        schema.fields(inputs,path,{"player_decision_confirmed"})
        if inputs["player_decision_confirmed"] is not True:
            raise schema.ValidationError("Confirm actual decision to sacrifice the still-dormant Guard")
        r = deepcopy(token.get("mystaria_resources") or resources.blank_resources())
        guard = r["shimmer"]
        maximum = token.get("hp",{}).get("max")
        if (before["severity"] != 2 or r["qualifying_hero"] is not True or not maximum
                or guard["state"] != "dormant" or guard["max"] != maximum or guard["current"] != maximum
                or r["unconscious"] is not False or token.get("hp",{}).get("current") is None
                or token["hp"]["current"] <= 0):
            raise schema.ValidationError("Buried II status Break requires eligible Hero, conscious and intact dormant Guard after impact")
        guard.update(state="broken",current=0)
        r["break_hours_remaining"] = 24
        resources.apply(state,{"type":"set_mystaria_resources","token_id":token["id"],"resources":r,
                               "reason":op["reason"],"dm_confirmed":True},path)
        after = resize(before,before["thresholds"]["standard"],before["thresholds"],no_promotion=True)
        store(state,token,before,after,"burial_break",op["reason"])
        return
    schema.fields(inputs,path,{"method","effective_hp"},{"action_id","actor_token_id","effective_str","amount","player_decision_confirmed"})
    method = inputs["method"]
    thresholds = reviewed_thresholds(inputs["effective_hp"])
    if method == "struggle":
        schema.fields(inputs,path,{"method","effective_hp","action_id","effective_str","player_decision_confirmed"})
        if inputs["player_decision_confirmed"] is not True:
            raise schema.ValidationError("Confirm actual choice to struggle")
        schema.number(inputs["effective_str"],"supplied effective STR",-resources.MAX_RESOURCE,resources.MAX_RESOURCE)
        if not before["severity"]:
            raise schema.ValidationError("Only actual active Burial allows a dedicated struggle action")
        amount = max(1,2*inputs["effective_str"])
        actions.spend_burial_action(state,token["id"],inputs["action_id"],op["reason"],struggle=True)
    elif method == "ally_rescue":
        schema.fields(inputs,path,{"method","effective_hp","actor_token_id","action_id","player_decision_confirmed"})
        if inputs["player_decision_confirmed"] is not True or inputs["actor_token_id"] == token["id"] or before["severity"] == 0:
            raise schema.ValidationError("Confirm actual eligible ally rescue action")
        amount = thresholds["standard"] * (.5 if before["severity"] == 1 else .25)
        actions.spend_burial_action(state,inputs["actor_token_id"],inputs["action_id"],op["reason"],struggle=False)
    elif method in ("debris_damage","material_cleared"):
        schema.fields(inputs,path,{"method","effective_hp","amount"})
        schema.number(inputs["amount"],"actual cleared buildup",.000001,statuses.MAX_POINTS)
        if method == "debris_damage" and before["severity"] == 2:
            raise schema.ValidationError("An advanced Buried victim cannot use ordinary attacks; use struggle or externally adjudicated material clearance")
        amount = inputs["amount"]
    else:
        raise schema.ValidationError("Choose struggle, ally rescue, victim debris damage or actual material cleared")
    after = resize(before,before["buildup"]-amount,thresholds,no_promotion=True)
    store(state,token,before,after,"burial_reduce",f"Burial −{amount:g}; H={thresholds['standard']:g}. {op['reason']}"[:500])
