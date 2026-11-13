"""Account for the grid squares entered by a committed token move."""

from math import floor, isclose


def contains(region, x, y):
    dx = (x - region["x"]) / region["width"]
    dy = (y - region["y"]) / region["height"]
    if region.get("shape") == "circle":
        return (dx - .5) ** 2 + (dy - .5) ** 2 <= .25
    return 0 <= dx <= 1 and 0 <= dy <= 1


def movement_record(before, token, state):
    if token.get("kind") == "object":
        return None
    axes = ("x", "y", "absolute_z_ft")
    start, end = ({axis: record[axis] for axis in axes} for record in (before, token))
    if start == end:
        return None
    x, y = floor(start["x"]), floor(start["y"])
    dx, dy = floor(end["x"]) - x, floor(end["y"]) - y
    steps = max(abs(dx), abs(dy))
    scale = state["arena"]["feet_per_square"]
    diagonals = distance = difficult = public_difficult = 0
    terrain = [] if before.get("support") == "air" or token.get("support") == "air" else [
        region for region in state["terrain"] if region.get("tactical") == "difficult"
    ]
    last_x, last_y = x, y
    for index in range(1, steps + 1):
        px = floor(x + dx * index / steps + .5)
        py = floor(y + dy * index / steps + .5)
        diagonal = px != last_x and py != last_y
        diagonals += diagonal
        cost = 2 if diagonal and diagonals % 2 == 0 else 1
        distance += cost
        z = start["absolute_z_ft"] + (end["absolute_z_ft"] - start["absolute_z_ft"]) * index / steps
        entered = [region for region in terrain
                   if isclose(region["elevation_ft"], z, rel_tol=0, abs_tol=1e-6)
                   and contains(region, px + .5, py + .5)]
        if entered:
            difficult += cost
            if any(region.get("visibility", {}).get("terrain") == "player" for region in entered):
                public_difficult += cost
        last_x, last_y = px, py
    vertical = abs(end["absolute_z_ft"] - start["absolute_z_ft"])
    return {
        "token_id": token["id"], "from": start, "to": end,
        "horizontal_ft": round(distance * scale, 6), "vertical_ft": round(vertical, 6),
        "difficult_extra_ft": round(difficult * scale, 6),
        "public_difficult_extra_ft": round(public_difficult * scale, 6),
        "movement_ft": round((distance + difficult) * scale + vertical, 6),
        "public": token.get("visibility", {}).get("token") == "player",
    }
