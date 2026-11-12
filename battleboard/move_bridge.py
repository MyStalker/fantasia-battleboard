"""A revision-bound queue for locally approved token edits."""

import os
import re
import secrets
from copy import deepcopy
from dataclasses import dataclass
from threading import Lock
from time import monotonic
from uuid import uuid4

from . import schema
from .bridge_edits import compile_edits, token_view
from .engine import RevisionConflict
from .images import describe_png
from .operations import MAX_OPERATIONS, require_record
from .storage import MAX_BRIDGE_REQUEST_IDS


DEFAULT_BRIDGE_PORT = 8767
PROPOSAL_LIMIT = 128
PENDING_LIMIT = MAX_BRIDGE_REQUEST_IDS
PROPOSAL_LIFETIME = 600
MAX_STAGED_BYTES = 48 * 1024 * 1024
MAX_STAGED_PORTRAITS = 64
KEY_PATTERN = re.compile(r"[A-Za-z0-9_-]{43}")


class BridgeError(ValueError):
    def __init__(self, status, message):
        self.status = status
        super().__init__(message)


def read_bridge_key(path):
    key = path.read_text(encoding="ascii").strip()
    if not KEY_PATTERN.fullmatch(key):
        raise ValueError("Invalid Battleboard bridge key file")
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
class StagedPortrait:
    raw: bytes
    asset: dict
    expires_at: float


@dataclass
class Proposal:
    payload: dict
    edits: list
    operations: list
    changes: list
    staged_ids: set
    expires_at: float
    legacy_move: dict
    status: str = "pending"
    applied_revision: int | None = None

    def receipt(self):
        return {
            "request_id": self.payload["request_id"],
            "expected_revision": self.payload["expected_revision"],
            "changes": deepcopy(self.changes),
            "status": self.status,
            "applied_revision": self.applied_revision,
            **deepcopy(self.legacy_move),
        }


def review_signature(changes):
    return [(row["token_id"], row["action"], row["fields"]) for row in changes]


class MoveBridge:
    def __init__(self, engine, artwork=None):
        self.engine = engine
        self.artwork = artwork
        self._lock = Lock()
        self._proposals = {}
        self._staged = {}

    def read(self):
        state = self.engine.snapshot()
        arena_fields = ("width_squares", "height_squares", "feet_per_square")
        return {
            "encounter_id": state["encounter_id"],
            "revision": state["revision"],
            "arena": {field: state["arena"][field] for field in arena_fields},
            "tokens": [token_view(state, token) for token in state["tokens"]],
        }

    def _refresh(self, revision):
        now = monotonic()
        for proposal in self._proposals.values():
            if proposal.status == "pending":
                if proposal.payload["expected_revision"] != revision:
                    proposal.status = "stale"
                elif proposal.expires_at <= now:
                    proposal.status = "expired"
        for asset_id, upload in list(self._staged.items()):
            if upload.expires_at <= now:
                del self._staged[asset_id]

    def _audit_receipt(self, request_id):
        for entry in reversed(self.engine.history()):
            if (entry.get("request_id") == f"bridge-{request_id}"
                    or request_id in entry.get("bridge_request_ids", ())):
                return {"request_id": request_id, "status": "applied", "applied_revision": entry["revision"]}
        return None

    def stage_portrait(self, raw):
        if self.artwork is None:
            raise BridgeError(503, "Portrait staging is unavailable")
        asset_id, asset = describe_png(raw, "portrait")
        with self._lock:
            self._refresh(self.engine.snapshot()["revision"])
            if asset_id not in self._staged and (
                len(self._staged) >= MAX_STAGED_PORTRAITS
                or sum(len(item.raw) for item in self._staged.values()) + len(raw) > MAX_STAGED_BYTES
            ):
                raise BridgeError(429, "Portrait staging is full. Try again after staged uploads expire.")
            self._staged[asset_id] = StagedPortrait(raw, asset, monotonic() + PROPOSAL_LIFETIME)
        return {"portrait_asset_id": asset_id}

    def preview_portrait(self, asset_id):
        schema.identifier(asset_id, "portrait ID")
        with self._lock:
            state = self.engine.snapshot()
            self._refresh(state["revision"])
            asset = state["assets"].get(asset_id)
            upload = self._staged.get(asset_id)
            if upload and any(proposal.status == "pending" and asset_id in proposal.staged_ids
                              for proposal in self._proposals.values()):
                return upload.raw
            if self.artwork and asset and asset["kind"] == "portrait":
                try:
                    return self.artwork.load(asset["filename"])
                except (FileNotFoundError, schema.ValidationError):
                    pass
            raise BridgeError(404, "Portrait preview is unavailable")

    def propose(self, payload):
        envelope = {"request_id", "encounter_id", "expected_revision"}
        legacy = not isinstance(payload, dict) or "operations" not in payload
        schema.fields(payload, "proposal", envelope | ({"token_id", "position"} if legacy else {"operations"}))
        schema.encounter_id(payload["request_id"], "request_id")
        schema.encounter_id(payload["encounter_id"], "encounter_id")
        schema.revision(payload["expected_revision"], "expected_revision")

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
                raise BridgeError(409, "Proposal already applied. Read its status with the same request ID.")
            if payload["encounter_id"] != state["encounter_id"] or payload["expected_revision"] != state["revision"]:
                raise BridgeError(409, "The board has changed. Read it and propose again.")
            if sum(item.status == "pending" for item in self._proposals.values()) >= PENDING_LIMIT:
                raise BridgeError(429, "The DM must review some pending proposals first")

            legacy_move = {}
            if legacy:
                token = require_record(state["tokens"], payload["token_id"], "token", "token_id")
                position = payload["position"]
                schema.fields(position, "position", {"x", "y"})
                edits = [{"type": "update_token", "token_id": token["id"], "changes": position}]
                legacy_move = {"token_id": token["id"], "token_name": token["name"],
                               "from": {"x": token["x"], "y": token["y"]}, "to": position}
            else:
                edits = payload["operations"]
            _, operations, changes = compile_edits(state, edits, self._staged_assets())
            staged_ids = {operation["asset_id"] for operation in operations if operation["type"] == "put_asset"
                          and operation["asset_id"] not in state["assets"]}
            expires = monotonic() + PROPOSAL_LIFETIME
            for asset_id in staged_ids:
                self._staged[asset_id].expires_at = expires
            proposal = Proposal(deepcopy(payload), deepcopy(edits), operations, changes, staged_ids, expires,
                                deepcopy(legacy_move))
            if len(self._proposals) >= PROPOSAL_LIMIT:
                oldest_finished = next(key for key, item in self._proposals.items() if item.status != "pending")
                del self._proposals[oldest_finished]
            self._proposals[request_id] = proposal
            return proposal.receipt()

    def _staged_assets(self):
        return {asset_id: upload.asset for asset_id, upload in self._staged.items()}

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
            raise BridgeError(404, "Proposal not found")

    def pending(self):
        with self._lock:
            self._refresh(self.engine.snapshot()["revision"])
            return [item.receipt() for item in self._proposals.values() if item.status == "pending"]

    def _apply(self, state, operations, proposals):
        for asset_id in set().union(*(proposal.staged_ids for proposal in proposals)) - state["assets"].keys():
            self.artwork.save(self._staged[asset_id].raw, "portrait")
        ids = [proposal.payload["request_id"] for proposal in proposals]
        request_id = f"bridge-{ids[0]}" if len(ids) == 1 else f"bridge-bulk-{uuid4()}"
        updated = self.engine.submit({
            "request_id": request_id, "encounter_id": state["encounter_id"],
            "expected_revision": state["revision"], "operations": operations,
        }, bridge_request_ids=ids if len(ids) > 1 else ())
        for proposal in proposals:
            proposal.status = "applied"
            proposal.applied_revision = updated["revision"]

    def review(self, request_id, decision):
        schema.encounter_id(request_id, "request_id")
        if decision not in ("approve", "reject"):
            raise schema.ValidationError("Expected approve or reject")
        with self._lock:
            state = self.engine.snapshot()
            self._refresh(state["revision"])
            proposal = self._proposals.get(request_id)
            if not proposal:
                receipt = self._audit_receipt(request_id)
                if receipt:
                    return receipt
                raise BridgeError(404, "Proposal not found")
            if proposal.status == "pending":
                if decision == "reject":
                    proposal.status = "rejected"
                else:
                    try:
                        self._apply(state, proposal.operations, [proposal])
                    except RevisionConflict:
                        proposal.status = "stale"
            return proposal.receipt()

    def review_all(self, request_ids):
        for index, request_id in schema.items(request_ids, "request_ids", PENDING_LIMIT):
            schema.encounter_id(request_id, f"request_ids[{index}]")
        if not request_ids or len(set(request_ids)) != len(request_ids):
            raise schema.ValidationError("Choose a nonempty list of distinct proposals")
        with self._lock:
            state = self.engine.snapshot()
            self._refresh(state["revision"])
            pending = {key: item for key, item in self._proposals.items() if item.status == "pending"}
            if set(request_ids) != pending.keys():
                receipts = [self._audit_receipt(request_id) for request_id in request_ids]
                if all(receipts) and len({receipt["applied_revision"] for receipt in receipts}) == 1:
                    return receipts
                raise BridgeError(409, "The proposal list changed. Refresh it and review again.")
            candidate = state
            combined = []
            staged = self._staged_assets()
            proposals = list(pending.values())
            for index, proposal in enumerate(proposals, 1):
                try:
                    candidate, operations, changes = compile_edits(candidate, proposal.edits, staged)
                except schema.ValidationError as error:
                    raise BridgeError(409, f"Proposal {index} conflicts with earlier proposals: {error}") from error
                if review_signature(changes) != review_signature(proposal.changes):
                    raise BridgeError(409, f"Proposal {index} changes the reviewed result when combined. "
                                      "Reject the conflicting proposal or ask for a single combined proposal.")
                combined.extend(operations)
            if len(combined) > MAX_OPERATIONS:
                raise BridgeError(422, "Accepting all exceeds the engine's edit limit. Review a smaller set.")
            self._apply(state, combined, proposals)
            return [proposal.receipt() for proposal in proposals]
