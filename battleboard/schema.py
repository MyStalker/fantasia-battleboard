"""Validation for legacy version 1 and ruleset-tagged version 2 encounter state."""

import re
from uuid import UUID, uuid4

from .rulesets import LEGACY_RULESET, RULESETS, metadata


class ValidationError(ValueError):
    """A field or operation failed validation."""


class UnsupportedVersion(ValidationError):
    """A document uses a version this engine cannot interpret."""


LEGACY_SCHEMA_VERSION = 1
SCHEMA_VERSION = 2
MAX_REVISION = 2**53 - 1
MAX_SQUARES = 10_000
MAX_ELEVATION = 100_000
MAX_REACH_FT = 50
ID_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}")
FILENAME_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._ -]{0,126}[A-Za-z0-9]")
WINDOWS_DEVICES = {"CON", "PRN", "AUX", "NUL"} | {
    f"{prefix}{number}" for prefix in ("COM", "LPT") for number in range(1, 10)
}

ARENA_REQUIRED = {"width_squares", "height_squares", "feet_per_square"}
ARENA_OPTIONAL = {"background_asset_id", "side_map", "visibility"}
TOKEN_REQUIRED = {"id", "name", "x", "y", "absolute_z_ft", "footprint"}
TOKEN_KINDS = ("character", "object")
LEGACY_SUPPORTS = (None, "ground", "terrain", "air")
MYSTARIA_SUPPORTS = ("wading", "water_surface", "swimming", "submerged", "climbing")
TERRAIN_CATEGORIES = ("ordinary", "stone", "dirt", "sand", "grass", "mud", "shallow_water",
                      "deep_water", "ice", "lava", "rubble", "dense_vegetation", "smoke",
                      "darkness", "wall", "pit", "cliff", "platform", "bridge", "stairs",
                      "door", "hazardous_surface")
WATER_CATEGORIES = ("shallow_water", "deep_water")
MOVEMENT_MODES = ("walk", "fly", "swim", "climb", "teleport")

CONDITION_ICONS = ("poison", "prone", "entangled", "grappled", "frightened", "blinded",
                   "stealth", "sparkle", "wave", "anchor")
TOKEN_OPTIONAL = {"kind", "hide_name", "out_of_combat", "portrait_asset_id", "portrait_crop", "hp", "ac",
                  "height_ft", "reach_ft", "conditions", "initiative", "support", "visibility", "notes", "player_character", "mystaria_stats", "mystaria_resources", "mystaria_statuses", "mystaria_character_ref", "mystaria_toxicity", "mystaria_hex", "mystaria_psychic"}
TRAIL_HP_FIELDS = ("trail_hp", "dm_trail_hp")
HP_CHANGE_FIELDS = ("turn_hp", "dm_turn_hp", "cycle_hp", "dm_cycle_hp", "completed_cycle_hp", "dm_completed_cycle_hp",
                    *TRAIL_HP_FIELDS)


def fields(value, path, required, optional=()):
    if not isinstance(value, dict):
        raise ValidationError(f"{path}: expected an object")
    missing = required - value.keys()
    if missing:
        raise ValidationError(f"{path}: missing field {min(missing)!r}")
    extra = value.keys() - required - set(optional)
    if extra:
        raise ValidationError(f"{path}: unknown field {min(map(repr, extra))}")


def text(value, path, maximum=160):
    if not isinstance(value, str) or not value.strip() or len(value) > maximum:
        raise ValidationError(f"{path}: expected nonblank text of at most {maximum} characters")
    if any(0xD800 <= ord(character) <= 0xDFFF for character in value):
        raise ValidationError(f"{path}: invalid Unicode")


def identifier(value, path):
    if not isinstance(value, str) or not ID_PATTERN.fullmatch(value):
        raise ValidationError(f"{path}: invalid ID")


def encounter_id(value, path):
    identifier(value, path)
    try:
        valid = str(UUID(value)) == value
    except ValueError:
        valid = False
    if not valid:
        raise ValidationError(f"{path}: expected a canonical UUID")


def integer(value, path, minimum, maximum):
    if type(value) is not int or not minimum <= value <= maximum:
        raise ValidationError(f"{path}: expected an integer between {minimum} and {maximum}")


def number(value, path, minimum, maximum):
    if type(value) not in (int, float) or not minimum <= value <= maximum:
        raise ValidationError(f"{path}: expected a finite number between {minimum} and {maximum}")


def revision(value, path="revision"):
    integer(value, path, 0, MAX_REVISION)


def version(value, path, supported):
    if type(value) is not int or value < 1:
        raise ValidationError(f"{path}: expected a positive integer")
    if value != supported:
        raise UnsupportedVersion(f"{path}: version {value} is unsupported (expected {supported})")


def items(value, path, maximum):
    if not isinstance(value, list) or len(value) > maximum:
        raise ValidationError(f"{path}: expected a list of at most {maximum} items")
    return enumerate(value)


def visibility(record, path, allowed):
    if "visibility" in record:
        classifications = record["visibility"]
        fields(classifications, f"{path}.visibility", set(), allowed)
        for key, audience in classifications.items():
            if audience not in ("dm", "player"):
                raise ValidationError(f"{path}.visibility.{key}: expected 'dm' or 'player'")


def validate_asset(asset, path):
    fields(asset, path, {"kind", "filename"}, {"visibility"})
    if asset["kind"] not in ("portrait", "background", "side-map"):
        raise ValidationError(f"{path}.kind: expected 'portrait', 'background', or 'side-map'")
    name = asset["filename"]
    if (
        not isinstance(name, str)
        or not FILENAME_PATTERN.fullmatch(name)
        or name.split(".")[0].rstrip().upper() in WINDOWS_DEVICES
    ):
        raise ValidationError(f"{path}.filename: expected a portable filename")
    visibility(asset, path, {"asset"})


def asset_reference(asset_id, assets, kind, path):
    if asset_id is None:
        return
    identifier(asset_id, path)
    if assets is not None and (asset_id not in assets or assets[asset_id]["kind"] != kind):
        raise ValidationError(f"{path}: unknown {kind} asset {asset_id!r}")


def validate_token(token, path, arena, assets):
    fields(token, path, TOKEN_REQUIRED, TOKEN_OPTIONAL)
    identifier(token["id"], f"{path}.id")
    text(token["name"], f"{path}.name")
    if type(token.get("player_character", False)) is not bool:
        raise ValidationError(f"{path}.player_character: expected a boolean")
    if token.get("notes") != "" and "notes" in token:
        text(token["notes"], f"{path}.notes", 2000)
    if token.get("kind", "character") not in TOKEN_KINDS:
        raise ValidationError(f"{path}.kind: expected 'character' or 'object'")
    if type(token.get("hide_name", False)) is not bool:
        raise ValidationError(f"{path}.hide_name: expected a boolean")
    if type(token.get("out_of_combat", False)) is not bool:
        raise ValidationError(f"{path}.out_of_combat: expected a boolean")
    if "reach_ft" in token:
        number(token["reach_ft"], f"{path}.reach_ft", 0, MAX_REACH_FT)
    if token.get("height_ft") is not None:
        number(token["height_ft"], f"{path}.height_ft", 0, MAX_ELEVATION)
    width, height = arena["width_squares"], arena["height_squares"]
    footprint = token["footprint"]
    fields(footprint, f"{path}.footprint", {"w", "h"})
    number(footprint["w"], f"{path}.footprint.w", 0.001, width)
    number(footprint["h"], f"{path}.footprint.h", 0.001, height)
    half_width, half_height = footprint["w"] / 2, footprint["h"] / 2
    number(token["x"], f"{path}.x", half_width, width - half_width)
    number(token["y"], f"{path}.y", half_height, height - half_height)
    number(token["absolute_z_ft"], f"{path}.absolute_z_ft", -MAX_ELEVATION, MAX_ELEVATION)
    if token.get("support") not in (*LEGACY_SUPPORTS, *MYSTARIA_SUPPORTS):
        raise ValidationError(f"{path}.support: unknown support mode")
    asset_reference(token.get("portrait_asset_id"), assets, "portrait", f"{path}.portrait_asset_id")
    if token.get("portrait_crop") is not None:
        crop = token["portrait_crop"]
        fields(crop, f"{path}.portrait_crop", {"x", "y", "zoom"})
        number(crop["x"], f"{path}.portrait_crop.x", 0, 1)
        number(crop["y"], f"{path}.portrait_crop.y", 0, 1)
        number(crop["zoom"], f"{path}.portrait_crop.zoom", 1, 4)

    if "hp" in token:
        hp = token["hp"]
        fields(hp, f"{path}.hp", {"current", "max"})
        if hp["max"] is not None:
            integer(hp["max"], f"{path}.hp.max", 0, 1_000_000)
        if hp["current"] is not None:
            maximum = hp["max"] if hp["max"] is not None else 1_000_000
            integer(hp["current"], f"{path}.hp.current", -1_000_000, maximum)
    for field in ("ac", "initiative"):
        if token.get(field) is not None:
            integer(token[field], f"{path}.{field}", -1_000_000, 1_000_000)
    for index, condition in items(token.get("conditions", []), f"{path}.conditions", 100):
        condition_path = f"{path}.conditions[{index}]"
        if isinstance(condition, str):
            text(condition, condition_path)
        else:
            fields(condition, condition_path, {"name"}, {"expires_at_round", "icon", "show_countdown"})
            text(condition["name"], f"{condition_path}.name")
            if "expires_at_round" in condition:
                integer(condition["expires_at_round"], f"{condition_path}.expires_at_round", 1, MAX_REVISION)
            if "icon" in condition and condition["icon"] not in CONDITION_ICONS:
                raise ValidationError(f"{condition_path}.icon: unknown condition icon")
            if type(condition.get("show_countdown", True)) is not bool:
                raise ValidationError(f"{condition_path}.show_countdown: expected a boolean")
    visibility(token, path, {"token", "name", "portrait", "hp", "ac", "altitude", "conditions", "initiative"})


def validate_terrain(region, path, arena, rule=None):
    mystaria = rule is not None and rule.ID == "mystaria"
    fields(region, path, {"id", "x", "y", "width", "height", "elevation_ft"},
           {"visibility", "shape", "color", "tactical", "height_ft"} | ({"terrain_properties", "paint_layer", "mystaria_medium"} if mystaria else set()))
    if region.get("tactical", "normal") not in ("normal", "difficult", "hazard", "wall", "obstacle"):
        raise ValidationError(f"{path}.tactical: unknown terrain type")
    if "height_ft" in region:
        number(region["height_ft"], f"{path}.height_ft", .001, MAX_ELEVATION)
    identifier(region["id"], f"{path}.id")
    number(region["width"], f"{path}.width", 0.001, arena["width_squares"])
    number(region["height"], f"{path}.height", 0.001, arena["height_squares"])
    shape = region.get("shape", "rectangle")
    if shape not in ("rectangle", "circle"):
        raise ValidationError(f"{path}.shape: expected 'rectangle' or 'circle'")
    if shape == "circle" and region["width"] != region["height"]:
        raise ValidationError(f"{path}: a circle must have equal width and height")
    if "color" in region and (
        not isinstance(region["color"], str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", region["color"])
    ):
        raise ValidationError(f"{path}.color: expected a six-digit hex color")
    number(region["x"], f"{path}.x", 0, arena["width_squares"] - region["width"])
    number(region["y"], f"{path}.y", 0, arena["height_squares"] - region["height"])
    number(region["elevation_ft"], f"{path}.elevation_ft", -MAX_ELEVATION, MAX_ELEVATION)
    visibility(region, path, {"terrain"})
    if "paint_layer" in region:
        identifier(region["paint_layer"], f"{path}.paint_layer")
        if shape != "rectangle" or region["width"] != 1 or region["height"] != 1 or int(region["x"]) != region["x"] or int(region["y"]) != region["y"]:
            raise ValidationError(f"{path}: painted cells must stay aligned one-tile rectangles")
    if "terrain_properties" in region:
        p = f"{path}.terrain_properties"
        properties = region["terrain_properties"]
        fields(properties, p, {"category"}, {"water_depth_ft", "movement_cost_multiplier", "traversable",
                                              "blocks_sight", "blocks_effect", "cover", "hazard", "required_modes"})
        category = properties["category"]
        if category not in TERRAIN_CATEGORIES:
            raise ValidationError(f"{p}.category: unknown editor category")
        if "water_depth_ft" in properties:
            if category not in WATER_CATEGORIES:
                raise ValidationError(f"{p}: water depth requires a water category")
            depth = properties["water_depth_ft"]
            if depth is not None:
                number(depth, f"{p}.water_depth_ft", .001, MAX_ELEVATION)
                if region["elevation_ft"] - depth < -MAX_ELEVATION:
                    raise ValidationError(f"{p}: water bed is below the elevation limit")
        if properties.get("movement_cost_multiplier") is not None:
            number(properties["movement_cost_multiplier"], f"{p}.movement_cost_multiplier", .001, 1000)
        for name in ("traversable", "blocks_sight", "blocks_effect"):
            if properties.get(name) is not None and type(properties[name]) is not bool:
                raise ValidationError(f"{p}.{name}: expected boolean or unknown")
        for name in ("cover", "hazard"):
            if properties.get(name) is not None:
                text(properties[name], f"{p}.{name}", 200)
        modes = properties.get("required_modes", [])
        for _, mode in items(modes, f"{p}.required_modes", len(MOVEMENT_MODES)):
            if mode not in MOVEMENT_MODES:
                raise ValidationError(f"{p}.required_modes: unknown mode")
        if len(set(modes)) != len(modes):
            raise ValidationError(f"{p}.required_modes: duplicate mode")
        if region.get("height_ft") is not None and region["elevation_ft"] + region["height_ft"] > MAX_ELEVATION:
            raise ValidationError(f"{path}: physical extent exceeds elevation limit")

    if "mystaria_medium" in region:
        from .rulesets.medium import validate_region
        validate_region(region,path,arena)


def validate_arena(arena, assets):
    fields(arena, "arena", ARENA_REQUIRED, ARENA_OPTIONAL)
    for dimension in ("width_squares", "height_squares"):
        integer(arena[dimension], f"arena.{dimension}", 1, MAX_SQUARES)
    number(arena["feet_per_square"], "arena.feet_per_square", 0.001, MAX_SQUARES)
    visibility(arena, "arena", {"background", "side_map"})
    asset_reference(arena.get("background_asset_id"), assets, "background", "arena.background_asset_id")
    side_map = arena.get("side_map")
    if side_map is not None:
        path = "arena.side_map"
        fields(side_map, path, {"asset_id", "bottom_ft", "top_ft"})
        identifier(side_map["asset_id"], f"{path}.asset_id")
        asset_reference(side_map["asset_id"], assets, "side-map", f"{path}.asset_id")
        bottom = side_map["bottom_ft"]
        top = side_map["top_ft"]
        number(bottom, f"{path}.bottom_ft", -MAX_ELEVATION, MAX_ELEVATION)
        number(top, f"{path}.top_ft", -MAX_ELEVATION, MAX_ELEVATION)
        if top <= bottom:
            raise ValidationError(f"{path}.top_ft: must be above the bottom elevation")


def validate_effect(effect, path, arena):
    fields(effect, path, {"id", "x", "y", "radius_ft"}, {"highlight_tokens", "center_z_ft", "expires_at_round", "shape", "direction_deg", "visibility"})
    visibility(effect, path, {"effect"})
    shape = effect.get("shape")
    if "shape" in effect and shape not in ("cone", "line"):
        raise ValidationError(f"{path}.shape: unknown template shape")
    if shape:
        number(effect.get("direction_deg"), f"{path}.direction_deg", 0, 359)
        if "center_z_ft" in effect:
            raise ValidationError(f"{path}.center_z_ft: only spherical bursts use elevation")
    elif "direction_deg" in effect:
        raise ValidationError(f"{path}.direction_deg: requires a cone or line")
    if "expires_at_round" in effect:
        integer(effect["expires_at_round"], f"{path}.expires_at_round", 1, MAX_REVISION)
    identifier(effect["id"], f"{path}.id")
    integer(effect["x"], f"{path}.x", 0, arena["width_squares"])
    integer(effect["y"], f"{path}.y", 0, arena["height_squares"])
    number(effect["radius_ft"], f"{path}.radius_ft", 0.001, 2 * MAX_SQUARES**2)
    if "center_z_ft" in effect:
        number(effect["center_z_ft"], f"{path}.center_z_ft", -MAX_ELEVATION, MAX_ELEVATION)
    if type(effect.get("highlight_tokens", True)) is not bool:
        raise ValidationError(f"{path}.highlight_tokens: expected a boolean")


def validate_combat(combat, token_ids):
    fields(combat, "combat", {"round", "turn_token_id"}, {"order", "elapsed_rounds", "hp_mode"})
    if combat.get("hp_mode", "turn") not in ("turn", "round"):
        raise ValidationError("combat.hp_mode: expected turn or round")
    integer(combat.get("elapsed_rounds", 0), "combat.elapsed_rounds", 0, MAX_REVISION)
    order = combat.get("order", [])
    for index, token_id in items(order, "combat.order", 1_000):
        identifier(token_id, f"combat.order[{index}]")
        if token_ids is not None and token_id not in token_ids:
            raise ValidationError(f"combat.order: unknown token {token_id!r}")
    if len(set(order)) != len(order):
        raise ValidationError("combat.order: duplicate token")
    if combat["round"] is not None:
        integer(combat["round"], "combat.round", 1, MAX_REVISION)
    turn = combat["turn_token_id"]
    if turn is not None:
        identifier(turn, "combat.turn_token_id")
        if token_ids is not None and turn not in token_ids:
            raise ValidationError(f"combat.turn_token_id: unknown token {turn!r}")
        if combat["round"] is None:
            raise ValidationError("combat.round: required when a turn is active")


def validate_hp_changes(changes_by_token, path):
    if not isinstance(changes_by_token, dict) or len(changes_by_token) > 1000:
        raise ValidationError(f"{path}: expected up to 1000 token records")
    for token_id, changes in changes_by_token.items():
        identifier(token_id, f"{path} key")
        fields(changes, path, {"lost", "gained"}, {"end_hp"})
        if "end_hp" in changes:
            integer(changes["end_hp"], f"{path}.end_hp", -1_000_000, 1_000_000)
        for field in ("lost", "gained"):
            integer(changes[field], f"{path}.{field}", 0, MAX_REVISION)


def ruleset_for(state):
    """Return the exact adapter; untagged v1 is always legacy PF1e."""
    value = state.get("schema_version")
    if type(value) is not int:
        raise ValidationError("schema_version: expected a positive integer")
    if value == LEGACY_SCHEMA_VERSION:
        if "ruleset" in state:
            raise ValidationError("Version 1 encounters cannot contain a ruleset tag")
        return RULESETS[LEGACY_RULESET]
    if value != SCHEMA_VERSION or "ruleset" not in state:
        raise UnsupportedVersion(f"Unsupported or incomplete encounter schema version {value}")
    tag = state["ruleset"]
    fields(tag, "ruleset", {"id", "version"})
    identifier(tag["id"], "ruleset.id")
    identifier(tag["version"], "ruleset.version")
    rule = RULESETS.get(tag["id"])
    if rule is None or tag["version"] != rule.VERSION:
        raise UnsupportedVersion("Unsupported encounter ruleset ID or version")
    return rule


def require_capability(state, capability):
    rule = ruleset_for(state)
    if capability not in rule.CAPABILITIES:
        raise ValidationError(f"{rule.LABEL}: this automated operation is not available; adjudicate manually")
    return rule


def same_ruleset(first, second):
    return ruleset_for(first) is ruleset_for(second)


def validate_ruleset_token(token, path, rule):
    if rule.ID == LEGACY_RULESET:
        if {"mystaria_stats", "mystaria_resources", "mystaria_statuses", "mystaria_character_ref", "mystaria_toxicity", "mystaria_hex", "mystaria_psychic"} & token.keys():
            raise ValidationError(f"{path}: Mystaria resource/profile/status fields are not Pathfinder fields")
        if token.get("support") not in LEGACY_SUPPORTS:
            raise ValidationError(f"{path}.support: this support mode is Mystaria-only")
        return
    if "ac" in token or "reach_ft" in token or "ac" in token.get("visibility", {}):
        raise ValidationError(f"{path}: Pathfinder AC, reach defaults and AC visibility are not Mystaria fields")
    from .rulesets.resources import validate_resources, validate_stats
    if "mystaria_resources" in token:
        validate_resources(token["mystaria_resources"], token.get("hp") or {}, f"{path}.mystaria_resources")
    if "mystaria_statuses" in token:
        from .rulesets.statuses import validate_tracks
        validate_tracks(token["mystaria_statuses"], f"{path}.mystaria_statuses")
        if token["mystaria_statuses"] and token.get("kind") == "object":
            raise ValidationError(f"{path}: remove active status tracks before converting to an object")
    for field,module in (("mystaria_toxicity","toxicity"),("mystaria_hex","hex_status"),("mystaria_psychic","psychic_status")):
        if field in token:
            if token.get("kind")=="object":raise ValidationError(f"{path}: managed status exceptions require a creature")
            from .rulesets import toxicity, hex_status, psychic_status
            validators={"toxicity":toxicity.validate,"hex_status":hex_status.validate,"psychic_status":psychic_status.validate_tracks}
            validators[module](token[field],f"{path}.{field}")
    if "mystaria_character_ref" in token:
        from .character_import import validate_reference
        validate_reference(token["mystaria_character_ref"], f"{path}.mystaria_character_ref", stored=True)
    if "mystaria_stats" in token:
        validate_stats(token["mystaria_stats"], f"{path}.mystaria_stats")
    if any(isinstance(condition, dict) and "expires_at_round" in condition
           for condition in token.get("conditions", [])):
        raise ValidationError(f"{path}: timed status automation is not available in Mystaria manual mode")


def validate_state(state):
    fields(state, "state", {"schema_version", "encounter_id", "revision", "arena",
                            "assets", "terrain", "tokens", "combat"},
           {"ruleset", "effects", "movement", "mystaria_movement", "mystaria_resource_log", "mystaria_actions", "mystaria_attack_log", "mystaria_maneuver_log", "mystaria_status_log", "mystaria_turn_effect_log", "mystaria_recovery_log", "mystaria_impact_log", "mystaria_zones", "mystaria_fire_exposures", "mystaria_fire_rounds", "mystaria_medium_log", "mystaria_toxicity_log", "mystaria_hex_log", "mystaria_psychic_log", "mystaria_npc_plan", *HP_CHANGE_FIELDS})
    rule = ruleset_for(state)
    if "mystaria_npc_plan" in state:
        require_capability(state, "npc_sequences")
        revision(state["revision"])
        from .npc_plan import validate_checkpoint
        validate_checkpoint(state["mystaria_npc_plan"], state["revision"])
    for field,module in (("mystaria_toxicity_log","toxicity"),("mystaria_hex_log","hex_status"),("mystaria_psychic_log","psychic_status")):
        if field in state:
            require_capability(state,"status_exceptions")
            from .rulesets import toxicity, hex_status, psychic_status
            {"toxicity":toxicity,"hex_status":hex_status,"psychic_status":psychic_status}[module].validate_log(state[field])
    if "mystaria_resource_log" in state:
        require_capability(state, "combatant_resources")
        from .rulesets.resources import validate_log
        validate_log(state["mystaria_resource_log"])
    if "mystaria_movement" in state:
        require_capability(state, "movement_ledger")
        from .rulesets.movement import validate_ledger
        validate_ledger(state["mystaria_movement"])
    if rule.ID != LEGACY_RULESET and (state.get("movement") or state.get("effects")):
        raise ValidationError("Mystaria manual mode cannot contain Pathfinder movement records or attack templates")
    encounter_id(state["encounter_id"], "encounter_id")
    revision(state["revision"])
    for field in HP_CHANGE_FIELDS:
        validate_hp_changes(state.get(field, {}), field)
    for index, move in items(state.get("movement", []), "movement", 64):
        path = f"movement[{index}]"
        costs = {"horizontal_ft", "vertical_ft", "difficult_extra_ft", "public_difficult_extra_ft", "movement_ft"}
        fields(move, path, {"token_id", "from", "to", "public"} | costs)
        identifier(move["token_id"], f"{path}.token_id")
        if type(move["public"]) is not bool:
            raise ValidationError(f"{path}.public: expected a boolean")
        for field in costs:
            number(move[field], f"{path}.{field}", 0, 1_000_000_000)
        for endpoint in ("from", "to"):
            point = move[endpoint]
            fields(point, f"{path}.{endpoint}", {"x", "y", "absolute_z_ft"})
            for axis in ("x", "y"):
                number(point[axis], f"{path}.{endpoint}.{axis}", 0, MAX_SQUARES)
            number(point["absolute_z_ft"], f"{path}.{endpoint}.absolute_z_ft", -MAX_ELEVATION, MAX_ELEVATION)

    assets = state["assets"]
    if not isinstance(assets, dict) or len(assets) > 1_000:
        raise ValidationError("assets: expected an object with at most 1000 assets")
    for asset_id, asset in assets.items():
        identifier(asset_id, "assets key")
        validate_asset(asset, f"assets.{asset_id}")
    arena = state["arena"]
    validate_arena(arena, assets)

    terrain_ids = set()
    paint_slots = set()
    for index, region in items(state["terrain"], "terrain", 1_000):
        path = f"terrain[{index}]"
        validate_terrain(region, path, arena, rule)
        if region["id"] in terrain_ids:
            raise ValidationError(f"{path}.id: duplicate terrain ID")
        terrain_ids.add(region["id"])
        if "paint_layer" in region:
            slot = (region["paint_layer"], region["x"], region["y"])
            if slot in paint_slots:
                raise ValidationError(f"{path}: duplicate cell on named paint layer")
            paint_slots.add(slot)

    if any("mystaria_medium" in r for r in state["terrain"]) or "mystaria_fire_exposures" in state or "mystaria_fire_rounds" in state or "mystaria_medium_log" in state:
        require_capability(state,"environmental_media")
        from .rulesets.medium import validate_state as validate_medium
        validate_medium(state)

    effect_ids = set()
    for index, effect in items(state.get("effects", []), "effects", 1_000):
        path = f"effects[{index}]"
        validate_effect(effect, path, arena)
        if effect["id"] in effect_ids:
            raise ValidationError(f"{path}.id: duplicate effect ID")
        effect_ids.add(effect["id"])

    if "mystaria_zones" in state:
        from .rulesets.zones import validate as validate_zones
        validate_zones(state)

    token_ids = set()
    for index, token in items(state["tokens"], "tokens", 1_000):
        path = f"tokens[{index}]"
        validate_token(token, path, arena, assets)
        validate_ruleset_token(token, path, rule)
        if token["id"] in token_ids:
            raise ValidationError(f"{path}.id: duplicate token ID")
        token_ids.add(token["id"])

    validate_combat(state["combat"], token_ids)
    if rule.ID=="mystaria":
        from .rulesets.advanced_status import validate_state as validate_advanced_status
        validate_advanced_status(state)
    if "mystaria_impact_log" in state:
        require_capability(state,"environmental_impacts")
        from .rulesets.environment import validate_log as validate_impacts
        validate_impacts(state["mystaria_impact_log"])
    if "mystaria_recovery_log" in state:
        require_capability(state, "fall_and_recovery")
        from .rulesets.recovery import validate_log as validate_recovery
        validate_recovery(state["mystaria_recovery_log"])
    if "mystaria_turn_effect_log" in state:
        require_capability(state, "named_status_effects")
        from .rulesets.named_status import validate_log as validate_turn_effects
        validate_turn_effects(state["mystaria_turn_effect_log"])
    if "mystaria_status_log" in state:
        require_capability(state, "status_buildup")
        from .rulesets.statuses import validate_log as validate_statuses
        validate_statuses(state["mystaria_status_log"])
    if "mystaria_maneuver_log" in state:
        require_capability(state, "control_maneuvers")
        from .rulesets.maneuvers import validate_log as validate_maneuvers
        validate_maneuvers(state["mystaria_maneuver_log"])
    if "mystaria_attack_log" in state:
        require_capability(state, "direct_physical_attack")
        from .rulesets.direct_attack import validate_log as validate_attacks
        validate_attacks(state["mystaria_attack_log"])
    if "mystaria_actions" in state:
        require_capability(state, "action_ledger")
        from .rulesets.actions import validate_ledger as validate_actions
        validate_actions(state)
    active_turn = state["combat"]["turn_token_id"]
    if active_turn and any(token["id"] == active_turn and token.get("out_of_combat") for token in state["tokens"]):
        raise ValidationError("combat.turn_token_id: token is out of combat")


def new_encounter(width_squares, height_squares, *, feet_per_square=5, ruleset=None):
    """Create a blank encounter. Omitted ruleset preserves the v1 API contract.

    Production creation explicitly supplies a ruleset; existing callers and
    synthetic legacy fixtures retain their original v1 shape.
    """
    if ruleset is not None and (not isinstance(ruleset, str) or ruleset not in RULESETS):
        raise ValidationError("Choose a supported ruleset")

    state = {
        "schema_version": LEGACY_SCHEMA_VERSION if ruleset is None else SCHEMA_VERSION,
        **({"ruleset": metadata(RULESETS[ruleset])} if ruleset is not None else {}),
        "encounter_id": str(uuid4()),
        "revision": 0,
        "arena": {
            "width_squares": width_squares,
            "height_squares": height_squares,
            "feet_per_square": feet_per_square,
        },
        "assets": {},
        "terrain": [],
        "tokens": [],
        "combat": {"round": None, "turn_token_id": None},
    }
    validate_state(state)
    return state
