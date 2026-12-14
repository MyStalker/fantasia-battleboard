"""DM-configured grid-aligned terrain painting, independent of movement rules."""
from copy import deepcopy
from hashlib import sha256

from .. import schema

OP = "paint_mystaria_tiles"
MAX_TILES = 1000


def cells(operation, arena):
    if ("tiles" in operation) == ("rectangle" in operation):
        raise schema.ValidationError("Supply either tiles or a rectangular fill")
    result = set()
    if "rectangle" in operation:
        region = operation["rectangle"]
        schema.fields(region, "tile fill", {"left","top","right","bottom"})
        for key in ("left","right"):
            schema.integer(region[key],key,0,arena["width_squares"])
        for key in ("top","bottom"):
            schema.integer(region[key],key,0,arena["height_squares"])
        width, height=region["right"]-region["left"],region["bottom"]-region["top"]
        if width<1 or height<1 or width*height>MAX_TILES:
            raise schema.ValidationError("Fill must select 1–1000 tiles inside the map")
        return [(x,y) for y in range(region["top"],region["bottom"]) for x in range(region["left"],region["right"])]
    for _,point in schema.items(operation["tiles"],"paint tiles",MAX_TILES):
        if not isinstance(point,list) or len(point)!=2:
            raise schema.ValidationError("Tile uses [column,row]")
        x,y=point
        schema.integer(x,"paint column",0,arena["width_squares"]-1)
        schema.integer(y,"paint row",0,arena["height_squares"]-1)
        if (x,y) in result:
            raise schema.ValidationError("Duplicate paint tile")
        result.add((x,y))
    if not result:
        raise schema.ValidationError("Paint or erase at least one tile")
    return sorted(result,key=lambda p:(p[1],p[0]))


def apply(state,operation,path):
    rule=schema.require_capability(state,"terrain_paint")
    schema.fields(operation,path,{"type","dm_confirmed","layer_id","action"},{"tiles","rectangle","brush"})
    if operation["dm_confirmed"] is not True:
        raise schema.ValidationError("Explicit DM confirmation required for painting")
    layer=operation["layer_id"]
    schema.identifier(layer,"paint layer ID")
    mode=operation["action"]
    if mode not in ("paint","erase") or (mode=="paint") != ("brush" in operation):
        raise schema.ValidationError("Paint requires a brush; erase only removes cells on the named layer")
    selected=cells(operation,state["arena"])
    terrain=state["terrain"]
    slots={(r["x"],r["y"]):r for r in terrain if r.get("paint_layer")==layer}
    if mode=="erase":
        removing={slots[p]["id"] for p in selected if p in slots}
        state["terrain"]=[r for r in terrain if r["id"] not in removing]
        return
    brush=operation["brush"]
    schema.fields(brush,"terrain brush",{"elevation_ft","terrain_properties"},
                  {"color","visibility","height_ft"})
    existing_ids={r["id"] for r in terrain}
    prefix="paint-"+sha256(layer.encode()).hexdigest()[:24]
    additions=sum(p not in slots for p in selected)
    if len(terrain)+additions>1000:
        raise schema.ValidationError("Terrain region limit reached; use fewer painted cells or a larger region")
    painted={}
    for x,y in selected:
        old=slots.get((x,y))
        ident=old["id"] if old else f"{prefix}-{x}-{y}"
        if not old and ident in existing_ids:
            raise schema.ValidationError("Paint tile ID collides with unrelated terrain")
        result={"id":ident,"paint_layer":layer,"x":x,"y":y,"width":1,"height":1,"shape":"rectangle",**deepcopy(brush)}
        schema.validate_terrain(result,path,state["arena"],rule)
        painted[ident]=result
    state["terrain"]=[painted.pop(r["id"],r) for r in terrain]+list(painted.values())
