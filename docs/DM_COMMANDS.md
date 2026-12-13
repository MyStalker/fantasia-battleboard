# ChatGPT DM commands

Refresh the shared plugin after upgrading. Use the commands with your
campaign's prefix, such as `portia_read_dm_state` or `slate_run_combat_turn`.
The DM state includes private stats and notes. Use it in your DM chat.

- **Run a turn.** Read the DM state and consult the character sheets. Propose
  the NPC's action and use `run_combat_turn` with `preview_only: true` to
  validate the plan. After approval, submit the same plan with
  `dm_confirmed: true`. The tool can move the NPC, resolve one attack, apply
  HP damage, apply other supplied edits, and advance initiative in one
  undoable board revision. For multiattack, reactive abilities, and rulings
  outside the resolver, pause for the DM or use individual rolls and batch
  the confirmed edits. Resolve one turn against the revision it was
  approved for. If the board has changed, read it again and review the plan.
- **Edit the encounter.** `edit_encounter` supports the same validated
  operations for tokens, conditions, HP, initiative, arena, terrain, and
  effects that the editor uses. In Mystaria, use the dedicated native resource
  operations documented in [Combatant resources](../COMBATANT_RESOURCES.md);
  preview and return the digest, with DM approval. PF1e only: use a negative `adjust_hp.delta` for damage
  and a positive value for healing. To clear tokens in a rectangle, supply
  the area edges in grid squares. Selection is by token center, including the
  top and left edges. Preview area clears and bulk deletion, show the exact
  matches, then send the returned `preview_digest` with DM approval.
- **Use artwork.** Put the PNG in `local-data/inbox` on the host PC. Preview
  an artwork-only edit for its asset ID, then preview and approve a final
  batch that includes the artwork and assigns its ID to a token or arena.
  Set the field's player visibility and the artwork's `player_visible`
  flag when explicitly approved for sharing.
- **Check and recover.** Use `read_roll_log`, `undo_encounter`,
  `redo_encounter`, and `player_preview`. The preview uses the editor's
  player renderer and omits DM recovery data. To send the current player map
  directly into ChatGPT, use the campaign-prefixed `player_preview` tool.
  Its in-chat card loads the saved image separately and offers **Download PNG**.
  Old cards can reload their original image while the Battleboard PC and
  tunnel are running and the PNG is still in the board's exports folder.
  Refresh the shared plugin after updating to load the card. To recover a board, place an
  original Battleboard PNG in the inbox. Preview `recover_encounter_png`,
  then apply it with the digest and DM approval. The recovered board opens
  as a separate copy and can be edited locally.

Retry an edit or turn with the same request ID and arguments. The applied
revision can be recovered while its receipt remains in encounter history.
If saving fails after dice are recorded, retry the same turn on the same
revision to reuse the roll. Undo and redo affect the board. The dice log
retains the original rolls for review.
