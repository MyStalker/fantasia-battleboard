"""Private verified local Mystaria handoff; never writes a campaign sheet/repo."""
import hashlib
import json

from . import schema
from .event_journal import encoded_size
from .rulesets.actions import summary, current_turn
from .rulesets.movement import summary as movement_summary
from .rulesets.exception_summary import summary as exception_summary
from .storage import JsonStore, read_session, replace_file, unique_object, reject_constant, SaveConflict, validate_bridge_digest

MAX_HANDOFF_BYTES = 2 * 1024 * 1024


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                                     separators=(",", ":"), allow_nan=False).encode("utf-8")).hexdigest()


def read_saved(path, encounter):
    if path.is_symlink():
        raise schema.ValidationError("Handoff must be a local regular file")
    if not path.exists():
        return None
    try:
        if path.stat().st_size > MAX_HANDOFF_BYTES * 2:
            raise ValueError("oversize")
        saved = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_object,
                           parse_constant=reject_constant)
        schema.fields(saved, "confirmed handoff", {"version","document","preview_digest"})
        schema.version(saved["version"], "handoff version", 1)
        doc = saved["document"]
        if not isinstance(doc,dict) or doc.get("encounter_id") != encounter or digest(doc) != saved["preview_digest"]:
            raise ValueError("invalid scope/digest")
        schema.revision(doc.get("after_revision"), "handoff starting cursor")
        schema.revision(doc.get("through_revision"), "handoff ending cursor")
        if doc["after_revision"] > doc["through_revision"] or doc.get("handoff_id") != digest([encounter, doc["after_revision"], doc["through_revision"]]):
            raise ValueError("invalid cursor/identity")
        return saved
    except (ValueError, RecursionError, OSError) as error:
        raise schema.ValidationError("Existing handoff cannot be verified; review it manually before replacing") from error


def latest_path(save_path):
    return save_path.with_name(save_path.name + ".handoff.json")


def archive_path(save_path, handoff_id):
    validate_bridge_digest(handoff_id, "handoff ID")
    directory = save_path.with_name(save_path.name + ".handoff-history")
    if directory.is_symlink() or (directory.exists() and not directory.is_dir()):
        raise schema.ValidationError("Handoff archive must be a local directory")
    return directory / (handoff_id + ".json")


def encode_record(record):
    return (json.dumps(record, ensure_ascii=False, allow_nan=False, separators=(",", ":")) + "\n").encode()


def archive_previous(save_path, encounter, saved):
    """Under the save lock, preserve the prior confirmed pointer before replacing it.

    If archiving fails, the existing latest handoff is neither overwritten nor advanced.
    Retrying after an interruption compares the immutable record rather than duplicating it.
    """
    if saved is None:
        return
    path = archive_path(save_path, saved["document"]["handoff_id"])
    path.parent.mkdir(exist_ok=True)
    old = read_saved(path, encounter)
    if old is not None and old != saved:
        raise SaveConflict("Existing archived handoff differs from the confirmed handoff")
    if old is None:
        replace_file(path, encode_record(saved))
    if read_saved(path, encounter) != saved:
        raise SaveConflict("Could not verify archived handoff")


def read_confirmed(save_path, encounter, handoff_id=None):
    """Return only confirmed records, never uncommitted previews."""
    current = read_saved(latest_path(save_path), encounter)
    if handoff_id is None:
        if current is None:
            raise schema.ValidationError("No confirmed local handoff exists for this encounter")
        return current
    path = archive_path(save_path, handoff_id)
    if current is not None and current["document"]["handoff_id"] == handoff_id:
        return current
    archived = read_saved(path, encounter)
    if archived is None or archived["document"]["handoff_id"] != handoff_id:
        raise schema.ValidationError("No matching confirmed handoff in this encounter's archive")
    return archived


def decision_boundary(state):
    combat = state["combat"]
    active = next((t for t in state["tokens"] if t["id"] == combat["turn_token_id"]), None)
    turn = current_turn(state)
    if combat["round"] is None:
        kind = "no_active_round"
    elif turn and turn["hold"]:
        kind = "decision_hold"
    elif active and active.get("player_character"):
        kind = "player_decision"
    else:
        kind = "npc_turn"
    return {"eligible":kind != "npc_turn", "kind":kind, "round":combat["round"],
            "token_id":combat["turn_token_id"], "token_name":active["name"] if active else None,
            "hold":turn["hold"] if turn else None}


def build(engine, state, after, previous):
    if not decision_boundary(state)["eligible"]:
        raise schema.ValidationError("Confirm a handoff at a player decision, recorded decision hold, or ended encounter")
    events, cursor, gap = [], after, []
    while True:
        page = engine.journal_page(state["encounter_id"], state["revision"], cursor, 20)
        events.extend(page["events"])
        gap.extend(page["gaps"])
        cursor = page["next_after_revision"]
        if encoded_size(events) > MAX_HANDOFF_BYTES:
            raise schema.ValidationError("Handoff coverage exceeds local size limit; reconcile the paged journal manually")
        if not page["has_more"]:
            break
    if gap:
        return {"status":"incomplete","encounter_id":state["encounter_id"],"revision":state["revision"],"gaps":gap}
    doc = {"encounter_id":state["encounter_id"],"ruleset":state["ruleset"],
           "after_revision":after, "through_revision":state["revision"],
           "handoff_id":digest([state["encounter_id"],after,state["revision"]]),
           "previous_handoff_id":previous["document"]["handoff_id"] if previous else None,
           "combat":state["combat"],"actions":summary(state),"events":events,
           "movement":movement_summary(state),
           "status_exceptions":[d for t in state["tokens"] if (d:=exception_summary(t)) is not None],
           "mystaria_zones":state.get("mystaria_zones",[]),
           "tokens":[{field:t[field] for field in ("id","name","x","y","absolute_z_ft","support","footprint","height_ft",
                                  "initiative","player_character","out_of_combat","hp","conditions","mystaria_resources",
                                  "mystaria_statuses","mystaria_toxicity","mystaria_hex","mystaria_psychic") if field in t} for t in state["tokens"]]}
    if state.get("mystaria_npc_plan") is not None:
        from .npc_plan import checkpoint_summary
        doc["npc_plan"] = checkpoint_summary(state["mystaria_npc_plan"])
    if encoded_size(doc) > MAX_HANDOFF_BYTES:
        raise schema.ValidationError("Consolidated handoff exceeds local size limit")
    return {"status":"preview", "document":doc, "preview_digest":digest(doc)}


def submit(engine, save_path, encounter, args):
    schema.fields(args, "Mystaria handoff", {"expected_revision","after_revision"},
                  {"preview_only","dm_confirmed","preview_digest"})
    schema.revision(args["expected_revision"], "expected_revision")
    schema.revision(args["after_revision"], "after_revision")
    preview = args.get("preview_only", True)
    if type(preview) is not bool or type(args.get("dm_confirmed", False)) is not bool:
        raise schema.ValidationError("Expected boolean preview/approval")
    if not preview and args.get("dm_confirmed") is not True:
        raise schema.ValidationError("Explicit DM confirmation is required")
    path = latest_path(save_path)
    with engine._lock:
        state = engine.snapshot()
        schema.require_capability(state, "mechanical_journal")
        if state["encounter_id"] != encounter:
            raise schema.ValidationError("Handoff targets a different encounter")
        saved = read_saved(path, encounter)
        if not preview and saved:
            requested_id = digest([encounter, args["after_revision"], args["expected_revision"]])
            known = saved if saved["document"]["handoff_id"] == requested_id else read_saved(
                archive_path(save_path, requested_id), encounter)
            if known is not None:
                if known["document"]["handoff_id"] != requested_id or known["preview_digest"] != args.get("preview_digest"):
                    raise schema.ValidationError("This handoff is already confirmed with a different digest or identity")
                return {"status":"confirmed","handoff_id":requested_id,"through_revision":args["expected_revision"]}
        engine._current_at(args["expected_revision"])
        if args["after_revision"] > state["revision"]:
            raise schema.ValidationError("Handoff cursor is ahead of the board")
        if saved and saved["document"]["through_revision"] != args["after_revision"]:
            raise schema.ValidationError("Use the last confirmed handoff ending revision as the next starting cursor")
        if saved and args["after_revision"] == state["revision"]:
            raise schema.ValidationError("No new committed revisions after the last confirmed handoff")
        result = build(engine, state, args["after_revision"], saved)
        if preview or result["status"] != "preview":
            return result
        if args.get("preview_digest") != result["preview_digest"]:
            raise schema.ValidationError("Preview this handoff and confirm its exact digest")
        # Same lock ordering as the board save. Refuse to persist stale state
        # if another editor changed the on-disk encounter.
        with JsonStore(save_path)._exclusive():
            disk, _ = read_session(save_path)
            if disk["state"] != state or read_saved(path, encounter) != saved:
                raise SaveConflict("Encounter or confirmed handoff changed before save")
            record = {"version":1,"document":result["document"],"preview_digest":result["preview_digest"]}
            archive_previous(save_path, encounter, saved)
            replace_file(path, encode_record(record))
            if read_saved(path, encounter) != record:
                raise SaveConflict("Could not verify saved handoff")
        return {"status":"confirmed","handoff_id":result["document"]["handoff_id"],"through_revision":state["revision"]}
