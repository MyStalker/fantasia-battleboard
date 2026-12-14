"""Synthetic layered movement and terrain cost/obstruction regression."""
import unittest

from battleboard import schema, targeting, traversal
from battleboard.engine import EncounterEngine, RevisionConflict
from battleboard.rulesets.movement import current_turn
from test_mystaria_movement import tok, submit, turn, configure, begin, move, op


def region(name, x=4, y=2, w=2, h=1, z=0, category="mud", shape="rectangle", height=None, **props):
    d={"id":name,"x":x,"y":y,"width":w,"height":h,"elevation_ft":z,"shape":shape,
       "terrain_properties":{"category":category,**props}}
    if height is not None:
        d["height_ft"]=height
    return d


def add(e,*regions):
    return submit(e,*({"type":"put_terrain","terrain":r} for r in regions))


def path(e,x,y=2.5,z=0,mode="walk",support=None,actor="hero"):
    s=e.snapshot()
    args={"token_id":actor,"path":[{"x":x,"y":y,"z_ft":z}],"mode":mode}
    if support is not None:
        args["support"]=support
    result=targeting.preview(s,{"expected_revision":s["revision"],"movement":args})["movement"]
    assert e.snapshot()==s
    return result


class TraversalTests(unittest.TestCase):
    def make(self,z=0,support="ground",height=5):
        e=EncounterEngine(schema.new_encounter(30,30,ruleset="mystaria"))
        submit(e,{"type":"add_token","token":{**tok("hero"),"absolute_z_ft":z,"support":support,"height_ft":height}})
        return e
    def test_partial_swept_circle_and_tangent(self):
        disk=region("disk",x=4,y=4,w=2,h=2,category="wall",shape="circle",height=5,traversable=False)
        # Bounding box corner is empty: a wide path can miss the disk despite bounding-box contact.
        self.assertIsNone(traversal.horizontal((3,3,0),(3.6,3.6,0),disk,.5,.5))
        self.assertIsNotNone(traversal.horizontal((3,3,0),(4.1,4.1,0),disk,.5,.5))
        e=self.make()
        add(e,region("wall",x=4,y=3,w=2,h=1,height=5,category="wall",traversable=False))
        r=path(e,7.5)
        self.assertEqual("boundary_only",r["terrain_contacts"][0]["segments"][0]["contact"])
        self.assertEqual([],r["configured_restrictions"])
        r=path(e,7.5,y=2.9)
        self.assertEqual("volume_overlap",r["terrain_contacts"][0]["segments"][0]["contact"])
        self.assertTrue(r["configured_restrictions"])
    def test_layered_water_platform_and_bodies(self):
        e=self.make(-8,"submerged")
        add(e,region("pool",x=4,w=4,z=0,category="deep_water",water_depth_ft=12,required_modes=["swim"]),
            region("platform",x=4,w=4,z=4,height=2,category="platform",traversable=False),
            region("subwall",x=5,w=1,z=-12,height=8,category="wall",traversable=False))
        submit(e,{"type":"add_token","token":{**tok("flyer",6.5),"absolute_z_ft":15,"support":"air"}},
               {"type":"add_token","token":{**tok("mer",6.5),"absolute_z_ft":-8,"support":"submerged"}})
        r=path(e,6.5,z=-8,mode="swim",support="submerged")
        contacts={c["terrain_id"]:c for c in r["terrain_contacts"]}
        self.assertEqual({"pool","subwall"},set(contacts))
        self.assertEqual("submerged_vertical_extent",r["water_positions"][0]["destination"]["relation"])
        self.assertEqual(-12,r["water_positions"][0]["destination"]["bed_ft"])
        self.assertEqual(["mer"],[c["token_id"] for c in r["body_contacts"]])
        self.assertTrue(any("subwall" in x for x in r["configured_restrictions"]))
        self.assertIsNone(r["configured_walk_cost_ft"])
        e=self.make(15,"air")
        add(e,region("pool",x=4,w=4,category="deep_water",water_depth_ft=12),
            region("platform",x=4,w=4,z=4,height=2,category="platform",traversable=False))
        r=path(e,6.5,z=15,mode="fly")
        self.assertEqual([],r["terrain_contacts"])
        self.assertEqual("above_surface",r["water_positions"][0]["destination"]["relation"])
        self.assertEqual([],r["configured_restrictions"])
    def test_unknown_depth_height_and_teleport(self):
        e=self.make(-3,"swimming",height=None)
        add(e,region("pool",x=4,w=4,category="deep_water"),region("wall",x=3.5,w=.5,z=-4,height=10,category="wall",traversable=False))
        r=path(e,6.5,z=-3,mode="teleport",support="submerged")
        self.assertTrue(r["teleport_destination_only"])
        self.assertEqual({"pool"},{c["terrain_id"] for c in r["terrain_contacts"]})
        self.assertEqual("unknown_bed",r["water_positions"][0]["destination"]["relation"])
        self.assertTrue(r["review_required"])
        self.assertIsNone(r["legal_movement"])
        # Unknown body height cannot establish known submerged relation.
        add(e,region("pool",x=4,w=4,category="deep_water",water_depth_ft=10))
        r=path(e,6.5,z=-3,mode="swim",support="submerged")
        self.assertEqual("unknown_body_height",r["water_positions"][0]["destination"]["relation"])
    def test_configured_cost_and_transaction(self):
        e=self.make()
        add(e,region("mud",traversable=True,movement_cost_multiplier=2))
        # 25 feet path: ten feet at ×2 and fifteen at ×1.
        r=path(e,7.5)
        self.assertAlmostEqual(35,r["configured_walk_cost_ft"])
        turn(e);configure(e,"layered_euclidean");begin(e,"dash")
        before=e.snapshot()
        preview=submit(e,move(7.5,cost=None),preview=True)
        self.assertEqual(before,e.snapshot())
        self.assertAlmostEqual(35,current_turn(preview)["spent_ft"])
        s=submit(e,move(7.5,cost=None))
        self.assertEqual("configured_terrain",s["mystaria_movement"]["events"][-1]["cost_source"])
        self.assertAlmostEqual(35,current_turn(s)["spent_ft"])
        self.assertEqual(EncounterEngine(s).snapshot(),s)
        undone=e.undo(expected_revision=s["revision"])
        self.assertEqual(0,current_turn(undone)["spent_ft"])
    def test_conflicting_or_unconfigured_layers_and_manual_override(self):
        e=self.make()
        add(e,region("mud",traversable=True,movement_cost_multiplier=2),
            region("same",traversable=True,movement_cost_multiplier=2))
        self.assertAlmostEqual(35,path(e,7.5)["configured_walk_cost_ft"])
        add(e,region("same",traversable=True,movement_cost_multiplier=3))
        self.assertIsNone(path(e,7.5)["configured_walk_cost_ft"])
        turn(e);configure(e,"layered_euclidean");begin(e,"dash")
        before=e.snapshot()
        with self.assertRaisesRegex(schema.ValidationError,"DM-entered"):
            submit(e,move(7.5,cost=None))
        self.assertEqual(before,e.snapshot())
        self.assertEqual(25,current_turn(submit(e,move(7.5,cost=25)))["spent_ft"])
        e=self.make()
        add(e,region("unknown",traversable=True),region("fire",traversable=True,movement_cost_multiplier=1,hazard="DM heat"))
        self.assertIsNone(path(e,7.5)["configured_walk_cost_ft"])
    def test_zone_and_existing_legacy_policy(self):
        e=self.make()
        submit(e,op("put_mystaria_zone",zone={**region("web",height=5,category="ordinary",traversable=False),"name":"web"}))
        r=path(e,7.5)
        self.assertEqual("web",r["terrain_contacts"][0]["zone_id"])
        self.assertTrue(r["configured_restrictions"])
        self.assertIsNone(r["configured_walk_cost_ft"])
        turn(e);configure(e,"euclidean");begin(e,"dash")
        # The existing simple-clear policy must not ignore temporary zones.
        with self.assertRaisesRegex(schema.ValidationError,"DM-entered"):
            submit(e,move(7.5,cost=None))
        self.assertEqual(25,current_turn(submit(e,move(7.5,cost=25)))["spent_ft"])
    def test_revision_pf_and_bad_waypoint(self):
        e=self.make();s=e.snapshot()
        args={"expected_revision":s["revision"],"movement":{"token_id":"hero","path":[{"x":70,"y":2.5,"z_ft":0}],"mode":"walk"}}
        with self.assertRaises(schema.ValidationError):targeting.preview(s,args)
        with self.assertRaises(RevisionConflict):targeting.preview(s,{**args,"expected_revision":0})
        with self.assertRaises(schema.ValidationError):targeting.preview(schema.new_encounter(30,30,ruleset="pf1e"),{**args,"expected_revision":0})
    def test_target_obstructions_known_and_unknown(self):
        e=self.make()
        submit(e,{"type":"add_token","token":tok("target",8.5)})
        add(e,region("known",height=5,category="wall",blocks_sight=True,blocks_effect=True),
            region("unknown",x=6,category="wall",blocks_effect=True))
        s=e.snapshot()
        args={"expected_revision":s["revision"],"path":{"source_token_id":"hero","target_token_id":"target","source_z_ft":2,"target_z_ft":2}}
        o=targeting.preview(s,args)["path"]["configured_obstructions"]
        self.assertEqual(["known"],o["blocks_sight"]["intersecting"])
        self.assertEqual(["unknown"],o["blocks_effect"]["uncertain_extent"])


    def test_water_path_length_and_unknown_depth(self):
        e=self.make(-4,"submerged")
        submit(e,{"type":"add_token","token":{**tok("target",8.5),"absolute_z_ft":-4,"support":"submerged"}})
        add(e,region("pool",category="deep_water",water_depth_ft=10))
        def preview():
            s=e.snapshot()
            return targeting.preview(s,{"expected_revision":s["revision"],"path":{"source_token_id":"hero","target_token_id":"target","source_z_ft":-2,"target_z_ft":-2}})["path"]
        self.assertAlmostEqual(10,preview()["terrain_contacts"][0]["water"]["path_distance_ft"])
        add(e,region("pool",category="deep_water"))
        contact=preview()["terrain_contacts"][0]
        self.assertEqual("unknown_vertical_extent",contact["contact"])
        self.assertIsNone(contact["water"]["path_distance_ft"])
