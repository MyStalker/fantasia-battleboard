"""Synthetic authenticated local DM journal/handoff UI endpoints."""
import http.client
import json
import tempfile
import unittest
from pathlib import Path
from threading import Thread
from uuid import uuid4

from battleboard import handoff, npc_sequence, schema
from battleboard.editor import EditorServer
from battleboard.engine import EncounterEngine
from test_mystaria_actions import op, send
from test_mystaria_npc_sequence import make, step, args_for


class MechanicalHistoryEditorTests(unittest.TestCase):
    def setUp(self):
        root=tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.path=Path(root.name)/"synthetic.json"
        self.engine=make(self.path)
        self.server=EditorServer(0,self.engine,self.path)
        thread=Thread(target=self.server.serve_forever,kwargs={"poll_interval":.02})
        thread.start()
        def stop():
            self.server.shutdown();thread.join();self.server.server_close()
        self.addCleanup(stop)
        _,bootstrap=self.call("GET","/api/state")
        self.identity=bootstrap["state"]["encounter_id"]
        self.auth={"Origin":self.server.url,"X-Battleboard-Key":bootstrap["key"]}

    def call(self,method,path,body=None,*,headers=None):
        conn=http.client.HTTPConnection("127.0.0.1",self.server.server_port,timeout=5)
        try:
            raw=json.dumps(body).encode() if body is not None else None
            if body is not None:
                headers={"Content-Type":"application/json",**(self.auth if headers is None else headers)}
            conn.request(method,path,raw,headers or {})
            response=conn.getresponse()
            return response.status,json.loads(response.read())
        finally:conn.close()

    def args(self,**extra):
        return {"encounter_id":self.identity,"expected_revision":self.engine.snapshot()["revision"],**extra}

    def post(self,action,**extra):
        return self.call("POST","/api/"+action,self.args(**extra))

    def execute(self):
        args=args_for(self.engine,[step("npc1"),step("npc2")])
        p=npc_sequence.submit(self.engine,self.path,self.identity,{**args,"preview_only":True})
        return npc_sequence.submit(self.engine,self.path,self.identity,{**args,"dm_confirmed":True,"preview_digest":p["preview_digest"]})

    def confirm(self,after=0,**extra):
        code,p=self.post("mechanical-handoff",after_revision=after,preview_only=True,**extra)
        self.assertEqual(200,code,p)
        self.assertEqual("preview",p["status"])
        body={"expected_revision":p["document"]["through_revision"],"after_revision":after,
              "preview_only":False,"dm_confirmed":True,"preview_digest":p["preview_digest"],**extra}
        code,c=self.post("mechanical-handoff",**body)
        self.assertEqual(200,code,c)
        return p,c,body

    def test_private_paged_events_auth_and_checkpoint_boundary(self):
        state=self.engine.snapshot()
        body=self.args(after_revision=0,limit=1)
        for headers in ({},{"Origin":self.server.url},{"X-Battleboard-Key":self.auth["X-Battleboard-Key"]}):
            self.assertEqual(403,self.call("POST","/api/mechanical-events",body,headers=headers)[0])
        self.assertEqual(409,self.call("POST","/api/mechanical-events",{**body,"encounter_id":str(uuid4())})[0])
        self.assertEqual(409,self.call("POST","/api/mechanical-events",{**body,"expected_revision":state["revision"]-1})[0])
        code,page=self.post("mechanical-events",after_revision=0,limit=1)
        self.assertEqual(200,code)
        self.assertEqual(1,len(page["events"]))
        self.assertTrue(page["has_more"])
        code,next_page=self.post("mechanical-events",after_revision=page["next_after_revision"],limit=1)
        self.assertEqual(200,code)
        self.assertGreater(next_page["events"][0]["revision"],page["events"][0]["revision"])
        code,ck=self.post("handoff-status")
        self.assertEqual(200,code)
        self.assertEqual("npc_turn",ck["boundary"]["kind"])
        self.assertFalse(ck["boundary"]["eligible"])
        self.assertEqual(0,ck["suggested_after_revision"])
        self.assertIsNone(ck["last_confirmed"])
        self.assertEqual(422,self.post("mechanical-handoff",after_revision=0)[0])
        self.assertEqual(state,self.engine.snapshot())
        applied=self.execute()
        _,ck=self.post("handoff-status")
        self.assertEqual(applied["applied_revision"],ck["revision"])
        self.assertEqual("player_decision",ck["boundary"]["kind"])
        self.assertTrue(ck["boundary"]["eligible"])

    def test_confirm_exact_digest_idempotent_archive_read_and_no_board_change(self):
        from test_mystaria_status_exceptions import gain
        self.execute()
        send(self.engine,{**gain(10),"token_id":"target"})
        state=self.engine.snapshot()
        code,p=self.post("mechanical-handoff",after_revision=0,preview_only=True)
        self.assertEqual(200,code)
        self.assertFalse(handoff.latest_path(self.path).exists())
        self.assertIn("movement",p["document"])
        target=next(t for t in p["document"]["tokens"] if t["id"]=="target")
        self.assertEqual(10,target["mystaria_toxicity"]["residual"])
        detail=next(e for e in p["document"]["status_exceptions"] if e["token_id"]=="target")
        self.assertEqual(10,detail["toxicity"]["toxicity"])
        self.assertEqual(422,self.post("mechanical-handoff",after_revision=0,preview_only=False,dm_confirmed=True)[0])
        self.assertEqual(422,self.post("mechanical-handoff",after_revision=0,preview_only=False,dm_confirmed=True,
                                      preview_digest="f"*64)[0])
        self.assertEqual(422,self.post("mechanical-handoff",after_revision=0,preview_only=False,dm_confirmed=False,
                                      preview_digest=p["preview_digest"])[0])
        args={"after_revision":0,"preview_only":False,"dm_confirmed":True,"preview_digest":p["preview_digest"]}
        code,c=self.post("mechanical-handoff",**args)
        self.assertEqual(200,code)
        self.assertEqual("confirmed",c["status"])
        self.assertEqual(c,self.post("mechanical-handoff",**args)[1])
        code,r=self.post("handoff-record")
        self.assertEqual(200,code)
        self.assertEqual(p["document"],r["record"]["document"])
        self.assertEqual(p["preview_digest"],r["record"]["preview_digest"])
        self.assertEqual(state,self.engine.snapshot())
        _,ck=self.post("handoff-status")
        self.assertEqual(c["handoff_id"],ck["last_confirmed"]["handoff_id"])
        self.assertEqual(state["revision"],ck["suggested_after_revision"])
        self.assertEqual(422,self.post("mechanical-handoff",after_revision=state["revision"],preview_only=True)[0])
        send(self.engine,op("set_token_properties",token_id="npc1",properties={"name":"Synthetic update"}))
        second,new,body=self.confirm(c["through_revision"])
        self.assertEqual(c["handoff_id"],second["document"]["previous_handoff_id"])
        self.assertEqual(new["handoff_id"],self.post("handoff-record")[1]["record"]["document"]["handoff_id"])
        self.assertEqual(r["record"],self.post("handoff-record",handoff_id=c["handoff_id"])[1]["record"])
        self.assertEqual(422,self.post("handoff-record",handoff_id="../other.json")[0])
        self.assertEqual(422,self.post("handoff-record",handoff_id=None)[0])
        self.assertEqual(403,self.call("POST","/api/handoff-record",self.args(),headers={})[0])

    def test_initial_nonzero_cursor_review_and_gap_not_confirmable(self):
        self.execute()
        state=self.engine.snapshot()
        self.assertEqual(422,self.post("mechanical-handoff",after_revision=1,preview_only=True)[0])
        self.assertEqual(422,self.post("mechanical-handoff",after_revision=1,preview_only=True,baseline_reviewed="yes")[0])
        p,c,body=self.confirm(1,baseline_reviewed=True)
        self.assertEqual(1,p["document"]["after_revision"])
        self.assertEqual(state,self.engine.snapshot())
        # A distinct old/unrecorded encounter cannot claim full coverage.
        old=schema.new_encounter(12,8,ruleset="mystaria")
        old["revision"]=9
        path=self.path.with_name("recovered-aabbccddeeff.json")
        EncounterEngine.create(path,old)
        route="/recovered/aabbccddeeff/api/"
        args={"encounter_id":old["encounter_id"],"expected_revision":9,"after_revision":0}
        code,result=self.call("POST",route+"mechanical-events",args)
        self.assertEqual(200,code)
        self.assertFalse(result["complete"])
        self.assertEqual(9,result["earliest_cursor"])
        code,result=self.call("POST",route+"mechanical-handoff",{**args,"preview_only":True})
        self.assertEqual(200,code)
        self.assertEqual("incomplete",result["status"])
        self.assertNotIn("preview_digest",result)
        self.assertFalse(handoff.latest_path(path).exists())

    def test_recovered_editor_scope_and_pf_rejection(self):
        old=schema.new_encounter(12,8,ruleset="mystaria")
        path=self.path.with_name("recovered-aaabbbcccddd.json")
        EncounterEngine.create(path,old)
        route="/recovered/aaabbbcccddd/api/"
        args={"encounter_id":old["encounter_id"],"expected_revision":0,"after_revision":0}
        self.assertEqual(409,self.call("POST",route+"mechanical-events",self.args(after_revision=0))[0])
        self.assertEqual(200,self.call("POST",route+"mechanical-events",args)[0])
        p=self.call("POST",route+"mechanical-handoff",{**args,"preview_only":True})[1]
        c=self.call("POST",route+"mechanical-handoff",{**args,"preview_only":False,"dm_confirmed":True,
                                                     "preview_digest":p["preview_digest"]})
        self.assertEqual(200,c[0],c[1])
        self.assertTrue(handoff.latest_path(path).is_file())
        self.assertFalse(handoff.latest_path(self.path).exists())
        code,pf=self.call("POST","/api/new-encounter",{"ruleset":"pf1e"})
        self.assertEqual(201,code)
        for endpoint,extra in (("mechanical-events",{"after_revision":0}),
                              ("handoff-status",{}),("mechanical-handoff",{"after_revision":0}),("handoff-record",{})):
            self.assertEqual(422,self.call("POST",pf["url"]+"api/"+endpoint,
                {"encounter_id":pf["encounter_id"],"expected_revision":0,**extra})[0])
