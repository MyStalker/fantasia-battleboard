"""Ruleset identity, legacy compatibility and fail-closed Mystaria boundaries."""
import json
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path
from uuid import uuid4

from battleboard import schema, dm_commands
from battleboard.bundle import read_bundle, write_bundle
from battleboard.editor import demo_encounter
from battleboard.engine import EncounterEngine
from battleboard.images import Artwork
from battleboard.migration import prepare_pf1e_v2_copy
from battleboard.move_bridge import MoveBridge
from battleboard.png_backup import tactical_backup
from battleboard.presets import Presets
from battleboard.storage import validate_session


def new(ruleset):
    return schema.new_encounter(18, 13, ruleset=ruleset)


def token(id="hero", **fields):
    return {"id": id, "name": id, "x": 2.5, "y": 2.5, "absolute_z_ft": 0,
            "footprint": {"w": 1, "h": 1}, **fields}


def command(engine, *ops, preview=False):
    state = engine.snapshot()
    return engine.submit({"request_id": str(uuid4()), "encounter_id": state["encounter_id"],
                          "expected_revision": state["revision"], "operations": list(ops),
                          **({"preview_only": True} if preview else {})})


class RulesetFoundationTests(unittest.TestCase):
    def test_exact_identity_and_unknown_versions(self):
        legacy = schema.new_encounter(18, 13)
        self.assertEqual(1, legacy["schema_version"])
        self.assertNotIn("ruleset", legacy)
        self.assertEqual("pf1e", schema.ruleset_for(legacy).ID)
        for name in ("pf1e", "mystaria"):
            with self.subTest(name=name):
                state = new(name)
                self.assertEqual(2, state["schema_version"])
                self.assertEqual(name, state["ruleset"]["id"])
                self.assertEqual(name, schema.ruleset_for(state).ID)
                for tag in ({"id": name, "version": "future"}, {"id": "unknown", "version": "1"}):
                    with self.assertRaises(schema.UnsupportedVersion):
                        EncounterEngine({**state, "ruleset": tag})
                del state["ruleset"]
                with self.assertRaises(schema.UnsupportedVersion):
                    EncounterEngine(state)
        with self.assertRaises(schema.ValidationError):
            EncounterEngine({**legacy, "ruleset": new("mystaria")["ruleset"]})

    def test_pf_path_has_identical_cost_and_state(self):
        a = demo_encounter()
        b = {**deepcopy(a), "schema_version": 2, "ruleset": new("pf1e")["ruleset"]}
        first, second = EncounterEngine(a), EncounterEngine(b)
        move = {"type": "move_token", "token_id": "scout", "position": {"x": 7.5, "y": 8.5, "z_ft": 0}}
        old = command(first, move)
        tagged = command(second, move)
        self.assertEqual(15, old["movement"][0]["movement_ft"])
        self.assertEqual(old["movement"], tagged["movement"])
        tagged.pop("ruleset")
        tagged["schema_version"] = 1
        self.assertEqual(old, tagged)
        self.assertEqual(MoveBridge(first).measure_range("scout", "sentinel"),
                         MoveBridge(second).measure_range("scout", "sentinel"))

    def test_mystaria_manual_movement_and_operations_never_use_pf(self):
        engine = EncounterEngine(new("mystaria"))
        manual = token(hp={"current": 100, "max": 115})
        command(engine, {"type": "add_token", "token": manual}, {"type": "add_token", "token": token("enemy")})
        state = command(engine, {"type": "move_token", "token_id": "hero",
                                 "position": {"x": 4.5, "y": 5.5, "z_ft": 7}})
        self.assertNotIn("movement", state)
        self.assertEqual(7, state["tokens"][0]["absolute_z_ft"])
        before = engine.snapshot()
        for operation in [
            {"type": "set_token_properties", "token_id": "hero", "properties": {"ac": 18}, "dm_confirmed": True},
            {"type": "set_token_properties", "token_id": "hero", "properties": {"reach_ft": 5}, "dm_confirmed": True},
            {"type": "set_token_properties", "token_id": "hero", "properties": {"ruleset": "pf1e"}, "dm_confirmed": True},
            {"type": "adjust_hp", "token_id": "hero", "delta": -10, "dm_confirmed": True},
            {"type": "put_effect", "effect": {"id": "burst", "x": 3, "y": 3, "radius_ft": 10}},
            {"type": "set_token_properties", "token_id": "hero",
             "properties": {"conditions": [{"name": "Burning", "expires_at_round": 3}]}, "dm_confirmed": True},
        ]:
            with self.subTest(op=operation), self.assertRaises(schema.ValidationError):
                command(engine, operation)
            self.assertEqual(before, engine.snapshot())
        distance = MoveBridge(engine).measure_range("hero", "enemy")
        self.assertEqual("geometric_only", distance["measurement"])
        self.assertNotIn("projectile_ft", distance)
        self.assertIsNone(distance["legal_reach"])
        with self.assertRaises(schema.ValidationError):
            engine.preview_effect({"token_id": "hero", "radius_ft": 5})
        with tempfile.TemporaryDirectory() as temp:
            with self.assertRaises(schema.ValidationError):
                dm_commands.submit(engine, Path(temp) / "board.json", before["encounter_id"],
                                   {"request_id": str(uuid4()), "expected_revision": before["revision"],
                                    "actor_token_id": "hero", "operations": [], "advance": True,
                                    "dm_confirmed": True}, turn=True)
        self.assertEqual(before, engine.snapshot())
        self.assertEqual("mystaria", MoveBridge(engine).read()["ruleset"]["id"])
        self.assertNotIn("ac", MoveBridge(engine).read()["tokens"][0])
        result = command(engine, {"type": "set_token_properties", "token_id": "hero",
                                   "properties": {"hp": {"current": 80, "max": 115},
                                                  "conditions": ["Burning"], "initiative": 14},
                                   "dm_confirmed": True})
        self.assertEqual(80, result["tokens"][0]["hp"]["current"])

    def test_tag_round_trips_save_undo_recap_bundle_recovery_and_presets(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "encounter.json"
            engine = EncounterEngine.create(path, new("mystaria"))
            command(engine, {"type": "add_token", "token": token(initiative=10)})
            command(engine, {"type": "set_combat", "combat": {"round": 1, "turn_token_id": "hero"},
                             "dm_confirmed": True})
            command(engine, {"type": "set_combat", "combat": {"round": 2, "turn_token_id": "hero"},
                             "dm_confirmed": True})
            before = engine.snapshot()
            engine = EncounterEngine.open(path)
            state = engine.undo(expected_revision=before["revision"])
            self.assertEqual(before["ruleset"], state["ruleset"])
            state = engine.redo(expected_revision=state["revision"])
            self.assertEqual(before["ruleset"], state["ruleset"])
            self.assertEqual(before["ruleset"], tactical_backup(state)["state"]["ruleset"])
            bundled, _ = read_bundle(write_bundle(state, lambda _: None))
            self.assertEqual(state, bundled)
            artwork = Artwork(path.with_name(path.name + ".assets"))
            presets = Presets(path)
            info = presets.save(engine, artwork, "token", "", "Mystaria hero", "hero")
            self.assertEqual("Mystaria hero", info["name"])
            fresh = EncounterEngine(new("pf1e"))
            with self.assertRaises(schema.ValidationError):
                presets.load(fresh, artwork, "token", "", info["id"], {"expected_revision": 0})
            same = EncounterEngine(new("mystaria"))
            presets.load(same, artwork, "token", "", info["id"], {"expected_revision": 0})
            self.assertEqual("hero", same.snapshot()["tokens"][0]["name"])
            snapshot = json.loads(path.read_text())
            snapshot["undo"][-1]["ruleset"] = new("pf1e")["ruleset"]
            with self.assertRaises(schema.ValidationError):
                validate_session(snapshot)

    def test_metadata_migration_preparation_preserves_every_prior_record(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "legacy.json"
            engine = EncounterEngine.create(path, demo_encounter())
            command(engine, {"type": "set_combat", "combat": {"round": 1, "turn_token_id": "scout"}, "dm_confirmed": True})
            command(engine, {"type": "set_combat", "combat": {"round": 2, "turn_token_id": "scout"}, "dm_confirmed": True})
            command(engine, {"type": "move_token", "token_id": "scout", "position": {"x": 6.5, "y": 7.5, "z_ft": 0}})
            engine.undo(expected_revision=3)
            original_bytes = path.read_bytes()
            # Disposable backup retained before preparing; no actual user file ever migrated.
            backup = path.with_name("verified-original.json")
            backup.write_bytes(original_bytes)
            original = json.loads(backup.read_bytes())
            candidate = prepare_pf1e_v2_copy(original)
            self.assertEqual(original_bytes, path.read_bytes())
            snapshots = [candidate["state"], *candidate["undo"], *candidate["redo"],
                         *(record["state"] for record in candidate.get("recap", []) if "state" in record)]
            self.assertTrue(candidate["undo"] and candidate["redo"] and candidate["recap"])
            for state in snapshots:
                self.assertEqual("pf1e", state.pop("ruleset")["id"])
                state["schema_version"] = 1
            self.assertEqual(original, candidate)
