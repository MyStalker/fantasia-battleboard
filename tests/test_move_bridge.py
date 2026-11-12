"""Integration tests for the distinct token proposal and DM approval listeners."""

import http.client
import json
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Thread
from unittest.mock import patch
from uuid import uuid4

from battleboard.editor import BridgeServer, EditorServer, demo_encounter
from battleboard.engine import EncounterEngine
from battleboard.images import Artwork
from battleboard.move_bridge import BridgeError, MoveBridge, open_bridge_key, read_bridge_key
from battleboard.storage import SaveError
from test_editor import png


def update(token_id, **changes):
    return {"type": "update_token", "token_id": token_id, "changes": changes}


def add(token_id, x=17.5, y=12.5):
    return {"type": "add_token", "token": {"id": token_id, "name": "New Scout", "x": x, "y": y}}


class MoveBridgeTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "encounter.json"
        self.engine = EncounterEngine.create(self.path, demo_encounter())
        self.artwork = Artwork(self.path.with_name(self.path.name + ".assets"))
        self.bridge = MoveBridge(self.engine, self.artwork)
        self.key_path = self.path.with_name("move.bridge-key")
        key = open_bridge_key(self.key_path)
        self.client = self.serve(BridgeServer(0, self.bridge, key))
        self.editor = self.serve(EditorServer(0, self.engine, self.path, self.bridge))
        self.auth = {"Authorization": f"Bearer {key}"}
        self.dm = {"Origin": self.editor.url, "X-Battleboard-Key": self.editor.session_key}
        self.state = self.engine.snapshot()
        self.move = {
            "request_id": str(uuid4()), "encounter_id": self.state["encounter_id"],
            "expected_revision": 0, "token_id": "wyvern", "position": {"x": 12.5, "y": 9.5},
        }

    def serve(self, server):
        thread = Thread(target=server.serve_forever, kwargs={"poll_interval": .02})
        thread.start()

        def stop():
            server.shutdown()
            thread.join()
            server.server_close()

        self.addCleanup(stop)
        return server

    def call(self, server, method, path, headers=None, payload=None, *, raw=None):
        headers = dict(headers or {})
        if payload is not None:
            headers["Content-Type"] = "application/json"
            raw = json.dumps(payload).encode()
        connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=3)
        try:
            connection.request(method, path, raw, headers)
            response = connection.getresponse()
            return response.status, response.read() if response.getheader("Content-Type") == "image/png" else json.load(response)
        finally:
            connection.close()

    def propose(self, payload=None):
        return self.call(self.client, "POST", "/bridge/proposals", self.auth, self.move if payload is None else payload)

    def review(self, decision="approve", request_id=None):
        return self.call(self.editor, "POST", "/api/bridge-review", self.dm, {
            "request_id": request_id or self.move["request_id"], "decision": decision,
        })

    def edits(self, *operations):
        state = self.engine.snapshot()
        return {"request_id": str(uuid4()), "encounter_id": state["encounter_id"],
                "expected_revision": state["revision"], "operations": list(operations)}

    def review_all(self, ids, headers=None):
        return self.call(self.editor, "POST", "/api/bridge-review-all",
                         self.dm if headers is None else headers, {"request_ids": ids})

    def stage(self, raw, headers=None):
        return self.call(self.client, "POST", "/bridge/portraits",
                         {**(self.auth if headers is None else headers), "Content-Type": "image/png"}, raw=raw)

    def player(self):
        state = self.engine.snapshot()
        return self.call(self.editor, "POST", "/api/player-preview", self.dm, {
            "encounter_id": state["encounter_id"], "expected_revision": state["revision"],
        })[1]

    def remote_messages(self, messages, encounter=None):
        initialize = {"id": 1, "method": "initialize",
                      "params": {"protocolVersion": "2025-11-25", "capabilities": {},
                                 "clientInfo": {"name": "test", "version": "1"}}}
        source = "".join(json.dumps({"jsonrpc": "2.0", **message}) + "\n"
                         for message in [initialize, {"method": "notifications/initialized"}, *messages])
        result = subprocess.run(
            [sys.executable, "-m", "battleboard.remote_mcp", "--port", str(self.client.server_port),
             "--key-file", str(self.key_path), "--encounter", encounter or self.state["encounter_id"]],
            input=source, text=True, capture_output=True, timeout=8, check=True,
        )
        return {message["id"]: message for message in map(json.loads, result.stdout.splitlines())}

    def test_remote_mcp_moves_require_local_approval_and_are_idempotent(self):
        args = {field: self.move[field] for field in ("request_id", "expected_revision", "token_id")}
        args.update(self.move["position"])
        proposal = {"method": "tools/call", "params": {"name": "propose_move", "arguments": args}}
        results = self.remote_messages([
            {"id": 2, "method": "tools/list"},
            {"id": 3, "method": "tools/call", "params": {"name": "read_board"}},
            {"id": 4, **proposal},
            {"id": 5, **proposal},
        ])
        self.assertEqual("2025-11-25", results[1]["result"]["protocolVersion"])
        self.assertEqual({"read_board", "propose_move", "proposal_status"},
                         {tool["name"] for tool in results[2]["result"]["tools"]})
        read = results[3]["result"]["structuredContent"]
        self.assertEqual(0, read["revision"])
        self.assertEqual({"id", "name", "x", "y", "absolute_z_ft", "footprint"}, read["tokens"][0].keys())
        receipt = results[4]["result"]["structuredContent"]
        self.assertEqual("pending", receipt["status"])
        self.assertEqual(receipt, results[5]["result"]["structuredContent"])
        self.assertEqual(self.state, self.engine.snapshot())
        self.assertEqual(200, self.review()[0])
        replies = self.remote_messages([
            {"id": 2, "method": "tools/call", "params": {
                "name": "proposal_status", "arguments": {"request_id": self.move["request_id"]},
            }},
            {"id": 3, "method": "tools/call", "params": {
                "name": "propose_move", "arguments": {**args, "request_id": str(uuid4()), "x": 13.5},
            }},
            {"id": 4, "method": "tools/call", "params": {
                "name": "propose_move", "arguments": {**args, "approval": True},
            }},
        ])
        status = replies[2]["result"]["structuredContent"]
        self.assertEqual(("applied", 1), (status["status"], status["applied_revision"]))
        self.assertTrue(replies[3]["result"]["isError"])
        self.assertTrue(replies[4]["result"]["isError"])
        self.assertEqual([], self.bridge.pending())
        self.assertEqual(12.5, EncounterEngine.open(self.path).snapshot()["tokens"][2]["x"])

    def test_remote_mcp_cannot_read_another_encounter_or_approve(self):
        results = self.remote_messages([
            {"id": 2, "method": "tools/call", "params": {"name": "read_board"}},
            {"id": 3, "method": "tools/call", "params": {"name": "approve_move"}},
            {"id": 4, "method": "tools/call", "params": {"name": "propose_move", "arguments": {
                "request_id": self.move["request_id"], "expected_revision": 0, "token_id": "wyvern",
                "x": 12.5, "y": 9.5,
            }}},
        ], encounter=str(uuid4()))
        self.assertTrue(results[2]["result"]["isError"])
        self.assertNotIn("structuredContent", results[2]["result"])
        self.assertEqual(-32602, results[3]["error"]["code"])
        self.assertTrue(results[4]["result"]["isError"])
        self.assertEqual([], self.bridge.pending())
        self.assertEqual(self.state, self.engine.snapshot())

    def test_bridge_disabled_without_opt_in(self):
        disabled = self.serve(EditorServer(0, self.engine, self.path))
        code, bootstrap = self.call(disabled, "GET", "/api/state")
        self.assertEqual(200, code)
        self.assertFalse(bootstrap["bridge_enabled"])
        self.assertEqual(404, self.call(disabled, "GET", "/api/bridge-review")[0])

    def test_separate_authentication_and_minimal_read(self):
        self.assertEqual(read_bridge_key(self.key_path), open_bridge_key(self.key_path))
        self.assertEqual(403, self.call(self.client, "GET", "/bridge/state")[0])
        self.assertEqual(403, self.call(self.client, "GET", "/bridge/state", self.dm)[0])
        self.assertEqual(403, self.call(self.client, "GET", "/bridge/state", {**self.auth, "Host": "foreign.test"})[0])
        for path in ("/api/state", "/api/art?id=secret", "/api/bridge-review", "/api/bridge-portrait?id=secret", "/"):
            self.assertEqual(404, self.call(self.client, "GET", path, self.auth)[0])
        for path in ("/api/commands", "/api/bridge-review", "/api/bridge-review-all", "/bridge/apply"):
            self.assertEqual(404, self.call(self.client, "POST", path, self.auth, self.move)[0])
        self.assertEqual(403, self.call(self.editor, "GET", "/api/bridge-review", self.auth)[0])
        self.assertEqual(403, self.call(self.editor, "POST", "/api/bridge-review",
                                       {**self.auth, "Origin": self.editor.url}, self.move)[0])
        code, view = self.call(self.client, "GET", "/bridge/state", self.auth)
        self.assertEqual(200, code)
        self.assertEqual({"encounter_id", "revision", "arena", "tokens"}, view.keys())
        self.assertEqual({"id", "name", "x", "y", "absolute_z_ft", "footprint", "hp", "ac",
                          "support", "visibility", "portrait_asset_id", "portrait_crop", "player_portrait"},
                         view["tokens"][0].keys())
        self.assertEqual({"current": 18, "max": 18}, view["tokens"][0]["hp"])

    def test_preview_approval_and_retry_apply_once_and_are_undoable(self):
        code, proposal = self.propose()
        self.assertEqual(200, code)
        self.assertEqual(("pending", {"x": 10.5, "y": 9.5}, {"x": 12.5, "y": 9.5}),
                         (proposal["status"], proposal["from"], proposal["to"]))
        self.assertEqual(self.state, EncounterEngine.open(self.path).snapshot())
        self.assertEqual((200, proposal), self.propose())
        self.assertEqual(409, self.propose({**self.move, "position": {"x": 13.5, "y": 9.5}})[0])

        with ThreadPoolExecutor(max_workers=2) as pool:
            reviews = list(pool.map(lambda _: self.review(), range(2)))
        self.assertTrue(all(code == 200 and result["proposal"]["applied_revision"] == 1
                            for code, result in reviews))
        status_path = f'/bridge/proposals/{self.move["request_id"]}'
        self.assertEqual("applied", self.call(self.client, "GET", status_path, self.auth)[1]["status"])
        self.assertEqual("applied", self.propose()[1]["status"])
        reopened = EncounterEngine.open(self.path)
        token = reopened.snapshot()["tokens"][2]
        self.assertEqual((12.5, 9.5, 30), (token["x"], token["y"], token["absolute_z_ft"]))
        self.assertEqual(1, reopened.snapshot()["revision"])
        restarted = MoveBridge(reopened)
        self.assertEqual(1, restarted.status(self.move["request_id"])["applied_revision"])
        with self.assertRaises(BridgeError) as error:
            restarted.propose({**self.move, "expected_revision": 1, "position": {"x": 14.5, "y": 9.5}})
        self.assertEqual(409, error.exception.status)
        self.assertEqual(self.state["tokens"], reopened.undo(expected_revision=1)["tokens"])

    def test_reject_and_stale_moves_do_not_mutate_the_board(self):
        self.assertEqual(200, self.propose()[0])
        self.assertEqual("rejected", self.review("reject")[1]["proposal"]["status"])
        self.assertEqual("rejected", self.review()[1]["proposal"]["status"])
        self.assertEqual(self.state, self.engine.snapshot())
        self.move["request_id"] = str(uuid4())
        self.assertEqual(200, self.propose()[0])
        self.engine.submit({"encounter_id": self.state["encounter_id"], "expected_revision": 0,
                            "request_id": str(uuid4()), "operations": [
                                {"type": "set_token_properties", "token_id": "scout", "properties": {"name": "Scout II"}},
                            ]})
        before = self.engine.snapshot()
        self.assertEqual("stale", self.review()[1]["proposal"]["status"])
        self.assertEqual(before, self.engine.snapshot())

    def test_invalid_proposals_and_expired_approval(self):
        for update in ({"token_id": "missing"}, {"position": {"x": 18, "y": 9}},
                       {"position": {"x": 10, "y": 9, "z_ft": 100}}, {"hp": 99},
                       {"operations": []}, {"position": {"x": 10.5, "y": 9.5}}):
            with self.subTest(update=update):
                self.assertEqual(422, self.propose({**self.move, **update})[0])
        self.assertEqual(400, self.propose({**self.move, "position": {"x": float("nan"), "y": 9}})[0])
        self.assertEqual(409, self.propose({**self.move, "expected_revision": 9})[0])
        with patch("battleboard.move_bridge.monotonic", return_value=100):
            self.assertEqual(200, self.propose()[0])
        with patch("battleboard.move_bridge.monotonic", return_value=701):
            self.assertEqual("expired", self.review()[1]["proposal"]["status"])
        self.assertEqual(self.state, self.engine.snapshot())

    def test_six_edit_types_preview_apply_project_and_undo_as_one(self):
        initial = self.engine.submit({
            "encounter_id": self.state["encounter_id"], "expected_revision": 0, "request_id": str(uuid4()),
            "operations": [
                {"type": "set_token_properties", "token_id": "wyvern",
                 "properties": {"visibility": {"token": "player", "name": "player"}}},
                {"type": "set_combat", "combat": {"round": 1, "turn_token_id": "sentinel"}, "dm_confirmed": True},
            ],
        })
        self.assertEqual("Wyvern", self.player()["tokens"][0]["name"])
        raw = png(b"\x13\x45\x67")
        self.assertEqual(403, self.stage(raw, {})[0])
        self.assertEqual(422, self.stage(b"invalid")[0])
        asset_id = self.stage(raw)[1]["portrait_asset_id"]
        art_path = f"/api/bridge-portrait?id={asset_id}"
        self.assertEqual(404, self.call(self.editor, "GET", art_path, self.dm)[0])

        payload = self.edits(
            add("test-scout"),
            update("test-scout", name="Scout Reinforcement"),
            {"type": "remove_token", "token_id": "sentinel"},
            update("scout", hp_delta=-10, ac=17, absolute_z_ft=15),
            update("scout", footprint={"w": 2, "h": 3}),
            update("scout", portrait_asset_id=asset_id, visibility={"token": "player", "portrait": "player"}),
            update("wyvern", visibility={"token": "dm"}),
        )
        code, proposal = self.propose(payload)
        self.assertEqual(200, code, proposal)
        self.assertEqual(initial, self.engine.snapshot())
        self.assertFalse(self.artwork.directory.exists())
        changes = {row["token_id"]: row for row in proposal["changes"]}
        self.assertEqual("Scout Reinforcement", changes["test-scout"]["token_name"])
        self.assertEqual({"before": True, "after": None}, changes["sentinel"]["fields"]["active_turn"])
        self.assertEqual({"before": {"current": 18, "max": 18}, "after": {"current": 8, "max": 18}},
                         changes["scout"]["fields"]["hp"])
        self.assertEqual(403, self.call(self.editor, "GET", art_path, self.auth)[0])
        self.assertEqual((200, raw), self.call(self.editor, "GET", art_path, self.dm))

        code, result = self.review(request_id=proposal["request_id"])
        self.assertEqual(200, code, result)
        self.assertEqual("applied", result["proposal"]["status"])
        reopened = EncounterEngine.open(self.path)
        current = reopened.snapshot()
        self.assertEqual(2, current["revision"])
        self.assertEqual({"round": 1, "turn_token_id": None}, current["combat"])
        tokens = {token["id"]: token for token in current["tokens"]}
        self.assertNotIn("sentinel", tokens)
        self.assertEqual((17.5, 12.5), (tokens["test-scout"]["x"], tokens["test-scout"]["y"]))
        self.assertEqual((8, 17, 15, {"w": 2, "h": 3}, asset_id),
                         (tokens["scout"]["hp"]["current"], tokens["scout"]["ac"], tokens["scout"]["absolute_z_ft"],
                          tokens["scout"]["footprint"], tokens["scout"]["portrait_asset_id"]))
        player = self.player()
        self.assertEqual(["Scout Reinforcement"], [token["name"] for token in player["tokens"] if "name" in token])
        self.assertIn(player["tokens"][0]["portrait_asset_id"], player["assets"])
        restored = reopened.undo(expected_revision=2)
        for field in ("tokens", "assets", "combat"):
            self.assertEqual(initial[field], restored[field])
        redone = reopened.redo(expected_revision=3)
        for field in ("tokens", "assets", "combat"):
            self.assertEqual(current[field], redone[field])

    def test_bulk_accepts_thirteen_reviewed_proposals_once_and_recovers_receipts(self):
        payloads = [self.edits(add(f"extra-{index}", index + .5, 12.5)) for index in range(11)]
        payloads.extend([self.edits(update("scout", name="Trail Scout")),
                         self.edits(update("scout", hp_delta=-3))])
        for payload in payloads:
            code, result = self.propose(payload)
            self.assertEqual(200, code, result)
        ids = [payload["request_id"] for payload in payloads]
        self.assertEqual(403, self.review_all(ids, {**self.auth, "Origin": self.editor.url})[0])
        self.assertEqual(409, self.review_all(ids[:-1])[0])
        self.assertEqual(self.state, self.engine.snapshot())
        with patch.object(self.engine._store, "commit", side_effect=SaveError("simulated write failure")):
            self.assertEqual(500, self.review_all(ids)[0])
        self.assertEqual(13, len(self.bridge.pending()))
        self.assertEqual(self.state, EncounterEngine.open(self.path).snapshot())

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: self.review_all(ids), range(2)))
        for code, result in results:
            self.assertEqual(200, code, result)
            self.assertEqual({(request_id, 1, "applied") for request_id in ids},
                             {(item["request_id"], item["applied_revision"], item["status"])
                              for item in result["proposals"]})
        reopened = EncounterEngine.open(self.path)
        self.assertEqual(1, reopened.snapshot()["revision"])
        self.assertEqual(14, len(reopened.snapshot()["tokens"]))
        scout = reopened.snapshot()["tokens"][0]
        self.assertEqual(("Trail Scout", 15), (scout["name"], scout["hp"]["current"]))
        self.assertEqual(ids, reopened.history()[-1]["bridge_request_ids"])
        restarted = MoveBridge(reopened)
        self.assertTrue(all(restarted.status(request_id)["status"] == "applied" for request_id in ids))
        self.assertEqual(13, len(restarted.review_all(ids)))
        self.assertEqual(self.state["tokens"], reopened.undo(expected_revision=1)["tokens"])

    def test_bulk_conflicts_keep_all_proposals_pending(self):
        first = self.edits(update("scout", hp_delta=-3))
        second = self.edits(update("scout", hp_delta=-4))
        self.assertEqual(200, self.propose(first)[0])
        self.assertEqual(200, self.propose(second)[0])
        code, error = self.review_all([first["request_id"], second["request_id"]])
        self.assertEqual(409, code, error)
        self.assertIn("reviewed result", error["error"])
        self.assertEqual(2, len(self.bridge.pending()))
        self.assertEqual(self.state, self.engine.snapshot())
        self.assertEqual("rejected", self.review("reject", second["request_id"])[1]["proposal"]["status"])
        self.assertEqual(200, self.review_all([first["request_id"]])[0])
        self.assertEqual(15, self.engine.snapshot()["tokens"][0]["hp"]["current"])

    def test_invalid_batch_never_queues_or_applies_partial_changes(self):
        invalid_edits = [
            update("scout", hp={"max": 5}),
            update("scout", portrait_asset_id="../../arbitrary.png"),
            update("scout", visibility={"conditions": "player"}),
            update("scout", footprint={"w": 20}),
            update("scout", footprint={"w": True}, ac=16),
            update("scout", hp={"current": 18.0}, ac=16),
            {"type": "put_asset", "asset_id": "forbidden", "asset": {"kind": "portrait", "filename": "anything.png"}},
            {"type": "remove_token", "token_id": "missing"},
        ]
        for invalid in invalid_edits:
            with self.subTest(operation=invalid):
                self.assertEqual(422, self.propose(self.edits(add("test-scout"), invalid))[0])
        self.assertEqual([], self.bridge.pending())
        self.assertEqual(self.state, EncounterEngine.open(self.path).snapshot())

    def test_portrait_replacement_keeps_existing_privacy_and_can_be_revealed(self):
        first = self.stage(png(b"\xa0\x10\x55"))[1]["portrait_asset_id"]
        second = self.stage(png(b"\x10\xa0\x55"))[1]["portrait_asset_id"]
        first_upload = self.edits(update("scout", portrait_asset_id=first, visibility={"token": "player"}))
        self.assertEqual(200, self.propose(first_upload)[0])
        self.assertEqual(200, self.review(request_id=first_upload["request_id"])[0])
        self.assertEqual(1, len(self.player()["assets"]))

        private = self.edits(update("scout", visibility={"portrait": "dm"}))
        self.assertEqual(200, self.propose(private)[0])
        self.assertEqual(200, self.review(request_id=private["request_id"])[0])

        replace = self.edits(update("scout", portrait_asset_id=second, portrait_crop={"x": .7, "y": .3, "zoom": 2}))
        code, proposal = self.propose(replace)
        self.assertEqual(200, code, proposal)
        self.assertEqual(first, proposal["changes"][0]["fields"]["portrait"]["before"]["id"])
        self.assertEqual(200, self.review(request_id=replace["request_id"])[0])
        self.assertEqual({}, self.player()["assets"])
        reveal = self.edits(update("scout", visibility={"portrait": "player"}))
        self.assertEqual(200, self.propose(reveal)[0])
        self.assertEqual(200, self.review(request_id=reveal["request_id"])[0])
        player = self.player()
        self.assertEqual({"x": .7, "y": .3, "zoom": 2}, player["tokens"][0]["portrait_crop"])
        self.assertEqual(1, len(player["assets"]))
