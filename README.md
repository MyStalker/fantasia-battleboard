# Fantasia Battleboard

A local-first tactical battleboard for tabletop RPGs, initially Pathfinder 1e. Built for a Windows DM editor and portrait-based PNG snapshots with embedded tactical recovery data.

**Status:** The offline editor, encounter state engine, and PNG export and recovery are implemented and tested.

## Foundations
- Browser battlefield editor, configurable maps, portrait tokens, HP/AC, terrain, flight and altitude.
- Authoritative versioned encounter state, independent of rendering.
- DM/player projection separation: the rendered map shows classified player information.
- Restricted authenticated command API for local ChatGPT Work token edits and remote ChatGPT moves.
- Offline manual operation without a connected AI.
- GitHub feature branches, acceptance criteria, ADRs, and verified handoff notes.

Start with [ARCHITECTURE.md](ARCHITECTURE.md), [ROADMAP.md](ROADMAP.md), and [docs/FEATURE_SPEC.md](docs/FEATURE_SPEC.md). See [HANDOFF.md](HANDOFF.md) for the latest development checkpoint.

## Run the manual editor

On Windows, double-click **Start-Battleboard.cmd** and keep the console open while you play. A fresh
checkout creates a blank offline encounter. An existing dedicated bridge encounter reopens on the
same address with its local bridge. See the [Windows setup and release checks](docs/WINDOWS_RELEASE.md)
for prerequisites, backups, and restart instructions.

From the repository root on Windows, open the sample encounter with Python 3.10 or newer.

```powershell
py -3.10 -m battleboard.editor --demo --open
```

The editor runs locally and saves after each committed edit. See the [manual editor guide](docs/MANUAL_EDITOR.md) to create a blank encounter, choose a save path, or move a save with its artwork.

Use [Player preview](docs/MANUAL_EDITOR.md#share-a-player-map) to review and download a player-facing PNG. Original
exports embed the full tactical state for recovery, including DM-only fields.

The [map-first workspace](WORKSPACE_LAYOUT.md) provides independent Inspector and Initiative docks, **Focus map** / **Restore panels**, a global selected-combatant picker, private ruleset-specific resource summaries, and grouped combat and battlefield panels. New encounter, recovery and presets are under **Encounter tools**; grid, trails and snapping are under **Map options**. Mystaria **DM log** opens the [private mechanical history and local handoff panel](MECHANICAL_HISTORY_EDITOR.md), including exact committed receipts, coverage gaps, local confirmed handoffs and private report export.

Use the [local bridge](docs/BRIDGE_PROTOCOL.md#use-the-local-bridge) to apply token edits from ChatGPT Work, or [connect remote ChatGPT](docs/BRIDGE_PROTOCOL.md#connect-from-remote-chatgpt) for direct moves. The editor's **Undo history** can restore several saved changes at once.

## Choose a ruleset

The browser **New encounter** action defaults to Mystaria with Pathfinder 1e
as the alternative; it creates a separate offline save. On Windows,
**Start-Mystaria-Battleboard.cmd** opens the dedicated `local-data/mystaria.json`
on port 18876. The existing **Start-Battleboard.cmd** retains its existing
Pathfinder/connected save workflow. Opening an existing save never converts it.
Mystaria is currently a manual board with native terrain categories, water depth
and geometric distance previews. The Movement panel supports turn-specific
ordinary/Dash/Double Dash budgets, preview/commit paths and DM-adjudicated
movement costs. See [movement system](MOVEMENT_SYSTEM.md). The **Combatant** panel records Health,
Shimmer, personal Mana and independent reserves, supplied attributes/defenses, and DM-adjudicated
emergency Break. See [combatant resources](COMBATANT_RESOURCES.md). The **Actions** panel and native initiative track a shared two-action budget,
Quick/Full commitments, preparation, interruption and DM turn holds. See [Action economy](ACTION_ECONOMY.md).
Preview and confirm one committed [direct attack](DIRECT_ATTACKS.md) with physical, energy or
mixed damage, critical confirmation, relevant defenses and Health/Shimmer routing.
The same form supports [Pressure and control maneuvers](PRESSURE_AND_MANEUVERS.md)
with DM-adjudicated effects. The [Statuses panel](STATUS_BUILDUP.md) tracks
received buildup, independent clocks, severity, and legal reductions. Explicit CLI example:

```powershell
py -3.10 -m battleboard.editor --ruleset mystaria --file local-data/mystaria.json --port 18876 --open
```

See [ruleset architecture](RULESET_ARCHITECTURE.md) for the exact phase boundary.
The player-export filtering patch was deferred; existing recovery PNG metadata
is unchanged.

## State engine

Use Python 3.10 or newer. From the repository root, run `py -3.10 -m unittest discover -s tests -v` on Windows. The [state engine guide](docs/STATE_ENGINE.md) documents the Python API, commands, and recovery procedure.

For disposable larger Mystaria encounters, run `py -3.10 -m battleboard.performance_smoke --tokens 64 --terrain 128 --turns 96 --attacks` (or `python` on Linux). See [performance and release readiness](PERFORMANCE_READINESS.md) for measured results and safety boundaries.

## Repository separation
This repository holds application design and code, not Fantasia campaign canon or Mystaria bridge code. Do not commit private character art, spoilers, credentials, or encounter data to this private repository.

## Development policy
ChatGPT is authorized to merge Battleboard pull requests after verification. Routine merges require no manual action from the repository owner.

1. Start each stage from the current `main` on a dedicated branch and open a pull request. Review the diff against the stage's acceptance criteria.
2. Verify the exact PR head against the current base. Require a clean merge, all applicable tests to pass, and all required checks and reviews to be satisfied. Wait for pending checks. If tests fail, a conflict exists, required checks are missing, or the result cannot be verified, leave the PR open and report the blocker. For documentation-only changes with no applicable tests, review the entire diff, verify affected links and claims, and record that verification in the PR.
3. Before merging, create and verify `backup/pr-<number>-before-merge` at the current base and `backup/pr-<number>-reviewed-head` at the verified head. Keep these branches fixed. If either commit moves before the merge, repeat the checks and use new backup names for the new commits.
4. Merge through GitHub with the verified head SHA and honor repository protections. Confirm the PR is merged and its resulting commit is on `main`. Create and verify `backup/pr-<number>-after-merge` at the resulting commit and report the PR, commit, and backup branches.
5. If a merged change needs to be undone, open a revert PR and apply the same checks. Preserve the backup branches and shared history.
