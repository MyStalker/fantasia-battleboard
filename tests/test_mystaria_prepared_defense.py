"""Prepared triggers and interruption lifecycle; no invented mitigation."""
import tempfile
import unittest
from pathlib import Path
from uuid import uuid4

from battleboard import dm_commands, schema
from battleboard.engine import EncounterEngine
from battleboard.png_backup import tactical_backup
from battleboard.rulesets.actions import summary, pending_reactions
from test_mystaria_actions import op, send, advance, propose, transition, hold


def trigger(**overrides):
    return op("trigger_mystaria_prepared_defense", **{
        "token_id":"hero", "preparation_round":1, "preparation_action_id":"guard",
        "attacker_token_id":"npc", "attack_action_id":"strike",
        "reason":"Private actual trigger and current equipment confirmed", **overrides})


def resolve(**overrides):
    return op("resolve_mystaria_prepared_defense", **{
        "token_id":"hero", "preparation_round":1, "preparation_action_id":"guard",
        "outcome":"used", "player_decision_complete":True,
        "reason":"Private table defense result", **overrides})


class PreparedDefenseTests(unittest.TestCase):
    def start(self, path=None):
        state=schema.new_encounter(20,20,ruleset="mystaria")
        e=EncounterEngine.create(path,state) if path else EncounterEngine(state)
        send(e,*({"type":"add_token","token":{"id":ident,"name":ident,"x":x,"y":2.5,
              "absolute_z_ft":0,"footprint":{"w":1,"h":1},"initiative":score,
              "player_character":ident=="hero"}} for ident,x,score in (("npc",2.5,13),("hero",4.5,9))))
        send(e,advance(),advance("npc"))
        send(e,propose("prepare_defense",ident="guard",actor="hero",trigger="Next enemy attack"),
             transition("committed","guard","hero"),transition("resolved","guard","hero"),advance("hero",True))
        return e

    def test_trigger_holds_exact_attack_before_result_and_pc_decision(self):
        e=self.start()
        with self.assertRaises(schema.ValidationError):
            send(e,trigger())
        send(e,propose(ident="strike"),transition("committed","strike"))
        for bad in (trigger(preparation_round=2),trigger(attack_action_id="wrong"),trigger(token_id="npc")):
            with self.assertRaises(schema.ValidationError):
                send(e,bad)
        s=send(e,trigger())
        self.assertTrue(summary(s)["current_turn"]["blocked"])
        self.assertEqual("pending",pending_reactions(s)[0][1]["reaction"]["status"])
        for bad in (trigger(),transition("resolved","strike"),transition("cancelled","strike"),
                    hold(None),advance("npc"),{"type":"remove_token","token_id":"hero"},
                    resolve(player_decision_complete=False)):
            with self.assertRaises(schema.ValidationError):
                send(e,bad)
            self.assertEqual(s,e.snapshot())
        s=send(e,resolve())
        self.assertEqual([],pending_reactions(s))
        self.assertIsNone(summary(s)["current_turn"]["hold"])
        self.assertEqual("committed",summary(s)["current_turn"]["actions"][0]["status"])
        self.assertEqual(1,summary(s)["current_turn"]["remaining_actions"])
        with self.assertRaises(schema.ValidationError):
            send(e,trigger())
        send(e,transition("resolved","strike"),advance("npc"))
        self.assertEqual("hero",e.snapshot()["combat"]["turn_token_id"])

    def test_unconscious_defender_cannot_trigger_or_use_preparation(self):
        from battleboard.rulesets.resources import blank_resources
        from test_mystaria_recovery import fall
        for pending in (False, True):
            e=self.start()
            r=blank_resources()
            r.update(qualifying_hero=True,unconscious=False,knockout_count=0)
            r["shimmer"].update(current=101,max=101,state="dormant")
            send(e,op("set_mystaria_resources",token_id="hero",resources=r,hp={"current":101,"max":101},
                      reason="Synthetic Hero"),
                 propose(ident="strike"),transition("committed","strike"))
            if pending:
                send(e,trigger())
            send(e,fall(44))
            self.assertTrue(e.snapshot()["tokens"][1]["mystaria_resources"]["unconscious"])
            before=e.snapshot()
            with self.assertRaises(schema.ValidationError):
                send(e,resolve() if pending else trigger())
            self.assertEqual(before,e.snapshot())
            if pending:
                send(e,resolve(outcome="not_used"))
                self.assertFalse(pending_reactions(e.snapshot()))

    def test_persists_undo_and_safe_recovery_text(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/"test.json"
            e=self.start(path)
            send(e,propose(ident="strike"),transition("committed","strike"))
            s=send(e,trigger())
            self.assertEqual(s,EncounterEngine.open(path).snapshot())
            backup=tactical_backup(s)["state"]
            schema.validate_state(backup)
            self.assertNotIn("Private actual trigger",str(backup))
            self.assertTrue(pending_reactions(backup))
            resolved=send(e,resolve(outcome="not_used"))
            self.assertNotIn("Private table defense result",str(tactical_backup(resolved)))
            restored=e.undo(expected_revision=resolved["revision"])
            self.assertTrue(pending_reactions(restored))
            self.assertTrue(summary(restored)["current_turn"]["blocked"])

    def test_remote_batch_requires_preview_and_approval(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/"test.json"
            e=self.start(path)
            send(e,propose(ident="strike"),transition("committed","strike"))
            s=e.snapshot()
            args={"request_id":str(uuid4()),"expected_revision":s["revision"],"operations":[trigger()]}
            preview=dm_commands.submit(e,path,s["encounter_id"],{**args,"preview_only":True})
            self.assertEqual("pending",preview["changes"]["prepared_reactions"][0]["after"]["status"])
            self.assertEqual(s,e.snapshot())
            with self.assertRaises(schema.ValidationError):
                dm_commands.submit(e,path,s["encounter_id"],{**args,"dm_confirmed":True})
            approved={**args,"dm_confirmed":True,"preview_digest":preview["preview_digest"]}
            result=dm_commands.submit(e,path,s["encounter_id"],approved)
            self.assertEqual("applied",result["status"])
            receipt=dm_commands.submit(e,path,s["encounter_id"],approved)
            self.assertEqual(result["applied_revision"],receipt["applied_revision"])
            self.assertEqual(1,len(pending_reactions(e.snapshot())))
