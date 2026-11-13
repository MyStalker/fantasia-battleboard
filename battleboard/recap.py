"""Save turn boundaries and select snapshots for player-safe combat recaps."""

from .initiative import initiative_order
from .schema import ValidationError


def turn_key(state):
    combat = state["combat"]
    return combat["round"], combat["turn_token_id"]


def player_id(state):
    return next((token["id"] for token in state["tokens"] if token.get("player_character")), None)


def advances_turn(before, after):
    old_round, old_turn = turn_key(before)
    new_round, new_turn = turn_key(after)
    if old_round is None or old_turn is None:
        return False
    if new_round is None or new_round > old_round:
        return True
    if new_round != old_round:
        return False
    order = [token["id"] for token in initiative_order(before)]
    return new_turn in order and (old_turn not in order or order.index(new_turn) > order.index(old_turn))


def boundary(before, after, revision):
    old_round, old_turn = turn_key(before)
    new_round, new_turn = turn_key(after)
    if (old_round, old_turn) == (new_round, new_turn):
        return None
    if old_round is None and new_round is not None:
        return {"revision": revision, "start": True}
    if old_round is None or old_turn is None:
        return None

    anchor = player_id(before)
    order = [token["id"] for token in initiative_order(before)]
    # Stepping back moves the initiative pointer without closing the round.
    closes_round = advances_turn(before, after) and (
        new_round is None or (new_turn == anchor if anchor in order else new_round != old_round))
    return {"revision": revision, "state": before, "closes_round": closes_round}


def combat_frames(state, records):
    """Group recorded turns from the latest combat, with a live frame if applicable."""
    start = next((index for index in range(len(records) - 1, -1, -1)
                  if records[index].get("start")), None)
    frames = records[(start + 1 if start is not None else 0):]
    active_round, active_turn = turn_key(state)
    if active_round is not None and active_turn is not None:
        frames.append({"state": state, "closes_round": False, "live": True})
    rounds = []
    group = []
    for frame in frames:
        group.append(frame)
        if frame["closes_round"]:
            rounds.append(group)
            group = []
    if group:
        rounds.append(group)
    return rounds, start is not None


def recap_plan(rounds, cadence, scope):
    if cadence not in ("turn", "round"):
        raise ValidationError("Choose a turn or round recap")
    if scope == "combat":
        selected = enumerate(rounds, 1)
    elif type(scope) is int and 1 <= scope <= len(rounds):
        selected = [(scope, rounds[scope - 1])]
    else:
        raise ValidationError("Choose a saved round or the entire combat")

    plan = []
    for number, frames in selected:
        if cadence == "round":
            plan.append((f"round-{number:04d}", frames))
        else:
            for index, frame in enumerate(frames, 1):
                suffix = "-in-progress" if frame.get("live") else ""
                plan.append((f"round-{number:04d}-turn-{index:04d}{suffix}", [frame]))
    return plan


def recap_state(frames, cadence):
    state = frames[-1]["state"]
    if cadence == "turn":
        return state
    totals = {}
    for frame in frames:
        for token_id, change in frame["state"].get("turn_hp", {}).items():
            total = totals.setdefault(token_id, {"lost": 0, "gained": 0})
            for key in total:
                total[key] += change[key]
    return {**state, "completed_cycle_hp": totals}
