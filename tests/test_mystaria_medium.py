"""Synthetic five-foot material lifecycle, exposure and reviewed bridge."""
import tempfile
import unittest
from pathlib import Path
from uuid import uuid4
from copy import deepcopy

from battleboard import schema, targeting, dm_commands
from battleboard.engine import EncounterEngine
from battleboard.png_backup import tactical_backup
from battleboard.player_view import player_view
from battleboard.rulesets.movement import current_turn
from test_mystaria_movement import tok, submit, turn, configure, begin, move, op

# Stable synthetic identifiers and known HP; no campaign data.
def tile(ident, phase="fire", x=4, y=2, z=0, power=None, age=None, visibility="dm"):
    return {"id":ident,"phase":phase,"x":x,"y":y,"elevation_ft":z,"source_power":power,
            "ash_age_seconds":age,"visibility":visibility}

def medium(kind,**inputs):
    return op("update_mystaria_medium",method=kind,inputs=inputs,reason="DM confirmed synthetic material/action/contact")

def record(*tiles):
    return medium("record",tiles=list(tiles))

def phase(s,ident):
    return next(r["mystaria_medium"] for r in s["terrain"] if r["id"]==ident)


class MediumTests(unittest.TestCase):
    def make(self,path=None,ruleset="mystaria",scale=5):
        state=schema.new_encounter(20,20,ruleset=ruleset)
        state["arena"]["feet_per_square"]=scale
        e=EncounterEngine.create(path,state) if path else EncounterEngine(state)
        t={**tok("hero"),"hp":{"current":100,"max":100}}
        if ruleset=="mystaria":
            from battleboard.rulesets.resources import blank_resources
            r=blank_resources();r.update(qualifying_hero=False,unconscious=False,knockout_count=0)
            t["mystaria_resources"]=r
        submit(e,{"type":"add_token","token":t})
        turn(e)
        return e
    def test_dry_ash_timing_and_static_cost(self):
        e=self.make()
        submit(e,record(tile("fire",power=80)))
        s=submit(e,medium("extinguish",fire_id="fire",method="dry",counter_id=None))
        self.assertEqual({"phase":"hot_ash","source_power":80,"ash_age_seconds":0},phase(s,"fire"))
        s=submit(e,medium("age",seconds=59))
        self.assertEqual(59,phase(s,"fire")["ash_age_seconds"])
        s=submit(e,medium("age",seconds=1))
        self.assertEqual({"phase":"cold_ash","source_power":None,"ash_age_seconds":None},phase(s,"fire"))
        self.assertEqual(2,s["terrain"][0]["terrain_properties"]["movement_cost_multiplier"])
        undo=e.undo(expected_revision=s["revision"])
        self.assertEqual("hot_ash",phase(undo,"fire")["phase"])
        redo=e.redo(expected_revision=undo["revision"])
        self.assertEqual("cold_ash",phase(redo,"fire")["phase"])
    def test_water_ice_and_exclusive_layers(self):
        e=self.make()
        submit(e,record(tile("fire",power=80),tile("fire2",x=6,power=80),tile("puddle","puddle",x=3),tile("ice","ice",x=7)))
        s=submit(e,medium("extinguish",fire_id="fire",method="puddle",counter_id="puddle"))
        self.assertEqual("cold_ash",phase(s,"fire")["phase"])
        self.assertEqual("steam",phase(s,"puddle")["phase"])
        self.assertEqual(4,next(r for r in s["terrain"] if r["id"]=="puddle")["x"])
        before=e.snapshot()
        with self.assertRaisesRegex(schema.ValidationError,"unspent"):
            submit(e,medium("extinguish",fire_id="fire2",method="puddle",counter_id="puddle"))
        self.assertEqual(before,e.snapshot())
        s=submit(e,medium("extinguish",fire_id="fire2",method="ice",counter_id="ice"))
        self.assertEqual("cold_ash",phase(s,"fire2")["phase"])
        self.assertEqual("water",phase(s,"ice")["phase"])
        self.assertNotIn("smoke",[r["terrain_properties"]["category"] for r in s["terrain"]])
    def test_record_constraints_and_generic_guard(self):
        e=self.make()
        s=submit(e,record(tile("fire",power=80)))
        with self.assertRaisesRegex(schema.ValidationError,"incompatible"):
            submit(e,record(tile("puddle","puddle")))
        # Different surface elevation legitimately separates material.
        submit(e,record(tile("upper","ice",z=10)))
        before=e.snapshot()
        r=deepcopy(s["terrain"][0]);r.pop("mystaria_medium")
        with self.assertRaisesRegex(schema.ValidationError,"managed"):
            submit(e,{"type":"put_terrain","terrain":r})
        with self.assertRaisesRegex(schema.ValidationError,"managed"):
            submit(e,{"type":"remove_terrain","terrain_id":"fire"})
        with self.assertRaises(schema.ValidationError):
            submit(e,record(tile("fire",x=9)))
        with self.assertRaises(schema.ValidationError):
            submit(e,medium("remove",tile_ids=["fire"],positional_correction=False))
        self.assertEqual(before,e.snapshot())
        e=self.make(ruleset="pf1e")
        with self.assertRaises(schema.ValidationError):submit(e,record(tile("fire")))
        e=self.make(scale=10)
        with self.assertRaises(schema.ValidationError):submit(e,record(tile("fire")))
    def test_exposure_once_per_victim_turn_douse_separate(self):
        e=self.make()
        submit(e,record(tile("hot","hot_ash",power=160,age=0),tile("fire",x=5,power=120)))
        s=submit(e,medium("expose",token_id="hero",tile_id="hot",visibility="dm"))
        tr=s["tokens"][0]["mystaria_statuses"][0]
        self.assertEqual(80,tr["buildup"])
        self.assertEqual(0,tr["severity"])
        before=e.snapshot()
        with self.assertRaisesRegex(schema.ValidationError,"already recorded"):
            submit(e,medium("expose",token_id="hero",tile_id="fire",visibility="dm"))
        self.assertEqual(before,e.snapshot())
        turn(e,2)
        s=submit(e,medium("expose",token_id="hero",tile_id="fire",visibility="dm"))
        tr=s["tokens"][0]["mystaria_statuses"][0]
        self.assertEqual(200,tr["buildup"])
        self.assertEqual(2,tr["severity"])
        self.assertIsNone(tr["named_effect"]["burning_next"])
        # Extinguishing terrain is not creature dousing.
        s=submit(e,medium("extinguish",fire_id="fire",method="dry",counter_id=None))
        self.assertEqual(2,s["tokens"][0]["mystaria_statuses"][0]["severity"])
        s=submit(e,medium("douse",token_id="hero"))
        tr=s["tokens"][0]["mystaria_statuses"][0]
        self.assertEqual((0,0,None,None),(tr["buildup"],tr["severity"],tr["active_due_round"],tr["buildup_due_round"]))
        self.assertNotIn("named_effect",tr)
        with self.assertRaisesRegex(schema.ValidationError,"already recorded"):
            submit(e,medium("expose",token_id="hero",tile_id="hot",visibility="dm"))
        turn(e,1)
        with self.assertRaisesRegex(schema.ValidationError,"already recorded"):
            submit(e,medium("expose",token_id="hero",tile_id="hot",visibility="dm"))
        turn(e,None,None);turn(e,1)
        self.assertEqual([],e.snapshot()["mystaria_fire_exposures"])
    def test_cooling_and_unknown_power(self):
        e=self.make()
        submit(e,record(tile("hot","hot_ash",age=20),tile("fire",x=5)))
        with self.assertRaisesRegex(schema.ValidationError,"known eligible source Power"):
            submit(e,medium("expose",token_id="hero",tile_id="hot",visibility="dm"))
        s=submit(e,medium("cool",tile_ids=["hot"]))
        self.assertEqual("cold_ash",phase(s,"hot")["phase"])
        with self.assertRaises(schema.ValidationError):submit(e,medium("cool",tile_ids=["hot"]))
        with self.assertRaises(schema.ValidationError):submit(e,medium("expose",token_id="hero",tile_id="fire",visibility="dm"))
    def test_hot_and_cold_ash_walking_cost_and_flight(self):
        e=self.make()
        submit(e,record(tile("hot","hot_ash",power=100,age=3),tile("cold","cold_ash",x=5)))
        s=e.snapshot();args={"expected_revision":s["revision"],"movement":{"token_id":"hero","path":[{"x":7.5,"y":2.5,"z_ft":0}],"mode":"walk"}}
        r=targeting.preview(s,args)["movement"]
        self.assertAlmostEqual(35,r["configured_walk_cost_ft"])
        self.assertTrue(r["exposure_review_required"])
        configure(e,"layered_euclidean");begin(e,"dash")
        state=submit(e,move(7.5,cost=None))
        self.assertAlmostEqual(35,current_turn(state)["spent_ft"])
        self.assertEqual([],state.get("mystaria_fire_exposures",[]))
        # A flyer at another elevation doesn't touch surface ash.
        s=submit(e,{"type":"move_token","token_id":"hero","position":{"x":2.5,"y":2.5,"z_ft":10,"support":"air"}})
        r=targeting.preview(s,{"expected_revision":s["revision"],"movement":{"token_id":"hero","path":[{"x":7.5,"y":2.5,"z_ft":10}],"mode":"fly"}})["movement"]
        self.assertEqual([],r["terrain_contacts"])
    def test_preview_digest_reload_and_redacted_source_power(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"medium.json"
            e=self.make(path)
            args={"request_id":str(uuid4()),"expected_revision":e.snapshot()["revision"],"operations":[record(tile("fire",power=80,visibility="player"))]}
            ident=e.snapshot()["encounter_id"]
            preview=dm_commands.submit(e,path,ident,{**args,"preview_only":True})
            self.assertEqual("record",preview["changes"]["medium_events"][0]["kind"])
            with self.assertRaises(schema.ValidationError):dm_commands.submit(e,path,ident,{**args,"dm_confirmed":True})
            command={**args,"dm_confirmed":True,"preview_digest":preview["preview_digest"]}
            applied=dm_commands.submit(e,path,ident,command)
            again=dm_commands.submit(EncounterEngine.open(path),path,ident,command)
            self.assertEqual(applied["applied_revision"],again["applied_revision"])
            s=e.snapshot()
            self.assertEqual(80,phase(s,"fire")["source_power"])
            t=tactical_backup(s)["state"]
            schema.validate_state(t)
            self.assertIsNone(phase(t,"fire")["source_power"])
            public=player_view(s,lambda _:None)
            self.assertEqual({"phase":"fire"},public["terrain"][0]["mystaria_medium"])
            self.assertNotIn("source_power",str(public))

    def test_reviewed_round_fire_production_and_smoke_stacking(self):
        e=self.make()
        submit(e,record(*[tile("f"+str(i),x=3+i,power=50) for i in range(4)]))
        def placement(id,x,y=3):
            return {"id":id,"x":x,"y":y,"elevation_ft":0,"visibility":"dm"}
        data={"new_fire_tiles":[placement("new",8,2)],
              "smoke_tiles":[placement("s"+str(i),4) for i in range(4)],
              "spread_rounding":"exact","smoke_basis":"starting_fire"}
        before=e.snapshot()
        with self.assertRaisesRegex(schema.ValidationError,"25%"):
            submit(e,medium("round_fire",**{**data,"new_fire_tiles":[placement("new",8,2),placement("another",9,2)]}))
        with self.assertRaisesRegex(schema.ValidationError,"one smoke"):
            submit(e,medium("round_fire",**{**data,"smoke_tiles":data["smoke_tiles"][:3]}))
        self.assertEqual(before,e.snapshot())
        s=submit(e,medium("round_fire",**data))
        self.assertEqual([1],s["mystaria_fire_rounds"])
        self.assertIsNone(phase(s,"new")["source_power"])
        self.assertEqual(4,sum(r["mystaria_medium"]["phase"]=="smoke" for r in s["terrain"]))
        with self.assertRaisesRegex(schema.ValidationError,"already recorded"):
            submit(e,medium("round_fire",**data))
        turn(e,2)
        with self.assertRaisesRegex(schema.ValidationError,"fractional"):
            submit(e,medium("round_fire",**data))
        data2={"new_fire_tiles":[],"smoke_tiles":[placement("next"+str(i),5) for i in range(5)],
               "spread_rounding":"down","smoke_basis":"starting_fire"}
        s=submit(e,medium("round_fire",**data2))
        self.assertEqual([1,2],s["mystaria_fire_rounds"])
        self.assertEqual([1,2],tactical_backup(s)["state"]["mystaria_fire_rounds"])
        turn(e,1)
        with self.assertRaisesRegex(schema.ValidationError,"already recorded"):
            submit(e,medium("round_fire",**data2))
