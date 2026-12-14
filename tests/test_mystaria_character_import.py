"""Synthetic reviewed current-version sheet import; no legacy conversion."""
import tempfile
import unittest
from pathlib import Path
from uuid import uuid4

from battleboard import dm_commands, schema
from battleboard.engine import EncounterEngine
from battleboard.png_backup import tactical_backup
from battleboard.player_view import player_view
from test_mystaria_actions import op, send


def operation(state, ident="synthetic-id", **overrides):
    raw={"format":"mystaria-battleboard-character-v1","ruleset":state["ruleset"],
         "character_ref":{"character_id":"sheet-id","source":"synthetic reference", "revision":"reviewed-test-revision"},
         "name":"Synthetic combatant","stats":{"str":12,"agility":None,"abilities":"DM-approved ability label"},
         "health":{"current":70,"max":100},"qualifying_hero":True,
         "shimmer":{"current":50,"max":100,"state":"active"},"personal_mana":{"max":20},
         "reserves":[{"id":"implement","kind":"implement","label":"Synthetic implement","current":3,"max":4}]}
    raw.update(overrides)
    return op("import_mystaria_character",token_id=ident,snapshot=raw,
              placement={"x":3.5,"y":3.5,"z_ft":0,"player_character":False})


class CharacterImportTests(unittest.TestCase):
    def setUp(self):
        root=tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.path=Path(root.name)/"synthetic.json"
        self.engine=EncounterEngine.create(self.path,schema.new_encounter(18,13,ruleset="mystaria"))
        self.base=self.engine.snapshot()

    def test_review_import_separate_resources_and_persistence(self):
        args={"request_id":str(uuid4()),"expected_revision":0,"operations":[operation(self.base)]}
        preview=dm_commands.submit(self.engine,self.path,self.base["encounter_id"],{**args,"preview_only":True})
        self.assertEqual(self.base,self.engine.snapshot())
        token=preview["changes"]["tokens"][0]["after"]
        self.assertEqual("synthetic-id",token["id"])
        self.assertEqual("sheet-id",token["mystaria_character_ref"]["character_id"])
        self.assertEqual(70,token["hp"]["current"])
        self.assertIsNone(token["mystaria_stats"]["agility"])
        self.assertIsNone(token["mystaria_resources"]["personal_mana"]["current"])
        self.assertEqual(20,token["mystaria_resources"]["personal_mana"]["max"])
        self.assertEqual(50,token["mystaria_resources"]["shimmer"]["current"])
        self.assertEqual(3,token["mystaria_resources"]["reserves"][0]["current"])
        self.assertEqual({"token":"dm"},token["visibility"])
        with self.assertRaises(schema.ValidationError):
            dm_commands.submit(self.engine,self.path,self.base["encounter_id"],{**args,"dm_confirmed":True})
        approved={**args,"dm_confirmed":True,"preview_digest":preview["preview_digest"]}
        dm_commands.submit(self.engine,self.path,self.base["encounter_id"],approved)
        state=self.engine.snapshot()
        self.assertEqual(state,EncounterEngine.open(self.path).snapshot())
        self.assertNotIn("mystaria_character_ref",tactical_backup(state)["state"]["tokens"][0])
        self.assertFalse(player_view(state,lambda filename: b"")["tokens"])
        public={**state,"tokens":[{**state["tokens"][0],"visibility":{"token":"player","name":"player"}}]}
        self.assertNotIn("mystaria_character_ref",str(player_view(public,lambda filename:b"")))
        with self.assertRaises(schema.ValidationError):
            send(self.engine,operation(self.base,ident="other-id"))
        with self.assertRaises(schema.ValidationError):
            send(self.engine,op("set_token_properties",token_id="synthetic-id",properties={
                "mystaria_character_ref":{"character_id":"other","source":"test","revision":"test"}}))
        self.assertEqual(state,self.engine.snapshot())
        self.assertEqual([],self.engine.undo(expected_revision=state["revision"])["tokens"])

    def test_reject_legacy_version_and_invalid_pools(self):
        for overrides in ({"format":"old-sheet"},{"ruleset":{"id":"mystaria","version":"old"}},
                          {"stats":{"SPD":20}},{"injury":"wounded"},
                          {"shimmer":{"current":150,"max":100,"state":"active"}},
                          {"health":{"current":-1,"max":100}}):
            with self.subTest(overrides=overrides),self.assertRaises(schema.ValidationError):
                send(self.engine,operation(self.base,**overrides))
            self.assertEqual(self.base,self.engine.snapshot())
        pf=EncounterEngine(schema.new_encounter(18,13,ruleset="pf1e"))
        with self.assertRaises(schema.ValidationError):
            send(pf,operation(self.base))

    def test_missing_values_stay_unknown_and_duplicate_pc_does_not_reassign(self):
        raw={"format":"mystaria-battleboard-character-v1","ruleset":self.base["ruleset"],
             "character_ref":{"character_id":"first","source":"fixture","revision":"r1"},"name":"Lightweight"}
        s=send(self.engine,op("import_mystaria_character",token_id="light",snapshot=raw,
                            placement={"x":3.5,"y":3.5,"z_ft":0,"player_character":True}))
        self.assertEqual({"current":None,"max":None},s["tokens"][0]["hp"])
        self.assertIsNone(s["tokens"][0]["mystaria_resources"]["qualifying_hero"])
        second=op("import_mystaria_character",token_id="second",snapshot={**raw,"character_ref":{
                "character_id":"second","source":"fixture","revision":"r1"}},
                placement={"x":4.5,"y":3.5,"z_ft":0,"player_character":True})
        with self.assertRaises(schema.ValidationError):
            send(self.engine,second)
        self.assertEqual(s,self.engine.snapshot())
