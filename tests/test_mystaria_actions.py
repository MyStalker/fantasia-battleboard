"""Synthetic action economy, initiative and boundary tests (no live boards)."""
import http.client
import json
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path
from threading import Thread
from uuid import uuid4

from battleboard import dm_commands, schema
from battleboard.bundle import read_bundle, write_bundle
from battleboard.editor import EditorServer
from battleboard.engine import EncounterEngine, RevisionConflict
from battleboard.move_bridge import MoveBridge
from battleboard.png_backup import tactical_backup
from battleboard.rulesets.actions import summary


def op(kind, **args):
    return {"type": kind, "dm_confirmed": True, **args}


def send(e, *ops):
    s = e.snapshot()
    return e.submit({"encounter_id": s["encounter_id"], "request_id": str(uuid4()),
                     "expected_revision": s["revision"], "operations": list(ops)})


def advance(actor=None, pc=False):
    return op("advance_mystaria_turn", token_id=actor, player_decision_complete=pc, reason="DM confirmed")


def begin_movement(kind, prior=0, actor="npc"):
    return op("begin_movement_turn", token_id=actor, commitment=kind, other_actions=prior,
              base={"effective_proficiency": 0, "override_ft": None, "ruling": None})


def adopt(prior, offense):
    return op("begin_mystaria_action_turn", token_id="npc", prior_actions=prior, prior_offensive_attack=offense,
              reason="Confirm existing spending")


def propose(kind="quick_attack", ident="a", cost=None, actor="npc", full=None, minimum=False, trigger=None):
    return op("propose_mystaria_action", token_id=actor, action={
        "id": ident, "kind": kind, "cost": cost if cost is not None else (2 if kind == "full_attack" else 1),
        "description": "Synthetic action private description", "trigger": trigger,
        "full_channel_limit": full, "minimum_one_mp": minimum})


def transition(status, ident="a", actor="npc"):
    return op("transition_mystaria_action", token_id=actor, action_id=ident, status=status, reason="DM ruled")


def hold(text):
    return op("set_mystaria_turn_hold", token_id="npc", hold=text, reason="Decision state recorded")


class ActionLedgerTests(unittest.TestCase):
    def make(self, path=None, ruleset="mystaria"):
        base = schema.new_encounter(20, 20, ruleset=ruleset)
        e = EncounterEngine.create(path, base) if path else EncounterEngine(base)
        send(e, *({"type": "add_token", "token": {"id": token, "name": token, "initiative": score,
                 "x": coordinate, "y": 2.5, "absolute_z_ft": 0, "footprint": {"w": 1, "h": 1},
                 "player_character": token == "hero"}} for token, coordinate, score in (("npc", 2.5, 13), ("hero", 4.5, 9))))
        return e

    def start(self, path=None):
        e = self.make(path)
        send(e, advance())
        return e

    def test_quick_commitment_reduced_channel_and_one_offensive_limit(self):
        e = self.start()
        s = send(e, propose(full=5))
        t = summary(s)["current_turn"]
        self.assertEqual(2, t["remaining_actions"])
        self.assertFalse(t["offensive_committed"])
        self.assertEqual((-2, .5, 2), tuple(t["actions"][0][k] for k in ("attack_modifier", "channel_fraction", "channel_cap")))
        # Battleboard records an adjudication, not an attack roll or damage.
        with self.assertRaisesRegex(schema.ValidationError, "Illegal action"):
            send(e, transition("resolved"))
        s = send(e, transition("committed"), transition("resolved"))
        self.assertEqual(1, summary(s)["current_turn"]["remaining_actions"])
        with self.assertRaisesRegex(schema.ValidationError, "one offensive"):
            send(e, propose(ident="second"))
        s = send(e, propose("item", ident="item"), transition("committed", "item"), transition("resolved", "item"))
        self.assertEqual(0, summary(s)["current_turn"]["remaining_actions"])

    def test_movement_shared_budget_both_orders(self):
        e = self.start()
        send(e, begin_movement("dash"))
        before = e.snapshot()
        with self.assertRaisesRegex(schema.ValidationError, "Not enough"):
            send(e, propose("full_attack"))
        self.assertEqual(before, e.snapshot())
        s = send(e, propose(full=1, minimum=True), transition("committed"), transition("resolved"))
        self.assertEqual(0, summary(s)["current_turn"]["remaining_actions"])
        self.assertEqual(1, s["mystaria_movement"]["turns"][-1]["other_actions"])
        self.assertEqual(1, summary(s)["current_turn"]["actions"][0]["channel_cap"])
        with self.assertRaisesRegex(schema.ValidationError, "unified"):
            send(e, op("set_movement_other_actions", token_id="npc", other_actions=0))
        e = self.start()
        send(e, propose(), transition("committed"), transition("resolved"))
        with self.assertRaises(schema.ValidationError):
            send(e, begin_movement("dash", prior=0))
        self.assertEqual(0, summary(send(e, begin_movement("dash", prior=1)))["current_turn"]["remaining_actions"])
        e = self.start()
        send(e, begin_movement("double_dash"))
        with self.assertRaises(schema.ValidationError):
            send(e, propose())
        e = self.start()
        s = send(e, propose("full_attack", full=6), transition("committed"), transition("resolved"))
        self.assertEqual(0, summary(s)["current_turn"]["remaining_actions"])
        self.assertEqual((0, 6), tuple(summary(s)["current_turn"]["actions"][0][k] for k in ("attack_modifier", "channel_cap")))
        with self.assertRaises(schema.ValidationError):
            send(e, begin_movement("dash", prior=2))

    def test_interrupt_cancel_and_hold_block_all_turn_exits(self):
        e = self.start()
        s = send(e, propose(), transition("cancelled"))
        self.assertEqual(2, summary(s)["current_turn"]["remaining_actions"])
        send(e, propose(ident="b"), transition("committed", "b"), transition("interrupted", "b"))
        before = e.snapshot()
        for bad in (advance("npc"), op("set_combat", combat={"round": None, "turn_token_id": None}),
                    op("set_combat", combat={"round": 1, "turn_token_id": "hero"}),
                    {"type": "remove_token", "token_id": "npc"},
                    op("set_token_properties", token_id="npc", properties={"out_of_combat": True}),
                    begin_movement("dash", 1)):
            with self.assertRaises(schema.ValidationError):
                send(e, bad)
            self.assertEqual(before, e.snapshot())
        s = send(e, transition("committed", "b"), transition("interrupted", "b"), transition("cancelled", "b"),
                 hold("Private unresolved reaction"))
        self.assertEqual(1, summary(s)["current_turn"]["remaining_actions"])
        self.assertTrue(summary(s)["current_turn"]["offensive_committed"])
        with self.assertRaises(schema.ValidationError):
            send(e, advance("npc"))
        with self.assertRaisesRegex(schema.ValidationError, "one offensive"):
            send(e, hold(None), propose(ident="c"))
        self.assertEqual(s, e.snapshot())
        s = send(e, hold(None), advance("npc"))
        self.assertEqual("hero", s["combat"]["turn_token_id"])
        self.assertTrue(s["mystaria_actions"]["turns"][0]["closed"])
        with self.assertRaisesRegex(schema.ValidationError, "player decision"):
            send(e, advance("hero"))
        s = send(e, advance("hero", pc=True))
        self.assertEqual((2, "npc"), (s["combat"]["round"], s["combat"]["turn_token_id"]))
        self.assertEqual(2, summary(s)["current_turn"]["remaining_actions"])
        rounds, started = e.recap(s["encounter_id"], s["revision"])
        self.assertTrue(started)
        outgoing = [frame for group in rounds for frame in group if not frame.get("live")]
        self.assertEqual(["npc", "hero"], [f["state"]["combat"]["turn_token_id"] for f in outgoing])
        self.assertEqual("cancelled", summary(outgoing[0]["state"])["current_turn"]["actions"][-1]["status"])

    def test_prior_budget_adoption_preserves_spent_offense(self):
        e = self.make()
        s = send(e, op("set_combat", combat={"round": 1, "turn_token_id": "npc"}), begin_movement("dash", prior=1))
        self.assertNotIn("mystaria_actions", s)
        with self.assertRaisesRegex(schema.ValidationError, "match"):
            send(e, adopt(0, False))
        s = send(e, adopt(1, True))
        self.assertEqual(0, summary(s)["current_turn"]["remaining_actions"])
        self.assertTrue(summary(s)["current_turn"]["offensive_committed"])
        with self.assertRaises(schema.ValidationError):
            send(e, adopt(1, False))
        s = send(e, advance("npc"))
        self.assertEqual(2, summary(s)["current_turn"]["remaining_actions"])
        # Ending and deliberately starting a new combat does not carry forward spent turn budgets.
        s = send(e, op("set_combat", combat={"round": None, "turn_token_id": None}), advance())
        self.assertEqual(2, summary(s)["current_turn"]["remaining_actions"])

    def test_initiative_breakdown_ties_and_override(self):
        e = self.make()
        s = send(e, op("record_mystaria_initiative", token_id="hero", d20=8, agility=4, context_modifier=1, reason="Table roll"))
        self.assertEqual(13, s["tokens"][1]["initiative"])
        self.assertEqual(13, s["mystaria_actions"]["events"][-1]["initiative"]["total"])
        self.assertFalse(s["mystaria_actions"]["enabled"])
        with self.assertRaisesRegex(schema.ValidationError, "tied"):
            send(e, advance())
        s = send(e, op("set_combat", combat={"round": None, "turn_token_id": None, "order": ["hero","npc"]}), advance())
        self.assertEqual("hero", s["combat"]["turn_token_id"])
        s = send(e, op("set_token_properties", token_id="npc", properties={"initiative": 15}))
        self.assertEqual(15, s["tokens"][0]["initiative"])

    def test_preparation_and_recovery_keep_spending_and_remove_private_notes(self):
        e = self.start()
        with self.assertRaises(schema.ValidationError):
            send(e, propose("prepare_defense"))
        s = send(e, propose("prepare_defense", trigger="Private trigger condition"), transition("committed"),
                 transition("resolved"), hold("Private reaction note"))
        b = tactical_backup(s)["state"]
        self.assertNotIn("Private", str(b))
        self.assertTrue(summary(b)["current_turn"]["blocked"])
        self.assertEqual(1, summary(b)["current_turn"]["remaining_actions"])
        schema.validate_state(b)
        corrupt = deepcopy(s)
        corrupt["mystaria_actions"]["turns"][0]["prior_actions"] = 2
        with self.assertRaises(schema.ValidationError):
            schema.validate_state(corrupt)
        self.assertEqual(s, read_bundle(write_bundle(s, lambda _: None))[0])

    def test_remote_review_retry_stale_save_and_undo(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "synthetic.json"
            e = self.start(path)
            base = e.snapshot()
            encounter = base["encounter_id"]
            args = {"request_id": str(uuid4()), "expected_revision": base["revision"],
                    "operations": [propose(), transition("committed"), transition("resolved")]}
            p = dm_commands.submit(e, path, encounter, {**args, "preview_only": True})
            self.assertEqual(["proposed", "committed", "resolved"], [r["kind"] for r in p["changes"]["mystaria_actions"]["events"]])
            self.assertEqual(base, e.snapshot())
            with self.assertRaisesRegex(schema.ValidationError, "preview_digest"):
                dm_commands.submit(e, path, encounter, {**args, "dm_confirmed": True})
            approved = {**args, "dm_confirmed": True, "preview_digest": p["preview_digest"]}
            receipt = dm_commands.submit(e, path, encounter, approved)
            reopened = EncounterEngine.open(path)
            self.assertEqual(e.snapshot(), reopened.snapshot())
            self.assertEqual(1, MoveBridge(reopened).read()["mystaria_actions"]["current_turn"]["remaining_actions"])
            self.assertEqual(receipt["applied_revision"], dm_commands.submit(reopened, path, encounter, approved)["applied_revision"])
            with self.assertRaises(RevisionConflict):
                dm_commands.submit(reopened, path, encounter, {**args, "request_id": str(uuid4()), "preview_only": True})
            with self.assertRaises(schema.ValidationError):
                dm_commands.submit(reopened, path, str(uuid4()), approved)
            undo = reopened.undo(expected_revision=receipt["applied_revision"])
            self.assertEqual(base["mystaria_actions"], undo["mystaria_actions"])
            redo = reopened.redo(expected_revision=undo["revision"])
            self.assertEqual(e.snapshot()["mystaria_actions"], redo["mystaria_actions"])

    def test_pf_unchanged_and_explicit_confirmation(self):
        pf = self.make(ruleset="pf1e")
        before = pf.snapshot()
        with self.assertRaises(schema.ValidationError):
            send(pf, advance())
        self.assertEqual(before, pf.snapshot())
        self.assertNotIn("mystaria_actions", MoveBridge(pf).read())
        e = self.start()
        with self.assertRaisesRegex(schema.ValidationError, "confirmation"):
            send(e, {**propose(), "dm_confirmed": False})
        with self.assertRaises(schema.ValidationError):
            send(e, propose(actor="hero"))


    def test_offline_editor_static_panel_and_authenticated_action_endpoint(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "synthetic.json"
            e = self.make(path)
            server = EditorServer(0, e, path)
            thread = Thread(target=server.serve_forever, kwargs={"poll_interval": .02})
            thread.start()

            def request(method, route, payload=None, headers=None):
                connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=3)
                try:
                    connection.request(method, route, payload, headers or {})
                    response = connection.getresponse()
                    return response.status, response.read(), response.getheader("Content-Type")
                finally:
                    connection.close()

            try:
                status, html, _ = request("GET", "/")
                self.assertEqual(200, status)
                for control in (b'actions-propose-form', b'actions-hold-form', b'mystaria-initiative-form'):
                    self.assertIn(control, html)
                status, js, media = request("GET", "/actions.js")
                self.assertEqual(200, status)
                self.assertIn("javascript", media)
                self.assertIn(b"createActionsPanel", js)
                status, raw, _ = request("GET", "/api/state")
                bootstrap = json.loads(raw)
                self.assertEqual(200, status)
                state = bootstrap["state"]
                payload = json.dumps({"encounter_id": state["encounter_id"], "expected_revision": state["revision"],
                                      "request_id": str(uuid4()), "operations": [advance(), propose()]}).encode()
                headers = {"Origin": server.url, "Content-Type": "application/json"}
                self.assertEqual(403, request("POST", "/api/commands", payload, headers)[0])
                headers["X-Battleboard-Key"] = bootstrap["key"]
                status, raw, _ = request("POST", "/api/commands", payload, headers)
                self.assertEqual(200, status, raw)
                self.assertTrue(summary(json.loads(raw)["state"])["current_turn"]["blocked"])
            finally:
                server.shutdown()
                thread.join()
                server.server_close()
