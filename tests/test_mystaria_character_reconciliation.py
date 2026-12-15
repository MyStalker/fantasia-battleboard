"""Synthetic reviewed current-profile reconciliation, never persistent-sheet writes."""
from copy import deepcopy
from pathlib import Path
import tempfile
import unittest
from uuid import uuid4

from battleboard import dm_commands, schema
from battleboard.engine import EncounterEngine, RevisionConflict
from battleboard.png_backup import tactical_backup
from battleboard.player_view import player_view
from test_mystaria_actions import op, send, advance, propose
from test_mystaria_character_import import operation


class ReconciliationTests(unittest.TestCase):
    def setUp(self):
        root=tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.path=Path(root.name)/"synthetic.json"
        self.engine=EncounterEngine.create(self.path,schema.new_encounter(18,13,ruleset="mystaria"))
        self.raw=operation(self.engine.snapshot())["snapshot"]
        imported=operation(self.engine.snapshot())
        imported["placement"]["player_character"]=True
        send(self.engine,imported)
        self.ident="synthetic-id"
        self.encounter=self.engine.snapshot()["encounter_id"]

    def changed(self):
        raw=deepcopy(self.raw)
        raw["character_ref"]["revision"]="reviewed-r2"
        raw["name"]="Updated synthetic character"
        raw["stats"]={"str":15,"agility":9,"abilities":None,"dex":7}
        raw["health"]={"current":120,"max":120}
        raw["shimmer"]={"current":120,"max":120,"state":"dormant"}
        raw["personal_mana"]={"current":35,"max":35}
        raw["reserves"]=[{"id":"implement","kind":"implement","label":"Reviewed implement","current":8,"max":8},
                         {"id":"new","kind":"enchantment","label":"New reserve","current":2,"max":2}]
        return raw

    def reconcile(self,fields,raw=None,ident=None):
        return op("reconcile_mystaria_character",token_id=ident or self.ident,
                  snapshot=raw if raw is not None else self.changed(),selected_fields=fields)

    def args(self,fields,raw=None):
        return {"request_id":str(uuid4()),"expected_revision":self.engine.snapshot()["revision"],
                "operations":[self.reconcile(fields,raw)]}

    def remote(self,args):
        return dm_commands.submit(self.engine,self.path,self.encounter,args)

    def test_selected_fields_preserve_live_resources_and_combat_round(self):
        send(self.engine,op("set_token_properties",token_id=self.ident,
             properties={"initiative":15,"conditions":["Synthetic DM condition"],"notes":"Keep this DM note"}))
        send(self.engine,advance())
        send(self.engine,propose(actor=self.ident,ident="smoke-action"))
        before=self.engine.snapshot()
        args=self.args(["name","stats.str","stats.abilities","max.health","max.shimmer","max.personal_mana",
                        "reserve.implement.max","reserve.implement.label"])
        p=self.remote({**args,"preview_only":True})
        self.assertEqual(before,self.engine.snapshot())
        token=p["changes"]["tokens"][0]["after"]
        self.assertEqual("Updated synthetic character",token["name"])
        self.assertEqual({"str":15,"agility":None,"abilities":None},token["mystaria_stats"])
        self.assertEqual({"current":70,"max":120},token["hp"])
        r=token["mystaria_resources"]
        self.assertEqual((50,120,"active"),tuple(r["shimmer"][k] for k in ("current","max","state")))
        self.assertEqual((None,35),tuple(r["personal_mana"][k] for k in ("current","max")))
        self.assertEqual(1,len(r["reserves"]))
        self.assertEqual((3,8,"Reviewed implement"),tuple(r["reserves"][0][k] for k in ("current","max","label")))
        self.assertEqual("reviewed-test-revision",token["mystaria_character_ref"]["revision"])
        self.assertEqual("reviewed-r2",token["mystaria_character_ref"]["latest_review"]["revision"])
        self.assertEqual(sorted(args["operations"][0]["selected_fields"]),token["mystaria_character_ref"]["latest_review"]["selected_fields"])
        approved={**args,"dm_confirmed":True,"preview_digest":p["preview_digest"]}
        result=self.remote(approved)
        after=self.engine.snapshot()
        self.assertEqual(before["combat"],after["combat"])
        self.assertEqual(before["mystaria_actions"],after["mystaria_actions"])
        for k in ("id","player_character","x","y","absolute_z_ft","footprint","visibility","conditions","initiative","notes"):
            self.assertEqual(before["tokens"][0][k],after["tokens"][0][k])
        self.assertEqual(result["applied_revision"],self.remote(approved)["applied_revision"])
        self.assertEqual(after,EncounterEngine.open(self.path).snapshot())
        self.assertNotIn("mystaria_character_ref",tactical_backup(after)["state"]["tokens"][0])
        public={**after,"tokens":[{**after["tokens"][0],"visibility":{"token":"player","name":"player"}}]}
        self.assertNotIn("latest_review",str(player_view(public,lambda filename:b"")))
        reverted=self.engine.undo(expected_revision=after["revision"])
        self.assertEqual(before["tokens"],reverted["tokens"])
        self.assertEqual(before["combat"],reverted["combat"])

    def test_no_implicit_resource_clamping_guard_or_new_reserves(self):
        before=self.engine.snapshot()
        # A known Hero's maximum Health and Shimmer must agree. A smaller
        # maximum cannot silently clamp any actual current value.
        raw=self.changed()
        smaller=deepcopy(raw)
        smaller["health"]={"current":30,"max":30}
        smaller["shimmer"]={"current":30,"max":30,"state":"active"}
        for fields,snapshot in [
            (["max.health"],raw),(["max.health","max.shimmer"],smaller),
            (["reserve.new.max"],raw),(["reserve.new.label"],raw),
            (["health.current"],raw),(["stats.missing"],raw),(["max.personal_mana","max.personal_mana"],raw),
            (["reserve.max"],raw),(["reserve..max"],raw),([],raw),
            (["stats.armor"],raw),
        ]:
            with self.subTest(fields=fields),self.assertRaises(schema.ValidationError):
                send(self.engine,self.reconcile(fields,snapshot))
            self.assertEqual(before,self.engine.snapshot())
        wrong=deepcopy(raw)
        wrong["reserves"][0]["kind"]="enchantment"
        with self.assertRaises(schema.ValidationError):
            send(self.engine,self.reconcile(["reserve.implement.max"],wrong))
        # Explicitly supplied unknown maximum is legal; never erase current.
        raw["personal_mana"]["max"]=None
        raw["personal_mana"]["current"]=None
        state=send(self.engine,self.reconcile(["max.personal_mana"],raw))
        self.assertIsNone(state["tokens"][0]["mystaria_resources"]["personal_mana"]["max"])

    def test_source_and_version_rejection_stale_approval_and_unchanged_field(self):
        before=self.engine.snapshot()
        for override in ({"source":"other reference"},{"character_id":"other-id"}):
            raw=self.changed();raw["character_ref"].update(override)
            with self.assertRaisesRegex(schema.ValidationError,"exact imported"):
                send(self.engine,self.reconcile(["stats.str"],raw))
            self.assertEqual(before,self.engine.snapshot())
        for raw in ({**self.changed(),"ruleset":{"id":"mystaria","version":"historical"}},
                    {**self.changed(),"stats":{"str":15,"SPD":99}},
                    {**self.changed(),"wound":"historical"}):
            with self.assertRaises(schema.ValidationError):
                send(self.engine,self.reconcile(["name"],raw))
        unchanged=deepcopy(self.raw)
        with self.assertRaisesRegex(schema.ValidationError,"do not change"):
            send(self.engine,self.reconcile(["stats.str"],unchanged))
        args=self.args(["stats.str"])
        p=self.remote({**args,"preview_only":True})
        approved={**args,"dm_confirmed":True,"preview_digest":p["preview_digest"]}
        with self.assertRaises(schema.ValidationError):
            self.remote({**args,"dm_confirmed":True})
        modified=deepcopy(approved)
        modified["operations"][0]["selected_fields"]=["stats.dex"]
        with self.assertRaises(schema.ValidationError):
            self.remote(modified)
        send(self.engine,op("set_token_properties",token_id=self.ident,properties={"name":"Separate DM correction"}))
        with self.assertRaises(RevisionConflict):
            self.remote(approved)
        self.assertEqual(12,self.engine.snapshot()["tokens"][0]["mystaria_stats"]["str"])

    def test_dot_reserve_ids_and_unimported_token(self):
        # IDs may contain dots; parsing must keep the exact reserve ID.
        raw=deepcopy(self.raw);raw["character_ref"]["character_id"]="second"
        raw["reserves"][0]["id"]="gear.1"
        second=operation(self.engine.snapshot(),ident="second-token",**raw)
        send(self.engine,second)
        raw["reserves"][0]["max"]=9
        result=send(self.engine,self.reconcile(["reserve.gear.1.max"],raw,ident="second-token"))
        reserve=result["tokens"][1]["mystaria_resources"]["reserves"][0]
        self.assertEqual(("gear.1",3,9),(reserve["id"],reserve["current"],reserve["max"]))
        send(self.engine,{"type":"add_token","token":{"id":"unimported","name":"Manual",
              "x":5.5,"y":3.5,"absolute_z_ft":0,"footprint":{"w":1,"h":1}}})
        with self.assertRaisesRegex(schema.ValidationError,"exact imported"):
            send(self.engine,self.reconcile(["name"],ident="unimported"))

    def test_pf_rejects_reconciliation(self):
        pf=EncounterEngine(schema.new_encounter(18,13,ruleset="pf1e"))
        with self.assertRaises(schema.ValidationError):
            send(pf,self.reconcile(["name"]))
