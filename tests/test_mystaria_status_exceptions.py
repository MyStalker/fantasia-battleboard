"""Synthetic current Toxicity, Hex and psychic conditions, no campaign records."""
import unittest
import tempfile
from pathlib import Path
from uuid import uuid4

from battleboard import schema, dm_commands
from battleboard.engine import EncounterEngine
from battleboard.rulesets import toxicity, hex_status, psychic_status, named_status, resources
from battleboard.player_view import player_view
from battleboard.png_backup import tactical_backup
from test_mystaria_movement import tok, submit, turn, op
from test_mystaria_actions import advance


def command(family,kind,token="hero",**inputs):
    return op("update_mystaria_"+family,token_id=token,method=kind,inputs=inputs,reason="DM confirmed actual synthetic effect and ruling")
def gain(value,kind="reviewed",contribution="residual",id=None,damage=0,mode="automatic",persistent=False):
    return command("toxicity","gain",contribution=contribution,effect_id=id,name="Synthetic effect",basis={"kind":kind,"value":value},persists_sleep=persistent,damage_hp=damage,damage_mode=mode,visibility="player")
def expose(value,threshold=100,basis="points",env=False,crisis=None):
    return command("hex","expose",basis={"kind":basis,"value":value},threshold=threshold,environmental=env,crisis_id=crisis,visibility="player")
def contact(profile,amount,release=False,duration=None,source="npc",threshold=100):
    return command("psychic","contact",profile=profile,source_token_id=source,threshold=threshold,application={"amount":amount},
                   release=release,duration=duration,extended=False,visibility="player")
def dur(v,unit="rounds"):return {"unit":unit,"remaining":v}
def target(s):return s["tokens"][0]


class ExceptionTests(unittest.TestCase):
    def make(self,path=None,ruleset="mystaria",hero=True):
        state=schema.new_encounter(20,20,ruleset=ruleset)
        e=EncounterEngine.create(path,state) if path else EncounterEngine(state)
        t={**tok("hero"),"initiative":20,"hp":{"current":100,"max":100},"visibility":{"token":"player","conditions":"player"}}
        if ruleset=="mystaria":
            r=resources.blank_resources();r.update(qualifying_hero=hero,unconscious=False,knockout_count=0)
            if hero:r["shimmer"].update(current=100,max=100,state="dormant")
            r["personal_mana"].update(current=20,max=20)
            r["reserves"]=[{"id":"ley","label":"Rune","kind":"enchantment","current":5,"max":5,"visibility":"dm","show_bar":True}]
            t["mystaria_resources"]=r
        submit(e,{"type":"add_token","token":t},{"type":"add_token","token":{**tok("npc",6.5),"initiative":10}},
               {"type":"add_token","token":{**tok("other",9.5),"initiative":5}})
        turn(e)
        return e
    def test_toxicity_dynamic_threshold_and_bypass(self):
        e=self.make()
        s=submit(e,gain(100,damage=50))
        self.assertEqual(50,target(s)["hp"]["current"])
        self.assertEqual(100,target(s)["mystaria_resources"]["shimmer"]["current"])
        a=toxicity.summary(target(s))
        self.assertEqual((2,0),(a["severity"],a["end_turn_damage_unrounded"]))
        s=submit(e,op("adjust_mystaria_resource",token_id="hero",resource_id="health",delta=-10,reason="Synthetic health hit"))
        self.assertEqual(20,toxicity.summary(target(s))["end_turn_damage_unrounded"])
        before=e.snapshot()
        with self.assertRaisesRegex(schema.ValidationError,"Review actual Toxicity"):turn(e,1,"npc")
        self.assertEqual(before,e.snapshot())
        s=submit(e,command("toxicity","tick",damage_hp=20,damage_mode="automatic"))
        self.assertEqual(20,target(s)["hp"]["current"])
        self.assertEqual(100,target(s)["mystaria_resources"]["shimmer"]["current"])
        with self.assertRaisesRegex(schema.ValidationError,"already reviewed"):submit(e,command("toxicity","tick",damage_hp=0,damage_mode="manual"))
        turn(e,1,"npc")
        self.assertEqual(100,toxicity.summary(target(e.snapshot()))["residual"])
    def test_toxicity_preview_unknown_and_unsafe_knockout(self):
        e=self.make()
        before=e.snapshot()
        p=submit(e,gain(200,damage=None),preview=True)
        self.assertTrue(p["mystaria_toxicity_log"][-1]["calculation"]["awaiting_ruling"])
        self.assertEqual(before,e.snapshot())
        with self.assertRaisesRegex(schema.ValidationError,"Review actual"):submit(e,gain(200,damage=None))
        with self.assertRaisesRegex(schema.ValidationError,"knockout"):submit(e,gain(200,damage=100))
        self.assertEqual(before,e.snapshot())
        s=submit(e,gain(200,damage=100,mode="manual"))
        self.assertEqual(100,target(s)["hp"]["current"])
        self.assertEqual(200,toxicity.summary(target(s))["toxicity"])
    def test_toxicity_active_residue_cleanse_sleep_and_afterglow(self):
        e=self.make()
        submit(e,gain(40,contribution="active",id="brew1"),gain(20,contribution="active",id="brew2",persistent=True),
               gain(20,kind="actual_healing"),gain(5,kind="mana_potion"))
        s=e.snapshot();self.assertEqual(90,toxicity.summary(target(s))["toxicity"])
        s=submit(e,command("toxicity","afterglow",donor_token_id="npc",actual_mp_drained=10))
        self.assertEqual(40,toxicity.summary(target(s))["toxicity"])
        with self.assertRaisesRegex(schema.ValidationError,"once-per-target"):submit(e,command("toxicity","afterglow",donor_token_id="npc",actual_mp_drained=5))
        s=submit(e,command("toxicity","afterglow",donor_token_id="other",actual_mp_drained=2))
        self.assertEqual(10,toxicity.summary(target(s))["afterglow"])
        s=submit(e,command("toxicity","age",seconds=100))
        s=submit(e,command("toxicity","transfer_afterglow",recipient_token_id="npc"))
        self.assertEqual(0,toxicity.summary(target(s))["afterglow"])
        self.assertEqual(500,s["tokens"][1]["mystaria_toxicity"]["afterglow"]["seconds_remaining"])
        with self.assertRaisesRegex(schema.ValidationError,"newest first"):submit(e,command("toxicity","cleanse",method="purgation",effect_ids=["brew1"],budget=100))
        s=submit(e,command("toxicity","cleanse",method="bloodwash",effect_ids=["brew1"],budget=40))
        self.assertEqual(20,toxicity.summary(target(s))["active"])
        self.assertEqual(30,toxicity.summary(target(s))["residual"])
        s=submit(e,command("toxicity","rest",sleep=False))
        self.assertEqual(0,toxicity.summary(target(s))["residual"])
        s=submit(e,gain(10,contribution="active",id="brew3"),command("toxicity","rest",sleep=True))
        self.assertEqual(["brew2"],[x["id"] for x in target(s)["mystaria_toxicity"]["active"]])
    def test_hex_medical_crisis_and_thresholds(self):
        e=self.make()
        s=submit(e,expose(10,basis="particles"))
        self.assertEqual(1,target(s)["mystaria_hex"]["stage"])
        s=submit(e,expose(100))
        self.assertEqual(2,target(s)["mystaria_hex"]["stage"])
        s=submit(e,expose(200))
        self.assertEqual(3,target(s)["mystaria_hex"]["stage"])
        s=submit(e,expose(400,crisis="crisis1"))
        self.assertTrue(hex_status.coma(target(s)))
        self.assertTrue(named_status.restrictions(target(s))["incapacitated"])
        s=submit(e,command("hex","treat",quality=4),command("hex","treat",quality=2))
        self.assertEqual({"recovery":50,"transformation":50,"death":0},hex_status.summary(target(s))["crisis_chances"])
        s=submit(e,command("hex","resolve_crisis",d100=80))
        self.assertEqual("transformation",target(s)["mystaria_hex"]["crisis"]["outcome"])
        with self.assertRaisesRegex(schema.ValidationError,"already resolved"):submit(e,command("hex","resolve_crisis",d100=10))
        with self.assertRaises(schema.ValidationError):submit(e,command("hex","close_crisis",exceptional_treatment=False))
        s=submit(e,command("hex","reduce",amount=800,threshold=100))
        self.assertTrue(hex_status.coma(target(s)))
        s=submit(e,command("hex","close_crisis",exceptional_treatment=False))
        self.assertFalse(hex_status.coma(target(s)))
        self.assertEqual(100,target(s)["hp"]["current"])
        self.assertEqual(100,target(s)["mystaria_resources"]["shimmer"]["current"])
    def test_hex_environment_and_reservoir_drain(self):
        e=self.make()
        s=submit(e,command("hex","expose",basis={"kind":"ambient","tier":5,"minutes":None},threshold=100,environmental=True,crisis_id=None,visibility="dm"))
        self.assertEqual(40,target(s)["mystaria_hex"]["buildup"])
        before=e.snapshot()
        with self.assertRaisesRegex(schema.ValidationError,"already recorded"):submit(e,expose(70,basis="cloud",env=True))
        self.assertEqual(before,e.snapshot())
        s=submit(e,expose(70))
        with self.assertRaisesRegex(schema.ValidationError,"exhausted"):
            submit(e,command("hex","drain",eligible_pool_ids=["personal_mana","ley"],mana_drains=[{"resource_id":"personal_mana","amount":10}],health_damage=5,damage_mode="manual"))
        self.assertEqual(s,e.snapshot())
        s=submit(e,command("hex","drain",eligible_pool_ids=["personal_mana","ley"],mana_drains=[{"resource_id":"personal_mana","amount":20},{"resource_id":"ley","amount":5}],health_damage=5,damage_mode="manual"))
        self.assertEqual(0,target(s)["mystaria_resources"]["personal_mana"]["current"])
        self.assertEqual(0,target(s)["mystaria_resources"]["reserves"][0]["current"])
        self.assertEqual(100,target(s)["hp"]["current"])
        s=submit(e,command("hex","chronic",burden_particles=12,inoculation=2))
        self.assertEqual(110,target(s)["mystaria_hex"]["buildup"])
        self.assertEqual(12,target(s)["mystaria_hex"]["burden_particles"])
    def test_mental_buildup_release_downgrade_charm_and_sleep(self):
        e=self.make()
        s=submit(e,contact("charm",200))
        t=psychic_status.find(target(s),"charm")
        self.assertEqual((200,0),(t["buildup"],t["severity"]))
        s=submit(e,contact("charm",1,True,dur(3)))
        self.assertEqual(1,psychic_status.find(target(s),"charm")["severity"])
        self.assertFalse(psychic_status.summary(target(s))["tracks"][0]["mental_finisher_eligible"])
        s=submit(e,contact("charm",199,True,dur(3)))
        self.assertEqual(2,psychic_status.find(target(s),"charm")["severity"])
        self.assertTrue(psychic_status.summary(target(s))["tracks"][0]["mental_finisher_eligible"])
        s=submit(e,command("psychic","reduce",profile="charm",amount=1,threshold=100))
        self.assertEqual(1,psychic_status.find(target(s),"charm")["severity"])
        s=submit(e,command("psychic","break_charm",profile="charm",attacker_token_id="npc",actual_ally=False))
        self.assertEqual(0,psychic_status.find(target(s),"charm")["severity"])
        s=submit(e,contact("sleep",100,True,dur(3)))
        self.assertTrue(named_status.restrictions(target(s))["incapacitated"])
        with self.assertRaises(schema.ValidationError):submit(e,op("propose_mystaria_action",token_id="hero",action={}))
        s=submit(e,command("psychic","wake",profile="sleep"))
        self.assertFalse(named_status.restrictions(target(s))["incapacitated"])
    def test_mental_duration_confusion_d3_review_and_source_guard(self):
        e=self.make()
        with self.assertRaisesRegex(schema.ValidationError,"base duration"):
            submit(e,contact("fear",100,True,dur(3)))
        s=submit(e,contact("confusion",400,True,dur(3)))
        with self.assertRaisesRegex(schema.ValidationError,"Competing"):submit(e,contact("confusion",10,source="other"))
        s=submit(e,command("psychic","confusion",profile="confusion",action_id="synthetic",d3=1,intended_token_id="npc",alternate_token_id="other"))
        self.assertEqual("redirect_reviewed",s["mystaria_psychic_log"][-1]["confusion_outcome"])
        with self.assertRaisesRegex(schema.ValidationError,"already"):submit(e,command("psychic","confusion",profile="confusion",action_id="synthetic",d3=2,intended_token_id="npc",alternate_token_id=None))
        s=submit(e,command("psychic","elapse",profile="confusion",unit="rounds",amount=3))
        self.assertEqual(0,psychic_status.find(target(s),"confusion")["severity"])
        self.assertEqual(400,psychic_status.find(target(s),"confusion")["buildup"])
    def test_revision_redaction_and_legacy(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"ex.json";e=self.make(path);state=e.snapshot();ident=state["encounter_id"]
            args={"request_id":str(uuid4()),"expected_revision":state["revision"],"operations":[gain(50),expose(100),contact("fear",100,True,dur(1))]}
            p=dm_commands.submit(e,path,ident,{**args,"preview_only":True})
            self.assertEqual(state,e.snapshot())
            self.assertEqual(1,len(p["changes"]["status_exceptions"]))
            with self.assertRaises(schema.ValidationError):dm_commands.submit(e,path,ident,{**args,"dm_confirmed":True})
            approved={**args,"dm_confirmed":True,"preview_digest":p["preview_digest"]}
            r=dm_commands.submit(e,path,ident,approved)
            self.assertEqual(r["applied_revision"],dm_commands.submit(EncounterEngine.open(path),path,ident,approved)["applied_revision"])
            s=e.snapshot()
            recovered=tactical_backup(s)["state"]
            schema.validate_state(recovered)
            for field in ("mystaria_toxicity","mystaria_hex","mystaria_psychic"):self.assertNotIn(field,target(recovered))
            public=player_view(s,lambda _:None)
            self.assertEqual({"Hexed I","Fear I"},{c["name"] for c in public["tokens"][0]["conditions"]})
        e=self.make(ruleset="pf1e")
        with self.assertRaises(schema.ValidationError):submit(e,gain(50))

    def test_current_turn_toxicity_actual_advance_and_psychic_carried_clock(self):
        e=self.make()
        submit(e,op("begin_mystaria_action_turn",token_id="hero",prior_actions=0,prior_offensive_attack=False,reason="Synthetic adoption"))
        submit(e,gain(200,damage=0,mode="manual"),op("adjust_mystaria_resource",token_id="hero",resource_id="health",delta=-20,reason="Synthetic damage"))
        with self.assertRaisesRegex(schema.ValidationError,"Review actual Toxicity"):
            submit(e,advance("hero"))
        with self.assertRaisesRegex(schema.ValidationError,"approved excess"):
            submit(e,command("toxicity","tick",damage_hp=1,damage_mode="automatic"))
        submit(e,command("toxicity","tick",damage_hp=40,damage_mode="automatic"))
        s=submit(e,advance("hero"))
        self.assertEqual("npc",s["combat"]["turn_token_id"])
        self.assertEqual(100,target(s)["mystaria_resources"]["shimmer"]["current"])
        turn(e,2,"hero")
        submit(e,contact("fear",100))
        turn(e,None,None);turn(e,1)
        with self.assertRaisesRegex(schema.ValidationError,"carried/due"):
            submit(e,contact("fear",1))
        s=submit(e,command("psychic","clock",profile="fear",buildup_due_round=4,clear_buildup=False,end_active=False))
        self.assertFalse(psychic_status.find(target(s),"fear")["clock_review"])
