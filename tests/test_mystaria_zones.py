"""Synthetic temporary zone lifecycle, visibility and 3D contact."""
import tempfile
import unittest
from pathlib import Path
from uuid import uuid4

from battleboard import dm_commands, schema, targeting
from battleboard.engine import EncounterEngine
from battleboard.player_view import player_view
from battleboard.png_backup import tactical_backup
from test_mystaria_actions import op, send, advance


def zone(ident="zone", **extras):
    return {"id":ident,"name":"Private field name","x":3,"y":2,"width":1,"height":1,
            "elevation_ft":0,"height_ft":5,"color":"#ac83ec","shape":"rectangle",
            "visibility":{"terrain":"dm"},"terrain_properties":{"category":"ordinary"},**extras}


class ZoneTests(unittest.TestCase):
    def setUp(self):
        root=tempfile.TemporaryDirectory();self.addCleanup(root.cleanup)
        self.path=Path(root.name)/"synthetic.json"
        self.engine=EncounterEngine.create(self.path,schema.new_encounter(18,13,ruleset="mystaria"))
        send(self.engine,*({"type":"add_token","token":{"id":ident,"name":ident,"x":x,"y":2.5,"absolute_z_ft":0,
               "height_ft":5,"footprint":{"w":1,"h":1},"initiative":score,"player_character":False}}
               for ident,x,score in (("actor",1.5,20),("target",5.5,10))),advance())

    def put(self, z):
        return send(self.engine,op("put_mystaria_zone",zone=z))

    def test_distinct_zone_move_persist_undo_and_expiry(self):
        z=zone(expires_at_elapsed_round=1,source_token_id="actor")
        s=self.put(z)
        self.assertEqual([],s["terrain"])
        self.assertEqual([z],s["mystaria_zones"])
        self.assertEqual(s,EncounterEngine.open(self.path).snapshot())
        moved=self.put({**z,"x":4})
        self.assertEqual(4,moved["mystaria_zones"][0]["x"])
        restored=self.engine.undo(expected_revision=moved["revision"])
        self.assertEqual(3,restored["mystaria_zones"][0]["x"])
        send(self.engine,advance("actor"))
        s=send(self.engine,advance("target"))
        self.assertEqual(1,s["combat"]["elapsed_rounds"])
        self.assertEqual([],s["mystaria_zones"])
        self.assertEqual([],s["terrain"])
        self.assertEqual("zone",self.engine.undo(expected_revision=s["revision"])["mystaria_zones"][0]["id"])

    def test_configured_contact_not_every_visual_effect_and_private_projection(self):
        visual=zone()
        sm=zone("smoke",terrain_properties={"category":"smoke"},visibility={"terrain":"player"})
        barrier=zone("barrier",terrain_properties={"category":"wall","blocks_effect":True,"cover":"Private ruling"})
        send(self.engine,*[op("put_mystaria_zone",zone=z) for z in (visual,sm,barrier)])
        s=self.engine.snapshot()
        result=targeting.preview(s,{"expected_revision":s["revision"],"path":{"source_token_id":"actor","target_token_id":"target",
                                 "source_z_ft":2,"target_z_ft":2}})
        contacts=result["path"]["terrain_contacts"]
        self.assertEqual({"smoke","barrier"},{c["zone_id"] for c in contacts})
        self.assertTrue(next(c for c in contacts if c["zone_id"]=="barrier")["blocks_effect"])
        self.assertIsNone(result["legal_targeting"])
        visible=player_view(s,lambda _:b"")["mystaria_zones"]
        self.assertEqual(1,len(visible))
        self.assertNotIn("name",visible[0]);self.assertNotIn("terrain_properties",visible[0])
        self.assertNotIn("mystaria_zones",tactical_backup(s)["state"])
        self.assertEqual(s,self.engine.snapshot())

    def test_remote_preview_exact_and_pf_reject(self):
        s=self.engine.snapshot()
        args={"request_id":str(uuid4()),"expected_revision":s["revision"],"operations":[op("put_mystaria_zone",zone=zone())]}
        p=dm_commands.submit(self.engine,self.path,s["encounter_id"],{**args,"preview_only":True})
        self.assertEqual("zone",p["changes"]["mystaria_zones"][0]["id"])
        self.assertEqual(s,self.engine.snapshot())
        with self.assertRaises(schema.ValidationError):
            dm_commands.submit(self.engine,self.path,s["encounter_id"],{**args,"dm_confirmed":True})
        dm_commands.submit(self.engine,self.path,s["encounter_id"],{**args,"dm_confirmed":True,"preview_digest":p["preview_digest"]})
        s=self.engine.snapshot()
        with self.assertRaises(schema.ValidationError):
            self.put(zone(x=-1))
        self.assertEqual(s,self.engine.snapshot())
        pf=EncounterEngine(schema.new_encounter(18,13,ruleset="pf1e"))
        with self.assertRaises(schema.ValidationError):
            send(pf,op("put_mystaria_zone",zone=zone()))
