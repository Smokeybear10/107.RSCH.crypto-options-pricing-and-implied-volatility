# Protocol 008-M v1.2: metadata-only repair, prior-only timing (pre-outcome)

**Status.** Frozen for independent review. Metadata only:

- The author made **zero** target filing or search GETs. Only documentation was read: three web searches and five pages on Elasticsearch shard semantics, all inconclusive (`source-contract-008M-v1.2.json`).
- No price was read, and no feature, threshold, coefficient, return or PnL was computed.
- Protocol 008, 008-M v1.0 and 008-M v1.1 are preserved unchanged. v1.2 lives in its own folder, `protocol-008M-v1.2/`.
- The capture tool and its one-command runner now live in this folder, pinned by the same checksum list. In v1.1 they sat in a separate, unpinned folder.

**Why v1.2.** The independent review of v1.1 (`autopilot/reviews/review-008M-v1.1-2026-11-21.md`) returned REPAIR REQUIRED (narrow):

- **What held:** the timing rule. The reviewer's own brute-force oracle disagreed with the code at none of 693,090 points, and every frozen fixture, mutant and capture result reproduced.
- **What did not:** root's finding 4, prior-only comparator eligibility, was not met by construction.

v1.2 changes only the items below; everything else is v1.1 (§5).

| Finding | v1.2 response |
|---|---|
| **F1 (major).** A later primary could change an earlier row. Phase 2 fetches the smallest CIK of every primary in the window, and v1.1 timed a row from *any* fetched body of *any* of its CIKs. So a later co-registrant raise could make an earlier comparator `ELIGIBLE_ASOF`, or lift an earlier primary from UNKNOWN to REGULAR. | **Prior-only by construction (§3a).** A row with file date d is timed only from bodies of CIKs that were the smallest CIK of a primary filed before d. A primary may also use its own smallest CIK. A non-3.02 row is a same-issuer candidate only if it shares a CIK with a primary filed before d. The Phase-2 request set is unchanged. Fixtures: the reviewer's cases A1 and A2, plus prefix invariance at five cutoffs. |
| **F2.** Comma-joined or otherwise unrecognised EFTS items turned every primary into a comparator, and the stage was *accepted* with an empty primary set. | Every in-window 8-K must list at least one item, and every item must normalise to `N.NN`. Otherwise `DATA_GATE_ENUMERATION_SCHEMA`. |
| **F3.** A submissions body without `filings.files` was read as complete coverage. | `filings.files` must be present and a list. Otherwise `DATA_GATE_SUBMISSIONS_SCHEMA`. |
| **F4.** Impossible acceptance digits (`2025-02-30`, `24:00:00`) crashed the validator. | They give `DATA_GATE_SUBMISSIONS_SCHEMA`. |
| **F5.** A User-Agent with a bare CR or LF passed the capture check. The resulting header error, which contains the name and e-mail, was written to the receipts. | The capture tool accepts only one line of printable ASCII with a name and an e-mail address. It removes the User-Agent and each of its words from any error text before writing or printing it. |
| **F6.** plan2 checked only start spacing, while the capture tool kept a 30 s reserve. A plan marked ready could fail after spending GETs, and the 120 s cap was checked only between requests. | **One shared rule** (`capture_rule` in the plan; §5). Spacing is 1.2 s, with a 20 s request deadline. A request may start only if the elapsed time plus 20 s fits the cap. Every request has a hard deadline covering connect, send and *each* read: min(start + 20 s, first send + phase cap). plan2 plans Phase 2 only if 1.2·(n−1) + 20 ≤ the residual seconds, and the capture tool refuses any other plan. |
| **N2.** The CSV was unquoted, so a newline in an EFTS `file_type` split rows. | `file_type` is reduced to printable ASCII, with separators and quotes replaced. Every cell is then checked; an unsafe cell gates. |
| **N3.** `_shards` arithmetic such as successful > total with skipped < 0 was accepted. Receipts could omit `method`. Parseable and consistent shared one column. | Health requires failed = 0, successful = total and 0 ≤ skipped ≤ successful. `method: GET` is required. `sources_consistent` and `acceptance_parseable` are separate columns. |
| **N3, found by the author while answering.** v1.1's rule (successful + skipped = total) was wrong for Elasticsearch, which is believed to count skipped shards inside `successful`. It accepted an *incomplete* response (total 5, successful 3, skipped 2) and gated a healthy one (5, 5, 2). | Fixed by the rule above. That rule never accepts an incomplete response under either counting convention. Under the other convention it would gate a complete response with skipped > 0, which fails closed. The convention itself is not confirmed by any page read. |
| **N3.** The capture recorded `eof: true` when the body was shorter than its Content-Length. | Such a body, or a cut chunked body, is now a failure. This is tested against a real local server. |
| **N4.** Stale or unsupported claims in the v1.1 text. | Corrected in §2 and §7. See the notes there. |
| **N5.** Provenance gaps. | Outputs record the validator's sha256 and the capture rule. The capture tool and runner are pinned, and the TLS preflight is declared in the plan. |
| **N1 (inherent).** Selection on later information. | Disclosed, not removed (§3b). |

## 1. Reading-robust timing rule (unchanged from v1.1)

**Candidate readings** of the `acceptanceDateTime` digits:

- **ET wall clock with daylight saving.** The trailing `Z` is ignored.
- **Fixed EST (UTC−5) all year.**
- **True UTC.**

**How a row is classified:**

1. For each reading, the rule is applied on the Eastern wall clock:
   - outside EDGAR hours or on a non-business day: HOURS;
   - at or before 17:30:00 with filing date = date: REG;
   - at or before 17:30:00 with any other date: ADJ;
   - after 17:30:00 with filing date ∈ {date, next business day}: LATE;
   - otherwise: ADJ.
2. A row is `REGULAR_WINDOW_READING_ROBUST_ASSUMED_LAG` only when every reading is REG with one decision. If every reading gives the same unresolved class, the row gets that class. Any disagreement gives `UNRESOLVED_TIMEZONE_READING_DEPENDENT`.

**Robust window in digits.** EDT dates: 10:00:00–16:30:00. EST dates: 11:00:00–17:30:00. The filing date must equal the acceptance date.

**Decision rule.** ASSUMED availability is the latest candidate + 90 min. The decision is the next 00:00 UTC at or after it. The entry proxy is the close of the 00:00–01:00 UTC candle.

`calendar-check` verifies both edges, and one second outside each, on every business day: 1,820 checks. The minimum margin is 5,400 s.

## 2. Acceptance-semantics diagnostic (descriptive; never classifies)

**Correction (N4).** v1.1 said "inside EDGAR hours". The diagnostic in fact counts rows at 06:00:00–22:00:59 Eastern wall clock on **weekdays**, not on EDGAR business days. Holidays are therefore counted as inside.

**When it gates.** Only when it has at least 50 rows and no reading reaches 99 %. The gate is `DATA_GATE_ACCEPTANCE_SEMANTICS`. It never classifies a row.

## 3. Prior-only timing and coverage

### 3a. Which bodies may time a row (F1)

**Watch list.** CIK c is on the watch list from date w(c): the first file date of a primary whose smallest CIK is c.

**Timing sources.** A row with EFTS file date d may be timed from the fetched body of CIK c only in two cases:

- c is one of its CIKs and w(c) < d;
- the row is a primary and c is its own smallest CIK.

**Roles.**

| Role | Rule |
|---|---|
| `COMPARATOR_SAME_ISSUER_CANDIDATE` | A non-3.02 row that shares a CIK with a primary filed before d |
| `COMPARATOR_NO_EARLIER_PRIMARY_UNTIMED` | Any other non-3.02 row. Counted, never timed. Renamed from v1.1's `…OTHER_ISSUER…`, because it now also holds same-issuer filings made before the issuer's first primary. |

**`ELIGIBLE_ASOF`.** Unchanged from v1.1: a reading-robust REGULAR primary of a shared CIK with a strictly earlier decision.

**Consequence.** Every rule above uses only primaries filed before the row, plus a primary's own smallest CIK. Adding or removing later filings therefore cannot change an earlier row's statuses. A later filing can still trigger a stage-wide gate, such as the budget, schema or semantics gate, which stops the whole stage. The fixtures test row invariance directly, at five cutoffs.

### 3b. Coverage, and what stays current-vintage (N1)

**Coverage cases.**

| Case | Result |
|---|---|
| `filings.files` is missing or not a list | `DATA_GATE_SUBMISSIONS_SCHEMA` |
| `filings.files` is empty | The recent response is complete |
| `filings.files` is non-empty, and the row is dated on or before the earliest recent `filingDate` | `UNKNOWN_OUTSIDE_RECENT_COVERAGE`. Older pages are named, never fetched |
| A row inside coverage is absent | `UNRESOLVED_NOT_FOUND_WITHIN_COVERAGE` |

**Inherent selection, disclosed and not removed.** The REGULAR subset is **not an as-of sample**:

- The EFTS index, item lists and filing dates are as of the capture date.
- Whether a row lies inside one recent-submissions response depends on how many filings its issuer made later. The response holds at least one year or 1,000 filings, whichever is more. For an issuer with fewer than 1,000 filings in total it holds everything.

Any outcome stage must carry this qualification.

## 4. Status vector and denominators

The `accessions-008M.csv` columns are v1.1's, except that `parseable_consistent` is replaced by two columns:

| Column | Values |
|---|---|
| `sources_consistent` | 1 when the submissions row agrees with EFTS on form, filing date and items; 0 when not; blank if not found |
| `acceptance_parseable` | 1 when an acceptance time is present (a present value always parses, or the stage gates); 0 when missing; blank if not found |

**Other columns.** Unchanged from v1.1:

- `matched_current_index`
- `submissions`
- `classes_by_reading`
- `acceptance_utc_candidates`
- `timing_basis`
- `availability`
- `public_availability`
- `financing`

**CSV safety.** Cells are printable ASCII. Commas appear only as field separators, and semicolons only inside the list columns.

**Denominators.** They count every status column per role, including both new columns.

## 5. Unchanged from v1.1, and the shared capture rule

**Unchanged from v1.1:**

- the 20 Phase-1 requests, canonical sha256 `93175148…f036ed`;
- the Phase-2 request set: the smallest CIK of each primary, ascending;
- the combined caps: 20 GETs, 5 MB, 120 s, 1.1 s validator spacing, no retries or redirects;
- the allowlisted origins and the receipt contract (`method` is now required);
- the stop rules;
- the search-health contract;
- the event label `PHRASE_MATCHED_ITEM_3_02_8K`;
- the frozen, unexecuted codebook;
- the permanent DATA GATES.

**User-Agent (P0).** Thomas decided the User-Agent on 2026-11-21, for runs he attends. It is supplied only at run time, in `SEC_UA`, and is never written anywhere. Receipts record only `user_agent_declared: true`.

**Capture rule** (`combined_budget.capture_rule`, shared by `p008m.py` plan2 and `capture_008m.py`):

| Item | Rule |
|---|---|
| Start spacing | 1.2 s between request starts. The validator requires at least 1.1 s. |
| Request deadline | 20 s |
| Next request | Allowed only if (seconds since the phase's first send) + 20 ≤ the phase's cap |
| Hard deadline | Connect, send and every single socket read end by min(start + 20 s, first send + phase cap) |
| Phase 2 feasible | Only if 1.2·(n−1) + 20 ≤ the residual seconds. Otherwise plan2 gives `DATA_GATE_COMBINED_BUDGET` before any Phase-2 request, and the capture tool refuses the plan. |

**Preflight** (declared in the plan). Before each phase, the tool opens one TCP connection to the phase host, through the configured HTTPS proxy if any, and completes one TLS handshake. It sends no HTTP request.

## 6. Commands (Thomas, attended; native Python)

```
PY=/Users/thomasou/Github/RSCH/quant-platform/.venv/bin/python
D=/Users/thomasou/sol-research-staging-20261115/data
M=$D/sol-treasury-raise-flow-20261115/protocol-008M-v1.2
cd "$M" && shasum -a 256 -c protocol-008M-v1.2.sha256
$PY -B -I $M/test_p008m.py         --protocol-dir $M --work <NEW_EMPTY_DIR> --out <NEW_DIR>/synthetic-tests-008M-v1.2-native.json
$PY -B -I $M/test_capture_008m.py  --capture-dir $M --protocol-dir $M --work <NEW_EMPTY_DIR> --out <NEW_DIR>/capture-tests-008M-v1.2-native.json
# only after the v1.2 review is recorded; SEC hosts must be reachable; Thomas attends:
SEC_UA='<one line: name and e-mail>' $PY -B -I $M/run_008m_v12.py --data-root $D
```

**Runner steps.** The runner stops at the first gate or failure, never retries, and never reuses a run directory:

1. Phase-1 capture.
2. `p008m.py plan2` → `plan2-out-001`.
3. Phase-2 capture, only if the plan is `PHASE2_PLAN_READY`.
4. `p008m.py metadata` → `metadata-out-001`.

## 7. Fixtures (synthetic only; not evidence about real data or power)

### Validator tests

`test_p008m.py` runs **67 checks across 52 cases**. All 53 v1.1 checks are kept. Five of them have updated expectations because of the role rule or the column split: the planted classes, the oracle's found-row count, the counts, the status vector and the denominators. The 14 new checks are:

- **Prior-only timing (F1):**
  - Review case A1: a later G2 primary changes none of the earlier rows; G2a stays `UNRESOLVED_NOT_FETCHED`.
  - Review case A2: a later Y primary does not lift X1 [X, Y] out of `UNKNOWN_OUTSIDE_RECENT_COVERAGE`.
  - Prefix invariance: the A1 world is cut before 2025-06-01, 2025-11-05, 2026-01-15, 2026-04-15 and 2026-05-05. Every row filed before the cutoff is identical in all statuses, with or without the later filings.
- **Schema gates:**
  - comma-joined items and empty items;
  - a missing `files` key;
  - impossible acceptance digits on 02-30 and at 24:00.

  These checks are crash-tolerant: a validator crash fails the check instead of stopping the harness.
- **Other new checks:**
  - a `file_type` containing a newline, comma, semicolon and quote leaves 57 table lines with equal field counts;
  - impossible shard arithmetic gates, and skipped-as-successful shards pass;
  - a receipt without `method` gates;
  - the validator's sha256 appears in its outputs;
  - plan2 feasibility equals the shared rule at five request counts.

**Updated baseline expectations.** Rows A1 and A3, made before or on the date of issuer A's first primary, are now `COMPARATOR_NO_EARLIER_PRIMARY_UNTIMED`. The as-of tally is therefore 3 eligible, 1 ineligible and 2 unresolved.

**Oracle (N4 correction).** In v1.1 this was called an "independent zoneinfo oracle". Only its timezone conversion is independent (zoneinfo); its rule logic and holiday list copy the specification. It therefore checks the implementation, not the rule. The reviewer's separately written brute-force oracle confirms the rule.

### Capture tests

`test_capture_008m.py` runs **16 checks**:

- **Fake SEC, end to end:**
  - the stop rule and real ≥ 1.1 s spacing;
  - redirect, server error, malformed JSON, body over cap and oversized total;
  - Phase-2 failure;
  - invalid User-Agents (LF, CR, leading space, non-ASCII, no e-mail, empty) refused before anything is written;
  - error text containing the User-Agent is scrubbed before anything is written.
- **Real fetch against 127.0.0.1:**
  - a 301 is not followed;
  - a Content-Length shortfall and a cut chunked body fail;
  - the byte cap holds;
  - a response dripping 10 bytes per 0.6 s is stopped at a 2 s phase cap.
- **Virtual clock.** plan2 feasibility agrees with what `capture()` completes, and the CLI refuses an infeasible plan2.

### Mutation sensitivity

`mutate_p008m.py` runs the 11 v1.1 mutants plus 10 new ones:

- timing from any fetched CIK;
- roles from the whole window;
- item tokens unchecked;
- `files` key optional;
- impossible acceptance crashing;
- `file_type` unsanitised;
- the v1.1 shard rule;
- receipt method optional;
- v1.1 feasibility;
- validator sha not recorded.

All 21 are caught, and the unmutated code passes every check.

**N4 correction.** 20 of the mutants fail at least one check. The cutoff-at-22:00 mutant fails no check. It is caught only because p008m's own decision invariant raises an `AssertionError`, which stops the harness; this is reported as `TEST_HARNESS_ERROR`.

### Runtimes

Recorded in `protocol-008M-v1.2.frozen.json`: container CPython 3.13.18, 3.12.3 and 3.11.18. The cases' canonical sha256 must be equal across all three. Only the 3.13 results file is stored; the frozen record lists the other two digests.

The Mac Linux-VM replay is stored separately in `handoff-008M-v1.2-001/`. None of these is the native macOS 3.13.5 runtime.

## 8. What v1.2 still cannot show

- dissemination or indexing times, or the true acceptance-time semantics;
- verified closings, cash proceeds, SOL allocation, venue, size, impact or a speed race;
- an as-of sample (§3b);
- any return.

Its best outcome, `METADATA_ACCEPTED_ASSUMED_LAG_SCREEN_ONLY`, admits only a current-vintage association screen, under an ASSUMED lag and with full denominators. That screen is `protocol-008O`, separately frozen. Any later confirmation window must be separately frozen, genuinely unused and backed by decision-time evidence. SOL stays the traded asset.
