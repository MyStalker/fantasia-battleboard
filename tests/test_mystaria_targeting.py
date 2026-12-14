"""Synthetic private geometry previews and canon smoke arithmetic."""
import unittest
from battleboard import schema, targeting
from battleboard.engine import EncounterEngine, RevisionConflict
from test_mystaria_geometry import token, submit, terrain


class TargetingTests(unittest.TestCase):
    def setUp(self):
        self.engine = EncounterEngine(schema.new_encounter(18,13,ruleset="mystaria"))
        self.state = submit(self.engine,
            {"type":"add_token","token":token("source",0,"ground",x=1.5,y=2.5)},
            {"type":"add_token","token":token("target",0,"ground",x=5.5,y=2.5)},
            {"type":"add_token","token":token("flyer",20,"air",x=5.5,y=2.5)},
            {"type":"add_token","token":token("unknown",-5,None,x=5.5,y=2.5,height_ft=None)},
            {"type":"put_terrain","terrain":{**terrain("barrier",0,"wall",blocks_sight=True,blocks_effect=True,cover="DM cover"),"x":3,"y":2,"width":1,"height":1,"height_ft":5}},
            {"type":"put_terrain","terrain":{**terrain("upper",10,"wall",blocks_sight=True),"x":3,"y":2,"width":1,"height":1,"height_ft":5}},
            {"type":"put_terrain","terrain":{**terrain("smoke",0,"smoke"),"x":2,"y":2,"width":2,"height":1}},
            {"type":"put_terrain","terrain":{**terrain("decor",0,"ordinary"),"x":2,"y":2,"width":1,"height":1,"height_ft":5}})
        self.path={"source_token_id":"source","target_token_id":"target","source_z_ft":2,"target_z_ft":2}

    def preview(self, **args):
        result=targeting.preview(self.engine.snapshot(),{"expected_revision":self.state["revision"],**args})
        self.assertEqual(self.state,self.engine.snapshot())
        return result

    def test_volume_contacts_and_unknown_height(self):
        result=self.preview(path=self.path)
        self.assertIsNone(result["legal_targeting"])
        self.assertEqual(20,result["path"]["sightline_ft"])
        contacts={item["terrain_id"]:item for item in result["path"]["terrain_contacts"]}
        self.assertEqual({"barrier","smoke"},set(contacts))
        self.assertEqual("intersects_volume",contacts["barrier"]["contact"])
        self.assertEqual("unknown_vertical_extent",contacts["smoke"]["contact"])
        self.assertIsNone(result["path"]["smoke"])

    def test_smoke_confirmed_endpoint_and_sense(self):
        smoke={"tiles":[[x,2] for x in range(1,6)],"endpoint_tiles":[[1,2],[5,2]],"smoke_sense":False,"dm_confirmed":True}
        result=self.preview(path={**self.path,"smoke":smoke})["path"]["smoke"]
        self.assertEqual(-10,result["attack_modifier"])
        self.assertTrue(result["smoke_prevents_sight_and_direct_attack"])
        result=self.preview(path={**self.path,"smoke":{**smoke,"smoke_sense":True}})["path"]["smoke"]
        self.assertEqual(-6,result["attack_modifier"])
        self.assertFalse(result["smoke_prevents_sight_and_direct_attack"])
        for bad in ({"endpoint_tiles":[]},{"dm_confirmed":False},{"tiles":[[1,2],[5,2],[5,3]]},{"tiles":[[1,2],[1,2],[5,2]]}):
            with self.assertRaises(schema.ValidationError):
                self.preview(path={**self.path,"smoke":{**smoke,**bad}})

    def test_shapes_and_vertical_candidates(self):
        for shape in ({"shape":"circle","center":[5.5,2.5],"radius_ft":1},
                      {"shape":"rectangle","from":[5,2],"to":[6,3]},
                      *({"shape":name,"vertices":[[5,2],[6,2],[6,3],[5,3]]} for name in ("line","cone","polygon"))):
            result=self.preview(area={**shape,"bottom_ft":0,"top_ft":5})
            self.assertEqual({"target":"intersects_volume","unknown":"unknown_height"},
                             {c["token_id"]:c["contact"] for c in result["area"]["candidates"]})
        result=self.preview(area={"shape":"circle","center":[5.5,2.5],"radius_ft":1,"bottom_ft":20,"top_ft":25})
        self.assertIn("flyer",[c["token_id"] for c in result["area"]["candidates"]])
        self.assertNotIn("target",[c["token_id"] for c in result["area"]["candidates"]])

    def test_stale_pf_and_invalid(self):
        with self.assertRaises(RevisionConflict):
            targeting.preview(self.state,{"expected_revision":0,"path":self.path})
        with self.assertRaises(schema.ValidationError):
            targeting.preview(schema.new_encounter(18,13,ruleset="pf1e"),{"expected_revision":0,"path":self.path})
        for bad in ({"source_z_ft":6},{"target_token_id":"fake"},{"target_z_ft":-1}):
            with self.assertRaises(schema.ValidationError):
                self.preview(path={**self.path,**bad})
