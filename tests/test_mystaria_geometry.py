"""Synthetic water/terrain and geometric distance cases, not gameplay rulings."""
import tempfile
import unittest
from pathlib import Path
from uuid import uuid4

from battleboard import schema
from battleboard.engine import EncounterEngine
from battleboard.geometry import measure_body_geometry
from battleboard.move_bridge import MoveBridge
from battleboard.png_backup import tactical_backup


def token(name, z, support, **extras):
    return {"id": name, "name": name, "x": 3.5, "y": 3.5, "footprint": {"w": 1, "h": 1},
            "absolute_z_ft": z, "height_ft": 5, "support": support, **extras}


def submit(engine, *operations):
    state = engine.snapshot()
    return engine.submit({"request_id": str(uuid4()), "encounter_id": state["encounter_id"],
                          "expected_revision": state["revision"], "operations": list(operations)})


def terrain(name, z, category, **props):
    return {"id": name, "x": 1, "y": 1, "width": 5, "height": 5, "elevation_ft": z,
            "terrain_properties": {"category": category, **props}}


class MystariaGeometryTests(unittest.TestCase):
    def test_same_xy_different_layers_and_unknown_heights(self):
        arena = {"feet_per_square": 5}
        swimmer = token("diver", -10, "submerged")
        platform = token("platform", 10, "terrain")
        flyer = token("flyer", 20, "air")
        self.assertEqual(15, measure_body_geometry(swimmer, platform, arena)["body_gap_ft"])
        self.assertEqual(5, measure_body_geometry(platform, flyer, arena)["body_gap_ft"])
        self.assertFalse(measure_body_geometry(swimmer, flyer, arena)["body_overlap"])
        self.assertTrue(measure_body_geometry(swimmer, {**swimmer, "absolute_z_ft": -9}, arena)["body_overlap"])
        unknown = {**flyer, "height_ft": None}
        result = measure_body_geometry(unknown, swimmer, arena)
        self.assertEqual(30, result["base_center_3d_ft"])
        self.assertEqual(-30, result["elevation_difference_ft"])
        self.assertIsNone(result["body_gap_ft"])
        self.assertIsNone(result["body_overlap"])
        self.assertIsNone(result["legal_reach"])
        self.assertIsNone(result["movement_cost_ft"])
        # Arbitrary diagonal position remains geometry, not a rule commitment.
        other = {**platform, "x": 6.5, "y": 7.5}
        self.assertEqual(25, measure_body_geometry(platform, other, arena)["horizontal_center_ft"])

    def test_water_volume_and_editor_properties_persist_without_auto_mechanics(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "mystaria.json"
            engine = EncounterEngine.create(path, schema.new_encounter(18, 13, ruleset="mystaria"))
            water = terrain("lake", 0, "deep_water", water_depth_ft=15, traversable=True,
                            movement_cost_multiplier=2, blocks_sight=False, blocks_effect=None,
                            required_modes=["swim"], cover="DM supplied", hazard="DM supplied")
            floor = terrain("platform", 10, "platform", blocks_effect=True)
            state = submit(engine, {"type": "put_terrain", "terrain": water}, {"type": "put_terrain", "terrain": floor},
                           {"type": "add_token", "token": token("diver", -10, "submerged")},
                           {"type": "add_token", "token": token("walker", 10, "terrain")},
                           {"type": "add_token", "token": token("flyer", 20, "air")})
            self.assertEqual([water, floor], state["terrain"])
            self.assertEqual(state, EncounterEngine.open(path).snapshot())
            self.assertEqual(15, MoveBridge(engine).measure_range("diver", "walker")["body_gap_ft"])
            self.assertEqual(water, tactical_backup(state)["state"]["terrain"][0])
            changed = submit(engine, {"type": "move_token", "token_id": "diver",
                                      "position": {"x": 4.5, "y": 3.5, "z_ft": -5, "support": "swimming"}})
            self.assertNotIn("movement", changed)
            restored = engine.undo(expected_revision=changed["revision"])
            self.assertEqual("submerged", restored["tokens"][0]["support"])
            self.assertEqual(water, restored["terrain"][0])

    def test_properties_reject_invalid_and_do_not_leak_into_pf_schema(self):
        mystaria = EncounterEngine(schema.new_encounter(18, 13, ruleset="mystaria"))
        pf = EncounterEngine(schema.new_encounter(18, 13, ruleset="pf1e"))
        mystery = terrain("water", 0, "shallow_water", water_depth_ft=None)
        submit(mystaria, {"type": "put_terrain", "terrain": mystery})
        original = mystaria.snapshot()
        for invalid in [terrain("x", 0, "waterish"), terrain("x", 0, "sand", water_depth_ft=5),
                        terrain("x", 0, "deep_water", water_depth_ft=-1),
                        terrain("x", 0, "ice", traversable=1),
                        terrain("x", 0, "mud", movement_cost_multiplier=0),
                        terrain("x", 0, "deep_water", required_modes=["guess"]),
                        terrain("x", -99999, "deep_water", water_depth_ft=2)]:
            with self.subTest(data=invalid), self.assertRaises(schema.ValidationError):
                submit(mystaria, {"type": "put_terrain", "terrain": invalid})
            self.assertEqual(original, mystaria.snapshot())
        with self.assertRaises(schema.ValidationError):
            submit(pf, {"type": "put_terrain", "terrain": mystery})
        with self.assertRaises(schema.ValidationError):
            submit(pf, {"type": "add_token", "token": token("diver", -10, "submerged")})
