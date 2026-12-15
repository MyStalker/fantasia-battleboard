"""The in-memory and durable entry points for the authoritative encounter."""

from copy import deepcopy
from threading import RLock

from . import schema, event_journal
from .initiative import initiative_order
from .hypothetical import burst_preview
from .operations import apply_operation, clear_trails, start_trail_hp, validate_envelope
from .recap import advances_turn, boundary, combat_frames, player_id, turn_key
from .schema import ValidationError
from .storage import HISTORY_LIMIT, SAVE_VERSION, UNDO_LIMIT, JsonStore, validate_bridge_digest


class RevisionConflict(ValidationError):
    """The caller's revision is older or newer than the engine's revision."""

    def __init__(self, expected, actual):
        self.expected_revision = expected
        self.actual_revision = actual
        super().__init__(f"expected_revision: received {expected}, current revision is {actual}")


class EncounterEngine:
    """Apply DM commands in memory or commit each accepted change to a JSON save."""

    def __init__(self, state):
        schema.validate_state(state)
        self._session = {
            "save_version": SAVE_VERSION,
            "state": deepcopy(state),
            "undo": [],
            "redo": [],
            "history": [],
        }
        self._hypothetical = None
        self._store = None
        self._lock = RLock()

    @classmethod
    def create(cls, path, state):
        engine = cls(state)
        store = JsonStore(path)
        store.create(engine._session)
        engine._store = store
        return engine

    @classmethod
    def open(cls, path):
        store = JsonStore(path)
        return cls._from_session(store, store.load())

    @classmethod
    def recover(cls, path):
        store = JsonStore(path)
        return cls._from_session(store, store.recover())

    @classmethod
    def _from_session(cls, store, session):
        engine = cls(session["state"])
        engine._session = session
        engine._store = store
        return engine

    def snapshot(self):
        with self._lock:
            return deepcopy(self._session["state"])

    def editor_view(self, after_revision=None):
        with self._lock:
            current = self._session["state"]
            preview = {"hypothetical": deepcopy(self._hypothetical)}
            if after_revision == current["revision"]:
                return {"unchanged": True, **preview}
            return {**preview, "state": deepcopy(current), "undo_count": len(self._session["undo"]),
                    "redo_count": len(self._session["redo"]),
                    "initiative_order": [token["id"] for token in initiative_order(current)]}

    def preview_effect(self, arguments):
        with self._lock:
            current = self._session["state"]
            self._hypothetical = burst_preview(current, arguments) if arguments else None
            return deepcopy(self._hypothetical) or {"cleared": True, "revision": current["revision"]}

    def history(self):
        with self._lock:
            return deepcopy(self._session["history"])

    def journal_page(self, encounter_id, expected_revision, after_revision, limit=10):
        with self._lock:
            state = self._current_at(expected_revision)
            schema.require_capability(state, "mechanical_journal")
            if state["encounter_id"] != encounter_id:
                raise ValidationError("Journal targets a different encounter")
            return event_journal.page(state, self._session.get("mystaria_journal", []), after_revision, limit)

    def request_history(self):
        """Extend Mystaria receipt recognition over the retained journal."""
        with self._lock:
            history = self._session["history"]
            earliest = history[0]["revision"] if history else self._session["state"]["revision"] + 1
            older = [item for item in self._session.get("mystaria_journal", [])
                     if item["revision"] < earliest and "request_id" in item]
            return deepcopy([*older, *history])

    def request_receipt(self, request_id, *, bridge_member_id=None):
        """Find only receipt metadata, without copying the entire mechanical journal."""
        with self._lock:
            history = self._session["history"]

            def matches(item):
                return (item.get("request_id") == request_id or
                        (bridge_member_id is not None and bridge_member_id in item.get("bridge_request_ids", ())))

            entry = next((item for item in reversed(history) if matches(item)), None)
            if entry is None:
                earliest = history[0]["revision"] if history else self._session["state"]["revision"] + 1
                entry = next((item for item in reversed(self._session.get("mystaria_journal", []))
                              if item["revision"] < earliest and "request_id" in item and matches(item)), None)
            if entry is None:
                return None
            return {key: entry[key] for key in ("request_id", "revision", "bridge_digest") if key in entry}

    def journal_receipt(self, request_id):
        with self._lock:
            return deepcopy(next((item for item in reversed(self._session.get("mystaria_journal", []))
                                  if item.get("request_id") == request_id), None))

    def recap(self, encounter_id, expected_revision):
        with self._lock:
            current = self._current_at(expected_revision)
            if current["encounter_id"] != encounter_id:
                raise ValidationError("The recap targets a different encounter")
            cursor = self._recap_cursor(current["revision"])
            records = [item for item in self._session.get("recap", []) if item["revision"] <= cursor]
            return combat_frames(current, records)

    def _recap_cursor(self, revision):
        return self._session.get("recap_cursors", {}).get(str(revision), revision)

    def _current_at(self, expected_revision):
        schema.revision(expected_revision, "expected_revision")
        current = self._session["state"]
        if current["revision"] != expected_revision:
            raise RevisionConflict(expected_revision, current["revision"])
        return current

    def submit(self, command, *, bridge_digest=None, npc_plan_checkpoint=False):
        """Apply or preview a single batch. A preview returns the proposed state."""
        validate_envelope(command)
        if bridge_digest is not None:
            validate_bridge_digest(bridge_digest, "bridge_digest")
        with self._lock:
            current = self._current_at(command["expected_revision"])
            if command["encounter_id"] != current["encounter_id"]:
                raise ValidationError("command.encounter_id: command targets a different encounter")
            candidate = deepcopy(current)
            if "turn_hp" in candidate or "dm_turn_hp" in candidate:
                start_trail_hp(candidate)
            kinds = []
            frames = []
            preview = command.get("preview_only", False)
            for index, operation in enumerate(command["operations"]):
                if isinstance(operation, dict) and operation.get("type") == "record_mystaria_npc_plan":
                    if not npc_plan_checkpoint or index != len(command["operations"]) - 1:
                        raise ValidationError("NPC plan checkpoints require the reviewed plan executor")
                    from .npc_plan import apply_checkpoint
                    apply_checkpoint(candidate, operation)
                    kinds.append(operation["type"])
                    continue
                before = deepcopy(candidate) if isinstance(operation, dict) and operation.get("type") in (
                    "set_combat", "advance_mystaria_turn", "set_token_properties", "remove_token") else None
                boundary_state = []
                kinds.append(apply_operation(candidate, deepcopy(operation), f"command.operations[{index}]",
                                             preview=preview, before_boundary=boundary_state.append))
                if boundary_state:
                    before = boundary_state[-1]
                if before is not None and turn_key(before) != turn_key(candidate):
                    _, outgoing = turn_key(before)
                    if outgoing is not None and outgoing == player_id(before) and advances_turn(before, candidate):
                        clear_trails(candidate)
                    frame = boundary(before, candidate, current["revision"] + 1)
                    if frame is not None:
                        frames.append(frame)
            candidate["revision"] += 1
            schema.validate_state(candidate)
            if preview:
                return candidate
            undo = (self._session["undo"] + [current])[-UNDO_LIMIT:]
            event = {"type": "batch", "request_id": command["request_id"], "operations": kinds}
            if bridge_digest is not None:
                event["bridge_digest"] = bridge_digest
            return self._commit(candidate, undo, [], event, frames=frames, operations=command["operations"])

    def undo(self, *, expected_revision, steps=1):
        return self._restore(expected_revision, "undo", "redo", steps)

    def redo(self, *, expected_revision, steps=1):
        return self._restore(expected_revision, "redo", "undo", steps)

    def _restore(self, expected_revision, source, destination, steps):
        schema.integer(steps, "steps", 1, UNDO_LIMIT)
        with self._lock:
            current = self._current_at(expected_revision)
            stack = self._session[source]
            if not stack:
                raise ValidationError(f"No operation to {source}")
            if steps > len(stack):
                raise ValidationError(f"Only {len(stack)} changes are available to {source}")
            target_index = len(stack) - steps
            candidate = {**stack[target_index], "revision": current["revision"] + 1}
            schema.revision(candidate["revision"])
            opposite = self._session[destination] + [current] + list(reversed(stack[target_index + 1:]))
            stacks = {
                source: stack[:target_index],
                destination: opposite[-UNDO_LIMIT:],
            }
            event = {"type": source}
            if steps > 1:
                event["steps"] = steps
            return self._commit(candidate, stacks["undo"], stacks["redo"], event,
                                restore_revision=stack[target_index]["revision"])

    def _commit(self, state, undo, redo, event, *, frames=(), restore_revision=None, operations=None):
        entry = {**event, "revision": state["revision"]}
        updated = {
            "save_version": SAVE_VERSION,
            "state": state,
            "undo": undo,
            "redo": redo,
            "history": (self._session["history"] + [entry])[-HISTORY_LIMIT:],
        }
        if schema.ruleset_for(state).ID == "mystaria":
            journal_entry = event_journal.make_entry(self._session["state"], state, entry, operations,
                                                     restored_revision=restore_revision)
            updated["mystaria_journal"] = event_journal.append(self._session.get("mystaria_journal", []), journal_entry)
        records = self._session.get("recap", [])
        cursor = self._recap_cursor(self._session["state"]["revision"])
        if restore_revision is None:
            records = [item for item in records if item["revision"] <= cursor] + list(frames)
        elif records:
            cursor = self._recap_cursor(restore_revision)

        # Restored states get fresh revisions. Keep the original timeline cursor
        # while they remain reachable through undo or redo.
        cursors = {}
        if records:
            for snapshot in undo + redo:
                number = snapshot["revision"]
                original = self._recap_cursor(number)
                if original != number:
                    cursors[str(number)] = original
            if restore_revision is not None:
                cursors[str(state["revision"])] = cursor
            # Keep the latest combat plus any older combat still reachable by undo.
            earliest = min([cursors.get(str(item["revision"]), item["revision"]) for item in undo + redo]
                           + [cursors.get(str(state["revision"]), state["revision"])])
            start = next((index for index in range(len(records) - 1, -1, -1)
                          if records[index].get("start") and records[index]["revision"] <= earliest), 0)
            updated["recap"] = records[start:]
        if cursors:
            updated["recap_cursors"] = cursors

        if self._store is not None:
            self._store.commit(self._session, updated)
        self._session = updated
        self._hypothetical = None
        return deepcopy(state)
