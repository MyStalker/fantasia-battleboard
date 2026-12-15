# Stage 7c-b — durable encounter performance and release readiness

## Scope and method

Starting main: `f30bc0f5ede6e369f986a415f9fe3542059d0d18` (PR #78).
Use Python 3.10+ and the existing local-first engine. No external services,
private campaign records, live board, rules changes, migration, replay of
real player actions or modification to PNG metadata are involved.

From the repository root, run:

```powershell
py -3.10 -m battleboard.performance_smoke --tokens 64 --terrain 128 --turns 48
py -3.10 -m battleboard.performance_smoke --tokens 64 --terrain 128 --turns 96 --attacks
```

On Linux, use `python` in place of `py -3.10`. The harness creates a fresh
temporary directory, four initiative participants (three synthetic NPCs and
one explicitly synthetic PC), additional nonparticipating tokens and stone
editor cells. Each turn is previewed and durably committed through normal
engine commands. The attack workload adds fixed-roll Quick Attacks and
asserts deterministic Health and attack-receipt totals. It verifies
previous/next revision handling, original request receipt, ordered journal
page, exact reload, stale revision rejection, undo, redo, corrupted-primary
recovery from the saved backup, explicit lost-revision gap and a second
reload. It never accepts a live save through its CLI. Timings are descriptive;
there is no machine-dependent timing assertion in the regression suite.

## Measured comparison

One representative 64-token, 128-cell, 48-turn run on the Linux development
host; numbers vary by machine, disk and concurrent activity. Save sizes
refer to the primary after 48 turns, before undo/recovery, excluding its
backup. Baseline used the original source with the same pass-turn workload.
The compact run overlapped a smaller profiling run, so times are indicative,
not controlled benchmark guarantees.

| Measurement | Original | Optimized |
|---|---:|---:|
| Primary JSON bytes | 7,448,049 | 3,481,424 |
| Median durable commit | 282.1 ms | 157.6 ms |
| Median final five commits | 524.1 ms | 304.2 ms |
| Median preview | 6.7 ms | 6.1 ms |
| Reload | 224.7 ms | 253.6 ms |
| Undo | 584.1 ms | 375.3 ms |
| Redo | 540.6 ms | 290.5 ms |
| Recovery | 509.2 ms | 274.0 ms |

Approximately **53% less disk space** and **44% lower median durable commit
latency** in that sample. Reload is not demonstrated to be faster. A
separate 96-turn run with 72 deterministic attacks against the synthetic
Health pool verified all assertions: 15,193,558 bytes, 499.2 ms median
commit, 1,044.3 ms median last five commits, 14.5 ms median preview,
798.2 ms reload, and 1,380.7 ms recovery.

A smaller profiled run identified parsing and validating the complete
previous durable session (including undo and recap snapshots) as the main
remaining cost. Retain this integrity check. Full recap and undo data still
grow with long combats; do not promise constant-size saves or constant
commit time. Consider reviewed format-level snapshot deduplication only if
real Windows measurements warrant it, with compatibility and exact
recovery evidence.

## Implementation and safety

- Write compact sorted UTF-8 JSON, without changing any data or schema
  version. Legacy indented saves remain readable; the first new commit
  preserves the previous primary's exact raw bytes as its normal backup.
  No save needs conversion ahead of opening. The original lock, validation,
  semantic conflict comparison, fsync, atomic replacement and recovery
  logic are unchanged.
- The bridge, DM commands and conditional NPC plans now search retained
  request metadata directly, rather than copying the complete mechanical
  journal just to find a request. Only a matching journal receipt copies
  detailed mechanical changes; pure previews skip the duplicate-request
  lookup. Preserve current history precedence, legacy PF1e grouped IDs and
  Mystaria extended journal receipt recognition, digest checks and retention
  limits.
- No recap compression, mechanical log removal, rules, token changes,
  export/metadata changes, journal coverage change, or reduction in
  persistence validation. Original PNG metadata remains private as before.
- Regression tests cover old indented saves for both rulesets, exact
  backup bytes, non-ASCII token text, genuine same-revision external
  conflict, duplicate-key rejection regardless of formatting, extended
  receipt identity beyond bounded history, and a short disposable
  attack/recovery workload. Existing full Python/Node suites remain the gate.

## Operator release gate

The source-stage tests run offline on Linux. Windows launcher, responsive
browser/PNG rendering, portal authentication and remote Slate registration
still require disposable Windows smoke per
[Windows release guide](docs/WINDOWS_RELEASE.md). Host availability and an
approved dedicated private publication destination are separate from this
source-stage check. Never publish or modify a real encounter to exercise
this checklist. Repository rollback uses reviewed revert PRs and fixed
pre/head/post-merge branches; local recovery uses the verified previous
save backup, not a source checkout.
