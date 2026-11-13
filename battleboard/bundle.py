"""Portable encounter ZIP files and browser uploads of existing token presets."""
import json
from io import BytesIO
from zipfile import BadZipFile, ZIP_DEFLATED, ZIP_STORED, ZipFile

from . import schema
from .images import MAX_BYTES, describe_png
from .presets import Presets
from .storage import reject_constant, unique_object


MAX_JSON = 8 * 1024 * 1024
MAX_BUNDLE = 128 * 1024 * 1024
MANIFEST = "battleboard.json"


def parse_json(raw):
    try:
        return json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique_object, parse_constant=reject_constant)
    except (ValueError, RecursionError) as error:
        raise schema.ValidationError("Invalid Battleboard JSON file") from error


def token_from_file(raw):
    state = Presets.validate(parse_json(raw))["state"]
    if (len(state["tokens"]) != 1 or state["terrain"] or state.get("effects") or state["combat"]["round"] is not None or
            state["arena"].get("background_asset_id") or state["arena"].get("side_map") or
            any(asset["kind"] != "portrait" for asset in state["assets"].values())):
        raise schema.ValidationError("Choose an exported token preset JSON")
    return state


def write_bundle(state, load_art):
    used = {token.get("portrait_asset_id") for token in state["tokens"]}
    used.add(state["arena"].get("background_asset_id"))
    if state["arena"].get("side_map"):
        used.add(state["arena"]["side_map"]["asset_id"])
    state = {**state, "assets": {key: asset for key, asset in state["assets"].items() if key in used}}
    manifest = json.dumps({"version": 1, "state": state}, ensure_ascii=False, allow_nan=False).encode("utf-8")
    if len(manifest) > MAX_JSON:
        raise schema.ValidationError("The encounter is too large for a portable bundle")
    output = BytesIO()
    total = len(manifest)
    with ZipFile(output, "w") as archive:
        archive.writestr(MANIFEST, manifest, compress_type=ZIP_DEFLATED)
        for filename in sorted({asset["filename"] for asset in state["assets"].values()}):
            raw = load_art(filename)
            total += len(raw)
            if total > MAX_BUNDLE:
                raise schema.ValidationError("The encounter bundle exceeds 128 MB")
            archive.writestr("artwork/" + filename, raw)
    if output.tell() > MAX_BUNDLE:
        raise schema.ValidationError("The encounter bundle exceeds 128 MB")
    return output.getvalue()


def read_bundle(raw):
    try:
        with ZipFile(BytesIO(raw)) as archive:
            entries = archive.infolist()
            names = {entry.filename: entry for entry in entries}
            if (len(entries) != len(names) or len(entries) > 1001 or MANIFEST not in names or
                    names[MANIFEST].file_size > MAX_JSON or
                    sum(entry.file_size for entry in entries) > MAX_BUNDLE or
                    any(entry.flag_bits & 1 or entry.compress_type not in (ZIP_STORED, ZIP_DEFLATED) for entry in entries)):
                raise schema.ValidationError("Invalid or oversized Battleboard bundle")
            manifest = parse_json(archive.read(MANIFEST))
            schema.fields(manifest, "bundle", {"version", "state"})
            schema.version(manifest["version"], "bundle version", 1)
            state = manifest["state"]
            schema.validate_state(state)
            expected = {"artwork/" + asset["filename"] for asset in state["assets"].values()}
            if set(names) != expected | {MANIFEST} or any(names[name].file_size > MAX_BYTES for name in expected):
                raise schema.ValidationError("The bundle artwork does not match the encounter")
            artwork = {name.removeprefix("artwork/"): archive.read(name) for name in expected}
            for asset_id, asset in state["assets"].items():
                copied_id, copied = describe_png(artwork[asset["filename"]], asset["kind"])
                if copied_id != asset_id or copied["filename"] != asset["filename"]:
                    raise schema.ValidationError("The bundle artwork checksum does not match the encounter")
            return state, artwork
    except (BadZipFile, OSError, RuntimeError, ValueError) as error:
        if isinstance(error, schema.ValidationError):
            raise
        raise schema.ValidationError("Could not read this Battleboard ZIP bundle") from error
