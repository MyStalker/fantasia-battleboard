// Browser capability guard. The authoritative ruleset/version lives in the save;
// never silently fall back to Pathfinder for a tagged or unknown encounter.
export function usesPathfinder(state) {
  return state?.schema_version === 1 && !state.ruleset ||
    state?.schema_version === 2 && state.ruleset?.id === "pf1e" && state.ruleset?.version === "legacy-1";
}

export function usesMystaria(state) {
  return state?.schema_version === 2 && state.ruleset?.id === "mystaria" &&
    state.ruleset?.version === "hpd20-2026-12-12-c8";
}

export function rulesetLabel(state) {
  if (usesPathfinder(state)) return "Pathfinder 1e";
  if (usesMystaria(state)) return "Mystaria · Manual board";
  return "Unsupported ruleset";
}

export function tokenSharingFields(state, fields) {
  return usesPathfinder(state) ? fields : fields.filter(field => field !== "ac");
}
