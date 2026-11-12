"""A revision-bound queue for locally approved, horizontal token moves."""

import os
import re
import secrets
from dataclasses import dataclass
from threading import Lock
from time import monotonic

from . import schema
from .engine import RevisionConflict
from .operations import require_record


DEFAULT_BRIDGE_PORT = 8767
PROPOSAL_LIMIT = 128
PENDING_LIMIT = 16
PROPOSAL_LIFETIME = 600
KEY_PATTERN = re.compile(r"[A-Za-z0-9_-]{43}")


class BridgeError(ValueError):
    def __init__(self, status, message):
        self.status = status
        super().__init__(message)


def read_bridge_key(path):
    key = path.read_text(encoding="ascii").strip()
    if not KEY_PATTERN.fullmatch(key):
        raise ValueError("Invalid move bridge key file")
    return key


def open_bridge_key(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        return read_bridge_key(path)
    key = secrets.token_urlsafe(32)
    with os.fdopen(fd, "w", encoding="ascii") as handle:
        handle.write(key + "\n")
    return key


@dataclass
class MoveProposal:
    payload: dict
    token_name: str
    start: dict
    command: dict
    expires_at: float
    status: str = "pending"
    applied_revision: int | None = None

    def receipt(self):
        return {
            "request_id": self.payload["request_id"],
            "token_id": self.payload["token_id"],
            "token_name": self.token_name,
            "expected_revision": self.payload["expected_revision"],
            "from": dict(self.start),
            "to": dict(self.payload["position"]),
            "status": self.status,
            "applied_revision": self.applied_revision,
        }


class MoveBridge:
    def __init__(self, engine):
        self.engine = engine
        self._lock = Lock()
        self._proposals = {}

    def read(self):
        state = self.engine.snapshot()
        arena_fields = ("width_squares", "height_squares", "feet_per_square")
        token_fields = ("id", "name", "x", "y", "absolute_z_ft", "footprint")
        return {
            "encounter_id": state["encounter_id"],
            "revision": state["revision"],
            "arena": {field: state["arena"][field] for field in arena_fields},
            "tokens": [{field: token[field] for field in token_fields} for token in state["tokens"]],
        }

    def _refresh(self, revision):
        now = monotonic()
        for proposal in self._proposals.values():
            if proposal.status == "pending":
                if proposal.payload["expected_revision"] != revision:
                    proposal.status = "stale"
                elif proposal.expires_at <= now:
                    proposal.status = "expired"

    def _audit_receipt(self, request_id):
        for entry in reversed(self.engine.history()):
            if entry.get("request_id") == f"bridge-{request_id}":
                return {"request_id": request_id, "status": "applied", "applied_revision": entry["revision"]}
        return None

    def propose(self, payload):
        schema.fields(payload, "move proposal", {"request_id", "encounter_id", "expected_revision", "token_id", "position"})
        schema.encounter_id(payload["request_id"], "request_id")
        schema.encounter_id(payload["encounter_id"], "encounter_id")
        schema.revision(payload["expected_revision"], "expected_revision")
        schema.identifier(payload["token_id"], "token_id")
        position = payload["position"]
        schema.fields(position, "position", {"x", "y"})
        for axis in ("x", "y"):
            schema.number(position[axis], f"position.{axis}", 0, schema.MAX_SQUARES)

        with self._lock:
            state = self.engine.snapshot()
            self._refresh(state["revision"])
            request_id = payload["request_id"]
            previous = self._proposals.get(request_id)
            if previous:
                if previous.payload != payload:
                    raise BridgeError(409, "Request ID already identifies another proposal")
                return previous.receipt()
            if self._audit_receipt(request_id):
                raise BridgeError(409, "Move already applied. Read its status with the same request ID.")
            if payload["encounter_id"] != state["encounter_id"] or payload["expected_revision"] != state["revision"]:
                raise BridgeError(409, "The board has changed. Read it and propose again.")
            if sum(item.status == "pending" for item in self._proposals.values()) >= PENDING_LIMIT:
                raise BridgeError(429, "The DM must review some pending moves first")
            token = require_record(state["tokens"], payload["token_id"], "token", "token_id")
            start = {"x": token["x"], "y": token["y"]}
            if position == start:
                raise schema.ValidationError("Destination matches the token's current position")
            command = {
                "request_id": f"bridge-{request_id}", "encounter_id": state["encounter_id"],
                "expected_revision": state["revision"], "operations": [{
                    "type": "move_token", "token_id": token["id"],
                    "position": {**position, "z_ft": token["absolute_z_ft"]},
                }],
            }
            self.engine.submit({**command, "preview_only": True})
            proposal = MoveProposal({**payload, "position": dict(position)}, token["name"], start,
                                    command, monotonic() + PROPOSAL_LIFETIME)
            if len(self._proposals) >= PROPOSAL_LIMIT:
                oldest_finished = next(key for key, item in self._proposals.items() if item.status != "pending")
                del self._proposals[oldest_finished]
            self._proposals[request_id] = proposal
            return proposal.receipt()

    def status(self, request_id):
        schema.encounter_id(request_id, "request_id")
        with self._lock:
            self._refresh(self.engine.snapshot()["revision"])
            proposal = self._proposals.get(request_id)
            if proposal:
                return proposal.receipt()
            receipt = self._audit_receipt(request_id)
            if receipt:
                return receipt
            raise BridgeError(404, "Move proposal not found")

    def pending(self):
        with self._lock:
            self._refresh(self.engine.snapshot()["revision"])
            return [item.receipt() for item in self._proposals.values() if item.status == "pending"]

    def review(self, request_id, decision):
        schema.encounter_id(request_id, "request_id")
        if decision not in ("approve", "reject"):
            raise schema.ValidationError("Expected approve or reject")
        with self._lock:
            self._refresh(self.engine.snapshot()["revision"])
            proposal = self._proposals.get(request_id)
            if not proposal:
                raise BridgeError(404, "Move proposal not found")
            if proposal.status != "pending":
                return proposal.receipt()
            if decision == "reject":
                proposal.status = "rejected"
            else:
                try:
                    state = self.engine.submit(proposal.command)
                except RevisionConflict:
                    proposal.status = "stale"
                else:
                    proposal.status = "applied"
                    proposal.applied_revision = state["revision"]
            return proposal.receipt()
