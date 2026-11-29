# Independent review: protocol 008-M v1.2 (metadata stage) and protocol 008-O (outcome stage)

**Scope.** I did not write any of the code under review.

- Inputs under `/home/claude/review12/inputs/` were only read. All 45 files hash the same as before my runs, every shipped checksum list still passes, and no `__pycache__` or `.pyc` appeared.
- All work ran in `/tmp/claude-0/review12-scratch/`. Code I probed was copied to `adv/code/` (checksums verified against the frozen lists).
- No request went to any SEC/EDGAR host or any price endpoint. The capture probes used a raw socket server on 127.0.0.1 only, with proxy variables unset. I never ran `run_008m_v12.py`, `capture_008m.py phase1/phase2` or the real TLS preflight.
- No real SOL/BTC data exists in the inputs; everything below is synthetic fixtures.
- Runtimes: CPython 3.13.18, 3.12.3, 3.11.18; Linux x86_64, glibc 2.39. This is the platform string the freeze records name, not native macOS 3.13.5.

## 1. Verdict: REPAIR REQUIRED (minor)

**What holds:**

- Every frozen result reproduces exactly: 008-M fixtures, capture tests and mutants on all three interpreters; 008-O fixtures, cases digest and all 12 mutants.
- The F1 repair is correct in filing-date order. A random search of 200 worlds (1,200 truncated reruns, 12,524 row comparisons) found no violation.
- The timing rule is byte-identical to v1.1, which the v1.1 review confirmed with an independent oracle.
- 008-O computes what it says. My independent replay matched every statistic, interval, criterion, decision and cash leg for 25 fixture outputs: 1,241 values, 0 mismatches.
- I found no look-ahead in the 008-O schedule, benchmark, clear window or decision mapping.

**What does not:**

- **R1.** Prior-only timing is ordered by EFTS *filing date*. Rule 13(b) can move a filing date before the acceptance date. Through that gap, a filing that became public after a row's decision can still lift an earlier primary to REGULAR, make an earlier comparator `ELIGIBLE_ASOF`, and change what 008-O trades. This is case A2 of the v1.1 review again, through a narrower door.
- **R2.** 008-O copies 008-M's denominators and counts from the stored file without verifying them.
- **R3.** The 008-O suite cannot detect broken C3, C5 or C9 logic. Six extra mutants survive, including one that switches C9 off entirely.
- **R4–R8.** Small gaps. Some fail open: item tokens like `03.02`, and the issuer split. Others fail closed or concern privacy: a User-Agent reflected by the server, a deadline that is not hard, extreme acceptance years.

Every repair is small and local. None changes the timing rule or the engine. They should land before the attended SEC pull: once metadata exists, a validator change also forces a new 008-O freeze, because 008-O hard-codes the validator's sha256.

## 2. Findings, most severe first

### R1 (most severe; narrow, fails open): the prior-only rule uses filing dates, which can precede acceptance

**Where:**

- `p008m.py:811-816` builds `watch_from` and `cik_from` from EFTS `file_date`.
- `p008m.py:821` (role) and `:837` (timing sources) compare against those dates.
- Claims it contradicts:
  - `protocol-008M-v1.2.md:83`: "Adding or removing later filings therefore cannot change an earlier row's statuses";
  - plan `v1_2_notes[1]`: "a later filing never changes an earlier row".

**What is wrong:**

- A filing date is not a public timestamp. Root's preflight finding 1 says so. The v1.2 source contract also records that Rule 13(b) moves a filing date back "to the date of the initial attempted transmission" (`source-contract-008M-v1.2.json`, `documentation_reads[1]`).
- A primary with a backward-adjusted date counts as "earlier" for the watch list and the same-issuer role, although it was accepted and became public later.
- Its smallest CIK then times rows that were decided before it existed in EDGAR.

**Scenarios (all run):**

| Script | World | Without the late filing | With it |
|---|---|---|---|
| `adv_f1_adjusted_primary.py` (the v1.1 case A2 again) | X1 [X, Y], filed and accepted 2025-04-01, lies in X's older `files` page. PY [Y] is a 3.02 filed (adjusted) 2025-03-31 and accepted 2025-04-08 12:00 ET. | X1 `UNKNOWN_OUTSIDE_RECENT_COVERAGE`; stage `METADATA_ACCEPTED_NO_RESOLVED_PRIMARY` | X1 `REGULAR…`, decision 2025-04-02T00:00Z; stage `METADATA_ACCEPTED_ASSUMED_LAG_SCREEN_ONLY`. PY became public about six days after X1's decision. |
| `adv_f1_adjusted.py` (comparator) | P0 [A, B] REGULAR primary on 2025-05-01. C [B] non-3.02 on 2025-06-03. P [B] 3.02 filed (adjusted) 2025-06-02, accepted 2025-06-10. | C `UNRESOLVED_NOT_FETCHED` / `UNRESOLVED_AVAILABILITY` | C `REGULAR…` / `ELIGIBLE_ASOF`, decision 2025-06-04. Without P0 the role itself flips, from `COMPARATOR_NO_EARLIER_PRIMARY_UNTIMED` to `COMPARATOR_SAME_ISSUER_CANDIDATE`. |
| `adv_008o_t3b.py` (end to end in 008-O) | The null world (seed 801) plus the three filings above, with the comparator placed on a flat day (decision 2025-07-02) and P accepted 2025-07-08 | no comparator signal on 2025-07-02 | 008-O trades the comparator on 2025-07-02; comparator trades go from 17 to 18 |

**Why it matters:**

- This is the F1 look-ahead: information that was public only after a row's decision changes that row's availability, its eligibility and the stage status, and 008-O trades on the result.
- It also breaks root's preflight finding 3: "do not fix by filtering on issuers selected from future primary events".
- It needs a co-registrant primary plus a backward adjustment of two or more days, so it should be rare. But v1.2 states the guarantee without conditions.

**Repair:**

- Date each primary for the watch list and the role by when it could have been known: the later of its file date and the Eastern date of its latest-candidate acceptance. Read that acceptance from the primary's own smallest-CIK body, which v1.2 already allows.
- If the acceptance cannot be read (not found, outside coverage, missing), the primary puts no CIK on the watch list and gives no role. This fails closed.
- Add the first two worlds above as fixtures, plus a mutant that reverts to file dates.

### R2 (minor, integrity): 008-O reports 008-M denominators and counts that it never verifies

**Where:**

- `p008o.py:523-526` compares only the status, the `results_canonical_sha256` *field* and the CSV bytes.
- `:584-585` then takes `denominators` and `counts` from the stored JSON.
- `:1080-1083` writes them into `results.json`.
- Claim: `protocol-008O.md:107`, "008-M's full denominators and counts are copied".

**Scenario (run, `adv_008o.py` T1).** Null world, seed 801. I edited `metadata-008M.json` and kept `status` and `results_canonical_sha256` unchanged:

| Field | True | Edited |
|---|---|---|
| Primary accessions | 40 | 1,040 |
| Reading-dependent primaries | 8 | 0 |
| Resolved primaries | 32 | 999 |

B0 passed, and `results.json` reports the edited numbers as 008-M's.

**Why it matters.** Full denominators are a stated deliverable (root handoff finding 4). The digest check never re-hashes the stored content, so every field except the six that are compared (`protocol`, `version`, `command`, `inputs_sha256`, `status`, `results_canonical_sha256`) can be edited.

**Repair.** Take `denominators` and `counts` from the re-run `st`. Or recompute sha256(canonical(stored minus `runtime` and `results_canonical_sha256`)) and require it to equal the stored digest. Add a fixture that tampers the denominators.

### R3 (minor, verification gap): the 008-O suite cannot catch broken C3, C5 or C9 logic

**Where:**

- `test_p008o.py:443-448` (the expected-outcome rule) and `:393` (the worlds).
- `:566-568`: the replays reused from protocol 008 cover only the primary cash path and `ci_e` (`test_p008.py:334-422`).

**Scenario (run, `adv_mutants_008o.py`).** Six mutants, each run through the frozen `test_p008o.py`. All six survive, with `all_pass: true`:

1. C9 always true;
2. C9's interval computed on all trades;
3. C3's interval computed on gross r instead of net S1;
4. C5's comparator side not resampled;
5. `COMPARATOR_MIN` 5 instead of 10;
6. comparator cash legs held 15 days.

**Why they survive:**

- The single-issuer world fails C2 and C5 in all four seeds (frozen tally), so it never tests C9 on its own.
- Planted 0.010 has no pass rule. In seed 804 only C9 fails there, and mutants 1 and 2 move that world from 2/4 to 3/4 supported without any check failing.

**This is not a wrong result.** My replay (`adv_replay_008o.py`) recomputed all of these quantities from the output CSVs for 25 fixture outputs: 1,241 values, 0 mismatches. The code is right today; the suite would not notice if it broke.

**Why it matters.** `protocol-008O.md:179` ("C9 fails in all") and `:203` ("Independent cash, bootstrap and NumPy OLS replays") read as evidence that these criteria are tested. C5 is the criterion 008-O changed most.

**Repair:**

- Replay every interval, criterion and cash leg from the CSVs; `adv_replay_008o.py` can serve as the template.
- Add a single-issuer world in which only C9 fails.
- Add a world with 5–9 comparator trades that expects C5 unresolved.
- Add the six mutants to `mutate_p008o.py`.

### R4 (minor, fails open): some unrecognised item tokens still pass the F2 check

**Where:**

- `p008m.py:58`: `^\d{1,2}\.\d{2}$`, where `\d` matches Unicode digits.
- `:514` applies the check; `:57` is the primary pattern.

**Scenario (run, `adv_schema_residuals.py`).** In the baseline world, I changed primary A2's EFTS items to `['1.01','03.02','9.01']`:

- A2 became `COMPARATOR_NO_EARLIER_PRIMARY_UNTIMED`.
- The stage was accepted with 10 resolved primaries instead of 11, and `problems: {}`.

Variants:

- `13.02` (there is no 8-K section 13) gives the same result.
- Arabic-Indic digits pass Phase 1 and plan2, so the Phase-2 GETs would be spent. They gate only later, at the table-cell check (D3).

**Why it matters.** This is the F2 failure in a narrower form: a format the code does not know silently turns a primary into a comparator.

**Repair.** Use `^[1-9]\.\d{2}$` compiled with `re.ASCII`, since 8-K items run from 1.01 to 9.01. Better still, gate on any token outside the official 8-K item list.

### R5 (minor, privacy): a User-Agent that the server reflects is written to disk

**Where:**

- `capture_008m.py:221` stores the response headers verbatim in the receipt.
- `:214` stores the body verbatim, including non-200 bodies.
- Claims: `capture_008m.py:17` ("never written to disk") and `protocol-008M-v1.2.md:141` ("never written anywhere").

**Scenario (run, `adv_capture.py` K4/K5; 127.0.0.1, synthetic User-Agent):**

- **K4.** A 200 JSON response with a header that echoes the User-Agent: the capture finishes `COMPLETED`, and the User-Agent is in `receipts.ndjson`.
- **K5.** A 403 page that echoes it: the User-Agent is in `raw/00.body`.

**Why it matters.** The privacy guarantee depends on the server's behaviour. I could not check whether SEC pages echo the User-Agent, because that is out of bounds.

**Repair:**

- Before writing, search the headers and the body for the User-Agent and each of its tokens. If found, write neither, and stop with a privacy failure.
- Also scrub before truncating error text (`:139`, `:294`), so no partial token survives.

### R6 (minor, fails closed): the per-request deadline is not hard, and a ready plan can still stop after spending GETs

**Where:**

- `capture_008m.py:123-136`.
- Claims: `protocol-008M-v1.2.md:24` and `:150` ("every single socket read end[s] by" the deadline) and `:217` ("plan2 feasibility agrees with what `capture()` completes").

**Scenario (run, `adv_capture.py`):**

| Case | Setup | Result |
|---|---|---|
| K1 | Header bytes dripped 0.4 s apart, 2 s deadline | `fetch` returned after 8.81 s |
| K2 | Chunk-size line dripped, 2 s deadline | 8.41 s |
| K3 | Body dripped with a Content-Length (the shipped test's case) | stopped at 2.00 s |
| K6 | Virtual clock: 12 requests, residual 34.3 s, plan2 ready, each response taking 1.5 s | `TIME_CAP_BEFORE_NEXT_REQUEST` after 10 GETs |

**Why it matters:**

- Socket timeouts apply per `recv`. `getresponse()` and the chunk-size `readline()` each issue many `recv` calls, and the deadline is checked only between `read1()` calls. DNS lookup is not bounded at all.
- The validator still gates on any overrun, but a slow server can hold the attended run well past 120 s.
- The shared rule guarantees completion only when every response takes at most 1.2 s.

**Repair:**

- Enforce the deadline with a watchdog that shuts the socket down at the deadline, or wrap the socket in a raw reader that checks the deadline before every `recv`.
- State the ≤ 1.2 s condition in the md.

### R7 (minor, fails open in a rare case): the smallest-CIK issuer key can split one company in two

**Where:**

- `p008o.py:581` (`issuer = ciks[0]`) and `:859`.
- The fixture's only co-registrant has a *larger* CIK than its issuer (`test_p008o.py:90`, `:119`), so this case is never exercised.

**Scenario (run, `adv_008o.py` T2).** In the single-issuer world (seeds 801–804), every second 3.02 filing of the flow issuer X was co-filed with a co-registrant W, where W < X:

- `n_companies` rose by one in three seeds.
- The number of trades removed with the top issuer fell from 4 to 3, 2 to 1 and 3 to 2.
- No decision flipped, because C2 and C5 also fail in this world.

**Why it matters.** C1's floor of 5 issuers and C9's top-issuer exclusion both weaken whenever an issuer sometimes files with a co-registrant whose CIK is smaller.

**Repair.** Define the issuer as the connected component of filer CIKs over the window. C1 and C9 are end-of-sample criteria, so this is not look-ahead for trading. Alternatively, require both counts to pass.

### R8 (minor, fails closed): extreme acceptance years still crash the validator

**Where:** `p008m.py:240-250`, `:707-713`, `:764-775`. `parse_acceptance` (`:629-638`) catches `ValueError` only.

**Scenario (run, `adv_schema_residuals.py`).** One calibration row with acceptanceDateTime `9999-12-31T23:59:59.000Z`, or `0001-01-01T00:00:01.000Z`:

- `metadata` raised `OverflowError` and exited 1.
- No `metadata-008M.json` was written.

The midnight value `0001-01-01T00:00:00.000Z` does not crash, because it is excluded as a placeholder.

**Repair.** Bound the year in `parse_acceptance` (for example to 2000–2100), or catch `OverflowError`. Either way the result becomes `DATA_GATE_SUBMISSIONS_SCHEMA`.

### Notes

**Note A. The 14-day comparator window: disclosure and judgement.**

- `protocol-008O.md:48` says the window "removes that overlap". It removes comparator *entries* in the 14 days after a resolved primary. But in the shipped planted worlds, comparator trades still spend 12–35% of their holding days inside planted flow (`adv_overlap.py`):
  - 10–29% comes from resolved primaries decided *during* the hold, which cannot be removed without look-ahead;
  - 1–16% comes from unresolved primaries.
- `:52` names only reading-dependent primaries as not removed. In fact no unresolved class is removed: late, adjusted, outside hours, missing, outside coverage, not found, not fetched, conflict.
- The window also changes what C5 measures: comparators now come only from quiet periods. If attention clusters around raises, C5 is a weaker control for attention. The attention-only fixture spreads its drift evenly across filings, so it cannot show this.
- **Judgement:** the change was made on synthetic data only, before any real data, and is disclosed (md `:46-50`, freeze-record `history`, `design.history`). It is defensible as a pre-data change.
  - The 2%/day detection world is disclosed as added after runs 1–2.
  - The comparator-eligibility case is disclosed too, though only the freeze record says that a surviving mutant prompted it.
  - Setting the detection threshold after the runs has a visible cost: planted 0.010 has no rule, so the C9 defects in R3 pass.

**Note B. Claims I checked.** True unless listed here.

- **008-M md:**
  - Not true:
    - `:24` and `:150`: the hard deadline (R6);
    - `:83`: "cannot change" (R1);
    - `:141`: "never written anywhere" (R5);
    - `:217`: holds only when responses take ≤ 1.2 s (R6).
  - Not verifiable: the Mac Linux-VM replay (`handoff-008M-v1.2-001/`) is not in the inputs.
- **008-O md:**
  - `:161`: on 3.12.3 and 3.11.18 in this container, NumPy is absent. `ols_numpy_crosscheck` reports "skipped", so `all_pass` covers 27 checks there, not 28.
  - `:217`: "dropping the comparator window" is the mutant named `comparator_from_reading_dependent_days` (`mutate_p008o.py:70`). The name is misleading.
  - `:203`: the replays cover only the primary cash path and `ci_e` (R3).
  - `:182`: "+15–30%" is roughly right. Passing seeds had a mean 14-day r of 13.7%–39.2%.
- **"Unchanged" list.** Applying `p008-to-p008o.diff` to `p008.py` gives a byte-identical `p008o.py`. The diff changes only these:
  - A2;
  - `metadata_events`;
  - the decision-day mapping;
  - the comparator signal;
  - the issuer key;
  - labels and strings.

  Criteria thresholds and precedence are identical.
- **008-M v1.1 → v1.2.** The diff matches the disclosed list. The calendar, Eastern-time conversion, readings, classification and frozen constants are byte-identical. In the plan, the Phase-1 requests and the allowlist are identical; only `capture_rule` and the required `method` were added.

**Note C. Provenance of the captured runs.** Suppose someone edits the captured runs and then regenerates `metadata-out-001` with the frozen validator. 008-O cannot tell. The "tampered Phase-1 body" gate catches only edits made after the outputs were written. Root should record the sha256 of `metadata-008M.json` and its `results_canonical_sha256` at capture time, and the 008-O report should quote that record.

**Note D. Privacy in documents.**

- No User-Agent text and no real e-mail address appears in any input. The only e-mail-shaped strings are `example.org` and `example.invalid` placeholders.
- The operator's first name, and home-directory paths containing the operator's username, appear in 16 input files, 8 of them in the two folders under review. The plan's own `privacy` rule forbids "a name … in … research files".
- 008-O's `run-info.json` records `argv` with absolute paths.
- Use `<DATA_ROOT>` / `$HOME` placeholders and a role name such as "the operator".

**Note E. Small items:**

- `p008m.py:1077`: the plan2 output says its receipt contract is "identical to … edgar-metadata-plan-008M-v1.1.json". That file name is stale, and v1.2 now requires `method`.
- C5 compares raw r, not the excess e, so regime differences between raise periods and quiet periods are not controlled. This is inherited from protocol 008, but it is sharper now that the window confines comparators to quiet periods.

## 3. v1.1 findings × status in v1.2

| Item (v1.1 review) | Status in v1.2 | Evidence |
|---|---|---|
| F1. Later primaries change earlier rows | **Partly fixed** | Fixed in filing-date order: A1, A2 and the five-cutoff prefix check pass. My 200-world search (truncating EFTS only, and EFTS plus bodies) made 12,524 row comparisons with 0 violations, exercising every availability class, co-registrants in random order, same-day filings and conflicts. Not fixed for backward-adjusted filing dates (R1). |
| F2. Unrecognised items gave an accepted empty result | **Partly fixed** | Comma-joined and empty items gate. `03.02` and `13.02` pass silently; Unicode digits gate late (R4). |
| F3. Missing `filings.files` read as complete | **Fixed** | The shipped check passes; the `files_key_optional` mutant is caught. |
| F4. Impossible digits crash | **Partly fixed** | 02-30 and 24:00 now gate; years 9999 and 0001 crash (R8). |
| F5. User-Agent with CR/LF written to disk | **Fixed as reported** (new reflection path, R5) | Six bad User-Agents are refused before anything is written; error text is scrubbed. |
| F6. Time limits disagree and are not enforced during a read | **Partly fixed** | One shared feasibility rule, and body reads honour the deadline. Header and chunk-size reads overrun; slow responses can still stop a ready plan (R6). |
| N1. Selection on later information | **Disclosed** (as asked) | md §3b; 008-O "Cannot show" list and `QUALIFICATION`. |
| N2. Unquoted CSV | **Fixed** | Cells are sanitised and checked. The newline/comma/semicolon/quote fixture gives 57 equal-width lines. |
| N3. Lax checks | **Fixed** | Shard rule, required `method`, split columns. A short body fails against a real local server. |
| N4. Stale claims | **Fixed** for the listed claims | New inaccurate claims are listed in Note B. The Mac-VM replay is still unverifiable. |
| N5. Provenance | **Fixed** | The validator's sha256 is in its outputs; the capture tool and runner are pinned; the preflight is declared. The real preflight is untested, which is acceptable. |

**Root findings, which must stay answered:**

| Root finding | Status |
|---|---|
| Preflight 008 #1: the filing date is not a public timestamp | Answered for event timing. Re-introduced as the ordering key of the watch list and the role (R1). |
| #2: proxy labels | Answered |
| #3: issuer-matched comparator, no filtering on future primaries | Answered in filing-date order; residual R1 |
| #4: search health | Answered |
| Handoff 008-M #1: acceptance time zone | Answered. The timing code is byte-identical to v1.1. |
| #2: assumed lag | Answered |
| #3: coverage | Answered |
| #4: statuses, denominators, prior-only eligibility | Mostly answered; R1 and R2 |

## 4. What I verified passes

`S=/tmp/claude-0/review12-scratch`, `I=/home/claude/review12/inputs`. Every run used `-B -I`.

| Command | Result |
|---|---|
| `sha256sum -c` in v1.1, v1.2 and 008O | 10/10, 14/14 and 9/9 OK, before and after all runs |
| Freeze-record file lists | v1.2: 13/13, 008O: 8/8, v1.1: 9/9 match. Every locally checkable pin matches: `protocol-008.frozen.json`, both root reviews, the v1.1 review, the v1.2 freeze record, both lists and the v1.1 plan. The `protocol-008-original` files match `protocol-008.frozen.json`. |
| `python3.13 / 3.12 / 3.11 $I/protocol-008M-v1.2/test_p008m.py --protocol-dir … --work $S/m3XX-work --out …` | 67/67 checks, 52 cases on each interpreter. Cases canonical sha256 `021be3ed…` on all three, equal to the freeze record. Checks and the code, plan, inputs and calendar sha256 are identical to the frozen results. About 6 s each. |
| `test_capture_008m.py --capture-dir … --protocol-dir … --work … --out …` on 3.13, 3.12, 3.11 | 16/16; the check map is identical to the frozen one |
| `python3.13 mutate_p008m.py --protocol-dir … --work $S/mutm-work --out …` | `every_mutant_caught: true`: 20 by failed checks, 1 (`cutoff_treated_as_22h`) by harness error. All 22 entries match the frozen record in both failed-check set and mutant sha256. 2 min 13 s. |
| `python3.13 test_p008o.py --protocol-dir $I/protocol-008O --m-dir $I/protocol-008M-v1.2 --p008-dir $I/protocol-008-original --work … --out …` | 28/28 checks; cases sha256 `34849cce…`, equal to the freeze record. Check details are identical: 576 blocked comparator days, 10 issuer-count cases, OLS maximum relative difference 1.5e-12. Tally (supported / incomplete / not supported): null 0/0/4, planted 0.010 2/0/2, planted 0.020 4/0/0, attention-only 0/0/4, single issuer 0/0/4, reverse causality 0/2/2. 38.1 s. |
| The same on 3.12.3 and 3.11.18 | `all_pass` and the same cases digest, but the OLS cross-check is skipped because NumPy is absent (Note B). 37.6 s and 35.8 s. |
| `python3.13 mutate_p008o.py … --jobs 2` | 12/12 killed; the control passes; failed-check sets and mutant sha256 equal the frozen ones. 331 s (frozen: 260 s). |
| `patch -o p008o.derived.py p008.py < p008-to-p008o.diff` | Byte-identical to `p008o.py` (`712950ad…`); the diff body equals a fresh `diff -u` |
| 008-O constants against the frozen validator | CSV columns, roles, statuses, version and file window are identical; `P008M_SHA256` and `PLAN_SHA256` match the files. For every business-day file date from 2025-01-01 to 2026-10-29, all 1,365 robust-window edge acceptances get a decision inside the evaluation window, so the decision-window gate can never fire on frozen 008-M output. |
| `p008o.py` with the real inputs file against an empty data root | `DATA GATE`; no outcome keys; only `results.json` and `run-info.json` written |
| Code reading | No network imports in `p008m.py` or `p008o.py`. The re-run sets `dont_write_bytecode`. Same-day and past-only windows are exact. OLS rows satisfy j ≤ T−15. The schedule is causal, and UNRESOLVED handling matches protocol 008. |

## 5. Adversarial scripts I ran

All are in `/tmp/claude-0/review12-scratch/adv/scripts/`; outputs are in `adv/work/`.

| Script | What it tests | Output |
|---|---|---|
| `adv_f1_adjusted.py` | R1, comparator: a late-accepted primary with a backward-adjusted date | `work/f1-adjusted-report.json` |
| `adv_f1_adjusted_primary.py` | R1, primary (case A2 through an adjusted date) | `work/f1-adjusted-primary-report.json` |
| `adv_f1_prefix_random.py` | F1 in filing-date order: 200 random worlds, 3 cutoffs, two truncation modes | `work/f1-prefix-200.json` |
| `adv_schema_residuals.py` | R4 item tokens; R8 extreme years | `work/schema-report.json` |
| `adv_capture.py` | R5 reflection, R6 header and chunk drips, slow-response feasibility (127.0.0.1, proxies unset) | `work/capture-report.json` |
| `adv_008o.py` | R2 tampered denominators; R7 issuer split; R1 in 008-O (first placement) | `work/o-probes-report.json` |
| `adv_008o_t3b.py` | R1 in 008-O on a flat comparator day (trade made) | `work/o-probes-t3b-report.json` |
| `adv_mutants_008o.py` | R3: six extra mutants against the frozen suite | `work/extra-mutants-report.json` |
| `adv_replay_008o.py` | Independent replay of all statistics, intervals, criteria, decisions and cash legs | `work/replay-report.json` |
| `adv_overlap.py` | Note A: planted-flow overlap of comparator trades | `work/overlap-report.json` |
