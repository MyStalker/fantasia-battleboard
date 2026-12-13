"""Synthetic unified buildup, independent clocks, qualified reduction and bridge."""
import http.client
import json
import tempfile
import unittest
from pathlib import Path
from threading import Thread
from uuid import uuid4

from battleboard import dm_commands, schema
from battleboard.bundle import read_bundle, write_bundle
from battleboard.editor import EditorServer
from battleboard.engine import EncounterEngine, RevisionConflict
from battleboard.player_view import player_view
from battleboard.png_backup import tactical_backup
from battleboard.presets import Presets
from battleboard.rulesets.resources import blank_resources


def op(op_type, **fields):
    return {"type": op_type, "dm_confirmed": True, **fields}


def send(e, *operations, preview=False):
    s = e.snapshot()
    return e.submit({"encounter_id": s["encounter_id"], "request_id": str(uuid4()),
                     "expected_revision": s["revision"], "operations": list(operations), "preview_only": preview})


def apply(amount=20, **fields):
    return op("apply_mystaria_status", **{"token_id": "target", "status_id": "freeze", "name": "Freeze",
              "source": "Synthetic cold contact", "application": {"amount": amount}, "thresholds": None,
              "reason": "DM confirmed lawful contact", "visibility": "dm", **fields})


def edit(kind, **fields):
    return op("edit_mystaria_status", **{"token_id": "target", "status_id": "freeze", "kind": kind,
              "reason": "DM adjudicated status", **fields})


def current(s):
    return s["tokens"][0]["mystaria_statuses"][0]


class StatusTests(unittest.TestCase):
    def engine(self, path=None, *, hero=True, hp=30, ruleset="mystaria"):
        s = schema.new_encounter(20, 20, ruleset=ruleset)
        e = EncounterEngine.create(path, s) if path else EncounterEngine(s)
        send(e, {"type": "add_token", "token": {
            "id": "target", "name": "Synthetic target", "x": 2.5, "y": 2.5, "absolute_z_ft": 0,
            "footprint": {"w": 1, "h": 1}, "initiative": 12,
            "visibility": {"token": "player", "conditions": "player"}}})
        if ruleset == "mystaria":
            r = blank_resources()
            r["qualifying_hero"] = hero
            if hero:
                r["shimmer"].update(current=200, max=200, state="dormant")
            send(e, op("set_mystaria_resources", token_id="target", hp={"current": hp, "max": 200},
                       resources=r, reason="Synthetic fixture"))
        send(e, op("set_combat", combat={"round": 1, "turn_token_id": "target"}))
        return e

    def test_canon_thresholds_delivered_amount_and_fractional_advanced_power(self):
        e = self.engine()
        s = send(e, apply(application={"power": 21, "delivery": "pure", "incapacitating": True, "critical": True},
                          active_due_round=8, effect="One actual body location"))
        track = current(s)
        self.assertEqual(63, track["buildup"])
        self.assertEqual({"standard": 50, "advanced": 100}, track["thresholds"])
        self.assertEqual((1, 4, 8), (track["severity"], track["buildup_due_round"], track["active_due_round"]))
        s = send(e, apply(37))
        self.assertEqual((100, 2, 8), (current(s)["buildup"], current(s)["severity"], current(s)["active_due_round"]))
        self.assertEqual(200, s["tokens"][0]["mystaria_resources"]["shimmer"]["current"])

    def test_health_changes_only_rechecked_on_qualifying_application_or_reduction(self):
        e = self.engine(hero=False, hp=90)
        s = send(e, apply(65))
        self.assertEqual(0, current(s)["severity"])
        s = send(e, op("adjust_mystaria_resource", token_id="target", resource_id="health", delta=-55, reason="Synthetic hit"))
        self.assertEqual(0, current(s)["severity"])
        s = send(e, apply(1))
        self.assertEqual(1, current(s)["severity"])
        s = send(e, op("adjust_mystaria_resource", token_id="target", resource_id="health", delta=-10, reason="Synthetic hit"))
        self.assertEqual(1, current(s)["severity"])
        s = send(e, edit("reduce", amount=1))
        self.assertEqual(1, current(s)["severity"])
        s = send(e, apply(1))
        self.assertEqual(2, current(s)["severity"])

    def test_independent_clock_refresh_and_end_combat_review(self):
        e = self.engine()
        send(e, apply(50, active_due_round=12))
        s = send(e, op("set_combat", combat={"round": 2, "turn_token_id": "target"}), apply(20))
        self.assertEqual((5, 12), (current(s)["buildup_due_round"], current(s)["active_due_round"]))
        s = send(e, op("set_combat", combat={"round": 5, "turn_token_id": "target"}))
        with self.assertRaisesRegex(schema.ValidationError, "due for review"):
            send(e, apply(20))
        self.assertEqual(s, e.snapshot())
        s = send(e, edit("clear_buildup"))
        self.assertEqual((0, 1, 12), (current(s)["buildup"], current(s)["severity"], current(s)["active_due_round"]))
        s = send(e, op("set_combat", combat={"round": None, "turn_token_id": None}))
        self.assertTrue(current(s)["clock_review"])
        send(e, op("set_combat", combat={"round": 1, "turn_token_id": "target"}))
        with self.assertRaisesRegex(schema.ValidationError, "carried"):
            send(e, apply(20))
        s = send(e, edit("set_clocks", active_due_round=3), apply(60))
        self.assertEqual((4, 3), (current(s)["buildup_due_round"], current(s)["active_due_round"]))
        s = send(e, edit("end_effect"))
        self.assertEqual(60, current(s)["buildup"])
        self.assertEqual(0, current(s)["severity"])

    def test_qualified_ally_reduction_and_manual_downgrade(self):
        e = self.engine()
        s = send(e, apply(120), edit("ally_counter"))
        self.assertEqual((107.5, 2), (current(s)["buildup"], current(s)["severity"]))
        s = send(e, edit("reduce", amount=15))
        self.assertEqual((92.5, 1), (current(s)["buildup"], current(s)["severity"]))
        s = send(e, edit("ally_counter"))
        self.assertEqual(67.5, current(s)["buildup"])
        s = send(e, edit("reduce", amount=80))
        self.assertEqual((0, 0, None), (current(s)["buildup"], current(s)["severity"], current(s)["buildup_due_round"]))

    def test_named_exception_custom_rules_and_player_projection(self):
        e = self.engine()
        exception = {"status_id": "toxicity", "name": "Toxicity"}
        before = e.snapshot()
        with self.assertRaisesRegex(schema.ValidationError, "DM-defined"):
            send(e, apply(**exception))
        self.assertEqual(before, e.snapshot())
        s = send(e, apply(45, **exception, thresholds={"standard": 30, "advanced": 60},
                          source="Private origin", effect="Private consequence", visibility="player"))
        self.assertIsNone(current(s)["buildup_due_round"])
        with self.assertRaisesRegex(schema.ValidationError, "eligible active default"):
            send(e, edit("ally_counter", status_id="toxicity"))
        p = player_view(s, lambda _: None)
        self.assertEqual([{"name": "Toxicity I", "icon": "sparkle"}], p["tokens"][0]["conditions"])
        self.assertNotIn("Private origin", str(p))
        self.assertNotIn("mystaria_statuses", tactical_backup(s)["state"]["tokens"][0])
        s = send(e, edit("set_visibility", status_id="toxicity", visibility="dm"))
        self.assertNotIn("conditions", player_view(s, lambda _: None)["tokens"][0])

    def test_bridge_preview_retry_saved_bundle_undo_pf_gate(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "buildup.json"
            e = self.engine(path)
            base = e.snapshot()
            args = {"request_id": str(uuid4()), "expected_revision": base["revision"], "operations": [apply(50)]}
            encounter = base["encounter_id"]
            p = dm_commands.submit(e, path, encounter, {**args, "preview_only": True})
            self.assertEqual(1, p["changes"]["status_events"][0]["after"]["severity"])
            self.assertEqual(base, e.snapshot())
            approved = {**args, "dm_confirmed": True, "preview_digest": p["preview_digest"]}
            with self.assertRaisesRegex(schema.ValidationError, "preview_digest"):
                dm_commands.submit(e, path, encounter, {**approved, "operations": [apply(51)]})
            receipt = dm_commands.submit(e, path, encounter, approved)
            restored = EncounterEngine.open(path)
            retry = dm_commands.submit(restored, path, encounter, approved)
            self.assertEqual(receipt["applied_revision"], retry["applied_revision"])
            after = restored.snapshot()
            self.assertEqual(after, read_bundle(write_bundle(after, lambda _: None))[0])
            with self.assertRaises(RevisionConflict):
                dm_commands.submit(restored, path, encounter, {**args, "request_id": str(uuid4()), "preview_only": True})
            self.assertNotIn("mystaria_status_log", restored.undo(expected_revision=after["revision"]))
        pf = self.engine(ruleset="pf1e")
        with self.assertRaises(schema.ValidationError):
            send(pf, apply())

    def test_offline_editor_previews_and_confirms_status_without_early_mutation(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "synthetic.json"
            e = self.engine(path)
            server = EditorServer(0, e, path)
            thread = Thread(target=server.serve_forever, kwargs={"poll_interval": .02})
            thread.start()

            def request(method, url, body=None, headers=None):
                conn = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=3)
                try:
                    conn.request(method, url, body, headers or {})
                    response = conn.getresponse()
                    return response.status, response.read()
                finally:
                    conn.close()

            try:
                code, page = request("GET", "/")
                self.assertEqual(200, code)
                self.assertIn(b'status-apply-form', page)
                code, script = request("GET", "/statuses.js")
                self.assertEqual(200, code)
                self.assertIn(b'apply_mystaria_status', script)
                code, bootstrap = request("GET", "/api/state")
                self.assertEqual(200, code)
                state = e.snapshot()
                headers = {"Origin": server.url, "Content-Type": "application/json",
                           "X-Battleboard-Key": json.loads(bootstrap)["key"]}
                payload = {"encounter_id": state["encounter_id"], "expected_revision": state["revision"],
                           "request_id": str(uuid4()), "operations": [apply(50)], "preview_only": True}
                code, result = request("POST", "/api/commands", json.dumps(payload), headers)
                self.assertEqual(200, code, result)
                self.assertEqual(1, current(json.loads(result)["state"])["severity"])
                self.assertEqual(state, e.snapshot())
                payload["preview_only"] = False
                code, result = request("POST", "/api/commands", json.dumps(payload), headers)
                self.assertEqual(200, code, result)
                self.assertEqual(50, current(e.snapshot())["buildup"])
            finally:
                server.shutdown()
                thread.join()
                server.server_close()

    def test_reusable_token_preset_omits_encounter_status_tracks(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "synthetic.json"
            e = self.engine(path)
            original = send(e, apply(50))
            presets = Presets(path)
            receipt = presets.save(e, presets.art, "token", "", "Synthetic token", "target")
            _, ident, saved = next(presets.records("token", presets.directory("token")))
            self.assertEqual(receipt["id"], ident)
            self.assertNotIn("mystaria_statuses", saved["state"]["tokens"][0])
            self.assertEqual(original, e.snapshot())
