"""Allowlisted state changes used by the encounter engine."""

from copy import deepcopy

from . import schema
from .schema import ValidationError


MAX_OPERATIONS = 100
GAME_FIELDS = {"hp", "ac", "reach_ft", "conditions", "initiative", "out_of_combat", "mystaria_stats", "mystaria_resources"}


def validate_envelope(command):
    schema.fields(command, "command", {"request_id", "encounter_id", "expected_revision", "operations"},
                  {"preview_only"})
    schema.identifier(command["request_id"], "command.request_id")
    schema.encounter_id(command["encounter_id"], "command.encounter_id")
    schema.revision(command["expected_revision"], "command.expected_revision")
    schema.items(command["operations"], "command.operations", MAX_OPERATIONS)
    if not command["operations"]:
        raise ValidationError("command.operations: expected at least one operation")
    if type(command.get("preview_only", False)) is not bool:
        raise ValidationError("command.preview_only: expected a boolean")


def find_record(records, record_id):
    return next((item for item in records if item["id"] == record_id), None)


def require_record(records, record_id, kind, path):
    schema.identifier(record_id, path)
    item = find_record(records, record_id)
    if item is None:
        raise ValidationError(f"{path}: unknown {kind} {record_id!r}")
    return item


def confirmation(operation, path, *, required):
    confirmed = operation.get("dm_confirmed", False)
    if type(confirmed) is not bool or (required and not confirmed):
        raise ValidationError(f"{path}.dm_confirmed: game-state changes require explicit DM confirmation")


def nonempty_changes(changes, path, allowed):
    schema.fields(changes, path, set(), allowed)
    if not changes:
        raise ValidationError(f"{path}: expected at least one field")


def reset_replaced_art_visibility(record, changes, asset_field, visibility_field):
    if asset_field in changes and changes[asset_field] != record.get(asset_field):
        if "visibility" not in changes and visibility_field in record.get("visibility", {}):
            record["visibility"].pop(visibility_field)


def start_trail_hp(state):
    # Older saves have only the per-turn totals. Seed the live window once.
    state.setdefault("trail_hp", deepcopy(state.get("turn_hp", {})))
    state.setdefault("dm_trail_hp", deepcopy(state.get("dm_turn_hp", state["trail_hp"])))


def clear_trails(state):
    state.pop("movement", None)
    for field in schema.TRAIL_HP_FIELDS:
        state[field] = {}


def apply_operation(state, operation, path, *, _resource_update=False, preview=False, before_boundary=None):
    if not isinstance(operation, dict):
        raise ValidationError(f"{path}: expected an object")
    kind = operation.get("type")
    from . import character_import
    from .rulesets import actions, direct_attack, maneuvers, movement, named_status, resources, statuses, zones, terrain_paint, recovery, burial, environment, medium, advanced_status, toxicity, hex_status, psychic_status
    if kind == toxicity.OP:
        toxicity.apply(state,operation,path,preview=preview)
        return kind
    if kind == hex_status.OP:
        hex_status.apply(state,operation,path)
        return kind
    if kind == psychic_status.OP:
        psychic_status.apply(state,operation,path)
        return kind
    if kind == advanced_status.OP:
        advanced_status.apply(state,operation,path)
        return kind
    if kind == medium.OP:
        medium.apply(state,operation,path)
        return kind
    if kind == environment.OP:
        environment.apply(state,operation,path,preview=preview)
        return kind
    if isinstance(kind, str) and kind in burial.OP_TYPES:
        burial.apply(state,operation,path)
        return kind
    if isinstance(kind, str) and kind in recovery.OP_TYPES:
        recovery.apply(state, operation, path, preview=preview)
        return kind
    if kind == terrain_paint.OP:
        terrain_paint.apply(state,operation,path)
        return kind
    if isinstance(kind, str) and kind in zones.OP_TYPES:
        zones.apply(state, operation, path)
        return kind
    if kind == character_import.OP:
        character_import.apply(state, operation, path)
        return kind
    if kind == character_import.RECONCILE:
        character_import.reconcile(state, operation, path)
        return kind
    if kind == named_status.OP:
        named_status.apply(state, operation, path)
        return kind
    if isinstance(kind, str) and kind in statuses.OP_TYPES:
        statuses.apply(state, operation, path)
        return kind
    if kind == maneuvers.OP:
        maneuvers.apply(state, operation, path, preview=preview)
        return kind
    if kind == direct_attack.OP:
        direct_attack.apply(state, operation, path, preview=preview)
        return kind
    if isinstance(kind, str) and kind in actions.OP_TYPES:
        actions.apply(state, operation, path, preview=preview, before_boundary=before_boundary)
        return kind
    if isinstance(kind, str) and kind in resources.OP_TYPES:
        resources.apply(state, operation, path)
        return kind
    if isinstance(kind, str) and kind in movement.OP_TYPES:
        movement.apply(state, operation, path)
        return kind
    rule = schema.ruleset_for(state)
    if kind in ("put_effect", "remove_effect"):
        schema.require_capability(state, "pf1e_effects")
    if kind == "adjust_hp":
        schema.require_capability(state, "pf1e_attack")
    arena = state["arena"]
    tokens = state["tokens"]
    terrain = state["terrain"]
    assets = state["assets"]

    match kind:
        case "clear_movement":
            schema.fields(operation, path, {"type"})
            clear_trails(state)
        case "move_token":
            schema.fields(operation, path, {"type", "token_id", "position"})
            token = require_record(tokens, operation["token_id"], "token", f"{path}.token_id")
            position = operation["position"]
            before = token.copy()
            schema.fields(position, f"{path}.position", {"x", "y", "z_ft"}, {"support", "footprint"})
            token.update(x=position["x"], y=position["y"], absolute_z_ft=position["z_ft"])
            if "support" in position:
                token["support"] = position["support"]
            if "footprint" in position:
                token["footprint"] = position["footprint"]
            schema.validate_token(token, f"{path}.position", arena, None)
            movement = rule.movement_record(before, token, state)
            if movement:
                state["movement"] = (state.get("movement", []) + [movement])[-64:]
        case "add_token":
            schema.fields(operation, path, {"type", "token"})
            token = operation["token"]
            schema.validate_token(token, f"{path}.token", arena, None)
            schema.validate_ruleset_token(token, f"{path}.token", rule)
            if find_record(tokens, token["id"]) is not None:
                raise ValidationError(f"{path}.token.id: duplicate token ID")
            tokens.append(token)
        case "remove_token":
            schema.fields(operation, path, {"type", "token_id"})
            if rule.ID == "mystaria" and state["combat"]["turn_token_id"] == operation["token_id"]:
                if actions.enabled(state):
                    raise ValidationError("Advance or end the active tracked turn before removing its combatant")
                actions.close_current(state)
            tokens.remove(require_record(tokens, operation["token_id"], "token", f"{path}.token_id"))
            order = state["combat"].get("order", [])
            if operation["token_id"] in order:
                order.remove(operation["token_id"])
            if "movement" in state:
                state["movement"] = [move for move in state["movement"] if move["token_id"] != operation["token_id"]]
            for field in schema.HP_CHANGE_FIELDS:
                state.get(field, {}).pop(operation["token_id"], None)
            if state["combat"]["turn_token_id"] == operation["token_id"]:
                state["combat"]["turn_token_id"] = None
                state.pop("turn_hp", None)
                state.pop("dm_turn_hp", None)
        case "adjust_hp":
            schema.fields(operation, path, {"type", "token_id", "delta", "dm_confirmed"})
            confirmation(operation, path, required=True)
            token = require_record(tokens, operation["token_id"], "token", f"{path}.token_id")
            delta = operation["delta"]
            schema.integer(delta, f"{path}.delta", -1_000_000, 1_000_000)
            hp = token.get("hp") or {}
            if token.get("kind") == "object" or hp.get("current") is None:
                raise ValidationError(f"{path}: token needs a current HP score")
            maximum = hp.get("max")
            current = min(maximum if maximum is not None else 1_000_000,
                          max(-1_000_000, hp["current"] + delta))
            apply_operation(state, {"type": "set_token_properties", "token_id": token["id"],
                                    "properties": {"hp": {**hp, "current": current}},
                                    "dm_confirmed": True}, path)
        case "set_token_properties":
            schema.fields(operation, path, {"type", "token_id", "properties"}, {"dm_confirmed"})
            token = require_record(tokens, operation["token_id"], "token", f"{path}.token_id")
            properties = operation["properties"]
            nonempty_changes(properties, f"{path}.properties", {"name", "footprint"} | schema.TOKEN_OPTIONAL)
            confirmation(operation, path, required=bool(GAME_FIELDS & properties.keys()))
            if "mystaria_character_ref" in properties:
                raise ValidationError("Character source identity is immutable; import a reviewed new token or use undo")
            if {"mystaria_statuses","mystaria_toxicity","mystaria_hex","mystaria_psychic"} & properties.keys():
                raise ValidationError("Use the dedicated Mystaria status operations")
            if not _resource_update and {"mystaria_resources", "mystaria_stats"} & properties.keys():
                raise ValidationError("Use the dedicated Mystaria resource or statistics operation")
            before_resource = deepcopy(token) if rule.ID == "mystaria" and not _resource_update and "hp" in properties else None
            if "hp" in properties:
                start_trail_hp(state)
            reset_replaced_art_visibility(token, properties, "portrait_asset_id", "portrait")
            before_hp = (token.get("hp") or {}).get("current")
            before_player = token.get("player_character", False)
            was_public = token.get("visibility", {}).get("hp") == "player" and token.get("visibility", {}).get("token") == "player"
            token.update(properties)
            schema.validate_token(token, f"{path}.properties", arena, None)
            schema.validate_ruleset_token(token, f"{path}.properties", rule)
            if properties.get("player_character"):
                for other in tokens:
                    if other is not token and other.get("player_character"):
                        other["player_character"] = False
                if not before_player:
                    for field in schema.HP_CHANGE_FIELDS[2:]:
                        state.pop(field, None)
            after_hp = (token.get("hp") or {}).get("current")
            public = token.get("visibility", {}).get("hp") == "player" and token.get("visibility", {}).get("token") == "player"
            if "dm_turn_hp" not in state and state.get("turn_hp"):
                state["dm_turn_hp"] = deepcopy(state["turn_hp"])
            for field in schema.HP_CHANGE_FIELDS:
                visible = field.startswith("dm_") or (public and was_public)
                if not visible or after_hp is None or token.get("kind") == "object":
                    state.get(field, {}).pop(token["id"], None)
                elif (field in ("turn_hp", "dm_turn_hp", *schema.TRAIL_HP_FIELDS) or field in ("cycle_hp", "dm_cycle_hp") and field in state
                      ) and before_hp is not None and after_hp != before_hp:
                    change = after_hp - before_hp
                    totals = state.setdefault(field, {}).setdefault(token["id"], {"lost": 0, "gained": 0})
                    totals["gained" if change > 0 else "lost"] += abs(change)
            if before_resource is not None and before_resource.get("hp") != token.get("hp"):
                resources.record(state, before_resource, token, "set_mystaria_resources", "Manual token Health edit (no damage routing)")
            leaves_tracker = token.get("out_of_combat") or token.get("kind") == "object" or (
                "initiative" in properties and token.get("initiative") is None)
            if leaves_tracker and state["combat"]["turn_token_id"] == token["id"]:
                if rule.ID == "mystaria":
                    if actions.enabled(state):
                        raise ValidationError("Advance or end the active tracked turn before removing its combatant from initiative")
                    actions.close_current(state)
                state["combat"]["turn_token_id"] = None
                state.pop("turn_hp", None)
                state.pop("dm_turn_hp", None)
        case "set_arena":
            schema.fields(operation, path, {"type", "changes"})
            changes = operation["changes"]
            nonempty_changes(changes, f"{path}.changes", schema.ARENA_REQUIRED | schema.ARENA_OPTIONAL)
            reset_replaced_art_visibility(arena, changes, "background_asset_id", "background")
            reset_replaced_art_visibility(arena, changes, "side_map", "side_map")
            arena.update(changes)
            schema.validate_arena(arena, None)
        case "put_asset":
            schema.fields(operation, path, {"type", "asset_id", "asset"})
            asset_id = operation["asset_id"]
            schema.identifier(asset_id, f"{path}.asset_id")
            schema.validate_asset(operation["asset"], f"{path}.asset")
            assets[asset_id] = operation["asset"]
        case "remove_asset":
            schema.fields(operation, path, {"type", "asset_id"})
            asset_id = operation["asset_id"]
            schema.identifier(asset_id, f"{path}.asset_id")
            if asset_id not in assets:
                raise ValidationError(f"{path}.asset_id: unknown asset {asset_id!r}")
            del assets[asset_id]
        case "put_terrain":
            schema.fields(operation, path, {"type", "terrain"})
            region = operation["terrain"]
            schema.validate_terrain(region, f"{path}.terrain", arena, rule)
            existing = find_record(terrain, region["id"])
            if "mystaria_medium" in region or existing and "mystaria_medium" in existing:
                raise ValidationError("Use reviewed environmental medium operations for managed tiles")
            if existing is None:
                terrain.append(region)
            else:
                if "paint_layer" in existing and any(existing.get(f) != region.get(f) for f in ("paint_layer","x","y","width","height","shape")):
                    raise ValidationError("Painted terrain cells keep their layer and coordinates; use brush/erase")
                terrain[terrain.index(existing)] = region
        case "remove_terrain":
            schema.fields(operation, path, {"type", "terrain_id"})
            region=require_record(terrain, operation["terrain_id"], "terrain", f"{path}.terrain_id")
            if "mystaria_medium" in region:
                raise ValidationError("Use reviewed environmental medium operations for managed tiles")
            terrain.remove(region)
        case "put_effect":
            schema.fields(operation, path, {"type", "effect"})
            effect = operation["effect"]
            schema.validate_effect(effect, f"{path}.effect", arena)
            effects = state.setdefault("effects", [])
            existing = find_record(effects, effect["id"])
            if existing is None:
                effects.append(effect)
            else:
                effects[effects.index(existing)] = effect
        case "remove_effect":
            schema.fields(operation, path, {"type", "effect_id"})
            effects = state.get("effects", [])
            effects.remove(require_record(effects, operation["effect_id"], "effect", f"{path}.effect_id"))
        case "set_combat":
            schema.fields(operation, path, {"type", "combat"}, {"dm_confirmed"})
            confirmation(operation, path, required=True)
            combat = operation["combat"]
            schema.validate_combat(combat, None)
            previous = state["combat"]
            if rule.ID == "mystaria":
                actions.before_combat_change(state, combat)
                advanced_status.finish_turn(state,combat)
                toxicity.finish_turn(state,combat)
                toxicity.new_combat(state,combat)
                hex_status.new_combat(state,combat)
                psychic_status.review_carried_clocks(state,combat)
                advanced_status.new_combat(state,combat)
                movement.reset_for_new_combat(state, previous, combat)
                medium.reset_for_new_combat(state, previous, combat)
                statuses.review_carried_clocks(state, combat)
            if (previous["round"], previous["turn_token_id"]) != (combat["round"], combat["turn_token_id"]):
                state.pop("turn_hp", None)
                state.pop("dm_turn_hp", None)
                state.pop("completed_cycle_hp", None)
                state.pop("dm_completed_cycle_hp", None)
                player = find_record(tokens, combat["turn_token_id"])
                if combat["round"] is None:
                    state.pop("cycle_hp", None)
                    state.pop("dm_cycle_hp", None)
                elif player and player.get("player_character") and player.get("kind") != "object":
                    by_id = {token["id"]: token for token in tokens}
                    for prefix in ("", "dm_"):
                        completed = state.pop(prefix + "cycle_hp", {})
                        for token_id, totals in completed.items():
                            current = (by_id.get(token_id, {}).get("hp") or {}).get("current")
                            if current is not None:
                                totals["end_hp"] = current
                        state[prefix + "completed_cycle_hp"] = completed
                        state[prefix + "cycle_hp"] = {}
            elapsed = previous.get("elapsed_rounds", 0)
            if previous["round"] is not None and combat["round"] is not None:
                elapsed = max(0, elapsed + combat["round"] - previous["round"])
            if elapsed or "elapsed_rounds" in previous:
                combat["elapsed_rounds"] = elapsed
            else:
                combat.pop("elapsed_rounds", None)
            state["combat"] = combat
            if rule.ID == "mystaria":
                zones.expire_configured(state, previous.get("elapsed_rounds", 0))
                actions.initialize_new_turn(state)
        case _:
            raise ValidationError(f"{path}.type: unknown operation")
    return kind
