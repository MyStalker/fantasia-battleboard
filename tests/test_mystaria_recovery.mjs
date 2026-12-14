import assert from "node:assert/strict";
import {test} from "node:test";
import {describeRecovery} from "../battleboard/web/combatant.js";

test("fall result displays impact math, distinct health/shimmer, and knockout",()=>{
  const result=describeRecovery({type:"resolve_mystaria_fall",calculation:{effective_uncontrolled_ft:114,raw_damage:312,
      capped_damage:312,water_reduction:0,damage:312},note:"Fall rescue",
    before:{health:310,shimmer:310,guard_state:"dormant",knockout_count:0,unconscious_hours_remaining:null},
    after:{health:0,shimmer:0,guard_state:"broken",knockout_count:1,unconscious_hours_remaining:1}});
  assert.match(result,/HP damage 312/);
  assert.match(result,/Health 310 → 0 · Shimmer 310 → 0/);
  assert.match(result,/HP knockouts 0 → 1/);
});
test("recovery result exposes early and natural wake thresholds",()=>{
  const text=describeRecovery({type:"recover_mystaria_hp_knockout",
    calculation:{healing_applied:7,first_wake_threshold:26,natural_wake_floor:11},note:"Healing retained",
    before:{health:0,shimmer:0,guard_state:"broken",knockout_count:2,unconscious_hours_remaining:8},
    after:{health:7,shimmer:0,guard_state:"broken",knockout_count:2,unconscious_hours_remaining:7}});
  assert.match(text,/Healing retained 7/);
  assert.match(text,/natural wake floor 11 HP/);
  assert.match(text,/Unconscious hours 8 → 7/);
});
