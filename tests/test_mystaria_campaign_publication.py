"""Synthetic immutable campaign publication packages; no real GitHub writes."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from battleboard import campaign_publication as publication, handoff, npc_sequence, schema
from battleboard.engine import EncounterEngine
from battleboard.storage import SaveConflict
from test_mystaria_actions import op, send
from test_mystaria_npc_sequence import make, step, args_for


DEST = "MyStalker/mystaria-slate-handoffs"  # synthetic fixture; no repo creation or access


class PublicationTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name)/"synthetic.json"
        self.engine=make(self.path)
        self.identity=self.engine.snapshot()["encounter_id"]
        self.binding=publication.configure(self.engine,self.path,"slate",self.identity,DEST)

    def confirm(self,after=0):
        args={"expected_revision":self.engine.snapshot()["revision"],"after_revision":after}
        preview=handoff.submit(self.engine,self.path,self.identity,args)
        confirmed=handoff.submit(self.engine,self.path,self.identity,{**args,"preview_only":False,
            "dm_confirmed":True,"preview_digest":preview["preview_digest"]})
        return preview,confirmed

    def first(self):
        args=args_for(self.engine,[step("npc1"),step("npc2")])
        p=npc_sequence.submit(self.engine,self.path,self.identity,{**args,"preview_only":True})
        npc_sequence.submit(self.engine,self.path,self.identity,{**args,"dm_confirmed":True,"preview_digest":p["preview_digest"]})
        return self.confirm()

    def prepare(self,**args):
        return publication.submit(self.engine,self.path,self.identity,self.binding,args)

    def ack(self,manifest,**changes):
        return publication.submit(self.engine,self.path,self.identity,self.binding,
            {"handoff_id":manifest["handoff_id"],"publication_id":manifest["publication_id"],
             "verified_blob_sha":manifest["blob_sha"],"verified_commit":"a"*40,"verified_repository_visibility":"private","dm_confirmed":True,**changes},
            acknowledge=True)

    def test_exact_create_only_package_and_readback(self):
        preview,first=self.first()
        before=self.engine.snapshot()
        compact=self.prepare()
        self.assertEqual("ready_for_review",compact["status"])
        self.assertNotIn("content",compact)
        p=self.prepare(include_content=True)
        m=p["manifest"]
        self.assertEqual(compact["manifest"],m)
        self.assertEqual(DEST,m["repository_full_name"])
        self.assertEqual("private",m["required_repository_visibility"])
        self.assertEqual("main",m["branch"])
        self.assertEqual(f"campaigns/slate/encounters/battleboard/{self.identity}/{first['handoff_id']}.md",m["path"])
        self.assertEqual(preview["preview_digest"],m["document_digest"])
        self.assertEqual(publication.git_blob_sha(p["content"].encode()),m["blob_sha"])
        exact=json.loads(p["content"].split("```json\n")[1].split("\n```")[0])
        self.assertEqual(preview["document"],exact["document"])
        self.assertIn("not a confirmed narration",p["content"])
        # Synthetic GitHub create-only file store with read-back: no network.
        remote={}
        remote[(m["repository_full_name"],m["branch"],m["path"])]=p["content"].encode()
        got=remote[(m["repository_full_name"],m["branch"],m["path"])]
        verified=publication.git_blob_sha(got)
        self.assertEqual(m["blob_sha"],verified)
        for change in ({"verified_blob_sha":"b"*40},{"publication_id":"c"*64},{"dm_confirmed":False},{"verified_repository_visibility":"public"}):
            with self.subTest(change=change),self.assertRaises(schema.ValidationError):
                self.ack(m,**change)
        receipt=self.ack(m,verified_blob_sha=verified)
        self.assertEqual("client_readback_reported",receipt["status"])
        self.engine=EncounterEngine.open(self.path)
        self.assertEqual(receipt,self.ack(m,verified_commit="b"*40))
        self.assertEqual(receipt["receipt"],self.prepare()["receipt"])
        self.assertEqual(before,self.engine.snapshot())

    def test_archive_previous_and_reopen_after_later_confirmation(self):
        original,first=self.first()
        p=self.prepare(include_content=True)
        cursor=first["through_revision"]
        send(self.engine,op("set_token_properties",token_id="npc1",properties={"name":"Synthetic correction"}))
        _,second=self.confirm(cursor)
        self.assertNotEqual(first["handoff_id"],second["handoff_id"])
        self.assertTrue(handoff.archive_path(self.path,first["handoff_id"]).is_file())
        self.engine=EncounterEngine.open(self.path)
        q=self.prepare(handoff_id=first["handoff_id"],include_content=True)
        self.assertEqual(p,q)
        self.assertEqual(first,handoff.submit(self.engine,self.path,self.identity,
            {"expected_revision":first["through_revision"],"after_revision":0,"preview_only":False,
             "dm_confirmed":True,"preview_digest":original["preview_digest"]}))
        latest=self.prepare()["manifest"]
        self.assertEqual(first["handoff_id"],latest["previous_handoff_id"])
        self.assertEqual(cursor,latest["after_revision"])
        self.assertEqual(second["handoff_id"],latest["handoff_id"])
        self.assertEqual("client_readback_reported",self.ack(q["manifest"])["status"])

    def test_archive_failure_preserves_latest_pointer(self):
        _,first=self.first()
        cursor=first["through_revision"]
        before=handoff.read_confirmed(self.path,self.identity)
        send(self.engine,op("set_token_properties",token_id="npc1",properties={"name":"Synthetic correction"}))
        args={"expected_revision":self.engine.snapshot()["revision"],"after_revision":cursor}
        p=handoff.submit(self.engine,self.path,self.identity,args)
        approved={**args,"preview_only":False,"dm_confirmed":True,"preview_digest":p["preview_digest"]}
        with patch("battleboard.handoff.archive_previous",side_effect=SaveConflict("Archive failure")):
            with self.assertRaises(SaveConflict):
                handoff.submit(self.engine,self.path,self.identity,approved)
        self.assertEqual(before,handoff.read_confirmed(self.path,self.identity))
        result=handoff.submit(self.engine,self.path,self.identity,approved)
        self.assertEqual("confirmed",result["status"])
        self.assertEqual(before,handoff.read_confirmed(self.path,self.identity,first["handoff_id"]))

    def test_no_implicit_binding_no_cross_campaign_or_scope(self):
        self.assertIsNone(publication.configure(self.engine,self.path,None,None))
        self.assertEqual(self.binding,publication.configure(self.engine,self.path,"slate",self.identity,DEST))
        for campaign,ident in (("portia",self.identity),("slate_dm",self.identity),("slate",str(uuid4()))):
            with self.subTest(campaign=campaign,identity=ident),self.assertRaises(schema.ValidationError):
                publication.configure(self.engine,self.path,campaign,ident,DEST)
        for wrong_repo in ("MyStalker/mystaria-codex","MyStalker/fantasia-campaign","MyStalker/personal-todo","other/mystaria-slate-test"):
            with self.subTest(repository=wrong_repo),self.assertRaises(schema.ValidationError):
                publication.configure(self.engine,self.path,"slate",self.identity,wrong_repo)
        with self.assertRaises(schema.ValidationError):
            publication.configure(self.engine,self.path,"slate",self.identity,"MyStalker/mystaria-slate-other")
        with self.assertRaises(schema.ValidationError):
            publication.submit(self.engine,self.path,self.identity,None,{})
        with self.assertRaises(schema.ValidationError):
            publication.submit(self.engine,self.path,str(uuid4()),self.binding,{})
        with self.assertRaises(schema.ValidationError):
            self.prepare()
        self.first()
        for extra in ({"repository_full_name":"MyStalker/fantasia-campaign"},{"path":"campaigns/slate_dm/secret.md"},
                      {"handoff_id":None},{"handoff_id":"../other.json"},{"handoff_id":"b"*64}):
            with self.subTest(extra=extra),self.assertRaises(schema.ValidationError):
                self.prepare(**extra)
        otherpath=self.path.with_name("other.json")
        other=EncounterEngine.create(otherpath,schema.new_encounter(10,10,ruleset="pf1e"))
        with self.assertRaises(schema.ValidationError):
            publication.configure(other,otherpath,"slate",other.snapshot()["encounter_id"],DEST)

    def test_oversize_not_truncated_manual_export_exact_and_no_overwrite(self):
        self.first()
        full=self.prepare(include_content=True)
        with patch("battleboard.campaign_publication.MAX_CONNECTOR_BYTES",1):
            large=self.prepare(include_content=True)
            self.assertEqual("manual_transfer_required",large["status"])
            self.assertNotIn("content",large)
            self.assertEqual(full["manifest"],large["manifest"])
        local=publication.export_local(self.engine,self.path,self.identity,self.binding)
        path=Path(local["local_file"])
        self.assertEqual(full["content"].encode(),path.read_bytes())
        self.assertEqual(local,publication.export_local(self.engine,self.path,self.identity,self.binding))
        path.write_text("different")
        with self.assertRaises(SaveConflict):
            publication.export_local(self.engine,self.path,self.identity,self.binding)
        self.assertEqual("different",path.read_text())

    def test_smoke_fixture_is_disposable_and_has_full_journal_coverage(self):
        from battleboard.smoke_fixture import create_fixture
        path=self.path.with_name("smoke-new.json")
        setup=create_fixture(path)
        board=EncounterEngine.open(path)
        state=board.snapshot()
        self.assertTrue(setup["synthetic_only"])
        self.assertEqual("smoke-npc-1",state["combat"]["turn_token_id"])
        self.assertEqual([False,False,True],[t["player_character"] for t in state["tokens"]])
        self.assertTrue(board.journal_page(state["encounter_id"],state["revision"],0)["complete"])
        before=path.read_bytes()
        with self.assertRaises(SaveConflict):
            create_fixture(path)
        self.assertEqual(before,path.read_bytes())

    def test_corrupt_binding_and_archive_fail_closed(self):
        _,first=self.first()
        cursor=first["through_revision"]
        send(self.engine,op("set_token_properties",token_id="npc1",properties={"name":"Synthetic correction"}))
        self.confirm(cursor)
        archive=handoff.archive_path(self.path,first["handoff_id"])
        bad=json.loads(archive.read_text())
        bad["document"]["through_revision"]+=1
        archive.write_text(json.dumps(bad))
        with self.assertRaises(schema.ValidationError):
            self.prepare(handoff_id=first["handoff_id"])
        path=publication.binding_path(self.path)
        bad=dict(self.binding,repository="MyStalker/fantasia-campaign")
        path.write_text(json.dumps(bad))
        with self.assertRaises(schema.ValidationError):
            self.prepare()
        with self.assertRaises(schema.ValidationError):
            publication.configure(self.engine,self.path,"slate",self.identity,DEST)
