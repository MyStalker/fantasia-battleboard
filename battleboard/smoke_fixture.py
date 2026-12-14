"""Create a new disposable three-token Mystaria board for release smoke tests.

No private campaign sheets, live save edits, GitHub accesses or invented
combat statistics. Ordinary Health is explicitly synthetic test data.
"""
import argparse
import json
from pathlib import Path
from uuid import uuid4

from . import schema
from .engine import EncounterEngine
from .rulesets.resources import blank_resources
from .storage import SaveError, SaveConflict


def create_fixture(path):
    path = Path(path).resolve()
    if path.exists() or path.with_name(path.name + ".bak").exists():
        raise SaveConflict("Choose a new synthetic save filename; existing data is never overwritten")
    state = schema.new_encounter(12, 8, ruleset="mystaria")
    path.parent.mkdir(parents=True, exist_ok=True)
    engine = EncounterEngine.create(path, state)
    ops = []
    for ident, name, x, score, pc in (
            ("smoke-npc-1", "SYNTHETIC Guard One", 2.5, 20, False),
            ("smoke-npc-2", "SYNTHETIC Guard Two", 3.5, 15, False),
            ("smoke-player", "SYNTHETIC Player Boundary", 4.5, 10, True)):
        ops.append({"type": "add_token", "token": {
            "id": ident, "name": name, "x": x, "y": 2.5, "absolute_z_ft": 0,
            "footprint": {"w": 1, "h": 1}, "initiative": score,
            "player_character": pc, "visibility": {"token": "player", "hp": "player"}}})
    resources = blank_resources()
    resources["qualifying_hero"] = False
    ops.extend([{"type": "set_mystaria_resources", "token_id": "smoke-player",
                 "resources": resources, "hp": {"current": 150, "max": 310},
                 "reason": "Synthetic smoke-test fixture only", "dm_confirmed": True},
                {"type": "advance_mystaria_turn", "token_id": None,
                 "player_decision_complete": False, "reason": "Start synthetic test", "dm_confirmed": True}])
    # One normal durable revision with complete journal coverage from zero.
    updated = engine.submit({"encounter_id": state["encounter_id"], "expected_revision": state["revision"],
                             "request_id": str(uuid4()), "operations": ops})
    return {"synthetic_only": True, "file": str(path), "encounter_id": updated["encounter_id"],
            "revision": updated["revision"], "active_token_id": updated["combat"]["turn_token_id"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--file", type=Path, required=True, help="New disposable encounter JSON path")
    args = parser.parse_args()
    try:
        print(json.dumps(create_fixture(args.file)))
    except (OSError, ValueError, SaveError) as error:
        parser.exit(1, f"Battleboard smoke fixture: {error}\n")


if __name__ == "__main__":
    main()
