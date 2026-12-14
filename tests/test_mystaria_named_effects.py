"""Disposable encounter hooks for approved named status effects."""
import unittest
from copy import deepcopy

import test_mystaria_statuses as fixture

from battleboard import schema
from battleboard.rulesets.named_status import restrictions


op, send, apply, edit, current = fixture.op, fixture.send, fixture.apply, fixture.edit, fixture.current


def adopt():
    return op("begin_mystaria_action_turn", token_id="target", prior_actions=0,
              prior_offensive_attack=False, reason="DM starts tracking")


def advance(**fields):
    return op("advance_mystaria_turn", token_id="target", player_decision_complete=False,
              reason="DM advances", **fields)


def named(profile, *, status_id=None, burn=None, part=None, location=None):
    return op("set_mystaria_named_effect", token_id="target", status_id=status_id or profile,
              profile=profile, part=part, location=location, burning_next=burn, reason="DM confirms named effect")


def burn(points=150, **fields):
    return apply(points, **{"status_id": "burning", "name": "Burning", **fields})


class NamedEffectTests(unittest.TestCase):
    def engine(self, **kwargs):
        e = fixture.StatusTests().engine(**kwargs)
        send(e, adopt())
        return e

    def test_burning_first_tick_every_other_and_outgoing_receipt(self):
        e = self.engine(hp=150)
        base = send(e, burn(), named("burning", burn=1))
        p = send(e, advance(), preview=True)
        self.assertEqual(base, e.snapshot())
        self.assertEqual(67, p["mystaria_turn_effect_log"][-1]["damage"])
        s = send(e, advance())
        self.assertEqual((2, 83, 2), (s["combat"]["round"], s["tokens"][0]["hp"]["current"],
                                       current(s)["named_effect"]["burning_next"]))
        rounds, _ = e.recap(s["encounter_id"], s["revision"])
        frozen = [f for group in rounds for f in group if not f.get("live")]
        self.assertEqual(83, frozen[-1]["state"]["tokens"][0]["hp"]["current"])
        s = send(e, advance())
        self.assertEqual(83, s["tokens"][0]["hp"]["current"])
        self.assertEqual("wait", s["mystaria_turn_effect_log"][-1]["kind"])
        s = send(e, advance())
        self.assertEqual(16, s["tokens"][0]["hp"]["current"])
        p = send(e, advance(), preview=True)
        self.assertEqual(16, p["tokens"][0]["hp"]["current"])
        undo = e.undo(expected_revision=s["revision"])
        self.assertEqual(83, undo["tokens"][0]["hp"]["current"])

    def test_shimmer_absorbs_and_blocked_route_does_not_advance(self):
        e = self.engine(hp=0)
        t = e.snapshot()["tokens"][0]
        r = deepcopy(t["mystaria_resources"])
        r["shimmer"].update(state="active", current=100)
        send(e, op("set_mystaria_resources", token_id="target", resources=r, reason="Active synthetic reserve"),
             burn(50), named("burning", burn=1))
        s = send(e, advance())
        self.assertEqual(33, s["tokens"][0]["mystaria_resources"]["shimmer"]["current"])
        self.assertEqual(0, s["tokens"][0]["hp"]["current"])
        send(e, advance())
        b = e.snapshot()
        p = send(e, advance(), preview=True)
        self.assertEqual("needs_ruling", p["mystaria_turn_effect_log"][-1]["kind"])
        self.assertEqual(b["combat"], p["combat"])
        with self.assertRaises(schema.ValidationError):
            send(e, advance())
        self.assertEqual(b, e.snapshot())
        s = send(e, advance(burning_manual_note="DM adjudicated reserve exhaustion separately"))
        self.assertEqual("manual", s["mystaria_turn_effect_log"][-1]["kind"])
        self.assertEqual(33, s["tokens"][0]["mystaria_resources"]["shimmer"]["current"])

    def test_downgrade_on_victim_turn_needs_phase_and_extinguishing_prevents_tick(self):
        e = self.engine(hp=30)
        send(e, burn(120), named("burning", burn=1))
        s = send(e, edit("reduce", status_id="burning", amount=40))
        self.assertEqual(1, current(s)["severity"])
        self.assertIsNone(current(s)["named_effect"]["burning_next"])
        self.assertEqual("needs_ruling", send(e, advance(), preview=True)["mystaria_turn_effect_log"][-1]["kind"])
        s = send(e, edit("end_effect", status_id="burning"), advance())
        self.assertNotIn("mystaria_turn_effect_log", s)
        self.assertEqual(30, s["tokens"][0]["hp"]["current"])

    def test_freeze_paid_movement_uses_half_and_advanced_incapacitates(self):
        e = self.engine(hp=150)
        send(e, apply(150), named("freeze"),
             op("set_movement_policy", policy={"distance_method":"manual","ordinary_action_cost":0,"ruling":"Synthetic"}),
             op("begin_movement_turn", token_id="target", commitment="ordinary", other_actions=0,
                base={"effective_proficiency":0,"override_ft":None,"ruling":None}))
        def move(cost):
            return op("spend_movement", token_id="target", path=[{"x":5.5,"y":2.5,"z_ft":0}],
                      mode="walk", cost_ft=cost, retreat=False, ruling="Synthetic")
        with self.assertRaisesRegex(schema.ValidationError, "allowance"):
            send(e, move(20))
        s = send(e, move(15))
        self.assertEqual(2, restrictions(s["tokens"][0])["pressure_contributions"])
        s = send(e, apply(150))
        self.assertTrue(restrictions(s["tokens"][0])["incapacitated"])
        with self.assertRaisesRegex(schema.ValidationError, "Advanced Freeze"):
            send(e, move(1))
        with self.assertRaisesRegex(schema.ValidationError, "prevents ordinary"):
            send(e, op("propose_mystaria_action", token_id="target",
                       action={"id":"x","kind":"quick_attack","cost":1,"description":"Test",
                               "trigger":None,"full_channel_limit":None,"minimum_one_mp":False}))

    def test_binding_retains_actual_original_part(self):
        e = self.engine(hp=150)
        bind = {"status_id":"binding","name":"Binding"}
        send(e, apply(150, **bind), named("binding", part="leg", location="right leg"))
        with self.assertRaisesRegex(schema.ValidationError, "original actual part"):
            send(e, named("binding", part="leg", location="left leg"))
        s = send(e, apply(150, **bind), edit("reduce", status_id="binding", amount=100))
        r = restrictions(s["tokens"][0])
        self.assertEqual("right leg", r["binding_location"])
        self.assertEqual(1, r["pressure_contributions"])
        self.assertEqual(1, r["half_movement_sources"])
