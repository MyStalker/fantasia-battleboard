"""Integration tests for the distinct bridge and DM editor listeners."""

import http.client
import json
import secrets
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Thread
from unittest.mock import patch
from uuid import uuid4

from battleboard.editor import BridgeServer, EditorServer, demo_encounter
from battleboard.schema import new_encounter
from battleboard.dice import roll
from battleboard.engine import EncounterEngine
from battleboard.images import Artwork
from battleboard.move_bridge import BridgeError, MoveBridge, open_bridge_key, read_bridge_key
from battleboard.presets import Presets
from battleboard.remote_mcp import McpSession, PLAYER_PNG_URI, PREVIEW_URI, RemoteBridge
from battleboard.storage import SaveError
from test_editor import png
from test_dice import faces


def update(token_id, **changes):
    return {"type": "update_token", "token_id": token_id, "changes": changes}


def add(token_id, x=17.5, y=12.5):
    return {"type": "add_token", "token": {"id": token_id, "name": "New Scout", "x": x, "y": y}}


class MoveBridgeTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "encounter.json"
        self.engine = EncounterEngine.create(self.path, demo_encounter())
        self.artwork = Artwork(self.path.with_name(self.path.name + ".assets"))
        self.bridge = MoveBridge(self.engine, self.artwork, presets=Presets(self.path))
        self.key_path = self.path.with_name("move.bridge-key")
        key = open_bridge_key(self.key_path)
        self.client = self.serve(BridgeServer(0, self.bridge, key, self.path))
        self.editor = self.serve(EditorServer(0, self.engine, self.path, self.bridge))
        self.auth = {"Authorization": f"Bearer {key}"}
        self.dm = {"Origin": self.editor.url, "X-Battleboard-Key": self.editor.session_key}
        self.state = self.engine.snapshot()
        self.move = {
            "request_id": str(uuid4()), "encounter_id": self.state["encounter_id"],
            "expected_revision": 0, "token_id": "wyvern", "position": {"x": 12.5, "y": 9.5},
        }

    def test_mystaria_bridge_rejects_pf_attack_and_turn_without_rolling(self):
        path = self.path.with_name("synthetic-mystaria.json")
        mystaria = EncounterEngine.create(path, new_encounter(18, 13, ruleset="mystaria"))
        key = open_bridge_key(path.with_name("mystaria.bridge-key"))
        server = self.serve(BridgeServer(0, MoveBridge(mystaria), key, path))
        auth = {"Authorization": "Bearer " + key}
        state = mystaria.snapshot()
        identity = state["encounter_id"]
        remote = RemoteBridge(server.server_port, key, identity)
        board = remote.call("read_board", {})
        self.assertEqual("mystaria", board["ruleset"]["id"])
        self.assertTrue(board["ruleset"]["manual_only"])
        arguments = {"attack_bonus": 10, "ac": 15,
                     "damage": [{"formula": "1d6", "type": "slashing", "multiplied_on_crit": True}]}
        code, result = self.call(server, "POST", "/bridge/dice/attack", auth, {
            "encounter_id": identity, "request_id": str(uuid4()), "arguments": arguments,
        })
        self.assertEqual(422, code, result)
        code, result = self.call(server, "POST", "/bridge/dm/turn", auth, {
            "encounter_id": identity, "arguments": {"actor_token_id": "hero", "operations": [],
                "request_id": str(uuid4()), "expected_revision": 0, "advance": True, "dm_confirmed": True},
        })
        self.assertEqual(422, code, result)
        self.assertFalse(path.with_name(path.name + ".dice.sqlite3").exists())
        self.assertEqual(state, mystaria.snapshot())
        self.assertEqual(self.state, self.engine.snapshot())
        code, result = self.call(server, "POST", "/bridge/dice", auth, {
            "encounter_id": identity, "request_id": str(uuid4()), "arguments": {"rolls": [{"formula": "1d20"}]},
        })
        self.assertEqual(200, code, result)
        self.assertEqual(1, len(result["result"]["rolls"]))

    def test_mystaria_targeting_private_read_is_scoped_and_revisioned(self):
        path = self.path.with_name("synthetic-targeting.json")
        mystaria = EncounterEngine.create(path, new_encounter(18, 13, ruleset="mystaria"))
        key = open_bridge_key(path.with_name("targeting.bridge-key"))
        server = self.serve(BridgeServer(0, MoveBridge(mystaria), key, path))
        editor = self.serve(EditorServer(0, mystaria, path))
        state = mystaria.snapshot()
        auth = {"Authorization": "Bearer " + key}
        dm = {"Origin": editor.url, "X-Battleboard-Key": editor.session_key}
        identity = state["encounter_id"]
        arguments = {"expected_revision":0,"area":{"shape":"circle","center":[3,3],
                     "radius_ft":10,"bottom_ft":0,"top_ft":10}}
        body = {"encounter_id":identity,"arguments":arguments}
        route = "/bridge/dm/targeting"
        remote = RemoteBridge(server.server_port, key, identity)
        result = remote.call("preview_mystaria_targeting",arguments)
        self.assertEqual([],result["area"]["candidates"])
        self.assertEqual(200,self.call(editor,"POST","/api/targeting",dm,{"encounter_id":identity,**arguments})[0])
        self.assertEqual(403,self.call(editor,"POST","/api/targeting",{},{"encounter_id":identity,**arguments})[0])
        self.assertIn(self.call(server,"POST",route,{},body)[0],(401,403))
        self.assertEqual(409,self.call(server,"POST",route,auth,{**body,"encounter_id":self.state["encounter_id"]})[0])
        self.assertEqual(409,self.call(server,"POST",route,auth,{**body,"arguments":{**arguments,"expected_revision":1}})[0])
        self.assertEqual(422,self.call(self.client,"POST",route,self.auth,{**body,"encounter_id":self.state["encounter_id"]})[0])
        self.assertEqual(state,mystaria.snapshot())
        self.assertEqual(self.state,self.engine.snapshot())

    def test_mystaria_traversal_private_bridge_and_editor(self):
        from test_mystaria_movement import tok, submit
        from test_mystaria_traversal import region
        path = self.path.with_name("synthetic-traversal.json")
        e = EncounterEngine.create(path,new_encounter(20,20,ruleset="mystaria"))
        state = submit(e,{"type":"add_token","token":tok("hero")},
                       {"type":"put_terrain","terrain":region("river",category="deep_water",water_depth_ft=10)})
        key = open_bridge_key(path.with_name("traversal.bridge-key"))
        server = self.serve(BridgeServer(0,MoveBridge(e),key,path))
        editor = self.serve(EditorServer(0,e,path))
        identity = state["encounter_id"]
        args = {"expected_revision":state["revision"],"movement":{"token_id":"hero","mode":"swim",
                "path":[{"x":5.5,"y":2.5,"z_ft":-8}],"support":"submerged"}}
        remote = RemoteBridge(server.server_port,key,identity)
        result = remote.call("preview_mystaria_targeting",args)["movement"]
        self.assertEqual("submerged_vertical_extent",result["water_positions"][0]["destination"]["relation"])
        self.assertIsNone(result["configured_walk_cost_ft"])
        auth = {"Authorization":"Bearer "+key}
        dm = {"Origin":editor.url,"X-Battleboard-Key":editor.session_key}
        body = {"encounter_id":identity,"arguments":args}
        self.assertEqual(200,self.call(editor,"POST","/api/targeting",dm,{"encounter_id":identity,**args})[0])
        self.assertEqual(403,self.call(editor,"POST","/api/targeting",{},{"encounter_id":identity,**args})[0])
        self.assertIn(self.call(server,"POST","/bridge/dm/targeting",{},body)[0],(401,403))
        self.assertEqual(409,self.call(server,"POST","/bridge/dm/targeting",auth,{**body,"encounter_id":self.state["encounter_id"]})[0])
        self.assertEqual(state,e.snapshot())
        self.assertEqual(state,EncounterEngine.open(path).snapshot())

    def test_mystaria_medium_reviewed_bridge_and_editor(self):
        from test_mystaria_medium import tile, record, medium
        path=self.path.with_name("synthetic-medium.json")
        e=EncounterEngine.create(path,new_encounter(20,20,ruleset="mystaria"))
        key=open_bridge_key(path.with_name("medium.bridge-key"))
        server=self.serve(BridgeServer(0,MoveBridge(e),key,path))
        editor=self.serve(EditorServer(0,e,path))
        s=e.snapshot();identity=s["encounter_id"]
        args={"request_id":str(uuid4()),"expected_revision":s["revision"],
              "operations":[record(tile("fire",power=100),tile("puddle","puddle",x=3)),
                            medium("extinguish",fire_id="fire",method="puddle",counter_id="puddle")]}
        remote=RemoteBridge(server.server_port,key,identity)
        preview=remote.call("edit_encounter",{**args,"preview_only":True})
        self.assertEqual(["record","extinguish"],[entry["kind"] for entry in preview["changes"]["medium_events"]])
        self.assertEqual(s,e.snapshot())
        command={**args,"dm_confirmed":True,"preview_digest":preview["preview_digest"]}
        applied=remote.call("edit_encounter",command)
        self.assertEqual("applied",applied["status"])
        self.assertEqual(applied["applied_revision"],remote.call("edit_encounter",command)["applied_revision"])
        after=e.snapshot(); self.assertEqual("cold_ash",after["terrain"][0]["mystaria_medium"]["phase"])
        self.assertEqual("steam",after["terrain"][1]["mystaria_medium"]["phase"])
        dm={"Origin":editor.url,"X-Battleboard-Key":editor.session_key}
        body={"encounter_id":identity,"expected_revision":after["revision"],"request_id":str(uuid4()),
              "operations":[medium("visibility",tile_ids=["fire"],visibility="player")],"preview_only":True}
        self.assertEqual(200,self.call(editor,"POST","/api/commands",dm,body)[0])
        self.assertEqual(403,self.call(editor,"POST","/api/commands",{},body)[0])
        self.assertEqual(after,e.snapshot())

    def test_mystaria_advanced_status_authenticated_editor_and_bridge(self):
        from test_mystaria_advanced_status import AdvancedStatusTests, effect, command
        path=self.path.with_name("synthetic-advanced-status.json")
        e=AdvancedStatusTests().make(path)
        key=open_bridge_key(path.with_name("advanced-status.bridge-key"))
        server=self.serve(BridgeServer(0,MoveBridge(e),key,path))
        editor=self.serve(EditorServer(0,e,path))
        s=e.snapshot();identity=s["encounter_id"]
        args={"request_id":str(uuid4()),"expected_revision":s["revision"],"operations":[effect("erosion",100)]}
        remote=RemoteBridge(server.server_port,key,identity)
        preview=remote.call("edit_encounter",{**args,"preview_only":True})
        self.assertEqual(.75,preview["changes"]["advanced_statuses"][0]["after"]["erosion_er_multiplier"])
        self.assertEqual(s,e.snapshot())
        approval={**args,"dm_confirmed":True,"preview_digest":preview["preview_digest"]}
        applied=remote.call("edit_encounter",approval)
        self.assertEqual(applied["applied_revision"],remote.call("edit_encounter",approval)["applied_revision"])
        after=e.snapshot()
        read=remote.call("read_dm_state",{})
        self.assertEqual(75.75,read["advanced_statuses"][0]["er_unrounded_reference"])
        dm={"Origin":editor.url,"X-Battleboard-Key":editor.session_key}
        body={"encounter_id":identity,"expected_revision":after["revision"],"request_id":str(uuid4()),
              "operations":[command("transfer",destination="freeze",delivered_buildup=30,source="Reviewed",visibility="dm",base_er=101)],"preview_only":True}
        self.assertEqual(200,self.call(editor,"POST","/api/commands",dm,body)[0])
        self.assertEqual(403,self.call(editor,"POST","/api/commands",{},body)[0])
        self.assertEqual(after,e.snapshot())

    def test_mystaria_status_exceptions_authenticated_bridge(self):
        from test_mystaria_status_exceptions import ExceptionTests, gain, expose, contact, dur
        path=self.path.with_name("synthetic-exceptions.json")
        e=ExceptionTests().make(path)
        key=open_bridge_key(path.with_name("exceptions.bridge-key"))
        server=self.serve(BridgeServer(0,MoveBridge(e),key,path))
        editor=self.serve(EditorServer(0,e,path))
        s=e.snapshot();identity=s["encounter_id"]
        args={"request_id":str(uuid4()),"expected_revision":s["revision"],"operations":[gain(40),expose(100),contact("fear",100,True,dur(1))]}
        remote=RemoteBridge(server.server_port,key,identity)
        preview=remote.call("edit_encounter",{**args,"preview_only":True})
        self.assertEqual(1,len(preview["changes"]["status_exceptions"]))
        self.assertEqual(s,e.snapshot())
        approved={**args,"dm_confirmed":True,"preview_digest":preview["preview_digest"]}
        r=remote.call("edit_encounter",approved)
        self.assertEqual(r["applied_revision"],remote.call("edit_encounter",approved)["applied_revision"])
        read=remote.call("read_dm_state",{})
        self.assertEqual(40,read["status_exceptions"][0]["toxicity"]["toxicity"])
        self.assertEqual(1,read["status_exceptions"][0]["hex"]["stage"])
        after=e.snapshot();dm={"Origin":editor.url,"X-Battleboard-Key":editor.session_key}
        body={"encounter_id":identity,"expected_revision":after["revision"],"request_id":str(uuid4()),
              "operations":[gain(100,damage=None)],"preview_only":True}
        self.assertEqual(200,self.call(editor,"POST","/api/commands",dm,body)[0])
        self.assertEqual(403,self.call(editor,"POST","/api/commands",{},body)[0])
        self.assertEqual(after,e.snapshot())

    def test_mystaria_npc_sequence_authenticated_review_and_encounter_isolation(self):
        from test_mystaria_npc_sequence import make, step, args_for
        path = self.path.with_name("synthetic-sequence.json")
        mystaria = make(path)
        key = open_bridge_key(path.with_name("sequence.bridge-key"))
        server = self.serve(BridgeServer(0, MoveBridge(mystaria), key, path))
        state = mystaria.snapshot()
        identity = state["encounter_id"]
        auth = {"Authorization": "Bearer " + key}
        route = "/bridge/dm/npc-sequence"
        args = args_for(mystaria,[step("npc1"),step("npc2")])
        body = {"encounter_id":identity,"arguments":{**args,"preview_only":True}}
        self.assertIn(self.call(server,"POST",route,{},body)[0],(401,403))
        self.assertEqual(409,self.call(server,"POST",route,auth,{**body,"encounter_id":self.state["encounter_id"]})[0])
        self.assertEqual(422,self.call(self.client,"POST",route,self.auth,{**body,"encounter_id":self.state["encounter_id"]})[0])
        remote = RemoteBridge(server.server_port,key,identity)
        preview = remote.call("execute_mystaria_npc_sequence",{**args,"preview_only":True})
        self.assertEqual(state,mystaria.snapshot())
        approved = {**args,"dm_confirmed":True,"preview_digest":preview["preview_digest"]}
        result = remote.call("execute_mystaria_npc_sequence",approved)
        self.assertEqual("target",result["next_boundary"]["token_id"])
        self.assertEqual(result["applied_revision"],remote.call("execute_mystaria_npc_sequence",approved)["applied_revision"])
        self.assertEqual(100,mystaria.snapshot()["tokens"][2]["hp"]["current"])
        self.assertEqual(self.state,self.engine.snapshot())

    def test_mystaria_conditional_plan_bridge_auth_retry_and_isolation(self):
        from test_mystaria_npc_sequence import make, step
        from test_mystaria_npc_plan import conditional, args_for, attack_hit
        path = self.path.with_name("synthetic-conditional.json")
        mystaria = make(path)
        key = open_bridge_key(path.with_name("conditional.bridge-key"))
        server = self.serve(BridgeServer(0, MoveBridge(mystaria), key, path))
        state = mystaria.snapshot()
        identity = state["encounter_id"]
        auth = {"Authorization": "Bearer " + key}
        route = "/bridge/dm/npc-plan"
        args = args_for(mystaria,[conditional("npc1",([],step("npc1"))),
            conditional("npc2",([attack_hit(True)],step("npc2")),([],step("npc2",operations=[])))])
        body = {"encounter_id":identity,"arguments":{**args,"preview_only":True}}
        self.assertIn(self.call(server,"POST",route,{},body)[0],(401,403))
        self.assertEqual(409,self.call(server,"POST",route,auth,{**body,"encounter_id":self.state["encounter_id"]})[0])
        self.assertEqual(422,self.call(self.client,"POST",route,self.auth,{**body,"encounter_id":self.state["encounter_id"]})[0])
        remote = RemoteBridge(server.server_port,key,identity)
        preview = remote.call("execute_mystaria_npc_plan",{**args,"preview_only":True})
        self.assertEqual(state,mystaria.snapshot())
        approved = {**args,"dm_confirmed":True,"preview_digest":preview["preview_digest"]}
        result = remote.call("execute_mystaria_npc_plan",approved)
        self.assertEqual(result,remote.call("execute_mystaria_npc_plan",approved))
        self.assertEqual([0,0],result["checkpoint"]["selected"])
        self.assertEqual("target",result["checkpoint"]["next_boundary"]["token_id"])
        private = remote.call("read_dm_state",{})
        self.assertEqual(result["checkpoint"]["plan_id"],private["state"]["mystaria_npc_plan"]["plan_id"])
        cursor = {"expected_revision":result["applied_revision"],"after_revision":0}
        journal = remote.call("read_mystaria_events",cursor)
        self.assertTrue(journal["complete"])
        self.assertEqual(result["checkpoint"],journal["events"][-1]["changes"]["npc_plan"]["after"])
        h = remote.call("mystaria_handoff",cursor)
        confirmed = remote.call("mystaria_handoff",{**cursor,"preview_only":False,"dm_confirmed":True,"preview_digest":h["preview_digest"]})
        self.assertEqual("confirmed",confirmed["status"])
        self.assertEqual(self.state,self.engine.snapshot())

    def test_slate_campaign_publication_from_conditional_plan_over_bridge(self):
        from test_mystaria_npc_sequence import make, step
        from test_mystaria_npc_plan import conditional, args_for, attack_hit
        from battleboard.campaign_publication import git_blob_sha
        path = self.path.with_name("synthetic-publication.json")
        engine = make(path)
        identity = engine.snapshot()["encounter_id"]
        key = open_bridge_key(path.with_name("publication.bridge-key"))
        server = self.serve(BridgeServer(0,MoveBridge(engine),key,path,
                                        publication_campaign="slate",publication_encounter=identity,
                                        publication_repository="MyStalker/mystaria-slate-handoffs"))
        auth = {"Authorization":"Bearer "+key}
        remote = RemoteBridge(server.server_port,key,identity)
        args = args_for(engine,[conditional("npc1",([],step("npc1"))),
            conditional("npc2",([attack_hit(True)],step("npc2")),([],step("npc2",operations=[])))])
        p = remote.call("execute_mystaria_npc_plan",{**args,"preview_only":True})
        result = remote.call("execute_mystaria_npc_plan",{**args,"dm_confirmed":True,"preview_digest":p["preview_digest"]})
        cursor={"expected_revision":result["applied_revision"],"after_revision":0}
        h=remote.call("mystaria_handoff",cursor)
        self.assertEqual(result["checkpoint"],h["document"]["npc_plan"])
        confirm=remote.call("mystaria_handoff",{**cursor,"preview_only":False,"dm_confirmed":True,"preview_digest":h["preview_digest"]})
        route="/bridge/dm/handoff-publication"
        body={"encounter_id":identity,"arguments":{"include_content":True}}
        self.assertIn(self.call(server,"POST",route,{},body)[0],(401,403))
        self.assertEqual(409,self.call(server,"POST",route,auth,{**body,"encounter_id":self.state["encounter_id"]})[0])
        self.assertEqual(422,self.call(self.client,"POST",route,self.auth,{**body,"encounter_id":self.state["encounter_id"]})[0])
        publication=remote.call("mystaria_handoff_publication",{"include_content":True})
        manifest=publication["manifest"]
        self.assertEqual(confirm["handoff_id"],manifest["handoff_id"])
        self.assertEqual("MyStalker/mystaria-slate-handoffs",manifest["repository_full_name"])
        self.assertEqual("private",manifest["required_repository_visibility"])
        self.assertTrue(manifest["path"].startswith(f"campaigns/slate/encounters/battleboard/{identity}/"))
        # Simulate immutable GitHub content and connector read-back only.
        verified=git_blob_sha(publication["content"].encode())
        ack={"handoff_id":confirm["handoff_id"],"publication_id":manifest["publication_id"],
             "verified_blob_sha":verified,"verified_commit":"c"*40,"verified_repository_visibility":"private","dm_confirmed":True}
        applied=remote.call("record_mystaria_handoff_publication",ack)
        self.assertEqual("client_readback_reported",applied["status"])
        self.assertEqual(applied,remote.call("record_mystaria_handoff_publication",ack))
        self.assertEqual(result["applied_revision"],engine.snapshot()["revision"])
        self.assertEqual(self.state,self.engine.snapshot())

    def test_reviewed_character_reconciliation_auth_and_exact_digest_over_bridge(self):
        from test_mystaria_character_import import operation
        from test_mystaria_actions import send
        path=self.path.with_name("synthetic-character-reconciliation.json")
        engine=EncounterEngine.create(path,new_encounter(18,13,ruleset="mystaria"))
        send(engine,operation(engine.snapshot()))
        state=engine.snapshot()
        identity=state["encounter_id"]
        key=open_bridge_key(path.with_name("character-reconciliation.bridge-key"))
        server=self.serve(BridgeServer(0,MoveBridge(engine),key,path))
        auth={"Authorization":"Bearer "+key}
        remote=RemoteBridge(server.server_port,key,identity)
        raw=operation(state)["snapshot"]
        raw["character_ref"]["revision"]="new-reviewed-source"
        raw["stats"]["str"]=17
        args={"expected_revision":state["revision"],"request_id":str(uuid4()),"operations":[{
            "type":"reconcile_mystaria_character","token_id":"synthetic-id",
            "snapshot":raw,"selected_fields":["stats.str"]}]}
        body={"encounter_id":identity,"arguments":{**args,"preview_only":True}}
        self.assertIn(self.call(server,"POST","/bridge/dm/edit",{},body)[0],(401,403))
        self.assertEqual(409,self.call(server,"POST","/bridge/dm/edit",auth,{**body,"encounter_id":self.state["encounter_id"]})[0])
        self.assertEqual(422,self.call(self.client,"POST","/bridge/dm/edit",self.auth,{**body,"encounter_id":self.state["encounter_id"],
            "arguments":{**body["arguments"],"expected_revision":self.state["revision"]}})[0])
        preview=remote.call("edit_encounter",{**args,"preview_only":True})
        self.assertEqual(state,engine.snapshot())
        approved={**args,"dm_confirmed":True,"preview_digest":preview["preview_digest"]}
        result=remote.call("edit_encounter",approved)
        self.assertEqual(result,remote.call("edit_encounter",approved))
        actual=remote.call("read_dm_state",{})["state"]["tokens"][0]
        self.assertEqual(17,actual["mystaria_stats"]["str"])
        self.assertEqual("new-reviewed-source",actual["mystaria_character_ref"]["latest_review"]["revision"])
        self.assertEqual(70,actual["hp"]["current"])
        self.assertEqual(self.state,self.engine.snapshot())

    def test_mystaria_private_journal_and_verified_handoff_over_bridge(self):
        from test_mystaria_npc_sequence import make, step, args_for
        path = self.path.with_name("synthetic-handoff.json")
        mystaria = make(path)
        key = open_bridge_key(path.with_name("handoff.bridge-key"))
        server = self.serve(BridgeServer(0, MoveBridge(mystaria), key, path))
        identity = mystaria.snapshot()["encounter_id"]
        auth = {"Authorization":"Bearer "+key}
        remote = RemoteBridge(server.server_port,key,identity)
        args = args_for(mystaria,[step("npc1"),step("npc2")])
        preview = remote.call("execute_mystaria_npc_sequence",{**args,"preview_only":True})
        result = remote.call("execute_mystaria_npc_sequence",{**args,"dm_confirmed":True,"preview_digest":preview["preview_digest"]})
        cursor = {"expected_revision":result["applied_revision"],"after_revision":0}
        route = "/bridge/dm/events"
        body = {"encounter_id":identity,"arguments":cursor}
        self.assertEqual(403,self.call(server,"POST",route,{},body)[0])
        self.assertEqual(409,self.call(server,"POST",route,auth,{**body,"encounter_id":self.state["encounter_id"]})[0])
        self.assertEqual(422,self.call(self.client,"POST",route,self.auth,{"encounter_id":self.state["encounter_id"],"arguments":{"expected_revision":0,"after_revision":0}})[0])
        journal = remote.call("read_mystaria_events",cursor)
        self.assertTrue(journal["complete"])
        self.assertEqual(2,len(journal["events"][-1]["changes"]["direct_attacks"]))
        preview = remote.call("mystaria_handoff",cursor)
        confirmed = remote.call("mystaria_handoff",{**cursor,"preview_only":False,"dm_confirmed":True,"preview_digest":preview["preview_digest"]})
        self.assertEqual("confirmed",confirmed["status"])
        self.assertEqual(result["applied_revision"],mystaria.snapshot()["revision"])
        self.assertEqual(self.state,self.engine.snapshot())

    def test_complete_synthetic_mystaria_encounter_with_manual_map_and_handoffs(self):
        from test_mystaria_actions import op, advance, propose, transition
        from test_mystaria_direct_attack import inputs
        from test_mystaria_npc_sequence import step
        from test_mystaria_terrain_paint import paint
        from test_mystaria_zones import zone
        path = self.path.with_name("synthetic-full-combat.json")
        engine = EncounterEngine.create(path, new_encounter(18,13,ruleset="mystaria"))
        key = open_bridge_key(path.with_name("full-combat.bridge-key"))
        server = self.serve(BridgeServer(0,MoveBridge(engine),key,path))
        editor = self.serve(EditorServer(0,engine,path))
        identity=engine.snapshot()["encounter_id"]
        remote=RemoteBridge(server.server_port,key,identity)
        dm={"Origin":editor.url,"X-Battleboard-Key":editor.session_key}
        def edit(*operations):
            args={"expected_revision":engine.snapshot()["revision"],"request_id":str(uuid4()),"operations":list(operations)}
            p=remote.call("edit_encounter",{**args,"preview_only":True})
            return remote.call("edit_encounter",{**args,"dm_confirmed":True,**({"preview_digest":p["preview_digest"]} if "preview_digest" in p else {})})
        def sequence(*steps):
            args={"expected_revision":engine.snapshot()["revision"],"request_id":str(uuid4()),"steps":list(steps)}
            p=remote.call("execute_mystaria_npc_sequence",{**args,"preview_only":True})
            return remote.call("execute_mystaria_npc_sequence",{**args,"dm_confirmed":True,"preview_digest":p["preview_digest"]})
        def confirm(after):
            args={"expected_revision":engine.snapshot()["revision"],"after_revision":after}
            p=remote.call("mystaria_handoff",args)
            return remote.call("mystaria_handoff",{**args,"preview_only":False,"dm_confirmed":True,"preview_digest":p["preview_digest"]})
        snapshot={"format":"mystaria-battleboard-character-v1","ruleset":engine.snapshot()["ruleset"],
                  "character_ref":{"character_id":"synthetic-hero","source":"synthetic-only","revision":"test"},
                  "name":"Synthetic player","health":{"current":150,"max":150},"qualifying_hero":False,
                  "personal_mana":{"current":7,"max":14}}
        edit(op("import_mystaria_character",token_id="target",snapshot=snapshot,
                placement={"x":4.5,"y":2.5,"z_ft":0,"player_character":True}),
             op("set_token_properties",token_id="target",properties={"initiative":10}),
             *({"type":"add_token","token":{"id":ident,"name":ident,"x":x,"y":2.5,"absolute_z_ft":0,
                "footprint":{"w":1,"h":1},"initiative":score,"player_character":False}}
                for ident,x,score in (("npc1",2.5,20),("npc2",3.5,15))))
        # Offline manual editor route: paint and zone, no bridge required for these operations.
        s=engine.snapshot()
        command={"encounter_id":identity,"request_id":str(uuid4()),"expected_revision":s["revision"],"operations":[
            paint(tiles=[[1,1],[2,1]]),op("put_mystaria_zone",zone=zone("smoke",terrain_properties={"category":"smoke"},expires_at_elapsed_round=1))]}
        self.assertEqual(200,self.call(editor,"POST","/api/commands",dm,command)[0])
        s=engine.snapshot()
        path_preview=remote.call("preview_mystaria_targeting",{"expected_revision":s["revision"],"path":{
            "source_token_id":"npc1","target_token_id":"target","source_z_ft":0,"target_z_ft":0,
            "smoke":{"tiles":[[3,2]],"endpoint_tiles":[],"smoke_sense":False,"dm_confirmed":True}}})
        self.assertEqual(-2,path_preview["path"]["smoke"]["attack_modifier"])
        edit(advance())
        # Actual table values below are synthetic; smoke was reviewed in the attack inputs.
        first_steps=[step("npc1"),step("npc2")]
        first_steps[0]["operations"][-1]["inputs"]["attack_bonus"]=4  # effective supplied Attack after confirmed smoke
        first=sequence(*first_steps)
        self.assertEqual("target",first["next_boundary"]["token_id"])
        self.assertEqual(100,engine.snapshot()["tokens"][0]["hp"]["current"])
        h1=confirm(0)
        edit(propose("prepare_defense","guard",actor="target",trigger="Next attack by npc1"),
             transition("committed","guard","target"),transition("resolved","guard","target"),advance("target",True))
        self.assertEqual([],engine.snapshot()["mystaria_zones"])
        self.assertEqual(2,len(engine.snapshot()["terrain"]))
        pause=step("npc1",round_number=2,advance_turn=False,operations=[
            propose(ident="strike",actor="npc1"),transition("committed","strike","npc1"),
            op("trigger_mystaria_prepared_defense",token_id="target",preparation_round=1,preparation_action_id="guard",
               attacker_token_id="npc1",attack_action_id="strike",reason="Synthetic confirmed trigger and eligibility")])
        sequence(pause)
        edit(op("resolve_mystaria_prepared_defense",token_id="target",preparation_round=1,preparation_action_id="guard",
                outcome="used",player_decision_complete=True,reason="Synthetic player chose eligible defense"))
        sequence(step("npc1",round_number=2,operations=[op("resolve_mystaria_direct_attack",token_id="npc1",target_token_id="target",
          action_id="strike",inputs=inputs(armor=40),damage_mode="automatic",reason="Synthetic adjudicated defense")]),
          step("npc2",round_number=2))
        self.assertEqual(65,engine.snapshot()["tokens"][0]["hp"]["current"])
        self.assertEqual(7,engine.snapshot()["tokens"][0]["mystaria_resources"]["personal_mana"]["current"])
        edit(op("set_combat",combat={"round":None,"turn_token_id":None}))
        h2=confirm(h1["through_revision"])
        self.assertGreater(h2["through_revision"],h1["through_revision"])
        self.assertEqual(engine.snapshot(),EncounterEngine.open(path).snapshot())
        self.assertTrue(remote.call("read_mystaria_events",{"expected_revision":h2["through_revision"],"after_revision":h1["through_revision"]})["complete"])
        self.assertEqual(self.state,self.engine.snapshot())

    def test_mystaria_fall_and_knockout_recovery_through_editor_bridge(self):
        from test_mystaria_recovery import RecoveryTests, fall, recover
        path=self.path.with_name("synthetic-recovery.json")
        mystaria=RecoveryTests().make(path=path)
        key=open_bridge_key(path.with_name("recovery.bridge-key"))
        server=self.serve(BridgeServer(0,MoveBridge(mystaria),key,path))
        editor=self.serve(EditorServer(0,mystaria,path))
        identity=mystaria.snapshot()["encounter_id"]
        remote=RemoteBridge(server.server_port,key,identity)
        local={"Origin":editor.url,"X-Battleboard-Key":editor.session_key}
        args={"expected_revision":mystaria.snapshot()["revision"],"request_id":str(uuid4()),"operations":[fall(114)]}
        p=remote.call("edit_encounter",{**args,"preview_only":True})
        self.assertEqual("fall_break",p["changes"]["recovery_events"][0]["route"])
        result=remote.call("edit_encounter",{**args,"dm_confirmed":True,"preview_digest":p["preview_digest"]})
        self.assertEqual(0,mystaria.snapshot()["tokens"][0]["hp"]["current"])
        command={"encounter_id":identity,"request_id":str(uuid4()),"expected_revision":result["applied_revision"],"operations":[recover(78)]}
        code,preview=self.call(editor,"POST","/api/commands",local,{**command,"preview_only":True})
        self.assertEqual(200,code)
        self.assertEqual("early_wake",preview["state"]["mystaria_recovery_log"][-1]["route"])
        self.assertTrue(mystaria.snapshot()["tokens"][0]["mystaria_resources"]["unconscious"])
        self.assertEqual(200,self.call(editor,"POST","/api/commands",local,command)[0])
        self.assertFalse(mystaria.snapshot()["tokens"][0]["mystaria_resources"]["unconscious"])
        self.assertEqual(mystaria.snapshot(),EncounterEngine.open(path).snapshot())
        self.assertEqual(self.state,self.engine.snapshot())

    def test_mystaria_environmental_impact_and_burial_editor_bridge(self):
        from test_mystaria_environment import EnvironmentTests, impact, apply_buried, counter
        path=self.path.with_name("synthetic-environment.json")
        fixture=EnvironmentTests();mystaria=fixture.make(path=path)
        key=open_bridge_key(path.with_name("environment.bridge-key"))
        server=self.serve(BridgeServer(0,MoveBridge(mystaria),key,path))
        editor=self.serve(EditorServer(0,mystaria,path))
        identity=mystaria.snapshot()["encounter_id"]
        remote=RemoteBridge(server.server_port,key,identity)
        local={"Origin":editor.url,"X-Battleboard-Key":editor.session_key}
        fixture.commit_drop(mystaria)
        args={"expected_revision":mystaria.snapshot()["revision"],"request_id":str(uuid4()),"operations":[impact()]}
        p=remote.call("edit_encounter",{**args,"preview_only":True})
        self.assertEqual(100,p["changes"]["environmental_impacts"][0]["calculation"]["target_results"][0]["damage"])
        self.assertEqual(750,p["changes"]["environmental_impacts"][0]["calculation"]["target_results"][0]["burial_buildup"])
        result=remote.call("edit_encounter",{**args,"dm_confirmed":True,"preview_digest":p["preview_digest"]})
        self.assertEqual(200,fixture.tok(mystaria)["hp"]["current"])
        self.assertNotIn("mystaria_statuses",fixture.tok(mystaria))
        command={"encounter_id":identity,"request_id":str(uuid4()),"expected_revision":result["applied_revision"],
                 "operations":[apply_buried(scale="room",h=200)]}
        code,preview=self.call(editor,"POST","/api/commands",local,{**command,"preview_only":True})
        self.assertEqual(200,code)
        self.assertEqual(750,preview["state"]["tokens"][1]["mystaria_statuses"][0]["buildup"])
        self.assertEqual(200,self.call(editor,"POST","/api/commands",local,command)[0])
        self.assertEqual(2,fixture.tok(mystaria)["mystaria_statuses"][0]["severity"])
        self.assertEqual(mystaria.snapshot(),EncounterEngine.open(path).snapshot())
        self.assertEqual(self.state,self.engine.snapshot())

    def serve(self, server):
        thread = Thread(target=server.serve_forever, kwargs={"poll_interval": .02})
        thread.start()

        def stop():
            server.shutdown()
            thread.join()
            server.server_close()

        self.addCleanup(stop)
        return server

    def call(self, server, method, path, headers=None, payload=None, *, raw=None):
        headers = dict(headers or {})
        if payload is not None:
            headers["Content-Type"] = "application/json"
            raw = json.dumps(payload).encode()
        connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=3)
        try:
            connection.request(method, path, raw, headers)
            response = connection.getresponse()
            return response.status, response.read() if response.getheader("Content-Type") == "image/png" else json.load(response)
        finally:
            connection.close()

    def apply(self, payload=None):
        return self.call(self.client, "POST", "/bridge/edits", self.auth, self.move if payload is None else payload)

    def edits(self, *operations):
        state = self.engine.snapshot()
        return {"request_id": str(uuid4()), "encounter_id": state["encounter_id"],
                "expected_revision": state["revision"], "operations": list(operations)}

    def stage(self, raw, headers=None):
        return self.call(self.client, "POST", "/bridge/portraits",
                         {**(self.auth if headers is None else headers), "Content-Type": "image/png"}, raw=raw)

    def player(self):
        state = self.engine.snapshot()
        return self.call(self.editor, "POST", "/api/player-preview", self.dm, {
            "encounter_id": state["encounter_id"], "expected_revision": state["revision"],
        })[1]

    def remote_messages(self, messages, encounter=None):
        initialize = {"id": 1, "method": "initialize",
                      "params": {"protocolVersion": "2025-11-25", "capabilities": {},
                                 "clientInfo": {"name": "test", "version": "1"}}}
        source = "".join(json.dumps({"jsonrpc": "2.0", **message}) + "\n"
                         for message in [initialize, {"method": "notifications/initialized"}, *messages])
        result = subprocess.run(
            [sys.executable, "-m", "battleboard.remote_mcp", "--port", str(self.client.server_port),
             "--key-file", str(self.key_path), "--encounter", encounter or self.state["encounter_id"]],
            input=source, text=True, capture_output=True, timeout=8, check=True,
        )
        return {message["id"]: message for message in map(json.loads, result.stdout.splitlines())}

    def test_remote_presets_round_trip_stats_artwork_and_encounter(self):
        def remote(tool_name, **arguments):
            result = self.remote_messages([{"id": 2, "method": "tools/call",
                                           "params": {"name": tool_name, "arguments": arguments}}])[2]["result"]
            self.assertFalse(result.get("isError"), result)
            return result["structuredContent"]

        portrait, art = self.artwork.save(png(b"red"), "portrait")
        self.engine.submit({"encounter_id": self.state["encounter_id"], "expected_revision": 0,
                            "request_id": str(uuid4()), "operations": [
            {"type": "put_asset", "asset_id": portrait, "asset": art},
            {"type": "set_token_properties", "token_id": "scout", "properties": {"portrait_asset_id": portrait}},
        ]})
        token = remote("export_saved_preset", kind="token", token_id="scout", folder="Allies")
        self.assertEqual(["Allies"], remote("list_saved_presets", kind="token")["folders"])
        self.assertEqual([token], remote("list_saved_presets", kind="token", folder="Allies")["entries"])
        loaded = remote("import_saved_preset", kind="token", folder="Allies", id=token["id"], x=2.5, y=3.5)
        clone = self.engine.snapshot()["tokens"][-1]
        self.assertEqual((loaded["token_id"], 2.5, 3.5, {"current": 18, "max": 18}, portrait),
                         (clone["id"], clone["x"], clone["y"], clone["hp"], clone["portrait_asset_id"]))
        scene = remote("export_saved_preset", kind="encounter", name="Forest ambush")
        result = remote("import_saved_preset", kind="encounter", id=scene["id"])
        route = "/recovered/" + result["url"].split("/recovered/", 1)[1]
        code, copied = self.call(self.editor, "GET", route + "api/state")
        self.assertEqual(200, code)
        self.assertEqual(4, len(copied["state"]["tokens"]))
        self.assertNotEqual(self.state["encounter_id"], copied["state"]["encounter_id"])
        code, raw = self.call(self.editor, "GET", route + "api/art?id=" + portrait)
        self.assertEqual((200, png(b"red")), (code, raw))

    def test_remote_hypothetical_returns_image_and_registers_chat_widget(self):
        session = McpSession(RemoteBridge(self.client.server_port, self.auth["Authorization"].split()[1],
                                          self.state["encounter_id"]))
        session.handle("initialize", {"protocolVersion": "2025-11-25"})
        tools = session.handle("tools/list", {})["tools"]
        preview = next(tool for tool in tools if tool["name"] == "preview_burst")
        self.assertEqual(PREVIEW_URI, preview["_meta"]["ui"]["resourceUri"])
        widget, = session.handle("resources/read", {"uri": PREVIEW_URI})["contents"]
        self.assertIn("ui/notifications/tool-result", widget["text"])
        call = {"name": "preview_burst", "arguments": {"radius_ft": 20, "token_id": "scout"}}
        with patch("battleboard.remote_mcp.render_board", return_value=({}, b"image")) as render:
            result = session.handle("tools/call", call)
        self.assertEqual("scout", result["structuredContent"]["hits"][0]["id"])
        self.assertEqual({"type": "image", "mimeType": "image/jpeg", "data": "aW1hZ2U="}, result["content"][1])
        self.assertEqual(result["structuredContent"]["effect"], render.call_args.kwargs["hypothetical"])
        with patch("battleboard.remote_mcp.render_board", side_effect=OSError):
            fallback = session.handle("tools/call", call)
        self.assertIn("image_error", fallback["structuredContent"])
        self.assertEqual(result["structuredContent"]["hits"], fallback["structuredContent"]["hits"])

    def test_player_png_returns_inline_download_widget_and_image(self):
        session = McpSession(RemoteBridge(self.client.server_port, self.auth["Authorization"].split()[1],
                                          self.state["encounter_id"], export_directory=self.path.parent),
                             tool_prefix="portia_")
        session.handle("initialize", {"protocolVersion": "2025-11-25"})
        tool = next(tool for tool in session.handle("tools/list", {})["tools"] if tool["name"] == "player_preview")
        self.assertEqual(PLAYER_PNG_URI, tool["_meta"]["ui"]["resourceUri"])
        self.assertEqual(PLAYER_PNG_URI, tool["_meta"]["openai/outputTemplate"])
        self.assertIn(PLAYER_PNG_URI, [resource["uri"] for resource in session.handle("resources/list", {})["resources"]])
        widget, = session.handle("resources/read", {"uri": PLAYER_PNG_URI})["contents"]
        self.assertIn("Download PNG", widget["text"])
        with patch("battleboard.remote_mcp.render_board", return_value=({}, png(b"red"))) as render:
            result = session.handle("tools/call", {"name": "player_preview", "arguments": {"view": "side"}})
        self.assertNotIn("_meta", result)
        self.assertLess(len(json.dumps(result)), 1024)
        self.assertEqual(["text"], [item["type"] for item in result["content"]])
        self.assertEqual("side", render.call_args.kwargs["player_view"])
        reference = result["structuredContent"]
        self.assertEqual("portia_fetch_player_png", reference["image_tool"])
        fetch = next(tool for tool in session.handle("tools/list", {})["tools"] if tool["name"] == "fetch_player_png")
        self.assertEqual(["app"], fetch["_meta"]["ui"]["visibility"])
        call = {"name": "fetch_player_png", "arguments": {"image_id": reference["image_id"]}}
        saved = session.handle("tools/call", call)
        self.assertTrue(saved["_meta"]["player_png"].startswith("iVBORw0KGgo"))
        self.assertEqual([], saved["content"])
        other = McpSession(RemoteBridge(self.client.server_port, "", str(uuid4()), export_directory=self.path.parent))
        other.handle("initialize", {"protocolVersion": "2025-11-25"})
        self.assertTrue(other.handle("tools/call", call)["isError"])

    def test_remote_hypothetical_appears_and_clears_without_saving(self):
        def remote(tool_name, **arguments):
            return self.remote_messages([{"id": 2, "method": "tools/call",
                                          "params": {"name": tool_name, "arguments": arguments}}])[2]["result"]

        saved = self.path.read_bytes()
        hit = remote("preview_burst", token_id="scout", radius_ft=20, include_image=False)["structuredContent"]
        self.assertEqual(["scout"], [token["id"] for token in hit["hits"]])
        self.assertEqual(0, hit["revision"])
        _, view = self.call(self.editor, "GET", "/api/state?after_revision=0", self.dm)
        self.assertEqual(hit, view["hypothetical"])
        self.assertTrue(remote("preview_burst", token_id="missing", radius_ft=20)["isError"])
        other = remote("preview_burst", token_id="wyvern", radius_ft=20, include_image=False)["structuredContent"]
        self.assertEqual(30, other["effect"]["center_z_ft"])
        self.assertTrue(remote("clear_hypothetical")["structuredContent"]["cleared"])
        _, view = self.call(self.editor, "GET", "/api/state?after_revision=0", self.dm)
        self.assertIsNone(view["hypothetical"])
        self.assertEqual(saved, self.path.read_bytes())
        self.assertEqual([], self.engine.history())

    def test_remote_mcp_measures_projectile_distance_without_editing(self):
        arguments = {"source_token_id": "scout", "target_token_id": "wyvern"}
        message = {"id": 2, "method": "tools/call", "params": {"name": "measure_range", "arguments": arguments}}
        result = self.remote_messages([message])[2]["result"]["structuredContent"]
        self.assertEqual((40, 30, 30), tuple(result[key] for key in
                         ("projectile_ft", "horizontal_ft", "elevation_difference_ft")))
        self.assertEqual(0, result["revision"])
        self.assertEqual(self.state, self.engine.snapshot())
        self.assertTrue(self.remote_messages([message], encounter=str(uuid4()))[2]["result"]["isError"])
        path = "/bridge/range?source_token_id=scout&target_token_id=wyvern"
        self.assertEqual(403, self.call(self.client, "GET", path)[0])

    def test_remote_mcp_moves_apply_immediately_and_are_idempotent(self):
        args = {field: self.move[field] for field in ("request_id", "expected_revision", "token_id")}
        args.update(self.move["position"])
        proposal = {"method": "tools/call", "params": {"name": "apply_move", "arguments": args}}
        results = self.remote_messages([
            {"id": 2, "method": "tools/list"},
            {"id": 3, "method": "tools/call", "params": {"name": "read_board"}},
            {"id": 4, **proposal},
            {"id": 5, **proposal},
        ])
        self.assertEqual("2025-11-25", results[1]["result"]["protocolVersion"])
        self.assertEqual({"read_board", "measure_range", "apply_move", "set_token_kind", "place_object",
                          "set_object_name_hidden", "set_token_out_of_combat", "export_combat_recap", "edit_status",
                          "list_saved_presets", "export_saved_preset", "import_saved_preset", "preview_burst",
                          "clear_hypothetical", "roll_dice", "resolve_attack", "read_dm_state", "edit_encounter",
                          "run_combat_turn", "undo_encounter", "redo_encounter", "read_roll_log", "player_preview",
                          "recover_encounter_png", "fetch_player_png", "preview_mystaria_targeting", "execute_mystaria_npc_sequence", "execute_mystaria_npc_plan", "read_mystaria_events", "mystaria_handoff", "mystaria_handoff_publication", "record_mystaria_handoff_publication"},
                         {tool["name"] for tool in results[2]["result"]["tools"]})
        read = results[3]["result"]["structuredContent"]
        self.assertEqual(0, read["revision"])
        self.assertEqual({"id", "name", "kind", "out_of_combat", "x", "y", "absolute_z_ft", "footprint"},
                         read["tokens"][0].keys())
        self.assertEqual("character", read["tokens"][0]["kind"])
        receipt = results[4]["result"]["structuredContent"]
        self.assertEqual(("applied", 1), (receipt["status"], receipt["applied_revision"]))
        self.assertEqual(receipt, results[5]["result"]["structuredContent"])
        self.assertEqual(1, self.engine.snapshot()["revision"])

        replies = self.remote_messages([
            {"id": 2, "method": "tools/call", "params": {
                "name": "edit_status", "arguments": {"request_id": self.move["request_id"]},
            }},
            {"id": 3, "method": "tools/call", "params": {
                "name": "apply_move", "arguments": {**args, "request_id": str(uuid4()), "x": 13.5},
            }},
            {"id": 4, "method": "tools/call", "params": {
                "name": "apply_move", "arguments": {**args, "approval": True},
            }},
        ])
        status = replies[2]["result"]["structuredContent"]
        self.assertEqual(("applied", 1), (status["status"], status["applied_revision"]))
        self.assertTrue(replies[3]["result"]["isError"])
        self.assertTrue(replies[4]["result"]["isError"])
        self.assertEqual(12.5, EncounterEngine.open(self.path).snapshot()["tokens"][2]["x"])

    def test_dm_and_remote_share_private_persistent_dice_log(self):
        path = "/api/dice"
        request_id = str(uuid4())
        arguments = {"rolls": [{"formula": "1d100", "label": "Percentile"}]}
        dm_body = {"request_id": request_id, "arguments": arguments}
        self.assertEqual(403, self.call(self.editor, "GET", path)[0])
        self.assertEqual(403, self.call(self.editor, "POST", path, payload=dm_body)[0])
        status, dm_roll = self.call(self.editor, "POST", path, self.dm, dm_body)
        self.assertEqual(200, status)
        remote = RemoteBridge(self.client.server_port, read_bridge_key(self.key_path), self.state["encounter_id"])
        self.assertEqual(dm_roll, remote.call("roll_dice", {"request_id": request_id, **arguments}))
        args = {"request_id": str(uuid4()), "attack_bonus": 20, "ac": 15, "damage": [
            {"formula": "1d2", "type": "fire", "multiplied_on_crit": True}
        ]}
        attack = remote.call("resolve_attack", args)
        self.assertEqual(attack, remote.call("resolve_attack", args))
        self.assertEqual((200, {"entries": [attack, dm_roll]}), self.call(self.editor, "GET", path, self.dm))
        self.assertEqual("ChatGPT", attack["source"])
        self.assertEqual(0, self.engine.snapshot()["revision"])
        wrong_board = {**dm_body, "encounter_id": str(uuid4())}
        self.assertEqual(409, self.call(self.client, "POST", "/bridge/dice", self.auth, wrong_board)[0])

    def test_remote_turn_reviews_applies_damage_once_and_undoes_as_a_batch(self):
        remote = RemoteBridge(self.client.server_port, read_bridge_key(self.key_path), self.state["encounter_id"])
        combatants = [dict(type="set_token_properties", token_id=token, properties={"initiative": score})
                      for token, score in (("scout", 20), ("sentinel", 10))]
        start = {"type": "set_combat", "combat": {"round": 1, "turn_token_id": "scout"}}
        def args(revision, operations):
            return {"request_id": str(uuid4()), "expected_revision": revision, "operations": operations}

        remote.call("edit_encounter", {**args(0, [*combatants, start]), "dm_confirmed": True})
        turn = {**args(1, [{"type": "move_token", "token_id": "scout",
                            "position": {"x": 6.5, "y": 6.5, "z_ft": 0}}]),
                "actor_token_id": "scout", "advance": True, "attack": {
                    "target_token_id": "sentinel", "roll": {
                        "attack_bonus": 10, "ac": 17,
                        "damage": [{"formula": "1d2+2", "type": "slashing", "multiplied_on_crit": True}]}}}
        self.assertEqual("preview", remote.call("run_combat_turn", {**turn, "preview_only": True})["status"])
        self.assertEqual([], remote.call("read_roll_log", {})["entries"])
        with self.assertRaises(BridgeError):
            remote.call("run_combat_turn", turn)
        draw = faces(20, 20, 1, 2)
        with patch("battleboard.dice.roll",
                   side_effect=lambda formula, source: roll(formula, draw if source is secrets.randbelow else source)):
            applied = remote.call("run_combat_turn", {**turn, "dm_confirmed": True})
            retry = remote.call("run_combat_turn", {**turn, "dm_confirmed": True})
        self.assertEqual(applied["attack"], retry["attack"])
        self.assertEqual(2, retry["applied_revision"])
        state = remote.call("read_dm_state", {})["state"]
        self.assertEqual(17, state["tokens"][1]["hp"]["current"])
        self.assertEqual("sentinel", state["combat"]["turn_token_id"])
        self.assertEqual(6.5, state["tokens"][0]["x"])
        undo = remote.call("undo_encounter", {"expected_revision": 2, "dm_confirmed": True})["state"]
        self.assertEqual((24, 5.5, "scout"), (undo["tokens"][1]["hp"]["current"], undo["tokens"][0]["x"],
                                              undo["combat"]["turn_token_id"]))
        self.assertEqual(1, len(remote.call("read_roll_log", {})["entries"]))

    def test_remote_area_requires_review_and_rejects_stale_changes(self):
        remote = RemoteBridge(self.client.server_port, read_bridge_key(self.key_path), self.state["encounter_id"])
        args = {"request_id": str(uuid4()), "expected_revision": 0, "operations": [],
                "area": {"left": 4, "right": 8, "top": 5, "bottom": 8}}
        preview = remote.call("edit_encounter", {**args, "preview_only": True})
        self.assertEqual("Scout", preview["changes"]["tokens"][0]["before"]["name"])
        with self.assertRaises(BridgeError):
            remote.call("edit_encounter", {**args, "dm_confirmed": True})
        commit = {**args, "dm_confirmed": True, "preview_digest": preview["preview_digest"]}
        self.assertEqual(1, remote.call("edit_encounter", commit)["applied_revision"])
        self.assertEqual(1, remote.call("edit_encounter", commit)["applied_revision"])
        with self.assertRaises(BridgeError):
            remote.call("edit_encounter", {**args, "request_id": str(uuid4()), "preview_only": True})
        self.assertEqual(["sentinel", "wyvern"], [token["id"] for token in self.engine.snapshot()["tokens"]])

    def test_remote_mcp_cannot_read_or_edit_another_encounter(self):
        results = self.remote_messages([
            {"id": 2, "method": "tools/call", "params": {"name": "read_board"}},
            {"id": 3, "method": "tools/call", "params": {"name": "propose_move"}},
            {"id": 4, "method": "tools/call", "params": {"name": "apply_move", "arguments": {
                "request_id": self.move["request_id"], "expected_revision": 0, "token_id": "wyvern",
                "x": 12.5, "y": 9.5,
            }}},
        ], encounter=str(uuid4()))
        self.assertTrue(results[2]["result"]["isError"])
        self.assertNotIn("structuredContent", results[2]["result"])
        self.assertEqual(-32602, results[3]["error"]["code"])
        self.assertTrue(results[4]["result"]["isError"])
        self.assertEqual(self.state, self.engine.snapshot())

    def test_bridge_disabled_without_opt_in(self):
        disabled = self.serve(EditorServer(0, self.engine, self.path))
        code, bootstrap = self.call(disabled, "GET", "/api/state")
        self.assertEqual(200, code)
        self.assertFalse(bootstrap["bridge_enabled"])
        self.assertEqual(404, self.call(disabled, "GET", "/api/bridge-review")[0])

    def test_separate_authentication_and_minimal_read(self):
        self.assertEqual(read_bridge_key(self.key_path), open_bridge_key(self.key_path))
        self.assertEqual(403, self.call(self.client, "GET", "/bridge/state")[0])
        self.assertEqual(403, self.call(self.client, "GET", "/bridge/state", self.dm)[0])
        self.assertEqual(403, self.call(self.client, "GET", "/bridge/state", {**self.auth, "Host": "foreign.test"})[0])
        for path in ("/api/state", "/api/art?id=secret", "/api/bridge-review", "/api/bridge-portrait?id=secret", "/"):
            self.assertEqual(404, self.call(self.client, "GET", path, self.auth)[0])
        for path in ("/api/commands", "/api/bridge-review", "/api/bridge-review-all", "/bridge/apply"):
            self.assertEqual(404, self.call(self.client, "POST", path, self.auth, self.move)[0])
        self.assertEqual(404, self.call(self.editor, "GET", "/api/bridge-review", self.dm)[0])
        self.assertEqual(403, self.call(self.editor, "POST", "/api/undo",
                                       {**self.auth, "Origin": self.editor.url}, self.move)[0])
        self.assertEqual(403, self.call(self.client, "POST", "/bridge/edits", self.dm, self.move)[0])
        self.assertEqual(410, self.call(self.client, "POST", "/bridge/proposals", self.auth, self.move)[0])
        self.assertEqual(self.state, self.engine.snapshot())
        code, view = self.call(self.client, "GET", "/bridge/state", self.auth)
        self.assertEqual(200, code)
        self.assertEqual({"encounter_id", "revision", "arena", "tokens"}, view.keys())
        self.assertEqual({"id", "name", "kind", "out_of_combat", "x", "y", "absolute_z_ft", "footprint", "hp", "ac",
                          "support", "visibility", "portrait_asset_id", "portrait_crop", "player_portrait"},
                         view["tokens"][0].keys())
        self.assertEqual({"current": 18, "max": 18}, view["tokens"][0]["hp"])

    def test_remote_objects_can_be_placed_and_converted_without_exposing_stats(self):
        def call(message_id, tool, **arguments):
            return {"id": message_id, "method": "tools/call", "params": {"name": tool, "arguments": arguments}}

        place = {"request_id": str(uuid4()), "expected_revision": 0,
                 "token_id": "boulder", "name": "Boulder", "x": 17.5, "y": 12.5}
        convert = {"request_id": str(uuid4()), "expected_revision": 1,
                   "token_id": "wyvern", "kind": "object"}
        replies = self.remote_messages([
            call(2, "place_object", **place),
            call(3, "place_object", **place),
            call(4, "set_token_kind", **convert),
            call(5, "read_board"),
            call(6, "edit_status", request_id=convert["request_id"]),
            call(7, "place_object", **{**place, "request_id": str(uuid4()), "expected_revision": 2,
                                     "token_id": "outside", "x": 0}),
        ])
        data = {key: value["result"].get("structuredContent") for key, value in replies.items()}
        self.assertEqual(("applied", 1, "object", "boulder"),
                         tuple(data[2][field] for field in ("status", "applied_revision", "kind", "token_id")))
        self.assertEqual(data[2], data[3])
        self.assertEqual(data[4], data[6])
        self.assertTrue(replies[7]["result"]["isError"])
        self.assertEqual(2, data[5]["revision"])
        tokens = {token["id"]: token for token in data[5]["tokens"]}
        self.assertEqual({"id", "name", "kind", "hide_name", "out_of_combat", "x", "y", "footprint"},
                         tokens["wyvern"].keys())
        self.assertFalse(tokens["wyvern"]["hide_name"])
        self.assertEqual((17.5, 12.5), (tokens["boulder"]["x"], tokens["boulder"]["y"]))
        local = self.call(self.client, "GET", "/bridge/edits/" + convert["request_id"], self.auth)[1]
        self.assertEqual({"kind": {"before": "character", "after": "object"},
                          "hide_name": {"before": None, "after": False}}, local["changes"][0]["fields"])
        self.assertEqual(422, self.apply(self.edits(update("wyvern", ac=12)))[0])
        restored = self.edits(update("wyvern", kind="character"))
        self.assertEqual(200, self.apply(restored)[0])
        wyvern = self.engine.snapshot()["tokens"][2]
        self.assertEqual(self.state["tokens"][2]["hp"], wyvern["hp"])
        self.assertEqual(self.state["tokens"][2]["absolute_z_ft"], wyvern["absolute_z_ft"])

    def test_remote_object_name_can_be_hidden_at_placement_and_shown_again(self):
        def call(message_id, tool, **arguments):
            return {"id": message_id, "method": "tools/call", "params": {"name": tool, "arguments": arguments}}

        place = {"request_id": str(uuid4()), "expected_revision": 0, "token_id": "boulder",
                 "name": "Boulder", "x": 17.5, "y": 12.5, "hide_name": True}
        show = {"request_id": str(uuid4()), "expected_revision": 1, "token_id": "boulder", "hide_name": False}
        replies = self.remote_messages([
            call(2, "place_object", **place),
            call(3, "read_board"),
            call(4, "set_object_name_hidden", **{**show, "token_id": "scout"}),
            call(5, "set_object_name_hidden", **{**show, "hide_name": "false"}),
            call(6, "set_object_name_hidden", **show),
            call(7, "set_object_name_hidden", **show),
            call(8, "edit_status", request_id=show["request_id"]),
        ])
        self.assertTrue(replies[2]["result"]["structuredContent"]["hide_name"])
        self.assertTrue(replies[4]["result"]["isError"])
        self.assertTrue(replies[5]["result"]["isError"])
        boulder = replies[3]["result"]["structuredContent"]["tokens"][-1]
        self.assertEqual(("Boulder", True), (boulder["name"], boulder["hide_name"]))
        shown = replies[6]["result"]["structuredContent"]
        self.assertEqual((2, "boulder", False), (shown["applied_revision"], shown["token_id"], shown["hide_name"]))
        self.assertEqual(shown, replies[7]["result"]["structuredContent"])
        self.assertEqual(shown, replies[8]["result"]["structuredContent"])
        self.assertEqual("Boulder", self.player()["tokens"][-1]["name"])

    def test_remote_can_mark_a_token_out_of_combat_and_restore_it(self):
        def call(message_id, tool, **arguments):
            return {"id": message_id, "method": "tools/call", "params": {"name": tool, "arguments": arguments}}

        mark = {"request_id": str(uuid4()), "expected_revision": 0, "token_id": "scout", "out_of_combat": True}
        restore = {**mark, "request_id": str(uuid4()), "expected_revision": 1, "out_of_combat": False}
        results = self.remote_messages([
            call(2, "set_token_out_of_combat", **mark),
            call(3, "set_token_out_of_combat", **mark),
            call(4, "read_board"),
            call(5, "edit_status", request_id=mark["request_id"]),
            call(6, "set_token_out_of_combat", **restore),
            call(7, "read_board"),
        ])
        values = {key: result["result"].get("structuredContent") for key, result in results.items()}
        self.assertEqual((1, "scout", True),
                         tuple(values[2][key] for key in ("applied_revision", "token_id", "out_of_combat")))
        self.assertEqual(values[2], values[3])
        self.assertEqual(values[2], values[5])
        self.assertTrue(values[4]["tokens"][0]["out_of_combat"])
        self.assertEqual(2, values[6]["applied_revision"])
        self.assertFalse(values[7]["tokens"][0]["out_of_combat"])
        original = self.state["tokens"][0]
        self.assertEqual({**original, "out_of_combat": False}, EncounterEngine.open(self.path).snapshot()["tokens"][0])

    def test_move_commits_once_and_remains_undoable_after_restart(self):
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: self.apply(), range(2)))
        self.assertEqual(results[0], results[1])
        code, receipt = results[0]
        self.assertEqual(200, code)
        self.assertEqual(("applied", 1, {"x": 10.5, "y": 9.5}, {"x": 12.5, "y": 9.5}),
                         (receipt["status"], receipt["applied_revision"], receipt["from"], receipt["to"]))
        code, unchanged = self.call(self.editor, "GET", "/api/state?after_revision=1", self.dm)
        self.assertEqual(200, code)
        self.assertTrue(unchanged["unchanged"])
        self.assertNotIn("state", unchanged)
        _, fresh = self.call(self.editor, "GET", "/api/state?after_revision=1")
        self.assertEqual(1, fresh["state"]["revision"])
        status_path = f'/bridge/edits/{self.move["request_id"]}'
        self.assertEqual("applied", self.call(self.client, "GET", status_path, self.auth)[1]["status"])
        self.assertEqual((200, receipt), self.apply())
        self.assertEqual(409, self.apply({**self.move, "position": {"x": 13.5, "y": 9.5}})[0])
        reopened = EncounterEngine.open(self.path)
        token = reopened.snapshot()["tokens"][2]
        self.assertEqual((12.5, 9.5, 30), (token["x"], token["y"], token["absolute_z_ft"]))
        self.assertEqual(1, reopened.snapshot()["revision"])
        restarted = MoveBridge(reopened)
        self.assertEqual(1, restarted.status(self.move["request_id"])["applied_revision"])
        self.assertEqual(1, restarted.apply(self.move)["applied_revision"])
        with self.assertRaises(BridgeError) as error:
            restarted.apply({**self.move, "expected_revision": 1, "position": {"x": 14.5, "y": 9.5}})
        self.assertEqual(409, error.exception.status)
        self.assertEqual(self.state["tokens"], reopened.undo(expected_revision=1)["tokens"])

    def test_stale_edits_do_not_mutate_the_board(self):
        self.engine.submit({"encounter_id": self.state["encounter_id"], "expected_revision": 0,
                            "request_id": str(uuid4()), "operations": [
                                {"type": "set_token_properties", "token_id": "scout", "properties": {"name": "Scout II"}},
                            ]})
        before = self.engine.snapshot()
        self.assertEqual(409, self.apply()[0])
        self.assertEqual(before, self.engine.snapshot())

    def test_invalid_edits_leave_the_board_unchanged(self):
        for update in ({"token_id": "missing"}, {"position": {"x": 18, "y": 9}},
                       {"position": {"x": 10, "y": 9, "z_ft": 100}}, {"hp": 99},
                       {"operations": []}, {"position": {"x": 10.5, "y": 9.5}}):
            with self.subTest(update=update):
                self.assertEqual(422, self.apply({**self.move, **update})[0])
        self.assertEqual(400, self.apply({**self.move, "position": {"x": float("nan"), "y": 9}})[0])
        self.assertEqual(409, self.apply({**self.move, "expected_revision": 9})[0])
        self.assertEqual(self.state, self.engine.snapshot())

    def test_six_edit_types_apply_project_and_undo_as_one(self):
        initial = self.engine.submit({
            "encounter_id": self.state["encounter_id"], "expected_revision": 0, "request_id": str(uuid4()),
            "operations": [
                {"type": "set_token_properties", "token_id": "wyvern",
                 "properties": {"visibility": {"token": "player", "name": "player"}}},
                {"type": "set_combat", "combat": {"round": 1, "turn_token_id": "sentinel"}, "dm_confirmed": True},
            ],
        })
        self.assertEqual("Wyvern", self.player()["tokens"][0]["name"])
        raw = png(b"\x13\x45\x67")
        self.assertEqual(403, self.stage(b"", {})[0])
        self.assertEqual(422, self.stage(b"invalid")[0])
        asset_id = self.stage(raw)[1]["portrait_asset_id"]
        art_path = f"/api/art?id={asset_id}"
        self.assertEqual(404, self.call(self.editor, "GET", art_path, self.dm)[0])
        self.assertEqual(initial, self.engine.snapshot())
        self.assertFalse(self.artwork.directory.exists())

        payload = self.edits(
            add("test-scout"),
            update("test-scout", name="Scout Reinforcement"),
            {"type": "remove_token", "token_id": "sentinel"},
            update("scout", hp_delta=-10, ac=17, absolute_z_ft=15),
            update("scout", footprint={"w": 2, "h": 3}),
            update("scout", portrait_asset_id=asset_id, visibility={"token": "player", "portrait": "player"}),
            update("wyvern", visibility={"token": "dm"}),
        )
        code, receipt = self.apply(payload)
        self.assertEqual(200, code, receipt)
        self.assertEqual("applied", receipt["status"])
        changes = {row["token_id"]: row for row in receipt["changes"]}
        self.assertEqual("Scout Reinforcement", changes["test-scout"]["token_name"])
        self.assertEqual({"before": True, "after": None}, changes["sentinel"]["fields"]["active_turn"])
        self.assertEqual({"before": {"current": 18, "max": 18}, "after": {"current": 8, "max": 18}},
                         changes["scout"]["fields"]["hp"])
        self.assertEqual((200, raw), self.call(self.editor, "GET", art_path, self.dm))

        reopened = EncounterEngine.open(self.path)
        current = reopened.snapshot()
        self.assertEqual(2, current["revision"])
        self.assertEqual({"round": 1, "turn_token_id": None}, current["combat"])
        tokens = {token["id"]: token for token in current["tokens"]}
        self.assertNotIn("sentinel", tokens)
        self.assertEqual((17.5, 12.5), (tokens["test-scout"]["x"], tokens["test-scout"]["y"]))
        self.assertEqual((8, 17, 15, {"w": 2, "h": 3}, asset_id),
                         (tokens["scout"]["hp"]["current"], tokens["scout"]["ac"], tokens["scout"]["absolute_z_ft"],
                          tokens["scout"]["footprint"], tokens["scout"]["portrait_asset_id"]))
        player = self.player()
        self.assertEqual(["Scout Reinforcement"], [token["name"] for token in player["tokens"] if "name" in token])
        self.assertIn(player["tokens"][0]["portrait_asset_id"], player["assets"])
        restored = reopened.undo(expected_revision=2)
        for field in ("tokens", "assets", "combat"):
            self.assertEqual(initial[field], restored[field])
        redone = reopened.redo(expected_revision=3)
        for field in ("tokens", "assets", "combat"):
            self.assertEqual(current[field], redone[field])

    def test_failed_apply_leaves_no_receipt_and_can_be_retried(self):
        payload = self.edits(update("scout", hp_delta=-3))
        with patch.object(self.engine._store, "commit", side_effect=SaveError("simulated write failure")):
            self.assertEqual(500, self.apply(payload)[0])
        self.assertEqual(self.state, EncounterEngine.open(self.path).snapshot())
        path = f'/bridge/edits/{payload["request_id"]}'
        self.assertEqual(404, self.call(self.client, "GET", path, self.auth)[0])
        self.assertEqual(200, self.apply(payload)[0])
        self.assertEqual(15, self.engine.snapshot()["tokens"][0]["hp"]["current"])

    def test_multiple_undo_steps_restore_mixed_edits_in_one_save(self):
        self.assertEqual(200, self.apply()[0])
        manual = {"encounter_id": self.state["encounter_id"], "expected_revision": 1,
                  "request_id": str(uuid4()), "operations": [
                      {"type": "set_token_properties", "token_id": "scout", "properties": {"name": "Trail Scout"}},
                  ]}
        self.assertEqual(200, self.call(self.editor, "POST", "/api/commands", self.dm, manual)[0])
        self.assertEqual(200, self.apply(self.edits(update("scout", hp_delta=-3)))[0])
        last = self.engine.snapshot()
        edit = {"encounter_id": self.state["encounter_id"], "expected_revision": 3, "steps": 3}
        with patch.object(self.engine._store, "commit", side_effect=SaveError("simulated write failure")):
            self.assertEqual(500, self.call(self.editor, "POST", "/api/undo", self.dm, edit)[0])
        self.assertEqual(last, self.engine.snapshot())
        self.assertEqual(422, self.call(self.editor, "POST", "/api/undo", self.dm, {**edit, "steps": 4})[0])
        self.assertEqual(422, self.call(self.editor, "POST", "/api/undo", self.dm, {**edit, "steps": True})[0])
        self.assertEqual(409, self.call(self.editor, "POST", "/api/undo", self.dm,
                                       {**edit, "expected_revision": 2})[0])

        code, result = self.call(self.editor, "POST", "/api/undo", self.dm, edit)
        self.assertEqual(200, code)
        self.assertEqual((4, 0, 3), (result["state"]["revision"], result["undo_count"], result["redo_count"]))
        self.assertEqual(self.state["tokens"], result["state"]["tokens"])
        reopened = EncounterEngine.open(self.path)
        self.assertEqual({"revision": 4, "type": "undo", "steps": 3}, reopened.history()[-1])
        first = reopened.redo(expected_revision=4)
        self.assertEqual(("Scout", 18, 12.5),
                         (first["tokens"][0]["name"], first["tokens"][0]["hp"]["current"], first["tokens"][2]["x"]))
        second = reopened.redo(expected_revision=5)
        self.assertEqual(("Trail Scout", 18), (second["tokens"][0]["name"], second["tokens"][0]["hp"]["current"]))
        self.assertEqual(last["tokens"], reopened.redo(expected_revision=6)["tokens"])

    def test_legacy_bulk_receipt_survives_reopen(self):
        self.assertEqual(200, self.apply()[0])
        saved = json.loads(self.path.read_text(encoding="utf-8"))
        old_ids = [str(uuid4()), str(uuid4())]
        history = saved["history"][-1]
        history["request_id"] = f"bridge-bulk-{uuid4()}"
        history["bridge_request_ids"] = old_ids
        del history["bridge_digest"]
        self.path.write_text(json.dumps(saved), encoding="utf-8")
        reopened = MoveBridge(EncounterEngine.open(self.path))
        for request_id in old_ids:
            self.assertEqual({"request_id": request_id, "status": "applied", "applied_revision": 1},
                             reopened.status(request_id))

    def test_invalid_batch_never_applies_partial_changes(self):
        invalid_edits = [
            update("scout", hp={"max": 5}),
            update("scout", portrait_asset_id="../../arbitrary.png"),
            update("scout", visibility={"conditions": "player"}),
            update("scout", footprint={"w": 20}),
            update("scout", footprint={"w": True}, ac=16),
            update("scout", hp={"current": 18.0}, ac=16),
            {"type": "put_asset", "asset_id": "forbidden", "asset": {"kind": "portrait", "filename": "anything.png"}},
            {"type": "remove_token", "token_id": "missing"},
        ]
        for invalid in invalid_edits:
            with self.subTest(operation=invalid):
                self.assertEqual(422, self.apply(self.edits(add("test-scout"), invalid))[0])
        self.assertEqual(self.state, EncounterEngine.open(self.path).snapshot())

    def test_portrait_replacement_keeps_existing_privacy_and_can_be_revealed(self):
        first = self.stage(png(b"\xa0\x10\x55"))[1]["portrait_asset_id"]
        second = self.stage(png(b"\x10\xa0\x55"))[1]["portrait_asset_id"]
        first_upload = self.edits(update("scout", portrait_asset_id=first, visibility={"token": "player"}))
        self.assertEqual(200, self.apply(first_upload)[0])
        self.assertEqual(1, len(self.player()["assets"]))

        private = self.edits(update("scout", visibility={"portrait": "dm"}))
        self.assertEqual(200, self.apply(private)[0])

        replace = self.edits(update("scout", portrait_asset_id=second, portrait_crop={"x": .7, "y": .3, "zoom": 2}))
        code, proposal = self.apply(replace)
        self.assertEqual(200, code, proposal)
        self.assertEqual(first, proposal["changes"][0]["fields"]["portrait"]["before"]["id"])
        self.assertEqual({}, self.player()["assets"])
        reveal = self.edits(update("scout", visibility={"portrait": "player"}))
        self.assertEqual(200, self.apply(reveal)[0])
        player = self.player()
        self.assertEqual({"x": .7, "y": .3, "zoom": 2}, player["tokens"][0]["portrait_crop"])
        self.assertEqual(1, len(player["assets"]))
