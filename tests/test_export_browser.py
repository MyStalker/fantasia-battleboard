"""Optional real-Chrome player export privacy regression (disposable encounter).

Set BATTLEBOARD_TEST_CHROME to the Chrome executable path to enable.
No external browser automation dependency; uses the production export renderer.
"""

import os
import struct
import tempfile
import unittest
from argparse import Namespace
from io import BytesIO
from pathlib import Path
from threading import Thread
from uuid import uuid4
from zipfile import ZipFile

from battleboard.bridge_client import render_board
from battleboard.editor import EditorServer, demo_encounter
from battleboard.engine import EncounterEngine
from battleboard.images import PNG_SIGNATURE
from battleboard.png_backup import read_backup
from battleboard.schema import ValidationError


@unittest.skipUnless(os.environ.get("BATTLEBOARD_TEST_CHROME"), "Real Chrome path not supplied")
class BrowserExportPrivacyTests(unittest.TestCase):
    def safe_png(self, raw):
        self.assertTrue(raw.startswith(PNG_SIGNATURE))
        offset, chunks = len(PNG_SIGNATURE), []
        while offset + 12 <= len(raw):
            length, kind = struct.unpack_from(">I4s", raw, offset)
            chunks.append(kind)
            offset += length + 12
        self.assertEqual(len(raw), offset)
        self.assertEqual(b"IEND", chunks[-1])
        self.assertTrue({b"IHDR", b"IDAT", b"IEND"} <= set(chunks))
        self.assertFalse(set(chunks) & {b"iTXt", b"tEXt", b"zTXt", b"eXIf"})
        self.assertNotIn(b"PRIVATE_TEST_SENTINEL", raw)
        with self.assertRaises(ValidationError):
            read_backup(raw)

    def test_browser_player_pngs_and_recaps_are_not_recoverable(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "synthetic.json"
            state = demo_encounter()
            state["tokens"][0]["visibility"] = {"token": "player", "name": "player", "hp": "player",
                                                  "altitude": "player"}
            state["tokens"][1]["name"] = "PRIVATE_TEST_SENTINEL"
            engine = EncounterEngine.create(path, state)
            for round_number, actor in ((1, "scout"), (1, "sentinel"), (2, "scout")):
                state = engine.snapshot()
                engine.submit({"request_id": str(uuid4()), "encounter_id": state["encounter_id"],
                               "expected_revision": state["revision"], "operations": [
                                   {"type": "set_combat", "dm_confirmed": True,
                                    "combat": {"round": round_number, "turn_token_id": actor}},
                               ]})
            before = engine.snapshot()
            server = EditorServer(0, engine, path)
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                args = Namespace(port=server.server_port + 1, editor_port=server.server_port,
                                 chrome=Path(os.environ["BATTLEBOARD_TEST_CHROME"]))
                identity = (before["encounter_id"], before["revision"])
                for view in (None, "overhead", "side"):
                    with self.subTest(view=view):
                        _, png = render_board(args, *identity, player_view=view)
                        self.safe_png(png)
                for cadence in ("turn", "round"):
                    _, raw = render_board(args, *identity,
                                          recap={"scope": "combat", "cadence": cadence, "view": "side"})
                    with ZipFile(BytesIO(raw)) as archive:
                        self.assertTrue(archive.namelist())
                        for name in archive.namelist():
                            self.safe_png(archive.read(name))
                self.assertEqual(before, engine.snapshot())
            finally:
                server.shutdown()
                thread.join()
                server.server_close()
