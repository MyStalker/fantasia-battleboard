"""Mystaria turn commitments and DM-adjudicated prepared reaction linkage.

Canon: Codex bd5f666, Combat Nov 27 unified Accuracy/Agility and universal
attack commitment; Magical Media Nov 27 commitment and channel rounding.
"""
from copy import deepcopy
from math import floor

from .. import schema
from ..initiative import initiative_order

OP_TYPES = frozenset({"begin_mystaria_action_turn", "propose_mystaria_action",
                      "transition_mystaria_action", "set_mystaria_turn_hold",
                      "advance_mystaria_turn", "record_mystaria_initiative",
                      "trigger_mystaria_prepared_defense", "resolve_mystaria_prepared_defense",
                      "assert_mystaria_npc_step", "assert_mystaria_npc_boundary"})
ATTACKS = {"quick_attack": 1, "full_attack": 2}
KINDS = (*ATTACKS, "prepare_defense", "item", "other", "status_forfeit")
STATES = ("proposed", "committed", "interrupted", "resolved", "cancelled")
PENDING = {"proposed", "committed", "interrupted"}
TRANSITIONS = {"proposed": {"committed", "cancelled"},
               "committed": {"interrupted", "resolved", "cancelled"},
               "interrupted": {"committed", "resolved", "cancelled"}}
MAX_TURNS = 1000
MAX_ACTIONS = 32
MAX_EVENTS = 128


def new_ledger():
    return {"enabled": False, "turns": [], "events": [], "next_event": 1}


def turn_at(state, round_number, token_id):
    return next((t for t in state.get("mystaria_actions", {}).get("turns", [])
                 if t["round"] == round_number and t["token_id"] == token_id), None)


def pending_reactions(state):
    return [(t, a) for t in state.get("mystaria_actions", {}).get("turns", [])
            for a in t["actions"] if a.get("reaction", {}).get("status") == "pending"]


def current_turn(state):
    c = state["combat"]
    return turn_at(state, c["round"], c["turn_token_id"])


def enabled(state):
    return state.get("mystaria_actions", {}).get("enabled", False)


def nonmovement_spent(turn):
    return turn["prior_actions"] + sum(a["cost"] for a in turn["actions"] if a["spent"])


def offensive_spent(turn):
    return turn["prior_offensive_attack"] or any(a["spent"] and a["kind"] in ATTACKS for a in turn["actions"])


def pending(turn):
    return any(a["status"] in PENDING for a in turn["actions"])


def clear_to_leave(state):
    t = current_turn(state)
    if t and (pending(t) or t["hold"] is not None):
        raise schema.ValidationError("Resolve/cancel the pending action and clear any decision/reaction hold before leaving this turn")


def assert_workable(state, token_id, *, buried_struggle=False):
    from .movement import token_for
    token = token_for(state, token_id, on_turn=True)
    if (token.get("mystaria_resources") or {}).get("unconscious") is True:
        raise schema.ValidationError("A recorded unconscious combatant cannot commit actions")
    from .named_status import restrictions, active
    from .advanced_status import require_turn_review, reviewed_block
    from .hex_status import coma
    from .psychic_status import asleep
    require_turn_review(state,token)
    if restrictions(token)["incapacitated"]:
        other = any(active(token, name) and active(token, name)["severity"] == 2 for name in ("freeze","binding"))
        buried = active(token, "buried")
        if not (buried_struggle and buried and buried["severity"] == 2 and not other and not reviewed_block(token) and not coma(token) and not asleep(token)):
            raise schema.ValidationError("Recorded status incapacitation prevents ordinary actions")
    return token


def require_workable_turn(state, token_id, *, movement=False, buried_struggle=False):
    assert_workable(state, token_id, buried_struggle=buried_struggle)
    turn = current_turn(state)
    if turn is None:
        raise schema.ValidationError("Initialize the active Mystaria action turn first")
    if turn["closed"]:
        raise schema.ValidationError("This turn is closed; use undo for a correction")
    if turn["hold"] is not None:
        raise schema.ValidationError("Clear the DM decision/reaction hold first")
    if movement and pending(turn):
        raise schema.ValidationError("Finish the pending action before committing paid movement")
    return turn



def committed_offense(state, token_id, action_id):
    turn = require_workable_turn(state, token_id)
    schema.identifier(action_id, "action_id")
    action = next((a for a in turn["actions"] if a["id"] == action_id), None)
    if action is None or action["status"] != "committed" or action["kind"] not in ATTACKS:
        raise schema.ValidationError("Resolve an exact committed Quick or Full Attack; resume interrupted attacks first")
    return turn, action


def offensive_target(state, target_id, actor_id, path):
    from ..operations import require_record
    target = require_record(state["tokens"], target_id, "target", path)
    if target.get("kind") == "object" or target["id"] == actor_id or target.get("out_of_combat"):
        raise schema.ValidationError("Choose a different in-combat character as target")
    return target


def attack_modifier(commitment):
    if not isinstance(commitment, str) or commitment not in ATTACKS:
        raise schema.ValidationError("Attack requires a committed Quick or Full Attack")
    return -2 if commitment == "quick_attack" else 0


def attack_hits(d20, total, defense):
    return d20 == 20 or (d20 != 1 and total >= defense)


def movement_turn(state, turn):
    return next((m for m in state.get("mystaria_movement", {}).get("turns", [])
                 if (m["round"], m["token_id"]) == (turn["round"], turn["token_id"])), None)


def movement_cost(state, turn):
    m = movement_turn(state, turn)
    return m["movement_actions"] if m else 0


def metadata(action):
    kind = action["kind"]
    if kind not in ATTACKS:
        return {"attack_modifier": None, "channel_fraction": None, "channel_cap": None}
    fraction = .5 if kind == "quick_attack" else 1
    full = action["full_channel_limit"]
    cap = None if full is None else floor(full * fraction)
    if kind == "quick_attack" and full is not None and full >= 1 and action["minimum_one_mp"]:
        cap = max(1, cap)
    return {"attack_modifier": attack_modifier(kind),
            "channel_fraction": fraction, "channel_cap": cap}


def validate_action(a, path):
    schema.fields(a, path, {"id", "kind", "cost", "description", "trigger", "status", "spent",
                            "full_channel_limit", "minimum_one_mp"}, {"reaction"})
    schema.identifier(a["id"], f"{path}.id")
    if a["kind"] not in KINDS or a["status"] not in STATES or type(a["spent"]) is not bool:
        raise schema.ValidationError(f"{path}: unknown action kind/state")
    schema.integer(a["cost"], f"{path}.cost", 1, 2)
    schema.text(a["description"], f"{path}.description", 500)
    if a["kind"]=="status_forfeit" and (a["cost"]!=1 or a["status"]!="resolved" or not a["spent"]):
        raise schema.ValidationError("A reviewed status forfeiture is a resolved expenditure of one action")
    if a["kind"] in ATTACKS and a["cost"] != ATTACKS[a["kind"]]:
        raise schema.ValidationError("Attack action cost must match Quick/Full commitment")
    if a["kind"] == "prepare_defense":
        schema.text(a["trigger"], f"{path}.trigger", 500)
    elif a["trigger"] is not None:
        raise schema.ValidationError("Only a prepared defense has a predeclared trigger")
    if a["full_channel_limit"] is not None:
        schema.integer(a["full_channel_limit"], f"{path}.full_channel_limit", 0, 1_000_000)
    if type(a["minimum_one_mp"]) is not bool:
        raise schema.ValidationError("Minimum one MP must be explicitly true/false")
    if a["kind"] not in ATTACKS and (a["full_channel_limit"] is not None or a["minimum_one_mp"]):
        raise schema.ValidationError("This preview only gives offensive commitment Channel Limit guidance")
    if a["minimum_one_mp"] and a["kind"] != "quick_attack":
        raise schema.ValidationError("Minimum one MP is only applicable to eligible Quick Attacks")
    if a["status"] == "proposed" and a["spent"] or a["status"] in ("committed", "interrupted", "resolved") and not a["spent"]:
        raise schema.ValidationError("Action state and expenditure disagree")
    if "reaction" in a:
        if a["kind"] != "prepare_defense" or a["status"] != "resolved" or not a["spent"]:
            raise schema.ValidationError("Reaction must reference a resolved, spent preparation")
        reaction = a["reaction"]
        schema.fields(reaction, "reaction", {"status", "attacker_token_id", "attack_round", "attack_action_id",
                                            "trigger_reason", "outcome", "resolution_reason"})
        schema.identifier(reaction["attacker_token_id"], "reaction attacker")
        schema.identifier(reaction["attack_action_id"], "reaction attack")
        schema.integer(reaction["attack_round"], "reaction round", 1, schema.MAX_REVISION)
        schema.text(reaction["trigger_reason"], "confirmed trigger and eligibility", 500)
        if reaction["status"] == "pending":
            if reaction["outcome"] is not None or reaction["resolution_reason"] is not None:
                raise schema.ValidationError("Pending reaction has no outcome")
        elif reaction["status"] == "resolved":
            if reaction["outcome"] not in ("used", "not_used"):
                raise schema.ValidationError("Unknown reaction outcome")
            schema.text(reaction["resolution_reason"], "reaction outcome reason", 500)
        else:
            raise schema.ValidationError("Unknown reaction lifecycle")


def validate_ledger(state):
    ledger = state["mystaria_actions"]
    schema.fields(ledger, "mystaria_actions", {"enabled", "turns", "events", "next_event"})
    if type(ledger["enabled"]) is not bool or (not ledger["enabled"] and ledger["turns"]):
        raise schema.ValidationError("Invalid action ledger activation")
    active = (state["combat"]["round"], state["combat"]["turn_token_id"])
    movements = {(m["round"], m["token_id"]): m for m in state.get("mystaria_movement", {}).get("turns", [])}
    keys = set()
    for i, t in schema.items(ledger["turns"], "action turns", MAX_TURNS):
        path = f"action turns[{i}]"
        schema.fields(t, path, {"round", "token_id", "prior_actions", "prior_offensive_attack",
                                "actions", "hold", "closed"})
        schema.integer(t["round"], path, 1, schema.MAX_REVISION)
        schema.identifier(t["token_id"], path)
        key = (t["round"], t["token_id"])
        if key in keys:
            raise schema.ValidationError("Duplicate action turn")
        keys.add(key)
        schema.integer(t["prior_actions"], path, 0, 2)
        if type(t["prior_offensive_attack"]) is not bool or type(t["closed"]) is not bool:
            raise schema.ValidationError("Invalid action turn flag")
        if t["prior_offensive_attack"] and not t["prior_actions"]:
            raise schema.ValidationError("An already committed attack needs at least one spent action")
        if t["hold"] is not None:
            schema.text(t["hold"], path, 500)
        ids = set()
        for j, a in schema.items(t["actions"], "actions", MAX_ACTIONS):
            validate_action(a, f"{path}.actions[{j}]")
            if a["id"] in ids:
                raise schema.ValidationError("Duplicate action ID in turn")
            ids.add(a["id"])
        if sum(a["status"] in PENDING for a in t["actions"]) > 1:
            raise schema.ValidationError("Only one pending action is supported")
        if (pending(t) or t["hold"] is not None) and (t["closed"] or key != active):
            raise schema.ValidationError("An unresolved action/hold must belong to the open active turn")
        m = movements.get(key)
        spent = nonmovement_spent(t)
        if spent + (m["movement_actions"] if m else 0) > 2:
            raise schema.ValidationError("Movement and nonmovement actions exceed the shared two-action budget")
        if m and m["other_actions"] != spent:
            raise schema.ValidationError("Movement other-actions mirror disagrees with action ledger")
        if int(t["prior_offensive_attack"]) + sum(a["spent"] and a["kind"] in ATTACKS for a in t["actions"]) > 1:
            raise schema.ValidationError("At most one offensive action per turn")
    reactions = pending_reactions(state)
    if len(reactions) > 1:
        raise schema.ValidationError("Resolve the pending prepared defense before opening another")
    for preparation_turn, preparation in reactions:
        reaction = preparation["reaction"]
        current = current_turn(state)
        if (current is None or current["hold"] is None or current["closed"]
                or current["token_id"] != reaction["attacker_token_id"]
                or current["round"] != reaction["attack_round"]
                or preparation_turn["token_id"] == current["token_id"]
                or not any(token["id"] == preparation_turn["token_id"] for token in state["tokens"])
                or not any(a["id"] == reaction["attack_action_id"] and a["kind"] in ATTACKS and a["status"] == "committed"
                           for a in current["actions"])):
            raise schema.ValidationError("Pending defense must hold its exact unresolved attack")
    schema.integer(ledger["next_event"], "action event sequence", 1, schema.MAX_REVISION)
    previous = 0
    for i, e in schema.items(ledger["events"], "action events", MAX_EVENTS):
        path = f"action events[{i}]"
        schema.fields(e, path, {"sequence", "round", "token_id", "kind", "action_id", "reason"}, {"initiative"})
        schema.integer(e["sequence"], path, previous + 1, ledger["next_event"] - 1)
        previous = e["sequence"]
        if e["round"] is not None:
            schema.integer(e["round"], path, 1, schema.MAX_REVISION)
        if e["token_id"] is not None:
            schema.identifier(e["token_id"], path)
        if e["action_id"] is not None:
            schema.identifier(e["action_id"], path)
        if e["kind"] not in (*STATES, "begin", "hold", "clear_hold", "close", "initiative", "advance", "reaction_open", "reaction_close", "npc_step", "status_forfeit"):
            raise schema.ValidationError("Unknown action event")
        schema.text(e["reason"], path, 500)
        if "initiative" in e:
            if e["kind"] != "initiative":
                raise schema.ValidationError("Initiative breakdown requires initiative event")
            d = e["initiative"]
            schema.fields(d, path, {"d20", "agility", "context_modifier", "total"})
            schema.integer(d["d20"], path, 1, 20)
            for k in ("agility", "context_modifier", "total"):
                schema.integer(d[k], path, -1_000_000, 1_000_000)
            if d["total"] != d["d20"] + d["agility"] + d["context_modifier"]:
                raise schema.ValidationError("Initiative total disagrees with supplied roll")


def record(state, kind, reason, *, token_id=None, action_id=None, **detail):
    ledger = state["mystaria_actions"]
    schema.integer(ledger["next_event"], "action event sequence", 1, schema.MAX_REVISION - 1)
    e = {"sequence": ledger["next_event"], "round": state["combat"]["round"],
         "token_id": token_id if token_id is not None else state["combat"]["turn_token_id"],
         "kind": kind, "action_id": action_id, "reason": reason, **detail}
    ledger["next_event"] += 1
    ledger["events"] = (ledger["events"] + [e])[-MAX_EVENTS:]


def add_turn(state, token_id, prior, offensive, reason):
    ledger = state["mystaria_actions"]
    if len(ledger["turns"]) >= MAX_TURNS:
        raise schema.ValidationError("Action ledger full; end combat or use a new encounter")
    t = {"round": state["combat"]["round"], "token_id": token_id,
         "prior_actions": prior, "prior_offensive_attack": offensive,
         "actions": [], "hold": None, "closed": False}
    m = movement_turn(state, t)
    if m and prior != m["other_actions"]:
        raise schema.ValidationError("Prior actions must match recorded movement other-actions")
    ledger["enabled"] = True
    ledger["turns"].append(t)
    record(state, "begin", reason, token_id=token_id)
    return t


def initialize_new_turn(state):
    if not enabled(state):
        return
    c = state["combat"]
    if c["round"] is None or c["turn_token_id"] is None or current_turn(state) is not None:
        return
    # Pre-upgrade nonmovement spending must be classified explicitly by DM.
    candidate = {"round": c["round"], "token_id": c["turn_token_id"]}
    m = movement_turn(state, candidate)
    if m and m["other_actions"]:
        return
    add_turn(state, c["turn_token_id"], 0, False, "New tracked turn")


def before_combat_change(state, combat):
    prev = state["combat"]
    if (prev["round"], prev["turn_token_id"]) == (combat["round"], combat["turn_token_id"]):
        return
    close_current(state)
    if prev["round"] is None and combat["round"] is not None and enabled(state):
        state["mystaria_actions"]["turns"] = []


def close_current(state):
    clear_to_leave(state)
    t = current_turn(state)
    if t and not t["closed"]:
        t["closed"] = True
        record(state, "close", "DM-confirmed turn boundary")


def ensure_capacity(state, turn, a):
    if nonmovement_spent(turn) + movement_cost(state, turn) + a["cost"] > 2:
        raise schema.ValidationError("Not enough actions remaining (includes movement commitment)")
    if a["kind"] in ATTACKS and offensive_spent(turn):
        raise schema.ValidationError("Only one offensive attack action may be committed per turn")


def forfeit_status_action(state,token_id,action_id,reason):
    """One DM-confirmed lost Lightning action, not a voluntary commitment."""
    schema.require_capability(state,"advanced_status_effects")
    t=current_turn(state)
    if t is None or t["token_id"]!=token_id or t["closed"] or t["hold"] is not None or pending(t):
        raise schema.ValidationError("Initialize the exact open action turn and resolve pending decisions before recording action loss")
    schema.identifier(action_id,"status forfeiture action ID")
    if len(t["actions"])>=MAX_ACTIONS or any(a["id"]==action_id or a["kind"]=="status_forfeit" for a in t["actions"]):
        raise schema.ValidationError("A status forfeiture is already recorded or action ID is not fresh")
    a={"id":action_id,"kind":"status_forfeit","cost":1,"description":"Lightning — forfeited action","trigger":None,
       "status":"resolved","spent":True,"full_channel_limit":None,"minimum_one_mp":False}
    ensure_capacity(state,t,a)
    validate_action(a,"status forfeiture")
    t["actions"].append(a)
    m=movement_turn(state,t)
    if m:m["other_actions"]=nonmovement_spent(t)
    record(state,"status_forfeit",reason,action_id=action_id)


def spend_burial_action(state, actor_id, action_id, reason, *, struggle):
    """Atomic, exact one-action expense for the dedicated environmental rules only."""
    schema.require_capability(state, "environmental_impacts")
    turn = require_workable_turn(state, actor_id, buried_struggle=struggle)
    schema.identifier(action_id, "Buried counter action ID")
    if pending(turn) or len(turn["actions"]) >= MAX_ACTIONS or any(a["id"] == action_id for a in turn["actions"]):
        raise schema.ValidationError("Resolve pending action and use a fresh action ID for the Buried counter")
    a = {"id":action_id,"kind":"other","cost":1,"description":"Struggle against debris" if struggle else "Allied debris rescue",
         "trigger":None,"status":"proposed","spent":False,"full_channel_limit":None,"minimum_one_mp":False}
    validate_action(a, "Buried counter")
    ensure_capacity(state, turn, a)
    turn["actions"].append(a)
    record(state, "proposed", a["description"], action_id=action_id)
    a.update(status="committed",spent=True)
    m = movement_turn(state, turn)
    if m:
        m["other_actions"] = nonmovement_spent(turn)
    record(state, "committed", reason, action_id=action_id)
    a["status"] = "resolved"
    record(state, "resolved", reason, action_id=action_id)


def prepared_reaction(state, op, path):
    """Bind a predeclared defense to a committed attack before its outcome.

    Explicit DM trigger eligibility and actual player choices are required;
    no duration, damage mitigation, mana expenditure or coverage is inferred.
    """
    from ..operations import require_record
    common = {"type", "dm_confirmed", "token_id", "preparation_round", "preparation_action_id", "reason"}
    opening = op["type"] == "trigger_mystaria_prepared_defense"
    schema.fields(op, path, common | ({"attacker_token_id", "attack_action_id"} if opening
                                      else {"outcome", "player_decision_complete"}))
    schema.text(op["reason"], "prepared defense reason", 500)
    schema.integer(op["preparation_round"], "preparation round", 1, schema.MAX_REVISION)
    schema.identifier(op["preparation_action_id"], "preparation action ID")
    defender = require_record(state["tokens"], op["token_id"], "defender", path)
    from .named_status import restrictions
    prior = turn_at(state, op["preparation_round"], defender["id"])
    preparation = next((a for a in prior["actions"] if a["id"] == op["preparation_action_id"]), None) if prior else None
    if preparation is None or preparation["kind"] != "prepare_defense" or preparation["status"] != "resolved" or not preparation["spent"]:
        raise schema.ValidationError("Select an actual spent, resolved preparation with a declared trigger")
    if opening:
        if defender.get("kind") == "object" or defender.get("out_of_combat") or (defender.get("mystaria_resources") or {}).get("unconscious") is True or restrictions(defender)["incapacitated"]:
            raise schema.ValidationError("Choose an eligible prepared defender")
        if pending_reactions(state):
            raise schema.ValidationError("Resolve the pending prepared defense first")
        if "reaction" in preparation:
            raise schema.ValidationError("This preparation already has an adjudicated trigger")
        attacker, attack = committed_offense(state, op["attacker_token_id"], op["attack_action_id"])
        if attacker["token_id"] == defender["id"] or prior["round"] > attacker["round"] or not prior["closed"]:
            raise schema.ValidationError("Preparation must come from the defender's completed earlier turn")
        preparation["reaction"] = {"status": "pending", "attacker_token_id": attacker["token_id"],
                                    "attack_round": attacker["round"], "attack_action_id": attack["id"],
                                    "trigger_reason": op["reason"], "outcome": None, "resolution_reason": None}
        attacker["hold"] = "Prepared defense reaction pending"
        record(state, "reaction_open", op["reason"], token_id=defender["id"], action_id=preparation["id"])
        return
    active = current_turn(state)
    reaction = preparation.get("reaction", {})
    if reaction.get("status") != "pending" or not active or not active["hold"]:
        raise schema.ValidationError("No matching pending prepared defense")
    if (active["token_id"], active["round"]) != (reaction["attacker_token_id"], reaction["attack_round"]):
        raise schema.ValidationError("Prepared defense no longer matches the current attack")
    if type(op["player_decision_complete"]) is not bool or defender.get("player_character") and not op["player_decision_complete"]:
        raise schema.ValidationError("Confirm the player's actual reaction decision before resolving")
    if op["outcome"] not in ("used", "not_used"):
        raise schema.ValidationError("Record whether this defense was used or not used")
    if op["outcome"] == "used" and ((defender.get("mystaria_resources") or {}).get("unconscious") is True or restrictions(defender)["incapacitated"]):
        raise schema.ValidationError("A recorded incapacitated combatant cannot use an ordinary prepared defense")
    reaction.update(status="resolved", outcome=op["outcome"], resolution_reason=op["reason"])
    active["hold"] = None
    record(state, "reaction_close", op["reason"], token_id=defender["id"], action_id=preparation["id"])


def apply(state, operation, path, *, preview=False, before_boundary=None):
    from ..operations import apply_operation, require_record
    schema.require_capability(state, "action_ledger")
    if operation.get("dm_confirmed") is not True:
        raise schema.ValidationError("Explicit DM confirmation required")
    kind = operation["type"]
    ledger = state.setdefault("mystaria_actions", new_ledger())
    common = {"type", "dm_confirmed"}
    if kind in ("assert_mystaria_npc_step", "assert_mystaria_npc_boundary"):
        schema.require_capability(state, "npc_sequences")
        schema.fields(operation, path, common | {"token_id", "round"} |
                      ({"reason"} if kind == "assert_mystaria_npc_step" else {"advanced"}))
        actor = require_record(state["tokens"], operation["token_id"], "NPC actor", path)
        schema.integer(operation["round"], "planned round", 1, schema.MAX_REVISION)
        actual = (state["combat"]["round"], state["combat"]["turn_token_id"])
        intended = (operation["round"], actor["id"])
        if kind == "assert_mystaria_npc_boundary":
            if type(operation["advanced"]) is not bool or (actual != intended) != operation["advanced"]:
                raise schema.ValidationError("NPC sequence did not reach its approved boundary; review the unresolved turn separately")
            return
        if (actual != intended or actor.get("player_character") is not False
                or actor.get("kind") == "object" or actor.get("out_of_combat")
                or actor["id"] not in {t["id"] for t in initiative_order(state)}):
            raise schema.ValidationError("NPC step must match the current explicitly non-player actor and round")
        turn = current_turn(state)
        if not enabled(state) or not turn or turn["closed"] or turn["hold"] is not None:
            raise schema.ValidationError("NPC sequence requires an initialized open turn without a decision/reaction hold")
        schema.text(operation["reason"], "DM reaction and boundary review", 500)
        record(state, "npc_step", operation["reason"])
        return
    if kind in ("trigger_mystaria_prepared_defense", "resolve_mystaria_prepared_defense"):
        schema.require_capability(state, "prepared_defenses")
        return prepared_reaction(state, operation, path)
    if kind == "record_mystaria_initiative":
        schema.fields(operation, path, common | {"token_id", "d20", "agility", "context_modifier", "reason"})
        token = require_record(state["tokens"], operation["token_id"], "token", path)
        if token.get("kind") == "object" or token.get("out_of_combat"):
            raise schema.ValidationError("Initiative requires an eligible combatant")
        d = {k: operation[k] for k in ("d20", "agility", "context_modifier")}
        schema.integer(d["d20"], "initiative d20", 1, 20)
        for k in ("agility", "context_modifier"):
            schema.integer(d[k], k, -1_000_000, 1_000_000)
        d["total"] = sum(d.values())
        schema.integer(d["total"], "initiative total", -1_000_000, 1_000_000)
        schema.text(operation["reason"], "initiative reason", 500)
        apply_operation(state, {"type": "set_token_properties", "token_id": token["id"],
                                "properties": {"initiative": d["total"]}, "dm_confirmed": True}, path)
        record(state, "initiative", operation["reason"], token_id=token["id"], initiative=d)
        return
    if kind == "advance_mystaria_turn":
        schema.fields(operation, path, common | {"token_id", "player_decision_complete", "reason"},
                      {"burning_manual_note", "burning_proper_turn"})
        schema.text(operation["reason"], "turn advance reason", 500)
        c = state["combat"]
        if operation["token_id"] != c["turn_token_id"]:
            raise schema.ValidationError("Advance must identify current actor (null to start)")
        if type(operation["player_decision_complete"]) is not bool:
            raise schema.ValidationError("Player decision confirmation must be boolean")
        clear_to_leave(state)
        if c["turn_token_id"] is not None:
            actor = require_record(state["tokens"], c["turn_token_id"], "token", path)
            if actor.get("player_character") and not operation["player_decision_complete"]:
                raise schema.ValidationError("Confirm the player decision is complete before advancing")
            if not enabled(state) or current_turn(state) is None:
                raise schema.ValidationError("Initialize the current action turn, including prior actions, before advancing")
        if c["turn_token_id"] is not None:
            from .named_status import end_turn
            if not end_turn(state, actor, operation, path, preview=preview):
                return
        ordered = initiative_order(state)
        if not ordered:
            raise schema.ValidationError("Set initiative before advancing combat")
        groups = {}
        for token in ordered:
            groups.setdefault(token["initiative"], []).append(token["id"])
        explicit_order = set(c.get("order", []))
        if any(len(group) > 1 and not set(group) <= explicit_order for group in groups.values()):
            raise schema.ValidationError("Resolve tied initiative by the DM's explicit order before advancing")
        order = [t["id"] for t in ordered]
        index = order.index(c["turn_token_id"]) + 1 if c["turn_token_id"] in order else 0
        new = {**c, "round": (c["round"] or 1) + (index == len(order)),
               "turn_token_id": order[index % len(order)]}
        from .advanced_status import finish_turn
        finish_turn(state,new)
        from .toxicity import finish_turn as check_toxicity
        check_toxicity(state,new)
        if before_boundary is not None:
            before_boundary(deepcopy(state))
        ledger["enabled"] = True
        record(state, "advance", operation["reason"])
        apply_operation(state, {"type": "set_combat", "combat": new, "dm_confirmed": True}, path)
        return
    if kind == "begin_mystaria_action_turn":
        schema.fields(operation, path, common | {"token_id", "prior_actions", "prior_offensive_attack", "reason"})
        from .movement import token_for
        token_for(state, operation["token_id"], on_turn=True)
        if current_turn(state):
            raise schema.ValidationError("Action turn already initialized; no reset or refund")
        prior = operation["prior_actions"]
        offensive = operation["prior_offensive_attack"]
        schema.integer(prior, "prior nonmovement actions", 0, 2)
        if type(offensive) is not bool or offensive and not prior:
            raise schema.ValidationError("Explicitly classify any previous offensive commitment")
        schema.text(operation["reason"], "turn adoption reason", 500)
        add_turn(state, operation["token_id"], prior, offensive, operation["reason"])
        return
    t = current_turn(state)
    if not t or t["closed"] or operation.get("token_id") != t["token_id"]:
        raise schema.ValidationError("Operation requires the open active action turn")
    if kind == "set_mystaria_turn_hold":
        if pending_reactions(state):
            raise schema.ValidationError("Resolve the linked prepared defense before changing this hold")
        schema.fields(operation, path, common | {"token_id", "hold", "reason"})
        schema.text(operation["reason"], "hold reason", 500)
        if operation["hold"] is not None:
            schema.text(operation["hold"], "decision or reaction hold", 500)
        t["hold"] = operation["hold"]
        record(state, "hold" if t["hold"] else "clear_hold", operation["reason"])
        return
    if kind == "propose_mystaria_action":
        schema.fields(operation, path, common | {"token_id", "action"})
        require_workable_turn(state, t["token_id"])
        if pending(t):
            raise schema.ValidationError("Resolve or cancel the pending action first")
        if len(t["actions"]) >= MAX_ACTIONS:
            raise schema.ValidationError("Too many action proposals; use undo instead of repeated cancellations")
        raw = operation["action"]
        schema.fields(raw, "proposed action", {"id", "kind", "cost", "description", "trigger",
                                              "full_channel_limit", "minimum_one_mp"})
        a = {**raw, "status": "proposed", "spent": False}
        validate_action(a, "proposed action")
        if any(x["id"] == a["id"] for x in t["actions"]):
            raise schema.ValidationError("Action ID already exists for this turn")
        ensure_capacity(state, t, a)
        t["actions"].append(a)
        record(state, "proposed", a["description"], action_id=a["id"])
        return
    if kind != "transition_mystaria_action":
        raise schema.ValidationError("Unknown action operation")
    if pending_reactions(state):
        raise schema.ValidationError("Resolve the prepared defense before changing this attack")
    schema.fields(operation, path, common | {"token_id", "action_id", "status", "reason"})
    schema.identifier(operation["action_id"], "action_id")
    a = next((a for a in t["actions"] if a["id"] == operation["action_id"]), None)
    status = operation["status"]
    if a is None or not isinstance(status, str) or status not in TRANSITIONS.get(a["status"], set()):
        raise schema.ValidationError("Illegal action state transition")
    schema.text(operation["reason"], "action transition reason", 500)
    if status == "committed":
        require_workable_turn(state, t["token_id"])
        if not a["spent"]:
            ensure_capacity(state, t, a)
            a["spent"] = True
            m = movement_turn(state, t)
            if m:
                m["other_actions"] = nonmovement_spent(t)
    # Resolving/cancelling an interruption is explicit adjudication, not a refund.
    a["status"] = status
    record(state, status, operation["reason"], action_id=a["id"])


def summary(state):
    t = current_turn(state)
    if t:
        move = movement_cost(state, t)
        spent = nonmovement_spent(t)
        current = {**t, "actions": [{**a, **metadata(a)} for a in t["actions"]],
                   "movement_actions": move, "nonmovement_actions": spent,
                   "remaining_actions": 0 if t["closed"] else 2 - move - spent,
                   "offensive_committed": offensive_spent(t), "blocked": pending(t) or t["hold"] is not None}
    else:
        current = None
    ledger = state.get("mystaria_actions", new_ledger())
    return {"enabled": ledger["enabled"], "current_turn": current,
            "latest_event": ledger["events"][-1] if ledger["events"] else None}


def tactical_ledger(state):
    saved = deepcopy(state["mystaria_actions"])
    saved["events"] = []
    for turn in saved["turns"]:
        if turn["hold"] is not None:
            turn["hold"] = "Recovered unresolved DM hold"
        for a in turn["actions"]:
            a["description"] = "Recovered action"
            if a["trigger"] is not None:
                a["trigger"] = "Recovered preparation; review original DM trigger"
            if "reaction" in a:
                a["reaction"]["trigger_reason"] = "Recovered trigger; review original DM record"
                if a["reaction"]["resolution_reason"] is not None:
                    a["reaction"]["resolution_reason"] = "Recovered reaction outcome"
    return saved
