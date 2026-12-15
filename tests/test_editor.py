"""Exercise the manual editor's HTTP endpoints with a real local save."""

import http.client
import json
import struct
import tempfile
import unittest
import zlib
from pathlib import Path
from base64 import b64decode
from threading import Thread
from uuid import uuid4

from battleboard.editor import EditorServer, demo_encounter
from battleboard.engine import EncounterEngine
from battleboard.player_view import player_view


def png(color):
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(b"\0" + color))
        + chunk(b"IEND", b"")
    )


class EditorTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "encounter.json"
        engine = EncounterEngine.create(self.path, demo_encounter())
        self.server = EditorServer(0, engine, self.path)
        thread = Thread(target=self.server.serve_forever, kwargs={"poll_interval": .02})
        thread.start()

        def stop():
            self.server.shutdown()
            thread.join()
            self.server.server_close()

        self.addCleanup(stop)
        _, bootstrap = self.json_request("GET", "/api/state")
        self.state = bootstrap["state"]
        self.headers = {"Origin": self.server.url, "X-Battleboard-Key": bootstrap["key"]}

    def request(self, method, path, raw=None, headers=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=3)
        try:
            conn.request(method, path, raw, headers or {})
            response = conn.getresponse()
            return response.status, response.read(), dict(response.getheaders())
        finally:
            conn.close()

    def json_request(self, method, path, body=None, headers=None):
        raw = None
        if body is not None:
            headers = {"Content-Type": "application/json", **(self.headers if headers is None else headers)}
            raw = json.dumps(body).encode()
        code, payload, _ = self.request(method, path, raw, headers)
        return code, json.loads(payload)

    def commands(self, *operations, expected=None):
        return self.json_request("POST", "/api/commands", {
            "encounter_id": self.state["encounter_id"],
            "expected_revision": self.state["revision"] if expected is None else expected,
            "request_id": str(uuid4()), "operations": operations,
        })

    def apply(self, *operations):
        status, result = self.commands(*operations)
        self.assertEqual(200, status, result)
        self.state = result["state"]

    def upload(self, kind, raw):
        return self.request("POST", f"/api/art?kind={kind}", raw,
                            {**self.headers, "Content-Type": "image/png"})

    def register(self, kind, raw):
        status, payload, _ = self.upload(kind, raw)
        self.assertEqual(201, status, payload)
        result = json.loads(payload)
        asset_id = result["id"]
        self.assertEqual(404, self.request("GET", "/api/art?id=" + asset_id)[0])
        return asset_id, {"type": "put_asset", "asset_id": asset_id, "asset": result["asset"]}

    def test_new_ruleset_encounters_are_separate_and_default_to_mystaria(self):
        original = self.server.engine.snapshot()
        self.assertEqual(403, self.json_request("POST", "/api/new-encounter", {}, headers={})[0])
        for selection, expected in (({}, "mystaria"), ({"ruleset": "pf1e"}, "pf1e")):
            code, result = self.json_request("POST", "/api/new-encounter", selection)
            self.assertEqual(201, code, result)
            self.assertEqual(expected, result["ruleset"]["id"])
            self.assertNotEqual(original["encounter_id"], result["encounter_id"])
            code, opened = self.json_request("GET", result["url"] + "api/state")
            self.assertEqual(200, code)
            self.assertEqual(result["ruleset"], opened["state"]["ruleset"])
            self.assertFalse(opened["bridge_enabled"])
            self.assertEqual(original, self.server.engine.snapshot())
        for invalid in ({"ruleset": "other"}, {"ruleset": None}, {"width_squares": 0}):
            self.assertEqual(422, self.json_request("POST", "/api/new-encounter", invalid)[0])
        self.assertEqual(original, self.server.engine.snapshot())

    def test_file_imports_token_and_portable_encounter_with_artwork(self):
        from zipfile import ZipFile
        from io import BytesIO

        portrait, register = self.register("portrait", png(b"red"))
        self.apply(register, {"type": "set_token_properties", "token_id": "scout",
                              "properties": {"portrait_asset_id": portrait}})
        code, preset = self.json_request("POST", "/api/presets/save", {"kind": "token", "token_id": "scout"})
        self.assertEqual(200, code)
        raw = (self.path.parent / "presets" / "tokens" / "Scout.json").read_bytes()
        self.assertEqual(preset["id"], json.loads(raw)["id"])
        route = "/api/import-token-file?revision=" + str(self.state["revision"])
        code, result, _ = self.request("POST", route, raw, {**self.headers, "Content-Type": "application/json"})
        self.assertEqual(200, code, result)
        self.assertEqual(4, len(self.server.engine.snapshot()["tokens"]))

        code, bundle, _ = self.request("GET", "/api/encounter-bundle", headers=self.headers)
        self.assertEqual(200, code)
        with ZipFile(BytesIO(bundle)) as archive:
            self.assertIn("artwork/" + register["asset"]["filename"], archive.namelist())
        headers = {**self.headers, "Content-Type": "application/zip"}
        code, imported, _ = self.request("POST", "/api/import-encounter-bundle", bundle, headers)
        self.assertEqual(200, code, imported)
        url = json.loads(imported)["url"]
        _, copy = self.json_request("GET", url + "api/state")
        self.assertEqual(4, len(copy["state"]["tokens"]))
        self.assertNotEqual(self.state["encounter_id"], copy["state"]["encounter_id"])
        self.assertEqual((200, png(b"red")), self.request("GET", url + "api/art?id=" + portrait)[:2])
        self.assertEqual(422, self.request("POST", "/api/import-encounter-bundle", b"invalid", headers)[0])

    def test_png_recovers_exact_tactics_into_a_new_encounter(self):
        self.apply({"type": "set_token_properties", "token_id": "scout", "dm_confirmed": True,
                    "properties": {"height_ft": 12, "conditions": [{"name": "Poison", "icon": "poison",
                                                                    "expires_at_round": 4}],
                                   "notes": "Omit this note", "footprint": {"w": 2, "h": 3}}},
                   {"type": "put_terrain", "terrain": {"id": "wall", "x": 2, "y": 3, "width": 4,
                                                         "height": 5, "elevation_ft": 1, "height_ft": 6}})
        _, preview = self.json_request("POST", "/api/player-preview", {
            "encounter_id": self.state["encounter_id"], "expected_revision": self.state["revision"], "view": "side",
        })
        self.assertEqual([], preview["tokens"])
        backup = preview["backup"]
        chunk = b"iTXtFantasia Battleboard" + bytes(5) + json.dumps(backup).encode()
        image = png(bytes(3))
        tagged = (image[:-12] + struct.pack(">I", len(chunk) - 4) + chunk
                  + struct.pack(">I", zlib.crc32(chunk)) + image[-12:])
        headers = {**self.headers, "Content-Type": "image/png"}
        code, result, _ = self.request("POST", "/api/restore-png", tagged, headers)
        self.assertEqual(201, code, result)
        recovery = json.loads(result)
        restored = EncounterEngine.open(Path(recovery["file"])).snapshot()
        url = recovery["url"]
        self.assertEqual(200, self.request("GET", url)[0])
        code, opened = self.json_request("GET", url + "api/state")
        self.assertEqual(200, code)
        self.assertEqual(restored, opened["state"])
        self.assertFalse(opened["bridge_enabled"])
        code, edited = self.json_request("POST", url + "api/commands", {
            "encounter_id": restored["encounter_id"], "expected_revision": 0, "request_id": str(uuid4()),
            "operations": [{"type": "set_token_properties", "token_id": "scout", "properties": {"name": "Recovered Scout"}}],
        })
        self.assertEqual(200, code, edited)
        self.assertEqual("Recovered Scout", edited["state"]["tokens"][0]["name"])
        self.assertEqual(404, self.request("GET", "/recovered/000000000000/api/state")[0])
        self.assertNotEqual(self.state["encounter_id"], restored["encounter_id"])
        self.assertEqual(0, restored["revision"])
        token = restored["tokens"][0]
        self.assertEqual({"w": 2, "h": 3}, token["footprint"])
        self.assertEqual(12, token["height_ft"])
        self.assertEqual(4, token["conditions"][0]["expires_at_round"])
        self.assertEqual(self.state["tokens"][0]["hp"], token["hp"])
        self.assertNotIn("notes", token)
        self.assertEqual(self.state["terrain"], restored["terrain"])
        self.assertEqual(self.state, self.server.engine.snapshot())
        self.assertEqual(422, self.request("POST", "/api/restore-png", image, headers)[0])

    def test_recap_survives_undo_redo_and_reopening(self):
        def combat(round_number, token_id):
            self.apply({"type": "set_combat", "combat": {"round": round_number, "turn_token_id": token_id},
                        "dm_confirmed": True})

        def recap(**options):
            code, result = self.json_request("POST", "/api/player-recap", {
                "encounter_id": self.state["encounter_id"], "expected_revision": self.state["revision"], **options,
            })
            self.assertEqual(200, code, result)
            return result

        self.apply({"type": "set_token_properties", "token_id": "scout", "dm_confirmed": True,
                    "properties": {"initiative": 20, "player_character": True,
                                   "visibility": {"token": "player", "name": "player", "hp": "player"}}},
                   {"type": "set_token_properties", "token_id": "wyvern", "dm_confirmed": True,
                    "properties": {"initiative": 15}})
        combat(1, "scout")
        self.apply({"type": "set_token_properties", "token_id": "scout", "dm_confirmed": True,
                    "properties": {"hp": {"current": 15, "max": 18}}})
        move = {"type": "move_token", "token_id": "scout", "position": {"x": 6.5, "y": 6.5, "z_ft": 0}}
        self.apply(move)
        self.assertIn("movement", self.state)
        self.apply({"type": "clear_movement"})
        self.assertNotIn("movement", self.state)
        self.apply({**move, "position": {**move["position"], "x": 7.5}})
        combat(1, "scout")
        self.assertIn("movement", self.state)
        combat(1, "wyvern")
        self.assertNotIn("movement", self.state)
        self.apply({"type": "set_token_properties", "token_id": "scout", "dm_confirmed": True,
                    "properties": {"hp": {"current": 13, "max": 18}}})
        self.apply({"type": "move_token", "token_id": "wyvern",
                    "position": {"x": 11.5, "y": 9.5, "z_ft": 30}})
        combat(2, "scout")
        self.assertEqual("wyvern", self.state["movement"][-1]["token_id"])
        summary = recap()
        self.assertEqual({"from_start": True, "rounds": [{"turns": 2, "finished": True},
                                                        {"turns": 1, "finished": False}]}, summary)
        turns = recap(scope=1, cadence="turn")["frames"]
        self.assertEqual(["round-0001-turn-0001", "round-0001-turn-0002"], turns)
        self.assertEqual(3, len(recap(scope="combat", cadence="turn")["frames"]))
        self.assertEqual(2, len(recap(scope="combat", cadence="round")["frames"]))
        first = recap(scope=1, cadence="turn", frame=0, view="side")
        self.assertEqual(15, first["tokens"][0]["hp"]["current"])
        self.assertEqual(1, len(first["movement"]))
        self.assertEqual(7.5, first["movement"][0]["to"]["x"])
        self.assertEqual(15, first["backup"]["state"]["tokens"][0]["hp"]["current"])
        self.assertEqual(1, len(first["tokens"]))
        last = recap(scope=1, cadence="round", frame=0)
        self.assertEqual({"lost": 5, "gained": 0}, last["tokens"][0]["hp_change"])
        for route, expected in (("undo", 1), ("redo", 2)):
            code, result = self.json_request("POST", "/api/" + route, {
                "encounter_id": self.state["encounter_id"], "expected_revision": self.state["revision"],
            })
            self.assertEqual(200, code, result)
            self.state = result["state"]
            self.assertEqual(expected, len(recap()["rounds"]))
        self.server.engine = EncounterEngine.open(self.path)
        self.assertEqual(summary, recap())
        combat(None, None)
        self.assertEqual({"turns": 1, "finished": True}, recap()["rounds"][-1])
        combat(1, "scout")
        self.assertEqual([{"turns": 1, "finished": False}], recap()["rounds"])

    def test_serves_local_editor_and_blocks_unlisted_paths(self):
        status, html, headers = self.request("GET", "/")
        self.assertEqual(200, status)
        self.assertIn(b"Fantasia Battleboard", html)
        self.assertIn("connect-src 'self'", headers["Content-Security-Policy"])
        self.assertEqual(200, self.request("GET", "/editor.js")[0])
        self.assertEqual(200, self.request("GET", "/workspace.js")[0])
        self.assertEqual(200, self.request("GET", "/mechanical-history.js")[0])
        self.assertEqual(200, self.request("GET", "/character-reconciliation.js")[0])
        self.assertEqual(200, self.request("GET", "/ruler.js")[0])
        self.assertEqual(200, self.request("GET", "/reach.js")[0])
        self.assertEqual(200, self.request("GET", "/effects.js")[0])
        self.assertEqual(404, self.request("GET", "/../encounter.json")[0])

    def test_rejects_foreign_host_origin_and_missing_session_key(self):
        self.assertEqual(403, self.request("GET", "/api/state", headers={"Host": "outside.example"})[0])
        status, _ = self.json_request("POST", "/api/commands", {}, {**self.headers, "Origin": "http://outside.example"})
        self.assertEqual(403, status)
        status, _ = self.json_request("POST", "/api/commands", {}, {"Origin": self.server.url})
        self.assertEqual(403, status)

    def test_reach_can_save_fifty_feet_and_rejects_values_outside_the_range(self):
        operation = {"type": "set_token_properties", "token_id": "scout", "dm_confirmed": True,
                     "properties": {"reach_ft": 50}}
        self.apply(operation)
        self.assertEqual(50, EncounterEngine.open(self.path).snapshot()["tokens"][0]["reach_ft"])
        for invalid in (-1, 50.01, True):
            status, _ = self.commands({**operation, "properties": {"reach_ft": invalid}})
            self.assertEqual(422, status)
        self.assertEqual(self.state, EncounterEngine.open(self.path).snapshot())

    def test_saved_burst_can_disable_highlights_and_be_removed_without_exporting_it(self):
        effect = {"id": "burst", "x": 6, "y": 7, "radius_ft": 20}
        self.apply({"type": "put_effect", "effect": effect})
        self.assertEqual([effect], self.state["effects"])
        updated = {**effect, "highlight_tokens": False, "center_z_ft": -7.5}
        self.apply({"type": "put_effect", "effect": updated})
        self.assertEqual([updated], EncounterEngine.open(self.path).snapshot()["effects"])
        code, preview = self.json_request("POST", "/api/player-preview", {
            "encounter_id": self.state["encounter_id"], "expected_revision": self.state["revision"],
        })
        self.assertEqual(200, code)
        self.assertNotIn("effects", preview)
        self.apply({"type": "remove_effect", "effect_id": effect["id"]})
        self.assertEqual([], self.state["effects"])
        code, undo = self.json_request("POST", "/api/undo", {
            "encounter_id": self.state["encounter_id"], "expected_revision": self.state["revision"],
        })
        self.assertEqual(200, code)
        self.assertEqual([updated], undo["state"]["effects"])
        self.state = undo["state"]
        self.apply({"type": "put_effect", "effect": effect})
        self.assertEqual([effect], EncounterEngine.open(self.path).snapshot()["effects"])

    def test_invalid_burst_placement_leaves_the_encounter_intact(self):
        effect = {"id": "burst", "x": 6, "y": 7, "radius_ft": 20}
        for invalid in ({"x": 6.5}, {"y": 14}, {"radius_ft": 0}, {"highlight_tokens": "false"},
                        {"center_z_ft": True}, {"center_z_ft": None}, {"center_z_ft": -100001}):
            code, _ = self.commands({"type": "put_effect", "effect": {**effect, **invalid}})
            self.assertEqual(422, code)
        self.assertEqual(self.state, EncounterEngine.open(self.path).snapshot())

    def test_player_initiative_respects_turn_order_and_visibility(self):
        operations = []
        for token_id, score, visibility in [
            ("scout", 10, {"token": "player", "initiative": "dm"}),
            ("sentinel", 20, {"token": "player", "name": "player", "initiative": "player"}),
            ("wyvern", 30, {"token": "dm", "name": "player", "initiative": "player"}),
        ]:
            operations.append({"type": "set_token_properties", "token_id": token_id, "dm_confirmed": True,
                               "properties": {"initiative": score, "visibility": visibility}})
        combat = {"round": 2, "turn_token_id": "scout", "order": ["sentinel", "scout", "wyvern"]}
        self.apply(*operations, {"type": "set_combat", "combat": combat, "dm_confirmed": True})
        view = player_view(self.state, lambda _: None)["initiative"]
        self.assertEqual({"round": 2, "hidden_turn": False, "entries": [
            {"name": "Unnamed token", "initiative": None, "active": True},
            {"name": "Sentinel", "initiative": 20, "active": False},
        ]}, view)
        self.apply({"type": "set_combat", "combat": {**combat, "turn_token_id": "wyvern"}, "dm_confirmed": True})
        view = player_view(self.state, lambda _: None)["initiative"]
        self.assertTrue(view["hidden_turn"])
        self.assertEqual(["Sentinel", "Unnamed token"], [row["name"] for row in view["entries"]])
        self.apply({"type": "remove_token", "token_id": "sentinel"})
        self.assertEqual(["scout", "wyvern"], EncounterEngine.open(self.path).snapshot()["combat"]["order"])

    def test_round_hp_publishes_only_at_next_marked_player_turn(self):
        def turn(round_number, token_id):
            self.apply({"type": "set_combat", "dm_confirmed": True,
                        "combat": {"round": round_number, "turn_token_id": token_id, "hp_mode": "round"}})

        def update(**properties):
            self.apply({"type": "set_token_properties", "token_id": "scout",
                        "dm_confirmed": True, "properties": properties})

        update(player_character=True, visibility={"token": "player", "hp": "player", "altitude": "player"})
        turn(1, "scout")
        update(hp={"current": 15, "max": 18})
        turn(1, "sentinel")
        update(hp={"current": 10, "max": 18})
        self.assertNotIn("hp_change", player_view(self.state, lambda _: None, hp_mode="round")["tokens"][0])
        self.assertEqual(5, player_view(self.state, lambda _: None, hp_mode="turn")["tokens"][0]["hp_change"]["lost"])
        turn(2, "scout")
        token = player_view(self.state, lambda _: None, side=True, hp_mode="round")["tokens"][0]
        self.assertEqual({"lost": 8, "gained": 0, "end_hp": 10}, token["hp_change"])
        update(hp={"current": 12, "max": 18})
        self.assertEqual(10, player_view(self.state, lambda _: None, hp_mode="round")["tokens"][0]["hp_change"]["end_hp"])

    def test_live_hp_changes_share_the_trail_reset_boundary(self):
        def edit(token_id, **properties):
            return {"type": "set_token_properties", "token_id": token_id, "dm_confirmed": True,
                    "properties": properties}

        def turn(round_number, token_id):
            self.apply({"type": "set_combat", "dm_confirmed": True,
                        "combat": {"round": round_number, "turn_token_id": token_id}})

        self.apply(edit("scout", initiative=30, player_character=True, visibility={"token": "player", "hp": "player"}),
                   edit("sentinel", initiative=20), edit("wyvern", initiative=10))
        turn(1, "sentinel")
        self.apply(edit("scout", hp={"current": 15, "max": 18}))
        turn(1, "wyvern")
        self.apply(edit("scout", hp={"current": 16, "max": 18}))
        turn(2, "scout")
        view = player_view(self.state, lambda _: None)
        self.assertEqual({"lost": 3, "gained": 1}, view["tokens"][0]["hp_change"])
        self.assertEqual(view["tokens"][0]["hp_change"], self.state["dm_trail_hp"]["scout"])
        self.assertNotIn("movement", self.state)
        # Manual clear works even when only HP changed.
        self.apply({"type": "clear_movement"})
        self.assertNotIn("hp_change", player_view(self.state, lambda _: None)["tokens"][0])
        self.apply(edit("scout", hp={"current": 14, "max": 18}))
        turn(2, "sentinel")
        self.assertEqual({}, self.state["dm_trail_hp"])
        self.assertNotIn("hp_change", player_view(self.state, lambda _: None)["tokens"][0])

    def test_player_health_changes_and_templates_respect_visibility(self):
        def update(**properties):
            self.apply({"type": "set_token_properties", "token_id": "scout",
                        "dm_confirmed": True, "properties": properties})

        def projected():
            return player_view(self.state, lambda _: None)

        update(visibility={"token": "player", "hp": "player"}, notes="DM secret", player_character=True)
        self.apply({"type": "set_combat", "dm_confirmed": True,
                    "combat": {"round": 1, "turn_token_id": "scout"}})
        update(hp={"current": 10, "max": 18})
        update(hp={"current": 14, "max": 18})
        self.assertEqual({"lost": 8, "gained": 4}, projected()["tokens"][0]["hp_change"])
        self.assertNotIn("notes", projected()["tokens"][0])
        template = {"id": "test", "x": 2, "y": 3, "radius_ft": 10}
        self.apply({"type": "put_effect", "effect": {**template, "visibility": {"effect": "player"}}},
                   {"type": "put_effect", "effect": {**template, "id": "private"}},
                   {"type": "put_effect", "effect": {**template, "id": "expired",
                    "expires_at_round": 1, "visibility": {"effect": "player"}}})
        self.apply({"type": "set_combat", "dm_confirmed": True,
                    "combat": {"round": 2, "turn_token_id": "scout"}})
        self.assertNotIn("hp_change", projected()["tokens"][0])
        self.assertEqual([{"x": 2, "y": 3, "radius_ft": 10}], projected()["effects"])
        update(hp={"current": 8, "max": 18}, visibility={"token": "player", "hp": "dm"})
        update(visibility={"token": "player", "hp": "player"})
        self.assertNotIn("hp_change", projected()["tokens"][0])
        self.assertEqual({"lost": 6, "gained": 0}, self.state["dm_turn_hp"]["scout"])
        self.apply({"type": "set_combat", "dm_confirmed": True,
                    "combat": {"round": 2, "turn_token_id": None}})
        update(hp={"current": 12, "max": 18})
        self.assertEqual({"lost": 0, "gained": 4}, projected()["tokens"][0]["hp_change"])

    def test_movement_recaps_count_difficult_terrain_and_filter_player_cost(self):
        token = self.state["tokens"][0]
        self.apply({"type": "set_token_properties", "token_id": token["id"],
                    "properties": {"visibility": {"token": "player", "name": "player"}}})
        region = {"id": "mud", "x": 6, "y": 6, "width": 1, "height": 1,
                  "elevation_ft": 0, "tactical": "difficult"}
        self.apply({"type": "put_terrain", "terrain": region},
                   {"type": "put_terrain", "terrain": {**region, "id": "mud-public", "x": 7,
                    "visibility": {"terrain": "player"}}})
        self.apply({"type": "move_token", "token_id": token["id"], "position": {"x": 8.5, "y": 6.5, "z_ft": 0}})
        move = EncounterEngine.open(self.path).snapshot()["movement"][-1]
        self.assertEqual((15, 10, 25), (move["horizontal_ft"], move["difficult_extra_ft"], move["movement_ft"]))
        public_move = player_view(self.state, lambda _: None)["movement"][-1]
        self.assertEqual((20, 5), (public_move["movement_ft"], public_move["difficult_extra_ft"]))
        self.apply({"type": "move_token", "token_id": token["id"],
                    "position": {"x": 5.5, "y": 6.5, "z_ft": 5, "support": "air"}})
        self.assertEqual(0, self.state["movement"][-1]["difficult_extra_ft"])
        code, undo = self.json_request("POST", "/api/undo", {
            "encounter_id": self.state["encounter_id"], "expected_revision": self.state["revision"],
        })
        self.assertEqual(200, code)
        self.assertEqual([move], undo["state"]["movement"])

    def test_player_conditions_share_only_active_badges_and_requested_countdowns(self):
        conditions = [
            {"name": "Poison", "icon": "poison", "expires_at_round": 6},
            {"name": "Charm Person", "icon": "sparkle", "expires_at_round": 5, "show_countdown": False},
            {"name": "Blind", "icon": "blinded", "expires_at_round": 2},
            "Prone",
        ]
        self.state["combat"]["elapsed_rounds"] = 2
        token = self.state["tokens"][0]
        token.update(conditions=conditions, visibility={"token": "player", "conditions": "player"})
        self.assertEqual([
            {"name": "Poison", "icon": "poison", "count": 4},
            {"name": "Charm Person", "icon": "sparkle"},
            {"name": "Prone"},
        ], player_view(self.state, lambda _: None)["tokens"][0]["conditions"])
        token["visibility"]["conditions"] = "dm"
        self.assertNotIn("conditions", player_view(self.state, lambda _: None)["tokens"][0])

    def test_round_durations_survive_round_reversal_undo_and_combat_restart(self):
        def turn(round_number, token_id):
            return {"type": "set_combat", "dm_confirmed": True,
                    "combat": {"round": round_number, "turn_token_id": token_id}}

        conditions = ["Prone", {"name": "Stunned", "expires_at_round": 1}]
        burst = {"id": "smoke", "x": 2, "y": 2, "radius_ft": 10, "expires_at_round": 1}
        self.apply({"type": "set_token_properties", "token_id": "scout", "dm_confirmed": True,
                    "properties": {"conditions": conditions}}, {"type": "put_effect", "effect": burst},
                   turn(1, "scout"))
        self.apply(turn(1, "sentinel"))
        self.assertEqual(0, self.state["combat"].get("elapsed_rounds", 0))
        self.apply(turn(2, "scout"))
        self.assertEqual(1, self.state["combat"]["elapsed_rounds"])
        self.apply(turn(1, "sentinel"))
        self.assertEqual(0, self.state["combat"]["elapsed_rounds"])
        code, undo = self.json_request("POST", "/api/undo", {
            "encounter_id": self.state["encounter_id"], "expected_revision": self.state["revision"],
        })
        self.assertEqual(200, code)
        self.state = undo["state"]
        self.assertEqual(1, self.state["combat"]["elapsed_rounds"])
        self.apply(turn(None, None), turn(1, "scout"))
        saved = EncounterEngine.open(self.path).snapshot()
        self.assertEqual(1, saved["combat"]["elapsed_rounds"])
        self.assertEqual([burst], saved["effects"])
        self.assertEqual(conditions, saved["tokens"][0]["conditions"])

    def test_out_of_combat_clears_active_turn_and_only_shows_public_tokens(self):
        turn = {"type": "set_combat", "combat": {"round": 2, "turn_token_id": "scout"}, "dm_confirmed": True}
        self.apply(turn, {"type": "set_token_properties", "token_id": "scout",
                          "properties": {"visibility": {"token": "player", "name": "player"}}})
        before = self.state["tokens"][0]
        mark = {"type": "set_token_properties", "properties": {"out_of_combat": True}, "dm_confirmed": True}
        self.apply({**mark, "token_id": "scout"}, {**mark, "token_id": "wyvern"})
        self.assertEqual({**before, "out_of_combat": True}, self.state["tokens"][0])
        self.assertEqual({"round": 2, "turn_token_id": None}, self.state["combat"])
        self.assertEqual(422, self.commands(turn)[0])
        _, view = self.preview()
        self.assertEqual(["Scout"], [token["name"] for token in view["tokens"]])
        self.assertTrue(view["tokens"][0]["out_of_combat"])
        reopened = EncounterEngine.open(self.path)
        restored = reopened.undo(expected_revision=self.state["revision"])
        self.assertEqual(turn["combat"], restored["combat"])
        self.assertEqual(before, restored["tokens"][0])

    def test_edit_and_resize_reopen_at_exact_positions(self):
        self.apply({"type": "move_token", "token_id": "scout",
                    "position": {"x": 1, "y": 1.5, "z_ft": 14, "footprint": {"w": 2, "h": 1}}})
        self.apply({"type": "set_arena", "changes": {"width_squares": 20, "feet_per_square": 10}})
        reopened = EncounterEngine.open(self.path).snapshot()
        self.assertEqual(self.state, reopened)
        token = reopened["tokens"][0]
        self.assertEqual((1, 1.5, 14), (token["x"], token["y"], token["absolute_z_ft"]))
        self.assertEqual(10, reopened["arena"]["feet_per_square"])
        status, response = self.commands({"type": "remove_token", "token_id": "scout"}, expected=0)
        self.assertEqual(409, status)
        self.assertEqual(self.state, response["state"])

    def test_undo_and_redo_reopen_from_disk(self):
        self.apply({"type": "remove_token", "token_id": "scout"})
        for action, expected_count in (("undo", 3), ("redo", 2)):
            status, result = self.json_request("POST", f"/api/{action}", {
                "expected_revision": self.state["revision"], "encounter_id": self.state["encounter_id"],
            })
            self.assertEqual(200, status)
            self.state = result["state"]
            self.assertEqual(expected_count, len(self.state["tokens"]))
        self.assertEqual(self.state, EncounterEngine.open(self.path).snapshot())

    def test_side_map_is_saved_independently_and_excluded_from_player_preview(self):
        overhead_id, overhead = self.register("background", png(b"abc"))
        side_id, side = self.register("side-map", png(b"xyz"))
        side_map = {"asset_id": side_id, "bottom_ft": -10, "top_ft": 30}
        self.apply(overhead, side, {"type": "set_arena", "changes": {
            "background_asset_id": overhead_id, "side_map": side_map,
        }})
        arena = EncounterEngine.open(self.path).snapshot()["arena"]
        self.assertEqual(overhead_id, arena["background_asset_id"])
        self.assertEqual(side_map, arena["side_map"])
        for changes in ({"top_ft": -10}, {"bottom_ft": True}, {"asset_id": overhead_id}):
            status, _ = self.commands({"type": "set_arena", "changes": {"side_map": {**side_map, **changes}}})
            self.assertEqual(422, status)
        code, preview = self.json_request("POST", "/api/player-preview", {
            "encounter_id": self.state["encounter_id"], "expected_revision": self.state["revision"],
        })
        self.assertEqual(200, code)
        self.assertNotIn("side_map", preview["arena"])
        self.assertEqual({}, preview["assets"])
        self.apply({"type": "set_arena", "changes": {"side_map": None}})
        code, undo = self.json_request("POST", "/api/undo", {
            "encounter_id": self.state["encounter_id"], "expected_revision": self.state["revision"],
        })
        self.assertEqual(200, code)
        self.assertEqual(side_map, undo["state"]["arena"]["side_map"])

    def test_background_replacement_and_nondestructive_crop(self):
        original_positions = [(token["x"], token["y"]) for token in self.state["tokens"]]
        for color in (b"abc", b"def"):
            image = png(color)
            asset_id, register = self.register("background", image)
            self.apply(register, {"type": "set_arena", "changes": {"background_asset_id": asset_id}})
            self.assertEqual(image, self.request("GET", "/api/art?id=" + asset_id)[1])
        self.assertEqual(original_positions, [(token["x"], token["y"]) for token in self.state["tokens"]])
        image = png(b"xyz")
        portrait, register = self.register("portrait", image)
        crop = {"x": .75, "y": .25, "zoom": 2}
        self.apply(register, {"type": "set_token_properties", "token_id": "scout",
                              "properties": {"portrait_asset_id": portrait, "portrait_crop": crop}})
        token = EncounterEngine.open(self.path).snapshot()["tokens"][0]
        self.assertEqual(crop, token["portrait_crop"])
        self.assertEqual(image, self.request("GET", "/api/art?id=" + portrait)[1])
        status, _ = self.commands({"type": "set_token_properties", "token_id": "scout",
                                   "properties": {"portrait_crop": {**crop, "zoom": 99}}})
        self.assertEqual(422, status)

    def test_invalid_artwork_is_rejected_before_storage(self):
        invalid = [b"<svg></svg>", png(b"abc")[:-1], png(b"abc") + b"trailing bytes"]
        for raw in invalid:
            with self.subTest(raw=raw):
                self.assertEqual(422, self.upload("portrait", raw)[0])
        self.assertFalse(self.path.with_name(self.path.name + ".assets").exists())

    def test_circle_color_and_position_survive_reopen_and_undo(self):
        original = self.state["terrain"][0]
        self.assertNotIn("shape", original)
        circle = {**original, "shape": "circle", "width": 4, "color": "#ff7148"}
        self.apply({"type": "put_terrain", "terrain": circle})
        moved = {**circle, "x": 2, "y": 4}
        self.apply({"type": "put_terrain", "terrain": moved})
        reopened = EncounterEngine.open(self.path)
        self.assertEqual(moved, reopened.snapshot()["terrain"][0])
        self.assertEqual(circle, reopened.undo(expected_revision=2)["terrain"][0])
        self.assertEqual(original, reopened.undo(expected_revision=3)["terrain"][0])
        reopened.redo(expected_revision=4)
        self.assertEqual(moved, reopened.redo(expected_revision=5)["terrain"][0])

    def test_rejects_invalid_terrain_shape_color_and_bounds(self):
        original = self.state["terrain"][0]
        for changes in (
            {"shape": "triangle"}, {"shape": "circle"}, {"color": "tomato"},
            {"color": "#00112233"}, {"shape": "circle", "width": 4, "x": 15},
        ):
            with self.subTest(changes=changes):
                status, _ = self.commands({"type": "put_terrain", "terrain": {**original, **changes}})
                self.assertEqual(422, status)
        self.assertEqual(self.state, EncounterEngine.open(self.path).snapshot())

    def preview(self, revision=None):
        return self.json_request("POST", "/api/player-preview", {
            "encounter_id": self.state["encounter_id"],
            "expected_revision": self.state["revision"] if revision is None else revision,
        })

    def test_player_preview_defaults_private_and_checks_revision(self):
        status, view = self.preview()
        self.assertEqual(200, status)
        self.assertEqual({"arena": {"width_squares": 18, "height_squares": 13, "feet_per_square": 5},
                          "tokens": [], "terrain": [], "assets": {}},
                         {field: value for field, value in view.items() if field != "backup"})
        self.assertEqual(3, len(view["backup"]["state"]["tokens"]))
        status, result = self.preview(revision=1)
        self.assertEqual(409, status)
        self.assertEqual({"error"}, result.keys())

    def test_player_preview_filters_token_fields_and_hidden_regions(self):
        private = self.state["tokens"][0]
        self.apply({"type": "set_token_properties", "token_id": private["id"],
                    "properties": {"visibility": {"token": "dm", "name": "player", "hp": "player"}}})
        self.apply({"type": "set_token_properties", "token_id": "wyvern",
                    "properties": {"visibility": {"token": "player", "ac": "player"}}})
        public_region = {**self.state["terrain"][0], "visibility": {"terrain": "player"}}
        self.apply({"type": "put_terrain", "terrain": public_region})
        status, view = self.preview()
        self.assertEqual(200, status)
        self.assertEqual([{"x": 10.5, "y": 9.5, "footprint": {"w": 1, "h": 1}, "ac": 16}], view["tokens"])
        self.assertEqual([{field: public_region[field] for field in
                           ("x", "y", "width", "height", "elevation_ft")}], view["terrain"])

    def test_object_projection_hides_stats_and_undo_restores_character(self):
        token = self.state["tokens"][2]
        self.apply({"type": "set_token_properties", "token_id": token["id"], "properties": {
            "kind": "object", "visibility": dict.fromkeys(("token", "name", "hp", "ac", "altitude"), "player"),
        }})
        _, view = self.preview(1)
        self.assertEqual([{"kind": "object", "name": token["name"], "x": token["x"], "y": token["y"],
                           "footprint": token["footprint"]}], view["tokens"])
        reopened = EncounterEngine.open(self.path)
        self.assertEqual(token["hp"], reopened.snapshot()["tokens"][2]["hp"])
        self.assertEqual(token, reopened.undo(expected_revision=1)["tokens"][2])

    def test_hidden_object_name_overrides_player_visibility_and_undo_restores_it(self):
        self.apply({"type": "set_token_properties", "token_id": "scout", "properties": {
            "kind": "object", "visibility": {"token": "player", "name": "player"},
        }})
        self.apply({"type": "set_token_properties", "token_id": "scout", "properties": {"hide_name": True}})
        _, view = self.preview(2)
        public = view["tokens"][0]
        self.assertTrue(public["hide_name"])
        self.assertNotIn("name", public)
        reopened = EncounterEngine.open(self.path)
        token = reopened.snapshot()["tokens"][0]
        self.assertEqual(("Scout", "player", True), (token["name"], token["visibility"]["name"], token["hide_name"]))
        restored = reopened.undo(expected_revision=2)
        self.assertEqual("Scout", player_view(restored, lambda _: None)["tokens"][0]["name"])

    def test_preview_art_needs_both_approvals_and_replacements_reset_visibility(self):
        background, put_background = self.register("background", png(b"abc"))
        portrait, put_portrait = self.register("portrait", png(b"def"))
        replacement, put_replacement = self.register("background", png(b"xyz"))
        crop = {"x": .2, "y": .7, "zoom": 2}
        self.apply(put_background, put_portrait, put_replacement,
                   {"type": "set_arena", "changes": {
                       "background_asset_id": background, "visibility": {"background": "player"},
                   }},
                   {"type": "set_token_properties", "token_id": "scout", "properties": {
                       "portrait_asset_id": portrait, "portrait_crop": crop,
                       "visibility": {"token": "player", "portrait": "player"},
                   }})
        _, private_view = self.preview()
        self.assertEqual({}, private_view["assets"])
        self.assertNotIn("background_asset_id", private_view["arena"])
        self.assertNotIn("portrait_crop", private_view["tokens"][0])
        for operation in (put_background, put_portrait, put_replacement):
            operation["asset"]["visibility"] = {"asset": "player"}
        self.apply(put_background, put_portrait, put_replacement)
        status, view = self.preview()
        self.assertEqual(200, status)
        self.assertEqual({"art-1": png(b"abc"), "art-2": png(b"def")},
                         {key: b64decode(value) for key, value in view["assets"].items()})
        self.assertEqual(crop, view["tokens"][0]["portrait_crop"])
        self.assertNotIn(background, json.dumps(view))
        self.apply({"type": "set_arena", "changes": {"background_asset_id": replacement}},
                   {"type": "set_token_properties", "token_id": "scout", "properties": {"portrait_asset_id": None}})
        self.assertEqual({}, self.preview()[1]["assets"])

    def test_projection_drops_unrecognized_metadata_and_never_reads_private_art(self):
        self.state["arena"].update(background_asset_id="private", visibility={"background": "unknown"})
        self.state["assets"]["private"] = {"filename": "secret.png", "kind": "background"}
        self.state["tokens"][0]["visibility"] = {"token": "player", "name": "unknown", "notes": "player"}
        self.state["tokens"][0]["notes"] = "secret note"
        self.state["annotations"] = [{"text": "secret annotation", "visibility": {"overlay": "player"}}]

        def deny_read(filename):
            self.fail(f"Projection read private artwork: {filename}")

        view = player_view(self.state, deny_read)
        self.assertEqual([{"x": 5.5, "y": 6.5, "footprint": {"w": 1, "h": 1}}], view["tokens"])
        self.assertNotIn("secret", json.dumps(view))
