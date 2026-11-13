"""Measure projectile range using the same grid rules as the editor."""

from math import ceil, floor


def _axis_gap(first, second, axis, size, limit):
    def interval(token):
        extent = ceil(token["footprint"][size])
        start = max(0, min(limit - extent, floor(token[axis] - extent / 2 + .5)))
        return start, start + extent - 1

    left, right = interval(first)
    other_left, other_right = interval(second)
    return max(0, other_left - right, left - other_right)


def measure_range(source, target, arena):
    dx = _axis_gap(source, target, "x", "w", arena["width_squares"])
    dy = _axis_gap(source, target, "y", "h", arena["height_squares"])
    scale = arena["feet_per_square"]
    elevation = target["absolute_z_ft"] - source["absolute_z_ft"]
    distance = grid_distance(dx, dy, elevation, scale)
    return {"projectile_ft": distance, "horizontal_ft": grid_distance(dx, dy, 0, scale),
            "elevation_difference_ft": elevation}


def grid_distance(dx, dy, elevation, scale):
    vertical = abs(elevation) / scale
    whole = floor(vertical)

    def grid_cost(dz):
        _, middle, longest = sorted((dx, dy, dz))
        return longest + middle // 2

    lower = grid_cost(whole)
    return (lower + (vertical - whole) * (grid_cost(whole + 1) - lower)) * scale
