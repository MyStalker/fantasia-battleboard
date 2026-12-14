"""Apply authenticated, revision-bound token edits and keep receipts for retries."""

import hashlib
import json
import os
import re
import secrets
from copy import deepcopy
from dataclasses import dataclass
from threading import Lock
from time import monotonic

from . import schema
from .bridge_edits import compile_edits, token_view
from .images import describe_png
from .operations import require_record
from .rulesets import capabilities
from .rulesets.movement import summary as movement_summary
from .rulesets.actions import summary as action_summary


DEFAULT_BRIDGE_PORT = 8767
RECEIPT_LIMIT = 128
STAGED_LIFETIME = 600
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


class MoveBridge:
    def __init__(self, engine, artwork=None, *, presets=None):
        self.presets = presets
        self.engine = engine
        self.artwork = artwork
        self._lock = Lock()
        self._receipts = {}
        self._staged = {}

    def read(self):
        state = self.engine.snapshot()
        arena_fields = ("width_squares", "height_squares", "feet_per_square")
        return {
            "encounter_id": state["encounter_id"],
            "revision": state["revision"],
            **({"ruleset": capabilities(schema.ruleset_for(state))} if "ruleset" in state else {}),
            "arena": {field: state["arena"][field] for field in arena_fields},
            "tokens": [token_view(state, token) for token in state["tokens"]],
            **({"movement": state["movement"]} if state.get("movement") else {}),
            **({"mystaria_actions": action_summary(state)} if schema.ruleset_for(state).ID == "mystaria" else {}),
            **({"mystaria_movement": movement_summary(state)} if schema.ruleset_for(state).ID == "mystaria" else {}),
        }

    def measure_range(self, source_token_id, target_token_id):
        state = self.engine.snapshot()
        tokens = state["tokens"]
        source = require_record(tokens, source_token_id, "token", "source_token_id")
        target = require_record(tokens, target_token_id, "token", "target_token_id")
        return {"encounter_id": state["encounter_id"], "revision": state["revision"],
                "source_token_id": source_token_id, "target_token_id": target_token_id,
                **schema.ruleset_for(state).measure_range(source, target, state)}

    def _prune_staged(self):
        now = monotonic()
        for asset_id, upload in list(self._staged.items()):
            if upload.expires_at <= now:
                del self._staged[asset_id]

    def _recorded(self, request_id):
        cached = self._receipts.get(request_id)
        if cached is not None:
            return cached
        for entry in reversed(self.engine.request_history()):
            if (entry.get("request_id") == f"bridge-{request_id}"
                    or request_id in entry.get("bridge_request_ids", ())):
                return entry.get("bridge_digest"), {
                    "request_id": request_id, "status": "applied", "applied_revision": entry["revision"],
                }
        return None

    def stage_portrait(self, raw):
        if self.artwork is None:
            raise BridgeError(503, "Portrait staging is unavailable")
        asset_id, asset = describe_png(raw, "portrait")
        with self._lock:
            self._prune_staged()
            if asset_id not in self._staged and (
                len(self._staged) >= MAX_STAGED_PORTRAITS
                or sum(len(item.raw) for item in self._staged.values()) + len(raw) > MAX_STAGED_BYTES
            ):
                raise BridgeError(429, "Portrait staging is full. Try again after staged uploads expire.")
            self._staged[asset_id] = StagedPortrait(raw, asset, monotonic() + STAGED_LIFETIME)
        return {"portrait_asset_id": asset_id}

    def apply(self, payload):
        envelope = {"request_id", "encounter_id", "expected_revision"}
        move = not isinstance(payload, dict) or "operations" not in payload
        schema.fields(payload, "bridge edit", envelope | ({"token_id", "position"} if move else {"operations"}))
        schema.encounter_id(payload["request_id"], "request_id")
        schema.encounter_id(payload["encounter_id"], "encounter_id")
        schema.revision(payload["expected_revision"], "expected_revision")
        try:
            encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
        except (ValueError, TypeError, RecursionError) as error:
            raise schema.ValidationError("Bridge edit contains an invalid JSON value") from error
        digest = hashlib.sha256(encoded).hexdigest()

        with self._lock:
            state = self.engine.snapshot()
            request_id = payload["request_id"]
            if payload["encounter_id"] != state["encounter_id"]:
                raise BridgeError(409, "The board has changed. Read it and try again.")
            previous = self._recorded(request_id)
            if previous:
                previous_digest, receipt = previous
                if previous_digest is None:
                    raise BridgeError(409, "This older edit is already applied. Check its receipt with the same request ID.")
                if previous_digest != digest:
                    raise BridgeError(409, "Request ID already identifies another edit")
                return deepcopy(receipt)
            if payload["expected_revision"] != state["revision"]:
                raise BridgeError(409, "The board has changed. Read it and try again.")

            move_fields = {}
            if move:
                token = require_record(state["tokens"], payload["token_id"], "token", "token_id")
                position = payload["position"]
                schema.fields(position, "position", {"x", "y"})
                edits = [{"type": "update_token", "token_id": token["id"], "changes": position}]
                move_fields = {"token_id": token["id"], "token_name": token["name"],
                               "from": {"x": token["x"], "y": token["y"]}, "to": dict(position)}
            else:
                edits = payload["operations"]
            self._prune_staged()
            staged = {asset_id: upload.asset for asset_id, upload in self._staged.items()}
            _, operations, changes = compile_edits(state, edits, staged)
            new_assets = {op["asset_id"] for op in operations if op["type"] == "put_asset"} - state["assets"].keys()
            for asset_id in new_assets:
                self.artwork.save(self._staged[asset_id].raw, "portrait")
            updated = self.engine.submit({
                "request_id": f"bridge-{request_id}", "encounter_id": state["encounter_id"],
                "expected_revision": state["revision"], "operations": operations,
            }, bridge_digest=digest)
            receipt = {
                "request_id": request_id, "expected_revision": state["revision"],
                "changes": changes, "status": "applied", "applied_revision": updated["revision"],
                **move_fields,
            }
            if len(self._receipts) >= RECEIPT_LIMIT:
                del self._receipts[next(iter(self._receipts))]
            self._receipts[request_id] = (digest, receipt)
            return deepcopy(receipt)

    def status(self, request_id):
        schema.encounter_id(request_id, "request_id")
        with self._lock:
            recorded = self._recorded(request_id)
            if recorded:
                return deepcopy(recorded[1])
            raise BridgeError(404, "Edit receipt not found")
