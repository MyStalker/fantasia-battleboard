"""Read, apply, and check Battleboard token edits over the loopback bridge."""

import argparse
import http.client
import json
import os
import shutil
import subprocess
import sys
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import UUID, uuid4

from .images import MAX_BYTES, MAX_DIMENSION, validate_png
from .move_bridge import DEFAULT_BRIDGE_PORT, BridgeError, read_bridge_key
from .schema import ValidationError
from .storage import SaveError, reject_constant, replace_file, unique_object


def request(port, key, method, route, payload=None, *, png=None):
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    headers = {"Authorization": f"Bearer {key}"}
    raw = None
    if png is not None:
        headers["Content-Type"] = "image/png"
        raw = png
    elif payload is not None:
        headers["Content-Type"] = "application/json"
        raw = json.dumps(payload, allow_nan=False).encode()
    try:
        connection.request(method, route, raw, headers)
        response = connection.getresponse()
        data = json.load(response)
        if response.status != 200:
            raise BridgeError(response.status, data.get("error", "Battleboard bridge request failed"))
        return data
    finally:
        connection.close()


def read_portrait(path):
    with path.open("rb") as handle:
        raw = handle.read(32 * 1024 * 1024 + 1)
    if len(raw) > 32 * 1024 * 1024:
        raise ValueError("Choose an image up to 32 MB")
    try:
        validate_png(raw)
    except ValidationError:
        pass
    else:
        return raw

    try:
        from PIL import Image, ImageOps
    except ImportError as error:
        raise ValueError("Use an RGB or RGBA PNG up to 2048×2048, or install Pillow to convert other images") from error
    try:
        with Image.open(BytesIO(raw), formats=("PNG", "JPEG", "WEBP", "GIF")) as image:
            if image.width * image.height > 32_000_000:
                raise ValueError("Choose an image up to 32 megapixels")
            portrait = ImageOps.exif_transpose(image)
            portrait.thumbnail((MAX_DIMENSION, MAX_DIMENSION))
            output = BytesIO()
            portrait.convert("RGBA").save(output, format="PNG")
    except Image.DecompressionBombError as error:
        raise ValueError("Choose an image up to 32 megapixels") from error
    if output.tell() > MAX_BYTES:
        raise ValueError("Converted PNG exceeds the 12 MB upload limit")
    return output.getvalue()


def export_player_png(args, key, *, recap=None, encounter=None):
    board = request(args.port, key, "GET", "/bridge/state")
    if encounter is not None and board["encounter_id"] != encounter:
        raise ValidationError("The bridge is not serving the encounter enabled for remote access.")
    output = args.output.resolve()
    suffix = ".zip" if recap else ".png"
    if output.suffix.lower() != suffix:
        raise ValueError(f"Choose a {suffix} output path")
    rendered, raw = render_board(args, board["encounter_id"], board["revision"], recap=recap)
    replace_file(output, raw)
    return {"file": str(output), "encounter_id": board["encounter_id"], "revision": board["revision"],
            **rendered, "bytes": len(raw)}


def render_board(args, encounter_id, revision, *, recap=None, hypothetical=None, player_view=None):
    node = shutil.which("node")
    if node is None:
        raise ValueError("Player PNG export needs Node.js 22.4 or newer")
    chrome = args.chrome or shutil.which("chrome") or shutil.which("google-chrome")
    if chrome is None and os.name == "nt":
        drive = Path(os.environ.get("SYSTEMDRIVE", "C:") + "/")
        roots = (os.environ.get("PROGRAMFILES") or drive / "Program Files",
                 os.environ.get("PROGRAMFILES(X86)") or drive / "Program Files (x86)",
                 os.environ.get("LOCALAPPDATA"))
        for root in filter(None, roots):
            candidate = Path(root) / "Google" / "Chrome" / "Application" / "chrome.exe"
            if candidate.is_file():
                chrome = candidate
                break
    if chrome is None:
        raise ValueError("Install Chrome or provide its executable path with --chrome")
    editor_port = args.editor_port if args.editor_port is not None else args.port - 1
    if not 1 <= editor_port <= 65535:
        raise ValueError("Choose a valid editor port")
    helper = Path(__file__).with_name("export_player_png.cjs")
    with TemporaryDirectory(prefix="battleboard-export-") as directory:
        try:
            run = subprocess.run(
                [node, str(helper), str(chrome), directory, str(editor_port),
                 encounter_id, str(revision), json.dumps(recap) if recap else "",
                 json.dumps(hypothetical) if hypothetical else "", player_view or ""],
                capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=100 if recap else 25,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except subprocess.TimeoutExpired as error:
            raise ValidationError("Timed out exporting the player recap" if recap
                                  else "Timed out exporting the player PNG") from error
        if run.returncode:
            message = run.stderr.strip().splitlines()
            raise ValidationError(message[0] if message else "Chrome could not finish the export")
        rendered = json.loads(run.stdout)
        filename = "hypothetical.jpg" if hypothetical else "player-recap.zip" if recap else "player.png"
        return rendered, (Path(directory) / filename).read_bytes()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=DEFAULT_BRIDGE_PORT)
    parser.add_argument("--key-file", type=Path, default=Path("local-data/move.bridge-key"))
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("read", help="Read the active encounter's token details and revision")
    move = commands.add_parser("move", help="Apply one horizontal move")
    move.add_argument("--encounter", required=True)
    move.add_argument("--revision", type=int, required=True)
    move.add_argument("--token", required=True)
    move.add_argument("--x", type=float, required=True)
    move.add_argument("--y", type=float, required=True)
    move.add_argument("--request-id", default=None, help="Reuse this UUID when retrying the same edit")
    edits = commands.add_parser("apply-edits", help="Apply a JSON batch of token edits")
    edits.add_argument("--file", type=Path, help="JSON edit file. Reads stdin when omitted.")
    stage = commands.add_parser("stage-portrait", help="Stage a local portrait and return its asset ID")
    stage.add_argument("file", type=Path)
    status = commands.add_parser("status", help="Check the receipt of an applied edit")
    status.add_argument("request_id", type=UUID)
    export = commands.add_parser("export-player-png", help="Save the current player preview as a PNG")
    export.add_argument("output", type=Path, help="PNG output path")
    export.add_argument("--editor-port", type=int, help="Editor HTTP port, defaults to the bridge port minus one")
    export.add_argument("--chrome", type=Path, help="Path to the Chrome executable")
    recap = commands.add_parser("export-player-recap", help="Save a ZIP of player-facing combat PNGs")
    recap.add_argument("output", type=Path, help="ZIP output path")
    recap.add_argument("--editor-port", type=int, help="Editor HTTP port, defaults to the bridge port minus one")
    recap.add_argument("--chrome", type=Path, help="Path to the Chrome executable")
    recap.add_argument("--cadence", choices=("turn", "round"), default="turn")
    recap.add_argument("--round", type=int, help="Export this recap round only. Defaults to the whole combat.")
    recap.add_argument("--view", choices=("overhead", "side"), default="overhead")
    for action in ("list", "save", "load"):
        command = commands.add_parser(f"presets-{action}", help=f"{action.title()} a preset folder entry")
        command.add_argument("arguments", help="JSON arguments for the preset operation")
    hypothetical = commands.add_parser("hypothetical", help="Show or clear a temporary burst")
    hypothetical.add_argument("arguments", help="JSON burst parameters or a clear request")
    args = parser.parse_args()

    try:
        key = read_bridge_key(args.key_file)
        if args.action == "read":
            result = request(args.port, key, "GET", "/bridge/state")
        elif args.action == "status":
            result = request(args.port, key, "GET", f"/bridge/edits/{args.request_id}")
        elif args.action == "stage-portrait":
            result = request(args.port, key, "POST", "/bridge/portraits", png=read_portrait(args.file))
        elif args.action == "export-player-png":
            result = export_player_png(args, key)
        elif args.action == "export-player-recap":
            result = export_player_png(args, key, recap={
                "scope": "combat" if args.round is None else args.round, "cadence": args.cadence, "view": args.view,
            })
        elif args.action.startswith("presets-") or args.action == "hypothetical":
            board = request(args.port, key, "GET", "/bridge/state")
            arguments = json.loads(args.arguments, object_pairs_hook=unique_object, parse_constant=reject_constant)
            if not isinstance(arguments, dict):
                raise ValueError("Expected a JSON object")
            if args.action == "presets-load" and arguments.get("kind") == "token":
                arguments.setdefault("expected_revision", board["revision"])
            route = args.action.replace("presets-", "presets/")
            result = request(args.port, key, "POST", f"/bridge/{route}",
                             {"encounter_id": board["encounter_id"], "arguments": arguments})
        elif args.action == "apply-edits":
            raw = args.file.read_bytes() if args.file else sys.stdin.buffer.read()
            payload = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique_object,
                                 parse_constant=reject_constant)
            if not isinstance(payload, dict):
                raise ValueError("Expected a bridge edit object")
            payload.setdefault("request_id", str(uuid4()))
            result = request(args.port, key, "POST", "/bridge/edits", payload)
        else:
            result = request(args.port, key, "POST", "/bridge/edits", {
                "request_id": args.request_id or str(uuid4()),
                "encounter_id": args.encounter,
                "expected_revision": args.revision,
                "token_id": args.token,
                "position": {"x": args.x, "y": args.y},
            })
    except (ValueError, OSError, http.client.HTTPException, SaveError) as error:
        parser.exit(1, f"Battleboard bridge: {error}\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
