"""Pathfinder dice, attack resolution, and durable encounter roll receipts."""

import json
import re
import secrets
import sqlite3
from contextlib import closing
from datetime import datetime, timezone

from . import schema
from .storage import SaveError


SIDES = (2, 3, 4, 6, 8, 10, 12, 20, 100)
ENERGY = ("acid", "cold", "electricity", "fire", "sonic")
PHYSICAL = ("bludgeoning", "piercing", "slashing")
FORMULA = re.compile(r"([0-9]{0,3})d(%|[0-9]{1,3})([+-][0-9]{1,5})?", re.ASCII)


def parse(formula):
    match = FORMULA.fullmatch(formula.replace(" ", "").lower()) if isinstance(formula, str) and len(formula) <= 40 else None
    if match:
        count = int(match[1] or 1)
        sides = 100 if match[2] == "%" else int(match[2])
        if 1 <= count <= 100 and sides in SIDES:
            return count, sides, int(match[3] or 0)
    raise schema.ValidationError("Use up to 100 dice per formula, such as 1d2, d%, or 2d6+5.")


def roll(formula, draw=secrets.randbelow):
    count, sides, modifier = parse(formula)
    dice = [draw(sides) + 1 for _ in range(count)]
    return {"formula": formula, "dice": dice, "modifier": modifier, "total": sum(dice) + modifier}


def roll_batch(arguments, draw):
    schema.fields(arguments, "dice", {"rolls"})
    rolls = list(schema.items(arguments["rolls"], "rolls", 20))
    if not rolls:
        raise schema.ValidationError("Supply at least one roll.")
    for _, item in rolls:
        schema.fields(item, "roll", {"formula"}, {"label"})
        parse(item["formula"])
        if "label" in item:
            label(item["label"])
    return {"rolls": [{"label": item.get("label", ""), **roll(item["formula"], draw)} for _, item in rolls]}


def label(value):
    if not isinstance(value, str) or len(value) > 160:
        raise schema.ValidationError("A roll label must be text of at most 160 characters.")


def resolve_attack(args, draw):
    schema.fields(args, "attack", {"attack_bonus", "ac", "damage"}, {
        "label", "threat_min", "critical_multiplier", "confirmation_bonus", "critical_immune",
        "damage_reduction", "bypasses_dr", "resistance", "vulnerable", "save",
    })
    label(args.get("label", ""))
    for field, default, minimum, maximum in (
        ("attack_bonus", None, -1000, 1000), ("ac", None, -1000, 1000),
        ("confirmation_bonus", 0, -1000, 1000), ("threat_min", 20, 2, 20),
        ("critical_multiplier", 2, 2, 4), ("damage_reduction", 0, 0, 1000),
    ):
        schema.integer(args.get(field, default), field, minimum, maximum)
    for field in ("critical_immune", "bypasses_dr"):
        if type(args.get(field, False)) is not bool:
            raise schema.ValidationError(f"{field}: expected a boolean")
    resistance = args.get("resistance", {})
    schema.fields(resistance, "resistance", set(), set(ENERGY))
    for energy, amount in resistance.items():
        schema.integer(amount, f"{energy} resistance", 0, 1000)
    vulnerable = args.get("vulnerable", [])
    for _, energy in schema.items(vulnerable, "vulnerable", len(ENERGY)):
        if energy not in ENERGY:
            raise schema.ValidationError("Vulnerability must name a supported energy type.")
    if "save" in args:
        schema.fields(args["save"], "save", {"bonus", "dc"})
        schema.integer(args["save"]["bonus"], "save bonus", -1000, 1000)
        schema.integer(args["save"]["dc"], "save DC", 0, 1000)
    parts = [part for _, part in schema.items(args["damage"], "damage", 12)]
    if not parts:
        raise schema.ValidationError("Supply at least one damage component.")
    for part in parts:
        schema.fields(part, "damage component", {"formula", "type", "multiplied_on_crit"})
        parse(part["formula"])
        if part["type"] not in (*PHYSICAL, *ENERGY, "untyped"):
            raise schema.ValidationError("Unsupported damage type.")
        if type(part["multiplied_on_crit"]) is not bool:
            raise schema.ValidationError("multiplied_on_crit: expected a boolean")

    def check(bonus, target):
        result = roll(f"1d20{bonus:+d}", draw)
        face = result["dice"][0]
        result["target"] = target
        result["success"] = face == 20 or (face != 1 and result["total"] >= target)
        return result

    attack = check(args["attack_bonus"], args["ac"])
    result = {"label": args.get("label", ""), "attack": attack, "confirmation": None,
              "outcome": "miss", "save": None, "damage_rolls": [], "damage_by_type": [], "total_damage": 0}
    if not attack["success"]:
        return result
    multiplier = 1
    result["outcome"] = "hit"
    if attack["dice"][0] >= args.get("threat_min", 20) and not args.get("critical_immune", False):
        confirmation = check(args["attack_bonus"] + args.get("confirmation_bonus", 0), args["ac"])
        result["confirmation"] = confirmation
        if confirmation["success"]:
            multiplier = args.get("critical_multiplier", 2)
            result["outcome"] = "critical"
    if "save" in args:
        result["save"] = check(args["save"]["bonus"], args["save"]["dc"])
    amounts = {}
    for part in parts:
        repeats = multiplier if part["multiplied_on_crit"] else 1
        rolls = [roll(part["formula"], draw) for _ in range(repeats)]
        damage_type = "physical" if part["type"] in PHYSICAL else part["type"]
        amounts[damage_type] = amounts.get(damage_type, 0) + sum(item["total"] for item in rolls)
        result["damage_rolls"].append({"type": part["type"], "rolls": rolls})
    for damage_type, amount in amounts.items():
        raw = max(0, amount)
        after_save = raw // 2 if result["save"] and result["save"]["success"] else raw
        reduction = resistance.get(damage_type, 0)
        if damage_type == "physical" and not args.get("bypasses_dr", False):
            reduction = args.get("damage_reduction", 0)
        resisted = min(after_save, reduction)
        remaining = after_save - resisted
        extra = remaining // 2 if damage_type in vulnerable else 0
        total = remaining + extra
        result["damage_by_type"].append({"type": damage_type, "rolled": raw, "after_save": after_save,
                                         "reduced": resisted, "vulnerability_bonus": extra, "total": total})
        result["total_damage"] += total
    return result


class RollLog:
    """Keep rolls independent of undo, revision changes, and player exports."""

    def __init__(self, save_path, encounter_id):
        self.path = save_path.with_name(save_path.name + ".dice.sqlite3")
        self.encounter_id = encounter_id

    def connect(self):
        connection = sqlite3.connect(self.path, timeout=5)
        try:
            connection.execute(
                "CREATE TABLE IF NOT EXISTS rolls (seq INTEGER PRIMARY KEY, encounter TEXT NOT NULL, "
                "request_id TEXT NOT NULL, payload TEXT NOT NULL, receipt TEXT NOT NULL, "
                "UNIQUE(encounter, request_id))"
            )
        except sqlite3.Error:
            connection.close()
            raise
        return connection

    def recent(self):
        try:
            with closing(self.connect()) as connection:
                rows = connection.execute(
                    "SELECT receipt FROM rolls WHERE encounter = ? ORDER BY seq DESC LIMIT 50", (self.encounter_id,)
                )
                return [json.loads(row[0]) for row in rows]
        except sqlite3.Error as error:
            raise SaveError("The dice log could not be read.") from error

    def receipt(self, request_id):
        try:
            with closing(self.connect()) as connection:
                row = connection.execute(
                    "SELECT receipt FROM rolls WHERE encounter = ? AND request_id = ?",
                    (self.encounter_id, request_id),
                ).fetchone()
                return json.loads(row[0]) if row else None
        except sqlite3.Error as error:
            raise SaveError("The dice receipt could not be read.") from error

    def record(self, kind, body, source, draw=secrets.randbelow, *, context=None, attack_resolver=None):
        schema.fields(body, "dice request", {"request_id", "arguments"})
        request_id = body["request_id"]
        schema.encounter_id(request_id, "request_id")
        payload = json.dumps([kind, body["arguments"]] + ([context] if context else []), sort_keys=True)
        resolver = (attack_resolver or resolve_attack) if kind == "attack" else roll_batch
        try:
            with closing(self.connect()) as connection, connection:
                connection.execute("BEGIN IMMEDIATE")
                existing = connection.execute(
                    "SELECT payload, receipt FROM rolls WHERE encounter = ? AND request_id = ?",
                    (self.encounter_id, request_id),
                ).fetchone()
                if existing:
                    if existing[0] != payload:
                        raise schema.ValidationError("This request ID already belongs to a different roll.")
                    return json.loads(existing[1])
                receipt = {"request_id": request_id, "encounter_id": self.encounter_id, "source": source,
                           "time": datetime.now(timezone.utc).isoformat(), "kind": kind,
                           "result": resolver(body["arguments"], draw)}
                connection.execute("INSERT INTO rolls(encounter, request_id, payload, receipt) VALUES (?, ?, ?, ?)",
                                   (self.encounter_id, request_id, payload, json.dumps(receipt)))
                return receipt
        except sqlite3.Error as error:
            raise SaveError("The dice roll could not be recorded.") from error
