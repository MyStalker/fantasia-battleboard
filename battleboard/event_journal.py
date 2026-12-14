"""Private Mystaria committed-revision journal, independent of undo snapshots.

A revision is the durable cursor. Older/uncaptured, recovery and size gaps are
reported explicitly rather than presenting an incomplete handoff as complete.
"""
import json
from copy import deepcopy

from . import schema

MAX_ENTRIES = 512
MAX_ENTRY_BYTES = 512 * 1024
MAX_BYTES = 8 * 1024 * 1024
PAGE_BYTES = 768 * 1024


def encoded_size(value):
    return len(json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode("utf-8"))


def append(entries, entry):
    if encoded_size(entry) > MAX_ENTRY_BYTES:
        # Preserve the revision and receipt identity, but do not pretend the
        # oversized mechanical payload was retained.
        entry = {key:value for key,value in entry.items() if key not in ("operations", "changes")}
        entry["incomplete"] = "Mechanical payload exceeded journal entry size"
    result = [*entries, entry][-MAX_ENTRIES:]
    sizes = [encoded_size(item) for item in result]
    total = sum(sizes)
    while total > MAX_BYTES and len(result) > 1:
        total -= sizes.pop(0)
        result.pop(0)
    return result


def make_entry(before, after, history, operations, restored_revision=None):
    from .dm_commands import review
    entry = {"from_revision":before["revision"], "revision":after["revision"], "type":history["type"],
             "operations":deepcopy(operations or []), "changes":review(before, after)}
    for key in ("request_id", "bridge_digest", "steps"):
        if key in history:
            entry[key] = history[key]
    if restored_revision is not None:
        entry["restored_revision"] = restored_revision
    return entry


def recovery_entry(before_revision, after_revision):
    return {"from_revision":before_revision, "revision":after_revision, "type":"recover",
            "incomplete":"Recovered previous save; intervening revision may have been lost"}


def validate(entries, state):
    schema.require_capability(state, "mechanical_journal")
    if not entries:
        raise schema.ValidationError("Journal must contain a committed revision")
    previous = None
    total = 0
    for _, item in schema.items(entries, "Mystaria event journal", MAX_ENTRIES):
        schema.fields(item, "journal entry", {"from_revision","revision","type"},
                      {"operations","changes","request_id","bridge_digest","steps","restored_revision","incomplete"})
        schema.revision(item["from_revision"])
        schema.revision(item["revision"])
        kind = item["type"]
        if kind not in ("batch","undo","redo","recover") or item["revision"] != item["from_revision"] + (2 if kind == "recover" else 1):
            raise schema.ValidationError("Invalid journal revision transition")
        if previous is not None and item["from_revision"] != previous:
            raise schema.ValidationError("Journal revisions must be contiguous or marked as recovery")
        previous = item["revision"]
        if "incomplete" in item:
            schema.text(item["incomplete"], "journal gap", 500)
        else:
            if not isinstance(item.get("changes"),dict):
                raise schema.ValidationError("Journal entry has no mechanical result")
            for _, operation in schema.items(item.get("operations"), "journal operations", 100):
                if not isinstance(operation,dict):
                    raise schema.ValidationError("Journal operation must be an object")
                schema.identifier(operation.get("type"), "journal operation type")
        if kind == "recover" and "incomplete" not in item:
            raise schema.ValidationError("Recovery must mark the possible missing revision")
        if kind == "batch":
            schema.identifier(item.get("request_id"), "journal request ID")
        if "bridge_digest" in item:
            from .storage import validate_bridge_digest
            validate_bridge_digest(item["bridge_digest"], "journal bridge digest")
        if "restored_revision" in item:
            schema.integer(item["restored_revision"], "restored revision", 0, item["from_revision"])
        if "steps" in item:
            schema.integer(item["steps"], "restored steps", 1, 30)
        size = encoded_size(item)
        total += size
        if size > MAX_ENTRY_BYTES or total > MAX_BYTES:
            raise schema.ValidationError("Oversized journal entry or retention payload")
    if previous != state["revision"]:
        raise schema.ValidationError("Final journal revision must match the committed state")


def page(state, entries, after, limit=10):
    schema.revision(after, "after_revision")
    schema.integer(limit, "limit", 1, 20)
    if after > state["revision"]:
        raise schema.ValidationError("Journal cursor is ahead of the board")
    earliest = entries[0]["from_revision"] if entries else state["revision"]
    selected = []
    size = 0
    for item in entries:
        if item["revision"] <= after:
            continue
        entry_size = encoded_size(item)
        if selected and (len(selected) >= limit or size + entry_size > PAGE_BYTES):
            break
        selected.append(item)
        size += entry_size
    gaps = []
    if after < earliest:
        gaps.append({"from_revision":after,"through_revision":earliest,"reason":"Older history was not captured or has expired from journal retention"})
    for item in selected:
        if "incomplete" in item:
            gaps.append({"from_revision":item["from_revision"],"through_revision":item["revision"],"reason":item["incomplete"]})
    cursor = selected[-1]["revision"] if selected else max(after, earliest)
    return {"encounter_id":state["encounter_id"], "revision":state["revision"], "after_revision":after,
            "earliest_cursor":earliest, "next_after_revision":cursor, "has_more":cursor < state["revision"],
            "complete":not gaps, "gaps":gaps, "events":deepcopy(selected)}
