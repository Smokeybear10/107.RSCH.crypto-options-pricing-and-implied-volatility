# Independent review: protocol 008-M v1.1 (metadata-only stage)

**Scope.** I did not write any of the code under review.

- Inputs under `/home/claude/review008m/inputs/` were only read, never changed. All checksums still pass afterwards, and no new files or bytecode appeared.
- Every run was in `/tmp/claude-0/review-scratch/`.
- No request went to SEC, EDGAR or any data endpoint. The capture-tool tests talked only to a local server on 127.0.0.1, in a process with no proxy settings.
- Runtime: CPython 3.13.18, Linux x86_64, glibc 2.39. This is the same family as the author's runs, not root's native macOS 3.13.5.

## Verdict: REPAIR REQUIRED (narrow)

**What holds:**

- The reading-robust timing rule is correct. An independent oracle found zero disagreements over 693,090 points.
- Every frozen fixture result, mutant result and capture result reproduces exactly.

**What does not:**

- Root's finding 4 asked that comparator eligibility use prior metadata only. That is not true by construction: a later primary can change the status of earlier rows (F1, confirmed by running).
- F2–F6 are small gaps in schema checks, robustness and privacy. Some fail open; the rest crash without a gate, mislabel coverage or leak contact details.

**What a v1.2 needs:** no change to the timing rule; the repairs listed under F1–F6; and fixtures for F1–F4.

## Findings, most severe first

### F1 (major): later primaries change earlier rows' timing status and comparator eligibility (look-ahead)

**Where:**

- `p008m.py:513-514`: the fetch set is the smallest CIK of every primary in the whole window.
- `p008m.py:773-798`: a row is timed from any fetched body of any of its CIKs.
- `p008m.py:825-834`: eligibility.

**What is wrong.** Whether a row can be timed depends on which CIKs were fetched. That depends on primaries filed *after* the row. The eligibility test itself (a strictly earlier REGULAR primary) uses prior data only. But one of its inputs, the row's own REGULAR status, does not.

**Scenarios** (both confirmed by `adv/scripts/adv_worlds.py`):

| Case | Without the later primary | With the later primary |
|---|---|---|
| **A1.** Baseline plus one later primary filed by G2 alone (2026-05-05). The comparator G2a (2025-11-10) shares G2 with the earlier primary G1a, which is filed by [G1, G2], so its smallest CIK is G1. | G2a: `UNRESOLVED_NOT_FETCHED` / `UNRESOLVED_AVAILABILITY` | G2a: `REGULAR_WINDOW_READING_ROBUST_ASSUMED_LAG` / `ELIGIBLE_ASOF`, decision 2025-11-11. `ELIGIBLE_ASOF` count goes from 3 to 4. |
| **A2.** Primary X1 (2025-04-01), filed by [X, Y], is outside X's recent-submissions coverage. | X1: `UNKNOWN_OUTSIDE_RECENT_COVERAGE`. Stage status `METADATA_ACCEPTED_NO_RESOLVED_PRIMARY`. | Later primary Y1 (2026-03-03). X1: `REGULAR…`, decision 2025-04-02. Stage status `METADATA_ACCEPTED_ASSUMED_LAG_SCREEN_ONLY`. |

**Why it matters:**

- Whether an event or comparator enters the sample is conditioned on a later raise by a co-registrant. That later raise can itself be caused by the SOL price path after the event.
- It contradicts v1.0 `protocol-008M.md:285`, which v1.1 carries over at `protocol-008M-v1.1.md:136`: "An issuer's later primaries never make an earlier comparator eligible … Eligibility at time t uses information up to t."
- It contradicts root's finding 4.
- It is triggered only by multi-CIK accessions, which are probably rare in this universe. But the guarantee is stated without conditions, and no test covers it: the G1a/G2a fixture only reaches the not-fetched branch.

**Repair.** Either option, plus A1 and A2 as fixtures and a mutant:

- Time a row only from the bodies of CIKs that are the smallest CIK of a primary whose EFTS `file_date` is strictly earlier. A primary may always use its own smallest CIK.
- Or flag rows timed through a later primary's body, and exclude them.

### F2 (minor, fails open): an unrecognised EFTS `items` format gives an *accepted* empty result

**Where:** `p008m.py:46, 490, 503`. `build_accessions` never checks the item format.

**What is wrong:**

- Any token that does not normalise to `3.02` silently turns a primary into a comparator.
- This project has never observed the modern EFTS `items` format. The source contract says the schema was seen once, on 2001 filings. Yet the contract also says "any deviation gates".

**Scenario** (confirmed by `adv/scripts/adv_items.py`): items delivered comma-joined, for example `["1.01,3.02,9.01"]`.

- The 27 primaries become 0.
- plan2 reports `NO_PHASE2_NEEDED_EMPTY_PRIMARY_SET`.
- metadata reports `METADATA_ACCEPTED_EMPTY_PRIMARY_SET`, with `problems: {}`.

**Repair.** Gate with `DATA_GATE_ENUMERATION_SCHEMA` when any in-window 8-K item token fails `^\d{1,2}\.\d{2}$`. Also gate when `items` is empty.

### F3 (minor): a submissions body without `filings.files` is read as complete coverage

**Where:** `p008m.py:656` (`fil.get('files', [])`) and `p008m.py:940` (`complete_per_api`). The code is unchanged from v1.0.

**What is wrong.** A missing key is treated as "no older pages". The source contract says "Any absence or malformation gates (DATA_GATE_SUBMISSIONS_SCHEMA)".

**Scenario** (confirmed by A3): issuer E's body is served without `files`.

- The stage is still accepted.
- E2 becomes `UNRESOLVED_NOT_FOUND_WITHIN_COVERAGE` instead of `UNKNOWN_OUTSIDE_RECENT_COVERAGE`.
- The output reports `coverage_by_cik[E].complete_per_api = true`.

No row is upgraded to REGULAR, but the coverage statement root asked for is false.

**Repair.** Require the key, and require it to be a list.

### F4 (minor): impossible acceptance digits crash the validator instead of gating

**Where:** `p008m.py:599-605` builds the datetime outside any `try`. The caller is at `p008m.py:651`.

**Scenario** (confirmed by A4):

- `2025-02-30T12:00:00.000Z` and `2025-03-03T24:00:00.000Z` both match `ACC_RE`.
- Building the datetime raises `ValueError`.
- `metadata` exits with code 1, and no `metadata-008M.json` is written.

This fails closed, but there is no precise `DATA_GATE_SUBMISSIONS_SCHEMA` status.

**Repair.** Catch `ValueError` in `parse_acceptance` and return `None`.

### F5 (minor, privacy): the User-Agent is written to disk when it contains a bare CR or LF

**Where** (all in `capture_008m.py`):

- `:195-196`: the check uses `re.search` and has no control-character check.
- `:85-86`: the exception text is kept.
- `:153-164, 172-173`: that text goes into the receipt and into the `STOPPED.json` reason.
- `:229`: it is also printed.

**Scenario** (confirmed by `adv/scripts/adv_capture.py` test C4, on localhost):

1. `SEC_UA='Reviewer Test\nreviewer@example.invalid'` passes `main`'s check. A real case: `SEC_UA="$(cat ua.txt)"` from a two-line file.
2. `http.client` raises `ValueError: Invalid header value b'…'`, and the message holds the full name and e-mail.
3. That message is written to `receipts.ndjson` and `STOPPED.json`. No request was sent.

**Why it matters:**

- It breaks the plan's `privacy` rule and the capture tool's docstring ("never written to disk").
- The shipped test cannot catch it, because it replaces `fetch` (`test_capture_008m.py:74`).

**Repair.** Validate the User-Agent with a fullmatch of printable ASCII, with no CR, LF or other control characters. Remove the User-Agent from any error text before writing it.

### F6 (minor): the capture tool's time limits disagree with plan2 and are not enforced during a read

**Where:**

- `capture_008m.py:135`: a 30 s reserve, checked only before the second and later requests.
- `capture_008m.py:166`: the time cap is checked only after a response.
- `p008m.py:532`: plan2 checks start spacing only.

**Scenarios** (both confirmed):

- **C5.** Residual 25 s and 3 CIKs.
  - plan2's `budget_problem` returns `None`, so the plan is ready.
  - The capture then stops with `TIME_CAP_BEFORE_NEXT_REQUEST` after 1 GET.
  - The result is `DATA_GATE_PHASE2_CAPTURE` with GETs already spent, instead of a precise `DATA_GATE_COMBINED_BUDGET` up front.
  - Root cause: plan2 needs only 1.1·(n−1) s, but the capture needs at least 1.2·(n−1) + 30 s. With 2 or more CIKs, this bites once Phase 1 has used more than about 88.8 s.
- **C3.** Limit 2 s; one slowly dripping response took 4.2 s.
  - The cap is checked only after the response arrives, so a slow read can far exceed 120 s. The validator then gates.
  - The docstring's "combined 120 s cap" overstates what the code enforces.

**Repair.** Use one shared feasibility rule in both tools, and put a deadline inside `fetch` based on the remaining budget.

### Notes

**N1. Selection on later information is inherent; carry it into any outcome stage.** It is documented as current-vintage, and the denominators expose it. But the REGULAR subset is not an as-of sample:

- `ROLE_CS` is assigned using primaries from the whole window (`p008m.py:774-778`). For example, baseline row A1 is a same-issuer candidate before A's first primary.
- Whether a row is UNKNOWN for coverage depends on how many filings the issuer made *later*.
- REGULAR uses today's filing dates.

**N2. The CSV is not quoted** (`p008m.py:492, 963-967`). Confirmed by A5: a newline in an EFTS `file_type` gave 59 physical lines for 56 rows plus the header, including two lines starting `INJECTED ROW`. Use the `csv` module with quoting.

**N3. Lax checks:**

- Confirmed by C6: `_shards` with `successful > total` and `skipped < 0` is accepted (`p008m.py:398-408`).
- A receipt may omit `method` (`p008m.py:258`).
- Confirmed by C2: the capture records `eof: true, error: null` when Content-Length is not met (`capture_008m.py:76-77`; 74 of 5,000 bytes received). Only JSON parsing would catch a truncated body.
- `parseable_consistent` merges two statuses that root asked to keep separate. They can be told apart only through `availability`.

**N4. Claims that are unsupported or stale:**

- `md:170` says the cutoff-at-22:00 mutant "also trips p008m's own decision invariant". That mutant fails *no* fixture check. It is caught only because its `AssertionError` crashes the harness (`TEST_HARNESS_ERROR`).
- `md:161` calls it an "independent zoneinfo oracle". Only the timezone conversion is independent; the rule logic and the holiday list are copies (`test_p008m.py:43-46, 527-562`). My own oracle confirms the rule anyway.
- The plan's `not_requested_in_008M` still names `UNRESOLVED_NOT_IN_RECENT`.
- `md:73` and `md:79` say "inside EDGAR hours", but the diagnostic counts weekdays, not business days (`p008m.py:742`).
- md §0 cites a handoff dry run (`handoff-008M-001/`) and a Mac-VM replay on 3.10.12. Neither is in the inputs, so neither can be verified here.
- The frozen record lists three runtimes, but the results file holds only one. I reproduced all three (below).

**N5. Provenance:**

- Outputs do not record p008m's own sha256 (`finish`, `p008m.py:978-999`).
- The v1.1 frozen record does not pin the capture tool or the runner.
- The capture preflight opens a TLS connection to the SEC host. It sends no HTTP request, but the plan does not declare it.
- The capture tests replace both `fetch` and `preflight`, so the author never tested the real redirect, byte-cap and User-Agent paths. I tested them: redirects and caps are fine; F5 and C2 are the gaps.

## What I verified passes

**Checksums.** Rechecked after all runs, with no change.

| Command | Result |
|---|---|
| `sha256sum -c protocol-008M-v1.1.sha256` | 10/10 OK |
| `sha256sum -c capture-008M-v1.1.sha256` | 4/4 OK |
| `sha256sum -c protocol-008M.sha256` (v1.0) | 10/10 OK |

The evidence pins I could check locally all match the inputs manifest: both root reviews, the native audit and the v1.0 checksum list. The v1.0 plan's sha256, `30148083…`, matches the v1.1 plan's `supersedes` note.

**Fixture runs.** `S=/tmp/claude-0/review-scratch`, with `V` and `C` set to the v1.1 and capture directories:

| Command | Result |
|---|---|
| `python3 -B -I $V/test_p008m.py --protocol-dir $V --work $S/fixtures-work --out $S/results/synthetic-tests-008M-v1.1-review.json` | `all_pass`: 53/53 checks, 35 cases. Cases canonical sha256 `a4b51630…d5d214`, equal to both the frozen record and the frozen results. The checks and the code, plan, inputs and calendar sha256 values are identical. |
| The same suite on 3.11.18 and 3.12.3 | Identical cases sha256. |
| `python3 -B -I $V/mutate_p008m.py --protocol-dir $V --work $S/mutate-work --out $S/results/mutation-sensitivity-008M-v1.1-review.json` | `every_mutant_caught: true`. Unmutated code: 0 failures. 11 of 11 mutants caught; the failed-check sets equal the frozen ones (2, 2, 4, 1, 6, 10, 3, 1, 1, 10, 2). |
| `python3 -B -I $C/test_capture_008m.py --capture-dir $C --protocol-dir $V --work $S/capture-work --out $S/results/capture-tests-008M-v1.1-review.json` | 10/10, identical to frozen. |
| v1.0 replay | 47/47 checks; 34 cases identical to frozen. |

**Calendar check:**

- 455 business days and 1,820 edge checks, with 0 problems.
- Minimum margin 5,400 s, at digits 2025-01-02T17:30:00.
- DST boundaries for 2024–2026 are correct.

**Independent timing oracle** (`adv/scripts/oracle_bruteforce.py`). I wrote it from the md, with holidays derived by rule and timezone conversion by zoneinfo.

- Grid: every day from 2024-12-20 to 2026-11-10, a 5-minute grid plus edge seconds and fractional seconds. Filing date ∈ {date, next business day, date − 1, date + 1}.
- Result: 693,090 points, including 37,880 robust-REGULAR points, with **0** disagreements in class, per-reading string or decision.
- The rule-derived holiday list equals `NON_BUSINESS`.
- This covers:
  - the 17:30 cutoff under ET-with-DST, fixed EST and true UTC;
  - filing-date consistency;
  - the next business day;
  - EDGAR hours up to 22:00:59;
  - closures;
  - DST edges;
  - decision = the next 00:00 UTC at or after the latest candidate + 90 min.
- Entry = decision + 1 h; the fixture `decision_mapping_edges` checks it.
- The rule stays valid for any true offset in [UTC−5, UTC]. UTC and UTC−5 bound the candidate set, and on business days the wall clock is monotonic with no DST change. An unlisted closure cannot create a false REGULAR row.

**Real capture `fetch` on localhost** (`adv/scripts/adv_capture.py`, `adv/scripts/adv_overcap.py`):

- A 301 is not followed. Only `/redirect` was requested, and it was recorded as `HTTP 301`.
- The byte cap is enforced for both Content-Length and chunked bodies: 1,000 bytes saved, `eof: false`, `body over cap`.
- No code path retries.

**Code reading:**

- No row is ever upgraded to verified availability, a closing, cash proceeds or verified financing.
- `public_availability` is either `ASSUMED_LAG_UNVERIFIED` (REGULAR rows only) or `UNKNOWN`.
- Decisions are set only on REGULAR rows.
- The diagnostic is never read by `resolve()`.
- Older pages are never fetched, and the UNKNOWN boundary includes the boundary date.
- Phase-2 receipts must equal the re-derived plan.
- Combined reads, bytes, seconds and the spacing between phases are all enforced.
- Each of these gates in the fixtures: `timed_out` true or missing, shard faults, relation `gte`, a changing total, duplicate ids, missing hits.
- A zero-hit search is valid.
- The run-directory reuse guard holds.
- The SSL fallback always verifies certificates.

## Root's four findings

| # | Answered? | Why |
|---|---|---|
| 1. The `acceptanceDateTime` zone is undocumented; choosing a reading by plausibility is inference | **Yes** | No reading is chosen. REGULAR requires agreement across ET, EST and UTC, and so holds for any true offset in [−5 h, 0]. The diagnostic is descriptive and gates only when no candidate fits. My oracle confirms the code matches the md. |
| 2. Acceptance + 90 min is an assumed lag | **Yes** (as a relabelling) | `ASSUMED_LAG_UNVERIFIED` appears on REGULAR rows only and `UNKNOWN` elsewhere. The lag is measured from the latest candidate instant. Verified point-in-time availability stays a permanent DATA GATE, and nothing is called verified. |
| 3. One recent-submissions response does not cover 22 months | **Yes**, with the F3 gap | A missing accession dated on or before the earliest `recent` date is UNKNOWN when `files` is non-empty. Older pages are named and never fetched, and no replacement GET is made (the mutant is caught). Gap: a body with no `files` key is read as complete. |
| 4. Separate statuses, full denominators, prior-only comparator eligibility | **No (partial)** | The status columns and the full funnel are present and exact in the fixtures, though parseable and consistent share one column. Eligibility is not prior-only by construction: F1 shows a later primary turning an earlier comparator into `ELIGIBLE_ASOF` and an earlier primary from UNKNOWN into REGULAR. |

## Adversarial tests I tried

All are in `/tmp/claude-0/review-scratch/adv/`.

| Script | What it tests | Output |
|---|---|---|
| `scripts/oracle_bruteforce.py` | Independent timing oracle | Printed only |
| `scripts/adv_worlds.py` | A1 and A2 (look-ahead), A3 (no `files` key), A4 (impossible digits), A5 (CSV newline) | `work-worlds/adv-report.json` |
| `scripts/adv_items.py` | F2 (items format) | Printed only |
| `scripts/adv_capture.py` | C1–C6: redirect, truncation, slow read, User-Agent leak, plan2/capture time rule, shard arithmetic. Local server, no proxy settings. | `work-capture/adv-capture-report.json` |
| `scripts/adv_overcap.py` | Real byte cap | Printed only |

The code under test was copied into `adv/code/`; the copies' sha256 values match the frozen pins.
