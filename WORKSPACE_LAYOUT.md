# Stage 7b-b — map-first responsive workspace

This is an evolutionary layout change to the existing local browser editor.
No new UI framework, database, network service, calculation, schema, command
or ruleset change. The original Fantasia application and Pathfinder behavior
remain supported. Mystaria places its native action/status and resources
controls alongside the shared battlefield tools.

## Daily DM workflow

- **Focus map** hides both the inspector and initiative dock in one click.
  **Restore panels** returns their exact prior open/closed combination.
  The selected token, current panel, canvas state, encounter and revision
  do not change. Opening either dock explicitly while focused leaves focus
  mode and opens only that dock. The existing Initiative button and new
  Inspector button independently show/hide their respective panels.
  Unchanged-revision form drafts and scroll positions survive hiding and
  reopening; a changed board revision still requires existing fresh state
  and review. The map resizes through its existing ResizeObserver. Use Fit
  explicitly to reset pan/zoom; focus does not alter them.
- The inspector has one always-available **Selected combatant** picker
  (rather than a picker buried in Tokens), a private compact summary, and
  an **Active turn** button to select the current actor without navigating
  away. Mystaria map selection keeps the current token-oriented combat
  panel (including Actions, Movement and Targeting); explicit picker
  selection stays on the current panel. Pathfinder retains its normal
  map-click-to-Tokens behavior. Terrain selection retains its normal
  contextual handling. Panel availability is checked from the ruleset;
  changing to a ruleset without the selected panel falls back to Tokens.
- Private selected-token summaries show actual independent Health, Shimmer
  and Mana values and a count of separate equipment/other reserves in
  Mystaria. Unknown values display `?`, never zero or full by inference.
  Actual known current and positive known maximum get a proportional
  colored indicator; otherwise no inferred fill. The complete reserve
  details remain in Combatant. Pathfinder shows its own HP and AC instead,
  and no Mystaria controls. These summaries are editor-only, not new
  player-visible data.
- The battlefield toolbar always shows ruleset, arena dimensions and the
  actual initiative boundary. Mystaria adds the current tracked action
  availability and an explicit pending/closed-turn or uninitialized-ledger
  note; this is the existing action-budget calculation, not a new rule or
  automated advance. No player decision is made by the status ribbon.
- Grouped Combatant & Turn versus Battlefield panel navigation keeps all
  original panels, labels and commands, while the main map has a smaller
  toolbar. **Encounter tools** contains history, new encounter, saved
  tokens/encounters and PNG recovery. Undo/Redo, Dice & Log, Initiative,
  Inspector, Focus map, Player preview, range/distance, side view and zoom
  remain directly accessible. **Map options** contains grid, trails,
  clearing trails and snapping. Menus are keyboard-accessible native
  details controls and dismiss on Escape or an outside click. Command and
  error status is now app-wide, visible even with both docks closed.
- No mechanical operation is sent by layout controls or token/panel
  navigation. No change to encounter saves, game rules, player-facing
  export/metadata or remote integration.

## Responsive behavior

| Width | When both docks are open |
|---|---|
| Above 1350 px | Map, inspector and initiative in three columns. Inspector and initiative widths are bounded. |
| 761–1350 px | Map occupies the full workspace height and remaining width; inspector and initiative stack in one side column (rather than squeezing the map or moving initiative below the map). Both side panes scroll independently. |
| 760 px and below | Map first, inspector and initiative below, page scrolls vertically. Focus map can remove both panes. App status stays sticky near the bottom on mobile. |

Header wraps naturally instead of reserving a fixed 64 px while its controls
wrap. Short desktop viewports get a vertically scrollable minimum workspace
rather than clipping the map or forms. The inspector context and navigation
stay above an independently scrollable form area. Long labels/values wrap;
no horizontal overflow is intentionally introduced. Screen breakpoints are
UI layout decisions only (not grid or movement rules).

## Verification and limits

- 267 Python and 71 JavaScript tests (338 total), including ruleset isolation,
  pure dock/focus transitions, no mutation of presentation state, preserved
  DOM/form identity on hide/restore, exact active turn/action summary,
  unknown resources, static module serving, HTML control IDs and
  balanced markup. Existing Python/Node geometry, operations, saves,
  exports, authentication and Pathfinder regression suites pass.
- All 357 original editor IDs retained; 365 unique IDs after the change.
  All original panel IDs remain available under their existing rulesets.
  Editor/module syntax and diff checks pass.
- Local synthetic fixture server starts without the portal. Attempted
  visual smoke with Playwright, but the executor's installed Chromium
  launcher has no browser executable and no cached browser binaries.
  Therefore no rendered viewport/screenshot, real resize/scroll visual
  validation, or Windows/hosted usability claim is made. On an updated
  Windows install, inspect wide desktop, 1280×800 with both docks, narrow
 /mobile, focus restore, long names, menus and each rule's forms with a
  disposable synthetic board. Verify drafts, canvas pan/zoom, selection,
  error visibility, no state revision changes from UI layout, player PNG
  and native/manual workflows before marking release-ready.

The next UI slice can build a compact private mechanical event-log view
and workflow shortcuts using the existing journal/validated commands;
no need for a new state engine. Direct current-sheet adapter still awaits
an approved current d20 export format. Hosted Slate tool registration,
real private archive publication and Windows visual/functional smoke are
separate outstanding release steps.
