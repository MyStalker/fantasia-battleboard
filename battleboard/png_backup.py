"""Restore the tactical snapshot stored in a Battleboard PNG."""

import json
import struct
import zlib
from uuid import uuid4

from . import schema
from .images import PNG_SIGNATURE
from .storage import reject_constant, unique_object
from .rulesets.movement import tactical_ledger
from .rulesets.actions import tactical_ledger as tactical_actions
from .rulesets.resources import tactical_token
from .rulesets.medium import tactical_terrain


BACKUP_KEY = b"Fantasia Battleboard"
BACKUP_HEADER = BACKUP_KEY + b"\0\0\0\0\0"
MAX_BACKUP_PNG = 128 * 1024 * 1024


def tactical_backup(state):
    return {"version": 1, "state": {
        **{field: state[field] for field in
           ("schema_version", "ruleset", "encounter_id", "revision", "combat",
            "effects", *schema.HP_CHANGE_FIELDS) if field in state},
        "terrain": tactical_terrain(state),
        **{field:state[field] for field in ("mystaria_fire_exposures","mystaria_fire_rounds") if field in state},
        **({"mystaria_movement": tactical_ledger(state)} if "mystaria_movement" in state else {}),
        **({"mystaria_actions": tactical_actions(state)} if "mystaria_actions" in state else {}),
        "arena": {field: value for field, value in state["arena"].items()
                  if field not in ("background_asset_id", "side_map")},
        "assets": {},
        "tokens": [tactical_token(token) for token in state["tokens"]],
    }}


def read_backup(raw):
    if len(raw) > MAX_BACKUP_PNG or not raw.startswith(PNG_SIGNATURE):
        raise schema.ValidationError("Choose an original Battleboard PNG up to 128 MB")
    data = memoryview(raw)
    offset = len(PNG_SIGNATURE)
    backup = None
    while offset + 12 <= len(data):
        length, kind = struct.unpack_from(">I4s", data, offset)
        end = offset + 8 + length
        if end + 4 > len(data) or (offset == len(PNG_SIGNATURE) and (kind, length) != (b"IHDR", 13)):
            break
        chunk = data[offset + 8:end]
        checksum, = struct.unpack_from(">I", data, end)
        if zlib.crc32(chunk, zlib.crc32(kind)) != checksum:
            raise schema.ValidationError("PNG checksum does not match")
        if kind == b"iTXt" and bytes(chunk[:len(BACKUP_KEY) + 1]) == BACKUP_KEY + b"\0":
            if backup is not None or bytes(chunk[:len(BACKUP_HEADER)]) != BACKUP_HEADER:
                raise schema.ValidationError("Invalid or duplicate Battleboard backup metadata")
            backup = chunk[len(BACKUP_HEADER):]
        if kind == b"IEND" and length == 0 and end + 4 == len(data):
            if backup is None:
                raise schema.ValidationError("This PNG has no Battleboard backup. Use the original exported file.")
            try:
                payload = json.loads(bytes(backup).decode("utf-8"), object_pairs_hook=unique_object,
                                     parse_constant=reject_constant)
            except (ValueError, RecursionError) as error:
                raise schema.ValidationError("Invalid Battleboard backup JSON") from error
            schema.fields(payload, "PNG backup", {"version", "state"})
            schema.version(payload["version"], "PNG backup version", 1)
            state = payload["state"]
            schema.validate_state(state)
            state = tactical_backup(state)["state"]
            return {**state, "encounter_id": str(uuid4()), "revision": 0}
        offset = end + 4
    raise schema.ValidationError("The PNG is incomplete or malformed")
