"""Synthetic ordered revision journal, recovery gaps and confirmed local handoff."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from battleboard import event_journal, handoff, npc_sequence, schema
from battleboard.engine import EncounterEngine, RevisionConflict
from test_mystaria_actions import op, send, advance
from test_mystaria_npc_sequence import make, step, args_for


class JournalTests(unittest.TestCase):
    def setUp(self):
        root=tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.path=Path(root.name)/"synthetic.json"
        self.engine=make(self.path)
        self.identity=self.engine.snapshot()["encounter_id"]
        self.initial=self.engine.snapshot()["revision"]

    def execute(self):
        args=args_for(self.engine,[step("npc1"),step("npc2")])
        p=npc_sequence.submit(self.engine,self.path,self.identity,{**args,"preview_only":True})
        approved={**args,"dm_confirmed":True,"preview_digest":p["preview_digest"]}
        result=npc_sequence.submit(self.engine,self.path,self.identity,approved)
        return result,approved

    def page(self,after=0,limit=10):
        return self.engine.journal_page(self.identity,self.engine.snapshot()["revision"],after,limit)

    def test_commit_and_undo_redo_keep_order_and_immutable_receipts(self):
        before=self.page()
        args=args_for(self.engine,[step("npc1"),step("npc2")])
        npc_sequence.submit(self.engine,self.path,self.identity,{**args,"preview_only":True})
        self.assertEqual(before,self.page())
        result,approved=self.execute()
        events=self.page(self.initial)["events"]
        self.assertEqual(1,len(events))
        entry=events[0]
        self.assertEqual(result["changes"],entry["changes"])
        self.assertEqual(["npc1","npc2"],[o["token_id"] for o in entry["operations"] if o["type"]=="assert_mystaria_npc_step"])
        self.assertEqual(2,len(entry["changes"]["direct_attacks"]))
        self.engine.undo(expected_revision=result["applied_revision"])
        self.engine.redo(expected_revision=self.engine.snapshot()["revision"])
        journal=self.page(self.initial)
        self.assertEqual(["batch","undo","redo"],[e["type"] for e in journal["events"]])
        self.assertEqual(entry,journal["events"][0])
        self.assertTrue(journal["complete"])
        self.assertEqual(self.initial,journal["events"][1]["restored_revision"])
        self.assertEqual(result["changes"],npc_sequence.submit(self.engine,self.path,self.identity,approved)["changes"])
        reopened=EncounterEngine.open(self.path)
        self.assertEqual(journal,reopened.journal_page(self.identity,reopened.snapshot()["revision"],self.initial))
        first=self.page(0,1)
        self.assertTrue(first["has_more"])
        self.assertEqual(1,first["next_after_revision"])

    def test_recover_gap_and_old_save_gap(self):
        self.execute()
        self.path.write_text("synthetic corruption")
        recovered=EncounterEngine.recover(self.path)
        page=recovered.journal_page(self.identity,recovered.snapshot()["revision"],self.initial)
        self.assertFalse(page["complete"])
        self.assertEqual("recover",page["events"][-1]["type"])
        self.assertTrue(page["gaps"])
        self.assertEqual(page,recovered.journal_page(self.identity,recovered.snapshot()["revision"],self.initial))
        old=schema.new_encounter(10,10,ruleset="mystaria");old["revision"]=7
        e=EncounterEngine(old)
        self.assertFalse(e.journal_page(old["encounter_id"],7,0)["complete"])
        self.assertTrue(e.journal_page(old["encounter_id"],7,7)["complete"])

    def test_retention_explicit_gap(self):
        with patch.object(event_journal,"MAX_ENTRIES",2):
            for i in range(3):
                send(self.engine,op("set_token_properties",token_id="npc1",properties={"name":f"NPC {i}"}))
            page=self.page()
            self.assertFalse(page["complete"])
            self.assertEqual(2,len(page["events"]))
            self.assertTrue(self.page(page["earliest_cursor"])["complete"])

    def test_handoff_requires_review_persists_confirmed_cursor_and_retries(self):
        with self.assertRaises(schema.ValidationError):
            handoff.submit(self.engine,self.path,self.identity,{"expected_revision":self.initial,"after_revision":0})
        result,_=self.execute()
        expected=result["applied_revision"]
        args={"expected_revision":expected,"after_revision":0}
        preview=handoff.submit(self.engine,self.path,self.identity,args)
        self.assertEqual("preview",preview["status"])
        self.assertEqual("target",preview["document"]["combat"]["turn_token_id"])
        self.assertEqual(2,len(preview["document"]["events"][-1]["changes"]["direct_attacks"]))
        path=self.path.with_name(self.path.name+".handoff.json")
        self.assertFalse(path.exists())
        with self.assertRaises(schema.ValidationError):
            handoff.submit(self.engine,self.path,self.identity,{**args,"preview_only":False,"dm_confirmed":True})
        approved={**args,"preview_only":False,"dm_confirmed":True,"preview_digest":preview["preview_digest"]}
        confirmed=handoff.submit(self.engine,self.path,self.identity,approved)
        self.assertEqual("confirmed",confirmed["status"])
        self.assertEqual(expected,self.engine.snapshot()["revision"])
        self.assertEqual(confirmed,handoff.submit(self.engine,self.path,self.identity,approved))
        reopened=EncounterEngine.open(self.path)
        self.assertEqual(confirmed,handoff.submit(reopened,self.path,self.identity,approved))
        send(self.engine,op("set_token_properties",token_id="npc1",properties={"name":"Changed"}))
        with self.assertRaises(schema.ValidationError):
            handoff.submit(self.engine,self.path,self.identity,{"expected_revision":expected+1,"after_revision":0})
        following=handoff.submit(self.engine,self.path,self.identity,{"expected_revision":expected+1,"after_revision":expected})
        self.assertEqual(confirmed["handoff_id"],following["document"]["previous_handoff_id"])
        self.assertEqual(1,len(following["document"]["events"]))

    def test_receipt_extends_beyond_old_bounded_history(self):
        with patch("battleboard.engine.HISTORY_LIMIT",2):
            result,approved=self.execute()
            for i in range(3):
                send(self.engine,op("set_token_properties",token_id="npc1",properties={"name":f"Changed {i}"}))
            self.assertFalse(any(e.get("request_id")=="bridge-"+approved["request_id"] for e in self.engine.history()))
            receipt = self.engine.request_receipt("bridge-" + approved["request_id"])
            self.assertEqual(result["applied_revision"], receipt["revision"])
            self.assertEqual({"request_id", "revision", "bridge_digest"}, set(receipt))
            receipt["revision"] = 0
            self.assertEqual(result["applied_revision"], self.engine.request_receipt("bridge-" + approved["request_id"])["revision"])
            self.assertIsNone(self.engine.request_receipt("not-a-recorded-request"))
            # Retrying via the command route must not clone the full journal.
            with patch.object(self.engine, "request_history", side_effect=AssertionError("full history copied")):
                self.assertEqual(result["changes"], npc_sequence.submit(self.engine,self.path,self.identity,approved)["changes"])
            self.assertEqual(result["changes"],npc_sequence.submit(self.engine,self.path,self.identity,approved)["changes"])
            self.assertEqual(100,self.engine.snapshot()["tokens"][2]["hp"]["current"])

    def test_handoff_refuses_incomplete_history(self):
        state=schema.new_encounter(10,10,ruleset="mystaria");state["revision"]=9
        e=EncounterEngine(state)
        result=handoff.submit(e,self.path.with_name("old.json"),state["encounter_id"],
                              {"expected_revision":9,"after_revision":0})
        self.assertEqual("incomplete",result["status"])
        self.assertNotIn("preview_digest",result)
