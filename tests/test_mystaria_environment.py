"""Synthetic environmental impact and persistent Buried mechanics."""
import tempfile
import unittest
from pathlib import Path
from uuid import uuid4

from battleboard import dm_commands, schema
from battleboard.engine import EncounterEngine
from battleboard.rulesets import actions, burial, environment
from battleboard.rulesets.named_status import restrictions, movement_limit
from battleboard.rulesets.resources import blank_resources
from test_mystaria_actions import op, advance, propose, transition
from test_mystaria_direct_attack import send


def target(ident="victim", **fields):
    return {"token_id":ident,"d20":15,"defense":5,"net_pressure":0,"can_check":True,
            "armor":20,"natural_raw_damage":None,"outcome":"full","debris":{"scale":"room","density":"medium"},
            "eligibility":"DM actual geometry and applicable defenses confirmed",**fields}


def specs(mode="aimed_individual", **overrides):
    natural=mode=="natural_area"
    return {"mode":mode,"fall_ft":None if natural else 250,"surface_ar":None if natural else 30,
            "object_deep_water":None if natural else False,"attack_bonus":None if natural else 5,
            "hazard_dc":20 if natural else None,"damage_mode":"automatic",
            "targets":[target(natural_raw_damage=60) if natural else target()],**overrides}


def impact(mode="aimed_individual", **fields):
    natural=mode=="natural_area"
    return op("resolve_mystaria_environmental_impact",actor_token_id=None if natural else "actor",
              action_id=None if natural else "drop",falling_token_id=None,
              inputs=specs(mode,**fields),reason="DM approved actual impact")


def apply_buried(ident="victim", h=100, **fields):
    return op("apply_mystaria_burial",token_id=ident,reason="DM confirmed actual restraint and threshold timing",
              inputs={"scale":"substantial","density":"medium","protection":"full","effective_hp":h,
                      "source":"Actual debris","visibility":"dm",**fields})


def counter(method="struggle",ident="victim",h=100,**fields):
    return op("counter_mystaria_burial",token_id=ident,reason="DM actual clearance",
              inputs={"method":method,"effective_hp":h,**fields})


class EnvironmentTests(unittest.TestCase):
    def make(self,path=None,*,hero=False,victim_hp=300):
        state=schema.new_encounter(18,13,ruleset="mystaria")
        e=EncounterEngine.create(path,state) if path else EncounterEngine(state)
        send(e,*({"type":"add_token","token":{"id":ident,"name":ident,"x":x,"y":2.5,"absolute_z_ft":0,
                  "footprint":{"w":1,"h":1},"initiative":score,"player_character":ident=="victim"}}
                 for ident,x,score in (("actor",2.5,20),("victim",4.5,10),("other",6.5,5))),
             {"type":"add_token","token":{"id":"object","name":"Synthetic debris","kind":"object",
                 "x":3.5,"y":2.5,"absolute_z_ft":30,"footprint":{"w":1,"h":1}}})
        for ident in ("victim","other"):
            r=blank_resources();r.update(qualifying_hero=hero,unconscious=False,knockout_count=0)
            if hero:r["shimmer"].update(state="dormant",current=victim_hp,max=victim_hp)
            send(e,op("set_mystaria_resources",token_id=ident,resources=r,hp={"current":victim_hp,"max":victim_hp},reason="Synthetic"))
        send(e,advance())
        return e

    def commit_drop(self,e):
        send(e,propose(ident="drop",actor="actor"),transition("committed","drop","actor"))

    def tok(self,e,ident="victim"):
        return next(t for t in e.snapshot()["tokens"] if t["id"]==ident)

    def test_aimed_bands_attack_and_no_critical(self):
        for height,mul,pen in ((10,1,0),(249.9,1,0),(250,2,-2),(509.9,2,-2),(510,4,-4)):
            math=environment.calculate(specs(fall_ft=height,targets=[target(d20=20)]),"quick_attack")
            self.assertEqual((mul,pen),(math["velocity_multiplier"],math["velocity_attack_penalty"]))
            self.assertEqual(60*mul-20,math["target_results"][0]["damage"])
            self.assertEqual(20+5-2+pen,math["target_results"][0]["check_total"])
        miss=environment.calculate(specs(targets=[target(d20=1,outcome="miss")]),"full_attack")
        self.assertEqual(0,miss["target_results"][0]["damage"])
        self.assertEqual(0,miss["target_results"][0]["burial_buildup"])
        self.assertEqual(720,miss["falling_object_fall"]["damage"])
        with self.assertRaises(schema.ValidationError):
            environment.calculate(specs(fall_ft=9.9),"quick_attack")

    def test_area_one_check_cover_escape_and_natural_magnitude(self):
        area=environment.calculate(specs("aimed_area",targets=[
            target(d20=14,defense=5,net_pressure=1,outcome="cover"),
            target("other",d20=20,defense=5,outcome="escape")]),"quick_attack")
        self.assertEqual((11,17,50,375),(area["target_results"][0]["check_defense"],
              area["target_results"][0]["check_total"],area["target_results"][0]["damage"],
              area["target_results"][0]["burial_buildup"]))
        self.assertEqual(0,area["target_results"][1]["damage"])
        natural=environment.calculate(specs("natural_area",targets=[target(d20=20,defense=5,net_pressure=3,
                 natural_raw_damage=10,outcome="full")]),None)
        self.assertEqual(19,natural["target_results"][0]["check_total"])
        self.assertFalse(natural["target_results"][0]["success"]) # natural 20 not auto success on Reflex
        self.assertEqual(0,natural["target_results"][0]["damage"])
        self.assertEqual(750,natural["target_results"][0]["burial_buildup"])
        with self.assertRaises(schema.ValidationError):
            environment.calculate(specs("natural_area",targets=[target(d20=1,defense=5,natural_raw_damage=10,outcome="cover")]),None)

    def test_area_atomic_damage_receipts_and_single_action(self):
        e=self.make();self.commit_drop(e)
        operation=impact("aimed_area",targets=[target(outcome="cover"),target("other",outcome="full")])
        operation["falling_token_id"]="object"
        before=e.snapshot();p=send(e,operation,preview=True)
        self.assertEqual(before,e.snapshot())
        self.assertEqual(2,len(p["mystaria_impact_log"][-1]["routes"]))
        s=send(e,operation)
        self.assertEqual(250,self.tok(e)["hp"]["current"])
        self.assertEqual(200,self.tok(e,"other")["hp"]["current"])
        self.assertNotIn("mystaria_statuses",self.tok(e))
        budget=actions.summary(s)["current_turn"]
        self.assertEqual(1,budget["remaining_actions"]);self.assertTrue(budget["offensive_committed"])
        with self.assertRaises(schema.ValidationError):
            send(e,operation)
        e.undo(expected_revision=s["revision"])
        self.assertEqual(300,self.tok(e)["hp"]["current"])

    def test_impact_blocked_batch_manual_and_natural_no_offensive_expense(self):
        e=self.make(victim_hp=80)
        self.commit_drop(e)
        before=e.snapshot()
        operation=impact("aimed_area",targets=[target(outcome="cover"),target("other",outcome="full")])
        p=send(e,operation,preview=True)
        self.assertTrue(p["mystaria_impact_log"][-1]["awaiting_ruling"])
        self.assertEqual(before["tokens"],p["tokens"])
        with self.assertRaises(schema.ValidationError):send(e,operation)
        self.assertEqual(before,e.snapshot())
        e=self.make()
        s=send(e,impact("natural_area",targets=[target(natural_raw_damage=10,outcome="cover")]))
        self.assertEqual(2,actions.summary(s)["current_turn"]["remaining_actions"])

    def test_buried_persistent_pressure_struggle_both_actions_and_guard_break(self):
        e=self.make(hero=True)
        send(e,apply_buried())
        t=self.tok(e);self.assertEqual(2,t["mystaria_statuses"][0]["severity"])
        self.assertIsNone(t["mystaria_statuses"][0]["buildup_due_round"])
        self.assertTrue(restrictions(t)["incapacitated"])
        send(e,advance("actor"))
        with self.assertRaises(schema.ValidationError):
            send(e,propose(actor="victim",ident="normal"))
        s=send(e,counter(action_id="struggle1",effective_str=25,player_decision_confirmed=True))
        self.assertEqual(250,self.tok(e)["mystaria_statuses"][0]["buildup"])
        s=send(e,counter(action_id="struggle2",effective_str=30,player_decision_confirmed=True))
        self.assertEqual(190,self.tok(e)["mystaria_statuses"][0]["buildup"])
        self.assertFalse(restrictions(self.tok(e))["incapacitated"])
        self.assertEqual(50,movement_limit(self.tok(e),100))
        self.assertEqual(2,restrictions(self.tok(e))["pressure_contributions"])
        self.assertEqual(0,actions.summary(s)["current_turn"]["remaining_actions"])
        with self.assertRaises(schema.ValidationError):
            send(e,counter(action_id="struggle3",effective_str=10,player_decision_confirmed=True))
        e=self.make(hero=True);send(e,apply_buried())
        send(e,op("break_mystaria_burial",token_id="victim",inputs={"player_decision_confirmed":True},reason="Hero chose status Break"))
        t=self.tok(e)
        self.assertEqual(100,t["mystaria_statuses"][0]["buildup"])
        self.assertEqual(300,t["hp"]["current"])
        self.assertEqual("broken",t["mystaria_resources"]["shimmer"]["state"])
        self.assertEqual(0,t["mystaria_resources"]["knockout_count"])

    def test_burial_counters_and_impact_break_cannot_double(self):
        e=self.make(hero=True)
        send(e,apply_buried(),counter("ally_rescue",actor_token_id="actor",action_id="rescue",player_decision_confirmed=True))
        self.assertEqual(275,self.tok(e)["mystaria_statuses"][0]["buildup"])
        with self.assertRaises(schema.ValidationError):
            send(e,counter("debris_damage",amount=10))
        send(e,counter("material_cleared",amount=180))
        self.assertEqual(0,self.tok(e)["mystaria_statuses"][0]["severity"])
        self.assertFalse(restrictions(self.tok(e))["half_movement_sources"])
        with self.assertRaises(schema.ValidationError):
            send(e,{"type":"edit_mystaria_status","token_id":"victim","status_id":"buried","kind":"clear_buildup","reason":"No free clear","dm_confirmed":True})
        e=self.make(hero=True);self.commit_drop(e)
        send(e,impact(fall_ft=510,surface_ar=100,targets=[target(d20=20)]),apply_buried())
        self.assertEqual("broken",self.tok(e)["mystaria_resources"]["shimmer"]["state"])
        with self.assertRaises(schema.ValidationError):
            send(e,op("break_mystaria_burial",token_id="victim",inputs={"player_decision_confirmed":True},reason="No second Break"))

    def test_ally_counter_shares_movement_budget_and_no_break_after_activation(self):
        e=self.make(hero=True)
        send(e,apply_buried(),op("begin_movement_turn",token_id="actor",commitment="dash",
             base={"effective_proficiency":0,"override_ft":None,"ruling":None},other_actions=0))
        s=send(e,counter("ally_rescue",actor_token_id="actor",action_id="rescue",player_decision_confirmed=True))
        self.assertEqual(0,actions.summary(s)["current_turn"]["remaining_actions"])
        self.assertEqual(1,s["mystaria_movement"]["turns"][0]["other_actions"])
        with self.assertRaises(schema.ValidationError):
            send(e,counter("ally_rescue",actor_token_id="actor",action_id="rescue2",player_decision_confirmed=True))
        e=self.make(hero=True)
        send(e,op("adjust_mystaria_resource",token_id="victim",resource_id="health",delta=-200,reason="Synthetic earlier damage"))
        self.commit_drop(e)
        send(e,impact(),apply_buried())
        self.assertEqual("active",self.tok(e)["mystaria_resources"]["shimmer"]["state"])
        with self.assertRaises(schema.ValidationError):
            send(e,op("break_mystaria_burial",token_id="victim",inputs={"player_decision_confirmed":True},reason="No second protection"))

    def test_burial_persists_across_rounds_and_health_loss_does_not_promote(self):
        e=self.make()
        send(e,apply_buried(h=200))  # actual confirmed pre-impact H
        self.assertEqual(1,self.tok(e)["mystaria_statuses"][0]["severity"])
        send(e,op("adjust_mystaria_resource",token_id="victim",resource_id="health",delta=-220,reason="Separate adjudicated health change"))
        self.assertEqual(1,self.tok(e)["mystaria_statuses"][0]["severity"])
        for _ in range(4):
            send(e,advance("actor"),advance("victim",True),advance("other"))
        self.assertEqual(5,e.snapshot()["combat"]["round"])
        track=self.tok(e)["mystaria_statuses"][0]
        self.assertEqual(300,track["buildup"]);self.assertEqual(1,track["severity"])
        self.assertIsNone(track["buildup_due_round"])
        self.assertFalse(track["clock_review"])

    def test_actual_falling_participant_not_also_struck_victim_and_no_escape_without_eligibility(self):
        e=self.make();self.commit_drop(e)
        before=e.snapshot()
        with self.assertRaises(schema.ValidationError):
            send(e,{**impact(),"falling_token_id":"victim"})
        self.assertEqual(before,e.snapshot())
        send(e,apply_buried())
        with self.assertRaises(schema.ValidationError):
            send(e,impact("aimed_area",targets=[target(outcome="escape")]))
        self.assertEqual(2,self.tok(e)["mystaria_statuses"][0]["severity"])

    def test_remote_preview_reload_and_pf_rejection(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/"synthetic.json"
            e=self.make(path);self.commit_drop(e)
            before=e.snapshot()
            args={"expected_revision":before["revision"],"request_id":str(uuid4()),"operations":[impact()]}
            p=dm_commands.submit(e,path,before["encounter_id"],{**args,"preview_only":True})
            self.assertEqual(100,p["changes"]["environmental_impacts"][0]["calculation"]["target_results"][0]["damage"])
            self.assertEqual(before,e.snapshot())
            with self.assertRaises(schema.ValidationError):
                dm_commands.submit(e,path,before["encounter_id"],{**args,"dm_confirmed":True})
            result=dm_commands.submit(e,path,before["encounter_id"],{**args,"dm_confirmed":True,"preview_digest":p["preview_digest"]})
            self.assertEqual(result["applied_revision"],e.snapshot()["revision"])
            send(e,apply_buried())
            self.assertEqual(e.snapshot(),EncounterEngine.open(path).snapshot())
        pf=EncounterEngine(schema.new_encounter(18,13,ruleset="pf1e"))
        with self.assertRaises(schema.ValidationError):send(pf,impact())
        with self.assertRaises(schema.ValidationError):send(pf,apply_buried())
