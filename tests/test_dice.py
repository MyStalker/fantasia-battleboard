import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from uuid import uuid4

from battleboard.dice import RollLog, SIDES, resolve_attack, roll
from battleboard.schema import ValidationError


def faces(*values):
    sequence = iter(values)

    def draw(sides):
        face = next(sequence)
        assert 1 <= face <= sides
        return face - 1

    return draw


def attack(values, **overrides):
    return resolve_attack({
        "attack_bonus": 5, "ac": 17,
        "damage": [{"formula": "1d8+4", "type": "slashing", "multiplied_on_crit": True}],
        **overrides,
    }, faces(*values))


class DiceTests(unittest.TestCase):
    def test_die_endpoints_and_modifiers(self):
        for sides in SIDES:
            with self.subTest(sides=sides):
                result = roll(f"2d{sides}-1", faces(1, sides))
                self.assertEqual(result["dice"], [1, sides])
                self.assertEqual(result["total"], sides)
        self.assertEqual(roll("d%", faces(100))["total"], 100)
        for invalid in ("0d6", "101d6", "1d7", "1d20+alert()", "2d6+"):
            with self.subTest(invalid=invalid), self.assertRaises(ValidationError):
                roll(invalid)

    def test_natural_one_misses_and_extended_threat_can_miss(self):
        for face, ac in ((1, 2), (19, 25)):
            result = attack([face], ac=ac, threat_min=19)
            self.assertEqual(result["outcome"], "miss")
            self.assertIsNone(result["confirmation"])
            self.assertEqual(result["damage_rolls"], [])

    def test_natural_twenty_failed_confirmation_is_normal_hit(self):
        result = attack([20, 1, 8], ac=30)
        self.assertEqual(result["outcome"], "hit")
        self.assertFalse(result["confirmation"]["success"])
        self.assertEqual(result["total_damage"], 12)

    def test_confirmed_double_and_triple_roll_independent_dice(self):
        for multiplier, damage_faces, total in ((2, [1, 8], 20), (3, [1, 4, 8], 28)):
            with self.subTest(multiplier=multiplier):
                result = attack([19, 12, *damage_faces, 3], threat_min=19, critical_multiplier=multiplier,
                                damage=[
                                    {"formula": "1d8+4", "type": "slashing", "multiplied_on_crit": True},
                                    {"formula": "1d6", "type": "fire", "multiplied_on_crit": False},
                                ])
                self.assertEqual(result["outcome"], "critical")
                self.assertTrue(result["confirmation"]["success"])
                self.assertEqual(result["total_damage"], total)
                self.assertEqual(len(result["damage_rolls"][1]["rolls"]), 1)

    def test_confirmation_bonus_and_immunity(self):
        self.assertEqual(attack([20, 10, 1, 1], confirmation_bonus=2)["outcome"], "critical")
        self.assertEqual(attack([20, 4], critical_immune=True)["outcome"], "hit")

    def test_dr_applies_once_to_physical_only_and_can_be_bypassed(self):
        damage = [
            {"formula": "1d8", "type": "slashing", "multiplied_on_crit": True},
            {"formula": "1d8", "type": "piercing", "multiplied_on_crit": False},
            {"formula": "1d6", "type": "fire", "multiplied_on_crit": False},
        ]
        self.assertEqual(attack([15, 4, 8, 3], damage=damage, damage_reduction=5)["total_damage"], 10)
        self.assertEqual(attack([15, 4, 8, 3], damage=damage, damage_reduction=5,
                                bypasses_dr=True)["total_damage"], 15)
        self.assertEqual(attack([15, 1, 1, 3], damage=damage, damage_reduction=5)["total_damage"], 3)

    def test_vulnerability_odd_damage_successful_save_and_resistance(self):
        damage = [
            {"formula": "1d10", "type": "fire", "multiplied_on_crit": True},
            {"formula": "1d8", "type": "cold", "multiplied_on_crit": False},
        ]
        self.assertEqual(attack([15, 9, 4], damage=damage, vulnerable=["fire"])["total_damage"], 17)
        result = attack([15, 20, 10, 4], damage=damage, vulnerable=["fire"],
                        save={"bonus": 0, "dc": 25}, resistance={"fire": 2})
        self.assertTrue(result["save"]["success"])
        self.assertEqual(result["total_damage"], 6)

    def test_receipts_survive_restart_and_isolate_boards(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "board.json"
            encounter = str(uuid4())
            body = {"request_id": str(uuid4()), "arguments": {"rolls": [{"formula": "d100"}]}}

            def submit(_):
                return RollLog(path, encounter).record("roll", body, "DM", faces(100))

            with ThreadPoolExecutor(max_workers=4) as executor:
                receipts = list(executor.map(submit, range(8)))
            self.assertEqual(receipts, [receipts[0]] * 8)
            log = RollLog(path, encounter)
            self.assertEqual(log.recent(), [receipts[0]])
            self.assertEqual(log.record("roll", body, "DM", faces()), receipts[0])
            different = {**body, "arguments": {"rolls": [{"formula": "1d2"}]}}
            with self.assertRaises(ValidationError):
                log.record("roll", different, "DM", faces())
            other = RollLog(path.with_name("other.json"), str(uuid4()))
            self.assertEqual(other.recent(), [])
            self.assertEqual(other.record("roll", body, "DM", faces(1))["result"]["rolls"][0]["total"], 1)
