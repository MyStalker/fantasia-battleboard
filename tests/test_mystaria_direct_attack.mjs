import {test} from "node:test";
import assert from "node:assert/strict";
import {describeAttack} from "../battleboard/web/direct-attack.js";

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
