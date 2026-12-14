"""Private, revision-bound geometry previews; no inferred attack eligibility."""
from math import hypot, sqrt

from . import schema
from .geometry import measure_body_geometry
from .operations import require_record
from .engine import RevisionConflict

EPS = 1e-9


def box(token):
    x, y = token["x"], token["y"]
    w, h = token["footprint"]["w"] / 2, token["footprint"]["h"] / 2
    return x-w, y-h, x+w, y+h


def interval(start, end, low, high):
    delta = end - start
    if abs(delta) < EPS:
        return (0, 1) if low-EPS <= start <= high+EPS else None
    return tuple(sorted(((low-start)/delta, (high-start)/delta)))


def intersect(*intervals):
    if any(item is None for item in intervals):
        return None
    a = max(0, *(item[0] for item in intervals))
    b = min(1, *(item[1] for item in intervals))
    return (a, b) if a <= b else None


def box_path(start, end, bounds):
    left, top, right, bottom = bounds
    return intersect(interval(start[0], end[0], left, right), interval(start[1], end[1], top, bottom))


def circle_path(start, end, center, radius):
    x, y = start[0]-center[0], start[1]-center[1]
    dx, dy = end[0]-start[0], end[1]-start[1]
    a, b, c = dx*dx+dy*dy, 2*(x*dx+y*dy), x*x+y*y-radius*radius
    if a < EPS:
        return (0, 1) if c <= EPS else None
    discriminant = b*b - 4*a*c
    if discriminant < 0:
        return None
    root = sqrt(discriminant)
    return intersect(((-b-root)/(2*a), (-b+root)/(2*a)))


def bounds(region):
    return region["x"], region["y"], region["x"]+region["width"], region["y"]+region["height"]


def region_contacts(state, start, end):
    contacts = []
    for region, id_field in [(r,"terrain_id") for r in state["terrain"]] + [(z,"zone_id") for z in state.get("mystaria_zones",[])]:
        props = region.get("terrain_properties", {})
        category = props.get("category", "ordinary")
        if not (category in ("smoke", "darkness", "wall", "door", "deep_water", "shallow_water")
                or props.get("blocks_sight") is True or props.get("blocks_effect") is True or props.get("cover")):
            continue
        left, top, right, bottom = bounds(region)
        horizontal = (circle_path(start, end, ((left+right)/2, (top+bottom)/2), (right-left)/2)
                      if region.get("shape") == "circle" else box_path(start, end, (left, top, right, bottom)))
        if horizontal is None:
            continue
        low, high = region["elevation_ft"], None
        water = None
        if category in schema.WATER_CATEGORIES:
            high = low
            depth = props.get("water_depth_ft")
            low = high-depth if depth is not None else None
            span = intersect(horizontal,interval(start[2],end[2],low if low is not None else -float("inf"),high))
            if span is None:
                continue
            contact = "intersects_volume" if low is not None else "unknown_vertical_extent"
            scale = state["arena"]["feet_per_square"]
            length = hypot((end[0]-start[0])*scale,(end[1]-start[1])*scale,end[2]-start[2])
            water = {"surface_ft":high,"bed_ft":low,
                     "path_distance_ft":length*(span[1]-span[0]) if low is not None else None}
        else:
            if region.get("height_ft") is not None:
                high = low+region["height_ft"]
            if high is None:
                contact = "unknown_vertical_extent"
            elif intersect(horizontal, interval(start[2], end[2], low, high)) is not None:
                contact = "intersects_volume"
            else:
                continue
        record = {id_field: region["id"], "category": category, "contact": contact,
                  "blocks_sight": props.get("blocks_sight"), "blocks_effect": props.get("blocks_effect"),
                  "cover": props.get("cover")}
        if water is not None:
            record["water"] = water
        if "mystaria_medium" in region:
            record["medium_phase"]=region["mystaria_medium"]["phase"]
        contacts.append(record)
    return contacts


def tile_list(value, arena, path):
    tiles = set()
    for _, tile in schema.items(value, path, 1000):
        if not isinstance(tile, list) or len(tile) != 2:
            raise schema.ValidationError(f"{path}: use [column, row] tile coordinates")
        schema.integer(tile[0], path, 0, arena["width_squares"]-1)
        schema.integer(tile[1], path, 0, arena["height_squares"]-1)
        if tuple(tile) in tiles:
            raise schema.ValidationError(f"{path}: duplicate tile")
        tiles.add(tuple(tile))
    return tiles


def smoke_preview(state, start, end, source, target, args):
    """DM supplies actual smoke-filled tiles on the chosen sightline.

    Never infer smoke occupancy or Smoke Sense from artwork/name. Includes the
    occupied endpoint tiles; endpoint classification is confirmed by the DM.
    """
    schema.fields(args, "smoke", {"tiles", "endpoint_tiles", "smoke_sense", "dm_confirmed"})
    if args["dm_confirmed"] is not True or type(args["smoke_sense"]) is not bool:
        raise schema.ValidationError("Confirm smoke tiles and actual Smoke Sense eligibility")
    if state["arena"]["feet_per_square"] != 5:
        raise schema.ValidationError("The approved smoke tile rule needs five-foot tiles; adjudicate other scales")
    tiles = tile_list(args["tiles"], state["arena"], "smoke tiles")
    endpoints = tile_list(args["endpoint_tiles"], state["arena"], "smoke endpoint tiles")
    if not endpoints <= tiles:
        raise schema.ValidationError("Endpoint smoke tiles must also appear in the smoke tiles")
    for x, y in tiles:
        if box_path(start, end, (x, y, x+1, y+1)) is None:
            raise schema.ValidationError("A supplied smoke tile does not contact the sightline")
        occupied = any(l < x+1 and r > x and t < y+1 and b > y for l,t,r,b in (box(source), box(target)))
        if occupied != ((x,y) in endpoints):
            raise schema.ValidationError("Smoke endpoint classification must match occupied token footprints")
    counted = tiles - endpoints if args["smoke_sense"] else tiles
    penalty = -2*len(counted)
    return {"basis": "DM-confirmed smoke tiles", "counted_tiles": sorted(counted),
            "attack_modifier": penalty, "smoke_prevents_sight_and_direct_attack": penalty <= -10}


def point_in_polygon(point, vertices):
    x,y = point
    inside = False
    for (ax,ay),(bx,by) in zip(vertices, vertices[1:]+vertices[:1]):
        # Exact boundary contact counts as a preview candidate.
        if abs((bx-ax)*(y-ay)-(by-ay)*(x-ax)) < EPS and min(ax,bx)-EPS <= x <= max(ax,bx)+EPS and min(ay,by)-EPS <= y <= max(ay,by)+EPS:
            return True
        if (ay > y) != (by > y) and x < (bx-ax)*(y-ay)/(by-ay)+ax:
            inside = not inside
    return inside


def point(value, arena):
    if not isinstance(value, list) or len(value) != 2:
        raise schema.ValidationError("Area points require [x,y] in grid units")
    schema.number(value[0], "area x", 0, arena["width_squares"])
    schema.number(value[1], "area y", 0, arena["height_squares"])
    return value


def area_preview(state, area):
    shape = area.get("shape") if isinstance(area, dict) else None
    shared = {"shape", "bottom_ft", "top_ft"}
    arena = state["arena"]
    if shape == "circle":
        schema.fields(area, "area", shared | {"center", "radius_ft"})
        cx,cy = point(area["center"], arena)
        schema.number(area["radius_ft"], "radius_ft", .001, schema.MAX_ELEVATION)
        radius = area["radius_ft"]/arena["feet_per_square"]
        def touches(l,t,r,b):
            return hypot(cx-min(max(cx,l),r), cy-min(max(cy,t),b)) <= radius
    elif shape == "rectangle":
        schema.fields(area, "area", shared | {"from", "to"})
        x1,y1 = point(area["from"], arena)
        x2,y2 = point(area["to"], arena)
        if x1 >= x2 or y1 >= y2:
            raise schema.ValidationError("Rectangle requires upper-left and lower-right points")
        def touches(l,t,r,b):
            return l <= x2 and r >= x1 and t <= y2 and b >= y1
    elif shape in ("polygon", "line", "cone"):
        # The DM provides the actual boundary, including line width/cone angle.
        # Even-odd polygon fill; no default Mystaria template is invented.
        schema.fields(area, "area", shared | {"vertices"})
        vertices = [point(p,arena) for _,p in schema.items(area["vertices"], "vertices", 32)]
        if len(vertices) < 3 or len(set(map(tuple, vertices))) != len(vertices):
            raise schema.ValidationError("Give at least three distinct polygon vertices in boundary order")
        if abs(sum(a[0]*b[1]-a[1]*b[0] for a,b in zip(vertices,vertices[1:]+vertices[:1]))) < EPS:
            raise schema.ValidationError("Give a polygon with nonzero area")
        def touches(l,t,r,b):
            return (any(l <= x <= r and t <= y <= b for x,y in vertices)
                    or any(point_in_polygon(p,vertices) for p in [(l,t),(r,t),(r,b),(l,b)])
                    or any(box_path(a,c,(l,t,r,b)) is not None for a,c in zip(vertices,vertices[1:]+vertices[:1])))
    else:
        raise schema.ValidationError("Choose circle, rectangle, line, cone or polygon")
    low, high = area["bottom_ft"], area["top_ft"]
    for value in (low, high):
        schema.number(value, "area elevation", -schema.MAX_ELEVATION, schema.MAX_ELEVATION)
    if low > high:
        raise schema.ValidationError("Area bottom must not exceed its top")
    candidates = []
    for token in state["tokens"]:
        if not touches(*box(token)):
            continue
        base, height = token["absolute_z_ft"], token.get("height_ft")
        if base > high or height is not None and base+height < low:
            continue
        contact = "unknown_height" if height is None and base < low else "intersects_volume"
        candidates.append({"token_id": token["id"], "contact": contact, "kind": token.get("kind", "character"),
                           "out_of_combat": token.get("out_of_combat", False)})
    return {"area": area, "candidates": candidates}


def preview(state, args):
    schema.require_capability(state, "tactical_targeting")
    schema.fields(args, "targeting preview", {"expected_revision"}, {"path", "area", "movement"})
    schema.revision(args["expected_revision"], "expected_revision")
    if args["expected_revision"] != state["revision"]:
        raise RevisionConflict(args["expected_revision"], state["revision"])
    if not any(key in args for key in ("area","path","movement")):
        raise schema.ValidationError("Supply a path, area or movement")
    result = {"encounter_id": state["encounter_id"], "revision": state["revision"],
              "measurement": "DM-only geometric candidates", "legal_targeting": None}
    if "path" in args:
        path = args["path"]
        schema.fields(path, "path", {"source_token_id", "target_token_id", "source_z_ft", "target_z_ft"}, {"smoke"})
        tokens = [require_record(state["tokens"], path[key], "token", key) for key in ("source_token_id", "target_token_id")]
        source, target = tokens
        points = []
        for token, key in zip(tokens, ("source_z_ft", "target_z_ft")):
            z = path[key]
            schema.number(z, key, -schema.MAX_ELEVATION, schema.MAX_ELEVATION)
            if z < token["absolute_z_ft"] or token.get("height_ft") is not None and z > token["absolute_z_ft"]+token["height_ft"]:
                raise schema.ValidationError("Path endpoint elevation must be within the token's known body")
            points.append((token["x"], token["y"], z))
        start, end = points
        scale = state["arena"]["feet_per_square"]
        result["path"] = {"source_token_id": source["id"], "target_token_id": target["id"],
                          "start": start, "end": end, "geometry": measure_body_geometry(source,target,state["arena"]),
                          "sightline_ft": hypot((end[0]-start[0])*scale,(end[1]-start[1])*scale,end[2]-start[2]),
                          "terrain_contacts": region_contacts(state,start,end), "smoke": None}
        contacts = result["path"]["terrain_contacts"]
        result["path"]["configured_obstructions"] = {
            name: {"intersecting": [c.get("terrain_id",c.get("zone_id")) for c in contacts if c[name] is True and c["contact"] == "intersects_volume"],
                   "uncertain_extent": [c.get("terrain_id",c.get("zone_id")) for c in contacts if c[name] is True and c["contact"] == "unknown_vertical_extent"]}
            for name in ("blocks_sight","blocks_effect")}
        if "smoke" in path:
            result["path"]["smoke"] = smoke_preview(state,start,end,source,target,path["smoke"])
    if "area" in args:
        result["area"] = area_preview(state, args["area"])
    if "movement" in args:
        from . import traversal
        result["movement"] = traversal.preview(state,args["movement"])
    return result
