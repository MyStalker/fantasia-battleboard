"""Private swept-footprint geometry and opt-in DM-configured walking costs.

No category supplies a rule. In particular water has no inferred swim speed,
air supply, attack penalty or damage. Body footprints are axis-aligned boxes.
"""
from copy import deepcopy
from math import hypot

from . import schema, targeting as geo

EPS = 1e-9


def xyz(p):
    return p["x"], p["y"], p["z_ft"]


def horizontal(a, b, region, w=0, h=0):
    """Exact closed contact interval for a swept rectangle vs box or disk."""
    l, t, r, d = geo.bounds(region)
    if region.get("shape") != "circle":
        return geo.box_path(a, b, (l-w, t-h, r+w, d+h))
    x, y, radius = (l+r)/2, (t+d)/2, (r-l)/2
    # Minkowski sum of disk and footprint: two strips plus four corner disks.
    parts = [geo.box_path(a, b, (x-w-radius,y-h,x+w+radius,y+h)),
             geo.box_path(a, b, (x-w,y-h-radius,x+w,y+h+radius))]
    parts += [geo.circle_path(a,b,(x+dx,y+dy),radius)
              for dx in (-w,w) for dy in (-h,h)]
    hits = [p for p in parts if p is not None]
    return (min(p[0] for p in hits),max(p[1] for p in hits)) if hits else None


def at(a,b,t):
    return tuple(x+(y-x)*t for x,y in zip(a,b))


def interior(p, region, w, h):
    l,t,r,d = geo.bounds(region)
    x,y = p[:2]
    if region.get("shape") == "circle":
        cx,cy = (l+r)/2,(t+d)/2
        return hypot(max(0,abs(cx-x)-w),max(0,abs(cy-y)-h)) < (r-l)/2-EPS
    return l-w+EPS < x < r+w-EPS and t-h+EPS < y < d+h-EPS


def layer(region):
    props = region.get("terrain_properties", {})
    high = region["elevation_ft"]
    if region.get("mystaria_medium",{}).get("phase") in ("hot_ash","cold_ash"):
        return "ash_surface",high,high
    if props.get("category") in schema.WATER_CATEGORIES:
        depth = props.get("water_depth_ft")
        return ("water", high-depth if depth is not None else None, high)
    height = region.get("height_ft")
    if height is not None:
        return "volume", high, high+height
    return "surface_or_unknown", high, None


def contact(a,b,region,w,h,height):
    """Classify true overlap, boundary-only contact or unknown extent."""
    span = horizontal(a,b,region,w,h)
    if span is None:
        return None
    kind, low, high = layer(region)
    if kind == "ash_surface":
        # Ash is an actual surface rather than an inferred solid wall.
        # Airborne paths at other elevations do not contact it.
        span=geo.intersect(span,geo.interval(a[2],b[2],low,low))
        if span is None:
            return None
        if not interior(at(a,b,sum(span)/2),region,w,h) or (span[1]-span[0]<EPS and a!=b):
            return "boundary_only",span
        return "configured_surface",span
    if kind == "surface_or_unknown":
        # Without height, do not invent a solid volume or presume clearance.
        # A specifically configured traversable surface at base level may
        # supply a walking cost; any other elevation needs a DM ruling.
        p = region.get("terrain_properties",{})
        if a[2] == b[2] == low and p.get("traversable") is True:
            label = "configured_surface"
        else:
            label = "unknown_vertical_extent"
        if not interior(at(a,b,sum(span)/2),region,w,h):
            return "boundary_only", span
        return label,span
    # A known water surface can rule out creatures wholly above it even when
    # depth is unknown. Likewise a known base is enough for a body above it.
    if high is not None:
        span = geo.intersect(span,geo.interval(a[2],b[2],-float("inf"),high))
    if span is None:
        return None
    if low is not None and height is not None:
        span = geo.intersect(span,geo.interval(a[2],b[2],low-height,float("inf")))
    if span is None:
        return None
    mid = at(a,b,sum(span)/2)
    if not interior(mid,region,w,h) or mid[2] >= high-EPS or (height is not None and low is not None and mid[2]+height <= low+EPS):
        return "boundary_only",span
    if low is None or height is None:
        return "unknown_vertical_extent",span
    return ("water_overlap" if kind=="water" else "volume_overlap"),span


def water_position(p, region, w,h,height):
    """Relationship to actual fluid, not an inferred breathing capability."""
    if not interior(p,region,w,h):
        return None
    _,bed,surface = layer(region)
    if p[2] >= surface:
        relation = "at_surface" if p[2] == surface else "above_surface"
    elif bed is None:
        relation = "unknown_bed"
    elif height is None:
        relation = "unknown_body_height"
    elif p[2]+height <= bed:
        relation = "below_bed"
    elif p[2] < bed:
        relation = "intersects_bed"
    elif p[2]+height <= surface:
        relation = "submerged_vertical_extent"
    else:
        relation = "partly_immersed_vertical_extent"
    l,t,r,d = geo.bounds(region)
    x,y = p[:2]
    if region.get("shape") == "circle":
        contained = all(hypot(cx-(l+r)/2,cy-(t+d)/2) <= (r-l)/2+EPS
                        for cx in (x-w,x+w) for cy in (y-h,y+h))
    else:
        contained = l<=x-w+EPS and x+w<=r+EPS and t<=y-h+EPS and y+h<=d+EPS
    return {"relation":relation,"entire_footprint_in_water_region":contained,
            "surface_ft":surface,"bed_ft":bed}


def report(state, token, points, mode, support=None):
    """Geometry for an ordered path. Teleport checks destination only."""
    w,h = token["footprint"]["w"]/2,token["footprint"]["h"]/2
    height = token.get("height_ft")
    xyz_points = [xyz(p) for p in points]
    segments = list(zip(xyz_points,xyz_points[1:]))
    if mode == "teleport":
        segments = [(xyz_points[-1],xyz_points[-1])]
    contacts, water, blockers, review, exposures = [],[],[],[],[]
    terrain = [("terrain",r) for r in state["terrain"]]+[("zone",r) for r in state.get("mystaria_zones",[])]
    for kind,r in terrain:
        props = r.get("terrain_properties",{})
        category = props.get("category","ordinary")
        key = kind+"_id"
        spans = []
        for i,(a,b) in enumerate(segments):
            hit = contact(a,b,r,w,h,height)
            if hit:
                label,span = hit
                spans.append({"segment":i+1,"contact":label,"from_fraction":round(span[0],9),"to_fraction":round(span[1],9)})
        if category in schema.WATER_CATEGORIES:
            start = water_position(xyz_points[0],r,w,h,height)
            end = water_position(xyz_points[-1],r,w,h,height)
            if start or end:
                water.append({key:r["id"],"start":start,"destination":end})
        if not spans:
            continue
        record = {key:r["id"],"category":category,"segments":spans,
                  "traversable":props.get("traversable"),"required_modes":props.get("required_modes",[]),
                  "movement_cost_multiplier":props.get("movement_cost_multiplier"),
                  "hazard":props.get("hazard"),"cover":props.get("cover")}
        if "mystaria_medium" in r:
            record["medium_phase"]=r["mystaria_medium"]["phase"]
        contacts.append(record)
        labels = {s["contact"] for s in spans}
        if labels == {"boundary_only"}:
            continue
        tag = f"{kind}:{r['id']}"
        definite = bool(labels & {"volume_overlap","water_overlap","configured_surface"})
        if props.get("traversable") is False or (props.get("required_modes") and mode not in props["required_modes"]):
            (blockers if definite else review).append(tag+": configured traversal restriction")
        if "unknown_vertical_extent" in labels:
            review.append(tag+": unknown physical extent")
        if category in schema.WATER_CATEGORIES:
            review.append(tag+": water movement/ability requires DM ruling")
        if r.get("mystaria_medium",{}).get("phase")=="hot_ash":
            # Known double walking cost is independent of the separately
            # reviewed once-per-victim-turn Burning exposure.
            exposures.append(tag+": Hot Ash; confirm actual exposure and eligible Power separately")
        elif props.get("hazard"):
            review.append(tag+": configured hazard")
    bodies=[]
    for other in state["tokens"]:
        if other["id"] == token["id"]:
            continue
        l,t,r,b = geo.box(other)
        region={"x":l,"y":t,"width":r-l,"height":b-t,"elevation_ft":other["absolute_z_ft"]}
        if other.get("height_ft") is not None:
            region["height_ft"]=other["height_ft"]
        hits=[]
        for i,(a,c) in enumerate(segments):
            # Unknown other height still excludes a mover wholly below the
            # other base; known zero height is geometric boundary only.
            if other.get("height_ft") is None and height is not None and max(a[2],c[2])+height<=other["absolute_z_ft"]:
                continue
            hit=contact(a,c,region,w,h,height)
            if hit and hit[0]!="boundary_only":
                hits.append({"segment":i+1,"contact":hit[0]})
        if hits:
            bodies.append({"token_id":other["id"],"segments":hits})
            review.append("token:"+other["id"]+": possible physical occupancy; control and passage adjudicated separately")
    if support in ("wading","water_surface","swimming","submerged"):
        destinations = [w["destination"] for w in water if w["destination"] is not None]
        if not destinations:
            review.append("Water support selected but no mapped fluid region at destination")
        elif support == "submerged" and not any(d["relation"]=="submerged_vertical_extent" and d["entire_footprint_in_water_region"] for d in destinations):
            review.append("Submerged support not established by known fluid/body dimensions")
    if mode in ("swim","climb","fly"):
        review.append("Special movement capability and cost require DM review")
    return {"mode":mode,"destination_support":support,"terrain_contacts":contacts,"water_positions":water,
            "body_contacts":bodies,"configured_restrictions":blockers,"review_required":review,"exposure_review_required":exposures,
            "legal_movement":None,"teleport_destination_only":mode=="teleport"}


def configured_walk_cost(state, token, points, mode, support, assessment):
    """Opt-in table ruling: integrate configured surface multipliers over
    center/base travel distance; same-factor overlaps count once; conflicting
    layers, special movement, hazards, body contact, or unknowns fail closed.
    """
    if (mode!="walk" or token.get("support") not in ("ground","terrain") or support not in ("ground","terrain")
            or any(p["z_ft"]!=points[0]["z_ft"] for p in points)
            or token.get("conditions") or token.get("mystaria_statuses")
            or assessment["configured_restrictions"] or assessment["review_required"]):
        return None
    by_id={r["id"]:r for r in state["terrain"]}
    surfaces=[]
    for entry in assessment["terrain_contacts"]:
        if all(s["contact"]=="boundary_only" for s in entry["segments"]):
            continue
        if ("zone_id" in entry or entry["traversable"] is not True or entry["movement_cost_multiplier"] is None
                or any(s["contact"] not in ("configured_surface","boundary_only") for s in entry["segments"])):
            return None
        surfaces.append((by_id[entry["terrain_id"]],entry["movement_cost_multiplier"]))
    total=0.0
    scale=state["arena"]["feet_per_square"]
    for a,b in zip(map(xyz,points),map(xyz,points[1:])):
        intervals=[]
        for surface,factor in surfaces:
            i=horizontal(a,b,surface)
            if i is not None and i[1]-i[0]>EPS:
                if not interior(at(a,b,sum(i)/2),surface,0,0):
                    # A path along a boundary has no approved cost precedence.
                    return None
                intervals.append((*i,factor))
        cuts=sorted({0,1,*(v for i in intervals for v in i[:2])})
        for l,r in zip(cuts,cuts[1:]):
            factors={f for lo,hi,f in intervals if lo < (l+r)/2 < hi}
            if len(factors)>1:
                return None
            total+=hypot(b[0]-a[0],b[1]-a[1])*scale*(r-l)*(next(iter(factors)) if factors else 1)
    return total


def preview(state, args):
    from .rulesets import movement
    schema.fields(args,"movement preview",{"token_id","path","mode"},{"support"})
    token=movement.token_for(state,args["token_id"],on_turn=False)
    if args["mode"] not in ("walk","fly","swim","climb","forced","teleport"):
        raise schema.ValidationError("Unknown movement mode")
    points=[{"x":token["x"],"y":token["y"],"z_ft":token["absolute_z_ft"]}]
    candidate=deepcopy(token)
    for i,p in schema.items(args["path"],"waypoints",movement.MAX_WAYPOINTS):
        movement.validate_point(p,f"waypoint[{i}]")
        if p==points[-1]:
            raise schema.ValidationError("Waypoints must change position")
        candidate.update(x=p["x"],y=p["y"],absolute_z_ft=p["z_ft"])
        schema.validate_token(candidate,"waypoint",state["arena"],state["assets"])
        points.append(p)
    if len(points)<2:
        raise schema.ValidationError("Supply at least one destination")
    support=args.get("support",token.get("support"))
    candidate["support"]=support
    schema.validate_token(candidate,"destination",state["arena"],state["assets"])
    result=report(state,token,points,args["mode"],support)
    result["geometric_ft"]=sum(movement.segment_distance(a,b,state["arena"]["feet_per_square"]) for a,b in zip(points,points[1:]))
    result["configured_walk_cost_ft"]=configured_walk_cost(state,token,points,args["mode"],support,result)
    return result
