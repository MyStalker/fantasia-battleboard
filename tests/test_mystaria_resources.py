"""Synthetic Stage 3 resource tests; no live saves or campaign data."""
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path
from uuid import uuid4

from battleboard import dm_commands, schema
from battleboard.bridge_edits import token_view
from battleboard.bundle import read_bundle, write_bundle
from battleboard.engine import EncounterEngine, RevisionConflict
from battleboard.player_view import player_view
from battleboard.png_backup import tactical_backup
from battleboard.rulesets.resources import blank_resources, threshold


def request(engine, *operations):
    s = engine.snapshot()
    return {"encounter_id": s["encounter_id"], "expected_revision": s["revision"],
            "request_id": str(uuid4()), "operations": list(operations)}


def op(kind, **kwargs):
    return {"type": kind, "token_id": "test-hero", "dm_confirmed": True, **kwargs}


def submit(e, *ops):
    return e.submit(request(e, *ops))


def sample():
    r = blank_resources()
    r.update(qualifying_hero=True, knockout_count=1, unconscious=False)
    r["shimmer"].update(current=310, max=310, state="dormant", visibility="player")
    r["personal_mana"].update(current=7, max=12)
    r["reserves"] = [{"id": "staff", "label": "Test staff", "kind": "implement",
                      "current": 4, "max": 9, "visibility": "player", "show_bar": True}]
    return r


def setup(e, resources=None):
    return submit(e, op("set_mystaria_resources", resources=resources if resources is not None else sample(),
                        hp={"current": 150, "max": 310}, reason="Synthetic values"))


def adjust(pool, delta):
    return op("adjust_mystaria_resource", resource_id=pool, delta=delta, reason="DM reviewed adjustment")


def emergency(damage):
    return op("record_shimmer_break", post_mitigation_damage=damage, reason="Reviewed ordinary hit")


class ResourceTests(unittest.TestCase):
    def engine(self, path=None, ruleset="mystaria"):
        state = schema.new_encounter(20, 20, ruleset=ruleset)
        e = EncounterEngine.create(path, state) if path else EncounterEngine(state)
        submit(e, {"type": "add_token", "token": {
            "id": "test-hero", "name": "Synthetic Hero", "x": 2.5, "y": 2.5, "absolute_z_ft": 0,
            "footprint": {"w": 1, "h": 1}, "visibility": {"token": "player", "hp": "player"}}})
        return e

    def test_unknowns_and_effective_stats(self):
        e = self.engine()
        s = setup(e, blank_resources())
        self.assertIsNone(s["tokens"][0]["mystaria_resources"]["personal_mana"]["current"])
        with self.assertRaises(schema.ValidationError):
            submit(e, adjust("personal_mana", -1))
        s = submit(e, op("set_mystaria_stats", statistics={"str": None, "int": 0, "physical_attack": -2,
                                                          "channel_limit": 12, "abilities": "Private ability"}))
        self.assertEqual(s["tokens"][0]["mystaria_stats"]["int"], 0)
        self.assertIsNone(s["tokens"][0]["mystaria_stats"]["str"])
        self.assertNotIn("ac", s["tokens"][0])
        with self.assertRaises(schema.ValidationError):
            submit(e, op("set_mystaria_stats", statistics={"ac": 12}))
        with self.assertRaises(schema.ValidationError):
            submit(e, op("set_token_properties", properties={"mystaria_stats": {}}))

    def test_independent_reserves_and_no_silent_overflow(self):
        e = self.engine()
        setup(e)
        s = submit(e, adjust("personal_mana", -3), adjust("staff", 2), adjust("health", -10))
        t = s["tokens"][0]
        self.assertEqual(t["hp"]["current"], 140)
        self.assertEqual(t["mystaria_resources"]["personal_mana"]["current"], 4)
        self.assertEqual(t["mystaria_resources"]["reserves"][0]["current"], 6)
        self.assertEqual(t["mystaria_resources"]["shimmer"]["current"], 310)
        self.assertEqual(len(s["mystaria_resource_log"]), 4)
        for bad in (adjust("staff", 4), adjust("health", -141), adjust("absent", 1), adjust("shimmer", -.5)):
            with self.assertRaises(schema.ValidationError):
                submit(e, adjust("personal_mana", 1), bad)
            self.assertEqual(e.snapshot(), s)
        s = submit(e, adjust("health", -140))
        self.assertEqual(s["tokens"][0]["hp"]["current"], 0)
        self.assertEqual(s["tokens"][0]["mystaria_resources"]["shimmer"]["state"], "dormant")
        self.assertFalse(s["tokens"][0]["mystaria_resources"]["unconscious"])

    def test_guard_constraints_and_break_threshold(self):
        e = self.engine()
        initial = setup(e)
        self.assertEqual(threshold(initial["tokens"][0]), 317)
        with self.assertRaises(schema.ValidationError):
            submit(e, emergency(316))
        self.assertEqual(initial, e.snapshot())
        s = submit(e, emergency(317))
        t = s["tokens"][0]
        self.assertEqual(t["hp"]["current"], 150)
        r = t["mystaria_resources"]
        self.assertEqual((r["shimmer"]["current"], r["shimmer"]["state"], r["break_hours_remaining"]), (0, "broken", 24))
        self.assertEqual(r["knockout_count"], 1)
        self.assertFalse(r["unconscious"])
        self.assertEqual(s["mystaria_resource_log"][-1]["emergency_break"], {
            "threshold": 317, "post_mitigation_damage": 317, "negated_damage": 317})
        with self.assertRaises(schema.ValidationError):
            submit(e, emergency(318))
        with self.assertRaises(schema.ValidationError):
            submit(e, adjust("shimmer", 1))
        for state in ("active", None):
            r = sample()
            r["shimmer"]["state"] = state
            setup(e, r)
            with self.assertRaises(schema.ValidationError):
                submit(e, emergency(500))
        for change in ("capacity", "nonhero", "duplicate", "broken"):
            r = sample()
            if change == "capacity": r["shimmer"]["max"] = 400
            elif change == "nonhero": r["qualifying_hero"] = False
            elif change == "duplicate": r["reserves"].append(deepcopy(r["reserves"][0]))
            else: r["shimmer"]["state"] = "broken"
            before = e.snapshot()
            with self.assertRaises(schema.ValidationError):
                setup(e, r)
            self.assertEqual(before, e.snapshot())

    def test_visual_visibility_is_per_pool_and_stats_stay_private(self):
        e = self.engine()
        setup(e)
        s = submit(e, op("set_mystaria_stats", statistics={"physical_attack": 14, "abilities": "Private ability"}))
        public = player_view(s, lambda _: None)["tokens"][0]
        self.assertNotIn("mystaria_stats", public)
        r = public["mystaria_resources"]
        self.assertIn("shimmer", r)
        self.assertNotIn("state", r["shimmer"])
        self.assertNotIn("personal_mana", r)
        self.assertNotIn("knockout_count", r)
        self.assertEqual(r["reserves"][0]["label"], "Test staff")
        self.assertEqual(token_view(s, s["tokens"][0])["mystaria_stats"]["physical_attack"], 14)
        recovery = tactical_backup(s)["state"]
        schema.validate_state(recovery)
        self.assertEqual(recovery["tokens"][0]["mystaria_resources"], s["tokens"][0]["mystaria_resources"])
        self.assertNotIn("abilities", recovery["tokens"][0]["mystaria_stats"])
        self.assertNotIn("mystaria_resource_log", recovery)

    def test_remote_preview_retry_save_undo_and_encounter_isolation(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "sample.json"
            e = self.engine(path)
            s = setup(e)
            args = {"request_id": str(uuid4()), "expected_revision": s["revision"],
                    "operations": [adjust("staff", -1), adjust("personal_mana", -1)]}
            preview = dm_commands.submit(e, path, s["encounter_id"], {**args, "preview_only": True})
            self.assertEqual(2, len(preview["changes"]["resource_events"]))
            self.assertEqual(s, e.snapshot())
            with self.assertRaises(schema.ValidationError):
                dm_commands.submit(e, path, s["encounter_id"], {**args, "dm_confirmed": True})
            apply = {**args, "dm_confirmed": True, "preview_digest": preview["preview_digest"]}
            receipt = dm_commands.submit(e, path, s["encounter_id"], apply)
            after = e.snapshot()
            restored = EncounterEngine.open(path)
            self.assertEqual(after, restored.snapshot())
            self.assertEqual(receipt["applied_revision"], dm_commands.submit(restored, path, s["encounter_id"], apply)["applied_revision"])
            with self.assertRaises(RevisionConflict):
                dm_commands.submit(restored, path, s["encounter_id"], {**args, "request_id": str(uuid4()), "preview_only": True})
            with self.assertRaises(schema.ValidationError):
                dm_commands.submit(restored, path, str(uuid4()), apply)
            portable, _ = read_bundle(write_bundle(after, lambda _: None))
            self.assertEqual(portable, after)
            undo = restored.undo(expected_revision=after["revision"])
            self.assertEqual(undo["tokens"], s["tokens"])
            self.assertEqual(undo["mystaria_resource_log"], s["mystaria_resource_log"])
            redo = restored.redo(expected_revision=undo["revision"])
            self.assertEqual(redo["tokens"], after["tokens"])

    def test_pf_gate_and_manual_confirmation(self):
        e = self.engine(ruleset="pf1e")
        before = e.snapshot()
        for bad in (adjust("health", -1), emergency(500), op("set_mystaria_stats", statistics={"str": 20})):
            with self.assertRaises(schema.ValidationError):
                submit(e, bad)
        with self.assertRaises(schema.ValidationError):
            setup(e)
        self.assertEqual(before, e.snapshot())
        e = self.engine()
        setup(e)
        with self.assertRaises(schema.ValidationError):
            submit(e, {**adjust("staff", -1), "dm_confirmed": False})
