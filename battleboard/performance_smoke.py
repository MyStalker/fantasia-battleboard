"""Reproducible, disposable Mystaria save/turn workload (no live data or fixed timing assertions)."""
import argparse
import json
from pathlib import Path
from statistics import median
import tempfile
from time import perf_counter

from . import schema
from .engine import EncounterEngine, RevisionConflict
from .storage import SaveConflict
from .rulesets.resources import blank_resources


def run(path, *, tokens=32, terrain=64, turns=40, attacks=False):
    """Exercise a durable synthetic encounter, including reload, undo/redo and recovery."""
    if not 4 <= tokens <= 256 or not 0 <= terrain <= 512 or not 4 <= turns <= 200:
        raise ValueError("Choose 4–256 tokens, 0–512 tiles and 4–200 turns")
    path = Path(path)
    if path.exists() or path.with_name(path.name + ".bak").exists():
        raise SaveConflict("Use a new disposable save")
    state = schema.new_encounter(32, 32, ruleset="mystaria")
    for i in range(tokens):
        token = {"id": f"synthetic-{i}", "name": f"Synthetic token {i}",
                 "x": i % 16 + .5, "y": i // 16 + .5,
                 "absolute_z_ft": 0, "footprint": {"w": 1, "h": 1},
                 "player_character": i == 3, "hp": {"current": 100, "max": 100},
                 "visibility": {"token": "player", "hp": "player"}}
        if i < 4:
            token["initiative"] = 20 - i
        else:
            token["out_of_combat"] = True
        if attacks and i == 3:
            token["hp"] = {"current": 100_000, "max": 100_000}
            token["mystaria_resources"] = {**blank_resources(), "qualifying_hero": False}
        state["tokens"].append(token)
    for i in range(terrain):
        state["terrain"].append({"id": f"tile-{i}", "x": i % 32, "y": 16 + i // 32,
                                 "width": 1, "height": 1, "elevation_ft": 0,
                                 "terrain_properties": {"category": "stone"}})
    engine = EncounterEngine.create(path, state)

    def command(index, actor, revision):
        operations = []
        if attacks and actor is not None and actor != "synthetic-3":
            operations.extend([
                {"type": "propose_mystaria_action", "token_id": actor, "dm_confirmed": True,
                 "action": {"id": "strike", "kind": "quick_attack", "cost": 1,
                            "description": "Synthetic approved test attack", "trigger": None,
                            "full_channel_limit": None, "minimum_one_mp": False}},
                {"type": "transition_mystaria_action", "token_id": actor, "action_id": "strike",
                 "status": "committed", "reason": "Synthetic approved commitment", "dm_confirmed": True},
                {"type": "resolve_mystaria_direct_attack", "token_id": actor,
                 "target_token_id": "synthetic-3", "action_id": "strike",
                 "inputs": {"d20": 15, "confirmation_d20": None, "attack_bonus": 4,
                            "agility": 7, "raw_damage": 40, "armor": 25, "armor_penetration": 10},
                 "damage_mode": "automatic", "reason": "Synthetic rolled attack only", "dm_confirmed": True}])
        operations.append({"type": "advance_mystaria_turn", "token_id": actor,
                           "player_decision_complete": actor == "synthetic-3",
                           "reason": "Synthetic performance test only", "dm_confirmed": True})
        return {"encounter_id": state["encounter_id"], "request_id": f"synthetic-turn-{index}",
                "expected_revision": revision, "operations": operations}

    def timed(fn):
        start = perf_counter()
        result = fn()
        return result, (perf_counter() - start) * 1000

    current = engine.submit(command(0, None, 0))
    commits, previews = [], []
    first_bytes = path.stat().st_size
    for i in range(1, turns + 1):
        batch = command(i, current["combat"]["turn_token_id"], current["revision"])
        proposed, elapsed = timed(lambda: engine.submit({**batch, "preview_only": True}))
        previews.append(elapsed)
        current, elapsed = timed(lambda: engine.submit(batch))
        commits.append(elapsed)
        assert proposed == current, "Preview/commit mismatch"
    final_bytes = path.stat().st_size
    if attacks:
        expected_hits = turns - turns // 4
        assert current["tokens"][3]["hp"]["current"] == 100_000 - 25 * expected_hits
        assert len(current["mystaria_attack_log"]) == min(expected_hits, 128)
    reopened, reopen_ms = timed(lambda: EncounterEngine.open(path))
    assert reopened.snapshot() == current
    receipt, receipt_ms = timed(lambda: reopened.request_receipt("synthetic-turn-0"))
    assert receipt == {"request_id": "synthetic-turn-0", "revision": 1}
    journal, journal_ms = timed(lambda: reopened.journal_page(
        state["encounter_id"], current["revision"], current["revision"] - 4, 4))
    assert journal["complete"] and len(journal["events"]) == 4
    try:
        reopened.submit(command(turns + 1, current["combat"]["turn_token_id"], current["revision"] - 1))
    except RevisionConflict:
        pass
    else:
        raise AssertionError("Stale revision was accepted")
    undone, undo_ms = timed(lambda: reopened.undo(expected_revision=current["revision"]))
    redone, redo_ms = timed(lambda: reopened.redo(expected_revision=undone["revision"]))
    assert {**current, "revision": redone["revision"]} == redone
    # Deliberately damage only this newly created disposable primary.
    path.write_text("synthetic damaged primary", encoding="utf-8")
    recovered, recover_ms = timed(lambda: EncounterEngine.recover(path))
    assert recovered.snapshot()["revision"] == redone["revision"] + 1
    assert {**undone, "revision": recovered.snapshot()["revision"]} == recovered.snapshot()
    assert EncounterEngine.open(path).snapshot() == recovered.snapshot()
    gap = recovered.journal_page(state["encounter_id"], recovered.snapshot()["revision"], undone["revision"])
    assert not gap["complete"] and gap["events"][-1]["type"] == "recover"
    return {"tokens": tokens, "terrain": terrain, "turns": turns, "attacks": attacks, "initial_bytes": first_bytes,
            "final_bytes": final_bytes, "median_commit_ms": round(median(commits), 1),
            "last_5_commit_ms": round(median(commits[-5:]), 1),
            "median_preview_ms": round(median(previews), 1),
            "last_5_preview_ms": round(median(previews[-5:]), 1),
            "reopen_ms": round(reopen_ms, 1), "journal_page_ms": round(journal_ms, 1),
            "receipt_lookup_ms": round(receipt_ms, 3),
            "undo_ms": round(undo_ms, 1), "redo_ms": round(redo_ms, 1),
            "recover_ms": round(recover_ms, 1), "verified": True}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tokens", type=int, default=32)
    parser.add_argument("--terrain", type=int, default=64)
    parser.add_argument("--turns", type=int, default=40)
    parser.add_argument("--attacks", action="store_true", help="Include deterministic NPC attacks and Health damage")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="battleboard-performance-") as root:
        print(json.dumps(run(Path(root) / "synthetic.json", **vars(args)), indent=2))


if __name__ == "__main__":
    main()
