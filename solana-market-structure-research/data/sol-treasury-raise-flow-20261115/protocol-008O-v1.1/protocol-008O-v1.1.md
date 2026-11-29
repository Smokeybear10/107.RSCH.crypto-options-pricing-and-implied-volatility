# Protocol 008-O v1.1: SOL 14-day returns after reading-robust Item 3.02 SOL-treasury 8-Ks (exploratory association screen)

## Status
- **Pre-registered before any real outcome.** No filing was retrieved for this stage. No real feature, threshold, coefficient, return or PnL was computed, and the SOL/BTC files were hashed, never parsed. The code ran on synthetic fixtures only.
- **Runs only after the metadata stage.** It needs 008-M v1.3's `metadata-out-001` with status `METADATA_ACCEPTED_ASSUMED_LAG_SCREEN_ONLY`, and the capture record that the 008-M runner writes. Until then, `p008o.py` stops at DATA GATE.
- **Needs an independent review before the real run.** The review must come from someone who did not write this stage. It should cover this document, `p008o.py`, the fixtures and the mutation report.
- **Prior results stand.** Protocol 007a v1.1 stays NOT SUPPORTED. Protocol 008, 008-M v1.0–v1.3 and 008-O v1.0 are preserved unchanged, and 008-O v1.1 only reads them.
- **Acceptable outcomes:** DATA GATE, MEASUREMENT GATE, INCOMPLETE or NOT SUPPORTED. A positive result would be an association, not alpha.

## Why v1.1
The independent review of 008-M v1.2 and 008-O v1.0 (`autopilot/reviews/review-008M-v1.2-008O-2026-11-21.md`) returned REPAIR REQUIRED (minor). Its replay of 25 fixture outputs matched 1,241 values with no mismatch, and it found no look-ahead in the schedule, benchmark, clear window or decision mapping. It found the gaps below. v1.1 changes only these; the engine, thresholds and precedence are v1.0's (`p008o-v1.0-to-v1.1.diff`).

| Finding | v1.1 response |
|---|---|
| **R1 (in 008-M).** A backdated, later-accepted primary could make an earlier comparator `ELIGIBLE_ASOF`, and 008-O traded it. | Repaired in 008-M v1.3 (known-date ordering). v1.1 pins the v1.3 validator and plan. |
| **R2 (integrity).** 008-O copied 008-M's denominators and counts from the stored file without verifying them. The reviewer edited them, kept the status and digest, and B0 passed. | Counts and denominators now come from the validator's own re-run. The stored metadata must also match its own canonical digest. The reviewer's edit now gives MEASUREMENT GATE. Mutant: both reverted together. |
| **R3 (verification gap).** The suite could not catch broken C3, C5 or C9 logic. Six mutants survived, one of which switched C9 off. | Three additions: an independent replay of every statistic and interval behind C1–C9, the criteria, the decision and the final cash of every leg, for every case that reaches the analysis; an issuer-concentrated world, where C9 must fail; and a case with 7 comparator trades, where C5 must stay unresolved. The six mutants are in the mutation report and are all caught. |
| **R7 (fails open, rare).** The smallest-CIK issuer key split one company in two when a co-registrant's CIK was smaller than the issuer's. | An issuer is a connected component of filer CIKs over the whole accession table, keyed by its smallest CIK. C1 and C9 are end-of-sample criteria, so this uses no later information for any trade. `events.csv` gains an `issuer` column. Fixture: the reviewer's split world. Mutant: the v1.0 key. |
| **Note A (comparator window).** "Removes that overlap" overstated the clear window. Only reading-dependent primaries were named as not removed, and the window confines C5 to quiet periods. | Restated in the next section, in `QUALIFICATION` and in the comparator rule that `results.json` carries. The fixture report gives the remaining overlap as a diagnostic. |
| **Note B (claims).** NumPy is absent on 3.12 and 3.11; the mutant name `comparator_from_reading_dependent_days` was misleading; the replays covered only the primary cash path and `ci_e`. | Stated precisely in the fixture section. The mutant is renamed `comparator_window_dropped`. The new replay covers every input to C1–C9 and the final cash of every leg; the protocol 008 replay adds the primary leg's drawdown and exposure on the reference case. |
| **Note C (provenance).** Captured runs could be edited and the outputs regenerated, and 008-O could not tell. | The 008-M v1.3 runner writes `capture-record-008M.json` once, at capture time. A2 requires it (DATA GATE). B0 requires every file it lists to match, and the recorded metadata digest to equal the stored one (MEASUREMENT GATE). `results.json` quotes the record's time, sha256 and file count. Fixture: forged Phase-2 runs with consistent receipts and regenerated outputs; only the record catches them. |
| **Note D (privacy in documents).** Operator name and home paths in files; `run-info.json` recorded `argv` with absolute paths. | Role name and `$HOME` paths; `argv` is recorded as file names only. |
| **Note E (C5).** C5 compares raw r, not the excess e. | Kept. It is protocol 008's rule, frozen before any data. It is disclosed here and in `QUALIFICATION`. |

## What changed since protocol 008, and why
Protocol 008 was paused by root's preflight review (`root-preflight-review-008-001.json`). Its four findings were:
- the filing date is not an exact public timestamp;
- Item 3.02 plus a treasury phrase is not a verified cash raise;
- the "same-issuer" placebo was not issuer-matched;
- the search-health checks were incomplete.

008-M v1.0–v1.3 answered these at the metadata level:
- reading-robust acceptance timing with an ASSUMED 90-minute public lag;
- honest proxy labels (`PHRASE_MATCHED_ITEM_3_02_8K`, financing `UNVERIFIED`);
- as-of same-issuer comparators that use only earlier metadata. v1.3 orders by when a primary was known, the later of its file date and acceptance date, because Rule 13(b) can move a filing date back;
- search-health gates and full denominators.

008-O is the separately frozen outcome stage that 008-M names as its admissible next target. It keeps the protocol 008 engine and changes only the following:

| Part | Protocol 008 | 008-O v1.1 |
|---|---|---|
| Event source | its own EDGAR full-text pages | the 008-M v1.3 accession table. The frozen `p008m.py` is re-run on the captured runs and must reproduce the stored `metadata-008M.json` digest and `accessions-008M.csv` bytes. The stored file must match its own digest, and every file in the capture record must match |
| Primary | any 8-K with Item 3.02 | role `PRIMARY_PROXY_3_02` with availability `REGULAR_WINDOW_READING_ROBUST_ASSUMED_LAG` |
| Decision instant | file date + 1 day, 00:00 UTC (date alone) | `decision_utc` from 008-M: the next 00:00 UTC at or after the latest candidate acceptance + 90 min. For every robust row this is acceptance date + 1 day, which is checked |
| Comparator | every non-3.02 matching 8-K, minus same-day primaries | role `COMPARATOR_SAME_ISSUER_CANDIDATE` with `ELIGIBLE_ASOF` (a strictly earlier resolved primary of a shared CIK), deciding on a day with **no resolved primary decision in the preceding 14 days** |
| Issuer (C1, C9) | every filer CIK | a connected component of filer CIKs over the whole accession table, keyed by its smallest CIK (v1.0: the smallest filer CIK of each filing) |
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

**The 14-day clear window, and what it does not do (Note A).** The first v1.0 fixture run used protocol 008's comparator rule. In the planted-flow world, comparator trades often opened inside the 14 days after a primary and shared its planted drift, so C5 failed even when the flow was real (planted 1%/day: 1 of 4 seeds supported). The window stops comparator *entries* in the 14 days after a resolved primary's decision. That uses no later information: under the assumed lag, the primary's decision is known by the comparator's decision day. With it, planted 1%/day was supported in 2 of 4 seeds. The change was made before any real data, on synthetic evidence only (`design.history`).

The window leaves three things in place:
- **Later primaries.** A comparator hold can still overlap a primary decided during the hold; removing that would need look-ahead.
- **Unresolved primaries.** No unresolved primary blocks a comparator day: not reading-dependent, adjusted, late, outside-hours, missing, outside-coverage, not-found, not-fetched or conflicting ones.
- **Quiet periods.** Comparators come only from quiet periods. If attention clusters around raises, C5 is a weaker control for attention.

In the planted fixture worlds, comparator trades still spend 11.7–34.7 % of their holding days inside planted flow: 10.4–29.0 % from resolved primaries decided during the hold, and 1.3–15.5 % from unresolved primaries only (`diagnostics` in the fixture report). C5 compares raw 14-day returns, not momentum-adjusted excess (Note E).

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
  - **attention:** the comparator, C5, with the limits above;
  - **reverse causality:** the momentum benchmark, C2; absorption is not proven;
  - **common beta:** BTC momentum;
  - **one issuer:** C9.

## Inputs (`protocol-008O-v1.1-inputs.json`; paths relative to `$HOME/sol-research-staging-20261115/data`)
| Input | Status | Pin |
|---|---|---|
| Evidence (14 files) | local | sha256 each. Covers: the 007a BTC acceptance, freeze and verdict files used by 008; the 008 freeze record; the root preflight review; the native 008 fixture audit; the root 008-M handoff review; the independent reviews of 008-M v1.1 and of 008-M v1.2 with 008-O v1.0; the 008-M v1.2 and v1.3 freeze records; the 008-O v1.0 checksum list |
| 008-M v1.3 | local, frozen | list `protocol-008M-v1.3.sha256` = ef780d9b…. Inside it, `p008m.py` 312734ee…, the plan 8d84b444… and the inputs c3df5986… must match. The code and plan values are also hard-coded in `p008o.py` |
| 008-M metadata outputs and capture record | **not yet produced** | `protocol-008M-v1.3/metadata-out-001/{metadata-008M.json, accessions-008M.csv}` and `protocol-008M-v1.3/capture-record-008M.json`, written by `protocol-008M-v1.3/run_008m_v13.py` after the capped, attended SEC pull |
| SOL hourly CSV | local, exposed | 5e41eccf…, exact header |
| BTC daily (6 bodies, receipts, STOPPED) | local (root's 007a v1.1 capture) | every file pinned. Manifest 20cf69a6…; canonical requests f15a83a6… |

008-O makes **no network request**. The SEC requests belong to 008-M: at most 20 GETs, attended by the operator, with a declared User-Agent.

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

**Issuers.** Union-find over the filer CIKs of every accession-table row, whatever its role or status. Each component is keyed by its smallest CIK, and every event carries its component's key.

**Denominators.** 008-M's full denominators and counts are reported in `results.json`, taken from the frozen validator's re-run.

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
| A2 | 008-M v1.3 list pin; frozen code, plan and inputs entries; outputs present; capture record present | DATA GATE |
| A3 / A4 | SOL pin and header; BTC manifest, receipts, pins, times, STOPPED | DATA GATE |
| B0 | The stored metadata is a p008m-1.3 metadata output and matches its own canonical digest. Every file in the capture record matches; the record lists both outputs, and its metadata digest equals the stored one. The inputs are the pinned ones. The status is `METADATA_ACCEPTED_ASSUMED_LAG_SCREEN_ONLY` (otherwise DATA GATE). The frozen validator reproduces the status, canonical digest and CSV bytes from the captured runs. Every row is well formed. | MEASUREMENT GATE (status → DATA GATE) |
| B1 | SOL rows, BTC Coinbase boundary contract | MEASUREMENT GATE |
| B6 / B7 | SOL fixes ≥ 99%, BTC closes ≥ 99% of table days | MEASUREMENT GATE |
| C | ≥ 90% of evaluation days feature-valid | MEASUREMENT GATE |

The self-digest check is not a security boundary: anyone can recompute a digest. It catches careless edits. Deliberate edits are caught by the validator re-run (edited outputs) and by the capture record (edited runs with regenerated outputs), short of someone rewriting the record as well.

## Decision criteria (protocol 008, tri-state)
| Criterion | Rule |
|---|---|
| C1 minimum events | ≥ 15 scheduled primary trades, ≥ 5 issuers (CIK components), ≥ 6 entry months |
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

## Fixture evidence (`synthetic-tests-008O-v1.1-001.json`; engineering illustration only)
**Runs.** `test_p008o.py` runs 36 checks. The cases are the 24 v1.0 world cases, unchanged, plus 9 new ones: 4 issuer-concentrated, 4 split and 1 few-comparator case. On top come 15 gate cases and the causality, missing-exit and comparator-eligibility cases.

All checks pass on container CPython 3.13.18. On 3.12.3 and 3.11.18 the container has no NumPy, so the NumPy OLS cross-check reports "skipped" and `all_pass` covers 35 checks. The case digests are identical on all three (`protocol-008O-v1.1.frozen.json`). Native macOS 3.13.5 has not been run.

The cross-interpreter digest leaves out three runtime stamps:
- the stored 008-M metadata file's sha256;
- the capture record's sha256;
- the capture record's time.

Each fixture regenerates these files, which carry the generating interpreter's runtime stamp or the wall clock. The validator's canonical digest of the metadata is compared instead. On a real data root these files are produced once, so the full results digest is stable.

**Inputs.** Each fixture builds a full 008-M v1.3 data root and runs the frozen `p008m.py` as the runner would: plan2, Phase 2, then metadata. It then writes the capture record with the runner's own `write_record`. Every world passes 008-M. The v1.0 worlds contain:
- 8 synthetic issuers;
- 30 clustered Item 3.02 filings (+40% follow-ons). About 20% are filed in the morning and are therefore reading-dependent;
- 80 non-3.02 filings;
- one co-registrant filing.

**Results.** Four seeds (801–804) per world:

| World | Supported | Incomplete | Not supported | Criteria that fail |
|---|---|---|---|---|
| null | 0 | 0 | 4 | C2, C3, C5, C6, C8 and C9 in all |
| planted flow +1.0%/day × 14 days after every 3.02 (reported only) | 2 | 0 | 2 | C9 in both; C2, C3 and C5 in one |
| planted flow +2.0%/day × 14 days (detection check, added after v1.0 runs 1–2) | 4 | 0 | 0 | none |
| attention only (any filing) | 0 | 0 | 4 | C5 in all |
| single issuer | 0 | 0 | 4 | C2, C5 and C9 in all |
| **issuer-concentrated** (v1.1) | 0 | 0 | 4 | C9 in all, and C9 alone in 3 (in the fourth, C5 is unresolved with 7 comparator trades) |
| reverse causality (raises after rallies, momentum) | 0 | 2 | 2 | C1 in the two incomplete seeds; C2, C3, C8 and C9 in the other two |

The 24 cases of the six v1.0 worlds give the same decisions, criteria, trade counts, issuer counts, means, comparator counts and event counts as in v1.0.

**The issuer-concentrated world** has 18 raises by one issuer and 14 by the other seven. Each of the other issuers' raises is more than 30 days from every raise of the first. The drift, 3%/day for 14 days, follows only the first issuer's raises.

It was the second design tried. A first draft drew 60% of the v1.0 raise clusters from one issuer, with the same drift. It was supported in 3 of 4 seeds, because trades of other issuers held through that issuer's drift and so passed C9. Both drafts were run on fixtures only (`design.history`).

**Power.** The supported cases had a mean 14-day r of 13.7–39.2%. Only effects of roughly that size pass every criterion at fixture sample sizes. A NOT SUPPORTED or INCOMPLETE real result therefore excludes only large effects. The seeds do not calibrate power.

**Other checks:**
- **Independent replay (v1.1).** For every case that reaches the analysis (33), the test recomputes, from `trades.csv`, `decisions.csv`, `aligned_daily_table.csv`, `events.csv` and the 008-M table, every statistic behind C1–C9. That covers each trade's r, the means, all bootstrap intervals including C5's difference interval and C9's interval without the top issuer, the top issuer, the halves, the top-3 removal, drift and the delayed legs. It then recomputes C1–C9, the decision, and the final cash of every leg (four scenarios, two account sizes, and the cost grid). The issuers come from its own union-find. Result: 32 full replays and 3,737 values, with no mismatch. The remaining case has an unresolved trade, and only its decision's consistency with that is checked.
- **C9 and C5 (v1.1).** C9 fails in every issuer-concentrated seed. The few-comparator case (planted 2%/day, 16 non-3.02 filings, 7 comparator trades) leaves C5 unresolved, and the decision is INCOMPLETE. The number of filings was chosen on fixtures: 14–20 filings gave 7–9 comparator trades, and 22 or 25 gave 10.
- **Issuers (v1.1).** In the reviewer's split world, every second Item 3.02 filing of the flow issuer is co-filed with a co-registrant whose CIK is smaller. Such co-filings trigger 8 of the scheduled primary trades across the four seeds. The split leaves the following identical to the unsplit world in all four seeds: the trades, issuer count, top-issuer trades, mean e with and without the top issuer, C9's interval, and C1, C2 and C9. Across the 33 analysed cases, the issuer count equals the independent component count. The smallest-CIK rule would have changed it in 3 cases, and counting every CIK in 14.
- **Event mapping:**
  - the traded sets equal the robust primaries and the eligible comparators;
  - trades fall on their filings' decision day;
  - no reading-dependent primary is traded;
  - every comparator trade has a strictly earlier resolved primary of a shared CIK;
  - every event's issuer is its CIK component;
  - in a dedicated case, a reading-dependent comparator and a comparator whose only earlier primary is unresolved are never used;
  - the exclusion counts and reported denominators and counts are exact.
- **Signals:** exact on every decision row. The clear window blocked 761 comparator days across the cases.
- **Metadata recheck:** byte-identical. Every results file quotes the capture record.
- **Gates.** Fifteen gates stop before any outcome:
  - **DATA GATE:** metadata missing, Phase 2 missing, no resolved primary, capture record missing, swapped `p008m.py`, the list, inputs and evidence pins, and the SOL and BTC pins.
  - **MEASUREMENT GATE:** a tampered CSV, a tampered status with its digest recomputed, the reviewer's tampered denominators (status and digest kept), a tampered Phase-1 body, and forged Phase-2 runs with consistent receipts and regenerated outputs.

  Each MEASUREMENT GATE case is built to reach the layer it tests. The tampering happens before the capture record is written, so the record matches the tampered files, except for the forged runs, which come after it. The forged runs pass 008-M on their own, so only the capture record catches them.
- **Causality and determinism:**
  - later prices and filings perturbed from 2025-12-01 change no earlier decision row;
  - deleting a future exit fix leaves the schedule identical, and the trade becomes UNRESOLVED;
  - OLS rows are strictly prior-matured;
  - fresh processes are identical;
  - no bytecode is written into the frozen directories.
- **Protocol 008 replays (reused):** cash, bootstrap and the NumPy OLS cross-check, on the reference case.

**Mutation sensitivity** (`mutation-sensitivity-008O-v1.1-001.json`). Twenty-two deliberate defects, each caught by at least one failing check, plus an unmutated control that passes every check:
- **the twelve v1.0 mutants:**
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
  - dropping the comparator window (renamed from `comparator_from_reading_dependent_days`);
- **the six that survived the v1.0 suite:**
  - C9 always true;
  - C9's interval on all trades;
  - C3's interval on gross r;
  - C5's comparator side not resampled;
  - a comparator minimum of 5;
  - comparator cash legs held 15 days;
- **each v1.1 repair reverted:**
  - denominators from the stored file without the self-digest check (R2);
  - the capture record not required (Note C, stage A);
  - the record's hashes not compared (Note C, stage B);
  - the smallest-CIK issuer key (R7).

## Exact native commands (the operator or root; existing Python, no installs)
```sh
PY=$HOME/Github/RSCH/quant-platform/.venv/bin/python
DATA=$HOME/sol-research-staging-20261115/data
ST=$DATA/sol-treasury-raise-flow-20261115
O=$ST/protocol-008O-v1.1
cd "$O" && shasum -a 256 -c protocol-008O-v1.1.sha256
"$PY" -B -I test_p008o.py --protocol-dir "$O" --m-dir "$ST/protocol-008M-v1.3" --p008-dir "$ST" --work "$(mktemp -d)/w" --out "$O/synthetic-tests-008O-v1.1-native.json"
# before the metadata stage exists: must stop at DATA GATE (A2) without parsing any input value
"$PY" -B -I p008o.py --data-root "$DATA" --inputs "$O/protocol-008O-v1.1-inputs.json" --out "$O/run-008O-dryrun"
# after the attended SEC pull (protocol-008M-v1.3/run_008m_v13.py) has written metadata-out-001 and the capture record,
# and the review of 008-M v1.3 and 008-O v1.1 is recorded:
"$PY" -B -I p008o.py --data-root "$DATA" --inputs "$O/protocol-008O-v1.1-inputs.json" --out "$O/run-008O-001"
"$PY" -B -I p008o.py --data-root "$DATA" --inputs "$O/protocol-008O-v1.1-inputs.json" --out "$O/run-008O-002"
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
  - the excluded (unresolved) filings, which may differ systematically;
  - an as-of sample. The EFTS index, item lists and filing dates are current-vintage, and whether a filing lies inside one recent-submissions response depends on its issuer's later filing volume (008-M v1.3 §3b);
  - performance on unused data.
