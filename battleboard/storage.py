"""Atomic storage for an encounter and its bounded undo and audit history."""

import json
import os
import re
import tempfile
from contextlib import contextmanager
from pathlib import Path

from . import schema


SAVE_VERSION = 1
UNDO_LIMIT = 30
HISTORY_LIMIT = 100
MAX_BRIDGE_REQUEST_IDS = 16
BRIDGE_DIGEST_PATTERN = re.compile(r"[0-9a-f]{64}")


class SaveError(RuntimeError):
    """A save could not be read or written."""


class SaveConflict(SaveError):
    """The save is busy, already exists, or differs from the open session."""


class SaveFormatError(SaveError):
    """A save has invalid JSON or an invalid document shape."""


def validate_bridge_request_ids(request_ids, path):
    for index, request_id in schema.items(request_ids, path, MAX_BRIDGE_REQUEST_IDS):
        schema.encounter_id(request_id, f"{path}[{index}]")
    if len(request_ids) < 2 or len(set(request_ids)) != len(request_ids):
        raise schema.ValidationError(f"{path}: expected at least two distinct proposal IDs")

def validate_bridge_digest(digest, path):
    if not isinstance(digest, str) or not BRIDGE_DIGEST_PATTERN.fullmatch(digest):
        raise schema.ValidationError(f"{path}: expected a SHA-256 digest")


def validate_session(session):
    if isinstance(session, dict) and "save_version" in session:
        schema.version(session["save_version"], "save_version", SAVE_VERSION)
    schema.fields(session, "save", {"save_version", "state", "undo", "redo", "history"},
                  {"recap", "recap_cursors", "mystaria_journal"})
    state = session["state"]
    schema.validate_state(state)
    if "mystaria_journal" in session:
        from .event_journal import validate
        validate(session["mystaria_journal"], state)
    for stack in ("undo", "redo"):
        for index, snapshot in schema.items(session[stack], stack, UNDO_LIMIT):
            schema.validate_state(snapshot)
            if (snapshot["encounter_id"] != state["encounter_id"] or snapshot["revision"] >= state["revision"]
                    or snapshot["schema_version"] != state["schema_version"] or not schema.same_ruleset(snapshot, state)):
                raise schema.ValidationError(f"{stack}[{index}]: invalid snapshot identity or revision")

    last = 0
    records = session.get("recap", [])
    if not isinstance(records, list):
        raise schema.ValidationError("recap: expected an array")
    for entry in records:
        schema.fields(entry, "recap entry", {"revision"}, {"start", "state", "closes_round"})
        number = entry["revision"]
        schema.integer(number, "recap revision", max(1, last), state["revision"])
        last = number
        if entry.get("start") is True:
            schema.fields(entry, "recap start", {"revision", "start"})
        else:
            schema.fields(entry, "recap turn", {"revision", "state", "closes_round"})
            schema.validate_state(entry["state"])
            if (type(entry["closes_round"]) is not bool or
                    entry["state"]["encounter_id"] != state["encounter_id"] or
                    entry["state"]["schema_version"] != state["schema_version"] or
                    not schema.same_ruleset(entry["state"], state) or
                    entry["state"]["revision"] >= number):
                raise schema.ValidationError("recap: invalid turn snapshot")
    cursors = session.get("recap_cursors", {})
    reachable = {str(item["revision"]): item["revision"] for item in
                 [state] + session["undo"] + session["redo"]}
    if not isinstance(cursors, dict) or cursors.keys() - reachable.keys():
        raise schema.ValidationError("recap: invalid history cursor")
    for key, value in cursors.items():
        schema.integer(value, "recap cursor", 0, reachable[key])

    previous = None
    for index, entry in schema.items(session["history"], "history", HISTORY_LIMIT):
        path = f"history[{index}]"
        schema.fields(entry, path, {"type", "revision"},
                      {"request_id", "operations", "bridge_request_ids", "bridge_digest", "steps"})
        kind = entry["type"]
        if kind not in ("batch", "undo", "redo", "recover"):
            raise schema.ValidationError(f"{path}.type: unknown history event")
        schema.revision(entry["revision"], f"{path}.revision")
        step = 2 if kind == "recover" else 1
        if entry["revision"] < step or (previous is not None and entry["revision"] != previous + step):
            raise schema.ValidationError(f"{path}.revision: invalid history sequence")
        previous = entry["revision"]
        if kind == "batch":
            schema.fields(entry, path, {"type", "revision", "request_id", "operations"},
                          {"bridge_request_ids", "bridge_digest"})
            schema.identifier(entry["request_id"], f"{path}.request_id")
            if "bridge_request_ids" in entry:
                validate_bridge_request_ids(entry["bridge_request_ids"], f"{path}.bridge_request_ids")
            if "bridge_digest" in entry:
                validate_bridge_digest(entry["bridge_digest"], f"{path}.bridge_digest")
            operations = schema.items(entry["operations"], f"{path}.operations", 100)
            if not entry["operations"]:
                raise schema.ValidationError(f"{path}.operations: expected at least one operation")
            for index, operation in operations:
                schema.identifier(operation, f"{path}.operations[{index}]")
        elif kind in ("undo", "redo"):
            schema.fields(entry, path, {"type", "revision"}, {"steps"})
            if "steps" in entry:
                schema.integer(entry["steps"], f"{path}.steps", 1, UNDO_LIMIT)
        else:
            schema.fields(entry, path, {"type", "revision"})
    if previous is not None and previous != state["revision"]:
        raise schema.ValidationError("history: final event revision must match state")


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON field {key!r}")
        result[key] = value
    return result


def reject_constant(value):
    raise ValueError(f"invalid JSON number {value}")


def read_session(path):
    try:
        raw = path.read_bytes()
    except FileNotFoundError:
        raise
    except OSError as error:
        raise SaveError(f"Could not read {path.name}: {error}") from error
    try:
        session = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_object,
                             parse_constant=reject_constant)
        validate_session(session)
    except schema.UnsupportedVersion:
        raise
    except (ValueError, RecursionError) as error:
        raise SaveFormatError(f"Invalid save {path.name}: {error}") from error
    return session, raw


def encode(session):
    # Whitespace is not part of the save schema. Keep every field; avoid paying
    # for indentation for each repeated undo and recap snapshot.
    return (json.dumps(session, ensure_ascii=False, allow_nan=False, separators=(",", ":"), sort_keys=True) + "\n").encode("utf-8")


def replace_file(path, raw):
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".battleboard-",
                                         suffix=".tmp", delete=False) as handle:
            temporary = Path(handle.name)
            handle.write(raw)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    except OSError as error:
        raise SaveError(f"Could not write {path.name}: {error}") from error
    finally:
        if temporary is not None:
            try:
                temporary.unlink(missing_ok=True)
            except OSError:
                # A leftover temporary file is never read as a save.
                pass


class JsonStore:
    def __init__(self, path):
        self.path = Path(path).resolve()
        self.backup = self.path.with_name(self.path.name + ".bak")
        self.lock_path = self.path.with_name(self.path.name + ".lock")

    @contextmanager
    def _exclusive(self):
        # Keep the lock file at a stable path. Closing the handle releases the OS lock.
        try:
            handle = self.lock_path.open("a+b")
        except OSError as error:
            raise SaveError(f"Could not open save lock: {error}") from error
        with handle:
            try:
                if os.name == "nt":
                    import msvcrt
                    handle.seek(0)
                    msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError as error:
                raise SaveConflict("Save lock is unavailable") from error
            yield

    def create(self, session):
        with self._exclusive():
            if self.path.exists() or self.backup.exists():
                raise SaveConflict("An encounter save or backup already exists")
            replace_file(self.path, encode(session))

    def load(self):
        try:
            return read_session(self.path)[0]
        except FileNotFoundError as error:
            raise SaveError(f"Encounter save {self.path.name} does not exist") from error

    def commit(self, expected, updated):
        with self._exclusive():
            try:
                current, raw = read_session(self.path)
            except FileNotFoundError as error:
                raise SaveConflict("Encounter save was removed since opening") from error
            if current != expected:
                raise SaveConflict("Encounter save changed since opening")
            next_raw = encode(updated)
            replace_file(self.backup, raw)
            replace_file(self.path, next_raw)

    def recover(self):
        with self._exclusive():
            try:
                read_session(self.path)
            except (FileNotFoundError, SaveFormatError):
                pass
            else:
                raise SaveConflict("Encounter save is healthy")
            try:
                recovered, _ = read_session(self.backup)
            except FileNotFoundError as error:
                raise SaveError("No encounter backup is available") from error
            # The ordinary backup can be one committed revision behind the lost primary.
            old_revision = recovered["state"]["revision"]
            recovered["state"]["revision"] += 2
            next_revision = recovered["state"]["revision"]
            cursors = recovered.get("recap_cursors", {})
            if str(old_revision) in cursors:
                cursors[str(next_revision)] = cursors.pop(str(old_revision))
            schema.revision(next_revision)
            recovered["history"] = (
                recovered["history"] + [{"revision": next_revision, "type": "recover"}]
            )[-HISTORY_LIMIT:]
            if schema.ruleset_for(recovered["state"]).ID == "mystaria":
                from .event_journal import append, recovery_entry
                recovered["mystaria_journal"] = append(recovered.get("mystaria_journal", []),
                                                       recovery_entry(old_revision, next_revision))
            raw = encode(recovered)
            replace_file(self.backup, raw)
            replace_file(self.path, raw)
            return recovered
