"""PF1e adapter retaining the existing legacy calculation implementation."""

ID = "pf1e"
VERSION = "legacy-1"
LABEL = "Pathfinder 1e"
CAPABILITIES = frozenset({"pf1e_movement", "pf1e_range", "pf1e_attack", "pf1e_turn", "pf1e_effects"})


def movement_record(before, token, state):
    from ..tactics import movement_record as legacy
    return legacy(before, token, state)


def measure_range(source, target, state):
    from ..range import measure_range as legacy
    return legacy(source, target, state["arena"])


def burst_preview(state, arguments):
    from ..hypothetical import pf1e_burst_preview
    return pf1e_burst_preview(state, arguments)


def attack(args, draw):
    from ..dice import resolve_attack
    return resolve_attack(args, draw)
