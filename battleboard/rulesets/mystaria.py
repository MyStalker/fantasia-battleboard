"""Mystaria additive HP/d20 ruleset identity, currently manual-board only.

Working canon revision bd5f666a7c9f2ded604dd5310fb0b9a823e50d46.
No Pathfinder tactics or combat arithmetic is authorized in this adapter.
"""

ID = "mystaria"
VERSION = "hpd20-2026-12-12-c8"
LABEL = "Mystaria"
CAPABILITIES = frozenset({"manual_geometry", "terrain_properties", "water_depth", "movement_ledger", "combatant_resources", "action_ledger", "direct_physical_attack", "typed_direct_attack", "pressure_checks", "control_maneuvers", "status_buildup", "named_status_effects", "tactical_targeting", "prepared_defenses", "npc_sequences", "reviewed_character_import", "mechanical_journal", "battlefield_zones", "terrain_paint", "fall_and_recovery", "environmental_impacts", "environmental_media", "advanced_status_effects", "status_exceptions"})


def movement_record(before, token, state):
    # The shared move operation is a positional correction, not paid movement.
    # Paid movement is a separate explicit, revisioned ledger operation.
    return None


def _unavailable():
    from ..schema import ValidationError
    raise ValidationError("Mystaria automated combat geometry is not implemented; use DM adjudication")


def measure_range(source, target, state):
    from ..geometry import measure_body_geometry
    return measure_body_geometry(source, target, state["arena"])


def burst_preview(state, arguments):
    return _unavailable()


def attack(args, draw):
    return _unavailable()
