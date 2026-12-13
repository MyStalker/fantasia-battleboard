"""Rules-neutral positional geometry (feet); not a movement cost or reach rule."""
from math import hypot


def measure_body_geometry(source, target, arena):
    scale = arena["feet_per_square"]
    dx = abs(target["x"] - source["x"]) * scale
    dy = abs(target["y"] - source["y"]) * scale
    dz = target["absolute_z_ft"] - source["absolute_z_ft"]
    gap_x = max(0, dx - scale * (source["footprint"]["w"] + target["footprint"]["w"]) / 2)
    gap_y = max(0, dy - scale * (source["footprint"]["h"] + target["footprint"]["h"]) / 2)
    horizontal_gap = hypot(gap_x, gap_y)
    source_height, target_height = source.get("height_ft"), target.get("height_ft")
    body_gap = overlap = None
    if source_height is not None and target_height is not None:
        source_z, target_z = source["absolute_z_ft"], target["absolute_z_ft"]
        vertical_gap = max(0, target_z - source_z - source_height, source_z - target_z - target_height)
        body_gap = hypot(horizontal_gap, vertical_gap)
        overlap = (
            dx < scale * (source["footprint"]["w"] + target["footprint"]["w"]) / 2
            and dy < scale * (source["footprint"]["h"] + target["footprint"]["h"]) / 2
            and min(source_z + source_height, target_z + target_height) > max(source_z, target_z)
        )
    return {"measurement": "geometric_only", "horizontal_center_ft": hypot(dx, dy),
            "elevation_difference_ft": dz, "base_center_3d_ft": hypot(dx, dy, dz),
            "horizontal_footprint_gap_ft": horizontal_gap, "body_gap_ft": body_gap,
            "body_overlap": overlap, "legal_reach": None, "movement_cost_ft": None}
