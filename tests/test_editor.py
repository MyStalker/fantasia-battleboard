"""Exercise the manual editor's HTTP endpoints with a real local save."""

import http.client
import json
import struct
import tempfile
import unittest
import zlib
from pathlib import Path
from threading import Thread
from uuid import uuid4

from battleboard.editor import EditorServer, demo_encounter
from battleboard.engine import EncounterEngine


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

    def test_serves_local_editor_and_blocks_unlisted_paths(self):
        status, html, headers = self.request("GET", "/")
        self.assertEqual(200, status)
        self.assertIn(b"Fantasia Battleboard", html)
        self.assertIn("connect-src 'self'", headers["Content-Security-Policy"])
        self.assertEqual(200, self.request("GET", "/editor.js")[0])
        self.assertEqual(404, self.request("GET", "/../encounter.json")[0])

    def test_rejects_foreign_host_origin_and_missing_session_key(self):
        self.assertEqual(403, self.request("GET", "/api/state", headers={"Host": "outside.example"})[0])
        status, _ = self.json_request("POST", "/api/commands", {}, {**self.headers, "Origin": "http://outside.example"})
        self.assertEqual(403, status)
        status, _ = self.json_request("POST", "/api/commands", {}, {"Origin": self.server.url})
        self.assertEqual(403, status)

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
