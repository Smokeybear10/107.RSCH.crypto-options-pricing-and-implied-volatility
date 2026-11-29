# Protocol 008-O: SOL 14-day returns after reading-robust Item 3.02 SOL-treasury 8-Ks (exploratory association screen)

## Status
- **Pre-registered before any real outcome.** No filing was retrieved for this stage. No real feature, threshold, coefficient, return or PnL was computed, and the SOL/BTC files were hashed, never parsed. The code ran on synthetic fixtures only.
- **Runs only after the metadata stage.** It needs 008-M v1.2's `metadata-out-001` with status `METADATA_ACCEPTED_ASSUMED_LAG_SCREEN_ONLY`. Until then, `p008o.py` stops at DATA GATE.
- **Needs an independent review before the real run.** The review must come from someone who did not write this stage. It should cover this document, `p008o.py`, the fixtures and the mutation report.
- **Prior results stand.** Protocol 007a v1.1 stays NOT SUPPORTED. Protocol 008 and 008-M v1.0, v1.1 and v1.2 are preserved unchanged, and 008-O only reads them.
- **Acceptable outcomes:** DATA GATE, MEASUREMENT GATE, INCOMPLETE or NOT SUPPORTED. A positive result would be an association, not alpha.

## What changed since protocol 008, and why
Protocol 008 was paused by root's preflight review (`root-preflight-review-008-001.json`). Its four findings were:
- the filing date is not an exact public timestamp;
- Item 3.02 plus a treasury phrase is not a verified cash raise;
- the "same-issuer" placebo was not issuer-matched;
- the search-health checks were incomplete.

008-M v1.0–v1.2 answered these at the metadata level:
- reading-robust acceptance timing with an ASSUMED 90-minute public lag;
- honest proxy labels (`PHRASE_MATCHED_ITEM_3_02_8K`, financing `UNVERIFIED`);
- as-of same-issuer comparators that use only earlier metadata. v1.2 makes this hold by construction after the independent review of v1.1 found a look-ahead: in v1.1, a later co-registrant filing could change an earlier row;
- search-health gates and full denominators.

008-O is the separately frozen outcome stage that 008-M names as its admissible next target. It keeps the protocol 008 engine and changes only the following:

| Part | Protocol 008 | 008-O |
|---|---|---|
| Event source | its own EDGAR full-text pages | 008-M v1.2 accession table. The frozen `p008m.py` is re-run on the captured runs and must reproduce the stored `metadata-008M.json` digest and `accessions-008M.csv` bytes |
| Primary | any 8-K with Item 3.02 | role `PRIMARY_PROXY_3_02` with availability `REGULAR_WINDOW_READING_ROBUST_ASSUMED_LAG` |
| Decision instant | file date + 1 day, 00:00 UTC (date alone) | `decision_utc` from 008-M: the next 00:00 UTC at or after the latest candidate acceptance + 90 min. For every robust row this is acceptance date + 1 day, which is checked |
| Comparator | every non-3.02 matching 8-K, minus same-day primaries | role `COMPARATOR_SAME_ISSUER_CANDIDATE` with `ELIGIBLE_ASOF` (a strictly earlier resolved primary of a shared CIK), deciding on a day with **no resolved primary decision in the preceding 14 days** |
| Issuer (C1, C9) | every filer CIK | the smallest filer CIK of a filing (the 008-M convention), so co-registrants count once |
| Labels | "placebo", "PROVISIONALLY SUPPORTED (EXPLORATORY; not alpha)" | "comparator" and C5 `C5_beats_asof_same_issuer_comparator`; "PROVISIONALLY SUPPORTED (EXPLORATORY ASSOCIATION SCREEN; assumed lag; not alpha)" |

Unchanged from protocol 008:
- the calendar;
- the features: 7-day SOL and BTC momentum observed by T 00:00;
- entry and exit: SOL close of the candle at T 00:00 → T+14 00:00;
- the delayed-entry stress, T+1 → T+15;
- the one-position causal schedule with UNRESOLVED trades;
- the prior-matured expanding OLS benchmark (rows j ≤ T−15, ≥ 300 rows, pivot 1e-10);
- the costs: S0, S1 10 bps, S2 Kraken dynamic taker + 2.1 bps, S3 62 bps;
- the month-cluster bootstrap: mulberry32 seed 8008, 10,000 replicates;
- the $1k / $10k cash replay;
- criteria C1–C9, with thresholds unchanged, and the decision precedence.

**Why the 14-day clear window.** The first fixture run used protocol 008's comparator rule. In the planted-flow world the comparator trades often opened inside the 14 days after a primary, so they shared the planted drift: C5 then failed even when the flow was real (planted 1%/day: 1 of 4 seeds supported).

The window removes that overlap without using any later information. A resolved primary's decision day is known (under the assumed lag) by the comparator's decision day. With the window, planted 1%/day was supported in 2 of 4 seeds.

The change was made before any real data, on synthetic evidence only. It is recorded in the fixture report (`design.history`).

**Reading-dependent primaries are not removed from comparator days.** Their decision instant is unknown. This is a limitation.

## Hypothesis (fixed before outcomes)
- **Claim screened.** Phrase-matched Item 3.02 SOL-treasury 8-Ks, accepted inside EDGAR's regular window under every candidate reading of `acceptanceDateTime`, are followed by higher 14-day SOL returns. The comparison is against:
  - momentum (C2);
  - drift (C4);
  - the same issuers' non-3.02 SOL-treasury 8-Ks (C5).

  The result must survive costs (C3, C7) and must not rest on outliers (C8) or one issuer (C9).
- **Not claimed:**
  - mandate-driven buying, closing or cash proceeds;
  - SOL allocation, purchase size or venue;
  - historical index availability.

  These remain permanent 008-M DATA GATES.
- **Rival explanations:**
  - **attention:** the comparator, C5;
  - **reverse causality:** the momentum benchmark, C2; absorption is not proven;
  - **common beta:** BTC momentum;
  - **one issuer:** C9.

## Inputs (`protocol-008O-inputs.json`; paths relative to `/Users/thomasou/sol-research-staging-20261115/data`)
| Input | Status | Pin |
|---|---|---|
| Evidence (11 files) | local | sha256 each. Covers: the 007a BTC acceptance, freeze and verdict files used by 008; the 008 freeze record; the root preflight review; the native 008 fixture audit; the root 008-M handoff review; the independent review of 008-M v1.1; the 008-M v1.2 freeze record |
| 008-M v1.2 | local, frozen | list `protocol-008M-v1.2.sha256` = 8d1fa5f0…. Inside it, `p008m.py` ae04e4b4…, the plan 3f4c5eb0… and the inputs 4e18fec6… must match. The code and plan values are also hard-coded in `p008o.py` |
| 008-M metadata outputs | **not yet produced** | `protocol-008M-v1.2/metadata-out-001/{metadata-008M.json, accessions-008M.csv}`, written by `protocol-008M-v1.2/run_008m_v12.py` after the capped, attended SEC pull |
| SOL hourly CSV | local, exposed | 5e41eccf…, exact header |
| BTC daily (6 bodies, receipts, STOPPED) | local (root's 007a v1.1 capture) | every file pinned. Manifest 20cf69a6…; canonical requests f15a83a6… |

008-O makes **no network request**. The SEC requests belong to 008-M (≤ 20 GETs, Thomas-attended, declared User-Agent).

## Events (frozen rule)
**Primaries.** Every accession-table row with role `PRIMARY_PROXY_3_02` and availability `REGULAR_WINDOW_READING_ROBUST_ASSUMED_LAG`. Each must also satisfy:
- `public_availability` `ASSUMED_LAG_UNVERIFIED`;
- `decision_utc` = acceptance date + 1 day, 00:00:00Z;
- `entry_proxy_close_utc` = the same day, 01:00:00Z;
- a decision day inside 2025-01-02 … 2026-10-30;
- sorted 10-digit filer CIKs.

Any violation → MEASUREMENT GATE.

**Excluded primaries.** All other primary rows are excluded and counted by availability:
- reading-dependent;
- after 17:30;
- adjusted or inconsistent dates;
- outside EDGAR hours;
- missing acceptance;
- outside recent coverage;
- not found;
- not fetched;
- source conflict.

**Comparators.** Rows with role `COMPARATOR_SAME_ISSUER_CANDIDATE` and `asof_comparator` `ELIGIBLE_ASOF`, under the same checks. Other comparator rows are counted, not used.

**Denominators.** 008-M's full denominators and counts are copied into `results.json`.

## Schedule, outcomes, resolution (protocol 008 engine)
**Signals:**
- **Primary:** a resolved primary decides at T and both momenta are defined.
- **Comparator:** an eligible comparator decides at T, no resolved primary decided in (T − 14 days, T], and both momenta are defined.

**Schedule:**
- Primary and comparator each run as their own one-position schedule.
- When flat and signalled at T, a trade is scheduled and the next decision is T+14.
- No future fix, label or availability is consulted.

**Outcome.** r = E[T+14]/E[T] − 1. Net at per-side cost c is (1−c)²(1+r) − 1.

**Resolution.** A scheduled trade with a missing fix is UNRESOLVED. It is never skipped or reallocated, and it stops every claim that needs it.

## Gates (all before any statistical outcome)
| Gate | Rule | Failure → |
|---|---|---|
| A1 | evidence pinned | DATA GATE |
| A2 | 008-M v1.2 list pin, frozen code/plan/inputs entries, outputs present | DATA GATE |
| A3 / A4 | SOL pin and header; BTC manifest, receipts, pins, times, STOPPED | DATA GATE |
| B0 | stored metadata is a p008m-1.2 metadata output from the pinned inputs; status `METADATA_ACCEPTED_ASSUMED_LAG_SCREEN_ONLY` (otherwise DATA GATE); the frozen validator reproduces its status, canonical digest and CSV bytes from the captured runs; every row well formed | MEASUREMENT GATE (status → DATA GATE) |
| B1 | SOL rows, BTC Coinbase boundary contract | MEASUREMENT GATE |
| B6 / B7 | SOL fixes ≥ 99%, BTC closes ≥ 99% of table days | MEASUREMENT GATE |
| C | ≥ 90% of evaluation days feature-valid | MEASUREMENT GATE |

## Decision criteria (protocol 008, tri-state)
| Criterion | Rule |
|---|---|
| C1 minimum events | ≥ 15 scheduled primary trades, ≥ 5 issuers (smallest CIK), ≥ 6 entry months |
| C2 incremental | mean e > 0 and bootstrap 2.5% bound > 0 |
| C3 economic | mean net at S1 > 0 and bootstrap 2.5% bound > 0 |
| C4 beats drift | mean r > max(0, drift) |
| C5 beats as-of same-issuer comparator | mean r(primary) − mean r(comparator) > 0 and bootstrap 2.5% bound > 0 (needs ≥ 10 resolved comparator trades) |
| C6 stable | each chronological half ≥ 5 trades with mean e > 0 |
| C7 delayed entry | mean net at S1 of the T+1 legs > 0 |
| C8 not outlier-driven | mean e without the 3 largest > 0 |
| C9 not one issuer | without the issuer with the largest Σe: ≥ 5 trades, mean e > 0 and bootstrap 2.5% bound > 0 |

The decision follows this precedence:
1. **INCOMPLETE (minimum event count not met)** if C1 fails.
2. Otherwise **NOT SUPPORTED** if any resolved criterion fails.
3. Otherwise **INCOMPLETE (unresolved: …)** if any criterion is unresolved.
4. Otherwise **PROVISIONALLY SUPPORTED (EXPLORATORY ASSOCIATION SCREEN; assumed lag; not alpha)**.

**Small samples are likely.** If the real SOL-treasury Item 3.02 set is small, INCOMPLETE is the expected and acceptable result; it is not a reason to widen the rule.

A positive result would still need all of the following before any edge claim:
- a separately frozen, genuinely unused later window (filings after 2026-10-29, prices after 2026-11-15), with decision-time evidence;
- verified dissemination timing;
- executable checks on fees, fills, size, latency and adverse selection.

## Fixture evidence (`synthetic-tests-008O-001.json`; engineering illustration only)
**Runs.** `test_p008o.py` runs 28 checks across 24 world cases plus the gate, causality, missing-exit and comparator-eligibility cases. All pass on container CPython 3.13.18, 3.12.3 and 3.11.18, with identical case digests (`protocol-008O.frozen.json`). Native macOS 3.13.5 has not been run.

The cross-interpreter digest leaves out one input digest: the stored 008-M metadata file's sha256. Each fixture regenerates that file, and it carries the generating interpreter's runtime stamp. The validator's canonical digest of the same file is compared instead. On a real data root the file is produced once, so the full results digest is stable.

**Inputs.** Each fixture builds a full 008-M v1.2 data root and runs the frozen `p008m.py` exactly as root would: plan2, Phase 2, then metadata. Every world passes 008-M. The fixtures contain:
- 8 synthetic issuers;
- 30 clustered Item 3.02 filings (+40% follow-ons). About 20% are filed in the morning and are therefore reading-dependent;
- 80 non-3.02 filings;
- one co-registrant filing.

**Results.** Four seeds (801–804) per world:

| World | Supported | Incomplete | Not supported |
|---|---|---|---|
| null | 0 | 0 | 4 |
| planted flow +1.0%/day × 14 days after every 3.02 (reported only) | 2 | 0 | 2 |
| planted flow +2.0%/day × 14 days (detection check, added after runs 1–2) | 4 | 0 | 0 |
| attention only (any filing) | 0 | 0 | 4 (C5 fails in all) |
| single issuer | 0 | 0 | 4 (C9 fails in all) |
| reverse causality (raises after rallies, momentum) | 0 | 2 | 2 |

**Power.** Only effects of roughly +15–30% per 14-day trade pass every criterion at fixture sample sizes. A NOT SUPPORTED or INCOMPLETE real result excludes only large effects. The seeds do not calibrate power.

**Other checks:**
- **Event mapping:**
  - the traded sets equal the robust primaries and the eligible comparators;
  - trades fall on their filings' decision day;
  - no reading-dependent primary is traded;
  - every comparator trade has a strictly earlier resolved primary of a shared CIK;
  - in a dedicated case, a reading-dependent comparator and a comparator whose only earlier primary is unresolved are never used;
  - the exclusion counts and copied denominators are exact.
- **Signals:** exact on every decision row. The clear window blocked 576 comparator days across the cases. Issuer counts use the smallest CIK; counting every CIK would have changed the count in 10 cases.
- **Metadata recheck:** byte-identical.
- **Gates.** Twelve gates stop before any outcome:
  - DATA GATE: metadata missing, Phase 2 missing, no resolved primary, swapped `p008m.py`, list, inputs and evidence pins, SOL and BTC pins;
  - MEASUREMENT GATE: tampered CSV, tampered status, tampered Phase-1 body.
- **Causality and determinism:**
  - later prices and filings perturbed from 2025-12-01 change no earlier decision row;
  - deleting a future exit fix leaves the schedule identical, and the trade becomes UNRESOLVED;
  - OLS rows are strictly prior-matured;
  - fresh processes are identical;
  - no bytecode is written into the frozen directories.
- **Replays.** Independent cash, bootstrap and NumPy OLS replays.

**Mutation sensitivity** (`mutation-sensitivity-008O-001.json`). Twelve deliberate defects, each caught by at least one failing check, plus an unmutated control that passes every check. The defects are:
- trading reading-dependent primaries;
- ignoring as-of eligibility;
- trusting stored metadata;
- dropping the hard-coded validator pin;
- accepting any metadata status;
- unchecked inputs pins;
- the same-day comparator rule;
- counting every CIK as an issuer;
- a one-day look-ahead;
- immature OLS labels;
- zero S1 cost;
- dropping the comparator window.

## Exact native commands (Thomas or root; existing Python, no installs)
```sh
PY=/Users/thomasou/Github/RSCH/quant-platform/.venv/bin/python
DATA=/Users/thomasou/sol-research-staging-20261115/data
ST=$DATA/sol-treasury-raise-flow-20261115
O=$ST/protocol-008O
cd "$O" && shasum -a 256 -c protocol-008O.sha256
"$PY" -B -I test_p008o.py --protocol-dir "$O" --m-dir "$ST/protocol-008M-v1.2" --p008-dir "$ST" --work "$(mktemp -d)/w" --out "$O/synthetic-tests-008O-native.json"
# before the metadata stage exists: must stop at DATA GATE (A2) without parsing any input value
"$PY" -B -I p008o.py --data-root "$DATA" --inputs "$O/protocol-008O-inputs.json" --out "$O/run-008O-dryrun"
# after the attended SEC pull (protocol-008M-v1.2/run_008m_v12.py) has written metadata-out-001
# and the 008-O review is recorded:
"$PY" -B -I p008o.py --data-root "$DATA" --inputs "$O/protocol-008O-inputs.json" --out "$O/run-008O-001"
"$PY" -B -I p008o.py --data-root "$DATA" --inputs "$O/protocol-008O-inputs.json" --out "$O/run-008O-002"
for f in events.csv aligned_daily_table.csv decisions.csv trades.csv equity_daily.csv results.json; do shasum -a 256 "$O"/run-008O-00{1,2}/$f; done
```
**Outputs:** the same files as protocol 008, plus `metadata-recheck/` (the frozen validator's re-run). `run-info.json` is excluded from the digests.

## What this can and cannot show
- **Can show:** whether reading-robust, phrase-matched Item 3.02 SOL-treasury 8-Ks carried large incremental 14-day SOL returns over 2025–2026, beyond momentum, drift and the same issuers' other filings, under an assumed 90-minute public lag, and whether that could plausibly survive retail costs.
- **Cannot show:**
  - verified public availability;
  - closing, cash raised, SOL bought, or its venue or size;
  - press-release timing;
  - executable fills;
  - causality or independence;
  - the excluded (reading-dependent) filings, which may differ systematically;
  - an as-of sample. The EFTS index, item lists and filing dates are current-vintage, and whether a filing lies inside one recent-submissions response depends on its issuer's later filing volume (008-M v1.2 §3b);
  - performance on unused data.
