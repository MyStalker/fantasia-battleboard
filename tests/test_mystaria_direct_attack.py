"""Synthetic direct-attack resolver and boundary fixtures."""
import http.client
import json
import tempfile
import unittest
from pathlib import Path
from threading import Thread
from uuid import uuid4

from battleboard import dm_commands, schema
from battleboard.editor import EditorServer
from battleboard.engine import EncounterEngine, RevisionConflict
from battleboard.player_view import player_view
from battleboard.png_backup import tactical_backup
from battleboard.rulesets.actions import summary
from battleboard.rulesets.direct_attack import calculate
from battleboard.rulesets.resources import blank_resources


def op(kind, **fields):
    return {"type": kind, "dm_confirmed": True, **fields}


def command(e, *ops, preview=False):
    s = e.snapshot()
    return {"encounter_id": s["encounter_id"], "expected_revision": s["revision"],
            "request_id": str(uuid4()), "operations": list(ops), "preview_only": preview}


def send(e, *ops, preview=False):
    return e.submit(command(e, *ops, preview=preview))


def inputs(**overrides):
    return {"d20": 15, "confirmation_d20": None, "attack_bonus": 4, "agility": 7,
            "raw_damage": 40, "armor": 25, "armor_penetration": 10, **overrides}


def attack(mode="automatic", **values):
    return op("resolve_mystaria_direct_attack", token_id="attacker", target_token_id="target",
              action_id="strike", inputs=inputs(**values), damage_mode=mode, reason="Synthetic direct hit")



def typed_attack(*, physical=None, raw=40, er=10, after_defense=25, note="Applicable defense adjudicated",
                 mode="automatic", **dice):
    fields = {k: value for k, value in inputs(**dice).items()
              if k in ("d20", "confirmation_d20", "attack_bonus", "agility")}
    return {**attack(mode), "inputs": {**fields, "physical": physical,
            "energy": {"raw_damage": raw, "energy_resistance": er, "after_defense": after_defense,
                       "defense_note": note}}}

def set_resources(health=150, state="dormant", shimmer=310, hero=True):
    r = blank_resources()
    r["qualifying_hero"] = hero
    if hero:
        r["shimmer"].update(current=shimmer, max=310, state=state)
    r["personal_mana"].update(current=7, max=14)
    return op("set_mystaria_resources", token_id="target", resources=r,
              hp={"current": health, "max": 310}, reason="Synthetic fixture")


class DirectAttackTests(unittest.TestCase):
    def make(self, health=150, guard="dormant", shimmer=310, hero=True, commitment="quick_attack", path=None):
        state = schema.new_encounter(20, 20, ruleset="mystaria")
        e = EncounterEngine.create(path, state) if path else EncounterEngine(state)
        send(e, *({"type": "add_token", "token": {"id": ident, "name": ident,
                 "x": index + 2.5, "y": 2.5, "absolute_z_ft": 0, "footprint": {"w": 1, "h": 1},
                 "initiative": 20 - index, "visibility": {"token": "player", "hp": "player"}}}
                for index, ident in enumerate(("attacker", "target"))))
        send(e, set_resources(health, guard, shimmer, hero),
             op("advance_mystaria_turn", token_id=None, player_decision_complete=False, reason="DM start"),
             op("propose_mystaria_action", token_id="attacker",
                action={"id": "strike", "kind": commitment, "cost": 1 if commitment == "quick_attack" else 2,
                        "description": "Test direct attack", "trigger": None,
                        "full_channel_limit": None, "minimum_one_mp": False}),
             op("transition_mystaria_action", token_id="attacker", action_id="strike", status="committed", reason="DM commitment"))
        return e

    def test_effective_values_and_critical_calculation_order(self):
        result = calculate(inputs(), "quick_attack")
        self.assertEqual((17, 17, 15, 25), tuple(result[k] for k in ("attack_total", "defense", "effective_armor", "damage")))
        self.assertFalse(calculate(inputs(d20=14), "quick_attack")["hit"])
        self.assertTrue(calculate(inputs(d20=14), "full_attack")["hit"])
        self.assertFalse(calculate(inputs(d20=1, attack_bonus=100), "quick_attack")["hit"])
        critical = calculate(inputs(d20=20, confirmation_d20=15), "quick_attack")
        self.assertEqual(50, critical["damage"])
        self.assertEqual(17, critical["confirmation_total"])
        self.assertFalse(calculate(inputs(d20=20, confirmation_d20=14), "quick_attack")["critical"])
        self.assertFalse(calculate(inputs(d20=20, confirmation_d20=1, attack_bonus=100), "full_attack")["critical"])
        self.assertTrue(calculate(inputs(d20=20, confirmation_d20=20, agility=100), "full_attack")["critical"])
        self.assertEqual(0, calculate(inputs(d20=20, confirmation_d20=20, armor=100), "full_attack")["damage"])
        self.assertEqual(40, calculate(inputs(armor_penetration=50), "quick_attack")["damage"])
        self.assertEqual(24, calculate(inputs(armor=25.5), "quick_attack")["damage"])
        with self.assertRaisesRegex(schema.ValidationError, "confirmation"):
            calculate(inputs(d20=20), "quick_attack")

    def test_preview_exact_health_and_undo_twice_protection(self):
        e = self.make()
        before = e.snapshot()
        p = send(e, attack(), preview=True)
        self.assertEqual(before, e.snapshot())
        self.assertEqual(125, p["mystaria_attack_log"][-1]["after"]["health"])
        s = send(e, attack())
        self.assertEqual(s["tokens"][1]["hp"]["current"], 125)
        self.assertEqual(7, s["tokens"][1]["mystaria_resources"]["personal_mana"]["current"])
        self.assertEqual("resolved", summary(s)["current_turn"]["actions"][0]["status"])
        self.assertEqual(1, len(s["mystaria_attack_log"]))
        with self.assertRaisesRegex(schema.ValidationError, "committed"):
            send(e, attack())
        self.assertEqual(s, e.snapshot())
        undo = e.undo(expected_revision=s["revision"])
        self.assertNotIn("mystaria_attack_log", undo)
        self.assertEqual(before["tokens"], undo["tokens"])

    def test_exact_activation_then_active_reserve(self):
        e = self.make(health=25)
        s = send(e, attack())
        receipt = s["mystaria_attack_log"][-1]
        self.assertEqual(("activate_shimmer", 0, 310, "active"), (receipt["route"], receipt["after"]["health"],
                                                                 receipt["after"]["shimmer"], receipt["after"]["guard_state"]))
        e = self.make(health=0, guard="active", shimmer=80)
        receipt = send(e, attack())["mystaria_attack_log"][-1]
        self.assertEqual(("active_shimmer", 55), (receipt["route"], receipt["after"]["shimmer"]))

    def test_emergency_break_critical_uses_damage_after_mitigation(self):
        e = self.make()
        s = send(e, attack(d20=20, confirmation_d20=20, armor=0, raw_damage=159))
        r = s["mystaria_attack_log"][-1]
        self.assertEqual(318, r["calculation"]["damage"])
        self.assertEqual(("emergency_break", 150, 0, "broken", 24),
                         (r["route"], r["after"]["health"], r["after"]["shimmer"],
                          r["after"]["guard_state"], r["after"]["break_hours_remaining"]))
        self.assertIsNone(s["tokens"][1]["mystaria_resources"]["unconscious"])

    def test_activation_overflow_and_exhaustion_stop_for_dm(self):
        for example in ({"health": 24}, {"health": 0, "guard": "active", "shimmer": 25},
                        {"health": 25, "hero": False}):
            with self.subTest(example=example):
                e = self.make(**example)
                before = e.snapshot()
                p = send(e, attack(), preview=True)
                self.assertTrue(p["mystaria_attack_log"][-1]["awaiting_ruling"])
                self.assertEqual(before["tokens"], p["tokens"])
                self.assertEqual("committed", summary(p)["current_turn"]["actions"][0]["status"])
                with self.assertRaises(schema.ValidationError):
                    send(e, attack())
                self.assertEqual(before, e.snapshot())
                s = send(e, attack(mode="manual"))
                self.assertEqual(before["tokens"], s["tokens"])
                self.assertEqual("resolved", summary(s)["current_turn"]["actions"][0]["status"])
        e = self.make(health=24)
        before = e.snapshot()
        with self.assertRaises(schema.ValidationError):
            send(e, attack(mode="manual"), op("adjust_mystaria_resource", token_id="target", resource_id="health",
                                            delta=-25, reason="Invalid adjudication"))
        self.assertEqual(before, e.snapshot())
        s = send(e, attack(mode="manual"), set_resources(health=0, state="active", shimmer=309))
        self.assertEqual(309, s["tokens"][1]["mystaria_resources"]["shimmer"]["current"])
        self.assertEqual("resolved", summary(s)["current_turn"]["actions"][0]["status"])

    def test_remote_digest_save_and_privacy(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "synthetic.json"
            e = self.make(path=path)
            before = e.snapshot()
            args = {"request_id": str(uuid4()), "expected_revision": before["revision"], "operations": [attack()]}
            encounter = before["encounter_id"]
            p = dm_commands.submit(e, path, encounter, {**args, "preview_only": True})
            self.assertEqual(125, p["changes"]["direct_attacks"][0]["after"]["health"])
            self.assertEqual(before, e.snapshot())
            with self.assertRaisesRegex(schema.ValidationError, "preview_digest"):
                dm_commands.submit(e, path, encounter, {**args, "dm_confirmed": True})
            approval = {**args, "dm_confirmed": True, "preview_digest": p["preview_digest"]}
            receipt = dm_commands.submit(e, path, encounter, approval)
            saved = EncounterEngine.open(path)
            self.assertEqual(receipt["applied_revision"], dm_commands.submit(saved, path, encounter, approval)["applied_revision"])
            with self.assertRaises(RevisionConflict):
                dm_commands.submit(saved, path, encounter, {**args, "request_id": str(uuid4()), "preview_only": True})
            s = saved.snapshot()
            self.assertNotIn("mystaria_attack_log", tactical_backup(s)["state"])
            self.assertNotIn("mystaria_attack_log", player_view(s, lambda _: None))
            self.assertEqual(1, len(s["mystaria_attack_log"]))

    def test_hold_interrupt_and_pathfinder_gate(self):
        e = self.make()
        send(e, op("set_mystaria_turn_hold", token_id="attacker", hold="Reaction pending", reason="Test"))
        with self.assertRaisesRegex(schema.ValidationError, "hold"):
            send(e, attack())
        send(e, op("set_mystaria_turn_hold", token_id="attacker", hold=None, reason="Test"))
        send(e, op("transition_mystaria_action", token_id="attacker", action_id="strike", status="interrupted", reason="Test"))
        with self.assertRaisesRegex(schema.ValidationError, "committed"):
            send(e, attack())
        pf = EncounterEngine(schema.new_encounter(20, 20, ruleset="pf1e"))
        with self.assertRaises(schema.ValidationError):
            send(pf, attack())


    def test_energy_resistance_reference_and_dm_damage_applied_once(self):
        e = self.make()
        r = send(e, typed_attack(raw=40, er=13, after_defense=31))["mystaria_attack_log"][-1]
        self.assertEqual(31, r["calculation"]["energy"]["post_defense"])
        self.assertEqual(31, r["calculation"]["damage"])
        self.assertEqual(119, r["after"]["health"])
        self.assertIsNone(r["calculation"]["physical"])
        self.assertEqual(13, r["inputs"]["energy"]["energy_resistance"])
        self.assertEqual("resolved", summary(e.snapshot())["current_turn"]["actions"][0]["status"])

    def test_mixed_defenses_and_one_post_defense_critical(self):
        e = self.make()
        physical = {"raw_damage": 40, "armor": 25, "armor_penetration": 10}
        r = send(e, typed_attack(physical=physical, raw=30, after_defense=15, d20=20,
                                 confirmation_d20=15))["mystaria_attack_log"][-1]
        self.assertEqual((25, 15, 80), (r["calculation"]["physical"]["post_armor"],
                                       r["calculation"]["energy"]["post_defense"], r["calculation"]["damage"]))
        self.assertEqual(70, r["after"]["health"])
        self.assertEqual(1, len(e.snapshot()["mystaria_attack_log"]))
        blocked_physical = {"raw_damage": 20, "armor": 150, "armor_penetration": 0}
        e = self.make()
        r = send(e, typed_attack(physical=blocked_physical, after_defense=21))["mystaria_attack_log"][-1]
        self.assertEqual(0, r["calculation"]["physical"]["post_armor"])
        self.assertEqual(21, r["calculation"]["damage"])

    def test_combined_mixed_damage_uses_shimmer_once(self):
        e = self.make()
        physical = {"raw_damage": 200, "armor": 20, "armor_penetration": 0}
        before = e.snapshot()
        preview = send(e, typed_attack(physical=physical, raw=160, after_defense=140), preview=True)
        self.assertEqual(before, e.snapshot())
        receipt = preview["mystaria_attack_log"][-1]
        self.assertEqual(320, receipt["calculation"]["damage"])
        self.assertEqual("emergency_break", receipt["route"])
        resolved = send(e, typed_attack(physical=physical, raw=160, after_defense=140))
        self.assertEqual(150, resolved["tokens"][1]["hp"]["current"])
        self.assertEqual("broken", resolved["tokens"][1]["mystaria_resources"]["shimmer"]["state"])
        self.assertEqual(1, sum(r["type"] == "record_shimmer_break" for r in resolved["mystaria_resource_log"]))

    def test_unknown_energy_preview_blocks_entire_hit_and_miss_spends_action(self):
        e = self.make()
        start = e.snapshot()
        physical = {"raw_damage": 40, "armor": 25, "armor_penetration": 10}
        proposed = typed_attack(physical=physical, after_defense=None, note=None)
        r = send(e, proposed, preview=True)["mystaria_attack_log"][-1]
        self.assertTrue(r["awaiting_ruling"])
        self.assertEqual(25, r["calculation"]["physical"]["post_armor"])
        self.assertIsNone(r["calculation"]["damage"])
        self.assertEqual(r["before"], r["after"])
        with self.assertRaisesRegex(schema.ValidationError, "energy damage after"):
            send(e, proposed)
        self.assertEqual(start, e.snapshot())
        resolved = send(e, typed_attack(physical=physical, after_defense=None, note=None, d20=1))
        self.assertEqual(0, resolved["mystaria_attack_log"][-1]["calculation"]["damage"])
        self.assertEqual("resolved", summary(resolved)["current_turn"]["actions"][0]["status"])
        self.assertEqual(150, resolved["tokens"][1]["hp"]["current"])

    def test_typed_remote_review_binds_energy_ruling_and_preserves_saved_receipt(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "synthetic.json"
            e = self.make(path=path)
            before = e.snapshot()
            encounter = before["encounter_id"]
            args = {"request_id": str(uuid4()), "expected_revision": before["revision"],
                    "operations": [typed_attack(after_defense=29)]}
            p = dm_commands.submit(e, path, encounter, {**args, "preview_only": True})
            self.assertEqual(29, p["changes"]["direct_attacks"][0]["calculation"]["damage"])
            approval = {**args, "dm_confirmed": True, "preview_digest": p["preview_digest"]}
            with self.assertRaisesRegex(schema.ValidationError, "preview_digest"):
                dm_commands.submit(e, path, encounter, {**approval, "operations": [typed_attack(after_defense=30)]})
            self.assertEqual(before, e.snapshot())
            received = dm_commands.submit(e, path, encounter, approval)
            reopened = EncounterEngine.open(path)
            self.assertEqual(received["applied_revision"],
                             dm_commands.submit(reopened, path, encounter, approval)["applied_revision"])
            self.assertEqual(29, reopened.snapshot()["mystaria_attack_log"][-1]["calculation"]["damage"])
            self.assertNotIn("mystaria_attack_log", tactical_backup(reopened.snapshot())["state"])

    def test_typed_rejects_unsourced_or_impossible_energy_inputs(self):
        e = self.make()
        start = e.snapshot()
        for attempt in (typed_attack(after_defense=41), typed_attack(after_defense=-1),
                        typed_attack(note=None), typed_attack(er=-4),
                        typed_attack(raw=1_000_000, physical={"raw_damage": 1, "armor": 0, "armor_penetration": 0}),
                        typed_attack(raw=None)):
            with self.subTest(attempt=attempt):
                with self.assertRaises(schema.ValidationError):
                    send(e, attempt)
                self.assertEqual(start, e.snapshot())

    def test_local_editor_serves_typed_form_and_applies_reviewed_attack(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "synthetic.json"
            e = self.make(path=path)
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
                self.assertIn(b'direct-energy-fields', page)
                self.assertIn(b'energy_after_defense', page)
                code, script = request("GET", "/direct-attack.js")
                self.assertEqual(200, code)
                self.assertIn(b'function readInputs', script)
                code, state = request("GET", "/api/state")
                self.assertEqual(200, code)
                headers = {"Content-Type": "application/json", "Origin": server.url,
                           "X-Battleboard-Key": json.loads(state)["key"]}
                payload = command(e, typed_attack(after_defense=17), preview=True)
                code, proposed = request("POST", "/api/commands", json.dumps(payload), headers)
                self.assertEqual(200, code, proposed)
                self.assertEqual(133, json.loads(proposed)["state"]["mystaria_attack_log"][-1]["after"]["health"])
                self.assertEqual(150, e.snapshot()["tokens"][1]["hp"]["current"])
                payload["preview_only"] = False
                code, applied = request("POST", "/api/commands", json.dumps(payload), headers)
                self.assertEqual(200, code, applied)
                self.assertEqual(133, e.snapshot()["tokens"][1]["hp"]["current"])
            finally:
                server.shutdown()
                thread.join()
                server.server_close()
