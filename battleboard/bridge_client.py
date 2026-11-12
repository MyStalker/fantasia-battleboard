"""Read, propose, and check one Battleboard move over the loopback bridge."""

import argparse
import http.client
import json
from pathlib import Path
from uuid import UUID, uuid4

from .move_bridge import DEFAULT_BRIDGE_PORT, BridgeError, read_bridge_key


def request(port, key, method, route, payload=None):
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    headers = {"Authorization": f"Bearer {key}"}
    raw = None
    if payload is not None:
        headers["Content-Type"] = "application/json"
        raw = json.dumps(payload, allow_nan=False).encode()
    try:
        connection.request(method, route, raw, headers)
        response = connection.getresponse()
        data = json.load(response)
        if response.status != 200:
            raise BridgeError(response.status, data.get("error", "Move bridge request failed"))
        return data
    finally:
        connection.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=DEFAULT_BRIDGE_PORT)
    parser.add_argument("--key-file", type=Path, default=Path("local-data/move.bridge-key"))
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("read", help="Read the active encounter's token positions and revision")
    propose = commands.add_parser("propose", help="Queue one horizontal move for DM review")
    propose.add_argument("--encounter", required=True)
    propose.add_argument("--revision", type=int, required=True)
    propose.add_argument("--token", required=True)
    propose.add_argument("--x", type=float, required=True)
    propose.add_argument("--y", type=float, required=True)
    propose.add_argument("--request-id", default=None, help="Reuse this UUID when retrying the same proposal")
    status = commands.add_parser("status", help="Check a previously proposed move")
    status.add_argument("request_id", type=UUID)
    args = parser.parse_args()

    try:
        key = read_bridge_key(args.key_file)
        if args.action == "read":
            result = request(args.port, key, "GET", "/bridge/state")
        elif args.action == "status":
            result = request(args.port, key, "GET", f"/bridge/proposals/{args.request_id}")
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
