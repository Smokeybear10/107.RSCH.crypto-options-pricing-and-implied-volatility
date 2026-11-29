# Protocol 008-M v1.4: metadata-only repair, body agreement and capture hardening (pre-outcome)

**Status.** Frozen for independent review. Metadata only:

- The author made **zero** target filing or search GETs, and read no new documentation for v1.4 (`source-contract-008M-v1.4.json`).
- No price was read, and no feature, threshold, coefficient, return or PnL was computed.
- Protocol 008 and 008-M v1.0 to v1.3 are preserved unchanged. v1.4 lives in its own folder, `protocol-008M-v1.4/`, which also holds its capture tool, its runner and, after the attended run, its run directories, outputs and capture record.

**Why v1.4.** The independent review of v1.3 and 008-O v1.1 (`autopilot/reviews/review-008M-v1.3-008O-v1.1-2026-11-21.md`) returned PASS WITH NOTES:

- **What held:** every frozen result reproduced on three interpreters and in the Mac Linux-VM replays. R1 was repaired for the mechanism it named: 160 random worlds, 4,479 row comparisons, 0 violations, while the same search finds 34 violations against the v1.2 rule. R2, R4, R7 and R8 were fixed, and R5 and R6 for the reported cases. 008-O's counts and forecasts were recounted and replayed exactly.
- **What did not:** the §3a guarantee was false in one place (F1). The privacy stop missed some reflections (F2). The fixtures did not pin the never-known branch (F3) or parts of 008-O (F4). The runner wrote no record after a Phase-2 refusal (F5), and it neither checked the frozen list nor recorded which tools ran (F6). There were two capture-tool nits (F7) and three wording points (F8).

v1.4 changes only the items below. F4 concerns 008-O and is answered by 008-O v1.2, which is frozen separately. Everything else is v1.3.

| Finding | v1.4 response |
|---|---|
| **F1 (fails open only in a rare configuration).** A primary is known only if its own smallest-CIK body holds it. Whether that recent response still holds it depends on how many filings its CIK made later. So later filings could change other rows. Usually a comparator lost its role (fails closed). But a lost source could also hide a co-registrant source conflict (the reviewer's S2, S3), or leave a co-registrant primary that only one body holds (S4), and 008-O could then trade a row. | **Body agreement (§3c).** The stage gates with `DATA_GATE_SUBMISSIONS_DISAGREE` when the fetched bodies of an accession's CIKs hold different rows for it, or when one holds it and another lacks it inside its own coverage. The gate is stage-wide, so it selects no rows. What remains of the dependence fails closed and is stated as condition 4 of §3a, in §3b and in 008-O v1.2's `QUALIFICATION`. Fixtures: the reviewer's S1 to S4, each in both worlds. Mutants: the gate disabled, and the gate comparing rows but ignoring a body that lacks one. |
| **F2 (privacy).** A bracketed address in the User-Agent, a change of case in error text, and an echo cut by the byte cap left the address or the name on disk. | The User-Agent must be one line holding at least one name word and exactly one bare e-mail address. The privacy needles are the whole User-Agent and that address, matched case-insensitively in the headers, the body and the raw error text. Error text is scrubbed case-insensitively and only then shortened. The body of a failed response is never saved, and receipts add `received_bytes` (§5). |
| **F3 (verification gap).** A mutant that makes a primary missing from its own body known on its file date passed every check. | The reviewer's never-known worlds are fixtures (P missing from its own body, and P without an acceptance time there). The mutant `known_date_falls_back_to_file_date` is in `mutate_p008m.py`, and it is caught. |
| **F5 (fails closed, operational).** A Phase-2 refusal after Phase 1 had spent its GETs left no capture record. | The runner writes the record on every exit once Phase 1 has started: after a Phase-2 refusal, a gate, a failed step or a runner error. Phase 1's TLS preflight now also checks `data.sec.gov`, so a blocked Phase-2 host stops the run before any GET. **Recovery rule:** a stage that gated, failed or refused after Phase 1 started is final for v1.4. Nothing is re-pulled, and no run directory is reused or deleted. A new pull needs a new frozen version, with its own run directories, and a new review. |
| **F6 (provenance).** The record was not anchored outside the operator's folder, and no output recorded which capture tool ran. | Before Phase 1, the runner checks every file in `protocol-008M-v1.4.sha256`. It refuses on any mismatch, or if the list does not pin `p008m.py`, `capture_008m.py`, `run_008m_v14.py`, the inputs and the plan. The record holds the sha256 of the list and of the three tools. The runner prints the record's sha256, the operator sends it in the chat, and root writes it to `autopilot/runs.ndjson`. 008-O v1.2 compares the record's hashes with this frozen list. |
| **F7 (nits; both failed closed).** The no-late-send check read only the watchdog's flag. A Content-Length of `²` crashed the capture after the GET was sent. | After connecting, a request is sent only if the clock says its deadline has not passed, whatever the watchdog has done. A Content-Length that is not ASCII digits gives the failure `malformed Content-Length`. A worker that raises, or ends without a result, gives a failure, never a crash. |
| **F8 (wording).** | The body `cik` must be an integer or an ASCII digit string equal to the requested CIK. Underscored and Arabic-Indic forms give `DATA_GATE_SUBMISSIONS_SCHEMA`. §5 states when `fetch` returns the worker's own result after the deadline. The 008-O wording is corrected in 008-O v1.2. |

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

## 3. Known-date ordering, coverage and body agreement

### 3a. Which bodies may time a row (the v1.3 rule, with a fourth condition)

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

**What this guarantees, with its conditions.** Every rule above uses only primaries known before the row's file date, plus a primary's own smallest CIK. Therefore adding or removing filings known on or after d cannot change any status of a row with file date d, except as the four conditions below say. Here a non-3.02 filing counts as known on its file date.

1. A later filing can still trigger a stage-wide gate (budget, schema, health, semantics or body agreement), which stops the whole stage.
2. A REGULAR row, the only kind 008-O can trade, was accepted on its file date d. Every primary known before d was accepted on an earlier Eastern date, so before that row. An unresolved row can be accepted earlier than its file date (a LATE row accepted after 17:30 on d − 1). Such a row can be timed or given a role by a primary accepted later that same evening. It still stays unresolved and is never traded.
3. A known date is built from the current-vintage acceptance time in the body. It is not a dissemination time (§3b, and the ASSUMED lag in §1).
4. **Known status depends on coverage (F1).** A primary is known only if its own smallest-CIK body holds it. One recent response holds at least a year or 1,000 filings (§3b), so enough later filings by that CIK, of any form, move an early primary into an older page. That primary is then never known: its CIK leaves the watch list and it gives no role, so rows filed after it can change status although none of them is that primary. With the body-agreement gate (§3c), such a change can only fail closed. A row loses a timing source or its same-issuer role, so it becomes unresolved, outside coverage or untimed. A disagreement between bodies that the lost source would have exposed gates the whole stage instead (the reviewer's S2 and S3). Separately, the primary itself is then outside its own coverage, so it is not REGULAR and blocks no comparator days in 008-O. That is the §3b selection of the primary's own row.

The fixtures test the guarantee directly: the reviewer's two R1 worlds, generated worlds cut at three known-date cutoffs each, the never-known worlds, and S1 to S4 (§7).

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
- The same coverage decides whether a primary is known, and so how other rows of its CIK are timed (§3a, condition 4).

Any outcome stage must carry this qualification.

### 3c. Body agreement (new in v1.4; F1)

For every accession with at least two fetched bodies among its CIKs, where at least one of those bodies holds it, and whose row is not already `UNRESOLVED_SOURCE_CONFLICT`:

- if the bodies that hold it hold different rows (filing date, acceptance time, form, items or primary document), or
- if one body holds it and another fetched body lacks it inside that body's own coverage (§3b),

the stage gates with `DATA_GATE_SUBMISSIONS_DISAGREE` and lists up to 50 such accessions. No row is selected or reclassified by this check.

- **Why stage-wide.** Whether a body may time a row depends on later filings (§3a, condition 4), so a per-row rule would bring that dependence back. Comparing every fetched body, whether or not it may time the row, does not depend on known status.
- **Why the exemption.** A row that is already `UNRESOLVED_SOURCE_CONFLICT` is unresolved whatever the coverage. Its handling is the reviewed v1.2 rule.
- **Assumption, not verified on real data here.** EDGAR lists a co-registrant filing in every filer's submissions response, with the same five fields. If that is false, the stage gates (fails closed), and a new version is needed. On the reviewer's worlds: S2 and S3 gate in world B, where v1.3 would have traded a row, and are accepted in world A, where the conflict is visible. S4 gates in both worlds.

## 4. Status vector and denominators (unchanged from v1.2)

`accessions-008M.csv` keeps the v1.2 columns, including `sources_consistent` and `acceptance_parseable`. Cells are printable ASCII. Commas appear only as field separators, and semicolons only inside the list columns. The denominators count every status column per role. v1.4 adds one stage status, `DATA_GATE_SUBMISSIONS_DISAGREE`, and no column.

## 5. Capture: the unchanged rules, and what v1.4 adds

**Unchanged from v1.3:**

- the 20 Phase-1 requests, canonical sha256 `93175148…f036ed`;
- the Phase-2 request set: the smallest CIK of each primary, ascending;
- the combined caps: 20 GETs, 5 MB, 120 s, 1.1 s validator spacing, no retries or redirects;
- the allowlisted origins and the receipt contract, with `method` required (v1.4 adds `received_bytes`; see below);
- the stop rules, the search-health contract and the `_shards` rule;
- the event label `PHRASE_MATCHED_ITEM_3_02_8K`, the frozen and unexecuted codebook, and the permanent DATA GATES;
- the capture rule: 1.2 s between request starts, a 20 s request deadline, and the next request only if (seconds since the phase's first send) + 20 ≤ the phase's cap. plan2 plans Phase 2 only if 1.2·(n−1) + 20 ≤ the residual seconds, and the capture tool refuses any other plan;
- the watchdog: at min(start + 20 s, first send + phase cap) the socket is shut down and `fetch` returns a failure, at most 0.5 s later. That covers DNS, connect, TLS, proxy CONNECT, the status line, headers, chunk framing and the body;
- completion: a feasible plan is sure to complete only when every response finishes within 1.2 s. Slower responses can stop it with `TIME_CAP_BEFORE_NEXT_REQUEST` after some GETs were spent. That fails closed;
- the TLS-only preflight, which sends no HTTP request.

**User-Agent (P0).** The operator decided the User-Agent on 2026-11-21, for runs they attend. It is supplied only at run time, in `SEC_UA`, and the tools never write it: receipts record only `user_agent_declared: true`.

**What v1.4 adds** (capture tool `capture-008m-1.3`, runner `run_008m_v14.py`):

| Item | Rule |
|---|---|
| User-Agent shape | One line of printable ASCII with exactly one e-mail address, as a bare word (no `<>`, `()`, quotes or trailing punctuation), and at least one other word. Anything else exits 2 before anything is sent or written. |
| Privacy stop | The needles are the whole User-Agent and its address, matched case-insensitively in every header, the body and the raw error text. On a match, neither body nor headers are saved, the receipt records a privacy failure, and all retrieval stops. **Limit:** the name words are not needles, because a name appears in ordinary SEC text and would stop valid runs. A successful response that reflects only the name would be saved. |
| Error text | `fetch` returns the raw error text. `capture()` checks it for an echo, then removes the User-Agent, its address and each of its words, case-insensitively, and only then shortens it to 300 characters. |
| Failed bodies | Never saved: the body file is empty, `bytes` and `saved_bytes` are 0, `raw_response_sha256` is the sha256 of nothing, and `received_bytes` records what arrived. An echo cut by the byte cap is therefore never saved either. p008m.py never reads a failed body, because any failed receipt gates its phase. |
| No late send | After connecting, a request is sent only if its deadline has not passed by the clock. If the worker finishes between the deadline and the watchdog's wake-up (normally under a millisecond), `fetch` returns the worker's own result. That request passed the clock check before its deadline. If it ended after the phase cap, the capture stops with `TIME_CAP`, which the validator gates; otherwise the phase stayed within its cap. |
| Robustness | A Content-Length that is not ASCII digits is the failure `malformed Content-Length`. A worker that raises or ends without a result gives a failure, never a crash. |
| Preflight | Phase 1 checks `efts.sec.gov` and `data.sec.gov`, Phase 2 checks `data.sec.gov`. A failure exits 3 before anything is sent or written. |
| Frozen-list check | Before Phase 1 the runner checks every file in `protocol-008M-v1.4.sha256`. It refuses, running and writing nothing, on any mismatch, a malformed line, or a list that does not pin the three tools, the inputs and the plan. |
| Capture record | `protocol-008M-v1.4/capture-record-008M.json`, opened with `x` so it is never overwritten. It is written after the last step that ran, on every exit once Phase 1 has started. It holds: the UTC time; the step the run stopped at; the sha256 of the frozen list and of `p008m.py`, `capture_008m.py` and the runner; the sha256 of every file under the Phase-1 and Phase-2 run directories, `plan2-out-001` and `metadata-out-001` that exist; and the metadata status and `results_canonical_sha256`, if the metadata step ran. The runner refuses to start if the record, a run directory or an output directory exists. A run that refused before Phase 1 wrote anything leaves no record. |
| Exit codes | 0 only when the metadata stage is accepted; 1 for a gate, a failed step or a runner error; 2 or 3 when a capture refused to start (3: the TLS preflight failed); 2 when the runner refused to start. |

**What the provenance checks can and cannot show.** They detect a changed or swapped file before the run, and a record edited after it was pinned. They cannot detect a deliberately modified runner that reports the frozen hashes. The operator runs the frozen files, and root pins the record's sha256 at capture time.

## 6. Commands (the operator, attended; native Python)

```
PY=$HOME/Github/RSCH/quant-platform/.venv/bin/python
D=$HOME/sol-research-staging-20261115/data
M=$D/sol-treasury-raise-flow-20261115/protocol-008M-v1.4
cd "$M" && shasum -a 256 -c protocol-008M-v1.4.sha256
$PY -B -I $M/test_p008m.py         --protocol-dir $M --work <NEW_EMPTY_DIR> --out <NEW_DIR>/synthetic-tests-008M-v1.4-native.json
$PY -B -I $M/test_capture_008m.py  --capture-dir $M --protocol-dir $M --work <NEW_EMPTY_DIR> --out <NEW_DIR>/capture-tests-008M-v1.4-native.json
# only after the v1.4 review is recorded; efts.sec.gov and data.sec.gov must both be reachable; the operator attends:
SEC_UA='<one line: requester name, then a bare e-mail address>' $PY -B -I $M/run_008m_v14.py --data-root $D
# then send the printed capture_record_sha256 in the chat
```

**Runner steps.** The runner stops at the first gate, refusal or failure, never retries, and never reuses a run directory:

1. The frozen-list check.
2. Phase-1 capture.
3. `p008m.py plan2` → `plan2-out-001`.
4. Phase-2 capture, only if the plan is `PHASE2_PLAN_READY`.
5. `p008m.py metadata` → `metadata-out-001`.
6. The capture record, written once, on every exit after step 2 has started (F5).

## 7. Fixtures (synthetic only; not evidence about real data or power)

### Validator tests

`test_p008m.py` runs **82 checks across 100 cases**. All 76 v1.3 checks are kept, with unchanged expectations. The 6 new checks:

- **F1, body agreement:** the reviewer's S1 to S4, each in world A (P in c's recent response) and world B (c's recent response starts after P, as after many later filings by c):
  - S1: the stage is accepted in both worlds. Comparator Cc is `ELIGIBLE_ASOF` in A, and untimed in B (fails closed).
  - S2 and S3: accepted in A, where the conflict is visible (`UNRESOLVED_SOURCE_CONFLICT`); `DATA_GATE_SUBMISSIONS_DISAGREE` in B.
  - S4: `DATA_GATE_SUBMISSIONS_DISAGREE` in both worlds.
- **F3:** comparator C [B] with the earlier co-registrant primary P0 [A, B] keeps the same statuses with no later primary, with a later primary P [B] that has no acceptance time in its own body, and with one that its own body does not hold.
- **F8:** a body `cik` written with underscores, or with Arabic-Indic digits, gates the metadata stage with `DATA_GATE_SUBMISSIONS_SCHEMA`.

**Oracle.** As in v1.2, only the oracle's timezone conversion is independent (zoneinfo). Its rule logic copies the specification, so it checks the implementation, not the rule.

### Capture and runner tests

`test_capture_008m.py` runs **38 checks**. The 19 v1.3 checks are kept. Two are extended: the invalid User-Agents include the new shapes below, and `user_agent_never_written` also covers an upper-cased echo in error text. The 19 new checks:

- **F2, User-Agent shape:** bracketed, parenthesised and quoted addresses, a trailing period, two addresses, an address with no name, no top-level domain, and a double `@` all exit 2 with nothing sent or written. Three valid shapes are accepted.
- **F2, unit checks:** `scrub` is case-insensitive; `echoes` matches the bare address in any case, in headers, body and error text, and not a name alone; error text is scrubbed before it is shortened.
- **F2, real local server on 127.0.0.1:** an invalid status line echoing the User-Agent in upper case; a 200 response whose only echo is the address, upper-cased, in a header; an echo straddling the byte cap; a plain 403 page. Each leaves nothing of the User-Agent on disk, searched case-insensitively for the User-Agent, the address, the name and the address prefix. The first two are privacy stops, and the last two save an empty body.
- **F7:** a Content-Length of `\xb2` gives `malformed Content-Length` with a receipt and `STOPPED.json`. With no watchdog flag at all, a connect that finishes 150 ms after its deadline sends nothing. A worker that raises, or ends without a result, gives a failure through `fetch` and through `capture()`.
- **F5:** the Phase-1 preflight checks both hosts, and a blocked `data.sec.gov` exits 3 before any GET.
- **F5, F6, the runner,** on temporary data roots that hold copies of the tools, the fixture inputs, the plan and a fixture sha256 list. The capture steps run in-process against the fake SEC, and the validator steps run `p008m.py` for real:
  - the full path writes one complete record, which lists exactly the files that exist, with the right hashes of the list and the tools;
  - a second call refuses before any step, and `write_record` refuses to overwrite;
  - a Phase-2 preflight failure after Phase 1 writes the record and exits 3;
  - a Phase-1 failure that wrote a run directory gives a gated stage, a record and exit 1;
  - a crash in a step after Phase 1 still writes the record;
  - an existing run or output directory refuses before any step;
  - a Phase-1 refusal that wrote nothing (a bracketed User-Agent, or a failed preflight) leaves no record;
  - a changed tool, a changed inputs file, a list that does not pin the runner or the plan, a malformed line and a missing list each refuse before any step.

### Mutation sensitivity

`mutate_p008m.py` runs the 24 v1.3 mutants and 4 new ones: the reviewer's `known_date_falls_back_to_file_date` (F3), `body_agreement_gate_disabled`, `body_agreement_rows_only` (F1) and `body_cik_int_parse` (F8). All 28 are caught, and the unmutated code passes every check. As in v1.3, the cutoff-at-22:00 mutant is caught only by p008m's own decision invariant, reported as `TEST_HARNESS_ERROR`.

`mutate_capture_008m.py` (new) runs 33 mutants of the capture tool and the runner against `test_capture_008m.py`: each v1.4 repair reverted or weakened one at a time, plus the older spacing, retry, stop-rule and time-cap rules. Each mutant names the checks written to catch it. The results file reports, for each mutant, whether one of those failed. All 33 are caught, each by one of its own checks, and the unmutated tools pass every check.

### Runtimes

Recorded in `protocol-008M-v1.4.frozen.json`: container CPython 3.13.18, 3.12.3 and 3.11.18. The validator cases' canonical sha256 must be equal across all three. Only the 3.13 results files are stored; the frozen record lists the other digests.

The Mac Linux-VM replay is stored separately in `handoff-008M-v1.4-001/`. None of these is the native macOS 3.13.5 runtime.

## 8. What v1.4 still cannot show

- dissemination or indexing times, or the true acceptance-time semantics;
- verified closings, cash proceeds, SOL allocation, venue, size, impact or a speed race;
- an as-of sample (§3b), or rows whose timing does not depend on later filings (§3a, condition 4);
- whether real co-registrant bodies agree (§3c);
- any return.

Its best outcome, `METADATA_ACCEPTED_ASSUMED_LAG_SCREEN_ONLY`, admits only a current-vintage association screen, under an ASSUMED lag and with full denominators. That screen is `protocol-008O` v1.2, separately frozen. Any later confirmation window must be separately frozen, genuinely unused and backed by decision-time evidence. SOL stays the traded asset.
