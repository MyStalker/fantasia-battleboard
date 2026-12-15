import json
import os
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier
from unittest.mock import patch

from battleboard.engine import EncounterEngine, RevisionConflict
from battleboard.schema import ValidationError, UnsupportedVersion, new_encounter
from battleboard.storage import SaveConflict, SaveError, SaveFormatError


FIXTURE = Path(__file__).with_name("encounter.json")


def fixture():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def move(token_id="flight", x=9.5, y=5.5, z=25):
    return {
        "type": "move_token",
        "token_id": token_id,
        "position": {"x": x, "y": y, "z_ft": z},
    }


def submit(engine, *operations, revision=0, preview=False):
    return engine.submit({
        "encounter_id": fixture()["encounter_id"],
        "expected_revision": revision,
        "request_id": f"test-{revision}",
        "operations": list(operations),
        "preview_only": preview,
    })


class EngineTests(unittest.TestCase):
    def setUp(self):
        self.engine = EncounterEngine(fixture())

    def test_fixture_distinguishes_ground_balcony_and_flight(self):
        ground, balcony, flight = self.engine.snapshot()["tokens"]
        self.assertEqual([0, 20, 20], [t["absolute_z_ft"] for t in (ground, balcony, flight)])
        self.assertEqual(["ground", "terrain", "air"], [t["support"] for t in (ground, balcony, flight)])
        self.assertEqual((balcony["x"], balcony["y"]), (flight["x"], flight["y"]))

    def test_default_arena_and_defensive_copies(self):
        self.assertEqual(5, new_encounter(20, 14)["arena"]["feet_per_square"])
        state = fixture()
        engine = EncounterEngine(state)
        state["tokens"].clear()
        snapshot = engine.snapshot()
        snapshot["tokens"].clear()
        self.assertEqual(fixture(), engine.snapshot())

    def test_deterministic_preview_and_commit(self):
        proposed = submit(self.engine, move(), preview=True)
        self.assertEqual(fixture(), self.engine.snapshot())
        self.assertEqual([], self.engine.history())
        applied = submit(self.engine, move())
        other = EncounterEngine(fixture())
        self.assertEqual(proposed, applied)
        self.assertEqual(applied, submit(other, move()))
        self.assertEqual(25, applied["tokens"][2]["absolute_z_ft"])
        self.assertEqual(1, applied["revision"])
        self.assertEqual(["move_token"], self.engine.history()[0]["operations"])

    def test_bad_batch_rolls_back_and_preserves_redo(self):
        submit(self.engine, move())
        self.engine.undo(expected_revision=1)
        before = self.engine.snapshot(), self.engine.history()
        with self.assertRaisesRegex(ValidationError, "unknown token"):
            submit(self.engine, move(), move("missing"), revision=2)
        self.assertEqual(before, (self.engine.snapshot(), self.engine.history()))
        self.assertEqual(25, self.engine.redo(expected_revision=2)["tokens"][2]["absolute_z_ft"])

    def test_stale_and_wrong_encounter_rejected(self):
        submit(self.engine, move())
        with self.assertRaises(RevisionConflict):
            submit(self.engine, move())
        with self.assertRaises(RevisionConflict):
            self.engine.undo(expected_revision=0)
        with self.assertRaisesRegex(ValidationError, "encounter_id"):
            self.engine.submit({
                "request_id": "wrong", "encounter_id": new_encounter(1, 1)["encounter_id"],
                "expected_revision": 1, "operations": [move()],
            })

    def test_rejects_bad_commands_coordinates_and_footprints(self):
        for operation in (
            move(x=float("nan")), move(z=float("inf")), move(x=10**400),
            move(x=True), move(x=0.25), move(x=19.75), move(y=-1),
            {"type": "run_shell"}, {**move(), "extra": True},
        ):
            with self.subTest(operation=operation), self.assertRaises(ValidationError):
                submit(self.engine, operation)
        self.assertEqual(fixture(), self.engine.snapshot())
        with self.assertRaises(ValidationError):
            submit(self.engine, *[move()] * 101)

    def test_rejects_duplicate_ids_and_invalid_asset_references(self):
        for mutate in (
            lambda s: s["tokens"].append(s["tokens"][0]),
            lambda s: s["terrain"].append(s["terrain"][0]),
            lambda s: s["tokens"][0].update(portrait_asset_id="map"),
            lambda s: s["arena"].update(background_asset_id="missing"),
            lambda s: s["assets"]["map"].update(filename="..\\arena.png"),
            lambda s: s["assets"]["map"].update(filename="CON.png"),
        ):
            state = fixture()
            mutate(state)
            with self.subTest(state=state), self.assertRaises(ValidationError):
                EncounterEngine(state)

    def test_batch_validates_final_cross_references(self):
        with self.assertRaises(ValidationError):
            submit(self.engine, {"type": "remove_asset", "asset_id": "portrait"})
        result = submit(
            self.engine, {"type": "remove_asset", "asset_id": "portrait"},
            {"type": "set_token_properties", "token_id": "ground",
             "properties": {"portrait_asset_id": None}},
        )
        self.assertNotIn("portrait", result["assets"])
        self.assertIsNone(result["tokens"][0]["portrait_asset_id"])

    def test_background_and_scale_edits_preserve_world_positions(self):
        before = self.engine.snapshot()["tokens"]
        result = submit(self.engine, {
            "type": "set_arena", "changes": {"background_asset_id": None, "feet_per_square": 10},
        })
        self.assertEqual(before, result["tokens"])

    def test_edit_can_move_below_arena_datum_and_update_support(self):
        command = move(z=-15.5)
        command["position"]["support"] = "terrain"
        token = submit(self.engine, command)["tokens"][2]
        self.assertEqual((-15.5, "terrain"), (token["absolute_z_ft"], token["support"]))

    def test_structural_edits_and_stable_ids(self):
        token = {**fixture()["tokens"][0], "id": "new"}
        terrain = {**fixture()["terrain"][0], "id": "new-platform"}
        asset = {"kind": "portrait", "filename": "new.png"}
        result = submit(
            self.engine, {"type": "add_token", "token": token}, move("new"),
            {"type": "put_terrain", "terrain": terrain},
            {"type": "put_asset", "asset_id": "new-image", "asset": asset},
        )
        self.assertEqual("new", result["tokens"][-1]["id"])
        self.assertEqual(25, result["tokens"][-1]["absolute_z_ft"])
        self.assertIn(terrain, result["terrain"])
        self.assertEqual(asset, result["assets"]["new-image"])
        with self.assertRaises(ValidationError):
            submit(self.engine, {"type": "add_token", "token": token}, revision=1)
        with self.assertRaises(ValidationError):
            submit(self.engine, {"type": "set_token_properties", "token_id": "new",
                                 "properties": {"id": "different"}}, revision=1)
        removed = submit(
            self.engine, {"type": "remove_token", "token_id": "new"},
            {"type": "remove_terrain", "terrain_id": "new-platform"},
            {"type": "remove_asset", "asset_id": "new-image"}, revision=1,
        )
        self.assertEqual(fixture()["tokens"], removed["tokens"])
        self.assertEqual(fixture()["terrain"], removed["terrain"])

    def test_game_state_requires_explicit_confirmation(self):
        command = {
            "type": "set_token_properties", "token_id": "ground",
            "properties": {"hp": {"current": -1, "max": 10}},
        }
        with self.assertRaisesRegex(ValidationError, "dm_confirmed"):
            submit(self.engine, command)
        self.assertEqual(-1, submit(self.engine, {**command, "dm_confirmed": True})["tokens"][0]["hp"]["current"])

    def test_undo_redo_and_new_branch_keep_revisions_monotonic(self):
        first = submit(self.engine, move())
        self.assertEqual(fixture()["tokens"], self.engine.undo(expected_revision=1)["tokens"])
        self.assertEqual(first["tokens"], self.engine.redo(expected_revision=2)["tokens"])
        self.engine.undo(expected_revision=3)
        submit(self.engine, move(x=10.5), revision=4)
        with self.assertRaisesRegex(ValidationError, "redo"):
            self.engine.redo(expected_revision=5)
        self.assertEqual(list(range(1, 6)), [entry["revision"] for entry in self.engine.history()])

    def test_parallel_commands_accept_only_one_writer(self):
        start = Barrier(2)

        def write(x):
            start.wait()
            try:
                submit(self.engine, move(x=x))
                return True
            except RevisionConflict:
                return False

        with ThreadPoolExecutor(2) as pool:
            self.assertEqual([False, True], sorted(pool.map(write, [9.5, 10.5])))
        self.assertEqual(1, self.engine.snapshot()["revision"])


class PersistenceTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / "encounter.json"
        self.engine = EncounterEngine.create(self.path, fixture())

    def test_save_reload_preserves_state_history_and_redo(self):
        submit(self.engine, move())
        self.engine.undo(expected_revision=1)
        reopened = EncounterEngine.open(self.path)
        self.assertEqual(self.engine.snapshot(), reopened.snapshot())
        self.assertEqual(self.engine.history(), reopened.history())
        self.assertEqual(25, reopened.redo(expected_revision=2)["tokens"][2]["absolute_z_ft"])
        self.assertEqual(reopened.snapshot(), EncounterEngine.open(self.path).snapshot())

    def test_stale_durable_engine_cannot_overwrite_newer_save(self):
        stale = EncounterEngine.open(self.path)
        applied = submit(self.engine, move())
        with self.assertRaises(SaveConflict):
            submit(stale, move(x=10.5))
        self.assertEqual(0, stale.snapshot()["revision"])
        self.assertEqual(applied, EncounterEngine.open(self.path).snapshot())

    def test_interrupted_replace_leaves_primary_and_engine_unchanged(self):
        real_replace = os.replace

        def interrupted(source, target):
            if target == self.path:
                raise OSError("simulated primary replacement failure")
            return real_replace(source, target)

        before = self.path.read_bytes()
        with patch("battleboard.storage.os.replace", side_effect=interrupted):
            with self.assertRaises(SaveError):
                submit(self.engine, move())
        self.assertEqual(before, self.path.read_bytes())
        self.assertEqual(fixture(), self.engine.snapshot())
        self.assertEqual([], list(self.path.parent.glob("*.tmp")))
        self.assertEqual(1, submit(self.engine, move())["revision"])

    def test_process_exit_during_commit_leaves_previous_save_readable(self):
        script = '''
import os
import sys
from pathlib import Path
from unittest.mock import patch
from battleboard.engine import EncounterEngine

path = Path(sys.argv[1]).resolve()
engine = EncounterEngine.open(path)
original_replace = os.replace

def terminate_before_replace(source, target):
    if target == path:
        os._exit(83)
    original_replace(source, target)

with patch("battleboard.storage.os.replace", side_effect=terminate_before_replace):
    engine.submit({
        "request_id": "interrupted", "encounter_id": engine.snapshot()["encounter_id"],
        "expected_revision": 0,
        "operations": [{"type": "move_token", "token_id": "flight",
                        "position": {"x": 9.5, "y": 5.5, "z_ft": 25}}],
    })
'''
        result = subprocess.run([sys.executable, "-c", script, str(self.path)],
                                cwd=FIXTURE.parent.parent, capture_output=True, timeout=15)
        self.assertEqual(83, result.returncode, result.stderr.decode(errors="replace"))
        self.assertTrue(list(self.path.parent.glob("*.tmp")))
        reopened = EncounterEngine.open(self.path)
        self.assertEqual(fixture(), reopened.snapshot())
        self.assertEqual(1, submit(reopened, move())["revision"])

    def test_corrupt_primary_recovers_backup_and_skips_lost_revision(self):
        submit(self.engine, move())
        self.path.write_text("{", encoding="utf-8")
        with self.assertRaises(SaveFormatError):
            EncounterEngine.open(self.path)
        recovered = EncounterEngine.recover(self.path)
        self.assertEqual(fixture()["tokens"], recovered.snapshot()["tokens"])
        self.assertEqual(2, recovered.snapshot()["revision"])
        self.assertEqual("recover", recovered.history()[-1]["type"])
        self.assertEqual(recovered.snapshot(), EncounterEngine.open(self.path).snapshot())
        with self.assertRaises(RevisionConflict):
            submit(recovered, move(), revision=1)

    def test_missing_primary_recovers_backup(self):
        submit(self.engine, move())
        self.path.unlink()
        self.assertEqual(2, EncounterEngine.recover(self.path).snapshot()["revision"])

    def test_repeat_recovery_never_reuses_a_revision(self):
        submit(self.engine, move())
        self.path.write_bytes(b"corrupt")
        self.assertEqual(2, EncounterEngine.recover(self.path).snapshot()["revision"])
        self.path.write_bytes(b"corrupt again")
        self.assertEqual(4, EncounterEngine.recover(self.path).snapshot()["revision"])

    def test_invalid_schema_version_or_duplicate_keys_are_explicit_errors(self):
        state = fixture()
        state["schema_version"] = 2
        with self.assertRaises(UnsupportedVersion):
            EncounterEngine(state)
        raw = self.path.read_text(encoding="utf-8")
        # Duplicate the top-level key regardless of the writer's whitespace.
        self.assertTrue(raw.startswith("{"))
        duplicate = '{"save_version":1,' + raw[1:]
        self.assertEqual(2, duplicate.count('"save_version"'))
        self.path.write_text(duplicate, encoding="utf-8")
        with self.assertRaises(SaveFormatError):
            EncounterEngine.open(self.path)

    def test_newer_save_is_never_recovered_over(self):
        submit(self.engine, move())
        doc = json.loads(self.path.read_bytes())
        doc["save_version"] = 2
        self.path.write_text(json.dumps(doc), encoding="utf-8")
        before = self.path.read_bytes()
        with self.assertRaises(UnsupportedVersion):
            EncounterEngine.recover(self.path)
        self.assertEqual(before, self.path.read_bytes())

    def test_healthy_primary_and_unreadable_backup_are_not_overwritten(self):
        submit(self.engine, move())
        with self.assertRaises(SaveConflict):
            EncounterEngine.recover(self.path)
        self.path.with_name(self.path.name + ".bak").write_bytes(b"{")
        self.path.write_bytes(b"invalid")
        with self.assertRaises(SaveFormatError):
            EncounterEngine.recover(self.path)
        self.assertEqual(b"invalid", self.path.read_bytes())

    def test_create_refuses_to_overwrite_existing_encounter(self):
        with self.assertRaises(SaveConflict):
            EncounterEngine.create(self.path, fixture())
