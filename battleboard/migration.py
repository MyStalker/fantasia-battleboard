"""Prepare an explicit, metadata-only PF1e migration candidate without I/O.

Existing v1 sessions remain playable and writable; this is not an automatic
upgrade. Caller must work on a verified full backup/copy (including assets,
roll logs and recovery history) before ever persisting such a candidate.
"""
from copy import deepcopy

from . import schema
from .rulesets import pathfinder, metadata
from .storage import validate_session


def prepare_pf1e_v2_copy(session):
    """Return a validated v2-tagged session copy, preserving IDs and revisions."""
    validate_session(session)
    if session["state"]["schema_version"] != schema.LEGACY_SCHEMA_VERSION:
        raise schema.ValidationError("Only an untagged v1 Pathfinder session can be prepared for this migration")
    candidate = deepcopy(session)
    snapshots = [candidate["state"], *candidate["undo"], *candidate["redo"]]
    snapshots.extend(record["state"] for record in candidate.get("recap", []) if "state" in record)
    for snapshot in snapshots:
        snapshot["schema_version"] = schema.SCHEMA_VERSION
        snapshot["ruleset"] = metadata(pathfinder)
    validate_session(candidate)
    return candidate
