"""Integration tests for the distinct move proposal and DM approval listeners."""

import http.client
import json
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Thread
from unittest.mock import patch
from uuid import uuid4

from battleboard.editor import BridgeServer, EditorServer, demo_encounter
from battleboard.engine import EncounterEngine
from battleboard.move_bridge import BridgeError, MoveBridge, open_bridge_key, read_bridge_key


class MoveBridgeTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "encounter.json"
        self.engine = EncounterEngine.create(self.path, demo_encounter())
        self.bridge = MoveBridge(self.engine)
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

    def call(self, server, method, path, headers=None, payload=None):
        headers = dict(headers or {})
        raw = None
        if payload is not None:
            headers["Content-Type"] = "application/json"
            raw = json.dumps(payload).encode()
        connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=3)
        try:
            connection.request(method, path, raw, headers)
            response = connection.getresponse()
            return response.status, json.load(response)
        finally:
            connection.close()

    def propose(self, payload=None):
        return self.call(self.client, "POST", "/bridge/proposals", self.auth, self.move if payload is None else payload)

    def review(self, decision="approve"):
        return self.call(self.editor, "POST", "/api/bridge-review", self.dm, {
            "request_id": self.move["request_id"], "decision": decision,
        })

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
        for path in ("/api/state", "/api/art?id=secret", "/api/bridge-review", "/"):
            self.assertEqual(404, self.call(self.client, "GET", path, self.auth)[0])
        for path in ("/api/commands", "/api/bridge-review", "/bridge/apply"):
            self.assertEqual(404, self.call(self.client, "POST", path, self.auth, self.move)[0])
        self.assertEqual(403, self.call(self.editor, "GET", "/api/bridge-review", self.auth)[0])
        self.assertEqual(403, self.call(self.editor, "POST", "/api/bridge-review",
                                       {**self.auth, "Origin": self.editor.url}, self.move)[0])
        code, view = self.call(self.client, "GET", "/bridge/state", self.auth)
        self.assertEqual(200, code)
        self.assertEqual({"encounter_id", "revision", "arena", "tokens"}, view.keys())
        self.assertEqual({"id", "name", "x", "y", "absolute_z_ft", "footprint"}, view["tokens"][0].keys())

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
