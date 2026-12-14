"""Synthetic terrain-layer paint/erase/fill, separate from rules and ordinary regions."""
import tempfile
import unittest
from pathlib import Path
from uuid import uuid4

from battleboard import dm_commands,schema
from battleboard.engine import EncounterEngine
from test_mystaria_actions import op, send

BRUSH={"elevation_ft":0,"color":"#857354","terrain_properties":{"category":"mud","movement_cost_multiplier":2},
       "visibility":{"terrain":"dm"}}


def paint(layer="ground",**selection):
    return op("paint_mystaria_tiles",layer_id=layer,action="paint",brush=BRUSH,**selection)


def erase(layer="ground",**selection):
    return op("paint_mystaria_tiles",layer_id=layer,action="erase",**selection)


class PaintTests(unittest.TestCase):
    def setUp(self):
        root=tempfile.TemporaryDirectory();self.addCleanup(root.cleanup)
        self.path=Path(root.name)/"synthetic.json"
        self.engine=EncounterEngine.create(self.path,schema.new_encounter(18,13,ruleset="mystaria"))
        self.region={"id":"existing","x":1,"y":1,"width":3,"height":3,"elevation_ft":3}
        send(self.engine,{"type":"put_terrain","terrain":self.region})

    def test_paint_fill_replace_erase_only_named_layer_and_undo(self):
        state=send(self.engine,paint(rectangle={"left":1,"top":1,"right":3,"bottom":3}),paint("hazards",tiles=[[1,1]]))
        self.assertEqual(6,len(state["terrain"]))
        ground={r["id"] for r in state["terrain"] if r.get("paint_layer")=="ground"}
        s=send(self.engine,{**paint(tiles=[[1,1]]),"brush":{**BRUSH,"terrain_properties":{"category":"sand"}}})
        self.assertEqual(ground,{r["id"] for r in s["terrain"] if r.get("paint_layer")=="ground"})
        tile=next(r for r in s["terrain"] if r.get("paint_layer")=="ground" and r["x"]==1 and r["y"]==1)
        self.assertEqual("sand",tile["terrain_properties"]["category"])
        self.assertEqual(s,EncounterEngine.open(self.path).snapshot())
        result=send(self.engine,erase(rectangle={"left":1,"top":1,"right":3,"bottom":3}))
        self.assertEqual(2,len(result["terrain"]))
        self.assertEqual(self.region,result["terrain"][0])
        self.assertEqual("hazards",result["terrain"][1]["paint_layer"])
        restored=self.engine.undo(expected_revision=result["revision"])
        self.assertEqual(s["terrain"],restored["terrain"])

    def test_invalid_paint_and_tile_identity(self):
        s=send(self.engine,paint(tiles=[[3,3]]))
        cell=s["terrain"][-1]
        for bad in (paint(tiles=[[3,3],[3,3]]),paint(tiles=[[18,3]]),
                    paint(rectangle={"left":3,"top":3,"right":3,"bottom":5}),
                    paint(tiles=[[3,3]],rectangle={"left":1,"top":1,"right":2,"bottom":2}),
                    {"type":"put_terrain","terrain":{**cell,"x":4}},
                    {"type":"put_terrain","terrain":{**cell,"paint_layer":"other"}}):
            with self.assertRaises(schema.ValidationError):
                send(self.engine,bad)
            self.assertEqual(s,self.engine.snapshot())
        pf=EncounterEngine(schema.new_encounter(18,13,ruleset="pf1e"))
        with self.assertRaises(schema.ValidationError):
            send(pf,paint(tiles=[[1,1]]))

    def test_remote_requires_review(self):
        s=self.engine.snapshot()
        args={"request_id":str(uuid4()),"expected_revision":s["revision"],"operations":[paint(tiles=[[3,3],[4,4]])]}
        p=dm_commands.submit(self.engine,self.path,s["encounter_id"],{**args,"preview_only":True})
        self.assertEqual(2,len(p["changes"]["terrain"]))
        self.assertEqual(s,self.engine.snapshot())
        with self.assertRaises(schema.ValidationError):
            dm_commands.submit(self.engine,self.path,s["encounter_id"],{**args,"dm_confirmed":True})
        applied=dm_commands.submit(self.engine,self.path,s["encounter_id"],{**args,"dm_confirmed":True,"preview_digest":p["preview_digest"]})
        self.assertEqual(s["revision"]+1,applied["applied_revision"])
        self.assertEqual(3,len(self.engine.snapshot()["terrain"]))
