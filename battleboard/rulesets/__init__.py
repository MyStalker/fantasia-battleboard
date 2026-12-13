"""Closed ruleset registry. No fallback from an unknown ID/version."""
from types import MappingProxyType

from . import mystaria, pathfinder

RULESETS = MappingProxyType({rule.ID: rule for rule in (pathfinder, mystaria)})
DEFAULT_NEW_RULESET = mystaria.ID
LEGACY_RULESET = pathfinder.ID


def metadata(rule):
    return {"id": rule.ID, "version": rule.VERSION}


def capabilities(rule):
    return {"id": rule.ID, "version": rule.VERSION, "label": rule.LABEL,
            "capabilities": sorted(rule.CAPABILITIES),
            "manual_only": rule.ID == mystaria.ID}
