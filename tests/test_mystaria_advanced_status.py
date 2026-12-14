"""Synthetic reviewed HP/d20 Erosion, Lightning and Sonic cases."""
import tempfile
import unittest
from pathlib import Path
from uuid import uuid4

from battleboard import schema, dm_commands
from battleboard.engine import EncounterEngine
from battleboard.rulesets import advanced_status as adv, actions, movement, named_status
from battleboard.rulesets.resources import blank_resources
from battleboard.player_view import player_view
from test_mystaria_movement import tok, submit, turn, configure, begin, move, op
from test_mystaria_actions import propose, advance


def effect(profile,amount=100,application=None,token="hero",visibility="dm"):
    return command("apply",token=token,profile=profile,application=application or {"amount":amount},
                   source="Synthetic lawful qualifying contact",visibility=visibility)

def command(method,token="hero",**inputs):
    return op("update_mystaria_advanced_status",token_id=token,method=method,inputs=inputs,reason="DM reviewed actual status consequence and timing")

def review(profile,mode,action_id=None,token="hero"):
    return command("review_turn",token=token,profile=profile,mode=mode,action_id=action_id)

def track(s,profile,token="hero"):
    return adv.find(next(t for t in s["tokens"] if t["id"]==token),profile)

def target(s):
    return next(t for t in s["tokens"] if t["id"]=="hero")


class AdvancedStatusTests(unittest.TestCase):
    def make(self,path=None,ruleset="mystaria"):
        state=schema.new_encounter(20,20,ruleset=ruleset)
        e=EncounterEngine.create(path,state) if path else EncounterEngine(state)
        a={**tok("hero"),"initiative":20,"hp":{"current":100,"max":100},"visibility":{"token":"player","conditions":"player"}}
        if ruleset=="mystaria":
            r=blank_resources();r.update(qualifying_hero=False,unconscious=False,knockout_count=0)
            a["mystaria_resources"]=r
            a["mystaria_stats"]={"energy_resistance":101}
        submit(e,{"type":"add_token","token":a},{"type":"add_token","token":{**tok("npc",8.5),"initiative":10}})
        turn(e)
        return e

    def adopt(self,e,prior=0):
        return submit(e,op("begin_mystaria_action_turn",token_id="hero",prior_actions=prior,prior_offensive_attack=False,reason="Synthetic adoption"))

    def test_erosion_reference_without_overwriting_base_and_reduction(self):
        e=self.make();s=submit(e,effect("erosion",100))
        self.assertEqual(1,track(s,"erosion")["severity"])
        self.assertEqual(75.75,adv.summary(target(s))["er_unrounded_reference"])
        s=submit(e,effect("erosion",100))
        self.assertEqual(50.5,adv.summary(target(s))["er_unrounded_reference"])
        self.assertEqual(101,target(s)["mystaria_stats"]["energy_resistance"])
        s=submit(e,command("reduce",profile="erosion",amount=110))
        self.assertEqual(0,track(s,"erosion")["severity"])
        self.assertEqual(101,adv.summary(target(s))["er_unrounded_reference"])

    def test_atomic_transfer_to_freeze_and_lightning(self):
        e=self.make()
        submit(e,effect("erosion",100))
        s=submit(e,command("transfer",destination="freeze",delivered_buildup=30,source="Reviewed qualifying pure Freeze",visibility="dm",base_er=101))
        self.assertIsNone(track(s,"erosion"))
        freeze=next(t for t in target(s)["mystaria_statuses"] if t["id"]=="freeze")
        self.assertEqual(130,freeze["buildup"])
        self.assertEqual("freeze",freeze["named_effect"]["profile"])
        receipt=next(evt["transfer"] for evt in s["mystaria_status_log"] if "transfer" in evt)
        self.assertEqual((100,30,130,75.75),(receipt["transferred"],receipt["delivered_before_transfer"],receipt["combined"],receipt["er_unrounded_reference"]))
        e=self.make()
        submit(e,effect("erosion",110),effect("lightning",110))
        before=e.snapshot()
        with self.assertRaisesRegex(schema.ValidationError,"Reapplication"):
            submit(e,command("transfer",destination="lightning",delivered_buildup=30,source="Reviewed status",visibility="dm",base_er=None))
        self.assertEqual(before,e.snapshot())
        e=self.make()
        submit(e,effect("erosion",80))
        s=submit(e,command("transfer",destination="lightning",delivered_buildup=30,source="Reviewed status",visibility="dm",base_er=None))
        self.assertIsNone(track(s,"erosion"))
        self.assertEqual((1,0,3),(track(s,"lightning")["severity"],track(s,"lightning")["buildup"],track(s,"lightning")["advanced_effect"]["turns_remaining"]))

    def test_lightning_loss_budget_and_three_reviewed_turns(self):
        e=self.make();configure(e);self.adopt(e)
        s=submit(e,effect("lightning",100))
        self.assertEqual((0,1,3),(track(s,"lightning")["buildup"],track(s,"lightning")["severity"],track(s,"lightning")["advanced_effect"]["turns_remaining"]))
        before=e.snapshot()
        with self.assertRaisesRegex(schema.ValidationError,"Review Lightning"):begin(e)
        with self.assertRaisesRegex(schema.ValidationError,"Review Lightning"):submit(e,propose(actor="hero"))
        with self.assertRaisesRegex(schema.ValidationError,"Review Lightning"):turn(e,1,"npc")
        self.assertEqual(before,e.snapshot())
        s=submit(e,review("lightning","loss","lost-action"))
        self.assertEqual(1,actions.summary(s)["current_turn"]["remaining_actions"])
        self.assertEqual("status_forfeit",actions.current_turn(s)["actions"][0]["kind"])
        with self.assertRaisesRegex(schema.ValidationError,"already been reviewed"):submit(e,review("lightning","loss","lost-again"))
        with self.assertRaisesRegex(schema.ValidationError,"Not enough actions"):submit(e,propose(kind="full_attack",actor="hero"))
        s=begin(e,commitment="dash",other=1)
        self.assertEqual(0,actions.summary(s)["current_turn"]["remaining_actions"])
        self.assertEqual(1,movement.current_turn(s)["other_actions"])
        turn(e,1,"npc");turn(e,2,"hero")
        self.assertEqual(2,track(e.snapshot(),"lightning")["advanced_effect"]["turns_remaining"])
        submit(e,review("lightning","no_loss"))
        turn(e,2,"npc");turn(e,3,"hero")
        submit(e,review("lightning","no_loss"))
        s=turn(e,3,"npc")
        self.assertEqual((0,0),(track(s,"lightning")["severity"],track(s,"lightning")["advanced_effect"]["turns_remaining"]))

    def test_lightning_advanced_stun_and_manual_paralysis(self):
        e=self.make();self.adopt(e)
        submit(e,effect("lightning",200))
        with self.assertRaises(schema.ValidationError):submit(e,review("lightning","manual"))
        s=submit(e,review("lightning","blocked"))
        self.assertTrue(named_status.restrictions(target(s))["incapacitated"])
        with self.assertRaisesRegex(schema.ValidationError,"incapacitation"):submit(e,propose(actor="hero"))
        turn(e,1,"npc");turn(e,2,"hero")
        s=submit(e,review("lightning","manual"))
        self.assertFalse(named_status.restrictions(target(s))["incapacitated"])
        turn(e,2,"npc");turn(e,3,"hero")
        submit(e,review("lightning","blocked"))
        s=turn(e,3,"npc")
        self.assertEqual(0,track(s,"lightning")["advanced_effect"]["turns_remaining"])

    def test_defer_revisit_and_standard_loss_required(self):
        e=self.make();self.adopt(e)
        submit(e,effect("lightning",100),review("lightning","defer"))
        turn(e,1,"npc");turn(e,2,"hero")
        self.assertEqual(3,track(e.snapshot(),"lightning")["advanced_effect"]["turns_remaining"])
        submit(e,review("lightning","no_loss"))
        turn(e,2,"npc");turn(e,3,"hero")
        submit(e,review("lightning","no_loss"))
        turn(e,3,"npc");turn(e,4,"hero")
        with self.assertRaisesRegex(schema.ValidationError,"must record"):submit(e,review("lightning","no_loss"))
        with self.assertRaisesRegex(schema.ValidationError,"prior recorded"):submit(e,review("lightning","loss_manual"))
        submit(e,review("lightning","loss","late-loss"))
        s=turn(e,4,"npc")
        self.assertEqual(0,track(s,"lightning")["severity"])
        turn(e,2,"hero")
        self.assertEqual(0,track(e.snapshot(),"lightning")["advanced_effect"]["turns_remaining"])

    def test_sonic_threshold_pressure_stun_deafened_healing(self):
        e=self.make();self.adopt(e)
        s=submit(e,effect("sonic",49,visibility="player"))
        self.assertFalse(adv.sensor_state(target(s)))
        s=submit(e,effect("sonic",1,visibility="player"))
        self.assertTrue(adv.sensor_state(target(s)))
        self.assertEqual(0,named_status.restrictions(target(s))["pressure_contributions"])
        s=submit(e,effect("sonic",50,visibility="player"))
        self.assertEqual(2,named_status.restrictions(target(s))["pressure_contributions"])
        s=submit(e,effect("sonic",application={"power":200/3,"delivery":"pure","incapacitating":True,"critical":False},visibility="player"))
        self.assertEqual(2,track(s,"sonic")["severity"])
        self.assertTrue(track(s,"sonic")["advanced_effect"]["deafened"])
        self.assertEqual("Deafened",player_view(s,lambda _:None)["tokens"][0]["conditions"][0]["name"])
        with self.assertRaisesRegex(schema.ValidationError,"Deafened"):submit(e,effect("sonic",10))
        s=submit(e,review("sonic","blocked"))
        self.assertTrue(named_status.restrictions(target(s))["incapacitated"])
        s=turn(e,1,"npc")
        self.assertEqual(0,track(s,"sonic")["advanced_effect"]["turns_remaining"])
        self.assertTrue(track(s,"sonic")["advanced_effect"]["deafened"])
        self.assertFalse(named_status.restrictions(target(s))["incapacitated"])
        s=submit(e,command("clear_buildup",profile="sonic"))
        self.assertFalse(adv.sensor_state(target(s)))
        self.assertEqual(2,named_status.restrictions(target(s))["pressure_contributions"])
        with self.assertRaisesRegex(schema.ValidationError,"magical healing"):submit(e,command("end_effect",profile="sonic"))
        s=submit(e,command("heal_sonic",profile="sonic",remaining_buildup=0,stun_resolution="end"))
        self.assertFalse(track(s,"sonic")["advanced_effect"]["deafened"])
        self.assertEqual(0,named_status.restrictions(target(s))["pressure_contributions"])

    def test_heal_before_stun_preserves_reviewed_stun_and_power_validation(self):
        e=self.make()
        with self.assertRaisesRegex(schema.ValidationError,"half Power"):submit(e,effect("sonic",application={"power":50,"delivery":"pure","incapacitating":False,"critical":False}))
        submit(e,effect("sonic",200))
        s=submit(e,command("heal_sonic",profile="sonic",remaining_buildup=0,stun_resolution="preserve"))
        self.assertFalse(track(s,"sonic")["advanced_effect"]["deafened"])
        self.assertEqual(1,track(s,"sonic")["advanced_effect"]["turns_remaining"])
        submit(e,review("sonic","blocked"))
        s=turn(e,1,"npc")
        self.assertEqual(0,track(s,"sonic")["severity"])

    def test_generic_guard_revision_and_pf(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"advanced.json"
            e=self.make(path);state=e.snapshot();ident=state["encounter_id"]
            args={"request_id":str(uuid4()),"expected_revision":state["revision"],"operations":[effect("erosion",100)]}
            p=dm_commands.submit(e,path,ident,{**args,"preview_only":True})
            self.assertEqual(.75,p["changes"]["advanced_statuses"][0]["after"]["erosion_er_multiplier"])
            self.assertEqual(state,e.snapshot())
            with self.assertRaises(schema.ValidationError):dm_commands.submit(e,path,ident,{**args,"dm_confirmed":True})
            command_args={**args,"dm_confirmed":True,"preview_digest":p["preview_digest"]}
            result=dm_commands.submit(e,path,ident,command_args)
            again=dm_commands.submit(EncounterEngine.open(path),path,ident,command_args)
            self.assertEqual(result["applied_revision"],again["applied_revision"])
            s=e.snapshot()
            with self.assertRaisesRegex(schema.ValidationError,"managed status"):
                submit(e,{"type":"edit_mystaria_status","dm_confirmed":True,"token_id":"hero","status_id":"erosion","kind":"remove","reason":"Bypass attempt"})
            self.assertEqual(s,e.snapshot())
            u=e.undo(expected_revision=s["revision"]);self.assertIsNone(track(u,"erosion"))
            r=e.redo(expected_revision=u["revision"]);self.assertIsNotNone(track(r,"erosion"))
        e=self.make(ruleset="pf1e")
        with self.assertRaises(schema.ValidationError):submit(e,effect("erosion",100))

    def test_actual_advance_and_npc_prefix_guard(self):
        from battleboard.npc_sequence import compile_steps
        e=self.make();self.adopt(e)
        submit(e,effect("sonic",200))
        before=e.snapshot()
        with self.assertRaisesRegex(schema.ValidationError,"Review Sonic"):submit(e,advance("hero"))
        self.assertEqual(before,e.snapshot())
        submit(e,review("sonic","blocked"))
        s=submit(e,advance("hero"))
        self.assertEqual("npc",s["combat"]["turn_token_id"])
        self.assertEqual(0,track(s,"sonic")["advanced_effect"]["turns_remaining"])
        step={"actor_token_id":"hero","round":1,"operations":[review("sonic","blocked")],"advance":True,"reaction_review":"Synthetic review"}
        compiled=compile_steps([step])
        self.assertEqual("update_mystaria_advanced_status",compiled[1]["type"])
        with self.assertRaises(schema.ValidationError):compile_steps([{**step,"operations":[effect("sonic",20)]}])
        with self.assertRaises(schema.ValidationError):compile_steps([{**step,"operations":[review("sonic","blocked",token="npc")]}])

    def test_already_classified_actual_forfeiture_not_double_charged(self):
        e=self.make();self.adopt(e,prior=1)
        submit(e,effect("lightning",100))
        s=submit(e,review("lightning","loss_manual"))
        self.assertEqual(1,actions.summary(s)["current_turn"]["remaining_actions"])
        self.assertEqual([],actions.current_turn(s)["actions"])
        self.assertTrue(track(s,"lightning")["advanced_effect"]["loss_recorded"])

    def test_explicit_manual_reconciliation_preserves_status_and_budget(self):
        e=self.make();self.adopt(e)
        submit(e,effect("lightning",100),review("lightning","loss","actual-loss"))
        s=submit(e,command("manualize",profile="lightning",manual_effect="DM exceptional reviewed remaining Lightning and action timing",active_due_round=4))
        self.assertIsNone(track(s,"lightning"))
        t=target(s)["mystaria_statuses"][0]
        self.assertEqual(("custom",1,0,4),(t["mode"],t["severity"],t["buildup"],t["active_due_round"]))
        self.assertEqual(1,actions.summary(s)["current_turn"]["remaining_actions"])
        s=submit(e,{"type":"edit_mystaria_status","token_id":"hero","status_id":"lightning","kind":"set_visibility","visibility":"player","reason":"DM explicit manual status","dm_confirmed":True})
        self.assertEqual("player",target(s)["mystaria_statuses"][0]["visibility"])
