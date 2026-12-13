"""Single-roll Mystaria physical-control checks with DM-adjudicated effects."""
from copy import deepcopy

from .. import schema
from . import actions, pressure, resources

OP = "resolve_mystaria_maneuver"
KINDS = ("grapple", "trip", "shove", "disarm", "pin")
MAX_LOG = 128


def calculate(inputs, commitment):
    schema.fields(inputs, "control check", {"d20", "attack_bonus", "agility", "poise"}, pressure.FIELDS)
    schema.integer(inputs["d20"], "maneuver d20", 1, 20)
    for field in ("attack_bonus", "agility", "poise"):
        schema.number(inputs[field], field, -resources.MAX_RESOURCE, resources.MAX_RESOURCE)
    adjustment = actions.attack_modifier(commitment)
    agility, pressure_result = pressure.defense_context(inputs)
    poise = inputs["poise"]
    defense = 10 + max(agility, poise)
    total = inputs["d20"] + inputs["attack_bonus"] + adjustment
    return {"attack_modifier": adjustment, "attack_total": total, "defense": defense, "agility_used": agility,
            "defense_basis": "agility" if agility > poise else "poise" if poise > agility else "equal",
            "success": actions.attack_hits(inputs["d20"], total, defense),
            **({"pressure": pressure_result} if pressure_result is not None else {})}


def has_condition(target, label):
    return any((c if isinstance(c, str) else c["name"]).strip().casefold() == label.strip().casefold()
               for c in target.get("conditions", []))


def validate_outcome(outcome, condition):
    if outcome is not None:
        schema.text(outcome, "DM-approved effect on success", 500)
    if condition is not None:
        schema.text(condition, "DM-approved condition label", 120)
        if outcome is None:
            raise schema.ValidationError("Describe the effect before adding a condition label")


def apply(state, operation, path, *, preview):
    from ..operations import apply_operation
    schema.require_capability(state, "control_maneuvers")
    schema.fields(operation, path, {"type", "token_id", "action_id", "target_token_id", "maneuver",
                                    "eligibility", "outcome", "condition", "inputs", "dm_confirmed"})
    if operation["dm_confirmed"] is not True:
        raise schema.ValidationError("Maneuver resolution requires explicit DM confirmation")
    maneuver = operation["maneuver"]
    if maneuver not in KINDS:
        raise schema.ValidationError("Choose grapple, trip, shove, disarm or pin")
    schema.text(operation["eligibility"], "DM-confirmed means, reach and eligibility", 500)
    validate_outcome(operation["outcome"], operation["condition"])
    turn, action = actions.committed_offense(state, operation["token_id"], operation["action_id"])
    target = actions.offensive_target(state, operation["target_token_id"], turn["token_id"], path)
    result = calculate(operation["inputs"], action["kind"])
    success = result["success"]
    outcome = operation["outcome"] if success else None
    condition = operation["condition"] if success else None
    pending = success and outcome is None
    if pending and not preview:
        raise schema.ValidationError("Confirm the successful maneuver's actual effect before applying")
    condition_added = condition is not None and not has_condition(target, condition)
    if condition_added:
        apply_operation(state, {"type": "set_token_properties", "token_id": target["id"], "dm_confirmed": True,
                                "properties": {"conditions": [*target.get("conditions", []), condition]}}, path)
    if not pending:
        actions.apply(state, {"type": "transition_mystaria_action", "token_id": turn["token_id"],
                             "action_id": action["id"], "status": "resolved", "dm_confirmed": True,
                             "reason": outcome if success else f"{maneuver.capitalize()} check failed"}, path)
    log = state.get("mystaria_maneuver_log", [])
    sequence = (log[-1]["sequence"] if log else 0) + 1
    record = {"sequence": sequence, "round": turn["round"], "token_id": turn["token_id"],
              "action_id": action["id"], "target_token_id": target["id"], "commitment": action["kind"],
              "maneuver": maneuver, "inputs": deepcopy(operation["inputs"]), "calculation": result,
              "eligibility": operation["eligibility"], "outcome": outcome, "condition": condition,
              "condition_added": condition_added, "awaiting_ruling": pending}
    state["mystaria_maneuver_log"] = (log + [record])[-MAX_LOG:]


def validate_log(log):
    previous = 0
    for i, entry in schema.items(log, "Mystaria maneuver log", MAX_LOG):
        path = f"maneuver receipt[{i}]"
        schema.fields(entry, path, {"sequence", "round", "token_id", "action_id", "target_token_id",
                                    "commitment", "maneuver", "inputs", "calculation", "eligibility",
                                    "outcome", "condition", "condition_added", "awaiting_ruling"})
        schema.integer(entry["sequence"], path, previous + 1, schema.MAX_REVISION)
        previous = entry["sequence"]
        schema.integer(entry["round"], path, 1, schema.MAX_REVISION)
        for field in ("token_id", "action_id", "target_token_id"):
            schema.identifier(entry[field], field)
        if entry["maneuver"] not in KINDS:
            raise schema.ValidationError("Unknown recorded maneuver")
        schema.text(entry["eligibility"], path, 500)
        validate_outcome(entry["outcome"], entry["condition"])
        calculated = calculate(entry["inputs"], entry["commitment"])
        if entry["calculation"] != calculated:
            raise schema.ValidationError("Maneuver receipt calculation disagrees with its inputs")
        success = calculated["success"]
        if not success and (entry["outcome"] is not None or entry["condition"] is not None):
            raise schema.ValidationError("Failed maneuver cannot record a successful effect")
        for flag in ("awaiting_ruling", "condition_added"):
            if type(entry[flag]) is not bool:
                raise schema.ValidationError("Invalid maneuver receipt flag")
        if entry["awaiting_ruling"] != (success and entry["outcome"] is None):
            raise schema.ValidationError("Invalid maneuver ruling flag")
        if entry["condition_added"] and entry["condition"] is None:
            raise schema.ValidationError("Condition addition needs a condition label")
