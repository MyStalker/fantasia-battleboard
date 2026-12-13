import {test} from "node:test";
import assert from "node:assert/strict";
import {describeAttack, describeManeuver} from "../battleboard/web/direct-attack.js";

test("attack preview displays separate confirmation, mitigation and pool snapshots", () => {
  const text = describeAttack({
    inputs: {d20: 20, attack_bonus: 4, confirmation_d20: 15, raw_damage: 40, armor: 25, armor_penetration: 10},
    calculation: {attack_modifier: -2, attack_total: 22, defense: 17, confirmation_total: 17, hit: true,
      critical: true, effective_armor: 15, post_armor: 25, damage: 50},
    routing_note: "Ordinary Health absorbs the hit", before: {health: 100, shimmer: 310},
    after: {health: 50, shimmer: 310},
  });
  assert.match(text, /Confirmed critical/);
  assert.match(text, /Confirmation 15 → 17 vs 17/);
  assert.match(text, /effective armor 15/);
  assert.match(text, /Post-armor 25 · final damage 50/);
  assert.match(text, /Health 100 → 50 · Shimmer 310 → 310/);
});


test("hybrid preview separates physical armor and a DM-supplied energy result", () => {
  const receipt = {
    inputs: {d20: 20, confirmation_d20: 15, attack_bonus: 4, agility: 7,
      physical: {raw_damage: 40, armor: 25, armor_penetration: 10},
      energy: {raw_damage: 30, energy_resistance: 5, after_defense: 15, defense_note: "Energy ward applied"}},
    calculation: {attack_modifier: -2, attack_total: 22, defense: 17, confirmation_total: 17, hit: true,
      critical: true, physical: {effective_armor: 15, post_armor: 25}, energy: {post_defense: 15},
      post_defense: 40, damage: 80},
    routing_note: "Ordinary Health absorbs the hit", before: {health: 150, shimmer: 310},
    after: {health: 70, shimmer: 310},
  };
  const shown = describeAttack(receipt);
  assert.match(shown, /Physical 40 · armor 25 − AP 10 → effective armor 15 · after armor 25/);
  assert.match(shown, /Energy 30 · ER reference 5 · after defenses 15 · Energy ward applied/);
  assert.match(shown, /After defenses 40 · final damage 80/);
  receipt.calculation.energy.post_defense = null;
  receipt.calculation.post_defense = receipt.calculation.damage = null;
  assert.match(describeAttack(receipt), /after defenses DM ruling needed/);
  assert.match(describeAttack(receipt), /final damage \?/);
});

test("maneuver preview presents the stronger defense and Pressure ruling", () => {
  const text = describeManeuver({
    maneuver: "trip", inputs: {d20: 13, attack_bonus: 4, agility: 9, poise: 5},
    calculation: {attack_modifier: -2, attack_total: 15, defense: 15, agility_used: 3,
      defense_basis: "poise", success: true, pressure: {net: 4, effective: 3, penalty: -6,
        trapped: true, agility_before: 9, agility_after: 3, reflex_before: 8, reflex_after: 2}},
    eligibility: "DM confirmed", awaiting_ruling: true, outcome: null, condition: null,
  });
  assert.match(text, /Agility 3 · Poise 5 · defense uses Poise/);
  assert.match(text, /Pressure 4 net → 3 effective · Agility 9 → 3 · Reflex 8 → 2 · Trapped/);
  assert.match(text, /Confirm the effect before applying/);
});
