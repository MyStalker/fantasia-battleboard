"""Authenticated local DM journal and handoff presentation adapter.

The engine journal and existing handoff confirmation remain authoritative.
No combat calculation, state mutation, external publication or player export.
"""
from . import handoff, schema
from .storage import JsonStore, read_session, SaveConflict, validate_bridge_digest


def checkpoint(engine, save_path, encounter, args):
    schema.fields(args, "handoff checkpoint", {"expected_revision"})
    with engine._lock:
        state = engine._current_at(args["expected_revision"])
        schema.require_capability(state, "mechanical_journal")
        if state["encounter_id"] != encounter:
            raise schema.ValidationError("Handoff targets a different encounter")
        with JsonStore(save_path)._exclusive():
            disk, _ = read_session(save_path)
            if disk["state"] != state:
                raise SaveConflict("Encounter changed on disk; reopen before reviewing handoffs")
            record = handoff.read_saved(handoff.latest_path(save_path), encounter)
        latest = None
        if record is not None:
            doc = record["document"]
            latest = {"handoff_id":doc["handoff_id"], "after_revision":doc["after_revision"],
                      "through_revision":doc["through_revision"], "previous_handoff_id":doc.get("previous_handoff_id"),
                      "preview_digest":record["preview_digest"]}
        page = engine.journal_page(encounter, state["revision"], state["revision"], 1)
        boundary = handoff.decision_boundary(state)
        return {"encounter_id":encounter, "revision":state["revision"],
                "earliest_cursor":page["earliest_cursor"], "boundary":boundary,
                "last_confirmed":latest,
                "suggested_after_revision":latest["through_revision"] if latest else 0}


def submit(engine, save_path, encounter, args):
    schema.fields(args, "editor handoff", {"expected_revision","after_revision"},
                  {"preview_only","dm_confirmed","preview_digest","baseline_reviewed"})
    if type(args.get("baseline_reviewed",False)) is not bool:
        raise schema.ValidationError("Baseline review must be explicit boolean")
    schema.revision(args["after_revision"], "after_revision")
    with engine._lock:
        state = engine.snapshot()
        schema.require_capability(state, "mechanical_journal")
        if state["encounter_id"] != encounter:
            raise schema.ValidationError("Handoff targets a different encounter")
        # Only an initial nonzero cursor needs an explicit reviewed baseline.
        # Existing confirmed-cursor validation and historical idempotent retry
        # remain in handoff.submit; do not invent or advance any missing events.
        if args["after_revision"] > 0 and args.get("baseline_reviewed") is not True:
            if handoff.read_saved(handoff.latest_path(save_path), encounter) is None:
                raise schema.ValidationError("Explicitly verify prior mechanical coverage before using a nonzero initial handoff cursor")
        return handoff.submit(engine, save_path, encounter,
                              {key:value for key,value in args.items() if key != "baseline_reviewed"})


def record(engine, save_path, encounter, args):
    schema.fields(args, "confirmed handoff read", {"expected_revision"}, {"handoff_id"})
    if "handoff_id" in args:
        validate_bridge_digest(args["handoff_id"], "handoff ID")
    with engine._lock:
        state = engine._current_at(args["expected_revision"])
        schema.require_capability(state, "mechanical_journal")
        if state["encounter_id"] != encounter:
            raise schema.ValidationError("Handoff targets a different encounter")
        with JsonStore(save_path)._exclusive():
            disk, _ = read_session(save_path)
            if disk["state"] != state:
                raise SaveConflict("Encounter changed on disk; reopen before reviewing handoffs")
            saved = handoff.read_confirmed(save_path, encounter, args.get("handoff_id"))
        return {"encounter_id":encounter, "revision":state["revision"], "record":saved}
