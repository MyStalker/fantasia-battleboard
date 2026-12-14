# Stage 5j — Toxicity, Hex and psychic exceptions

## Authoritative source mapping

Current additive HP/d20 only, MyStalker/mystaria-codex main pinned
`bd5f666a7c9f2ded604dd5310fb0b9a823e50d46`.

- `42_Chyrin_Lovecraft_and_Alchemy.md`, December 1 “Approved core: Toxicity”,
  “Approved Lovefeeding and Afterglow” and “Toxicity calibration”: ongoing
  separate active contributions, instant residual, effective T=max(0,
  active+residual−Afterglow), effective ordinary status HP H incl Hero floor
  of 25% max ordinary HP. Dynamic severity at 1×/2× H; persistent (no ordinary
  3-round expiry); half newly gained Toxicity ordinary HP damage at threshold,
  end-turn excess max(0,T−2H), both bypass Shimmer. Exact full-dose vs excess,
  suppression, trigger/order/rounding and knockout rules unresolved. Ordinary
  magical healing residue half actual HP healed, crafted healing half
  unmodified base healing, Mana 4× unmodified base MP, Painkiller half base
  Shimmer restoration (family assignments in same owner and player discipline
  guide), Light/Standard/Heavy/Extreme approved ladders. Afterglow 5× actual
  eligible MP drained, replacement not stacking, ten minutes, actual direct
  transfer retains expiry. Once-per-target reset scope open. Purgation newest
  first, Bloodwash oldest first, Cleanse active only, residue requires qualifying
  rest, normal active effects end on sleep except specific Mutagen. Partial
  removal, food/Fusion/Delivery combinations and potion-effect strengths may
  require reviewed manual calculation. No old wound/percentage Toxicity.
- `20_Nymbrin_Wetcraft_and_Hexen_Canon.md`, November 25 “environmental Haze
  exposure calibration”, “chronic Hex, inoculation and medical care” and
  “Hex exposure, medical crisis and treatment”: 10 acute buildup per actually
  absorbed rapid particle; effective Haze I/II no routine, III 5/minute,
  IV 10/turn, V 40/turn, qualifying spell-cloud 1× source Power per affected
  turn; one environmental application per status/turn. Acute Hexed I/II,
  Sickness, Coma at 1×/2×/4×/8× applicable effective threshold. Keep chronic
  particles/inoculation separate; subclinical ≥0.5× prompts chronic review,
  lower repeated near-threshold exposure may also matter. One medical crisis
  outcome: 10/50/40 recovery/transformation/death at Q0, transfer 10
  percentage points death→recovery per highest effective Quality capped at
  40. No random roll or automatic mutation, death, sheet update. Actual
  clinical timing, clearing, mana reservoir eligibility/rate and HP overflow,
  chronic conversion and lasting biological complications unresolved.
- `15_Naga_Psycraft_Canon.md`, November 20 “Mental status thresholds 1×/4×;
  Finisher requires strong Charm”, “Psychic emotional control, subtle Cipherlight,
  and physical Finishers”, “Finisher interruption, Charm refresh, modular
  status duration”, “Universal active-status reduction and severity downgrade”;
  parallel current HP/d20 owner `35_Magical_Media_and_Contests.md` and
  `public/players/conditions.md`. Two mental severities at 1× and 4× effective
  applicable status HP; accumulation and reviewed release distinct. Confusion/
  Anger/Fear 1/3 rounds; Sleep up to 3 rounds/1 minute, Charm 3 rounds either tier,
  actual additional status release refreshes. Charm/Sleep half applicable
  status Power; general delivery and critical rules. Actual status-source
  and competing-source legality, control/path decisions, timing, duration
  price and out-of-combat hypnosis remain DM adjudication. Charm I −2 Attack
  and ×0.8 attack Power only against actual charmer; Charm II allegiance
  change. Finisher eligibility on actual Sleep or Charm II, never Charm I.
  No automatic Finisher, forced player choice, direct allegiance mutation,
  attack redirection or guaranteed hit. Actual Charm-breaking attack by
  source or actual ally breaks after resolution; actual Sleep wake via lawful
  intervention. D3 Confusion 1 redirect valid alternate, no alternative
  harmless failure/direction; 2 waste, 3 intended. Actual attack/resource
  expenditure remains separate.
- `42_Chyrin_Lovecraft_and_Alchemy.md` Biochemistry catalogue gives Antidote
  a specific poison-buildup counter with QI–V 20/50/100/150/200 **working
  calibration baselines**, not declared final numerical rules; Toxochemistry
  catalogue explicitly undeveloped. No invented poison names, damage, tiers
  or application. Existing generic custom status and actual delivered
  reduction support DM-authored poison tracks/Antidote; actual dose and
  Antidote Light-category Toxicity handled separately. No automatic recipe
  potency or item action.

## Engine, UI and persistence

**Statuses → Toxicity, Hex and psychic conditions** provides preview and
apply controls for the three reviewed exception families. Optional token
records distinct from generic ordinary statuses because Toxicity is dynamic,
Hex has four medical bands and a separate medical crisis, and psychic pools
must remain unreleased. Existing generic records are valid/manual; reconcile
duplicates before using dedicated operations. No direct generic token
property edit of managed exception pools. All calculations/inventory refs
synthetic; no actual spell automatically consumes MP, gives an extra action,
changes a persistent sheet or makes a player decision.

Toxicity:
- Active list of named actual effects with stable IDs and separate residue;
  displayed effective severity and tick reference reevaluate from actual
  current ordinary Health (unknown effective HP is unknown, not invented).
- Approved base dose calculation or DM actual reviewed amount; actual restored
  HP/MP is separately accounted by existing resource/actions; actual potion
  consumption/inventory/eligibility is reviewed. Afterglow operation records
  actual already-drained eligible donor MP, no second autonomous drain or
  transfer; one donor ID retained until explicit reviewed reset, no invented
  reset interval. Whole transfer only; split unresolved. Elapse confirmed
  in-world seconds; no wall-clock or round-seconds assumption.
- Gain preview reports half-gain reference where applicable; requires explicit
  actual damage even if zero; never resolves full-vs-excess or timing
  silently. End-turn tick raw excess reference and explicit integer rounding;
  automatic mode applies only safe positive-remaining ordinary Health and
  never consumes or activates Shimmer. Unknown/zero-reaching or exceptional
  knockout/Guard routing is manual actual HP damage, no double charge.
  Blank damage gives preview only; cannot commit until reviewed. A current
  affected turn requiring a Toxicity tick cannot advance without recorded
  review, including after a prior Burning tick changes Health. Confirm actual
  ordering; a reviewed tick cannot be reapplied to same token/round.
- Actual whole-contribution cleanse selection and reviewed budget; Purgation
  newest and Bloodwash oldest. Cleared named benefit leaves active list with
  its associated Toxicity. Residue unaffected by active cleanse. Qualifying
  rest clears residue; distinguish actual sleep ending ordinary active effects,
  not eligible persistent Mutagens. No inferred rest healing or Afterglow
  time passing. Review explicit source/effect loss separately if external.
- Technical storage bounds only (existing numeric ledger limits), no gameplay
  hard cap, no rejection of further potion use.

Hex:
- Acute buildup uses supplied actual applicable specific resistance/threshold,
  not an inferred unadjusted HP, and reevaluates on qualifying exposure/actual
  reduction (not spontaneous HP loss). Review actual clean-air reduction
  amount, no guessed removal rate; chronic burden/inoculation are explicitly
  reconciled separate quantities, not converted from acute points or used
  to silently overwrite persistent base attributes.
- Environmental cloud/effective Haze exposure once per actual affected turn;
  effective tier and real exposure/filtration supplied by DM. Haze III uses
  actual elapsed minutes, no conversion of rounds into seconds. No ambient
  uptake from tier I/II.
- At 8× a distinct open medical crisis prevents ordinary actions and paid
  movement until actual medical review/closure; lowering buildup alone does
  not imply recovery from coma. Actual effective treatment highest Quality,
  one DM-supplied D100 per crisis, deterministic probability outcome; no
  automatic HP/character/race/mutation/fatality write. Close only below coma
  threshold and reviewed outcome or actual exceptional treatment. Acute MP
  drain requires explicit eligible personal/applicable enchanted/implement
  pool IDs and actual amounts, no universal rate/order; actual HP outcome
  only after confirmed eligible pools emptied, separately manually routed.
  Not an automatic mana transfer or generic drain of arbitrary resources.

Psychic:
- Track actual source ID, supplied threshold, buildup and released severity,
  independent actual active duration in rounds or seconds. No automatic
  promotion from buildup-only contact or HP change. Review actual release
  on qualifying trigger, including same contact. Base duration exact except
  Sleep up-to limits; paid actual triggering-spell extension explicitly
  reviewed. Actual elapsed duration must be recorded in its own unit (no
  inferred seconds, no automatic uncertain initiative timing). Ordinary
  buildup due round tracked; carried clocks must be reviewed before adding
  or releasing; active expiry and buildup expiry separate. Actual reduction
  immediately downgrades/ends released status; remaining duration after a
  downgrade retained until actual DM ruling. Competing psychic pools with
  different source require reconciliation.
- Sleep blocks ordinary actions/paid movement/prepared defenses under actual
  active sleep; separate actual wake, Charm break, reviewed ending. Charm I
  modifiers and eligible mental Finisher evidence private. Anger, Fear,
  Charm II and Confusion actual intended targets/behavior remain DM/player
  adjudicated within approved limits; D3 receipt is a review, no automatic
  action execution or attack retargeting. One reviewed D3 per exact current
  qualifying action, alternate target exact ID supplied when lawful.

Full private JSON/portable bundle, undo and confirmed journal preserve records;
read DM state gives private `status_exceptions` derived references. Old saves
load unchanged; new optional fields require current app. Token presets and
legacy limited PNG recovery omit new encounter-specific statuses as they
already omit ordinary native status tracks, so cannot accidentally clone
private/toxic/mental state into other characters or leak new private fields.
Full save is needed to recover these effects. Visible badge only when DM
selects visibility; prior deferred general PNG privacy issue PR #50 unchanged.

## Existing authenticated interface

Exact encounter, revision, preview_digest, explicit DM confirmation and same
request UUID for identical retries; private ordered receipts:
- `update_mystaria_toxicity {token_id,method,inputs,reason}`: gain
  `{contribution:active|residual,effect_id:null|id,name,basis:{kind:reviewed|actual_healing|healing_potion|mana_potion|painkiller,value}|{kind:recipe,category:light|standard|heavy|extreme,quality:1..5},persists_sleep,damage_hp:null|integer,damage_mode:automatic|manual,visibility}`;
  tick `{damage_hp,damage_mode}`; cleanse `{method:purgation|bloodwash|cleanse,effect_ids,budget}`;
  rest `{sleep}`; afterglow `{donor_token_id,actual_mp_drained}`;
  transfer_afterglow `{recipient_token_id}`; age `{seconds}`; release_donor
  `{donor_token_id}`; visibility `{visibility}`.
- `update_mystaria_hex`: expose
  `{basis:{kind:points|particles|cloud,value}|{kind:ambient,tier,minutes},threshold,environmental,crisis_id,visibility}`;
  reduce `{amount,threshold}`; drain `{eligible_pool_ids,mana_drains:[{resource_id,amount}],health_damage,damage_mode}`;
  treat `{quality}`; resolve_crisis `{d100}`; close_crisis
  `{exceptional_treatment}`; chronic `{burden_particles,inoculation}`;
  visibility `{visibility}`.
- `update_mystaria_psychic`: contact
  `{profile,source_token_id,threshold,application:{amount}|{power,delivery,incapacitating,critical},release,duration:null|{unit:rounds|seconds,remaining},extended,visibility}`;
  release `{profile,duration,extended}`; reduce `{profile,amount,threshold}`;
  elapse `{profile,unit,amount}`; wake/end/remove_inactive `{profile}`;
  break_charm `{profile,attacker_token_id,actual_ally}`;
  clock `{profile,buildup_due_round,clear_buildup,end_active}`;
  confusion `{profile,action_id,d3,intended_token_id,alternate_token_id}`;
  visibility `{profile,visibility}`.
- Review `changes.toxicity_events`, `hex_events`, `psychic_events`,
  `status_exceptions`, existing HP/resource/action journal. NPC sequence does
  not implicitly execute these standalone operations or player choices.

## Remaining

No finalized poison profiles or exact natural Hex damage/clearance, Toxicity
knockout/rounding/trigger ordering, or full mental behavior/Finisher pipeline.
Air, other ability-specific targeting/control and unresolved effects still
DM-reviewed, not invented. Next priority is conditional sequence/handoff
integration and final real Windows/browser/hosted MCP verification.

Verification: 241 Python and 62 Node tests pass, including synthetic authenticated
bridge/editor, PF regressions, schema, undo/retry, resource and timing checks.
JavaScript module syntax and unique HTML IDs checked.
