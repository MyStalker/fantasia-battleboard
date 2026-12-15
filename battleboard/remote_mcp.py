"""Expose a single opted-in Battleboard encounter to OpenAI Secure MCP Tunnel over stdio."""

import argparse
import http.client
import json
import sys
from argparse import Namespace
from base64 import b64encode
from pathlib import Path
from uuid import uuid4
from urllib.parse import urlencode

from . import schema
from .dice import ENERGY, PHYSICAL
from .bridge_client import export_player_png, render_board, request
from .move_bridge import DEFAULT_BRIDGE_PORT, BridgeError, read_bridge_key
from .storage import SaveError, reject_constant, replace_file, unique_object


PROTOCOLS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
MAX_MESSAGE_BYTES = 32 * 1024
UUID_SCHEMA = {"type": "string", "format": "uuid"}
EDIT_ARGUMENTS = {
    "request_id": {**UUID_SCHEMA, "description": "A UUID for this edit. Reuse it for an identical retry."},
    "expected_revision": {"type": "integer", "minimum": 0, "maximum": schema.MAX_REVISION},
}
COORDINATE = {"type": "number", "minimum": 0, "maximum": schema.MAX_SQUARES}
TOKEN_ARGUMENTS = {
    **EDIT_ARGUMENTS,
    "token_id": {"type": "string", "description": "Exact token ID returned by read_board."},
}
MOVE_ARGUMENTS = {**TOKEN_ARGUMENTS, "x": COORDINATE, "y": COORDINATE}
RANGE_ARGUMENTS = {key: TOKEN_ARGUMENTS["token_id"] for key in ("source_token_id", "target_token_id")}
KIND_ARGUMENTS = {**TOKEN_ARGUMENTS, "kind": {"type": "string", "enum": list(schema.TOKEN_KINDS)}}
HIDE_NAME = {"type": "boolean", "description": "Hide the object's name on both the DM and player maps."}
OBJECT_NAME_ARGUMENTS = {**TOKEN_ARGUMENTS, "hide_name": HIDE_NAME}
OUT_OF_COMBAT_ARGUMENTS = {**TOKEN_ARGUMENTS, "out_of_combat": {
    "type": "boolean", "description": "True to mark the token out of combat with a red X. False to restore it.",
}}
TOKEN_UPDATE_TOOLS = {
    "set_token_kind": ("kind", KIND_ARGUMENTS),
    "set_object_name_hidden": ("hide_name", OBJECT_NAME_ARGUMENTS),
    "set_token_out_of_combat": ("out_of_combat", OUT_OF_COMBAT_ARGUMENTS),
}
OBJECT_ARGUMENTS = {
    **EDIT_ARGUMENTS,
    "token_id": {"type": "string", "description": "A new token ID. Use a fresh UUID."},
    "name": {"type": "string", "minLength": 1, "maxLength": 160},
    "x": COORDINATE,
    "y": COORDINATE,
    "hide_name": HIDE_NAME,
}


RECAP_ARGUMENTS = {
    "cadence": {"type": "string", "enum": ["turn", "round"]},
    "round": {"type": "integer", "minimum": 1, "description": "Recap round number. Omit for the entire combat."},
    "view": {"type": "string", "enum": ["overhead", "side"]},
}


def tool(name, description, properties, *, read_only, optional=(), idempotent=True):
    return {
        "name": name,
        "description": description,
        "inputSchema": {
            "type": "object", "properties": properties, "required": [key for key in properties if key not in optional],
            "additionalProperties": False,
        },
        "annotations": {
            "readOnlyHint": read_only, "destructiveHint": False, "idempotentHint": idempotent, "openWorldHint": False,
        },
    }


PREVIEW_URI = "ui://battleboard/preview.html"
PLAYER_PNG_URI = "ui://battleboard/player-png-v3.html"
PLAYER_PNG_LIMIT = 5 * 1024 * 1024
PREVIEW_MIME = "text/html;profile=mcp-app"
PREVIEW_RESOURCE = {"uri": PREVIEW_URI, "name": "Battleboard preview", "mimeType": PREVIEW_MIME}
PLAYER_PNG_RESOURCE = {"uri": PLAYER_PNG_URI, "name": "Player map PNG", "mimeType": PREVIEW_MIME}

PRESET_KIND = {"type": "string", "enum": ["token", "encounter"]}
PRESET_FOLDER = {"type": "string", "description": "Folder name from list_saved_presets. Omit for the root folder."}
PRESET_ARGUMENTS = {"kind": PRESET_KIND, "folder": PRESET_FOLDER}
PRESET_TOOLS = {
    "list_saved_presets": "/bridge/presets/list",
    "export_saved_preset": "/bridge/presets/save",
    "import_saved_preset": "/bridge/presets/load",
    "preview_burst": "/bridge/hypothetical",
    "clear_hypothetical": "/bridge/hypothetical",
}

DICE_ROLL = {"type": "string", "description": "Dice formula, such as 1d2, 2d6+5, 1d100 or d%."}
ROLL_LABEL = {"type": "string", "maxLength": 160}
INTEGER = {"type": "integer"}
BOOLEAN = {"type": "boolean"}
DICE_ROUTES = {"roll_dice": "/bridge/dice", "resolve_attack": "/bridge/dice/attack"}
DM_ROUTES = {"read_dm_state": "state", "edit_encounter": "edit", "run_combat_turn": "turn",
             "undo_encounter": "undo", "redo_encounter": "redo", "read_roll_log": "roll-log",
             "recover_encounter_png": "recover", "preview_mystaria_targeting": "targeting", "execute_mystaria_npc_sequence": "npc-sequence", "execute_mystaria_npc_plan": "npc-plan", "read_mystaria_events": "events", "mystaria_handoff": "handoff",
             "mystaria_handoff_publication": "handoff-publication",
             "record_mystaria_handoff_publication": "handoff-publication-receipt"}
DM_APPROVAL = {"type": "boolean", "description": "True only after explicit DM approval of the proposed change."}
DM_BATCH = {
    **EDIT_ARGUMENTS, "dm_confirmed": DM_APPROVAL,
    "preview_only": {"type": "boolean", "description": "Validate and show changes without saving or rolling."},
    "operations": {"type": "array", "maxItems": 40, "items": {
        "type": "object", "required": ["type"], "properties": {"type": {"type": "string"}},
        "description": "Editor operation, including its fields as described by edit_encounter.",
    }},
}
HISTORY_ARGUMENTS = {"expected_revision": EDIT_ARGUMENTS["expected_revision"], "dm_confirmed": DM_APPROVAL,
                     "steps": {"type": "integer", "minimum": 1, "maximum": 30}}


TOOLS = [
    tool("roll_dice", "Roll and record a batch on this encounter after DM approval. Reuse the request UUID "
         "and identical arguments after a timeout to retrieve the original rolls.",
         {"request_id": UUID_SCHEMA, "rolls": {"type": "array", "minItems": 1, "maxItems": 20, "items": {
             "type": "object", "properties": {"formula": DICE_ROLL, "label": ROLL_LABEL},
             "required": ["formula"], "additionalProperties": False}}},
         read_only=False),
    tool("resolve_attack", "After DM approval, resolve one Pathfinder 1e attack with verified sheet inputs. "
         "Roll confirmation only on a threat and damage only on a hit. Log the result without changing HP. "
         "Supply the applicable DR amount and whether this attack bypasses it. Reuse the request UUID "
         "and identical arguments on retry.",
         {"request_id": UUID_SCHEMA, "label": ROLL_LABEL, "attack_bonus": INTEGER, "ac": INTEGER,
          "threat_min": {**INTEGER, "default": 20}, "critical_multiplier": {**INTEGER, "enum": [2, 3, 4]},
          "confirmation_bonus": {**INTEGER, "description": "Extra modifier for confirmation only."},
          "critical_immune": BOOLEAN, "damage_reduction": INTEGER, "bypasses_dr": BOOLEAN,
          "resistance": {"type": "object", "properties": {name: INTEGER for name in ENERGY},
                         "additionalProperties": False},
          "vulnerable": {"type": "array", "items": {"type": "string", "enum": list(ENERGY)}},
          "save": {"type": "object", "description": "Optional saving throw for half damage.",
                   "properties": {"bonus": INTEGER, "dc": INTEGER},
                   "required": ["bonus", "dc"], "additionalProperties": False},
          "damage": {"type": "array", "minItems": 1, "maxItems": 12, "items": {
              "type": "object", "properties": {
                  "formula": DICE_ROLL, "type": {"type": "string", "enum": [*PHYSICAL, *ENERGY, "untyped"]},
                  "multiplied_on_crit": {**BOOLEAN, "description": "False for precision and extra damage dice."}},
              "required": ["formula", "type", "multiplied_on_crit"], "additionalProperties": False}}},
         read_only=False, optional=("label", "threat_min", "critical_multiplier", "confirmation_bonus",
                                    "critical_immune", "damage_reduction", "bypasses_dr", "resistance",
                                    "vulnerable", "save")),
    tool("list_saved_presets", "Browse saved Battleboard token or encounter folders and find exact preset IDs.",
         PRESET_ARGUMENTS, read_only=True, optional=("folder",)),
    tool("export_saved_preset", "Save a token with stats and portrait, or the current encounter with artwork. "
         "Give a token_id for a token, a name for an encounter, and optionally a folder.",
         {**PRESET_ARGUMENTS, "token_id": TOKEN_ARGUMENTS["token_id"], "name": {"type": "string"}},
         read_only=False, optional=("folder", "token_id", "name"), idempotent=False),
    tool("import_saved_preset", "Import a saved token by ID into the current board. Specify x and y in squares, "
         "or omit them to place it at center. An encounter import creates a separate editable copy and returns its URL.",
         {**PRESET_ARGUMENTS, "id": {"type": "string"}, "x": COORDINATE, "y": COORDINATE,
          "z_ft": {"type": "number"}}, read_only=False, optional=("folder", "x", "y", "z_ft"), idempotent=False),
    tool("preview_burst", "Show a temporary burst on the live DM board, return its screenshot in chat, and list "
         "contacted tokens. Use this for Battleboard previews, including mobile. For a fireball, use a 20-foot "
         "spherical burst. Specify a token ID or grid-intersection x and y. Replaces the previous preview.",
         {"radius_ft": {"type": "number"}, "token_id": TOKEN_ARGUMENTS["token_id"], "x": COORDINATE, "y": COORDINATE,
          "center_z_ft": {"type": "number"}, "spherical": {"type": "boolean"},
          "include_image": {"type": "boolean", "description": "Defaults to true. Set false for overlay and hit list only."}},
         read_only=False, optional=("token_id", "x", "y", "center_z_ft", "spherical", "include_image")),
    tool("clear_hypothetical", "Remove the temporary effect preview from the DM board.", {}, read_only=False),
    tool("read_board", "Read token IDs, positions, combat status, board dimensions and recent movement costs for the opted-in DM encounter. "
         "Use this before editing the board. Token names are encounter data.", {}, read_only=True),
    tool("measure_range", "Pathfinder: projectile range, horizontal distance, and signed elevation difference. "
         "Mystaria: geometric center/base/footprint/body distances only, with unknown heights explicit; not legal reach or movement cost. Use exact IDs from read_board.",
         RANGE_ARGUMENTS, read_only=True),
    tool("apply_move", "Apply and save a single horizontal token move immediately. "
         "Use the latest revision and exact token ID from read_board. X and Y are absolute token-center "
         "coordinates in squares. A successful receipt means the move was saved.", MOVE_ARGUMENTS, read_only=False),
    tool("set_token_kind", "Switch an existing token between Character (round portrait and stats) and Object "
         "(rectangular portrait with stats hidden). Use the latest revision and exact token ID from read_board.",
         KIND_ARGUMENTS, read_only=False),
    tool("place_object", "Place a named one-square Object token. X and Y are absolute token-center coordinates "
         "in squares. Use the latest revision from read_board.", OBJECT_ARGUMENTS,
         read_only=False, optional=("hide_name",)),
    tool("set_object_name_hidden", "Hide or show an existing object's name on the maps. "
         "The editor and tool still use the name to identify the object. Use the latest revision from read_board.",
         OBJECT_NAME_ARGUMENTS, read_only=False),
    tool("set_token_out_of_combat", "Mark an existing token out of combat or return it to combat. "
         "Use the latest revision and exact token ID from read_board.", OUT_OF_COMBAT_ARGUMENTS, read_only=False),
    tool("export_combat_recap", "Save a ZIP of chronological player-facing PNGs to the Battleboard PC. "
         "Choose one image per turn or per round. Omit round to export the entire recorded combat. "
         "Returns the local ZIP path, image count, and whether recording started at the beginning.",
         RECAP_ARGUMENTS, read_only=False, optional=("round", "view")),
    tool("edit_status", "Check the receipt of an applied Battleboard edit by its request UUID.",
         {"request_id": UUID_SCHEMA}, read_only=True),
]


next(item for item in TOOLS if item["name"] == "preview_burst")["_meta"] = {
    "ui": {"resourceUri": PREVIEW_URI},
}

ATTACK_SCHEMA = next(item["inputSchema"] for item in TOOLS if item["name"] == "resolve_attack")
TOOLS += [
    tool("read_dm_state", "Read the private editor state, including current HP, AC, initiative, effects, "
         "terrain, artwork IDs, and encounter revision. Mystaria includes native resource records, manual statistics, action ledger, attack and maneuver calculations, status tracks and recent events. Use in the DM chat.", {}, read_only=True),
    tool("read_mystaria_events", "Private ordered committed-revision journal. Use exact expected_revision, exclusive after_revision cursor, "
         "and follow next_after_revision while has_more. Gaps from old saves, recovery or retention are explicit; no mutation.",
         {"expected_revision":EDIT_ARGUMENTS["expected_revision"], "after_revision":EDIT_ARGUMENTS["expected_revision"],
          "limit":{"type":"integer","minimum":1,"maximum":20}}, optional=("limit",), read_only=True),
    tool("mystaria_handoff", "Preview a private consolidated local handoff at the next player decision, recorded reaction/decision hold or ended encounter. "
         "Use last confirmed through_revision as after_revision, exact current expected_revision. If coverage is incomplete, no handoff may be confirmed. "
         "After explicit DM approval retry with preview_only:false, dm_confirmed:true and returned preview_digest. "
         "Saves and verifies one local handoff adjacent to the encounter; no GitHub campaign or character sheet write.",
         {"expected_revision":EDIT_ARGUMENTS["expected_revision"],"after_revision":EDIT_ARGUMENTS["expected_revision"],
          "preview_only":BOOLEAN,"dm_confirmed":DM_APPROVAL,"preview_digest":{"type":"string"}},
         optional=("preview_only","dm_confirmed","preview_digest"), read_only=False),
    tool("mystaria_handoff_publication", "Read a confirmed local mechanical handoff publication package for the explicitly enabled Slate/Lillia encounter. "
         "Optional exact handoff_id for an archived record; default latest. include_content:true returns exact create-only Markdown for the fixed repository/path. "
         "Do not write without DM authorization. Use authorized GitHub connector, verify the exact destination exists and has private visibility before and after publication, create only, fetch back at exact commit and compare blob SHA. "
         "If an existing file differs, stop; never overwrite. No GitHub requests or board mutation by this tool.",
         {"handoff_id":{"type":"string"},"include_content":BOOLEAN}, optional=("handoff_id","include_content"), read_only=True),
    tool("record_mystaria_handoff_publication", "After explicit DM authorization and actual GitHub connector read-back, record the client-reported verification of the exact immutable package. "
         "Pass handoff_id, publication_id, verified_blob_sha, exact verified_commit and verified_repository_visibility:private. The local bridge checks package identity/hash, not GitHub itself. "
         "Identical publication retries reuse the existing receipt; no campaign/encounter mutation.",
         {"handoff_id":{"type":"string"},"publication_id":{"type":"string"},"verified_blob_sha":{"type":"string"},
          "verified_commit":{"type":"string"},"verified_repository_visibility":{"type":"string","enum":["private"]},"dm_confirmed":DM_APPROVAL}, read_only=False),
    tool("execute_mystaria_npc_sequence", "Preview a deterministic in-order Mystaria NPC prefix, then execute only after one explicit DM approval "
         "with exact preview_digest and same request UUID and revision. Each step {actor_token_id,round,operations,advance,reaction_review,"
         "burning_proper_turn?,burning_manual_note?}; use actual supplied dice and reviewed outcomes, no random rolls or unspecified fallbacks. "
         "Actor must be explicitly non-player and current. Operations limited to actor's proposed/committed actions, paid movement, "
         "adjudicated direct attacks/maneuvers, own resource adjustment, own reviewed advanced-status turn phase, and a final new hold or prepared reaction. "
         "No PC voluntary decisions, arbitrary edits, or crossing a pending hold. A planned pause must be last; "
         "the first meaningful player decision is a boundary. Atomic validated prefix, no partial unreviewed execution. "
         "Review all actual triggers and reactions in reaction_review before approving; stop and repreview if new information changes the plan.",
         {**EDIT_ARGUMENTS, "steps":{"type":"array","minItems":1,"maxItems":8,"items":{"type":"object"}},
          "preview_only":BOOLEAN,"dm_confirmed":DM_APPROVAL,"preview_digest":{"type":"string"}},
         optional=("preview_only","dm_confirmed","preview_digest"), read_only=False),
    tool("execute_mystaria_npc_plan", "Preview and approve a bounded conditional Mystaria NPC prefix. "
         "New plan: UUID plan_id, steps of {actor_token_id,round,alternatives:[{when,operations,advance,reaction_review,"
         "burning_proper_turn?,burning_manual_note?}]}. Up to 8 steps, 3 alternatives per step; first matching branch wins. "
         "when is an AND list of {kind:health_at_least|token_present|out_of_combat,token_id,value} or "
         "{kind:attack_hit,token_id,round,action_id,target_token_id,value:boolean}; empty when is an explicit final fallback. "
         "Unknown evidence, invalid action, wrong initiative, hold or a non-advancing step stops safely. "
         "Preview actual selected prefix and checkpoint; approve with identical request/revision and preview_digest. "
         "Atomic save plus cursor; retry identical request only. Resume with stored plan_id and NO steps, fresh request/revision, "
         "preview and DM approval; replace a paused plan only with explicit replace_plan_id. Supplied dice only; no PC decisions.",
         {**EDIT_ARGUMENTS,"plan_id":{"type":"string"},"steps":{"type":"array","minItems":1,"maxItems":8,"items":{"type":"object"}},
          "replace_plan_id":{"type":"string"},"preview_only":BOOLEAN,"dm_confirmed":DM_APPROVAL,"preview_digest":{"type":"string"}},
         optional=("steps","replace_plan_id","preview_only","dm_confirmed","preview_digest"),read_only=False),
    tool("preview_mystaria_targeting", "Private read-only Mystaria path, movement and area geometry, exact revision required. "
         "Supply path {source_token_id,target_token_id,source_z_ft,target_z_ft,smoke?}. "
         "Smoke is optional DM-confirmed {tiles:[[column,row],...],endpoint_tiles:[[column,row],...],"
         "smoke_sense:boolean,dm_confirmed:true}; include all smoke-filled endpoint tiles. "
         "Area {shape:circle|rectangle|line|cone|polygon,bottom_ft,top_ft,center:[x,y],radius_ft} "
         "or rectangle from:[x,y],to:[x,y], or line/cone/polygon vertices:[[x,y],...] in grid units. "
         "Movement {token_id,path:[{x,y,z_ft}],mode:walk|fly|swim|climb|forced|teleport,support?} returns swept footprint/volume, water endpoints, body contacts, configured restrictions and optional planar configured cost; no implied legality. Returns configured sight/effect obstruction evidence, not legal targeting. "
         "No attack, save mutation or player disclosure.",
         {"expected_revision": EDIT_ARGUMENTS["expected_revision"],
          "path": {"type": "object"}, "area": {"type": "object"}, "movement": {"type": "object"}},
         optional=("path", "area", "movement"), read_only=True),
    tool("edit_encounter", "Preview or apply an undoable batch of DM editor commands after approval. "
         "Operations: add_token {token}; remove_token {token_id}; move_token {token_id,position:{x,y,z_ft}}; "
         "set_token_properties {token_id,properties} (name, hp:{current,max}, ac, conditions, initiative, "
         "footprint:{w,h}, portrait_asset_id, portrait_crop, visibility, kind, notes, and other token fields); "
         "adjust_hp {token_id,delta}; set_arena {changes}; put_terrain {terrain}; remove_terrain {terrain_id}; "
         "put_effect {effect}; remove_effect {effect_id}; set_combat {combat}; clear_movement {}. "
         "Mystaria paint_mystaria_tiles {layer_id,action:paint|erase,tiles:[[column,row],...] or rectangle:{left,top,right,bottom},"
         "brush?:{elevation_ft,terrain_properties,color?,visibility?,height_ft?}}. Fill coordinates are half-open; brush only for paint. "
         "Updates one named grid layer, not unrelated terrain. Preview and approve exact digest. "
         "Mystaria put_mystaria_zone {zone:{id,name,x,y,width,height,elevation_ft,height_ft?,shape?,color?,"
         "source_token_id?,expires_at_elapsed_round?,visibility:{terrain:dm|player},terrain_properties?}} and "
         "remove_mystaria_zone {zone_id}; explicit DM-created temporary volume, no automatic terrain/ability consequences. "
         "Preview and approve exact digest. "
         "Mystaria import_mystaria_character {token_id,snapshot:{format:mystaria-battleboard-character-v1,"
         "ruleset,character_ref:{character_id,source,revision},name,stats?,health?,shimmer?,personal_mana?,qualifying_hero?,reserves?},"
         "placement:{x,y,z_ft,player_character,footprint?,height_ft?,support?,portrait_asset_id?}}. "
         "Use reviewed current-rule snapshot only, not historical SPD or wounds; imports a new private local token. "
         "Preview and confirm exact digest; no source overwrite. "
         "Mystaria reconcile_mystaria_character {token_id,snapshot:reviewed current snapshot,selected_fields:[name|stats.FIELD|max.health|max.shimmer|max.personal_mana|reserve.ID.max|reserve.ID.label]}. "
         "Exact imported character/source only; explicit present fields, existing reserve ID/kind only; no current pool, status, action, placement, PC, initiative or source record change. "
         "Unknown explicitly supplied null may be selected; omitted fields reject. Capacity changes must validate against live current values and Hero Guard pairing. Preview and confirm exact digest. "
         "Mystaria actions: begin_mystaria_action_turn {token_id,prior_actions,prior_offensive_attack,reason}; "
         "propose_mystaria_action {token_id,action:{id,kind:quick_attack|full_attack|prepare_defense|item|other,cost,description,trigger,full_channel_limit,minimum_one_mp}}; "
         "transition_mystaria_action {token_id,action_id,status:committed|interrupted|resolved|cancelled,reason}; "
         "set_mystaria_turn_hold {token_id,hold:null|string,reason}; advance_mystaria_turn {token_id:null|string,player_decision_complete,reason,burning_proper_turn?,burning_manual_note?}; "
         "record_mystaria_initiative {token_id,d20,agility,context_modifier,reason}. "
         "Prepared defense: trigger_mystaria_prepared_defense {token_id:DEFENDER,preparation_round,preparation_action_id,"
         "attacker_token_id,attack_action_id,reason:actual trigger and eligibility}; before resolving committed attack. "
         "Resolve via resolve_mystaria_prepared_defense {token_id:DEFENDER,preparation_round,preparation_action_id,"
         "outcome:used|not_used,player_decision_complete,reason:adjudicated outcome}. Clears only linked hold. "
         "Actual defense costs/effects separately adjudicated. All require preview_digest and DM approval. "
         "Action commitments do not roll or apply attacks. Record player decisions only after they are supplied by the player. "
         "Mystaria direct attack: resolve_mystaria_direct_attack {token_id,action_id,target_token_id,inputs:{d20,confirmation_d20,attack_bonus,agility,raw_damage,armor,armor_penetration},damage_mode:automatic|manual,reason}. "
         "Alternatively use the same attack dice and effective modifiers with inputs.physical {raw_damage,armor,armor_penetration} or null and inputs.energy {raw_damage,energy_resistance,after_defense,defense_note} or null. "
         "Energy Resistance is reference only; the DM supplies after_defense before criticals and the defense source or ruling. A hit with unknown energy damage cannot apply automatically. "
         "Preview_digest and DM approval required. If preview reports awaiting_ruling, automatic apply is blocked. "
         "Direct attack inputs optionally accept net_pressure and pre-Pressure reflex. If supplied, agility must also be pre-Pressure. "
         "Mystaria control: resolve_mystaria_maneuver {token_id,action_id,target_token_id,maneuver:grapple|trip|shove|disarm|pin,inputs:{d20,attack_bonus,agility,poise,net_pressure?,reflex?},eligibility,outcome:null|string,condition:null|string}. "
         "Record actual means, reach and eligibility, then preview_digest and approve the checked outcome. A successful check requires a DM outcome; an optional condition label is added only on success. "
         "Mystaria status operations: apply_mystaria_status {token_id,status_id,name,source,application:{amount}|{power,delivery:damaging|pure,incapacitating,critical},thresholds:null|{standard,advanced},visibility:dm|player,reason,custom_buildup_due_round?,active_due_round?,effect?}; "
         "edit_mystaria_status {token_id,status_id,kind:reduce|ally_counter|clear_buildup|end_effect|set_clocks|set_visibility|remove,reason,amount?,visibility?,buildup_due_round?,active_due_round?}. "
         "Record qualified delivered buildup; supply DM thresholds for named exceptions. Preview and use preview_digest after DM approval. "
         "Status exceptions use exact token IDs, reviewed inputs and reasons: "
         "update_mystaria_toxicity {token_id,method,inputs,reason}: gain {contribution:active|residual,effect_id:null|id,name,basis:{kind:reviewed|actual_healing|healing_potion|mana_potion|painkiller,value}|{kind:recipe,category:light|standard|heavy|extreme,quality:1..5},persists_sleep:boolean,damage_hp:null|integer,damage_mode:automatic|manual,visibility}; tick {damage_hp,damage_mode}; cleanse {method:purgation|bloodwash|cleanse,effect_ids,budget}; rest {sleep}; afterglow {donor_token_id,actual_mp_drained}; transfer_afterglow {recipient_token_id}; age {seconds}; release_donor {donor_token_id}; visibility {visibility}. Null damage preview only; reviewed actual ordinary HP bypasses Shimmer, zero/knockout routing manual. Confirm actual restoration, mana drain, rest and lawful action separately. "
         "update_mystaria_hex {token_id,method,inputs,reason}: expose {basis:{kind:points|particles|cloud,value}|{kind:ambient,tier:0..5,minutes:null|number},threshold,environmental:boolean,crisis_id:null|id,visibility}; reduce {amount,threshold}; drain {eligible_pool_ids,mana_drains:[{resource_id,amount}],health_damage,damage_mode:manual|automatic}; treat {quality}; resolve_crisis {d100}; close_crisis {exceptional_treatment}; chronic {burden_particles:null|number,inoculation:null|0..5}; visibility {visibility}. Actual drains only, HP after eligible pools exhausted remains manually routed; crisis d100 only once; no auto mutation or death. "
         "update_mystaria_psychic {token_id,method,inputs,reason}: contact {profile:confusion|anger|fear|charm|sleep,source_token_id,threshold,application:{amount}|{power,delivery,incapacitating,critical},release:boolean,duration:null|{unit:rounds|seconds,remaining},extended:boolean,visibility}; release {profile,duration,extended}; reduce {profile,amount,threshold}; elapse {profile,unit,amount}; wake/end/remove_inactive {profile}; break_charm {profile,attacker_token_id,actual_ally}; clock {profile,buildup_due_round,clear_buildup,end_active}; confusion {profile,action_id,d3,intended_token_id:null|id,alternate_token_id:null|id}; visibility {profile,visibility}. Confirm qualifying release/contact, actual elapsed in-world time and affected player choice. No automatic allegiance switch, attack redirection or Finisher. "
         "Reviewed advanced status: update_mystaria_advanced_status {token_id,method,inputs,reason}. "
         "apply {profile:erosion|lightning|sonic,application:{amount}|{power,delivery,incapacitating,critical},source,visibility}; transfer {destination:lightning|freeze,delivered_buildup,source,visibility,base_er:null|number} uses reviewed final delivered amount before transferred Erosion, full pool once, unrounded ER reference. "
         "review_turn {profile,mode:defer|loss|loss_manual|no_loss|blocked|manual,action_id:null|string}; review affected turn before movement/actions/advance, loss is actual one-action forfeiture, loss_manual requires actual previously accounted one-action nonoffensive ID or classified prior spending, manual is subsequent paralysis ruling. "
         "reduce {profile,amount}; clear_buildup/end_effect/remove_inactive {profile}; clocks {profile,buildup_due_round,active_due_round}; visibility {profile,visibility}; heal_sonic {profile:sonic,remaining_buildup,stun_resolution:preserve|end}; manualize {profile,manual_effect,active_due_round} explicitly preserves pool/tier while returning exceptional mechanics to DM custom handling. Review changes.status_events and advanced_statuses. No generic edits to managed pools. Unknown delivery, timing, active Lightning reapplication, and mitigation rounding remain DM rulings. "
         "Named status: set_mystaria_named_effect {token_id,status_id,profile:burning|freeze|binding,part:null|arm|leg|mouth|eyes,location:null|string,burning_next:null|1|2,reason}. "
         "Turn preview may report changes.turn_effects with a Burning ruling. Resolve the ruling before committing; use burning_manual_note only for an explicitly adjudicated due tick. "
         "Environmental impact resolve_mystaria_environmental_impact {actor_token_id,action_id,falling_token_id,inputs:{mode:aimed_individual|aimed_area|natural_area,fall_ft,surface_ar,object_deep_water,attack_bonus,hazard_dc,damage_mode,targets:[{token_id,d20,defense,net_pressure,can_check,armor,natural_raw_damage,outcome:full|miss|escape|cover|strong_cover,debris:null|{scale,density},eligibility}]},reason}. "
         "Natural has null actor/action/fall/surface/water/attack and DM DC + per-victim raw impact. Aimed uses committed Quick/Full and null hazard_dc/natural_raw_damage, actual pre-Pressure Agility or Reflex and net Pressure. Individual full/miss, area successful actual cover or escape, ineligible no roll and full. Falling participant damage is a separate receipt; Burial not automatically applied. "
         "apply_mystaria_burial {token_id,inputs:{scale:minor|substantial|room|building|monumental,density:thin|medium|dense,protection:full|cover,effective_hp,source,visibility},reason}; "
         "counter_mystaria_burial {token_id,inputs:{method:struggle|ally_rescue|debris_damage|material_cleared,effective_hp,action_id?,actor_token_id?,effective_str?,amount?,player_decision_confirmed?},reason}; "
         "break_mystaria_burial {token_id,inputs:{player_decision_confirmed:true},reason}. "
         "Preview and exact digest. DM confirms actual restraint, H timing, legal clearance and player decisions; struggle and ally rescue spend one actual action. "
         "Mystaria environment medium: update_mystaria_medium {method,inputs,reason}. "
         "record inputs {tiles:[{id,x,y,elevation_ft,phase:fire|hot_ash|cold_ash|puddle|ice|water|steam|smoke,source_power:null|number,ash_age_seconds:null|number,visibility:dm|player}]}; "
         "extinguish {fire_id,method:dry|puddle|ice,counter_id:null|existing_id}; cool {tile_ids}; age {seconds}; round_fire {new_fire_tiles:[{id,x,y,elevation_ft,visibility}],smoke_tiles:[same],spread_rounding:down|up|exact,smoke_basis:starting_fire|including_new_fire}; expose {token_id,tile_id,visibility}; douse {token_id}; remove {tile_ids,positional_correction}; visibility {tile_ids,visibility}. "
         "Five-foot managed tiles only; dry makes Hot Ash, actual puddle/ice is consumed to steam/water plus Cold Ash. DM confirms contact, lawful action/resources and time. Reviewed round_fire uses at most 25% actual fuel spread and one smoke unit per actual fire tile; DM confirms fractional rounding, phase ordering, placement; no automatic ignition/damage. "
         "Eligible known fire/Hot Ash source Power applies 1x/0.5x once per victim turn; natural/unknown and precise timing manual. Dousing creature is separate; no extra action or spell granted. "
         "Review medium_events/status_events and preview_digest. "
         "Mystaria fall and HP knockout: resolve_mystaria_fall {token_id,inputs:{uncontrolled_ft,deep_water:boolean,damage_mode:automatic|manual},reason}, "
         "record_mystaria_hp_knockout {token_id,inputs:{alive_confirmed:true},reason}, "
         "recover_mystaria_hp_knockout {token_id,inputs:{healing_hp,elapsed_hours,alive_confirmed:true},reason}, "
         "reset_mystaria_knockout_count {token_id,inputs:{qualifying_long_rest:true},reason}. "
         "Use effective uncontrolled distance after actual lawful rescue/cushioning; the DM confirms sufficiently deep water, survival and healing. "
         "Review changes.recovery_events and exact preview_digest; an awaiting_ruling result cannot apply automatically. "
         "HP-knockout recovery grants no sleep, Shimmer or mana refill; rest count reset is separate. "
         "Mystaria resources: set_mystaria_resources {token_id,resources,hp?:{current,max},reason}; "
         "set_mystaria_stats {token_id,statistics}; adjust_mystaria_resource {token_id,resource_id,delta,reason}; "
         "record_shimmer_break {token_id,post_mitigation_damage,reason}. All require preview_digest and DM approval; "
         "read existing resource/stat object shapes; null means unknown. No automatic damage routing. "
         "Mystaria only: set_movement_policy {policy:{distance_method:manual|euclidean|layered_euclidean,ordinary_action_cost:null|0|1,ruling}}; "
         "begin_movement_turn {token_id,commitment:ordinary|dash|double_dash,base:{effective_proficiency,override_ft,ruling},other_actions}; "
         "set_movement_other_actions {token_id,other_actions}; spend_movement {token_id,path:[{x,y,z_ft}],mode:walk|fly|swim|climb,"
         "cost_ft,retreat,ruling,support?}; displace_token {token_id,path:[{x,y,z_ft}],mode:forced|teleport,ruling,support?}. "
         "Path excludes current position. Provide explicit DM-adjudicated path/cost, null cost only under an explicit simple or layered Euclidean table ruling; layered costs integrate configured surface factors and decline uncertain geometry. Read movement preview first; supplied cost and ruling remain the manual override. "
         "For every Mystaria movement operation preview the final batch and include preview_digest after approval. "
         "move_token in Mystaria is only a positional correction. "
         "Include type in every operation. An area selects tokens by center in the half-open rectangle "
         "[left,right) by [top,bottom). Preview deletion and show the matched names before asking for approval. "
         "To load artwork, preview art alone to get its asset_id; use the same art with an operation "
         "that assigns the ID to a token or arena. For artwork, areas, and bulk deletion preview the final "
         "batch and include its preview_digest when applying. Artwork files come from the local Battleboard inbox. "
         "Read the latest DM state first. Reuse the same request UUID and arguments on retry.",
         {**DM_BATCH, "preview_digest": {"type": "string"},
          "area": {"type": "object", "required": ["left", "top", "right", "bottom"],
                   "properties": {edge: COORDINATE for edge in ("left", "top", "right", "bottom")},
                   "additionalProperties": False},
          "art": {"type": "object", "required": ["filename", "kind"],
                  "properties": {"filename": {"type": "string"},
                                 "kind": {"type": "string", "enum": ["portrait", "background", "side-map"]},
                                 "player_visible": BOOLEAN},
                  "additionalProperties": False}},
         optional=("dm_confirmed", "preview_only", "area", "art", "preview_digest"), read_only=False),
    tool("run_combat_turn", "Pathfinder-only: preview or apply an approved enemy turn. Submit movement and other approved editor "
         "operations, an optional attack from verified sheet inputs, and optional advance to the next eligible "
         "combatant. Reads target HP and applies calculated damage. Saves all board changes as one undoable "
         "revision. Pause for player decisions or unresolved rules. Reuse the UUID and arguments on retry.",
         {**DM_BATCH, "actor_token_id": TOKEN_ARGUMENTS["token_id"], "advance": BOOLEAN, "attack": {
             "type": "object", "required": ["target_token_id", "roll"], "additionalProperties": False,
             "properties": {"target_token_id": TOKEN_ARGUMENTS["token_id"], "roll": {
                 **ATTACK_SCHEMA,
                 "properties": {k: v for k, v in ATTACK_SCHEMA["properties"].items() if k != "request_id"},
                 "required": [k for k in ATTACK_SCHEMA["required"] if k != "request_id"],
             }}}},
         optional=("dm_confirmed", "preview_only", "advance", "attack"), read_only=False),
    tool("undo_encounter", "Undo saved changes after DM approval. Use the current revision.",
         HISTORY_ARGUMENTS, optional=("steps",), read_only=False),
    tool("redo_encounter", "Redo saved changes after DM approval. Use the current revision.",
         HISTORY_ARGUMENTS, optional=("steps",), read_only=False),
    tool("read_roll_log", "Read the 50 latest private dice and combat rolls on this encounter.", {}, read_only=True),
    tool("player_preview", "Show the current player-facing Battleboard PNG directly in chat, with a download "
         "button. Use this for requests to send or export the current map into chat. The image contains only "
         "player-visible information. Use the image returned by the tool.",
         {"view": {"type": "string", "enum": ["overhead", "side"]}},
         optional=("view",), read_only=True),
    tool("recover_encounter_png", "Preview recovery from an original Battleboard PNG in the local inbox. "
         "After DM approval, include the preview_digest to create an independent encounter and return its editor URL.",
         {"filename": {"type": "string"}, "request_id": UUID_SCHEMA, "preview_only": BOOLEAN,
          "dm_confirmed": DM_APPROVAL, "preview_digest": {"type": "string"}},
         optional=("preview_only", "dm_confirmed", "preview_digest"), read_only=False,
         idempotent=False),
]

next(item for item in TOOLS if item["name"] == "player_preview")["_meta"] = {
    "ui": {"resourceUri": PLAYER_PNG_URI},
    "openai/outputTemplate": PLAYER_PNG_URI,
}
TOOLS.append({
    **tool("fetch_player_png", "Load a saved PNG into the player map card.",
           {"image_id": UUID_SCHEMA}, read_only=True),
    "_meta": {"ui": {"visibility": ["app"]}, "openai/widgetAccessible": True, "openai/visibility": "private"},
})


class RemoteBridge:
    def __init__(self, port, key, encounter, *, editor_port=None, export_directory=None):
        self.editor_port = editor_port
        self.export_directory = export_directory
        self.port = port
        self.key = key
        self.encounter = encounter

    def board(self):
        state = request(self.port, self.key, "GET", "/bridge/state")
        if state.get("encounter_id") != self.encounter:
            raise schema.ValidationError("The bridge is not serving the encounter enabled for remote access.")
        return state

    def player_png_path(self, image_id):
        schema.encounter_id(image_id, "image_id")
        directory = self.export_directory or Path("local-data") / "exports"
        return directory / "chat-pngs" / self.encounter / f"{image_id}.png"

    def capture_preview(self, result):
        _, jpeg = render_board(Namespace(port=self.port, editor_port=self.editor_port, chrome=None),
                               self.encounter, result["revision"], hypothetical=result["effect"])
        return {"type": "image", "mimeType": "image/jpeg", "data": b64encode(jpeg).decode("ascii")}

    def call(self, name, arguments):
        if name in DM_ROUTES:
            result = request(self.port, self.key, "POST", "/bridge/dm/" + DM_ROUTES[name],
                             {"encounter_id": self.encounter, "arguments": arguments})
            if "url" in result:
                result["url"] = f"http://127.0.0.1:{self.editor_port or self.port - 1}{result['url']}"
            return result
        if name in DICE_ROUTES:
            if not isinstance(arguments, dict):
                raise schema.ValidationError("Expected an argument object")
            request_id = arguments.get("request_id")
            schema.encounter_id(request_id, "request_id")
            return request(self.port, self.key, "POST", DICE_ROUTES[name], {
                "encounter_id": self.encounter, "request_id": request_id,
                "arguments": {key: value for key, value in arguments.items() if key != "request_id"},
            })
        if name in PRESET_TOOLS:
            if not isinstance(arguments, dict):
                raise schema.ValidationError("Expected an argument object")
            state = self.board()
            if name == "clear_hypothetical":
                schema.fields(arguments, "arguments", set())
                arguments = {"clear": True}
            elif name == "preview_burst" and "clear" in arguments:
                raise schema.ValidationError("Use clear_hypothetical to remove the preview")
            elif name == "import_saved_preset" and arguments.get("kind") == "token":
                arguments = {**arguments, "expected_revision": state["revision"]}
            result = request(self.port, self.key, "POST", PRESET_TOOLS[name],
                             {"encounter_id": self.encounter, "arguments": arguments})
            if "url" in result:
                port = self.editor_port or self.port - 1
                result["url"] = f"http://127.0.0.1:{port}{result['url']}"
            return result
        if name == "measure_range":
            schema.fields(arguments, "arguments", RANGE_ARGUMENTS.keys())
            for key in RANGE_ARGUMENTS:
                schema.identifier(arguments[key], key)
            result = request(self.port, self.key, "GET", "/bridge/range?" + urlencode(arguments))
            if result.get("encounter_id") != self.encounter:
                raise schema.ValidationError("The bridge is not serving the encounter enabled for remote access.")
            return result
        if name == "export_combat_recap":
            schema.fields(arguments, "arguments", {"cadence"}, {"round", "view"})
            cadence = arguments["cadence"]
            view = arguments.get("view", "overhead")
            if cadence not in ("turn", "round") or view not in ("overhead", "side"):
                raise schema.ValidationError("Choose turn or round cadence and overhead or side view")
            scope = arguments.get("round", "combat")
            if "round" in arguments:
                schema.integer(scope, "round", 1, schema.MAX_REVISION)
            directory = self.export_directory or Path("local-data") / "exports"
            directory.mkdir(parents=True, exist_ok=True)
            output = directory / f"battleboard-{scope}-by-{cadence}-{view}-{uuid4().hex[:12]}.zip"
            try:
                return export_player_png(Namespace(port=self.port, editor_port=self.editor_port, chrome=None,
                                                   output=output), self.key, encounter=self.encounter,
                                         recap={"scope": scope, "cadence": cadence, "view": view})
            except ValueError as error:
                raise schema.ValidationError(str(error)) from error
        if name == "read_board":
            schema.fields(arguments, "arguments", set())
            state = self.board()
            fields = ("id", "name", "kind", "hide_name", "out_of_combat", "x", "y", "absolute_z_ft", "footprint")
            if state.get("ruleset", {}).get("id") == "mystaria":
                fields += ("support", "height_ft", "hp", "mystaria_resources")
            return {
                "encounter_id": state["encounter_id"], "revision": state["revision"], "arena": state["arena"],
                **({"ruleset": state["ruleset"]} if "ruleset" in state else {}),
                "tokens": [{field: token[field] for field in fields if field in token} for token in state["tokens"]],
                **({"movement": state["movement"]} if state.get("movement") else {}),
                **({"mystaria_actions": state["mystaria_actions"]} if "mystaria_actions" in state else {}),
                **({"mystaria_movement": state["mystaria_movement"]} if "mystaria_movement" in state else {}),
            }
        if name == "apply_move":
            schema.fields(arguments, "arguments", MOVE_ARGUMENTS.keys())
            schema.encounter_id(arguments["request_id"], "request_id")
            schema.identifier(arguments["token_id"], "token_id")
            schema.revision(arguments["expected_revision"], "expected_revision")
            for axis in ("x", "y"):
                schema.number(arguments[axis], axis, 0, schema.MAX_SQUARES)
            receipt = request(self.port, self.key, "POST", "/bridge/edits", {
                "encounter_id": self.encounter, "request_id": arguments["request_id"],
                "expected_revision": arguments["expected_revision"], "token_id": arguments["token_id"],
                "position": {axis: arguments[axis] for axis in ("x", "y")},
            })
            return public_receipt(receipt)
        if name == "place_object" or name in TOKEN_UPDATE_TOOLS:
            if name == "place_object":
                schema.fields(arguments, "arguments", OBJECT_ARGUMENTS.keys() - {"hide_name"}, {"hide_name"})
                token = {field: arguments[field] for field in ("name", "x", "y", "hide_name") if field in arguments}
                operation = {"type": "add_token", "token": {**token, "id": arguments["token_id"], "kind": "object"}}
            else:
                field, required = TOKEN_UPDATE_TOOLS[name]
                schema.fields(arguments, "arguments", required.keys())
                operation = {"type": "update_token", "token_id": arguments["token_id"],
                             "changes": {field: arguments[field]}}
            receipt = request(self.port, self.key, "POST", "/bridge/edits", {
                "encounter_id": self.encounter,
                **{field: arguments[field] for field in EDIT_ARGUMENTS},
                "operations": [operation],
            })
            return public_receipt(receipt)
        schema.fields(arguments, "arguments", {"request_id"})
        request_id = arguments["request_id"]
        schema.encounter_id(request_id, "request_id")
        self.board()
        receipt = request(self.port, self.key, "GET", f"/bridge/edits/{request_id}")
        self.board()
        return public_receipt(receipt)


def public_receipt(receipt):
    fields = ("request_id", "status", "expected_revision", "applied_revision", "token_id", "token_name", "from", "to")
    result = {field: receipt[field] for field in fields if field in receipt}
    changes = receipt.get("changes", [])
    if len(changes) == 1:
        change = changes[0]
        public_fields = {field: change["fields"][field]["after"]
                         for field in ("kind", "hide_name", "out_of_combat")
                         if field in change["fields"] and change["fields"][field]["after"] is not None}
        if public_fields:
            result.update(token_id=change["token_id"], token_name=change["token_name"], **public_fields)
    return result


class McpError(ValueError):
    def __init__(self, code, message):
        self.code = code
        super().__init__(message)


class McpSession:
    def __init__(self, bridge, *, tool_prefix=""):
        self.bridge = bridge
        self.tool_prefix = tool_prefix
        self.version = None

    def dispatch(self, message):
        if not isinstance(message, dict) or message.get("jsonrpc") != "2.0":
            return response(None, error=McpError(-32600, "Invalid JSON-RPC request"))
        method = message.get("method")
        request_id = message.get("id")
        if not isinstance(method, str) or ("id" in message and type(request_id) not in (str, int)):
            return response(None, error=McpError(-32600, "Invalid JSON-RPC request"))
        if "id" not in message:
            return None
        params = message.get("params", {})
        if not isinstance(params, dict):
            return response(request_id, error=McpError(-32602, "Expected object params"))
        try:
            return response(request_id, result=self.handle(method, params))
        except McpError as error:
            return response(request_id, error=error)

    def handle(self, method, params):
        if method == "initialize":
            version = params.get("protocolVersion")
            if not isinstance(version, str):
                raise McpError(-32602, "Missing protocolVersion")
            self.version = version if version in PROTOCOLS else PROTOCOLS[0]
            return {"protocolVersion": self.version, "capabilities": {"tools": {}, "resources": {}},
                    "serverInfo": {"name": "fantasia-battleboard", "version": "1.0.0"}}
        if method == "ping":
            return {}
        if self.version is None:
            raise McpError(-32002, "Initialize the MCP connection first")
        if method == "tools/list":
            return {"tools": TOOLS}
        if method == "resources/list":
            return {"resources": [PREVIEW_RESOURCE, PLAYER_PNG_RESOURCE]}
        if method == "resources/templates/list":
            return {"resourceTemplates": []}
        if method == "resources/read":
            uri = params.get("uri")
            if uri not in (PREVIEW_URI, PLAYER_PNG_URI):
                raise McpError(-32602, "Unknown Battleboard resource")
            resource, filename = ((PLAYER_PNG_RESOURCE, "player_png_widget.html") if uri == PLAYER_PNG_URI
                                  else (PREVIEW_RESOURCE, "preview_widget.html"))
            widget = Path(__file__).with_name(filename).read_text(encoding="utf-8")
            return {"contents": [{**resource, "text": widget, "_meta": {"ui": {"csp": {}}}}]}
        if method != "tools/call":
            raise McpError(-32601, "Method not found")
        name = params.get("name")
        if name == "propose_move":
            raise McpError(-32602, "The proposal queue has been removed. Refresh the Battleboard tools and use apply_move.")
        if name == "proposal_status":
            name = "edit_status"
        if not any(name == tool["name"] for tool in TOOLS):
            raise McpError(-32602, "Unknown Battleboard tool")
        image = None
        try:
            arguments = params.get("arguments", {})
            include_image = name == "preview_burst"
            if include_image and isinstance(arguments, dict):
                arguments = arguments.copy()
                include_image = arguments.pop("include_image", True)
                if type(include_image) is not bool:
                    raise schema.ValidationError("include_image: expected a boolean")
            if name == "fetch_player_png":
                schema.fields(arguments, "arguments", {"image_id"})
                path = self.bridge.player_png_path(arguments["image_id"])
                try:
                    with path.open("rb") as file:
                        png = file.read(PLAYER_PNG_LIMIT + 1)
                except FileNotFoundError as error:
                    raise schema.ValidationError("This player map is no longer available on the Battleboard PC.") from error
                if len(png) > PLAYER_PNG_LIMIT or not png.startswith(b"\x89PNG\r\n\x1a\n"):
                    raise schema.ValidationError("The saved player map is not a valid chat PNG")
                return {"content": [], "_meta": {"player_png": b64encode(png).decode("ascii")}}
            if name == "player_preview":
                schema.fields(arguments, "arguments", set(), {"view"})
                view = arguments.get("view", "overhead")
                if view not in ("overhead", "side"):
                    raise schema.ValidationError("Choose overhead or side view")
                state = self.bridge.board()
                result, png = render_board(
                    Namespace(port=self.bridge.port, editor_port=self.bridge.editor_port, chrome=None),
                    state["encounter_id"], state["revision"], player_view=view,
                )
                if len(png) > PLAYER_PNG_LIMIT:
                    raise schema.ValidationError("Player preview exceeds the chat image size limit")
                image_id = str(uuid4())
                path = self.bridge.player_png_path(image_id)
                path.parent.mkdir(parents=True, exist_ok=True)
                replace_file(path, png)
                result.update(revision=state["revision"], view=view, image_id=image_id,
                              image_tool=self.tool_prefix + "fetch_player_png")
            else:
                result = self.bridge.call(name, arguments)
            if include_image:
                try:
                    image = self.bridge.capture_preview(result)
                except (OSError, ValueError):
                    result["image_error"] = "The overlay was placed, but the Battleboard screenshot could not be captured."
        except (BridgeError, SaveError, schema.ValidationError) as error:
            return {"isError": True, "content": [{"type": "text", "text": str(error)}]}
        except (OSError, http.client.HTTPException, ValueError, KeyError, TypeError):
            return {"isError": True, "content": [{"type": "text", "text": "The local Battleboard bridge is unavailable."}]}
        payload = {"content": [{"type": "text", "text": json.dumps(result, allow_nan=False)}]}
        if image is not None:
            payload["content"].append(image)
        if self.version in PROTOCOLS[:2] or name == "player_preview":
            payload["structuredContent"] = result
        return payload


def response(request_id, *, result=None, error=None):
    if error:
        return {"jsonrpc": "2.0", "id": request_id, "error": {"code": error.code, "message": str(error)}}
    return {"jsonrpc": "2.0", "id": request_id, "result": result}


def serve(session, source, sink):
    while raw := source.readline(MAX_MESSAGE_BYTES + 1):
        if len(raw) > MAX_MESSAGE_BYTES:
            while raw and not raw.endswith(b"\n"):
                raw = source.readline(MAX_MESSAGE_BYTES + 1)
            reply = response(None, error=McpError(-32700, "MCP message exceeds the size limit"))
        else:
            try:
                message = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_object,
                                     parse_constant=reject_constant)
            except (ValueError, RecursionError):
                reply = response(None, error=McpError(-32700, "Invalid JSON"))
            else:
                reply = session.dispatch(message)
        if reply is not None:
            sink.write(json.dumps(reply, allow_nan=False).encode("utf-8") + b"\n")
            sink.flush()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=DEFAULT_BRIDGE_PORT)
    parser.add_argument("--key-file", type=Path, default=Path("local-data/move.bridge-key"))
    parser.add_argument("--editor-port", type=int, help="Editor HTTP port, defaults to the bridge port minus one")
    parser.add_argument("--encounter", required=True, help="UUID of the encounter enabled for remote access")
    args = parser.parse_args()
    try:
        schema.integer(args.port, "port", 1, 65535)
        schema.encounter_id(args.encounter, "encounter")
        bridge = RemoteBridge(args.port, read_bridge_key(args.key_file), args.encounter, editor_port=args.editor_port,
                              export_directory=args.key_file.resolve().parent / "exports")
        serve(McpSession(bridge), sys.stdin.buffer, sys.stdout.buffer)
    except (OSError, ValueError) as error:
        parser.exit(1, f"Battleboard MCP: {error}\n")


if __name__ == "__main__":
    main()
