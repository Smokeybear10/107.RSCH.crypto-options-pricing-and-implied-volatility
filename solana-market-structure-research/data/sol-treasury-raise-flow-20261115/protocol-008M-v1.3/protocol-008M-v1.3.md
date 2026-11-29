# Protocol 008-M v1.3: metadata-only repair, known-date ordering (pre-outcome)

**Status.** Frozen for independent review. Metadata only:

- The author made **zero** target filing or search GETs, and read no new documentation for v1.3 (`source-contract-008M-v1.3.json`).
- No price was read, and no feature, threshold, coefficient, return or PnL was computed.
- Protocol 008 and 008-M v1.0, v1.1 and v1.2 are preserved unchanged. v1.3 lives in its own folder, `protocol-008M-v1.3/`, which also holds its capture tool, its runner and, after the attended run, its run directories, outputs and capture record.

**Why v1.3.** The independent review of v1.2 and 008-O (`autopilot/reviews/review-008M-v1.2-008O-2026-11-21.md`) returned REPAIR REQUIRED (minor):

- **What held:** every frozen result reproduced on three interpreters. The F1 repair was correct in filing-date order (200 random worlds, 12,524 row comparisons). The timing rule is byte-identical to v1.1.
- **What did not:** R1, the prior-only rule, trusted filing dates. R4–R6 and R8 are small gaps in the validator and the capture tool. R2, R3 and R7 concern 008-O and are answered by 008-O v1.1, which is frozen separately.

v1.3 changes only the items below; everything else is v1.2 (§5).

| Finding | v1.3 response |
|---|---|
| **R1 (most severe; narrow, fails open).** The watch list and the same-issuer role were ordered by EFTS filing date. Rule 13(b) can move a filing date back to the first attempted transmission, so a primary accepted *after* a row's decision could still count as "earlier". It could lift an earlier primary to REGULAR, make an earlier comparator `ELIGIBLE_ASOF`, and change what 008-O trades. | **Known-date ordering (§3a).** A primary is known from the later of its EFTS file date and the Eastern date of its latest-candidate acceptance, read from its own smallest-CIK body. A primary whose acceptance cannot be read there is never known: it puts no CIK on the watch list and gives no role (fails closed). Fixtures: the reviewer's two worlds, plus six generated worlds at three cutoffs each (§7). Mutant: the watch list by file date. |
| **R4 (fails open).** Item tokens such as `03.02`, `13.02` or non-ASCII digits passed the F2 check, so a primary silently became a comparator. | Tokens must match `^[1-9]\.[0-9]{2}$` in ASCII (8-K items run from 1.01 to 9.01). Every identifier pattern (CIK, accession number, dates, page names, acceptance digits) is ASCII-only. Otherwise `DATA_GATE_ENUMERATION_SCHEMA`, in Phase 1, before any Phase-2 request is planned. |
| **R5 (privacy).** A server that reflects the User-Agent, in a header or in a body, got it written to disk. | **Privacy stop (§5).** If any response header or the body contains the declared User-Agent or its e-mail address (case-insensitive), neither is written. The receipt records a privacy failure, and all retrieval stops. Error text is scrubbed before it is shortened, so no partial word survives. |
| **R6 (fails closed).** The per-request deadline was not hard: dripped headers or chunk-size lines held `fetch` for 8.4–8.8 s against a 2 s deadline, and DNS was unbounded. A ready plan could also stop after spending GETs. | **Watchdog (§5).** Each request runs in a worker thread. At the deadline the socket is shut down and `fetch` returns a failure, whatever the worker is doing, DNS included. A request still connecting at its deadline is never sent. The condition under which a feasible plan is sure to complete, every response within 1.2 s, is now stated in the plan (`completion_guaranteed_if`) and in §5. |
| **R8 (fails closed).** Acceptance years 9999 or 0001 crashed the validator with `OverflowError`. | Years outside 1990–2100 give `DATA_GATE_SUBMISSIONS_SCHEMA`; `OverflowError` is caught as well. |
| **Note C (provenance).** Captured runs could be edited and the outputs regenerated, and 008-O could not tell. | The runner writes `capture-record-008M.json` once, right after the metadata step, and never overwrites it (§5). 008-O v1.1 refuses to run without it and checks every file it lists. |
| **Note D (privacy in documents).** The operator's first name and home-directory paths appeared in research files. | v1.3 files name the operator by role and use `$HOME`-relative paths. Earlier versions are left unchanged, as frozen. |
| **Note E.** plan2 named the v1.1 receipt contract. | It names the v1.3 contract (`method` required). |
| **Note B (claims).** Four v1.2 claims were not true as written. | Restated with their conditions in §3a, §5 and §7. |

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

## 2. Acceptance-semantics diagnostic (unchanged from v1.2)

It counts rows at 06:00:00–22:00:59 Eastern wall clock on weekdays (holidays count as inside). It gates, with `DATA_GATE_ACCEPTANCE_SEMANTICS`, only when it has at least 50 rows and no reading reaches 99 %. It never classifies a row.

## 3. Known-date ordering and coverage

### 3a. Which bodies may time a row (R1)

**Known date.** A primary P is known on k(P), the later of:

- its EFTS file date;
- the Eastern date of its latest-candidate acceptance, read from its own smallest-CIK body.

If P has no acceptance time in that body, or the body does not hold P, P is never known. It still gets its own statuses, but it puts no CIK on the watch list and gives no role.

**Watch list.** CIK c is on the watch list from w(c): the earliest k(P) over known primaries P whose smallest CIK is c.

**Timing sources.** A row with EFTS file date d may be timed from the fetched body of CIK c only in two cases:

- c is one of its CIKs and w(c) < d;
- the row is a primary and c is its own smallest CIK.

**Roles.**

| Role | Rule |
|---|---|
| `COMPARATOR_SAME_ISSUER_CANDIDATE` | A non-3.02 row that shares a CIK with a primary known before d |
| `COMPARATOR_NO_EARLIER_PRIMARY_UNTIMED` | Any other non-3.02 row. Counted, never timed. |

**`ELIGIBLE_ASOF`.** Unchanged: a reading-robust REGULAR primary of a shared CIK with a strictly earlier decision. A REGULAR primary was accepted on its file date, so it is known on that date and decides the next day.

**Why the known date.** Rule 13(b) moves a filing date back, never the acceptance time (source contract, `documentation_reads[1]`). So the acceptance date bounds when a primary existed in EDGAR, and the latest candidate reading makes that bound hold under every reading.

**What this guarantees, with its conditions.** Every rule above uses only primaries known before the row's file date, plus a primary's own smallest CIK. Therefore adding or removing filings known on or after d cannot change any status of a row with file date d. Here a non-3.02 filing counts as known on its file date. Three conditions apply:

1. A later filing can still trigger a stage-wide gate (budget, schema, health or semantics), which stops the whole stage.
2. A REGULAR row, the only kind 008-O can trade, was accepted on its file date d. Every primary known before d was accepted on an earlier Eastern date, so before that row. An unresolved row can be accepted earlier than its file date (a LATE row accepted after 17:30 on d − 1). Such a row can be timed or given a role by a primary accepted later that same evening. It still stays unresolved and is never traded.
3. A known date is built from the current-vintage acceptance time in the body. It is not a dissemination time (§3b, and the ASSUMED lag in §1).

The fixtures test the guarantee directly: the reviewer's two worlds, and generated worlds cut at three known-date cutoffs each (§7).

### 3b. Coverage, and what stays current-vintage (unchanged from v1.2)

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

## 4. Status vector and denominators (unchanged from v1.2)

`accessions-008M.csv` keeps the v1.2 columns, including `sources_consistent` and `acceptance_parseable`. Cells are printable ASCII. Commas appear only as field separators, and semicolons only inside the list columns. The denominators count every status column per role.

## 5. Capture: the unchanged rules, and what v1.3 adds

**Unchanged from v1.2:**

- the 20 Phase-1 requests, canonical sha256 `93175148…f036ed`;
- the Phase-2 request set: the smallest CIK of each primary, ascending;
- the combined caps: 20 GETs, 5 MB, 120 s, 1.1 s validator spacing, no retries or redirects;
- the allowlisted origins and the receipt contract, with `method` required;
- the stop rules, the search-health contract and the `_shards` rule;
- the event label `PHRASE_MATCHED_ITEM_3_02_8K`, the frozen and unexecuted codebook, and the permanent DATA GATES;
- the capture rule: 1.2 s between request starts, a 20 s request deadline, and the next request only if (seconds since the phase's first send) + 20 ≤ the phase's cap. plan2 plans Phase 2 only if 1.2·(n−1) + 20 ≤ the residual seconds, and the capture tool refuses any other plan;
- the TLS-only preflight, which sends no HTTP request.

**User-Agent (P0).** The operator decided the User-Agent on 2026-11-21, for runs they attend. It is supplied only at run time, in `SEC_UA`, and the tools never write it: receipts record only `user_agent_declared: true`.

**What v1.3 adds** (capture tool `capture-008m-1.2`, runner `run_008m_v13.py`):

| Item | Rule |
|---|---|
| Hard deadline | Each request runs in a worker thread. At min(start + 20 s, first send + phase cap), the watchdog shuts the socket down and `fetch` returns a failure. That covers DNS, connect, TLS, proxy CONNECT, the status line, headers, chunk framing and the body. `fetch` returns at most 0.5 s after the deadline, the time the worker gets to exit. A DNS lookup cannot be cancelled, but the worker checks after connecting and sends nothing once the deadline has passed. A request that is cut off is a failure, so no accepted run exceeds its cap. |
| Completion | A feasible plan is sure to complete only when every response finishes within 1.2 s. Slower responses can stop it with `TIME_CAP_BEFORE_NEXT_REQUEST` after some GETs were spent. That fails closed: the stage gates and nothing is retried. |
| Privacy stop | A response whose headers or body contain the declared User-Agent or its e-mail address (case-insensitive) is not saved: the body file is empty, the headers are dropped, and the receipt records the privacy failure. All retrieval then stops. **Limit:** the words of the User-Agent are not searched one by one. A name alone appears in ordinary SEC text and would stop valid runs, so a reflection of the name without the e-mail address would be saved. |
| Error text | The User-Agent and each of its words are removed before the text is shortened, written or printed. |
| Capture record | Right after the metadata step, the runner writes `protocol-008M-v1.3/capture-record-008M.json`, opened with `x` so it is never overwritten. It holds the UTC time, the metadata status and `results_canonical_sha256`, and the sha256 of every file under the Phase-1 and Phase-2 run directories, `plan2-out-001` and `metadata-out-001`. The runner refuses to start if the record exists. |

## 6. Commands (the operator, attended; native Python)

```
PY=$HOME/Github/RSCH/quant-platform/.venv/bin/python
D=$HOME/sol-research-staging-20261115/data
M=$D/sol-treasury-raise-flow-20261115/protocol-008M-v1.3
cd "$M" && shasum -a 256 -c protocol-008M-v1.3.sha256
$PY -B -I $M/test_p008m.py         --protocol-dir $M --work <NEW_EMPTY_DIR> --out <NEW_DIR>/synthetic-tests-008M-v1.3-native.json
$PY -B -I $M/test_capture_008m.py  --capture-dir $M --protocol-dir $M --work <NEW_EMPTY_DIR> --out <NEW_DIR>/capture-tests-008M-v1.3-native.json
# only after the v1.3 review is recorded; SEC hosts must be reachable; the operator attends:
SEC_UA='<one line: name and e-mail>' $PY -B -I $M/run_008m_v13.py --data-root $D
```

**Runner steps.** The runner stops at the first gate or failure, never retries, and never reuses a run directory:

1. Phase-1 capture.
2. `p008m.py plan2` → `plan2-out-001`.
3. Phase-2 capture, only if the plan is `PHASE2_PLAN_READY`.
4. `p008m.py metadata` → `metadata-out-001`.
5. The capture record, written once. This also happens when step 4 ends in a DATA GATE, so failed runs keep their provenance too. Only a capture that refused to start, and so wrote nothing, leaves no record.

## 7. Fixtures (synthetic only; not evidence about real data or power)

### Validator tests

`test_p008m.py` runs **76 checks across 87 cases**. All 67 v1.2 checks are kept, with unchanged expectations. The 9 new checks:

- **R1, known-date ordering:**
  - The reviewer's world 1: X1 [X, Y] lies in X's older page, and PY [Y], filed (adjusted) the day before X1, was accepted a week after it. X1 stays `UNKNOWN_OUTSIDE_RECENT_COVERAGE`, with or without PY.
  - The reviewer's world 2: comparator C [B], with a later-accepted, backdated primary P [B]. C stays `UNRESOLVED_NOT_FETCHED` / `UNRESOLVED_AVAILABILITY` when the earlier co-registrant primary P0 [A, B] exists, and `COMPARATOR_NO_EARLIER_PRIMARY_UNTIMED` without it.
  - **Generated worlds:** 6 worlds of 10 filings over 3 CIKs. They include co-registrants, primaries with filing dates adjusted back by 2–9 business days, and rows outside the smallest CIK's recent response. Each world is cut at 3 known-date cutoffs. Dropping every filing known on or after the cutoff leaves every kept row filed before it identical in all 11 status fields. The draws come from sha256 of a counter, so the cases digest is the same on every interpreter.
- **R4:** `03.02`, `13.02` and Arabic-Indic digits gate in Phase 1.
- **R8:** acceptance years 9999 and 0001 gate (crash-tolerant checks).
- **Note E:** plan2 names the v1.3 receipt contract.

**Oracle.** As in v1.2, only the oracle's timezone conversion is independent (zoneinfo). Its rule logic copies the specification, so it checks the implementation, not the rule.

### Capture tests

`test_capture_008m.py` runs **19 checks**: the 16 v1.2 checks plus three new ones. All use a real local server on 127.0.0.1:

- **Echo:** a 200 response that reflects the User-Agent in a header, and a 403 page that reflects it in the body. Both stop with a privacy failure, and neither the User-Agent, nor the e-mail, nor the name is on disk (the reviewer's K4 and K5).
- **Drips:** dripped headers, and a dripped chunk-size line, against a 2 s deadline. `fetch` returns a failure in under 2.6 s (the reviewer's K1 and K2).
- **No late send:** a connect slowed to 2.5 s, standing in for a slow DNS lookup, against a 1 s deadline. `fetch` returns a failure in under 2 s, and the server never receives the request. A copy of the tool without the check after connecting fails this check and no other.

**Correction (Note B).** v1.2 said plan2 feasibility "agrees with what `capture()` completes". That holds only when every response finishes within 1.2 s. The virtual-clock check uses 0.05 s per response. The reviewer's K6 case, 1.5 s per response, stops after 10 of 12 GETs, as §5 now states.

### Mutation sensitivity

`mutate_p008m.py` runs the 21 v1.2 mutants and 3 new ones:

- the watch list by file date (R1);
- the v1.2 item-token pattern (R4);
- unbounded acceptance years (R8).

The anchor of `impossible_acceptance_crashes` was updated for the new `except` clause. All 24 mutants are caught, and the unmutated code passes every check:

- 23 fail at least one check.
- The cutoff-at-22:00 mutant fails no check. It is caught only because p008m's own decision invariant raises an `AssertionError`, which stops the harness; this is reported as `TEST_HARNESS_ERROR`.

The generated-world check, by itself, catches the four look-ahead mutants: the watch list by file date, timing from any fetched CIK, roles from the whole window, and as-of from any primary. Their failed checks are listed in `mutation-sensitivity-008M-v1.3-001.json`.

### Runtimes

Recorded in `protocol-008M-v1.3.frozen.json`: container CPython 3.13.18, 3.12.3 and 3.11.18. The cases' canonical sha256 must be equal across all three. Only the 3.13 results files are stored; the frozen record lists the other digests.

The Mac Linux-VM replay is stored separately in `handoff-008M-v1.3-001/`. None of these is the native macOS 3.13.5 runtime.

## 8. What v1.3 still cannot show

- dissemination or indexing times, or the true acceptance-time semantics;
- verified closings, cash proceeds, SOL allocation, venue, size, impact or a speed race;
- an as-of sample (§3b);
- any return.

Its best outcome, `METADATA_ACCEPTED_ASSUMED_LAG_SCREEN_ONLY`, admits only a current-vintage association screen, under an ASSUMED lag and with full denominators. That screen is `protocol-008O` v1.1, separately frozen. Any later confirmation window must be separately frozen, genuinely unused and backed by decision-time evidence. SOL stays the traded asset.
