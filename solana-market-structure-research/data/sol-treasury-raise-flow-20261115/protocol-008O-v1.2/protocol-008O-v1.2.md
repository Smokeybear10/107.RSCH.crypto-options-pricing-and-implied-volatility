# Protocol 008-O v1.2: SOL 14-day returns after reading-robust Item 3.02 SOL-treasury 8-Ks (exploratory association screen)

## Status
- **Pre-registered before any real outcome.** No filing was retrieved for this stage. No real feature, threshold, coefficient, return or PnL was computed, and no price value was read. On the real data root, stage A reads only the SOL header line and the BTC manifest, receipts and `STOPPED.json`, and the dry run stops at DATA GATE (A2) before stage B parses any price (F8: v1.1 said the files were "hashed, never parsed", which was not exact). The code ran on synthetic fixtures only.
- **Runs only after the metadata stage.** It needs 008-M v1.4's `metadata-out-001` with status `METADATA_ACCEPTED_ASSUMED_LAG_SCREEN_ONLY`, and the capture record that the 008-M v1.4 runner writes. Until then, `p008o.py` stops at DATA GATE.
- **Needs an independent review before the real run.** The review must come from someone who did not write this stage. It should cover this document, `p008o.py`, the fixtures and the mutation report.
- **Prior results stand.** Protocol 007a v1.1 stays NOT SUPPORTED. Protocol 008, 008-M v1.0–v1.4 and 008-O v1.0–v1.1 are preserved unchanged, and 008-O v1.2 only reads them.
- **Acceptable outcomes:** DATA GATE, MEASUREMENT GATE, INCOMPLETE or NOT SUPPORTED. A positive result would be an association, not alpha.

## Why v1.2
The independent review of 008-M v1.3 and 008-O v1.1 (`autopilot/reviews/review-008M-v1.3-008O-v1.1-2026-11-21.md`) returned PASS WITH NOTES. It recounted every event count and exclusion in two worlds, and replayed the features, labels and OLS forecast exactly on 36 fixture outputs (1,148 trades), with no mismatch. It found no look-ahead in 008-O. Its findings for this stage are below; F2, F3, F5 and F7 concern 008-M and are answered by 008-M v1.4. v1.2 changes only these. The engine, thresholds and precedence are v1.1's (`p008o-v1.1-to-v1.2.diff`).

| Finding | v1.2 response |
|---|---|
| **F1 (in 008-M; fails open only in a rare configuration).** Whether a primary is known depends on its own recent-submissions coverage, and so on later filings. Through a co-registrant source conflict that the lost coverage hid, 008-O could trade a row. | Repaired in 008-M v1.4: the stage gates when co-registrant bodies disagree (`DATA_GATE_SUBMISSIONS_DISAGREE`), so the remaining dependence fails closed. `QUALIFICATION` now states it. v1.2 pins the v1.4 validator, plan, capture tool and runner. |
| **F4 (verification gap).** The fixtures did not pin the schedule, the whole-table component rule, the comparator exclusions or the forecast. Six mutants survived; the forecast one was caught only by the NumPy cross-check, and so survived on interpreters without NumPy. | The replay now recomputes the one-position schedule of both strategies from the signal columns, and every forecast exactly, in rational arithmetic, from the decision table. Every excess return it uses comes from that forecast, not from the outputs. All three exclusion maps are compared. A new case co-files a non-3.02 filing by two traded issuers, which must join them into one issuer. The six mutants are in the mutation report and are all caught, the forecast one also on CPython 3.12 without NumPy. |
| **F6 (provenance).** The capture record was not anchored, and no output recorded which capture tool ran. | A2 requires the pinned 008-M list to pin the frozen capture tool and runner, by their hard-coded sha256. B0 requires the record to be the 008-M v1.4 record, to have stopped at the metadata step, and to name the pinned list and the frozen `p008m.py`, capture tool and runner (MEASUREMENT GATE). `results.json` quotes the record's step and list hash. The 008-M runner prints the record's sha256 for root to pin outside the operator's folder. |
| **F8 (wording).** "The SOL/BTC files were hashed, never parsed" was not exact. | Restated in the Status section. |

The previous review's caveat 6 (run the native fixtures with NumPy) no longer applies: the exact forecast replay needs no NumPy.

## What changed since protocol 008, and why
Protocol 008 was paused by root's preflight review (`root-preflight-review-008-001.json`). Its four findings were:
- the filing date is not an exact public timestamp;
- Item 3.02 plus a treasury phrase is not a verified cash raise;
- the "same-issuer" placebo was not issuer-matched;
- the search-health checks were incomplete.

008-M v1.0–v1.4 answered these at the metadata level:
- reading-robust acceptance timing with an ASSUMED 90-minute public lag;
- honest proxy labels (`PHRASE_MATCHED_ITEM_3_02_8K`, financing `UNVERIFIED`);
- as-of same-issuer comparators that use only earlier metadata. v1.3 orders by when a primary was known, the later of its file date and acceptance date, because Rule 13(b) can move a filing date back; v1.4 gates the stage when co-registrant bodies disagree;
- search-health gates and full denominators.

008-O is the separately frozen outcome stage that 008-M names as its admissible next target. It keeps the protocol 008 engine and changes only the following:

| Part | Protocol 008 | 008-O v1.2 |
|---|---|---|
| Event source | its own EDGAR full-text pages | the 008-M v1.4 accession table. The frozen `p008m.py` is re-run on the captured runs and must reproduce the stored `metadata-008M.json` digest and `accessions-008M.csv` bytes. The stored file must match its own digest, every file in the capture record must match, and the record must name the pinned list and the frozen tools |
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

**The 14-day clear window, and what it does not do.** The first v1.0 fixture run used protocol 008's comparator rule. In the planted-flow world, comparator trades often opened inside the 14 days after a primary and shared its planted drift, so C5 failed even when the flow was real (planted 1%/day: 1 of 4 seeds supported). The window stops comparator *entries* in the 14 days after a resolved primary's decision. That uses no later information: under the assumed lag, the primary's decision is known by the comparator's decision day. With it, planted 1%/day was supported in 2 of 4 seeds. The change was made before any real data, on synthetic evidence only (`design.history`).

The window leaves three things in place:
- **Later primaries.** A comparator hold can still overlap a primary decided during the hold; removing that would need look-ahead.
- **Unresolved primaries.** No unresolved primary blocks a comparator day: not reading-dependent, adjusted, late, outside-hours, missing, outside-coverage, not-found, not-fetched or conflicting ones.
- **Quiet periods.** Comparators come only from quiet periods. If attention clusters around raises, C5 is a weaker control for attention.

In the planted fixture worlds, comparator trades still spend 11.7–34.7 % of their holding days inside planted flow: 10.4–29.0 % from resolved primaries decided during the hold, and 1.3–15.5 % from unresolved primaries only (`diagnostics` in the fixture report). C5 compares raw 14-day returns, not momentum-adjusted excess.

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

## Inputs (`protocol-008O-v1.2-inputs.json`; paths relative to `$HOME/sol-research-staging-20261115/data`)
| Input | Status | Pin |
|---|---|---|
| Evidence (17 files) | local | sha256 each. Covers: the 007a BTC acceptance, freeze and verdict files used by 008; the 008 freeze record; the root preflight review; the native 008 fixture audit; the root 008-M handoff review; the independent reviews of 008-M v1.1, of 008-M v1.2 with 008-O v1.0, and of 008-M v1.3 with 008-O v1.1; the 008-M v1.2, v1.3 and v1.4 freeze records; the 008-O v1.0 and v1.1 checksum lists |
| 008-M v1.4 | local, frozen | list `protocol-008M-v1.4.sha256` = 2f35c2d3…. Inside it, `p008m.py` a77716f6…, the plan 136b5096…, the inputs c2ce7d90…, `capture_008m.py` 2758a57b… and `run_008m_v14.py` ee850132… must match. The code, plan, capture tool and runner values are also hard-coded in `p008o.py` |
| 008-M metadata outputs and capture record | **not yet produced** | `protocol-008M-v1.4/metadata-out-001/{metadata-008M.json, accessions-008M.csv}` and `protocol-008M-v1.4/capture-record-008M.json`, written by `protocol-008M-v1.4/run_008m_v14.py` after the capped, attended SEC pull |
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

**Comparators.** Rows with role `COMPARATOR_SAME_ISSUER_CANDIDATE` and `asof_comparator` `ELIGIBLE_ASOF`, under the same checks. Other same-issuer comparator rows are counted by their as-of status (or availability), and `COMPARATOR_NO_EARLIER_PRIMARY_UNTIMED` rows are counted; neither is used.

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
| A2 | 008-M v1.4 list pin; frozen code, plan, inputs, capture-tool and runner entries, each equal to its hard-coded sha256 (inputs: to the pin); outputs present; capture record present | DATA GATE |
| A3 / A4 | SOL pin and header; BTC manifest, receipts, pins, times, STOPPED | DATA GATE |
| B0 | The stored metadata is a p008m-1.4 metadata output and matches its own canonical digest. The capture record is the `008M v1.4` record, stopped at `metadata`, and names the pinned list and the frozen `p008m.py`, capture tool and runner. Every file in it matches; it lists both outputs, and its metadata digest equals the stored one. The inputs are the pinned ones. The status is `METADATA_ACCEPTED_ASSUMED_LAG_SCREEN_ONLY` (otherwise DATA GATE). The frozen validator reproduces the status, canonical digest and CSV bytes from the captured runs. Every row is well formed. | MEASUREMENT GATE (status → DATA GATE) |
| B1 | SOL rows, BTC Coinbase boundary contract | MEASUREMENT GATE |
| B6 / B7 | SOL fixes ≥ 99%, BTC closes ≥ 99% of table days | MEASUREMENT GATE |
| C | ≥ 90% of evaluation days feature-valid | MEASUREMENT GATE |

The self-digest check is not a security boundary: anyone can recompute a digest. It catches careless edits. Deliberate edits are caught by the validator re-run (edited outputs) and by the capture record (edited runs with regenerated outputs), short of someone rewriting the record as well. A rewritten record is caught only against the record sha256 that root pins outside the operator's folder at capture time; `p008o.py` cannot see that pin, so root compares it with `results.json`'s quoted record sha256 before reporting any result.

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

## Fixture evidence (`synthetic-tests-008O-v1.2-001.json`; engineering illustration only)
**Runs.** `test_p008o.py` runs 42 checks: the 36 v1.1 checks, with the replay and the exclusion check extended, and 6 new ones (five gates and the co-filed comparator). The cases are the 33 v1.1 cases, unchanged. On top come 20 gate cases and the causality, missing-exit, comparator-eligibility and co-filed-comparator cases.

All checks pass on container CPython 3.13.18. On 3.12.3 and 3.11.18 the container has no NumPy, so the protocol 008 NumPy OLS cross-check reports "skipped" and `all_pass` covers 41 checks; the exact forecast replay runs on all three. The case digests are identical on all three (`protocol-008O-v1.2.frozen.json`). Native macOS 3.13.5 has not been run.

The cross-interpreter digest leaves out three runtime stamps:
- the stored 008-M metadata file's sha256;
- the capture record's sha256;
- the capture record's time.

Each fixture regenerates these files, which carry the generating interpreter's runtime stamp or the wall clock. The validator's canonical digest of the metadata is compared instead. On a real data root these files are produced once, so the full results digest is stable.

**Inputs.** Each fixture builds a full 008-M v1.4 data root and runs the frozen `p008m.py` as the runner would: plan2, Phase 2, then metadata. It copies the frozen capture tool and runner beside it, lists all five pinned files in a fixture sha256 list, and writes the capture record with the runner's own `write_record`. Every world passes 008-M, including its body-agreement gate. The v1.0 worlds contain:
- 8 synthetic issuers;
- 30 clustered Item 3.02 filings (+40% follow-ons). About 20% are filed in the morning and are therefore reading-dependent;
- 80 non-3.02 filings;
- one co-registrant filing.

**Results.** Four seeds (801–804) per world. All 33 cases give the same decisions, criteria, trade counts, issuer counts, means, comparator counts and event counts as in v1.1:

| World | Supported | Incomplete | Not supported | Criteria that fail |
|---|---|---|---|---|
| null | 0 | 0 | 4 | C2, C3, C5, C6, C8 and C9 in all |
| planted flow +1.0%/day × 14 days after every 3.02 (reported only) | 2 | 0 | 2 | C9 in both; C2, C3 and C5 in one |
| planted flow +2.0%/day × 14 days (detection check, added after v1.0 runs 1–2) | 4 | 0 | 0 | none |
| attention only (any filing) | 0 | 0 | 4 | C5 in all |
| single issuer | 0 | 0 | 4 | C2, C5 and C9 in all |
| issuer-concentrated | 0 | 0 | 4 | C9 in all, and C9 alone in 3 (in the fourth, C5 is unresolved with 7 comparator trades) |
| reverse causality (raises after rallies, momentum) | 0 | 2 | 2 | C1 in the two incomplete seeds; C2, C3, C8 and C9 in the other two |

**The issuer-concentrated world** has 18 raises by one issuer and 14 by the other seven. Each of the other issuers' raises is more than 30 days from every raise of the first. The drift, 3%/day for 14 days, follows only the first issuer's raises. It was the second design tried; a first draft was supported in 3 of 4 seeds (`design.history`).

**Power.** The supported cases had a mean 14-day r of 13.7–39.2%. Only effects of roughly that size pass every criterion at fixture sample sizes. A NOT SUPPORTED or INCOMPLETE real result therefore excludes only large effects. The seeds do not calibrate power.

**Other checks:**
- **Independent replay (extended in v1.2, F4).** For every case that reaches the analysis (33), the test recomputes from the output CSVs and the 008-M table:
  - the one-position schedule of both strategies, from the signal columns, compared with the schedule columns and the trades;
  - every evaluation day's forecast, its status and its OLS row count. The forecast is the OLS fit of r14 on [1, SOL momentum, BTC momentum] over the feature- and label-valid rows j ≤ T − 15, solved exactly with fractions and rounded once. Agreement with the outputs is required to 1e-9 relative (floor 1e-3; the float OLS differs by about 1e-14);
  - every excess return e, from that forecast, and every statistic behind C1–C9 built on it: each trade's r, the means, all bootstrap intervals including C5's difference interval and C9's interval without the top issuer, the top issuer, the halves, the top-3 removal, drift and the delayed legs;
  - C1–C9, the decision, and the final cash of every leg (four scenarios, two account sizes, and the cost grid). The issuers come from its own union-find.

  Result: 32 full replays and 70,518 values, with no mismatch. The remaining case has an unresolved trade, and only its decision's consistency with that is checked.
- **C9 and C5.** C9 fails in every issuer-concentrated seed. The few-comparator case (planted 2%/day, 16 non-3.02 filings, 7 comparator trades) leaves C5 unresolved, and the decision is INCOMPLETE.
- **Issuers.** In the split world, every second Item 3.02 filing of the flow issuer is co-filed with a co-registrant whose CIK is smaller; the split leaves the trades, issuer count, C9 and C1 identical in all four seeds. Across the 33 analysed cases, the issuer count equals the independent component count; the smallest-CIK rule would have changed it in 3 cases, and counting every CIK in 14. **New in v1.2:** in the reference case, a non-3.02 filing co-filed by the two smallest traded issuers joins them. The issuer count drops from 7 to 6, the trades are unchanged, and a primaries-only component rule would still give 7.
- **Event mapping:**
  - the traded sets equal the robust primaries and the eligible comparators;
  - trades fall on their filings' decision day;
  - no reading-dependent primary is traded;
  - every comparator trade has a strictly earlier resolved primary of a shared CIK;
  - every event's issuer is its CIK component;
  - in a dedicated case, a reading-dependent comparator and a comparator whose only earlier primary is unresolved are never used;
  - all three exclusion maps, and the reported denominators and counts, are exact (v1.2). The reference case exercises the primary map and the untimed count (10), and the dedicated case the same-issuer map.
- **Signals:** exact on every decision row. The clear window blocked 761 comparator days across the cases.
- **Metadata recheck:** byte-identical. Every results file quotes the capture record.
- **Gates.** Twenty gates stop before any outcome:
  - **DATA GATE:** metadata missing, Phase 2 missing, no resolved primary, capture record missing, a swapped `p008m.py`, a swapped capture tool (v1.2), the list, inputs and evidence pins, and the SOL and BTC pins.
  - **MEASUREMENT GATE:** a tampered CSV, a tampered status with its digest recomputed, tampered denominators (status and digest kept), a tampered Phase-1 body, forged Phase-2 runs with consistent receipts and regenerated outputs, and four v1.2 record edits: a record that names another capture tool, one that names another list, one that stopped before the metadata step, and an edited metadata-digest field.

  Each MEASUREMENT GATE case is built to reach the layer it tests. The tampering happens before the capture record is written, so the record matches the tampered files, except for the forged runs and the record edits, which come after it.
- **Causality and determinism:**
  - later prices and filings perturbed from 2025-12-01 change no earlier decision row;
  - deleting a future exit fix leaves the schedule identical, and the trade becomes UNRESOLVED;
  - OLS rows are strictly prior-matured;
  - fresh processes are identical;
  - no bytecode is written into the frozen directories.
- **Protocol 008 replays (reused):** cash, bootstrap and the NumPy OLS cross-check, on the reference case.

**Mutation sensitivity** (`mutation-sensitivity-008O-v1.2-001.json`). Thirty-two deliberate defects, each caught by at least one failing check, plus an unmutated control that passes every check:
- **the 22 v1.1 mutants** (twelve from v1.0, the six that survived the v1.0 suite, and each v1.1 repair reverted), with one anchor updated for the new A2 list;
- **the review's six (F4):** the next decision at T+15, at T+13 (overlapping legs), components from primary rows only, misreported untimed-comparator exclusions, the record's digest field unchecked, and a forecast without the BTC term;
- **each v1.2 repair reverted (F6):** the record's tool hashes, its list hash and its stop step unchecked, and the list no longer required to pin the capture tool and runner.

For the ten new mutants, `INTENDED` names the checks written to catch each one, and all ten are caught by one of them. The forecast mutant is also caught on CPython 3.12 without NumPy, by the exact replay (recorded in the frozen record).

## Exact native commands (the operator or root; existing Python, no installs)
```sh
PY=$HOME/Github/RSCH/quant-platform/.venv/bin/python
DATA=$HOME/sol-research-staging-20261115/data
ST=$DATA/sol-treasury-raise-flow-20261115
O=$ST/protocol-008O-v1.2
cd "$O" && shasum -a 256 -c protocol-008O-v1.2.sha256
"$PY" -B -I test_p008o.py --protocol-dir "$O" --m-dir "$ST/protocol-008M-v1.4" --p008-dir "$ST" --work "$(mktemp -d)/w" --out "$O/synthetic-tests-008O-v1.2-native.json"
# before the metadata stage exists: must stop at DATA GATE (A2) without parsing any price
"$PY" -B -I p008o.py --data-root "$DATA" --inputs "$O/protocol-008O-v1.2-inputs.json" --out "$O/run-008O-dryrun"
# after the attended SEC pull (protocol-008M-v1.4/run_008m_v14.py) has written metadata-out-001 and the capture record,
# root has pinned the record's sha256, and the review of 008-M v1.4 and 008-O v1.2 is recorded:
"$PY" -B -I p008o.py --data-root "$DATA" --inputs "$O/protocol-008O-v1.2-inputs.json" --out "$O/run-008O-001"
"$PY" -B -I p008o.py --data-root "$DATA" --inputs "$O/protocol-008O-v1.2-inputs.json" --out "$O/run-008O-002"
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
  - an as-of sample. The EFTS index, item lists and filing dates are current-vintage. Whether a filing lies inside one recent-submissions response depends on its issuer's later filing volume, and the same coverage decides whether a primary is known, and so how other rows of its CIK are timed (008-M v1.4 §3a condition 4 and §3b; fail-closed under §3c);
  - performance on unused data.
