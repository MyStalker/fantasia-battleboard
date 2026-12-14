"""Synthetic deterministic sequence: exact NPC actor, receipts and PC boundary."""
import tempfile
import unittest
from pathlib import Path
from uuid import uuid4

from battleboard import npc_sequence, schema
from battleboard.engine import EncounterEngine, RevisionConflict
from battleboard.rulesets.actions import current_turn
from test_mystaria_actions import op, send, advance, propose, transition
from test_mystaria_direct_attack import inputs, set_resources


def make(path=None):
    state=schema.new_encounter(20,20,ruleset="mystaria")
    e=EncounterEngine.create(path,state) if path else EncounterEngine(state)
    send(e,*({"type":"add_token","token":{"id":ident,"name":ident,"x":x,"y":2.5,
              "absolute_z_ft":0,"footprint":{"w":1,"h":1},"initiative":score,
              "player_character":ident=="target","visibility":{"token":"player","hp":"player"}}}
             for ident,x,score in (("npc1",2.5,20),("npc2",3.5,15),("target",4.5,10))))
    send(e,set_resources(hero=False),advance())
    return e


def step(actor, *, round_number=1, advance_turn=True, operations=None):
    if operations is None:
        operations=[propose(ident="strike",actor=actor),transition("committed","strike",actor),
                    op("resolve_mystaria_direct_attack",token_id=actor,target_token_id="target",
                       action_id="strike",inputs=inputs(),damage_mode="automatic",reason="Synthetic actual rolled hit")]
    return {"actor_token_id":actor,"round":round_number,"operations":operations,
            "advance":advance_turn,"reaction_review":"DM reviewed actual targeting and no unresolved reaction"}


def args_for(e, steps):
    return {"request_id":str(uuid4()),"expected_revision":e.snapshot()["revision"],"steps":steps}


class NPCSequenceTests(unittest.TestCase):
    def setUp(self):
        root=tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.path=Path(root.name)/"synthetic.json"
        self.engine=make(self.path)
        self.base=self.engine.snapshot()
        self.identity=self.base["encounter_id"]

    def submit(self,args):
        return npc_sequence.submit(self.engine,self.path,self.identity,args)

    def test_preview_approve_retry_and_undo_one_prefix(self):
        args=args_for(self.engine,[step("npc1"),step("npc2")])
        p=self.submit({**args,"preview_only":True})
        self.assertEqual(self.base,self.engine.snapshot())
        self.assertEqual("target",p["next_boundary"]["token_id"])
        self.assertEqual(2,len(p["changes"]["direct_attacks"]))
        self.assertEqual(100,p["changes"]["tokens"][0]["after"]["hp"]["current"])
        with self.assertRaises(schema.ValidationError):
            self.submit({**args,"dm_confirmed":True})
        approved={**args,"dm_confirmed":True,"preview_digest":p["preview_digest"]}
        applied=self.submit(approved)
        self.assertEqual(self.base["revision"]+1,applied["applied_revision"])
        final=self.engine.snapshot()
        self.assertEqual("target",final["combat"]["turn_token_id"])
        self.assertEqual(100,final["tokens"][2]["hp"]["current"])
        self.assertEqual(2,len(final["mystaria_attack_log"]))
        self.assertEqual(final,EncounterEngine.open(self.path).snapshot())
        self.assertEqual(applied["applied_revision"],self.submit(approved)["applied_revision"])
        self.assertEqual(final,self.engine.snapshot())
        changed={**approved,"steps":[step("npc1")]}
        with self.assertRaisesRegex(schema.ValidationError,"different command"):
            self.submit(changed)
        reverted=self.engine.undo(expected_revision=final["revision"])
        self.assertEqual(150,reverted["tokens"][2]["hp"]["current"])
        self.assertEqual("npc1",reverted["combat"]["turn_token_id"])

    def test_pc_crossing_wrong_order_and_arbitrary_mutation_never_save(self):
        for steps in ([step("npc2")],[step("npc1"),step("npc2"),step("target",operations=[])],
                      [step("npc1",round_number=2)],
                      [step("npc1",operations=[op("adjust_mystaria_resource",token_id="target",resource_id="personal_mana",delta=-1,reason="No PC choice")])],
                      [step("npc1",operations=[{"type":"set_combat","combat":{}}])]):
            with self.subTest(steps=steps),self.assertRaises(schema.ValidationError):
                self.submit({**args_for(self.engine,steps),"preview_only":True})
            self.assertEqual(self.base,self.engine.snapshot())

    def test_planned_pause_and_no_generic_hold_release(self):
        pause=op("set_mystaria_turn_hold",token_id="npc1",hold="Player reaction required",reason="Await decision")
        with self.assertRaises(schema.ValidationError):
            self.submit({**args_for(self.engine,[step("npc1",operations=[pause]),step("npc2")]),"preview_only":True})
        args=args_for(self.engine,[step("npc1",advance_turn=False,operations=[
            propose(ident="strike",actor="npc1"),transition("committed","strike","npc1"),pause])])
        p=self.submit({**args,"preview_only":True})
        s=self.submit({**args,"dm_confirmed":True,"preview_digest":p["preview_digest"]})
        self.assertEqual("npc1",s["next_boundary"]["token_id"])
        self.assertEqual("Player reaction required",current_turn(self.engine.snapshot())["hold"])
        with self.assertRaises(schema.ValidationError):
            self.submit({**args_for(self.engine,[step("npc1",operations=[])]),"preview_only":True})
        with self.assertRaises(schema.ValidationError):
            self.submit({**args_for(self.engine,[step("npc1",advance_turn=False,operations=[{**pause,"hold":None}])]),"preview_only":True})

    def test_stale_review_and_unknown_player_flag(self):
        args=args_for(self.engine,[step("npc1")])
        p=self.submit({**args,"preview_only":True})
        send(self.engine,op("set_token_properties",token_id="npc2",properties={"name":"Changed"}))
        with self.assertRaises(RevisionConflict):
            self.submit({**args,"dm_confirmed":True,"preview_digest":p["preview_digest"]})
        state=self.engine.snapshot()
        state["tokens"][0].pop("player_character")
        unknown=EncounterEngine(state)
        with self.assertRaises(schema.ValidationError):
            npc_sequence.submit(unknown,self.path,self.identity,{**args_for(unknown,[step("npc1")]),"preview_only":True})
