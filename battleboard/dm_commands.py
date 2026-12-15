"""Encounter-scoped remote DM commands using the editor's validation and save path."""

import hashlib
import json
from pathlib import Path

from . import schema
from .dice import RollLog
from .initiative import initiative_order
from .images import MAX_BYTES, describe_png
from .operations import require_record
from .rulesets.movement import OP_TYPES as MOVEMENT_OPS, summary as movement_summary
from .rulesets.resources import OP_TYPES as RESOURCE_OPS
from .rulesets.actions import OP_TYPES as ACTION_OPS, summary as action_summary
from .rulesets.direct_attack import OP as DIRECT_ATTACK
from .rulesets.maneuvers import OP as MANEUVER
from .rulesets.statuses import OP_TYPES as STATUS_OPS
from .rulesets.named_status import OP as NAMED_EFFECT
from .png_backup import MAX_BACKUP_PNG
from .character_import import OP as CHARACTER_IMPORT, RECONCILE as CHARACTER_RECONCILE
from .rulesets.zones import OP_TYPES as ZONE_OPS
from .rulesets.terrain_paint import OP as PAINT_OP
from .rulesets.recovery import OP_TYPES as RECOVERY_OPS
from .rulesets.burial import OP_TYPES as BURIAL_OPS
from .rulesets.environment import OP as IMPACT_OP
from .rulesets.medium import OP as MEDIUM_OP
from .rulesets.advanced_status import OP as ADVANCED_STATUS_OP, summary as advanced_summary
from .rulesets.toxicity import OP as TOXICITY_OP
from .rulesets.hex_status import OP as HEX_OP
from .rulesets.psychic_status import OP as PSYCHIC_OP
from .rulesets.exception_summary import summary as exception_summary


OPERATIONS = frozenset({
    "add_token", "remove_token", "move_token", "set_token_properties", "adjust_hp",
    "set_arena", "put_terrain", "remove_terrain", "put_effect", "remove_effect", "set_combat",
    "clear_movement",
}) | MOVEMENT_OPS | RESOURCE_OPS | ACTION_OPS | STATUS_OPS | ZONE_OPS | RECOVERY_OPS | BURIAL_OPS | {IMPACT_OP, MEDIUM_OP, ADVANCED_STATUS_OP, TOXICITY_OP, HEX_OP, PSYCHIC_OP, DIRECT_ATTACK, MANEUVER, NAMED_EFFECT, CHARACTER_IMPORT, CHARACTER_RECONCILE, PAINT_OP}


def advance_combat(state):
    combat = state["combat"]
    order = [token["id"] for token in initiative_order(state)]
    if not order:
        raise schema.ValidationError("Set initiative before advancing combat")
    turn = combat["turn_token_id"]
    index = order.index(turn) + 1 if turn in order else 0
    return {**combat, "round": (combat["round"] or 1) + (index == len(order)),
            "turn_token_id": order[index % len(order)]}


def approved(args):
    if args.get("dm_confirmed") is not True:
        raise schema.ValidationError("Explicit DM approval is required")


def input_png(save_path, name, *, backup=False):
    if not isinstance(name, str) or Path(name).name != name or ":" in name or not name.lower().endswith(".png"):
        raise schema.ValidationError("Give a PNG filename from the Battleboard inbox")
    inbox = (save_path.parent / "inbox").resolve()
    path = (inbox / name).resolve()
    if path.parent != inbox:
        raise schema.ValidationError("The PNG must be in the Battleboard inbox")
    limit = MAX_BACKUP_PNG if backup else MAX_BYTES
    with path.open("rb") as file:
        raw = file.read(limit + 1)
    if len(raw) > limit:
        raise schema.ValidationError("The PNG exceeds the size limit")
    return raw


def review(state, proposed):
    changes = {}
    for field in ("tokens", "terrain", "effects") + (("mystaria_zones",) if "mystaria_zones" in state or "mystaria_zones" in proposed else ()):
        before = {item["id"]: item for item in state.get(field, [])}
        after = {item["id"]: item for item in proposed.get(field, [])}
        changes[field] = [{"id": key, "before": before.get(key), "after": after.get(key)}
                          for key in dict.fromkeys([*before, *after]) if before.get(key) != after.get(key)]
    for field in ("arena", "combat"):
        if state[field] != proposed[field]:
            changes[field] = {"before": state[field], "after": proposed[field]}
    if state.get("mystaria_resource_log") != proposed.get("mystaria_resource_log"):
        old = state.get("mystaria_resource_log", [])
        new = proposed.get("mystaria_resource_log", [])
        overlap = next((n for n in range(min(len(old), len(new)), 0, -1) if old[-n:] == new[:n]), 0)
        changes["resource_events"] = new[overlap:]
    if state.get("mystaria_movement") != proposed.get("mystaria_movement"):
        changes["mystaria_movement"] = {"before": movement_summary(state), "after": movement_summary(proposed)}
    if state.get("mystaria_actions") != proposed.get("mystaria_actions"):
        old = state.get("mystaria_actions", {}).get("next_event", 1)
        changes["mystaria_actions"] = {"before": action_summary(state), "after": action_summary(proposed),
                                      "events": [e for e in proposed.get("mystaria_actions", {}).get("events", []) if e["sequence"] >= old]}
    def reaction_records(snapshot):
        return {(turn["round"], turn["token_id"], action["id"]): action["reaction"]
                for turn in snapshot.get("mystaria_actions", {}).get("turns", [])
                for action in turn["actions"] if "reaction" in action}
    old_reactions, new_reactions = reaction_records(state), reaction_records(proposed)
    if old_reactions != new_reactions:
        changes["prepared_reactions"] = [
            {"preparation_round": key[0], "defender_token_id": key[1], "preparation_action_id": key[2],
             "before": old_reactions.get(key), "after": new_reactions.get(key)}
            for key in dict.fromkeys([*old_reactions, *new_reactions]) if old_reactions.get(key) != new_reactions.get(key)]
    for log, group in (("mystaria_attack_log", "direct_attacks"), ("mystaria_maneuver_log", "maneuvers"),
                       ("mystaria_status_log", "status_events"), ("mystaria_turn_effect_log", "turn_effects"),
                       ("mystaria_recovery_log", "recovery_events"), ("mystaria_impact_log", "environmental_impacts"), ("mystaria_medium_log", "medium_events"), ("mystaria_toxicity_log","toxicity_events"), ("mystaria_hex_log","hex_events"), ("mystaria_psychic_log","psychic_events")):
        old_log, new_log = state.get(log, []), proposed.get(log, [])
        if old_log != new_log:
            previous = old_log[-1]["sequence"] if old_log else 0
            changes[group] = [e for e in new_log if e["sequence"] > previous]
    old_advanced={t["id"]:d for t in state["tokens"] if (d:=advanced_summary(t,state)) is not None}
    new_advanced={t["id"]:d for t in proposed["tokens"] if (d:=advanced_summary(t,proposed)) is not None}
    if old_advanced!=new_advanced:changes["advanced_statuses"]=[{"token_id":k,"before":old_advanced.get(k),"after":new_advanced.get(k)} for k in dict.fromkeys([*old_advanced,*new_advanced]) if old_advanced.get(k)!=new_advanced.get(k)]
    old_ex={t["id"]:d for t in state["tokens"] if (d:=exception_summary(t)) is not None}
    new_ex={t["id"]:d for t in proposed["tokens"] if (d:=exception_summary(t)) is not None}
    if old_ex!=new_ex:changes["status_exceptions"]=[{"token_id":k,"before":old_ex.get(k),"after":new_ex.get(k)} for k in dict.fromkeys([*old_ex,*new_ex]) if old_ex.get(k)!=new_ex.get(k)]
    if state.get("mystaria_npc_plan") != proposed.get("mystaria_npc_plan"):
        from .npc_plan import checkpoint_summary
        changes["npc_plan"] = {"before": checkpoint_summary(state.get("mystaria_npc_plan")),
                               "after": checkpoint_summary(proposed.get("mystaria_npc_plan"))}
    return changes


def submit(engine, save_path, encounter, args, *, turn=False, artwork=None):
    common = {"request_id", "expected_revision", "operations"}
    schema.fields(args, "DM command", common | ({"actor_token_id"} if turn else set()),
                  {"preview_only", "dm_confirmed", "advance", "attack"} if turn
                  else {"preview_only", "dm_confirmed", "area", "art", "preview_digest"})
    request_id = args["request_id"]
    schema.encounter_id(request_id, "request_id")
    for name in ("preview_only", "dm_confirmed", "advance"):
        if type(args.get(name, False)) is not bool:
            raise schema.ValidationError(f"{name}: expected a boolean")
    preview = args.get("preview_only", False)
    if not preview:
        approved(args)
    operations = []
    for _, operation in schema.items(args["operations"], "operations", 40):
        if not isinstance(operation, dict) or not isinstance(operation.get("type"), str) or operation["type"] not in OPERATIONS:
            raise schema.ValidationError("Unsupported remote operation")
        if operation["type"] in ("set_token_properties", "set_combat", "adjust_hp") or operation["type"] in (MOVEMENT_OPS | RESOURCE_OPS | ACTION_OPS | STATUS_OPS | ZONE_OPS | RECOVERY_OPS | BURIAL_OPS | {IMPACT_OP, MEDIUM_OP, ADVANCED_STATUS_OP, TOXICITY_OP, HEX_OP, PSYCHIC_OP, DIRECT_ATTACK, MANEUVER, NAMED_EFFECT, CHARACTER_IMPORT, CHARACTER_RECONCILE, PAINT_OP}):
            operation = {**operation, "dm_confirmed": True}
        operations.append(operation)
    digest = hashlib.sha256(json.dumps([turn, args], sort_keys=True).encode()).hexdigest()
    command = {"request_id": f"bridge-{request_id}", "encounter_id": encounter,
               "expected_revision": args["expected_revision"], "operations": operations}
    with engine._lock:
        state = engine.snapshot()
        if turn:
            schema.require_capability(state, "pf1e_turn")
        if encounter != state["encounter_id"]:
            raise schema.ValidationError("The bridge is serving a different encounter")
        log = RollLog(save_path, encounter)
        for entry in reversed(engine.request_history()):
            if not preview and entry.get("request_id") == command["request_id"]:
                if digest != entry.get("bridge_digest"):
                    raise schema.ValidationError("Request ID already identifies a different command")
                result = {"status": "applied", "applied_revision": entry["revision"], "request_id": request_id}
                journal = engine.journal_receipt(command["request_id"])
                if journal and "changes" in journal:
                    result["changes"] = journal["changes"]
                if "attack" in args:
                    result["attack"] = log.receipt(request_id)
                return result
        engine._current_at(args["expected_revision"])
        if turn:
            actor = require_record(state["tokens"], args["actor_token_id"], "token", "actor_token_id")
            if (actor.get("kind") == "object" or actor.get("out_of_combat") or actor.get("player_character")
                    or state["combat"]["turn_token_id"] not in (None, actor["id"])):
                raise schema.ValidationError("The actor must be an eligible NPC on the current turn")
            if any(op["type"] in {"set_combat", "remove_token"} for op in operations):
                raise schema.ValidationError("Use advance to advance combat and edit_encounter to remove tokens")
        if "area" in args:
            area = args["area"]
            schema.fields(area, "area", {"left", "top", "right", "bottom"})
            for edge in area:
                schema.number(area[edge], edge, 0, schema.MAX_SQUARES)
            if area["left"] >= area["right"] or area["top"] >= area["bottom"]:
                raise schema.ValidationError("Area needs positive width and height")
            operations.extend({"type": "remove_token", "token_id": token["id"]} for token in state["tokens"]
                              if area["left"] <= token["x"] < area["right"]
                              and area["top"] <= token["y"] < area["bottom"])
        art = args.get("art")
        if "art" in args:
            schema.fields(art, "art", {"filename", "kind"}, {"player_visible"})
            if artwork is None or art["kind"] not in ("portrait", "background", "side-map"):
                raise schema.ValidationError("Choose portrait, background, or side-map artwork")
            if type(art.get("player_visible", False)) is not bool:
                raise schema.ValidationError("player_visible: expected a boolean")
            raw = input_png(save_path, art["filename"])
            asset_id, asset = describe_png(raw, art["kind"])
            asset = state["assets"].get(asset_id, asset)
            if "player_visible" in art:
                asset = {**asset, "visibility": {"asset": "player" if art["player_visible"] else "dm"}}
            operations.insert(0, {"type": "put_asset", "asset_id": asset_id,
                                  "asset": asset})
        if not operations and not (turn and ("attack" in args or args.get("advance"))):
            raise schema.ValidationError("Supply at least one operation, attack, or turn advance")
        receipt = None
        if "attack" in args:
            attack = args["attack"]
            schema.fields(attack, "turn attack", {"target_token_id", "roll"})
            target = require_record(state["tokens"], attack["target_token_id"], "token", "target_token_id")
            damage = {"type": "adjust_hp", "token_id": target["id"], "delta": 0, "dm_confirmed": True}
            operations.append(damage)
        proposed = state
        if operations:
            proposed = engine.submit({**command, "preview_only": True})
        if args.get("advance"):
            operations.append({"type": "set_combat", "combat": advance_combat(proposed), "dm_confirmed": True})
            proposed = engine.submit({**command, "preview_only": True})
        if "attack" in args:
            # Validate all attack fields with a fixed miss before any random draws or edits.
            schema.ruleset_for(state).attack(attack["roll"], lambda _: 0)
        review_required = "area" in args or art or any(op["type"] in (MOVEMENT_OPS | RESOURCE_OPS | ACTION_OPS | STATUS_OPS | ZONE_OPS | RECOVERY_OPS | BURIAL_OPS | {IMPACT_OP, MEDIUM_OP, ADVANCED_STATUS_OP, TOXICITY_OP, HEX_OP, PSYCHIC_OP, DIRECT_ATTACK, MANEUVER, NAMED_EFFECT, CHARACTER_IMPORT, CHARACTER_RECONCILE, PAINT_OP}) for op in operations) or sum(op["type"] == "remove_token" for op in operations) > 1
        if schema.ruleset_for(state).ID == "mystaria" and any(op["type"] == "set_combat" for op in operations):
            review_required = True
        if review_required:
            reviewed = {k: v for k, v in args.items() if k not in ("preview_only", "dm_confirmed", "preview_digest")}
            preview_digest = hashlib.sha256(json.dumps(
                [encounter, reviewed, asset_id if art else None], sort_keys=True
            ).encode()).hexdigest()
            if not preview and args.get("preview_digest") != preview_digest:
                raise schema.ValidationError("Preview this change first and include the returned preview_digest")
        if preview:
            return {"status": "preview", "revision": state["revision"], "changes": review(state, proposed),
                    **({"asset_id": asset_id} if art else {}),
                    **({"preview_digest": preview_digest} if review_required else {}),
                    **({"planned_attack": args["attack"]} if "attack" in args else {})}
        if art:
            artwork.save(raw, art["kind"])
        if "attack" in args:
            receipt = log.record("attack", {"request_id": request_id, "arguments": attack["roll"]},
                                 "ChatGPT", context=digest, attack_resolver=schema.ruleset_for(state).attack)
            damage["delta"] = -receipt["result"]["total_damage"]
        updated = engine.submit(command, bridge_digest=digest)
        return {"status": "applied", "applied_revision": updated["revision"], "request_id": request_id,
                "changes": review(state, updated), **({"asset_id": asset_id} if art else {}),
                **({"attack": receipt} if receipt else {})}
