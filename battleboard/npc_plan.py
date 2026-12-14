"""Reviewed conditional NPC prefixes with durable, encounter-local checkpoints.

All alternatives are bounded and explicit. Simulate with the normal commit
semantics in an isolated in-memory engine, then save the valid prefix and
checkpoint in one revision. No random draws, automatic PC decisions, or
automatic retry under a changed revision.
"""
import hashlib
import json
from copy import deepcopy

from . import dm_commands, npc_sequence, schema
from .engine import EncounterEngine

FIELD = "mystaria_npc_plan"
CHECKPOINT_OP = "record_mystaria_npc_plan"
MAX_PLAN_BYTES = 32 * 1024
MAX_ALTERNATIVES = 3
MAX_PREDICATES = 4
MAX_PREFIX_OPERATIONS = 40


def digest(value):
    try:
        data = json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False,
                          separators=(",", ":")).encode("utf-8")
    except (ValueError, TypeError) as error:
        raise schema.ValidationError("Plan must be finite JSON") from error
    return hashlib.sha256(data).hexdigest()


def validate_predicate(predicate):
    if not isinstance(predicate, dict):
        raise schema.ValidationError("Plan predicate must be an object")
    kind = predicate.get("kind")
    if kind == "health_at_least":
        schema.fields(predicate, "health predicate", {"kind", "token_id", "value"})
        schema.integer(predicate["value"], "Health threshold", 0, 1_000_000_000)
    elif kind in ("token_present", "out_of_combat"):
        schema.fields(predicate, "token predicate", {"kind", "token_id", "value"})
        if type(predicate["value"]) is not bool:
            raise schema.ValidationError("Token predicate requires a boolean")
    elif kind == "attack_hit":
        schema.fields(predicate, "attack predicate", {"kind", "token_id", "round", "action_id", "target_token_id", "value"})
        schema.integer(predicate["round"], "attack round", 1, schema.MAX_REVISION)
        for field in ("action_id", "target_token_id"):
            schema.identifier(predicate[field], field)
        if type(predicate["value"]) is not bool:
            raise schema.ValidationError("Attack predicate requires a boolean")
    else:
        raise schema.ValidationError("Unknown plan predicate")
    schema.identifier(predicate["token_id"], "predicate token ID")


def validate_steps(steps):
    if not list(schema.items(steps, "plan steps", npc_sequence.MAX_STEPS)):
        raise schema.ValidationError("Give at least one plan step")
    try:
        size = len(json.dumps(steps, allow_nan=False, ensure_ascii=False).encode("utf-8"))
    except (ValueError, TypeError) as error:
        raise schema.ValidationError("Plan must be finite JSON") from error
    if size > MAX_PLAN_BYTES:
        raise schema.ValidationError("Plan exceeds 32 KiB")
    for _, step in schema.items(steps, "plan steps", npc_sequence.MAX_STEPS):
        schema.fields(step, "conditional step", {"actor_token_id", "round", "alternatives"})
        alternatives = step["alternatives"]
        if not list(schema.items(alternatives, "alternatives", MAX_ALTERNATIVES)):
            raise schema.ValidationError("Every step needs an explicit alternative")
        for index, alt in enumerate(alternatives):
            schema.fields(alt, "alternative", {"when", "operations", "advance", "reaction_review"},
                          {"burning_proper_turn", "burning_manual_note"})
            for _, predicate in schema.items(alt["when"], "when", MAX_PREDICATES):
                validate_predicate(predicate)
            if not alt["when"] and index != len(alternatives) - 1:
                raise schema.ValidationError("An unconditional fallback must be last")
            # The original compiler guards ALL branches, including those that
            # are not selected. Selected operations undergo full engine validation.
            npc_sequence.compile_steps([as_step(step, alt)])


def as_step(step, alternative):
    return {"actor_token_id": step["actor_token_id"], "round": step["round"],
            **{key: value for key, value in alternative.items() if key != "when"}}


def validate_checkpoint(checkpoint, revision):
    schema.fields(checkpoint, "NPC plan checkpoint",
                  {"plan_id", "steps", "plan_digest", "next_step", "selected",
                   "status", "stop_reason", "last_committed_revision", "next_boundary"})
    schema.encounter_id(checkpoint["plan_id"], "plan_id")
    validate_steps(checkpoint["steps"])
    if checkpoint["plan_digest"] != digest(checkpoint["steps"]):
        raise schema.ValidationError("Stored NPC plan digest mismatch")
    count = len(checkpoint["steps"])
    cursor = checkpoint["next_step"]
    schema.integer(cursor, "next step", 0, count)
    selected = checkpoint["selected"]
    schema.items(selected, "selected alternatives", count)
    if len(selected) != cursor:
        raise schema.ValidationError("Plan selection history does not match cursor")
    for index, choice in enumerate(selected):
        schema.integer(choice, "selected alternative", 0, len(checkpoint["steps"][index]["alternatives"]) - 1)
    if checkpoint["status"] != ("completed" if cursor == count else "paused"):
        raise schema.ValidationError("Invalid checkpoint status")
    schema.text(checkpoint["stop_reason"], "plan stop reason", 1000)
    schema.integer(checkpoint["last_committed_revision"], "checkpoint revision", 1, revision)
    boundary = checkpoint["next_boundary"]
    schema.fields(boundary, "plan boundary", {"round", "token_id"})
    if boundary["round"] is not None:
        schema.integer(boundary["round"], "boundary round", 1, schema.MAX_REVISION)
    if boundary["token_id"] is not None:
        if boundary["round"] is None:
            raise schema.ValidationError("Active boundary requires a round")
        schema.identifier(boundary["token_id"], "boundary token")


def checkpoint_summary(checkpoint):
    if checkpoint is None:
        return None
    return {key: deepcopy(value) for key, value in checkpoint.items() if key != "steps"}


def apply_checkpoint(state, operation):
    """Called only by the plan executor's trusted engine path."""
    schema.require_capability(state, "npc_sequences")
    schema.fields(operation, "plan checkpoint operation", {"type", "checkpoint"})
    checkpoint = operation["checkpoint"]
    validate_checkpoint(checkpoint, state["revision"] + 1)
    if checkpoint["last_committed_revision"] != state["revision"] + 1:
        raise schema.ValidationError("Checkpoint must match the committing revision")
    actual = {"round": state["combat"]["round"], "token_id": state["combat"]["turn_token_id"]}
    if checkpoint["next_boundary"] != actual:
        raise schema.ValidationError("Checkpoint combat boundary mismatch")
    old = state.get(FIELD)
    if old and old["plan_id"] == checkpoint["plan_id"]:
        if (old["status"] == "completed" or old["steps"] != checkpoint["steps"]
                or checkpoint["next_step"] < old["next_step"]
                or checkpoint["selected"][:old["next_step"]] != old["selected"]):
            raise schema.ValidationError("Cannot rewrite or rewind an existing plan")
    state[FIELD] = deepcopy(checkpoint)


def evaluate(state, condition):
    """Three-valued predicate; unknown data never selects a fallback."""
    token = next((t for t in state["tokens"] if t["id"] == condition["token_id"]), None)
    kind, value = condition["kind"], condition["value"]
    if kind == "token_present":
        return (token is not None) == value
    if kind == "attack_hit":
        receipt = next((e for e in reversed(state.get("mystaria_attack_log", []))
                        if all(e[key] == condition[key] for key in
                               ("token_id", "round", "action_id", "target_token_id"))), None)
        if receipt is None or receipt["awaiting_ruling"]:
            return None
        return receipt["calculation"]["hit"] == value
    if token is None:
        return None
    if kind == "out_of_combat":
        return token.get("out_of_combat", False) == value
    health = (token.get("hp") or {}).get("current")
    return None if health is None else health >= value


def choose(state, alternatives):
    for index, alternative in enumerate(alternatives):
        values = [evaluate(state, predicate) for predicate in alternative["when"]]
        if False in values:
            continue
        if None in values:
            return None, "Unknown predicate evidence; review the missing information"
        return index, None
    return None, "No approved alternative matches the current state"


def boundary(state):
    return {"round": state["combat"]["round"], "token_id": state["combat"]["turn_token_id"]}


def simulate(state, command, steps, cursor, selected):
    """Replay candidate prefixes under commit (not permissive preview) semantics."""
    prefix = []
    proposed = state
    reason = "All planned steps completed"
    selected = list(selected)
    for index in range(cursor, len(steps)):
        step = steps[index]
        actor = next((t for t in proposed["tokens"] if t["id"] == step["actor_token_id"]), None)
        if boundary(proposed) != {"round": step["round"], "token_id": step["actor_token_id"]}:
            reason = "Current initiative boundary does not match the next approved NPC step"
            break
        if not actor or actor.get("player_character") is not False or actor.get("out_of_combat") or actor.get("kind") == "object":
            reason = "Current actor is not an eligible explicit NPC; stop for DM/player decision"
            break
        choice, blocked = choose(proposed, step["alternatives"])
        if blocked:
            reason = blocked
            break
        alt = step["alternatives"][choice]
        compiled = [{**op, "dm_confirmed": True}
                    for op in npc_sequence.compile_steps([as_step(step, alt)])]
        if len(prefix) + len(compiled) > MAX_PREFIX_OPERATIONS:
            reason = "Bounded execution limit reached; review remaining steps separately"
            break
        try:
            # An actual in-memory commit rejects unresolved automatic damage
            # and maneuver rulings that a normal preview may merely display.
            candidate = EncounterEngine(state).submit({**command, "operations": prefix + compiled})
        except schema.ValidationError as error:
            reason = ("Next selected step requires DM review: " + str(error))[:1000]
            break
        proposed = candidate
        prefix.extend(compiled)
        selected.append(choice)
        if not alt["advance"]:
            reason = "Approved non-advancing step ended at a decision/reaction boundary"
            break
    return prefix, proposed, selected, reason


def submit(engine, encounter, args):
    schema.fields(args, "conditional NPC plan",
                  {"request_id", "expected_revision", "plan_id"},
                  {"steps", "replace_plan_id", "preview_only", "dm_confirmed", "preview_digest"})
    for key in ("request_id", "plan_id", "replace_plan_id"):
        if key in args:
            schema.encounter_id(args[key], key)
    schema.revision(args["expected_revision"], "expected_revision")
    for key in ("preview_only", "dm_confirmed"):
        if type(args.get(key, False)) is not bool:
            raise schema.ValidationError(f"{key} must be boolean")
    preview = args.get("preview_only", False)
    if not preview:
        dm_commands.approved(args)
    request_digest = digest(["conditional-npc-plan-v1", encounter, args])
    command = {"request_id": "bridge-" + args["request_id"], "encounter_id": encounter,
               "expected_revision": args["expected_revision"]}
    with engine._lock:
        state = engine.snapshot()
        schema.require_capability(state, "npc_sequences")
        if state["encounter_id"] != encounter:
            raise schema.ValidationError("The bridge is serving a different encounter")
        if not preview:
            for entry in reversed(engine.request_history()):
                if entry.get("request_id") != command["request_id"]:
                    continue
                if entry.get("bridge_digest") != request_digest:
                    raise schema.ValidationError("Request ID already identifies a different command")
                result = {"status": "applied", "request_id": args["request_id"], "applied_revision": entry["revision"]}
                journal = engine.journal_receipt(command["request_id"])
                if journal and "changes" in journal:
                    result["changes"] = journal["changes"]
                    result["checkpoint"] = journal["changes"].get("npc_plan", {}).get("after")
                else:
                    result["receipt_note"] = "Original mechanical detail is outside retained journal coverage"
                return result
        engine._current_at(args["expected_revision"])
        old = state.get(FIELD)
        if "steps" in args:
            if old and old["plan_id"] == args["plan_id"]:
                raise schema.ValidationError("Use the stored plan ID without steps to resume; cannot rewrite it")
            if old and old["status"] == "paused":
                if args.get("replace_plan_id") != old["plan_id"]:
                    raise schema.ValidationError("Explicitly identify the paused plan to replace it")
            elif "replace_plan_id" in args:
                raise schema.ValidationError("There is no matching paused plan to replace")
            steps = args["steps"]
            validate_steps(steps)
            selected = []
        else:
            if "replace_plan_id" in args or not old or old["plan_id"] != args["plan_id"]:
                raise schema.ValidationError("No matching stored plan to resume in this encounter")
            if old["status"] == "completed":
                raise schema.ValidationError("Stored plan is already completed")
            steps, selected = old["steps"], old["selected"]
        start = len(selected)
        prefix, proposed, choices, reason = simulate(state, command, steps, start, selected)
        checkpoint = {"plan_id": args["plan_id"], "steps": deepcopy(steps), "plan_digest": digest(steps),
                      "next_step": len(choices), "selected": choices,
                      "status": "completed" if len(choices) == len(steps) else "paused",
                      "stop_reason": reason, "last_committed_revision": state["revision"] + 1,
                      "next_boundary": boundary(proposed)}
        validate_checkpoint(checkpoint, state["revision"] + 1)
        summary = checkpoint_summary(checkpoint)
        reviewed = {k: v for k, v in args.items() if k not in ("preview_only", "dm_confirmed", "preview_digest")}
        preview_digest = digest(["conditional-npc-plan-v1", encounter, reviewed, summary, prefix])
        changes = dm_commands.review(state, {**proposed, FIELD: checkpoint})
        if preview:
            return {"status": "preview", "revision": state["revision"], "preview_digest": preview_digest,
                    "start_step": start, "checkpoint": summary, "changes": changes}
        if args.get("preview_digest") != preview_digest:
            raise schema.ValidationError("Preview this plan at the current revision and include its exact preview_digest")
        updated = engine.submit({**command, "operations": prefix + [{"type": CHECKPOINT_OP, "checkpoint": checkpoint}]},
                                bridge_digest=request_digest, npc_plan_checkpoint=True)
        return {"status": "applied", "request_id": args["request_id"], "applied_revision": updated["revision"],
                "checkpoint": summary, "changes": dm_commands.review(state, updated)}
