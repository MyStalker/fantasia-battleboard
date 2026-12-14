"""Synthetic current-canon fall and HP knockout fixtures; no real encounter state."""
import tempfile
import unittest
from pathlib import Path
from uuid import uuid4

from battleboard import dm_commands, schema
from battleboard.engine import EncounterEngine, RevisionConflict
from battleboard.rulesets.recovery import calculate_fall
from battleboard.rulesets.resources import blank_resources
from test_mystaria_direct_attack import op, send


def fall(feet, water=False, mode="automatic"):
    return op("resolve_mystaria_fall", token_id="hero", reason="DM confirmed effective uncontrolled fall and landing",
              inputs={"uncontrolled_ft":feet,"deep_water":water,"damage_mode":mode})


def recover(healing=0,hours=0):
    return op("recover_mystaria_hp_knockout",token_id="hero",reason="DM confirmed survival, actual healing and elapsed time",
              inputs={"healing_hp":healing,"elapsed_hours":hours,"alive_confirmed":True})


def record_ko():
    return op("record_mystaria_hp_knockout",token_id="hero",reason="DM adjudicated surviving HP defeat",
              inputs={"alive_confirmed":True})


def reset():
    return op("reset_mystaria_knockout_count",token_id="hero",reason="DM confirmed qualifying long rest; other benefits separate",
              inputs={"qualifying_long_rest":True})


def hero(e):
    return e.snapshot()["tokens"][0]


class RecoveryTests(unittest.TestCase):
    def make(self, *, maximum=310,current=None,guard="dormant",reserve=None,knocks=0,conscious=False,qualifies=True,path=None):
        state=schema.new_encounter(12,12,ruleset="mystaria")
        e=EncounterEngine.create(path,state) if path else EncounterEngine(state)
        r=blank_resources()
        r.update(qualifying_hero=qualifies,knockout_count=knocks,unconscious=conscious)
        r["personal_mana"].update(current=7,max=14)
        if qualifies:
            r["shimmer"].update(current=maximum if reserve is None else reserve,max=maximum,state=guard)
        send(e,{"type":"add_token","token":{"id":"hero","name":"Synthetic Hero","x":2.5,"y":2.5,
                    "absolute_z_ft":0,"footprint":{"w":1,"h":1},"initiative":10,"conditions":["Other effect"],
                    "visibility":{"token":"player","conditions":"player"}}},
             op("set_mystaria_resources",token_id="hero",resources=r,hp={"current":maximum if current is None else current,
                                                                    "max":maximum},reason="Synthetic fixture"))
        return e

    def test_calculation_cap_water_and_rounding(self):
        for distance,water,result in ((0,False,0),(10,False,0),(11,False,3),(11.9,False,5),(510,False,1500),
                                      (10000,True,1400),(40,True,0),(50,True,20)):
            self.assertEqual(result,calculate_fall(distance,water)["damage"])
        for distance,water in ((-1,False),(float("inf"),False),(50,None),(50,1)):
            with self.assertRaises(schema.ValidationError):
                calculate_fall(distance,water)

    def test_fall_specific_break_threshold_preview_save_and_undo(self):
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/"synthetic.json"
            e=self.make(path=path)
            before=e.snapshot()
            p=send(e,fall(114),preview=True) # 312, below ordinary 317 threshold but above ordinary maximum 310
            self.assertEqual(before,e.snapshot())
            event=p["mystaria_recovery_log"][-1]
            self.assertEqual(312,event["calculation"]["damage"])
            self.assertEqual("fall_break",event["route"])
            s=send(e,fall(114))
            t=hero(e);r=t["mystaria_resources"]
            self.assertEqual(0,t["hp"]["current"])
            self.assertEqual(("broken",0,24,1,True,1,True),(r["shimmer"]["state"],r["shimmer"]["current"],
                r["break_hours_remaining"],r["knockout_count"],r["unconscious"],r["unconscious_hours_remaining"],r["hp_knockout"]))
            self.assertIn({"name":"Prone","icon":"prone"},t["conditions"])
            self.assertIn({"name":"HP knockout (unconscious and helpless)"},t["conditions"])
            self.assertEqual(7,r["personal_mana"]["current"])
            self.assertEqual(s,EncounterEngine.open(path).snapshot())
            undone=e.undo(expected_revision=s["revision"])
            self.assertEqual(before["tokens"],undone["tokens"])

    def test_safe_routing_and_ambiguous_cases(self):
        e=self.make()
        send(e,fall(114,True))
        self.assertEqual(98,hero(e)["hp"]["current"]) # water subtract after cap, 212
        e=self.make(current=30)
        send(e,fall(20))
        self.assertEqual(0,hero(e)["hp"]["current"])
        self.assertEqual("active",hero(e)["mystaria_resources"]["shimmer"]["state"])
        self.assertFalse(hero(e)["mystaria_resources"]["unconscious"])
        send(e,fall(20))
        self.assertEqual(280,hero(e)["mystaria_resources"]["shimmer"]["current"])
        for fixture,operation in ((dict(current=29),fall(20)),(dict(knocks=None),fall(114)),
                                  (dict(conscious=None),fall(114)),(dict(guard="active",current=0,reserve=30),fall(20)),
                                  (dict(guard="broken",current=30,reserve=0),fall(20)),
                                  (dict(qualifies=False,current=20),fall(20))):
            e=self.make(**fixture);before=e.snapshot()
            p=send(e,operation,preview=True)
            self.assertTrue(p["mystaria_recovery_log"][-1]["awaiting_ruling"])
            self.assertEqual(before["tokens"],p["tokens"])
            with self.assertRaises(schema.ValidationError):
                send(e,operation)
            self.assertEqual(before,e.snapshot())
            s=send(e,{**operation,"inputs":{**operation["inputs"],"damage_mode":"manual"}})
            self.assertEqual(before["tokens"],s["tokens"])
            self.assertEqual("manual",s["mystaria_recovery_log"][-1]["route"])

    def test_first_early_repeat_full_duration_and_rest(self):
        e=self.make()
        send(e,fall(114))
        with self.assertRaises(schema.ValidationError):
            send(e,op("adjust_mystaria_resource",token_id="hero",resource_id="health",delta=78,reason="Use correct recovery operation"))
        send(e,recover(77))
        self.assertTrue(hero(e)["mystaria_resources"]["unconscious"])
        self.assertEqual(77,hero(e)["hp"]["current"])
        send(e,recover(1))
        t=hero(e)
        self.assertEqual(78,t["hp"]["current"])
        self.assertFalse(t["mystaria_resources"]["unconscious"])
        self.assertEqual(["Other effect",{"name":"Prone","icon":"prone"}],t["conditions"])
        send(e,op("adjust_mystaria_resource",token_id="hero",resource_id="health",delta=-78,reason="DM adjudicated further surviving defeat"),
             record_ko())
        self.assertEqual(2,hero(e)["mystaria_resources"]["knockout_count"])
        self.assertEqual(8,hero(e)["mystaria_resources"]["unconscious_hours_remaining"])
        with self.assertRaises(schema.ValidationError):
            send(e,reset())
        send(e,recover(310,7.5))
        self.assertTrue(hero(e)["mystaria_resources"]["unconscious"])
        self.assertEqual(.5,hero(e)["mystaria_resources"]["unconscious_hours_remaining"])
        send(e,recover(0,.5))
        self.assertFalse(hero(e)["mystaria_resources"]["unconscious"])
        self.assertEqual(310,hero(e)["hp"]["current"])
        send(e,reset())
        r=hero(e)["mystaria_resources"]
        self.assertEqual((0,"broken",0,24,7),(r["knockout_count"],r["shimmer"]["state"],r["shimmer"]["current"],
                                               r["break_hours_remaining"],r["personal_mana"]["current"]))

    def test_natural_wake_floor_and_no_double_record(self):
        e=self.make(maximum=101)
        send(e,fall(44))
        self.assertTrue(hero(e)["mystaria_resources"]["hp_knockout"])
        with self.assertRaises(schema.ValidationError):
            send(e,record_ko())
        send(e,recover(0,1))
        self.assertEqual(11,hero(e)["hp"]["current"])
        e=self.make(maximum=101)
        send(e,fall(44),recover(17,1))
        self.assertEqual(17,hero(e)["hp"]["current"])
        e=self.make(current=0,guard="active",reserve=100)
        with self.assertRaises(schema.ValidationError):
            send(e,record_ko())
        e=self.make(conscious=True)
        with self.assertRaises(schema.ValidationError):
            send(e,recover(0,1)) # untracked unrelated unconsciousness

    def test_knockout_blocks_paid_movement_and_action(self):
        e=self.make()
        send(e,op("advance_mystaria_turn", token_id=None,player_decision_complete=False,reason="DM start"),fall(114))
        with self.assertRaisesRegex(schema.ValidationError,"unconscious"):
            send(e,op("begin_movement_turn",token_id="hero",commitment="dash",
                    base={"effective_proficiency":0,"override_ft":None,"ruling":None},other_actions=0))
        with self.assertRaisesRegex(schema.ValidationError,"unconscious"):
            send(e,op("propose_mystaria_action",token_id="hero",action={"id":"strike","kind":"quick_attack","cost":1,
            "description":"Test","trigger":None,"full_channel_limit":None,"minimum_one_mp":False}))

    def test_remote_preview_digest_revision_and_pf_reject(self):
        with tempfile.TemporaryDirectory() as root:
            path=Path(root)/"mystaria.json"
            e=self.make(path=path);s=e.snapshot()
            args={"request_id":str(uuid4()),"expected_revision":s["revision"],"operations":[fall(114)]}
            preview=dm_commands.submit(e,path,s["encounter_id"],{**args,"preview_only":True})
            self.assertEqual("fall_break",preview["changes"]["recovery_events"][0]["route"])
            self.assertEqual(s,e.snapshot())
            with self.assertRaises(schema.ValidationError):
                dm_commands.submit(e,path,s["encounter_id"],{**args,"dm_confirmed":True})
            approved={**args,"dm_confirmed":True,"preview_digest":preview["preview_digest"]}
            applied=dm_commands.submit(e,path,s["encounter_id"],approved)
            replay=dm_commands.submit(e,path,s["encounter_id"],approved)
            self.assertEqual(applied["applied_revision"],replay["applied_revision"])
            self.assertEqual(1,hero(e)["mystaria_resources"]["knockout_count"])
            self.assertEqual(1,len(e.snapshot()["mystaria_recovery_log"]))
            page=e.journal_page(s["encounter_id"],e.snapshot()["revision"],s["revision"])
            self.assertEqual("fall_break",page["events"][0]["changes"]["recovery_events"][0]["route"])
            with self.assertRaises(RevisionConflict):
                dm_commands.submit(e,path,s["encounter_id"],{**args,"request_id":str(uuid4()),"preview_only":True})
        pf=EncounterEngine(schema.new_encounter(12,12,ruleset="pf1e"))
        with self.assertRaises(schema.ValidationError):
            send(pf,fall(114))
