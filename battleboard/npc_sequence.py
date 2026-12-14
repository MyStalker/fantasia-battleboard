"""Bounded deterministic Mystaria NPC sequence, compiled to normal DM commands.

No random rolls, implicit fallbacks, arbitrary token edits or PC choices. One
preview digest covers the exact ordered prefix, including the DM reaction review
and every explicit operation. No partial save if a step cannot be validated.
"""
from . import dm_commands, schema

OWN_OPERATIONS = frozenset({
    "propose_mystaria_action", "transition_mystaria_action", "begin_movement_turn",
    "spend_movement", "displace_token", "resolve_mystaria_direct_attack",
    "resolve_mystaria_maneuver", "adjust_mystaria_resource", "update_mystaria_advanced_status",
})
PAUSE_OPERATIONS = frozenset({"set_mystaria_turn_hold", "trigger_mystaria_prepared_defense"})
MAX_STEPS = 8


def compile_steps(steps):
    compiled = []
    if not list(schema.items(steps, "NPC steps", MAX_STEPS)):
        raise schema.ValidationError("Give at least one NPC step")
    for i, step in enumerate(steps):
        path = f"NPC steps[{i}]"
        schema.fields(step, path, {"actor_token_id", "round", "operations", "advance", "reaction_review"},
                      {"burning_proper_turn", "burning_manual_note"})
        actor, round_number = step["actor_token_id"], step["round"]
        schema.identifier(actor, "NPC actor ID")
        schema.integer(round_number, "NPC round", 1, schema.MAX_REVISION)
        schema.text(step["reaction_review"], "DM review of actual reactions, triggers and pause boundary", 500)
        if type(step["advance"]) is not bool:
            raise schema.ValidationError("Advance must be explicitly true or false")
        if not step["advance"] and i != len(steps)-1:
            raise schema.ValidationError("A planned pause must be the last step")
        burn = {key: step[key] for key in ("burning_proper_turn", "burning_manual_note") if key in step}
        if burn and not step["advance"]:
            raise schema.ValidationError("Burning end-turn ruling requires advancement")
        common = {"token_id": actor, "round": round_number}
        compiled.append({"type": "assert_mystaria_npc_step", **common, "reason": step["reaction_review"]})
        for j, operation in schema.items(step["operations"], "step operations", 35):
            if not isinstance(operation, dict):
                raise schema.ValidationError("NPC operations must be objects")
            kind = operation.get("type")
            if not isinstance(kind, str) or kind not in (OWN_OPERATIONS | PAUSE_OPERATIONS):
                raise schema.ValidationError("Unsupported NPC sequence operation; use standalone reviewed DM edit")
            if kind in OWN_OPERATIONS:
                if kind=="update_mystaria_advanced_status" and operation.get("method")!="review_turn":
                    raise schema.ValidationError("Only an exact actor's affected-turn review belongs in an NPC prefix; use standalone reviewed status contact/counter")
                if operation.get("token_id") != actor:
                    raise schema.ValidationError("NPC actions, movement and voluntary resources must belong to this exact actor")
            else:
                if step["advance"] or j != len(step["operations"])-1 or i != len(steps)-1:
                    raise schema.ValidationError("A new reaction/decision must end the approved prefix")
                if kind == "set_mystaria_turn_hold":
                    if operation.get("token_id") != actor or operation.get("hold") is None:
                        raise schema.ValidationError("Sequence can create, not release, the current actor's decision hold")
                elif operation.get("attacker_token_id") != actor:
                    raise schema.ValidationError("Prepared reaction must refer to the exact actor's attack")
            compiled.append(operation)
        if step["advance"]:
            compiled.append({"type":"advance_mystaria_turn", "token_id":actor,
                             "player_decision_complete":False, "reason":step["reaction_review"], **burn})
        elif not step["operations"]:
            raise schema.ValidationError("An empty non-advancing step would not make progress")
        compiled.append({"type": "assert_mystaria_npc_boundary", **common, "advanced":step["advance"]})
    schema.items(compiled, "compiled NPC operations", 40)
    return compiled


def submit(engine, save_path, encounter, args):
    schema.fields(args, "NPC sequence", {"request_id", "expected_revision", "steps"},
                  {"preview_only", "dm_confirmed", "preview_digest"})
    schema.require_capability(engine.snapshot(), "npc_sequences")
    operations = compile_steps(args["steps"])
    result = dm_commands.submit(engine, save_path, encounter,
                                {**{key:value for key,value in args.items() if key != "steps"}, "operations":operations})
    result["planned_steps"] = [{"actor_token_id":s["actor_token_id"], "round":s["round"],
                                "advance":s["advance"]} for s in args["steps"]]
    if "changes" in result:
        combat = result["changes"].get("combat", {}).get("after")
        last = args["steps"][-1]
        result["next_boundary"] = ({"round":combat["round"],"token_id":combat["turn_token_id"]}
                                   if combat else {"round":last["round"],"token_id":last["actor_token_id"]})
    return result
