"""Mystaria turn-local movement ledger.

Canon: Codex bd5f666, 22_Combat_Endurance_and_Shimmer_Guard.md Nov 22
movement scaling and Double Dash approval. Ordinary action cost and distance
metric are table rulings, never implied by the working ruleset version.
"""
from copy import deepcopy
from math import hypot, floor

from .. import schema

DEFAULT_POLICY = {"distance_method": "manual", "ordinary_action_cost": None,
                  "ruling": "Unresolved; use explicit DM adjudication"}
COMMITMENT_MULTIPLIERS = {"ordinary": 1, "dash": 2, "double_dash": 4}
OP_TYPES = frozenset({"set_movement_policy", "begin_movement_turn", "set_movement_other_actions",
                     "spend_movement", "displace_token"})
MAX_TURNS = 1000
MAX_EVENTS = 128
MAX_WAYPOINTS = 32
MAX_FEET = 1_000_000_000


def new_ledger():
    return {"policy": deepcopy(DEFAULT_POLICY), "turns": [], "events": [], "next_event": 1}


def ordinary_allowance(proficiency):
    schema.number(proficiency, "effective movement proficiency", 0, 10000)
    return min(80, 30 + 5 * floor(proficiency / 2))


def action_cost(commitment, policy):
    if commitment == "ordinary":
        cost = policy["ordinary_action_cost"]
        if cost is None:
            raise schema.ValidationError("Ordinary movement action cost is unresolved; set the DM's encounter ruling first")
        return cost
    return {"dash": 1, "double_dash": 2}[commitment]


def validate_policy(policy, path):
    schema.fields(policy, path, {"distance_method", "ordinary_action_cost", "ruling"})
    if policy["distance_method"] not in ("manual", "euclidean", "layered_euclidean"):
        raise schema.ValidationError(f"{path}: unknown movement measurement ruling")
    if policy["ordinary_action_cost"] is not None:
        schema.integer(policy["ordinary_action_cost"], f"{path}.ordinary_action_cost", 0, 1)
    schema.text(policy["ruling"], f"{path}.ruling", 300)


def validate_point(point, path):
    schema.fields(point, path, {"x", "y", "z_ft"})
    for axis in ("x", "y"):
        schema.number(point[axis], f"{path}.{axis}", 0, schema.MAX_SQUARES)
    schema.number(point["z_ft"], f"{path}.z_ft", -schema.MAX_ELEVATION, schema.MAX_ELEVATION)


def validate_base(base, path):
    schema.fields(base, path, {"effective_proficiency", "override_ft", "ruling"})
    proficiency, override = base["effective_proficiency"], base["override_ft"]
    if (proficiency is None) == (override is None):
        raise schema.ValidationError(f"{path}: provide effective Movement proficiency or a DM-set ordinary allowance, not both")
    if override is not None:
        schema.number(override, f"{path}.override_ft", 0, MAX_FEET / 4)
        schema.text(base["ruling"], f"{path}.ruling", 300)
        return override
    if base["ruling"] is not None:
        schema.text(base["ruling"], f"{path}.ruling", 300)
    return ordinary_allowance(proficiency)


def validate_ledger(ledger):
    schema.fields(ledger, "mystaria_movement", {"policy", "turns", "events", "next_event"})
    validate_policy(ledger["policy"], "movement policy")
    schema.integer(ledger["next_event"], "movement event sequence", 1, schema.MAX_REVISION)
    keys = set()
    for i, turn in schema.items(ledger["turns"], "movement turns", MAX_TURNS):
        path = f"movement turns[{i}]"
        schema.fields(turn, path, {"round", "token_id", "policy", "base", "commitment", "allowance_ft",
                                   "movement_actions", "other_actions", "spent_ft", "move_count"})
        schema.integer(turn["round"], f"{path}.round", 1, schema.MAX_REVISION)
        schema.identifier(turn["token_id"], f"{path}.token_id")
        key = (turn["round"], turn["token_id"])
        if key in keys:
            raise schema.ValidationError("Duplicate movement turn")
        keys.add(key)
        validate_policy(turn["policy"], f"{path}.policy")
        base = validate_base(turn["base"], f"{path}.base")
        if not isinstance(turn["commitment"], str) or turn["commitment"] not in COMMITMENT_MULTIPLIERS:
            raise schema.ValidationError("Unknown movement commitment")
        expected = base * COMMITMENT_MULTIPLIERS[turn["commitment"]]
        schema.number(turn["allowance_ft"], f"{path}.allowance_ft", 0, MAX_FEET)
        if turn["allowance_ft"] != expected:
            raise schema.ValidationError("Movement allowance does not match its commitment")
        schema.integer(turn["movement_actions"], f"{path}.movement_actions", 0, 2)
        if action_cost(turn["commitment"], turn["policy"]) != turn["movement_actions"]:
            raise schema.ValidationError("Movement action cost does not match commitment")
        schema.integer(turn["other_actions"], f"{path}.other_actions", 0, 2 - turn["movement_actions"])
        schema.number(turn["spent_ft"], f"{path}.spent_ft", 0, turn["allowance_ft"])
        schema.integer(turn["move_count"], f"{path}.move_count", 0, schema.MAX_REVISION)
        if (turn["move_count"] == 0) != (turn["spent_ft"] == 0):
            raise schema.ValidationError("Movement count and expenditure disagree")
    previous = 0
    for i, event in schema.items(ledger["events"], "movement events", MAX_EVENTS):
        path = f"movement events[{i}]"
        schema.fields(event, path, {"sequence", "kind", "token_id", "round", "path", "mode", "geometric_ft",
                                    "cost_ft", "cost_source", "retreat", "first_retreat_tile_exempt",
                                    "terrain_candidates", "ruling"})
        schema.integer(event["sequence"], f"{path}.sequence", previous + 1, ledger["next_event"] - 1)
        previous = event["sequence"]
        if event["kind"] not in ("paid", "forced", "teleport"):
            raise schema.ValidationError(f"{path}: unknown kind")
        schema.identifier(event["token_id"], f"{path}.token_id")
        if event["round"] is not None:
            schema.integer(event["round"], f"{path}.round", 1, schema.MAX_REVISION)
        for j, point in schema.items(event["path"], f"{path}.path", MAX_WAYPOINTS + 1):
            validate_point(point, f"{path}.path[{j}]")
        if len(event["path"]) < 2:
            raise schema.ValidationError("Movement event needs a start and destination")
        if event["mode"] not in (*schema.MOVEMENT_MODES, "forced"):
            raise schema.ValidationError(f"{path}: unknown mode")
        schema.number(event["geometric_ft"], f"{path}.geometric_ft", 0, MAX_FEET)
        schema.number(event["cost_ft"], f"{path}.cost_ft", 0, MAX_FEET)
        if event["cost_source"] not in ("dm", "euclidean", "configured_terrain", "not_ordinary_movement"):
            raise schema.ValidationError(f"{path}: unknown cost source")
        if event["kind"] != "paid" and (event["cost_ft"] != 0 or event["cost_source"] != "not_ordinary_movement"):
            raise schema.ValidationError("Displacement cannot spend ordinary movement")
        if event["kind"] == "paid" and (event["cost_ft"] <= 0 or event["cost_source"] == "not_ordinary_movement"):
            raise schema.ValidationError("Paid movement needs positive cost")
        for name in ("retreat", "first_retreat_tile_exempt"):
            if type(event[name]) is not bool:
                raise schema.ValidationError(f"{path}.{name}: expected boolean")
        if event["first_retreat_tile_exempt"] and (event["kind"] != "paid" or not event["retreat"]):
            raise schema.ValidationError("Retreat exemption requires paid retreat movement")
        for j, region in schema.items(event["terrain_candidates"], f"{path}.terrain_candidates", 1000):
            schema.identifier(region, f"{path}.terrain_candidates[{j}]")
        schema.text(event["ruling"], f"{path}.ruling", 500)


def current_turn(state):
    combat = state["combat"]
    if combat["round"] is None or combat["turn_token_id"] is None:
        return None
    return next((turn for turn in state.get("mystaria_movement", {}).get("turns", [])
                 if turn["round"] == combat["round"] and turn["token_id"] == combat["turn_token_id"]), None)


def reset_for_new_combat(state, previous, next_combat):
    # Previous-turn navigation is not a new turn. Preserve each round/token entry.
    if previous["round"] is None and next_combat["round"] is not None and "mystaria_movement" in state:
        state["mystaria_movement"]["turns"] = []


def token_for(state, token_id, *, on_turn):
    schema.identifier(token_id, "movement token_id")
    token = next((token for token in state["tokens"] if token["id"] == token_id), None)
    if token is None or token.get("kind") == "object":
        raise schema.ValidationError("Movement requires an existing character token")
    if on_turn and (token.get("out_of_combat") or state["combat"]["round"] is None
                    or state["combat"]["turn_token_id"] != token_id):
        raise schema.ValidationError("Paid movement requires the active combatant's turn")
    return token


def segment_distance(a, b, scale):
    return hypot((a["x"] - b["x"]) * scale, (a["y"] - b["y"]) * scale, a["z_ft"] - b["z_ft"])


def terrain_candidates(state, token, points):
    # Conservative horizontal bounding boxes expanded by body footprint. Include
    # possible contacts at other elevations; never declare collision or safety.
    candidates = []
    w, h = token["footprint"]["w"] / 2, token["footprint"]["h"] / 2
    for region in state["terrain"]:
        left, right = region["x"] - w, region["x"] + region["width"] + w
        top, bottom = region["y"] - h, region["y"] + region["height"] + h
        for a, b in zip(points, points[1:]):
            if max(a["x"], b["x"]) >= left and min(a["x"], b["x"]) <= right and max(a["y"], b["y"]) >= top and min(a["y"], b["y"]) <= bottom:
                candidates.append(region["id"])
                break
    return candidates


def apply(state, operation, path):
    schema.require_capability(state, "movement_ledger")
    if operation.get("dm_confirmed") is not True:
        raise schema.ValidationError(f"{path}: explicit DM confirmation required")
    kind = operation["type"]
    ledger = state.setdefault("mystaria_movement", new_ledger())
    if kind == "set_movement_policy":
        schema.fields(operation, path, {"type", "policy", "dm_confirmed"})
        # Current commitment retains the exact policy used. New rulings apply
        # to future uncommitted turns, not spent movement.
        validate_policy(operation["policy"], path)
        ledger["policy"] = deepcopy(operation["policy"])
        return
    token = token_for(state, operation.get("token_id"), on_turn=kind != "displace_token")
    turn = current_turn(state)
    from . import actions as action_module, named_status, advanced_status
    action_turn = None
    if kind != "displace_token":
        advanced_status.require_turn_review(state,token)
    if kind != "displace_token" and (token.get("mystaria_resources") or {}).get("unconscious") is True:
        raise schema.ValidationError("A recorded unconscious combatant cannot spend ordinary movement")
    if kind != "displace_token" and named_status.restrictions(token)["incapacitated"]:
        raise schema.ValidationError("Advanced Freeze, Binding, Buried or reviewed status incapacitation prevents paid movement")
    if action_module.enabled(state) and kind != "displace_token":
        if kind == "set_movement_other_actions":
            raise schema.ValidationError("Use the unified action ledger, not a separate other-actions counter")
        action_turn = action_module.require_workable_turn(state, token["id"], movement=True)
    if kind == "begin_movement_turn":
        schema.fields(operation, path, {"type", "token_id", "commitment", "base", "other_actions", "dm_confirmed"})
        if turn is not None:
            raise schema.ValidationError("Movement is already committed for this round/token; undo or retain the existing budget")
        if len(ledger["turns"]) >= MAX_TURNS:
            raise schema.ValidationError("Movement ledger is full; end the combat or use a new encounter")
        commitment = operation["commitment"]
        if not isinstance(commitment, str) or commitment not in COMMITMENT_MULTIPLIERS:
            raise schema.ValidationError("Choose ordinary movement, Dash or Double Dash")
        base = validate_base(operation["base"], "ordinary movement allowance")
        policy = deepcopy(ledger["policy"])
        actions = action_cost(commitment, policy)
        schema.integer(operation["other_actions"], "other actions already spent", 0, 2 - actions)
        if action_turn is not None and operation["other_actions"] != action_module.nonmovement_spent(action_turn):
            raise schema.ValidationError("Other actions must match the unified action ledger")
        ledger["turns"].append({"round": state["combat"]["round"], "token_id": token["id"],
                                "policy": policy, "base": deepcopy(operation["base"]), "commitment": commitment,
                                "allowance_ft": base * COMMITMENT_MULTIPLIERS[commitment],
                                "movement_actions": actions, "other_actions": operation["other_actions"],
                                "spent_ft": 0, "move_count": 0})
        return
    if kind == "set_movement_other_actions":
        schema.fields(operation, path, {"type", "token_id", "other_actions", "dm_confirmed"})
        if turn is None:
            raise schema.ValidationError("Commit the movement allowance first")
        schema.integer(operation["other_actions"], "other actions", 0, 2 - turn["movement_actions"])
        turn["other_actions"] = operation["other_actions"]
        return
    if kind == "spend_movement":
        schema.fields(operation, path, {"type", "token_id", "path", "mode", "cost_ft", "retreat", "ruling", "dm_confirmed"},
                      {"support"})
        if turn is None:
            raise schema.ValidationError("Commit the movement allowance first")
        if operation["mode"] not in ("walk", "fly", "swim", "climb"):
            raise schema.ValidationError("Choose a movement mode; teleportation uses explicit displacement")
        if type(operation["retreat"]) is not bool:
            raise schema.ValidationError("Retreat must be explicitly true or false")
        if operation["cost_ft"] is not None:
            schema.number(operation["cost_ft"], "DM movement cost", .000001, MAX_FEET)
    elif kind == "displace_token":
        schema.fields(operation, path, {"type", "token_id", "path", "mode", "ruling", "dm_confirmed"}, {"support"})
        if operation["mode"] not in ("forced", "teleport"):
            raise schema.ValidationError("Choose forced movement or teleportation")
    else:
        raise schema.ValidationError(f"{path}: unknown movement operation")
    schema.text(operation["ruling"], "DM path ruling", 500)
    points = [{"x": token["x"], "y": token["y"], "z_ft": token["absolute_z_ft"]}]
    candidate = deepcopy(token)
    for i, point in schema.items(operation["path"], "movement waypoints", MAX_WAYPOINTS):
        validate_point(point, f"waypoint[{i}]")
        candidate.update(x=point["x"], y=point["y"], absolute_z_ft=point["z_ft"])
        schema.validate_token(candidate, f"waypoint[{i}]", state["arena"], state["assets"])
        if point == points[-1]:
            raise schema.ValidationError("Movement waypoints must change position")
        points.append(deepcopy(point))
    if len(points) < 2:
        raise schema.ValidationError("Supply at least one destination")
    if "support" in operation:
        candidate["support"] = operation["support"]
    schema.validate_token(candidate, "movement destination", state["arena"], state["assets"])
    schema.validate_ruleset_token(candidate, "movement destination", schema.ruleset_for(state))
    geometric = sum(segment_distance(a, b, state["arena"]["feet_per_square"]) for a, b in zip(points, points[1:]))
    regions = terrain_candidates(state, token, points)
    retreat, first_exempt = False, False
    if kind == "spend_movement":
        supplied = operation["cost_ft"]
        retreat = operation["retreat"]
        first_exempt = retreat and turn["commitment"] == "double_dash" and turn["move_count"] == 0
        if supplied is None:
            # Optional, explicitly table-approved, simple unobstructed geometry.
            # An eligible DM must still review path, support, opponents and statuses.
            policy = turn["policy"]["distance_method"]
            if retreat or token.get("conditions") or token.get("mystaria_statuses"):
                raise schema.ValidationError("This path requires a DM-entered movement cost (status or retreat)")
            if policy == "layered_euclidean":
                from .. import traversal
                assessment = traversal.report(state, token, points, operation["mode"], candidate.get("support"))
                cost = traversal.configured_walk_cost(state, token, points, operation["mode"], candidate.get("support"), assessment)
                if cost is None:
                    raise schema.ValidationError("This layered path requires a DM-entered movement cost (unknown, restricted, overlapping or special geometry)")
                cost_source = "configured_terrain"
            else:
                if (policy != "euclidean" or regions or operation["mode"] != "walk"
                        or any(p["z_ft"] != points[0]["z_ft"] for p in points)):
                    raise schema.ValidationError("This path requires a DM-entered movement cost (manual policy, potential terrain, status, retreat or special movement)")
                # Simple-clear policy must also exclude new temporary volumes,
                # possible body occupancy and special supports. Existing saved
                # budgets are unchanged; a supplied DM cost still overrides.
                from .. import traversal
                assessment = traversal.report(state, token, points, operation["mode"], candidate.get("support"))
                if (assessment["configured_restrictions"] or assessment["review_required"]
                        or any(c.get("zone_id") and any(s["contact"] != "boundary_only" for s in c["segments"])
                               for c in assessment["terrain_contacts"])
                        or token.get("support") not in ("ground","terrain")
                        or candidate.get("support") not in ("ground","terrain")):
                    raise schema.ValidationError("This path requires a DM-entered movement cost (body, zone or support review)")
                cost, cost_source = geometric, "euclidean"
        else:
            cost, cost_source = supplied, "dm"
        allowance = named_status.movement_limit(token, turn["allowance_ft"])
        if allowance is None:
            raise schema.ValidationError("Overlapping named movement restrictions require a DM ruling")
        if cost <= 0 or turn["spent_ft"] + cost > allowance + 1e-8:
            raise schema.ValidationError("Movement exceeds remaining allowance; enter a lawful path/cost or undo the commitment")
        turn["spent_ft"] = min(turn["allowance_ft"], turn["spent_ft"] + cost)
        turn["move_count"] += 1
        event_kind = "paid"
    else:
        cost, cost_source, event_kind = 0, "not_ordinary_movement", operation["mode"]
    schema.integer(ledger["next_event"], "movement event sequence", 1, schema.MAX_REVISION - 1)
    event = {"sequence": ledger["next_event"], "kind": event_kind, "token_id": token["id"],
             "round": state["combat"]["round"], "path": points, "mode": operation["mode"],
             "geometric_ft": geometric, "cost_ft": cost, "cost_source": cost_source,
             "retreat": retreat, "first_retreat_tile_exempt": first_exempt, "terrain_candidates": regions,
             "ruling": operation["ruling"]}
    token.update(candidate)
    ledger["next_event"] += 1
    ledger["events"] = (ledger["events"] + [event])[-MAX_EVENTS:]


def summary(state):
    ledger = state.get("mystaria_movement") or new_ledger()
    turn = current_turn(state)
    budget = None
    if turn:
        from .named_status import movement_limit
        actor = next((t for t in state["tokens"] if t["id"] == turn["token_id"]), {})
        effective = movement_limit(actor, turn["allowance_ft"])
        budget = {**turn, "remaining_ft": max(0, effective - turn["spent_ft"]) if effective is not None else None,
                  "remaining_actions": 2 - turn["movement_actions"] - turn["other_actions"]}
        if effective != turn["allowance_ft"]:
            budget["effective_allowance_ft"] = effective
    return {"policy": ledger["policy"], "current_turn": budget,
            "latest_event": ledger["events"][-1] if ledger["events"] else None}


def tactical_ledger(state):
    """Snapshot the numerical ledger needed for recovery, not path/ruling notes.

    Like existing tactical backups, this is not an encounter-history or DM-notes
    export. Preserve spent movement and action commitments without bringing
    the new private movement commentary into the legacy PNG metadata.
    """
    ledger = deepcopy(state["mystaria_movement"])
    ledger["events"] = []
    ledger["policy"]["ruling"] = "Recovered movement policy"
    for turn in ledger["turns"]:
        turn["policy"]["ruling"] = "Recovered movement policy"
        if turn["base"]["ruling"] is not None:
            turn["base"]["ruling"] = "Recovered DM movement allowance"
    return ledger
