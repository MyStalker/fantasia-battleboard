# Dice and combat rolls

Open **Dice & roll log** in the DM editor. Pick a die or type a formula, add an
optional label, then select **Roll**. Use **Refresh log** to see rolls made by
ChatGPT. Expand an entry to see its dice and modifiers.

Supported dice are d2, d3, d4, d6, d8, d10, d12, d20, and d100. Use d% for
percentiles, with results from 1 through 100. Examples include `1d2`, `1d100`,
and `2d6+5`. A formula may roll up to 100 dice of one size.

In ChatGPT, select the tool for your encounter and approve the action before
rolling. `roll_dice` accepts up to 20 labeled formulas. `resolve_attack`
uses one attack's verified sheet inputs, including the applicable AC, threat
range, critical multiplier, typed damage, and defenses. It records the attack,
confirmation when applicable, damage dice, adjustments, and total damage. Use
the same request UUID and arguments to recover a result after a timeout.

The resolver checks AC before rolling confirmation or damage. Confirmed crits
reroll eligible damage with its modifiers for each multiple. Flag precision
damage and extra weapon dice as ineligible. Supply the applicable DR and
whether the attack bypasses it. DR is deducted once from the hit's physical
damage. The resolver uses the supplied save-for-half result, then subtracts
energy resistance, then adds 50% to the remaining damage of each vulnerable
energy type, rounding down. If a ruling requires a different sequence or
effect, use individual rolls and adjudicate it separately. The resolver reports
damage for DM review. HP changes are made separately in the editor.

The DM log shows the latest 50 entries. The roll database sits beside the
encounter save as `<save>.dice.sqlite3`. Keep it with the save to retain
older roll receipts. Rolls are independent of map undo and excluded from
player exports, encounter ZIPs, and PNG recovery.
