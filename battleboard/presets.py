"""Local reusable tokens and encounters with their registered artwork."""
import json
import re
from copy import deepcopy
from uuid import uuid4

from . import schema
from .engine import EncounterEngine, RevisionConflict
from .images import Artwork
from .operations import require_record
from .storage import reject_constant, replace_file, unique_object


FOLDER = re.compile(r"[A-Za-z0-9][A-Za-z0-9 _-]{0,63}")
PRESET_ID = re.compile(r"[0-9a-f]{32}")
INVALID_FILENAME = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def preset_filename(directory, name):
    stem = INVALID_FILENAME.sub("_", name).strip(" .")[:64].rstrip(" .") or "Token"
    if stem.split(".")[0].rstrip().upper() in schema.WINDOWS_DEVICES:
        stem = "_" + stem
    used = {item.name.casefold() for item in directory.iterdir()}
    candidate = directory / (stem + ".json")
    index = 2
    while candidate.name.casefold() in used:
        candidate = directory / f"{stem} ({index}).json"
        index += 1
    return candidate


class Presets:
    def __init__(self, save_path):
        self.save_path = save_path
        self.root = save_path.parent / "presets"
        self.art = Artwork(self.root / "artwork")

    def directory(self, kind, folder=""):
        if kind not in ("token", "encounter"):
            raise schema.ValidationError("Choose tokens or encounters")
        if not isinstance(folder, str) or (folder and not FOLDER.fullmatch(folder)):
            raise schema.ValidationError("Use letters, numbers, spaces, underscores or hyphens for the folder")
        folder = folder.strip()
        if folder.upper() in schema.WINDOWS_DEVICES:
            raise schema.ValidationError("Choose a different folder name")
        base = self.root / (kind + "s")
        path = base / folder
        if path.resolve() != path.absolute():
            raise schema.ValidationError("Preset folders must stay inside the Battleboard save folder")
        return path

    def list(self, kind, folder):
        base = self.directory(kind)
        directory = self.directory(kind, folder)
        folders = sorted(item.name for item in base.iterdir()
                         if item.is_dir() and FOLDER.fullmatch(item.name)) if base.is_dir() else []
        entries = []
        for _, preset_id, preset in self.records(kind, directory):
            entries.append({"id": preset_id, "name": preset["name"], "folder": folder})
        return {"folders": folders, "entries": sorted(entries, key=lambda entry: entry["name"].casefold())}

    def records(self, kind, directory):
        for item in sorted(directory.glob("*.json")):
            legacy_id = item.stem if PRESET_ID.fullmatch(item.stem) else None
            if legacy_id is None and kind != "token":
                continue
            preset = self.read(item)
            preset_id = preset.get("id", legacy_id)
            if preset_id is not None:
                yield item, preset_id, preset

    def read(self, path):
        if path.is_symlink():
            raise schema.ValidationError("Preset files must stay inside their folder")
        try:
            preset = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_object,
                                parse_constant=reject_constant)
        except FileNotFoundError as error:
            raise schema.ValidationError("Saved preset was not found") from error
        except (ValueError, RecursionError) as error:
            raise schema.ValidationError("Invalid preset file") from error
        return self.validate(preset)

    @staticmethod
    def validate(preset):
        schema.fields(preset, "preset", {"version", "name", "state"}, {"id"})
        if "id" in preset and (not isinstance(preset["id"], str) or not PRESET_ID.fullmatch(preset["id"])):
            raise schema.ValidationError("Invalid preset ID")
        schema.version(preset["version"], "preset version", 1)
        schema.text(preset["name"], "preset name")
        schema.validate_state(preset["state"])
        return preset

    @staticmethod
    def copy_art(assets, source, destination):
        for asset_id, asset in assets.items():
            raw = source(asset["filename"])
            copied_id, copied = destination.save(raw, asset["kind"])
            if copied_id != asset_id or copied["filename"] != asset["filename"]:
                raise schema.ValidationError("Saved artwork does not match its registered ID")

    def save(self, engine, artwork, kind, folder, name, token_id=None):
        directory = self.directory(kind, folder)
        source = engine.snapshot()
        if kind == "token":
            token = deepcopy(require_record(source["tokens"], token_id, "token", "token_id"))
            for field in ("mystaria_statuses","mystaria_toxicity","mystaria_hex","mystaria_psychic"):token.pop(field,None)
            state = schema.new_encounter(source["arena"]["width_squares"], source["arena"]["height_squares"],
                                         feet_per_square=source["arena"]["feet_per_square"],
                                         ruleset=schema.ruleset_for(source).ID if "ruleset" in source else None)
            state["tokens"] = [token]
            portrait = token.get("portrait_asset_id")
            if portrait:
                state["assets"][portrait] = source["assets"][portrait]
            state["combat"]["elapsed_rounds"] = source["combat"].get("elapsed_rounds", 0)
            name = token["name"] if name is None else name
        else:
            state = source
            referenced = {token.get("portrait_asset_id") for token in source["tokens"]}
            referenced.add(source["arena"].get("background_asset_id"))
            if source["arena"].get("side_map"):
                referenced.add(source["arena"]["side_map"]["asset_id"])
            state["assets"] = {asset_id: asset for asset_id, asset in source["assets"].items()
                               if asset_id in referenced}
        schema.text(name, "preset name")
        schema.validate_state(state)
        directory.mkdir(parents=True, exist_ok=True)
        self.copy_art(state["assets"], artwork.load, self.art)
        preset_id = uuid4().hex
        preset = {"version": 1, "name": name, "state": state}
        if kind == "token":
            preset["id"] = preset_id
            self.write_named_token(directory, preset)
        else:
            raw = json.dumps(preset, ensure_ascii=False, allow_nan=False)
            replace_file(directory / (preset_id + ".json"), raw.encode("utf-8"))
        return {"id": preset_id, "name": name, "folder": folder}

    @staticmethod
    def write_named_token(directory, preset):
        raw = json.dumps(preset, ensure_ascii=False, allow_nan=False).encode("utf-8")
        # Exclusive creation prevents a concurrent export from replacing an existing token.
        while True:
            path = preset_filename(directory, preset["name"])
            try:
                handle = path.open("xb")
            except FileExistsError:
                continue
            try:
                with handle:
                    handle.write(raw)
            except OSError:
                path.unlink(missing_ok=True)
                raise
            return path

    def load(self, engine, artwork, kind, folder, preset_id, arguments):
        directory = self.directory(kind, folder)
        if not isinstance(preset_id, str) or not PRESET_ID.fullmatch(preset_id):
            raise schema.ValidationError("Choose a saved preset")
        saved = next((preset["state"] for _, record_id, preset in self.records(kind, directory)
                      if record_id == preset_id), None)
        if saved is None:
            raise schema.ValidationError("Saved preset was not found")
        return self.import_state(engine, artwork, kind, saved, arguments, self.art.load)

    def import_state(self, engine, artwork, kind, saved, arguments, load_art):
        if kind == "encounter":
            schema.fields(arguments, "encounter import", set())
            recovery_id = uuid4().hex[:12]
            path = self.save_path.with_name(f"recovered-{recovery_id}.json")
            self.copy_art(saved["assets"], load_art, Artwork(path.with_name(path.name + ".assets")))
            saved.update(encounter_id=str(uuid4()), revision=0)
            EncounterEngine.create(path, saved)
            return {"url": f"/recovered/{recovery_id}/", "encounter_id": saved["encounter_id"]}

        schema.fields(arguments, "token placement", {"expected_revision"}, {"x", "y", "z_ft"})
        current = engine.snapshot()
        if not schema.same_ruleset(current, saved):
            raise schema.ValidationError("Token preset belongs to a different ruleset; review and recreate it manually")
        expected = arguments["expected_revision"]
        schema.revision(expected, "expected_revision")
        if current["revision"] != expected:
            raise RevisionConflict(expected, current["revision"])
        if len(saved["tokens"]) != 1:
            raise schema.ValidationError("A saved token must contain exactly one token")
        token = saved["tokens"][0]
        for field in ("mystaria_statuses","mystaria_toxicity","mystaria_hex","mystaria_psychic"):token.pop(field,None)
        token["id"] = uuid4().hex
        if any(item.get("player_character") for item in current["tokens"]):
            token.pop("player_character", None)
        old_elapsed = saved["combat"].get("elapsed_rounds", 0)
        elapsed = current["combat"].get("elapsed_rounds", 0)
        conditions = []
        for condition in token.get("conditions", []):
            if isinstance(condition, dict) and "expires_at_round" in condition:
                remaining = condition["expires_at_round"] - old_elapsed
                if remaining <= 0:
                    continue
                condition["expires_at_round"] = elapsed + remaining
            conditions.append(condition)
        if "conditions" in token:
            token["conditions"] = conditions
        token["x"] = arguments.get("x", current["arena"]["width_squares"] / 2)
        token["y"] = arguments.get("y", current["arena"]["height_squares"] / 2)
        token["absolute_z_ft"] = arguments.get("z_ft", token["absolute_z_ft"])
        schema.validate_token(token, "saved token", current["arena"], {**saved["assets"], **current["assets"]})
        additions = {asset_id: asset for asset_id, asset in saved["assets"].items()
                     if asset_id not in current["assets"]}
        self.copy_art(additions, load_art, artwork)
        operations = [{"type": "put_asset", "asset_id": asset_id, "asset": asset}
                      for asset_id, asset in additions.items()]
        updated = engine.submit({"request_id": str(uuid4()), "encounter_id": current["encounter_id"],
                                 "expected_revision": expected,
                                 "operations": [*operations, {"type": "add_token", "token": token}]})
        return {"token_id": token["id"], "name": token["name"], "revision": updated["revision"]}

    def dispatch(self, action, engine, artwork, arguments):
        if action == "list":
            schema.fields(arguments, "preset list", {"kind"}, {"folder"})
            return self.list(arguments["kind"], arguments.get("folder", ""))
        if action == "save":
            schema.fields(arguments, "preset export", {"kind"}, {"folder", "name", "token_id"})
            return self.save(engine, artwork, arguments["kind"], arguments.get("folder", ""),
                             arguments.get("name"), arguments.get("token_id"))
        schema.fields(arguments, "preset import", {"kind", "id"}, {"folder", "expected_revision", "x", "y", "z_ft"})
        return self.load(engine, artwork, arguments["kind"], arguments.get("folder", ""), arguments["id"],
                         {key: value for key, value in arguments.items() if key not in ("kind", "id", "folder")})
