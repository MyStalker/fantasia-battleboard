"""Build an unsaved burst preview and report contact with token footprints."""
from math import ceil, floor

from . import schema
from .operations import require_record
from .range import grid_distance


def burst_preview(state, arguments):
    return schema.ruleset_for(state).burst_preview(state, arguments)


def pf1e_burst_preview(state, arguments):
    schema.fields(arguments, "hypothetical", {"radius_ft"}, {"token_id", "x", "y", "center_z_ft", "spherical"})
    spherical = arguments.get("spherical", True)
    if type(spherical) is not bool:
        raise schema.ValidationError("spherical: expected a boolean")
    if "token_id" in arguments:
        if "x" in arguments or "y" in arguments:
            raise schema.ValidationError("Choose a token or a grid intersection")
        token = require_record(state["tokens"], arguments["token_id"], "token", "token_id")
        x, y = (floor(token[axis] + .5) for axis in ("x", "y"))
        altitude = token["absolute_z_ft"]
    else:
        x, y = arguments.get("x"), arguments.get("y")
        altitude = 0
    if not spherical and "center_z_ft" in arguments:
        raise schema.ValidationError("A flat burst has no center altitude")
    effect = {"id": "hypothetical", "x": x, "y": y, "radius_ft": arguments["radius_ft"]}
    if spherical:
        effect["center_z_ft"] = arguments.get("center_z_ft", altitude)
    schema.validate_effect(effect, "hypothetical", state["arena"])
    scale = state["arena"]["feet_per_square"]
    hits = [{"id": token["id"], "name": token["name"], "kind": token.get("kind", "character")}
            for token in state["tokens"] if touches(token, effect, scale)]
    effect.pop("id")
    return {"effect": effect, "hits": hits, "revision": state["revision"]}


def touches(token, effect, scale):
    def axis_gap(axis, size):
        center, half = token[axis], token["footprint"][size] / 2
        first = floor(center - half + 1e-9)
        last = ceil(center + half - 1e-9) - 1
        origin = effect[axis]
        return max(1, first + 1 - origin, origin - last)

    dz = 0
    if "center_z_ft" in effect:
        base = token["absolute_z_ft"]
        height = token.get("height_ft")
        top = base + (scale if height is None else height)
        z = effect["center_z_ft"]
        dz = max(0, z - top, base - z)
    return grid_distance(axis_gap("x", "w"), axis_gap("y", "h"), dz, scale) <= effect["radius_ft"] + 1e-9
