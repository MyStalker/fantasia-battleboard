"""Create-only Slate campaign publication packages and client read-back receipts.

The local board has no GitHub credentials and never makes repository requests.
The DM's authorized GitHub connector creates/verifies the exact immutable file.
The binding is configured locally, not supplied by remote tool arguments.
"""
import hashlib
import json
import re

from . import handoff, schema
from .storage import JsonStore, SaveConflict, read_session, replace_file, unique_object, reject_constant, validate_bridge_digest

CAMPAIGN = "slate"
PRIVATE_REPO = re.compile(r"MyStalker/mystaria-slate-[A-Za-z0-9][A-Za-z0-9._-]{0,80}")
BRANCH = "main"
DIRECTORY = "campaigns/slate/encounters/battleboard"
MAX_CONNECTOR_BYTES = 128 * 1024
GIT_SHA = re.compile(r"[0-9a-f]{40}")


def read_json_record(path, maximum=16 * 1024):
    if path.is_symlink():
        raise schema.ValidationError("Publication sidecar must be a local regular file")
    if not path.exists():
        return None
    try:
        if not path.is_file() or path.stat().st_size > maximum:
            raise ValueError("invalid sidecar size/type")
        value = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_object,
                           parse_constant=reject_constant)
        if not isinstance(value, dict):
            raise ValueError("publication sidecar must be a JSON object")
        return value
    except (ValueError, OSError, RecursionError) as error:
        raise schema.ValidationError("Publication sidecar could not be verified; review it manually") from error


def encode(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n").encode()


def binding_path(save_path):
    return save_path.with_name(save_path.name + ".publication-binding.json")


def binding_for(state, campaign, encounter, repository):
    schema.encounter_id(encounter, "publication encounter UUID")
    if campaign != CAMPAIGN:
        raise schema.ValidationError("Only Slate's Lillia campaign has this publication mapping")
    if not isinstance(repository, str) or not PRIVATE_REPO.fullmatch(repository):
        raise schema.ValidationError("Choose an explicitly approved dedicated private MyStalker/mystaria-slate-* repository; the Codex and Fantasia repositories are not publication targets")
    schema.require_capability(state, "mechanical_journal")
    if state["encounter_id"] != encounter:
        raise schema.ValidationError("Publication binding must match the exact opened encounter")
    return {"version": 1, "campaign": CAMPAIGN, "encounter_id": encounter, "ruleset_id": "mystaria",
            "repository": repository, "required_repository_visibility": "private", "branch": BRANCH, "directory": DIRECTORY}


def configure(engine, save_path, campaign, encounter, repository=None):
    """Explicit owner startup opt-in; do not silently enable an existing binding."""
    if campaign is None and encounter is None and repository is None:
        return None
    if campaign is None or encounter is None or repository is None or save_path is None:
        raise schema.ValidationError("Publication requires a named campaign, exact encounter UUID, dedicated private repository and saved board")
    with engine._lock, JsonStore(save_path)._exclusive():
        state = engine.snapshot()
        binding = binding_for(state, campaign, encounter, repository)
        disk, _ = read_session(save_path)
        if disk["state"] != state:
            raise SaveConflict("Encounter changed before configuring publication")
        path = binding_path(save_path)
        old = read_json_record(path)
        if old is not None and old != binding:
            raise schema.ValidationError("Existing publication binding differs; do not remap this encounter silently")
        if old is None:
            replace_file(path, encode(binding))
        if read_json_record(path) != binding:
            raise SaveConflict("Could not verify local campaign publication binding")
        return binding


def verify_binding(state, save_path, encounter, binding):
    if binding is None:
        raise schema.ValidationError("Campaign publication is not enabled for this bridge")
    expected = binding_for(state, binding.get("campaign"), encounter, binding.get("repository"))
    if binding != expected or read_json_record(binding_path(save_path)) != expected:
        raise schema.ValidationError("Campaign publication binding mismatch")


def git_blob_sha(raw):
    return hashlib.sha1(b"blob " + str(len(raw)).encode("ascii") + b"\0" + raw).hexdigest()


def package(record, binding):
    doc = record["document"]
    handoff_id = doc["handoff_id"]
    validate_bridge_digest(handoff_id, "handoff ID")
    if doc["encounter_id"] != binding["encounter_id"] or doc.get("ruleset", {}).get("id") != "mystaria":
        raise schema.ValidationError("Confirmed handoff scope does not match the campaign binding")
    previous = doc.get("previous_handoff_id")
    if previous is not None:
        validate_bridge_digest(previous, "previous handoff ID")
    path = f'{binding["directory"]}/{binding["encounter_id"]}/{handoff_id}.md'
    # All variable metadata above the code block is validated safe. The JSON
    # below is an exact machine-readable confirmed mechanical record, not prose
    # canon or a player-visible draft. JSON newlines inside strings stay escaped.
    content = ("# Battleboard mechanical handoff — DM only\n\n"
               "Confirmed mechanical record; not a confirmed narration, player post, or shared canon.\n\n"
               f"- Campaign: {binding['campaign']} (Lillia)\n"
               f"- Encounter: {binding['encounter_id']}\n"
               f"- Handoff: {handoff_id}\n"
               f"- Coverage: after revision {doc['after_revision']} through revision {doc['through_revision']}\n"
               f"- Previous handoff: {previous or 'none'}\n"
               f"- Document SHA-256: {record['preview_digest']}\n\n"
               "```json\n" + encode(record).decode("utf-8") + "```\n")
    raw = content.encode("utf-8")
    manifest = {"campaign": binding["campaign"], "encounter_id": binding["encounter_id"],
                "repository_full_name": binding["repository"], "required_repository_visibility": binding["required_repository_visibility"],
                "branch": binding["branch"], "path": path,
                "handoff_id": handoff_id, "previous_handoff_id": previous,
                "after_revision": doc["after_revision"], "through_revision": doc["through_revision"],
                "document_digest": record["preview_digest"], "blob_sha": git_blob_sha(raw),
                "content_bytes": len(raw)}
    manifest["publication_id"] = handoff.digest(manifest)
    return manifest, content


def receipt_path(save_path, handoff_id):
    # Use the same guarded per-encounter archive directory. The receipt suffix
    # is not a handoff filename and can never be loaded as a confirmed record.
    return handoff.archive_path(save_path, handoff_id).with_suffix(".publication.json")


def receipt_for(save_path, manifest):
    receipt = read_json_record(receipt_path(save_path, manifest["handoff_id"]))
    if receipt is None:
        return None
    schema.fields(receipt, "publication receipt", {"version", "manifest", "verified_commit", "verified_repository_visibility", "status"})
    if (receipt["version"] != 1 or receipt["manifest"] != manifest
            or receipt["status"] != "client_readback_reported"
            or receipt["verified_repository_visibility"] != "private"
            or not isinstance(receipt["verified_commit"], str)
            or not GIT_SHA.fullmatch(receipt["verified_commit"])):
        raise schema.ValidationError("Existing publication receipt does not match the exact package")
    return receipt


def submit(engine, save_path, encounter, binding, args, *, acknowledge=False):
    if acknowledge:
        schema.fields(args, "publication read-back", {"handoff_id", "publication_id", "verified_blob_sha",
                                                       "verified_commit", "verified_repository_visibility", "dm_confirmed"})
        if args["dm_confirmed"] is not True:
            raise schema.ValidationError("Explicit DM authorization of publication is required")
        if args["verified_repository_visibility"] != "private":
            raise schema.ValidationError("Full mechanical handoffs require an actually verified private repository")
        for key in ("verified_blob_sha", "verified_commit"):
            if not isinstance(args[key], str) or not GIT_SHA.fullmatch(args[key]):
                raise schema.ValidationError(f"{key} must be a Git SHA")
        validate_bridge_digest(args["publication_id"], "publication ID")
    else:
        schema.fields(args, "publication package", set(), {"handoff_id", "include_content"})
        if type(args.get("include_content", False)) is not bool:
            raise schema.ValidationError("include_content must be boolean")
    if "handoff_id" in args:
        validate_bridge_digest(args["handoff_id"], "handoff ID")
    with engine._lock:
        state = engine.snapshot()
        verify_binding(state, save_path, encounter, binding)
        with JsonStore(save_path)._exclusive():
            disk, _ = read_session(save_path)
            if disk["state"] != state:
                raise SaveConflict("Encounter changed before preparing publication")
            record = handoff.read_confirmed(save_path, encounter, args.get("handoff_id"))
            manifest, content = package(record, binding)
            receipt = receipt_for(save_path, manifest)
            if acknowledge:
                if (manifest["publication_id"] != args["publication_id"]
                        or manifest["blob_sha"] != args["verified_blob_sha"]):
                    raise schema.ValidationError("GitHub read-back does not match the exact publication package")
                if receipt is None:
                    path = receipt_path(save_path, manifest["handoff_id"])
                    path.parent.mkdir(exist_ok=True)
                    receipt = {"version": 1, "manifest": manifest, "verified_commit": args["verified_commit"],
                               "status": "client_readback_reported", "verified_repository_visibility": "private"}
                    replace_file(path, encode(receipt))
                    if receipt_for(save_path, manifest) != receipt:
                        raise SaveConflict("Could not verify publication receipt")
                return {"status": receipt["status"], "receipt": receipt}
            result = {"status": "client_readback_reported" if receipt else "ready_for_review", "manifest": manifest}
            if receipt:
                result["receipt"] = receipt
            if manifest["content_bytes"] > MAX_CONNECTOR_BYTES:
                # Full authoritative local record is retained; do not truncate
                # a document and present it as an exact publishable file.
                result["status"] = receipt["status"] if receipt else "manual_transfer_required"
                result["note"] = "Exact package exceeds connector transfer limit; retain local record and transfer manually"
            elif args.get("include_content", False):
                result["content"] = content
            return result


def export_local(engine, save_path, encounter, binding, handoff_id=None):
    """Exact offline file for manual transfer, including large handoffs."""
    with engine._lock, JsonStore(save_path)._exclusive():
        state = engine.snapshot()
        verify_binding(state, save_path, encounter, binding)
        disk, _ = read_session(save_path)
        if disk["state"] != state:
            raise SaveConflict("Encounter changed before exporting publication package")
        record = handoff.read_confirmed(save_path, encounter, handoff_id)
        manifest, content = package(record, binding)
        path = handoff.archive_path(save_path, manifest["handoff_id"]).with_suffix(".publication.md")
        path.parent.mkdir(exist_ok=True)
        raw = content.encode("utf-8")
        if path.is_symlink() or (path.exists() and (not path.is_file()
                or path.stat().st_size != len(raw) or path.read_bytes() != raw)):
            raise SaveConflict("Existing local publication export differs; do not overwrite it")
        if not path.exists():
            replace_file(path, raw)
        if path.read_bytes() != raw:
            raise SaveConflict("Could not verify local publication export")
        return {"manifest": manifest, "local_file": str(path)}


def main():
    import argparse
    from pathlib import Path
    from .engine import EncounterEngine
    from .storage import SaveError

    parser = argparse.ArgumentParser(description="Export a verified local campaign handoff for manual transfer")
    parser.add_argument("--file", type=Path, required=True, help="Existing explicitly bound encounter save")
    parser.add_argument("--encounter", required=True, help="Exact encounter UUID")
    parser.add_argument("--handoff-id", help="Exact confirmed handoff ID; defaults to latest")
    args = parser.parse_args()
    try:
        path = args.file.resolve()
        engine = EncounterEngine.open(path)
        binding = read_json_record(binding_path(path))
        print(json.dumps(export_local(engine, path, args.encounter, binding, args.handoff_id), ensure_ascii=False))
    except (OSError, ValueError, SaveError) as error:
        parser.exit(1, f"Battleboard publication export: {error}\n")


if __name__ == "__main__":
    main()
