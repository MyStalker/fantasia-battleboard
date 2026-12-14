"""Synthetic conditional plan, checkpoint, resume and authorization coverage."""
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path
from uuid import uuid4

from battleboard import dm_commands, npc_plan, schema
from battleboard.engine import EncounterEngine, RevisionConflict
from battleboard.rulesets.actions import current_turn
from test_mystaria_actions import op, send, advance, propose, transition
from test_mystaria_direct_attack import inputs
from test_mystaria_npc_sequence import make, step


def conditional(actor, *alternatives, round_number=1):
    return {"actor_token_id":actor, "round":round_number,
            "alternatives":[{"when":when, **{k:v for k,v in branch.items() if k not in ("actor_token_id","round")}}
                            for when, branch in alternatives]}


def args_for(engine, steps=None, plan_id=None):
    return {"request_id":str(uuid4()),"expected_revision":engine.snapshot()["revision"],
            "plan_id":plan_id or str(uuid4()), **({"steps":steps} if steps is not None else {})}


def attack_hit(value):
    return {"kind":"attack_hit","token_id":"npc1","round":1,"action_id":"strike","target_token_id":"target","value":value}


class ConditionalPlanTests(unittest.TestCase):
    def setUp(self):
        root=tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.path=Path(root.name)/"synthetic-plan.json"
        self.engine=make(self.path)
        self.base=self.engine.snapshot()
        self.encounter=self.base["encounter_id"]

    def submit(self,args):
        return npc_plan.submit(self.engine,self.encounter,args)

    def preview(self,args):
        return self.submit({**args,"preview_only":True})

    def approved(self,args,preview=None):
        return {**args,"dm_confirmed":True,"preview_digest":(preview or self.preview(args))["preview_digest"]}

    def test_conditional_hit_selects_one_branch_and_atomic_receipt(self):
        steps=[conditional("npc1",([],step("npc1"))),
               conditional("npc2",([attack_hit(False)],step("npc2",operations=[])),
                           ([attack_hit(True)],step("npc2")),([],step("npc2",operations=[])))]
        args=args_for(self.engine,steps)
        p=self.preview(args)
        self.assertEqual(self.base,self.engine.snapshot())
        self.assertEqual([0,1],p["checkpoint"]["selected"])
        self.assertEqual("completed",p["checkpoint"]["status"])
        self.assertEqual("target",p["checkpoint"]["next_boundary"]["token_id"])
        self.assertEqual(2,len(p["changes"]["direct_attacks"]))
        a=self.approved(args,p)
        with self.assertRaisesRegex(schema.ValidationError,"approval"):
            self.submit({**a,"dm_confirmed":False})
        with self.assertRaisesRegex(schema.ValidationError,"preview"):
            self.submit({**a,"preview_digest":"wrong"})
        changed=deepcopy(a)
        changed["steps"][1]["alternatives"][2]["reaction_review"]="Changed unselected option"
        with self.assertRaisesRegex(schema.ValidationError,"preview"):
            self.submit(changed)
        result=self.submit(a)
        original=self.engine.snapshot()
        self.assertEqual(self.base["revision"]+1,result["applied_revision"])
        self.assertEqual(100,original["tokens"][2]["hp"]["current"])
        self.engine=EncounterEngine.open(self.path)
        retry=self.submit(a)
        self.assertEqual(result,retry)
        with self.assertRaisesRegex(schema.ValidationError,"different command"):
            self.submit(changed)
        self.assertEqual(original,self.engine.snapshot())
        journal=self.engine.journal_receipt("bridge-"+a["request_id"])
        self.assertEqual(result["checkpoint"],journal["changes"]["npc_plan"]["after"])
        reverted=self.engine.undo(expected_revision=original["revision"])
        self.assertNotIn(npc_plan.FIELD,reverted)
        self.assertEqual(150,reverted["tokens"][2]["hp"]["current"])
        redone=self.engine.redo(expected_revision=reverted["revision"])
        self.assertEqual(original[npc_plan.FIELD],redone[npc_plan.FIELD])
        self.assertEqual(100,redone["tokens"][2]["hp"]["current"])

    def test_miss_explicit_fallback_and_unknown_never_guessed(self):
        miss=step("npc1")
        miss["operations"][-1]["inputs"]=inputs(d20=1)
        args=args_for(self.engine,[conditional("npc1",([],miss)),
            conditional("npc2",([attack_hit(True)],step("npc2")),([],step("npc2",operations=[])))])
        p=self.preview(args)
        self.assertEqual([0,1],p["checkpoint"]["selected"])
        self.assertEqual(1,len(p["changes"]["direct_attacks"]))
        unknown=args_for(self.engine,[conditional("npc1",([attack_hit(True)],step("npc1")),([],step("npc1",operations=[])))])
        blocked=self.preview(unknown)["checkpoint"]
        self.assertEqual(0,blocked["next_step"])
        self.assertIn("Unknown predicate",blocked["stop_reason"])

    def test_pause_resume_reopen_and_fresh_approval_after_hold(self):
        pause=op("set_mystaria_turn_hold",token_id="npc1",hold="Await player reaction",reason="DM review")
        args=args_for(self.engine,[conditional("npc1",([],step("npc1",advance_turn=False,operations=[pause]))),
                                   conditional("npc1",([],step("npc1"))),
                                   conditional("npc2",([],step("npc2")))])
        first=self.submit(self.approved(args))
        self.assertEqual(1,first["checkpoint"]["next_step"])
        self.assertEqual("paused",first["checkpoint"]["status"])
        self.engine=EncounterEngine.open(self.path)
        self.assertEqual("Await player reaction",current_turn(self.engine.snapshot())["hold"])
        resume=args_for(self.engine,plan_id=args["plan_id"])
        stale=self.approved(resume)
        self.assertEqual(1,self.preview(resume)["checkpoint"]["next_step"])
        send(self.engine,{**pause,"hold":None})
        with self.assertRaises(RevisionConflict):
            self.submit(stale)
        remaining=args_for(self.engine,plan_id=args["plan_id"])
        p=self.preview(remaining)
        self.assertEqual(1,p["start_step"])
        self.assertEqual([0,0,0],p["checkpoint"]["selected"])
        self.assertEqual("target",p["checkpoint"]["next_boundary"]["token_id"])
        self.assertEqual(2,len(p["changes"]["direct_attacks"]))
        completed=self.submit(self.approved(remaining,p))
        self.assertEqual("completed",completed["checkpoint"]["status"])
        with self.assertRaisesRegex(schema.ValidationError,"already completed"):
            self.preview(args_for(self.engine,plan_id=args["plan_id"]))
        self.assertEqual(100,self.engine.snapshot()["tokens"][2]["hp"]["current"])

    def test_invalid_later_step_commits_only_reviewed_prefix(self):
        bad=step("npc2")
        bad["operations"][-1]["target_token_id"]="missing"
        args=args_for(self.engine,[conditional("npc1",([],step("npc1"))),
                                   conditional("npc2",([],bad),([],step("npc2",operations=[])))])
        # Unconditional fallback before another fallback is not valid.
        with self.assertRaisesRegex(schema.ValidationError,"fallback must be last"):
            self.preview(args)
        args["steps"][1]["alternatives"][0]["when"]=[attack_hit(True)]
        p=self.preview(args)
        self.assertEqual(1,p["checkpoint"]["next_step"])
        self.assertIn("requires DM review",p["checkpoint"]["stop_reason"])
        self.assertEqual(1,len(p["changes"]["direct_attacks"]))
        applied=self.submit(self.approved(args,p))
        self.assertEqual("npc2",applied["checkpoint"]["next_boundary"]["token_id"])
        self.assertEqual(125,self.engine.snapshot()["tokens"][2]["hp"]["current"])
        self.assertEqual([],current_turn(self.engine.snapshot())["actions"])
        replacement=args_for(self.engine,[conditional("npc2",([],step("npc2",operations=[])))])
        with self.assertRaisesRegex(schema.ValidationError,"paused plan to replace"):
            self.preview(replacement)
        replacement["replace_plan_id"]=args["plan_id"]
        self.assertEqual("completed",self.submit(self.approved(replacement))["checkpoint"]["status"])

    def test_commit_semantics_reject_ruling_even_non_advance(self):
        bad=step("npc1",advance_turn=False)
        bad["operations"][-1]["inputs"]=inputs(raw_damage=5000)
        args=args_for(self.engine,[conditional("npc1",([],bad))])
        p=self.preview(args)
        self.assertEqual(0,p["checkpoint"]["next_step"])
        self.assertIn("DM review",p["checkpoint"]["stop_reason"])
        self.assertNotIn("direct_attacks",p["changes"])
        self.assertEqual(self.base,self.engine.snapshot())

    def test_pc_boundary_and_unknown_actor(self):
        args=args_for(self.engine,[conditional("npc1",([],step("npc1"))),
                                   conditional("npc2",([],step("npc2"))),
                                   conditional("target",([],step("target",operations=[])))])
        p=self.preview(args)
        self.assertEqual(2,p["checkpoint"]["next_step"])
        self.assertIn("not an eligible",p["checkpoint"]["stop_reason"])
        self.assertEqual("target",p["checkpoint"]["next_boundary"]["token_id"])
        self.submit(self.approved(args,p))
        resume=args_for(self.engine,plan_id=args["plan_id"])
        self.assertEqual(2,self.preview(resume)["checkpoint"]["next_step"])
        self.assertEqual("target",self.engine.snapshot()["combat"]["turn_token_id"])

    def test_health_predicate_and_no_match_do_not_spend_any_action(self):
        check={"kind":"health_at_least","token_id":"target","value":151}
        no_match=args_for(self.engine,[conditional("npc1",([check],step("npc1")))])
        p=self.preview(no_match)
        self.assertEqual(0,p["checkpoint"]["next_step"])
        self.assertIn("No approved alternative",p["checkpoint"]["stop_reason"])
        self.submit(self.approved(no_match,p))
        self.assertEqual(self.base["tokens"],self.engine.snapshot()["tokens"])
        self.assertEqual(self.base["combat"],self.engine.snapshot()["combat"])
        self.assertEqual(self.base["mystaria_actions"],self.engine.snapshot()["mystaria_actions"])
        # After explicit DM correction, the exact same stored plan can resume.
        send(self.engine,op("set_token_properties",token_id="target",properties={"hp":{"current":151,"max":200}}))
        resume=args_for(self.engine,plan_id=no_match["plan_id"])
        p=self.preview(resume)
        self.assertEqual("completed",p["checkpoint"]["status"])
        self.assertEqual(1,len(p["changes"]["direct_attacks"]))

    def test_idle_encounter_does_not_start_combat(self):
        idle=EncounterEngine(schema.new_encounter(10,10,ruleset="mystaria"))
        args=args_for(idle,[conditional("npc1",([],step("npc1")))])
        encounter=idle.snapshot()["encounter_id"]
        p=npc_plan.submit(idle,encounter,{**args,"preview_only":True})
        self.assertEqual(0,p["checkpoint"]["next_step"])
        result=npc_plan.submit(idle,encounter,{**args,"dm_confirmed":True,"preview_digest":p["preview_digest"]})
        self.assertEqual({"round":None,"token_id":None},result["checkpoint"]["next_boundary"])
        self.assertEqual("paused",result["checkpoint"]["status"])

    def test_branch_validation_checkpoint_forgery_and_isolation(self):
        bad=step("npc1",operations=[op("adjust_mystaria_resource",token_id="target",resource_id="personal_mana",delta=-1,reason="No PC choice")])
        with self.assertRaisesRegex(schema.ValidationError,"exact actor"):
            self.preview(args_for(self.engine,[conditional("npc1",([attack_hit(True)],bad),([],step("npc1")))]))
        good=args_for(self.engine,[conditional("npc1",([],step("npc1")))])
        p=self.preview(good)
        with self.assertRaisesRegex(schema.ValidationError,"different encounter"):
            npc_plan.submit(self.engine,str(uuid4()),{**good,"preview_only":True})
        fake={"type":npc_plan.CHECKPOINT_OP,"checkpoint":{**p["checkpoint"],"steps":good["steps"]}}
        with self.assertRaisesRegex(schema.ValidationError,"reviewed plan executor"):
            send(self.engine,fake)
        with self.assertRaisesRegex(schema.ValidationError,"Unsupported remote"):
            dm_commands.submit(self.engine,self.path,self.encounter,{"request_id":str(uuid4()),
                "expected_revision":self.base["revision"],"operations":[fake],"preview_only":True})
        self.submit(self.approved(good,p))
        tampered=self.engine.snapshot()
        tampered[npc_plan.FIELD]["steps"][0]["round"]=999
        with self.assertRaisesRegex(schema.ValidationError,"digest mismatch"):
            EncounterEngine(tampered)
