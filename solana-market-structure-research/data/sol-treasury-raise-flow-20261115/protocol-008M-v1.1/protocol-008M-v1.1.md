# Protocol 008-M v1.1: metadata-only repair, reading-robust timing (pre-outcome)

**Status.** Frozen for root review. Metadata only:

- The author made **zero** target filing or search GETs. Only SEC documentation was read: two pages root cited, listed in `source-contract-008M-v1.1.json`.
- No price was read, and no feature, threshold, coefficient, return or PnL was computed.
- Protocol 008 and 008-M v1.0 are preserved unchanged:
  - On 2026-11-20 the author copied v1.0 from the exact chat archive into `protocol-008M/`, checking the archive sha256 `d7a8a542…` and the archive's safety, then read back all 10 checksums.
  - A replay of the v1.0 fixtures in the Mac's Linux VM (CPython 3.10.12, aarch64) gave 47/47 checks with identical case summaries.
  - A plan2 dry run confirmed every evidence pin and stopped at `DATA_GATE_PHASE1_NOT_RETRIEVED` (see `handoff-008M-001/`).

**Scope of changes.** v1.1 changes only what root's handoff review (`root-source-handoff-review-008M-001.json`) requires. Everything else is identical to v1.0 (§5).

| Root finding | v1.1 response |
|---|---|
| 1. The zone of the JSON `acceptanceDateTime` is undocumented, and choosing ET or UTC by plausibility is inference that cannot establish verified historical eligibility. | **No reading is chosen or inferred for classification** (§1). A row is REGULAR only when every candidate reading agrees. The plausibility diagnostic is descriptive. It can only stop the stage when no candidate is plausible (§2). |
| 2. Acceptance + 90 min is an assumed lag. | **Kept and labelled `ASSUMED_LAG_UNVERIFIED`.** The SEC says filings are "often" on sec.gov within 1–3 minutes. It does not guarantee or predict the lag, and it keeps no first-availability timestamp. The lag is measured from the latest candidate acceptance instant. |
| 3. One recent-submissions response per CIK does not cover 22 months. | **Older accessions are `UNKNOWN_OUTSIDE_RECENT_COVERAGE`** (§3). The older page is named and never fetched. |
| 4. Separate statuses and full denominators are needed; comparator eligibility may use prior metadata only. | **Each row carries separate status columns, and the full funnel is reported** (§4). The comparator uses only reading-robust decisions of strictly earlier primaries. |

## 1. Reading-robust timing rule

**Candidate readings** of the `acceptanceDateTime` digits:

- **ET wall clock with daylight saving.** The trailing `Z` is ignored.
- **Fixed EST (UTC−5) all year.** The PDS spec and the SEC webmaster FAQ say "EST" and say nothing about daylight saving.
- **True UTC.**

**How a row is classified:**

1. For each reading, the v1.0 rule is applied on the Eastern wall clock:
   - outside EDGAR hours or on a non-business day: HOURS;
   - at or before 17:30:00 with filing date = date: REG;
   - at or before 17:30:00 with any other date: ADJ;
   - after 17:30:00 with filing date ∈ {date, next business day}: LATE;
   - otherwise: ADJ.
2. The row's class depends on how the readings compare:

| Readings | Row class |
|---|---|
| All REG with one decision | `REGULAR_WINDOW_READING_ROBUST_ASSUMED_LAG` |
| All the same unresolved class | That class, with basis `READING_ROBUST` |
| Any disagreement | `UNRESOLVED_TIMEZONE_READING_DEPENDENT`. The per-reading classes are kept, e.g. `ET:REG\|EST:LATE\|UTC:REG`. |

**Robust window, in digits:**

| Date type | Robust window |
|---|---|
| EDT dates | 10:00:00–16:30:00 |
| EST dates | 11:00:00–17:30:00 |

In both cases the filing date must equal the acceptance date. `calendar-check` verifies every business day of the window: both edges are robust, and one second outside either edge is not. That is 1,820 edge checks. Every robust edge maps to decision = date + 1 at 00:00 UTC, at least 90 min after the latest candidate instant. The minimum margin is exactly 5,400 s, at 17:30:00 on EST dates.

**For REGULAR rows:**

| Field | Value |
|---|---|
| `acceptance_utc_candidates` | All three candidate instants |
| ASSUMED availability | The latest candidate + 90 min |
| Decision | The next 00:00 UTC at or after it |
| Entry proxy | The close of the 00:00–01:00 UTC candle, 1 h later |

**Cost.** This is an outcome-blind loss. Morning acceptances, and late-afternoon acceptances on EDT dates, become reading-dependent. If the field turns out to be true UTC, most afternoon filings become reading-dependent instead.

In the fixtures, the same true filings give 11 robust primaries when encoded as ET digits and 4 when encoded as UTC digits.

A later stage may, if root approves, add a separately frozen sensitivity screen under one explicitly ASSUMED reading. v1.1 does not.

## 2. Acceptance-semantics sanity check (descriptive; never classifies)

`acceptance_reading_diagnostic` is computed over the ordinary registrant filings in the fetched bodies. Calibration rows are the same as in v1.0: frozen form list, filing date 2024–2026, no midnight placeholders, no conflicts. It reports, for each reading:

- the number of rows inside EDGAR hours;
- the filing-date consistency;
- `most_plausible_reading_INFERENCE_ONLY`.

Its `used_for_classification` field is always `false`, and no output has a "chosen" reading.

The diagnostic gates only in one case: there are at least 50 rows and no reading puts at least 99 % of them inside EDGAR hours. Then the field's semantics lie outside the candidate set, and the status is `DATA_GATE_ACCEPTANCE_SEMANTICS`. Below 50 rows the check is reported as `UNCHECKED_TOO_FEW_ROWS`, and classification proceeds, because it does not depend on the diagnostic. `DATA_GATE_TIMEZONE` (v1.0) no longer exists.

## 3. Coverage

| Case | Result |
|---|---|
| `filings.files` is empty | The recent response is complete, per the documented structure. |
| `filings.files` is non-empty, and the accession is dated on or before the earliest `filingDate` in `filings.recent` | `UNKNOWN_OUTSIDE_RECENT_COVERAGE`. Any older page that covers the date is named in `followup` and not fetched. |
| An accession inside coverage is absent | `UNRESOLVED_NOT_FOUND_WITHIN_COVERAGE` |

`coverage_by_cik` reports, for each fetched CIK:

- the number of recent rows;
- the number of older pages;
- `complete_per_api`;
- the earliest recent filing date.

## 4. Status vector and denominators

`accessions-008M.csv` columns: one column per status, plus the per-reading detail.

| Column | Values |
|---|---|
| `matched_current_index` | Always 1 (current index only). |
| `submissions` | `FOUND`, `NOT_FOUND_WITHIN_COVERAGE`, `OUTSIDE_RECENT_COVERAGE`, `NOT_FETCHED`, `SOURCE_CONFLICT`, `UNTIMED` |
| `parseable_consistent` | 1, 0 or blank |
| `classes_by_reading` | Per-reading classes, e.g. `ET:REG\|EST:LATE\|UTC:REG` |
| `acceptance_utc_candidates` | The candidate acceptance instants, one per reading |
| `timing_basis` | `READING_ROBUST`, `READING_DEPENDENT` or blank |
| `availability` | The row class |
| `public_availability` | `ASSUMED_LAG_UNVERIFIED` only for robust REGULAR rows; `UNKNOWN` otherwise. It is never "verified". |
| `financing` | `UNVERIFIED` for every primary |

`denominators` in `metadata-008M.json` reports:

- EFTS documents, excluded documents and accessions in the window;
- for each role: accessions and issuers;
- the counts of every status column;
- decision days, for primaries;
- as-of status, for comparators.

## 5. Unchanged from v1.0 (see `protocol-008M/protocol-008M.md`)

**Requests and contracts.** The following are identical to v1.0:

- Phase 1: the same 20 requests, canonical sha256 `93175148…f036ed`;
- the Phase-2 selection rule (smallest CIK per primary, ascending);
- the combined caps: 20 GETs, 5 MB, 120 s, 1.1 s spacing, no retries or redirects;
- the allowlisted origins;
- the receipt contract;
- the stop rules;
- the P0 user-agent prerequisite: unverified, no user-agent assumed, receipts record only `user_agent_declared: true`;
- the search-health and schema contract (`timed_out`, shards, exact stable totals, pages, ids, accession consistency, valid zero hits);
- the event label `PHRASE_MATCHED_ITEM_3_02_8K`;
- the frozen, unexecuted codebook, with `documents_needed`;
- the permanent DATA GATES: verified point-in-time availability, verified event class and tradable mechanism.

**Comparator rule.** The rule is unchanged, except that "resolved" now means reading-robust REGULAR.

**Statuses.** v1.0's precedence, with one change: `DATA_GATE_TIMEZONE` is replaced by `DATA_GATE_ACCEPTANCE_SEMANTICS`, at the same position.

**Run directories.** New: `protocol-008M-v1.1/edgar-metadata-008M/phase{1,2}-run-001`. Nothing has been retrieved.

## 6. Commands (root native Python; root executes, the author never does)

```
PY=/Users/thomasou/Github/RSCH/quant-platform/.venv/bin/python
D=/Users/thomasou/sol-research-staging-20261115/data
M=$D/sol-treasury-raise-flow-20261115/protocol-008M-v1.1
$PY -B -I $M/test_p008m.py   --protocol-dir $M --work <NEW_EMPTY_DIR> --out <NEW_DIR>/synthetic-tests-008M-v1.1-root.json
$PY -B -I $M/mutate_p008m.py --protocol-dir $M --work <NEW_EMPTY_DIR> --out <NEW_DIR>/mutation-sensitivity-008M-v1.1-root.json
# only after P0 and root acceptance: Phase 1 with root's own capture tool -> $M/edgar-metadata-008M/phase1-run-001
$PY -B -I $M/p008m.py plan2    --data-root $D --inputs $M/protocol-008M-v1.1-inputs.json --out $M/plan2-out-001
# only if plan2 status is PHASE2_PLAN_READY: run plan2-out-001/phase2-request-plan-008M.json -> $M/edgar-metadata-008M/phase2-run-001
$PY -B -I $M/p008m.py metadata --data-root $D --inputs $M/protocol-008M-v1.1-inputs.json --out $M/metadata-out-001
```

## 7. Fixtures (synthetic only; not evidence about real data or power)

`test_p008m.py` runs 53 checks across 35 cases. The v1.0 health, capture, budget and provenance cases are kept. New or changed checks cover:

- every planted class and as-of status in the baseline, now with reading-dependent rows;
- an **independent zoneinfo oracle** that reproduces every found, source-consistent row (28 of the 31 found rows; class, per-reading classes and decision) under ET-encoded digits, and again under UTC-encoded digits of the same filings;
- exact per-reading strings and decision edges in both seasons;
- the diagnostic being descriptive only;
- a world with no plausible reading, which gates;
- a world with too few rows, which is reported and not gated;
- a mid-day-only world, classified without any reading being preferred;
- the coverage `UNKNOWN` row and its named, unfetched page;
- the exact status vector and the denominators funnel.

**Sensitivity.** `mutate_p008m.py` applies 11 seeded one-line mutants. Every mutant fails at least one check, and the unmodified code passes all of them. One mutant (cutoff at 22:00) also trips p008m's own decision invariant. The mutants are:

- as-of eligibility from any primary;
- `timed_out` ignored;
- shard health ignored;
- cutoff at 22:00;
- date consistency ignored;
- the ET reading alone;
- the coverage boundary ignored;
- the semantics gate disabled;
- the lag shortened to 60 min;
- fetching every issuer;
- user-agent attestation ignored.

**Runtimes.** Recorded in `synthetic-tests-008M-v1.1-001.json` and `protocol-008M-v1.1.frozen.json`. None is native macOS 3.13.5; root's replay decides.

## 8. What v1.1 still cannot show

- dissemination or indexing times, or the true acceptance-time semantics;
- verified closings, cash proceeds, SOL allocation, venue, size, impact or a speed race;
- any return.

Its best outcome, `METADATA_ACCEPTED_ASSUMED_LAG_SCREEN_ONLY`, admits only a current-vintage association screen. That screen uses an ASSUMED lag on reading-robust rows, with full denominators. It is a different exploratory target, and it needs a separately frozen, root-approved outcome stage.

Any later confirmation window must be separately frozen, genuinely unused, and backed by decision-time evidence. SOL stays the traded asset.
