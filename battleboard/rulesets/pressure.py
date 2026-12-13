"""Apply DM-adjudicated net Pressure to evasive defense and Reflex."""
from .. import schema
from .resources import MAX_RESOURCE

FIELDS = {"net_pressure", "reflex"}


def defense_context(inputs):
    """Return adjusted Agility and a receipt when net Pressure was supplied."""
    agility = inputs["agility"]
    if "net_pressure" not in inputs:
        if "reflex" in inputs:
            raise schema.ValidationError("Supply net Pressure, including explicit zero, for a Reflex preview")
        return agility, None
    net = inputs["net_pressure"]
    schema.integer(net, "net Pressure Points", 0, MAX_RESOURCE)
    reflex = inputs.get("reflex")
    if reflex is not None:
        schema.number(reflex, "Reflex before Pressure", -MAX_RESOURCE, MAX_RESOURCE)
    effective = min(3, net)
    penalty = -2 * effective
    adjusted = agility + penalty
    return adjusted, {"net": net, "effective": effective, "penalty": penalty, "trapped": effective == 3,
                      "agility_before": agility, "agility_after": adjusted, "reflex_before": reflex,
                      "reflex_after": reflex + penalty if reflex is not None else None}
