"""Durable synthetic load and backwards-compatible save encoding."""
import json
from pathlib import Path
import tempfile
import unittest

from battleboard import schema
from battleboard.engine import EncounterEngine
from battleboard.performance_smoke import run
from battleboard.storage import SaveConflict, read_session


class PerformanceSmokeTests(unittest.TestCase):
    def test_disposable_attacks_preview_commit_recovery(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "synthetic.json"
            result = run(path, tokens=12, terrain=24, turns=12, attacks=True)
            self.assertTrue(result["verified"])
            self.assertEqual(12, result["turns"])
            self.assertGreater(result["final_bytes"], result["initial_bytes"])
            # The workload cannot accidentally overwrite an existing encounter.
            original = path.read_bytes()
            with self.assertRaises(SaveConflict):
                run(path, turns=4)
            self.assertEqual(original, path.read_bytes())

    def test_pretty_legacy_save_round_trips_and_exact_backup_is_retained(self):
        for ruleset in ("pf1e", "mystaria"):
            with self.subTest(ruleset=ruleset), tempfile.TemporaryDirectory() as root:
                path = Path(root) / "encounter.json"
                state = schema.new_encounter(10, 10, ruleset=ruleset)
                EncounterEngine.create(path, state)
                legacy_session, _ = read_session(path)
                raw = (json.dumps(legacy_session, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode()
                path.write_bytes(raw)
                engine = EncounterEngine.open(path)
                result = engine.submit({"encounter_id": state["encounter_id"], "expected_revision": 0,
                                        "request_id": "synthetic-create", "operations": [
                    {"type": "add_token", "token": {"id": "a", "name": "Ünicode", "x": 2.5, "y": 2.5,
                     "absolute_z_ft": 0, "footprint": {"w": 1, "h": 1}}}]})
                saved, compact = read_session(path)
                self.assertEqual(result, saved["state"])
                self.assertEqual(result, EncounterEngine.open(path).snapshot())
                self.assertEqual(raw, path.with_name(path.name + ".bak").read_bytes())
                self.assertLess(len(compact), len(json.dumps(saved, ensure_ascii=False, indent=2).encode()))
                self.assertEqual(1, compact.count(b"\n"))
                self.assertIn("Ünicode".encode(), compact)
                # Even an external change at the same revision remains a conflict.
                saved["state"]["tokens"][0]["name"] = "Different external data"
                path.write_text(json.dumps(saved, indent=2), encoding="utf-8")
                with self.assertRaises(SaveConflict):
                    engine.undo(expected_revision=1)
                self.assertEqual(result, engine.snapshot())
