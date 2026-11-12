"""Read, propose, and check Battleboard token edits over the loopback bridge."""

import argparse
import http.client
import json
import sys
from io import BytesIO
from pathlib import Path
from uuid import UUID, uuid4

from .images import MAX_BYTES, MAX_DIMENSION, validate_png
from .move_bridge import DEFAULT_BRIDGE_PORT, BridgeError, read_bridge_key
from .schema import ValidationError
from .storage import reject_constant, unique_object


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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=DEFAULT_BRIDGE_PORT)
    parser.add_argument("--key-file", type=Path, default=Path("local-data/move.bridge-key"))
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("read", help="Read the active encounter's token details and revision")
    propose = commands.add_parser("propose", help="Queue one horizontal move for DM review")
    propose.add_argument("--encounter", required=True)
    propose.add_argument("--revision", type=int, required=True)
    propose.add_argument("--token", required=True)
    propose.add_argument("--x", type=float, required=True)
    propose.add_argument("--y", type=float, required=True)
    propose.add_argument("--request-id", default=None, help="Reuse this UUID when retrying the same proposal")
    edits = commands.add_parser("propose-edits", help="Queue a JSON batch of token edits for DM review")
    edits.add_argument("--file", type=Path, help="JSON proposal file. Reads stdin when omitted.")
    stage = commands.add_parser("stage-portrait", help="Stage a local portrait and return its asset ID")
    stage.add_argument("file", type=Path)
    status = commands.add_parser("status", help="Check a previously queued proposal")
    status.add_argument("request_id", type=UUID)
    args = parser.parse_args()

    try:
        key = read_bridge_key(args.key_file)
        if args.action == "read":
            result = request(args.port, key, "GET", "/bridge/state")
        elif args.action == "status":
            result = request(args.port, key, "GET", f"/bridge/proposals/{args.request_id}")
        elif args.action == "stage-portrait":
            result = request(args.port, key, "POST", "/bridge/portraits", png=read_portrait(args.file))
        elif args.action == "propose-edits":
            raw = args.file.read_bytes() if args.file else sys.stdin.buffer.read()
            payload = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique_object,
                                 parse_constant=reject_constant)
            if not isinstance(payload, dict):
                raise ValueError("Expected a proposal object")
            payload.setdefault("request_id", str(uuid4()))
            result = request(args.port, key, "POST", "/bridge/proposals", payload)
        else:
            result = request(args.port, key, "POST", "/bridge/proposals", {
                "request_id": args.request_id or str(uuid4()),
                "encounter_id": args.encounter,
                "expected_revision": args.revision,
                "token_id": args.token,
                "position": {"x": args.x, "y": args.y},
            })
    except (ValueError, OSError, http.client.HTTPException) as error:
        parser.exit(1, f"Battleboard bridge: {error}\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
