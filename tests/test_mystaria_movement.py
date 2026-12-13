"""Approved movement math, DM rulings and revision-safe movement ledger."""
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path
from uuid import uuid4

from battleboard import schema, dm_commands
from battleboard.bundle import read_bundle, write_bundle
from battleboard.engine import EncounterEngine, RevisionConflict
from battleboard.move_bridge import MoveBridge
from battleboard.png_backup import tactical_backup
from battleboard.rulesets.movement import current_turn, ordinary_allowance, summary


def tok(name, x=2.5, y=2.5):
    return {"id": name, "name": name, "x": x, "y": y, "absolute_z_ft": 0,
            "height_ft": 5, "footprint": {"w": 1, "h": 1}, "support": "ground", "initiative": 10}


def op(kind, **kwargs):
    return {"type": kind, "dm_confirmed": True, **kwargs}


def envelope(engine, *ops, request_id=None, preview=False):
    state = engine.snapshot()
    return {"request_id": request_id or str(uuid4()), "encounter_id": state["encounter_id"],
            "expected_revision": state["revision"], "operations": list(ops),
            **({"preview_only": True} if preview else {})}


def submit(engine, *ops, preview=False):
    return engine.submit(envelope(engine, *ops, preview=preview))


def turn(engine, round_number=1, actor="hero"):
    return submit(engine, op("set_combat", combat={"round": round_number, "turn_token_id": actor}))


def configure(engine, distance_method="manual", action=0):
    return submit(engine, op("set_movement_policy", policy={
        "distance_method": distance_method, "ordinary_action_cost": action, "ruling": "Synthetic DM encounter ruling"}))


def begin(engine, commitment="ordinary", proficiency=0, override=None, other=0):
    return submit(engine, op("begin_movement_turn", token_id="hero", commitment=commitment,
                              base={"effective_proficiency": proficiency, "override_ft": override,
                                    "ruling": "DM-authorized test override" if override is not None else None},
                              other_actions=other))


def move(x, y=2.5, z=0, *, cost=5, retreat=False, token="hero", mode="walk"):
    return op("spend_movement", token_id=token, path=[{"x": x, "y": y, "z_ft": z}], mode=mode,
              cost_ft=cost, retreat=retreat, ruling="DM reviewed path constraints")


class MovementLedgerTests(unittest.TestCase):
    def make(self, path=None, ruleset="mystaria"):
        state = schema.new_encounter(60, 60, ruleset=ruleset)
        engine = EncounterEngine.create(path, state) if path else EncounterEngine(state)
        submit(engine, {"type": "add_token", "token": tok("hero")}, {"type": "add_token", "token": tok("enemy", 10.5)})
        turn(engine)
        return engine

    def test_canon_scaling_and_commitments_with_explicit_ruling(self):
        self.assertEqual([30, 30, 35, 80, 80], [ordinary_allowance(i) for i in (0, 1, 2, 20, 100)])
        for commitment, limit, actions in (("ordinary", 30, 0), ("dash", 60, 1), ("double_dash", 120, 2)):
            e = self.make()
            configure(e)
            state = begin(e, commitment)
            t = current_turn(state)
            self.assertEqual(limit, t["allowance_ft"])
            self.assertEqual(actions, t["movement_actions"])
            self.assertEqual(2-actions, summary(state)["current_turn"]["remaining_actions"])
        e = self.make()
        state = begin(e, "dash", proficiency=4, other=1)  # Dash is approved despite unresolved ordinary timing.
        self.assertEqual(80, current_turn(state)["allowance_ft"])
        self.assertEqual(0, summary(state)["current_turn"]["remaining_actions"])
        self.assertEqual(0, current_turn(state)["spent_ft"])

    def test_no_inferred_ordinary_cost_or_unknown_training(self):
        e = self.make()
        before = e.snapshot()
        with self.assertRaisesRegex(schema.ValidationError, "unresolved"):
            begin(e)
        with self.assertRaises(schema.ValidationError):
            begin(e, "dash", proficiency=None)
        with self.assertRaises(schema.ValidationError):
            begin(e, "double_dash", other=1)
        self.assertEqual(before, e.snapshot())
        configure(e, action=1)
        self.assertEqual(1, current_turn(begin(e))["movement_actions"])
        # Policy changes do not refund actions or recalculate previously committed movement.
        configure(e, action=0)
        self.assertEqual(1, current_turn(e.snapshot())["movement_actions"])
        with self.assertRaises(schema.ValidationError):
            begin(e, "dash")
        with self.assertRaises(schema.ValidationError):
            submit(e, op("set_movement_other_actions", token_id="hero", other_actions=2))

    def test_manual_path_preview_atomicity_stale_and_correction(self):
        e = self.make()
        configure(e)
        begin(e)
        before = e.snapshot()
        with self.assertRaises(schema.ValidationError):
            submit(e, move(5.5, cost=None))
        with self.assertRaises(schema.ValidationError):
            submit(e, move(5.5, cost=31))
        with self.assertRaises(schema.ValidationError):
            submit(e, move(61, cost=1))
        with self.assertRaises(schema.ValidationError):
            submit(e, move(5.5, token="enemy"))
        self.assertEqual(before, e.snapshot())
        cmd = envelope(e, move(5.5, cost=15))
        proposed = e.submit({**cmd, "preview_only": True})
        self.assertEqual(15, current_turn(proposed)["spent_ft"])
        self.assertEqual(before, e.snapshot())
        e.submit(cmd)
        with self.assertRaises(RevisionConflict):
            e.submit(cmd)
        self.assertEqual(15, current_turn(e.snapshot())["spent_ft"])
        submit(e, {"type":"move_token","token_id":"hero","position":{"x":6.5,"y":3.5,"z_ft":0}})
        self.assertEqual(15, current_turn(e.snapshot())["spent_ft"])
        undone = e.undo(expected_revision=e.snapshot()["revision"])
        self.assertEqual(5.5, undone["tokens"][0]["x"])
        undone_again = e.undo(expected_revision=undone["revision"])
        self.assertEqual(0, current_turn(undone_again)["spent_ft"])
        redone = e.redo(expected_revision=undone_again["revision"])
        self.assertEqual(15, current_turn(redone)["spent_ft"])

    def test_euclidean_requires_explicit_ruling_and_clear_simple_route(self):
        e = self.make()
        configure(e, "euclidean")
        begin(e)
        state = submit(e, move(5.5, 6.5, cost=None))
        self.assertEqual(25, current_turn(state)["spent_ft"])
        event = state["mystaria_movement"]["events"][-1]
        self.assertEqual("euclidean", event["cost_source"])
        self.assertEqual(25, event["geometric_ft"])
        submit(e, {"type":"put_terrain","terrain":{"id":"mud","x":5,"y":6,"width":5,"height":5,
               "elevation_ft":0,"terrain_properties":{"category":"mud","movement_cost_multiplier":2}}})
        before = e.snapshot()
        with self.assertRaisesRegex(schema.ValidationError, "DM-entered"):
            submit(e, move(6.5, 6.5, cost=None))
        self.assertEqual(before, e.snapshot())
        state = submit(e, move(6.5, 6.5, cost=5))
        self.assertEqual(["mud"], state["mystaria_movement"]["events"][-1]["terrain_candidates"])
        self.assertEqual(30, current_turn(state)["spent_ft"])

    def test_retreat_exemption_once_and_displacement_independent(self):
        e = self.make()
        configure(e)
        begin(e, "double_dash")
        s = submit(e, move(3.5, retreat=True))
        self.assertTrue(s["mystaria_movement"]["events"][-1]["first_retreat_tile_exempt"])
        s = submit(e, move(4.5, retreat=True))
        self.assertFalse(s["mystaria_movement"]["events"][-1]["first_retreat_tile_exempt"])
        for mode in ("forced", "teleport"):
            before = current_turn(e.snapshot())["spent_ft"]
            s = submit(e, op("displace_token", token_id="enemy", path=[{"x":15.5 if mode=="forced" else 16.5,
                                                                      "y":3.5,"z_ft":2}],
                            mode=mode, ruling="DM adjudicated ability and displacement"))
            self.assertEqual(before, current_turn(s)["spent_ft"])
            self.assertEqual(0, s["mystaria_movement"]["events"][-1]["cost_ft"])
            self.assertEqual(mode, s["mystaria_movement"]["events"][-1]["kind"])
        turn(e, 1, "enemy")
        turn(e, 1, "hero")
        self.assertEqual(10, current_turn(e.snapshot())["spent_ft"])
        turn(e, 2, "hero")
        self.assertIsNone(current_turn(e.snapshot()))
        begin(e, "ordinary", proficiency=None, override=50)
        self.assertEqual(50, current_turn(e.snapshot())["allowance_ft"])
        turn(e, None, None)
        turn(e, 1, "hero")
        self.assertIsNone(current_turn(e.snapshot()))

    def test_roundtrip_preview_digest_idempotence_and_pf_isolation(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "synthetic.json"
            e = self.make(path)
            configure(e)
            begin(e)
            state = e.snapshot()
            args = {"request_id": str(uuid4()), "expected_revision": state["revision"],
                    "operations": [move(3.5)]}
            preview = dm_commands.submit(e, path, state["encounter_id"], {**args, "preview_only": True})
            self.assertEqual(5, preview["changes"]["mystaria_movement"]["after"]["current_turn"]["spent_ft"])
            self.assertEqual(state, e.snapshot())
            with self.assertRaises(schema.ValidationError):
                dm_commands.submit(e, path, state["encounter_id"], {**args, "dm_confirmed": True})
            apply = {**args, "dm_confirmed": True, "preview_digest": preview["preview_digest"]}
            receipt = dm_commands.submit(e, path, state["encounter_id"], apply)
            saved = e.snapshot()
            restarted = EncounterEngine.open(path)
            retry = dm_commands.submit(restarted, path, state["encounter_id"], apply)
            self.assertEqual(receipt["applied_revision"], retry["applied_revision"])
            self.assertEqual(saved, restarted.snapshot())
            self.assertEqual(25, MoveBridge(restarted).read()["mystaria_movement"]["current_turn"]["remaining_ft"])
            recovery = tactical_backup(saved)["state"]
            schema.validate_state(recovery)
            self.assertEqual(5, current_turn(recovery)["spent_ft"])
            self.assertEqual(current_turn(saved)["allowance_ft"], current_turn(recovery)["allowance_ft"])
            self.assertEqual([], recovery["mystaria_movement"]["events"])
            self.assertNotIn("DM reviewed path constraints", str(recovery))
            portable, _ = read_bundle(write_bundle(saved, lambda _: None))
            self.assertEqual(saved, portable)
            corrupt = deepcopy(saved)
            corrupt["mystaria_movement"]["turns"][0]["spent_ft"] = 10000
            with self.assertRaises(schema.ValidationError):
                EncounterEngine(corrupt)
        legacy = self.make(ruleset="pf1e")
        with self.assertRaises(schema.ValidationError):
            configure(legacy)
        self.assertNotIn("mystaria_movement", legacy.snapshot())
