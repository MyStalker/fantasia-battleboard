# Development Handoff

**Foundation status:** Architecture approved and documentation publication underway.
**Repository:** MyStalker/fantasia-battleboard (public; consider making private before adding campaign content)
**Working branch:** docs/milestone-0-foundation
**Stable branch:** main
**Implementation:** Not started. No live ChatGPT bridge or application has been tested.

## Approved direction
Local-first Windows browser editor, Python backend as warranted, versioned encounter JSON, portrait tokens, multi-level X/Y/Z positioning, Pathfinder 1e tactics, reversible validated commands, player-safe PNG exports, and a connected authenticated ChatGPT bridge.

## Safety and process
Main stays stable; merge approved tested feature branches after review. All player exports fail closed. Never invent player actions or mechanical outcomes. Keep secrets, tokens, and private campaign data outside this public repository. Record key decisions in ADRs and acceptance tests before implementation.

## Foundation artifacts
README.md, ARCHITECTURE.md, ROADMAP.md, CHANGELOG.md, docs/FEATURE_SPEC.md, docs/BRIDGE_PROTOCOL.md, docs/PF1E_RULES.md, docs/ACCEPTANCE_CRITERIA.md and ADR-0001 through ADR-0005.

## Verification
Documentation and JSON example sanity checks were performed when generating the source package. No executable game application exists yet. GitHub commit and branch verification should be recorded after publishing.

## Next step
Review and merge the foundation pull request. Then begin Milestone 1 on its own branch: versioned encounter state schema, authoritative state validation, deterministic movement updates, and save/load regression tests.

## Recommended thinking
Chat: High for spatial/state architecture review (Medium budget alternative). Work: Medium for ordinary implementation, High for state engine/bridge design and difficult regression issues.
