# Independent review: protocol 008-M v1.3 (metadata stage) and protocol 008-O v1.1 (outcome stage)

**Scope.** I did not write any of the code under review.

- I only read the files under `inputs/`. At the end, all 80 files still match `inputs-SHA256SUMS-before.txt`, every shipped checksum list still passes, and no `__pycache__` or `.pyc` exists under `inputs/` (section 8).
- All work ran in `/tmp/claude-0/review13-scratch/` (`S` below). I probed copies of the code in `$S/code/`. Each copy was checked against its frozen list first.
- No request went to any SEC/EDGAR host or any price endpoint. I never ran `run_008m_v13.py`, `capture_008m.py phase1/phase2` or the real TLS preflight. The capture probes used a server on 127.0.0.1 only, under `env -i`, so no proxy variable was set.
- No real SEC data or outcome exists. Everything below is synthetic.
- Runtimes: CPython 3.13.18 (NumPy 2.5.3), 3.12.3 and 3.11.18 (no NumPy). Linux x86_64, glibc 2.39. This is not native macOS 3.13.5.

## 1. Verdict: PASS WITH NOTES

The stages are ready for the attended SEC pull, with the caveats at the end of this section. Nothing I found gives a wrong trade or a wrong number with a meaningful probability on real data. But the 008-M guarantee is stated more strongly than the code delivers, the privacy stop has holes, and several repairs are not pinned by the fixtures.

**What holds:**

- **Reproduction.** Every frozen result reproduces exactly on all three interpreters: 008-M fixtures (76/76, cases digest `4a46284d…`), capture tests (19/19), the 24 008-M mutants, 008-O fixtures (36/36, or 35 plus a skipped NumPy check; cases digest `5ed61381…`) and the 22 008-O mutants. The Mac Linux-VM replays agree.
- **R1 is repaired for the mechanism it named.** Backdated filing dates no longer move rows. Both of the previous reviewer's worlds are now unchanged, and so is the end-to-end 008-O case.
  - My random search used 160 worlds with co-registrants, backdated primaries, LATE rows accepted after 17:30, morning rows, outside-hours rows, rows outside a CIK's recent response, primaries missing from their own body and conflicting bodies. Each world was cut at every file date by known date.
  - It made 4,479 row comparisons, 946 of them on tradable rows, across 85 configurations where a primary is known after its file date and a CIK-sharing row falls in between. It found 0 violations.
  - One truncated run hit the stage-wide semantics gate, which is condition 1 of §3a.
  - The same search finds 34 violations in 12 worlds against the v1.2 rule, so it has teeth.
- **R2, R4, R7 and R8 are fixed.** So are R5 and R6 for the reported cases.
- **008-O is still correct.** In two worlds I recounted every reported event count and exclusion: all exact. I also replayed the features, labels and OLS forecast exactly, with fractions, on 36 fixture outputs: 58,896 rows, 23,996 forecast days, 1,148 trades, 0 mismatches.
- **No look-ahead in 008-O.** The issuer key (CIK components) is used only by C1 and C9.

**What does not:**

1. The md §3a guarantee is false in one place (F1). Whether a primary counts as "known" depends on whether its own recent-submissions response still holds it, and that depends on how many filings its CIK made later. Later filings can therefore change other rows. Usually that fails closed. It can fail open through a co-registrant source conflict, and 008-O then trades the row. It can also fail open through a co-registrant primary that only the dropped CIK's body holds, which then stops blocking comparator days.
2. The privacy stop misses some reflections (F2):
   - an e-mail address wrapped in brackets in the User-Agent;
   - a reflection whose case was changed, inside error text;
   - part of an e-mail address cut by the byte cap.
3. The fixtures do not pin several repairs (F3, F4):
   - the "never known" half of R1: a mutant that undoes it passes every 008-M check, and with it the R1 look-ahead returns;
   - the 008-O schedule, the whole-table component rule and the comparator exclusion counts;
   - the OLS forecast, on interpreters without NumPy.
4. The runner writes no capture record when Phase 2 refuses to start after Phase 1 has spent its GETs (F5).

**Caveats for the attended pull** (no code change needed):

1. Use a User-Agent whose e-mail address is a bare word, with no `<>`, `()`, quotes or trailing punctuation (the SEC sample form). Before sharing any run file, search the run directories case-insensitively for the e-mail's local part (F2).
2. Run `shasum -a 256 -c protocol-008M-v1.3.sha256` first (md §6). The runner does not check the list, and no output records which capture tool ran (F6).
3. If the Phase-2 capture exits 2 or 3, stop. Delete nothing, write down the state and treat the stage as a DATA GATE. No frozen recovery path exists (F5).
4. After the pull and before 008-O, scan the captured Phase-2 bodies:
   - any accession whose rows differ between two fetched bodies;
   - any primary missing from its own smallest-CIK response but held by another fetched body, or sharing a CIK with later rows.

   Report either with the 008-O result. If the first occurs, treat 008-O as gated (F1).
5. Root should record the sha256 of `capture-record-008M.json` at capture time, somewhere outside the operator's folder (F6).
6. Run the native 008-O fixtures with an interpreter that has NumPy. Otherwise the only check of the forecast is skipped (F4).

## 2. Findings, most severe first

### F1 (low; fails open only in a rare configuration): a primary's own coverage, which depends on later filings, changes other rows

**Where:**

- `p008m.py:830-833`: a primary is known only if its own smallest-CIK body holds it.
- `:838-840`: the watch list and the role are built from known primaries.
- `:845`: role. `:861`: timing sources. `:877`: source conflict.
- Claim: `protocol-008M-v1.3.md:85`: "adding or removing filings known on or after d cannot change any status of a row with file date d". The three conditions that follow do not cover this case.
- §3b (`:104-109`) discloses coverage selection only for the row itself.

**What is wrong:**

- One recent-submissions response holds at least a year or 1,000 filings. When CIK c files enough later (any form, including after other rows' decisions), its early primary P moves into an older `filings.files` page.
- P is then "never known". c drops off the watch list for every later row, and P gives no role.
- Rows filed between P and those later filings change status, although none of them is P.

**Scenarios (run; `adv_r1_coverage_knockon.py`).** Worlds A and B have the same EFTS index and the same filings. Only CIK c's recent response starts later in B, as after many later filings by c.

| Case | World A (P in c's recent response) | World B (P in an older page) | Direction |
|---|---|---|---|
| S1: P [c] REG 2025-03-03; comparator Cc [c] 2025-06-03 | Cc `ELIGIBLE_ASOF`, decision 2025-06-04 | Cc `COMPARATOR_NO_EARLIER_PRIMARY_UNTIMED` | fails closed |
| S2: P [c] REG; primary X [a, c] 2025-06-02, acceptance 5 s different in c's body | X `UNRESOLVED_SOURCE_CONFLICT` | X `REGULAR…`, decision 2025-06-03 | **fails open** |
| S3: P1 [a] REG; P [c] REG; comparator Cx [a, c] 2025-06-03 with a conflicting c body | Cx `UNRESOLVED_AVAILABILITY` | Cx `REGULAR…` / `ELIGIBLE_ASOF` | **fails open** |
| S4: P [c] REG; primary Q [a, c] 2025-06-02 that a's body does not hold; no conflict anywhere | Q `REGULAR…`, timed from c; it blocks comparator days 2025-06-03…16 | Q `UNRESOLVED_NOT_FOUND_WITHIN_COVERAGE`; it blocks nothing | mixed: Q is lost, but comparators in its window become tradable |

**End to end (`adv_r1_coverage_knockon_008o.py`).** S3 inside the null world, seed 801, with Cx deciding on the flat day 2025-07-02:

- In B, 008-O trades Cx on 2025-07-02. Comparator trades rise from 16 to 18.
- One of the two extra trades is Cx. The other comes from P no longer blocking its own 14-day window, which is the already-disclosed selection.

**Why it matters:**

- A row's tradable status depends on information from after its decision. That is the property R1 set out to remove.
- The fail-open paths need a primary of CIK c at its own recent-response boundary, plus one of the following:
  - two co-registrant submissions bodies that disagree about one accession (S2, S3);
  - a co-registrant primary that only c's body holds (S4).

  Both should be rare for small SOL-treasury issuers.
- The fail-closed path only needs an issuer with more than 1,000 filings after an early-2025 primary. It removes comparators, which can leave C5 unresolved.

**Smallest repair:**

- State this as a fourth condition in §3a and in §3b, and add it to 008-O's `QUALIFICATION`.
- To close the fail-open paths, gate the stage when the fetched bodies of an accession's CIKs disagree about it: either their rows differ, or one body holds it and another body is missing it inside that body's own coverage. That is a stage-wide check, so it selects no rows, and real EDGAR should never trigger it.
- Until then, run the scan in caveat 4.

### F2 (low; privacy): the privacy stop and the scrub miss some reflections

**Where:**

- `capture_008m.py:115`: the e-mail needle is the whitespace token that contains `@`, including any brackets.
- `:74-76`: `scrub` is case-sensitive and matches whole tokens.
- `:179`, `:245-248`: error text is never passed through `echoes`.
- `:257`: failed bodies are written.
- Claims:
  - md `:20` (R5 row) and `:136-137`;
  - the plan's `privacy_stop`;
  - the docstring at `:15` and `:21-22`;
  - md `:128`: "the tools never write it".

**Scenarios (run; `adv_capture13.py`; 127.0.0.1, synthetic User-Agent):**

| Case | User-Agent shape | Server behaviour | On disk |
|---|---|---|---|
| P1 | `Name e-mail` | Invalid status line echoing the User-Agent in upper case (BadStatusLine) | Full User-Agent, name and e-mail in `receipts.ndjson` and `STOPPED.json`; also printed |
| P2 | `Name e-mail` | The same in the original case | Nothing (scrubbed): control |
| P3 | `Name <e-mail>` (accepted by `ua_ok`) | 403 HTML page echoing it HTML-escaped (`&lt;…&gt;`) | Name and e-mail in `raw/00.body`; no privacy stop |
| P4 | `Name <e-mail>` | 200 response with the bare e-mail in a header | E-mail in `receipts.ndjson`; status `COMPLETED` |
| P5 | `Name e-mail` | Echo straddling the byte cap | Name and the e-mail prefix `probe.pe…` in `raw/00.body` |

**Why it matters.** The operator's contact details could reach research files that get shared. P1 needs a malformed status line, which is very unlikely from SEC hosts. P3 and P4 depend only on how the User-Agent is written and on any page that echoes the address. I could not check whether SEC or a proxy on the path echoes it.

**Smallest repair:**

- Extract the address with a regex (local part, `@`, domain) and use it as the needle in both `echoes` and `scrub`.
- Make `scrub` case-insensitive, and run `echoes` on the error text as well.
- Write an empty body for every failed response. The validator never reads failed bodies.
- Alternatively, make `ua_ok` require a bare address token.

### F3 (low; verification gap): the "never known" half of the R1 repair is not tested

**Where:**

- `p008m.py:830-833` (implementation, correct).
- `test_p008m.py:890-969`: the R1 worlds and the generated worlds.
- Claim: md `:18` and `:65`: "If P has no acceptance time in that body, or the body does not hold P, P is never known … (fails closed)."

**Scenario (run; `adv_mutants_008m.py`, `adv_r1_never_known.py`).** The mutant `known_date_falls_back_to_file_date` makes a primary missing from its own body known on its EFTS file date.

- It passes all 76 frozen checks.
- On 25 of my random worlds it gives 52 real violations, 20 of them on tradable statuses.
- In the reviewer's world 2, P is made unreadable in its own body in two ways: an empty acceptance, or B's body not holding P although P was accepted 2025-06-10.
  - v1.3 leaves C at `UNRESOLVED_NOT_FETCHED` in both, as without P. That is correct.
  - The mutant makes C `ELIGIBLE_ASOF`, decision 2025-06-04, in both.

Of three other mutants, `known_date_from_any_body` is caught by the suite. `known_date_earliest_candidate` and `known_date_ignores_file_date` pass the suite but show no real violation in my random search. By construction, neither can let a primary time a REGULAR row that was accepted before the primary.

**Why it matters.** The frozen code is right today. But the suite would not notice if this branch were undone, and undoing it brings back the R1 look-ahead.

**Smallest repair.** Add the two `adv_r1_never_known.py` worlds as fixtures, and add the mutant to `mutate_p008m.py`.

### F4 (low; verification gap): the 008-O suite does not pin the schedule, the component rule, the comparator exclusions or the forecast

**Where:**

- `p008o.py:748` (schedule), `:576-583` (components), `:603` (exclusions), `:736` (forecast).
- `test_p008o.py:577`: the replay takes `e` from `trades.csv`.
- `test_p008o.py:409`: only the primary exclusions are compared.

**Scenario (run; `adv_mutants_008o.py`, shipped `run_one` harness, CPython 3.13):**

| Mutant | Frozen suite |
|---|---|
| `schedule_next_decision_T15` (next decision T+15) | survives |
| `schedule_overlap_one_day` (T+13, overlapping legs) | survives |
| `issuer_components_primaries_only` | survives |
| `comparator_exclusions_misreported` (untimed comparators counted twice) | survives |
| `yhat_without_btc_term` | caught only by `ols_numpy_crosscheck`; **survives on 3.12** (no NumPy) |
| `capture_record_digest_field_unchecked` | survives, but harmless: the record's hash of `metadata-008M.json` already covers that digest |

The current code is right:

- `adv_008o_counts.py` recounts every reported count and exclusion: exact.
- `adv_replay_ols_008o.py` replays the features, labels, OLS rows and forecast with exact arithmetic over 36 outputs: 0 mismatches (maximum relative forecast difference 1.3e-12). It flags the forecast mutant on all 667 evaluation days.

**Claims affected:**

- 008-O md `:219`: "every statistic behind C1–C9". The forecast is taken as given, and on interpreters without NumPy no check covers it.
- `:229`: "the exclusion counts … are exact". Only the primary exclusions are checked.

**Smallest repair:**

- In `replay_case`, recompute the greedy schedule from the `sig_*` columns, and recompute ŷ in plain Python.
- Compare all three exclusion maps.
- Add one non-3.02 co-registrant row to a fixture world.

### F5 (low; fails closed, operational): a Phase-2 refusal leaves spent GETs without a capture record

**Where:** `run_008m_v13.py:77-79` returns before `write_record` (`:83`) when the Phase-2 capture exits 2 or 3. Claim: md `:159`: "Only a capture that refused to start, and so wrote nothing, leaves no record."

**Scenario (code reading; I did not run the runner).**

1. Phase 1 completes and its GETs are spent.
2. plan2 is ready.
3. The Phase-2 TLS preflight to data.sec.gov fails, so the capture exits 3.
4. The runner prints `NOT_RUN` and returns.

At that point the Phase-1 run directory and `plan2-out-001` exist, but there is no `metadata-out-001` and no record. A second runner call stops at once, because the capture tool refuses the existing Phase-1 run directory.

**Why it matters.** The stage fails closed, but GETs are spent with no provenance record and no documented recovery.

**Smallest repair.**

- Write the record, listing whatever exists, before returning on a Phase-2 refusal.
- Correct md `:159`.
- State the recovery rule: a gated stage, and no re-pull without a new freeze.

### F6 (note; provenance): the capture record is not anchored, and the capture tool is not recorded

**Where:** `run_008m_v13.py:39-52` (record content), `:55-86` (no list check); `p008o.py:522-532` (record check).

**Scenario (run; `adv_008o_record.py`):**

| Case | Result |
|---|---|
| R0: forged Phase-2 runs, regenerated outputs, record kept | MEASUREMENT GATE (as shipped) |
| R1: the same forgery, then the record deleted and rewritten with `write_record` | accepted; 31 primaries instead of 32 |
| R2: the record cut to the two metadata outputs | accepted. Harmless: the metadata digests cover the run files. |
| R3: an unlisted extra file in the Phase-2 run directory | accepted. Harmless: unused. |

The md says so ("short of someone rewriting the record as well", 008-O md `:152`). Two more points:

- Nothing outside the operator's folder pins the record.
- No output records the sha256 of the capture tool or the runner. Receipts carry only `tool: capture-008m-1.2`.

A modified capture tool, for example one that retries silently, would leave no trace that 008-M or 008-O can see.

**Smallest repair:**

- Root pins the record's sha256 at capture time.
- The runner checks the sha256 list before Phase 1 and copies the capture tool and runner hashes into the record.
- 008-O compares those hashes with the list.

### F7 (nit; capture-tool robustness, both fail closed)

- **No late send depends on timing.** The check (`capture_008m.py:156`) reads the watchdog's flag, not the clock. With the watchdog waking 300 ms late (simulated), a connect that finished 50 ms after the deadline sent its request 58 ms after the deadline (`adv_capture13.py`, P7). Normally the window is sub-millisecond. Repair: `if hold.get('killed') or time.monotonic() >= deadline: raise`.
- **A malformed Content-Length crashes the capture.** With `Content-Length: \xb2`, `'²'.isdigit()` is true and `int()` then fails at `:191`, outside the `try`. The worker dies, `fetch` raises `KeyError: 'r'` (`:141`) and the capture process exits 1. The server received the GET, but neither `receipts.ndjson` nor `STOPPED.json` records it (P6). The validator gates. Repair: use `isdecimal()`, or catch the error, and have `fetch` return a failure when the worker left no result.

### F8 (wording)

- 008-M md `:19` says every identifier pattern is ASCII-only. The body's `cik` is compared with `int(str(c))` (`p008m.py:666`), which accepts `1_900_001`, Arabic-Indic digits and surrounding spaces. This is harmless, because it is an equality test.
- 008-O md `:4` says "the SOL/BTC files were hashed, never parsed". A3 reads the SOL header line (`p008o.py:388`), and A4 parses the BTC receipts, `STOPPED.json` and manifest. No price value is read.
- 008-M md `:134`: "fetch returns a failure, whatever the worker is doing". If the worker finishes between the deadline and the watchdog's wake-up, `fetch` returns the worker's own result (P7).

## 3. Previous findings × status in v1.3 / v1.1

| Item (previous review) | Status | Evidence |
|---|---|---|
| R1: watch list and role ordered by filing date | **Fixed** for backdated filing dates; residual F1; the "never known" branch is untested (F3) | Previous `adv_f1_adjusted.py`: C unchanged in W0→W1 and W2→W3. `adv_f1_adjusted_primary.py`: X1 stays `UNKNOWN…` with and without PY; stage `…NO_RESOLVED_PRIMARY`. Adapted `adv_008o.py` T3 and `adv_008o_t3b.py`: CB `UNRESOLVED_NOT_FETCHED` with and without PB; comparator trades 17 in both. Known-date random search: 0 violations (section 1). Previous prefix search in filing-date order: 3,800 comparisons, 0 violations. |
| R2: denominators copied unverified | **Fixed** | Adapted T1: B0 fails ("does not match its own canonical digest"), MEASUREMENT GATE, no outcome keys. Shipped gate and mutant reproduce. Counts and denominators come from the re-run (`p008o.py:631-632`). |
| R3: suite blind to C3, C5, C9 | **Fixed** for the six mutants (all killed); residual gaps in F4 | Mutation report reproduced: 22/22 |
| R4: `03.02`, `13.02`, Unicode digits | **Fixed** | Previous `adv_schema_residuals.py`: all three give `DATA_GATE_ENUMERATION_SCHEMA` at plan2 |
| R5: reflected User-Agent written | **Fixed** for header and body echoes (K4, K5); residual F2 | Previous `adv_capture.py` K4/K5: privacy stop, nothing on disk |
| R6: deadline not hard | **Fixed** | K1 and K2 stop at 2.00 s against a 2 s deadline (previously 8.81 s and 8.41 s). K6 still stops after 10 of 12 GETs at 1.5 s per response, which is now disclosed (md `:135`, plan `completion_guaranteed_if`). Nit F7. |
| R7: smallest-CIK issuer split | **Fixed** | Adapted T2: issuer counts and top-issuer trades identical in the split and unsplit worlds (7/7, 4/4; 7/7, 2/2; 8/8, 3/3; 7/7, 4/4) |
| R8: years 9999 / 0001 crash | **Fixed** | Previous probe: all three values give `DATA_GATE_SUBMISSIONS_SCHEMA` |
| Note A: comparator window disclosure | **Fixed** | `QUALIFICATION`, the comparator rule text and md `:61-68`. The overlap figures 11.7–34.7 / 10.4–29.0 / 1.3–15.5 % match the stored diagnostics. |
| Note B: claims | **Fixed** for the listed claims; new inaccuracies in section 4 | — |
| Note C: provenance of the runs | **Partly fixed** | The record exists and is checked (R0). It is not anchored outside the operator's folder, and is missing after a Phase-2 refusal (F5, F6). |
| Note D: names and home paths | **Fixed** in v1.3, v1.1 and the handoffs | No home path, and 0 occurrences of the operator's username (case-insensitive). It still occurs in 8 files of the older frozen v1.2 and 008-O v1.0 folders, which the md says are left unchanged. `run-info.json` `argv` holds file names only. |
| Note E: stale plan2 file name; C5 on raw r | **Fixed** / disclosed | plan2 names the v1.3 contract (fixture and dry run). C5 on raw r is kept and disclosed. |

## 4. Claims checked

I checked every factual claim in both md files against the code and the results. Everything is true except the items below.

**Not true as written:**

| Claim | Why |
|---|---|
| 008-M `:85`: "adding or removing filings known on or after d cannot change any status of a row with file date d" | False when the filings are later filings that move a primary out of its own recent response (F1) |
| 008-M `:20`, `:128`, `:136-137`; plan `privacy_stop`; capture docstring: the User-Agent or its e-mail is never written; error text is scrubbed | P1, P3, P4, P5 (F2) |
| 008-M `:21`, `:134`: "fetch returns a failure, whatever the worker is doing"; "a request still connecting at its deadline is never sent" | Holds only when the watchdog wakes on time (F7, F8) |
| 008-M `:159`: only a capture that wrote nothing leaves no record | A Phase-2 refusal after Phase 1 leaves no record (F5) |
| 008-M `:19`: every identifier pattern is ASCII-only | The body `cik` check is not (F8) |
| 008-O `:219`: the replay recomputes "every statistic behind C1–C9" | The forecast ŷ and the schedule are taken from the outputs (F4) |
| 008-O `:229`: "the exclusion counts … are exact" | Only the primary exclusions are checked (F4) |
| 008-O `:4`: "hashed, never parsed" | The header and receipts are read; no price value is (F8) |

**Verified true** (selection):

- **008-M:**
  - 76 checks over 87 cases. All 67 v1.2 checks are kept, and the only line of v1.2's `main()` that changed is the description string. The 9 new checks are as listed.
  - 19 capture checks: the 16 v1.2 ones plus 3.
  - Calendar: 455 business days, 1,820 edge checks, minimum margin 5,400 s at 2025-01-02T17:30:00, digest `8f913cee…`.
  - 24 mutants, 23 caught by checks and 1 (`cutoff_treated_as_22h`) by harness error. The generated-world check alone catches all four look-ahead mutants.
  - Plan2 feasibility, the Phase-1 request digest `93175148…`, and the R4/R8 rules.
  - "A copy of the tool without the check after connecting fails this check and no other": verified. That copy fails only `real_watchdog_never_sends_after_deadline`.
- **008-O:**
  - The v1.0→v1.1 diffs reproduce `p008o.py` and `test_p008o.py` byte for byte. The code changes are only those listed.
  - Every evidence pin I could check matches: the 008-M v1.3 list `ef780d9b…`, the v1.3 and v1.2 freeze records, both reviews, both root reviews, the 008 freeze record and the 008-O v1.0 list.
  - The 24 v1.0 cases are identical to v1.0 in decision, criteria, trades, issuer count, means, comparators and events.
  - Tally:

    | World | Supported / incomplete / not supported |
    |---|---|
    | null | 0/0/4 |
    | planted 0.010 | 2/0/2 |
    | planted 0.020 | 4/0/0 |
    | attention-only | 0/0/4 |
    | single issuer | 0/0/4 |
    | issuer-concentrated | 0/0/4 |
    | reverse causality | 0/2/2 |

  - C9 fails in every concentrated seed and alone in 3. In the fourth (seed 801), C5 is unresolved with 7 comparator trades.
  - The few-comparator case has 7 trades and ends INCOMPLETE.
  - Split world: 8 co-filed trades.
  - Issuer rules: the smallest-CIK rule would differ in 3 cases and the every-CIK rule in 14.
  - 761 blocked comparator days; replay of 32 full cases with 3,737 values; supported mean r 13.7–39.2 %.

**Not verifiable here:**

- the author's GET, search and documentation counts;
- the design history (first issuer-concentrated draft, comparator-window runs 1–2);
- the native macOS runtime (not run, as both mds say).

## 5. Reproduction

`S=/tmp/claude-0/review13-scratch`. Every run used `-B -I`, against copies in `$S/code/`.

| Command | Result |
|---|---|
| `sha256sum -c` on both lists, both handoff `SHA256SUMS` and the 80-file inputs list | 14/14, 10/10, 4/4, 3/3, 80/80 OK, before and after |
| `python3.13/3.12/3.11 test_p008m.py --protocol-dir $S/code/protocol-008M-v1.3 …` | 76/76 on each. Cases sha256 `4a46284d…` on all three, equal to the frozen record. Check maps, diagnostics and the code, plan, inputs and calendar sha256 equal the stored results. 10.7 / 10.9 / 9.4 s. |
| `env -i … test_capture_008m.py --capture-dir … --protocol-dir …` on 3.13/3.12/3.11 | 19/19 on each; check map identical to the stored one. About 38 s each. |
| `python3.13 mutate_p008m.py …` | `every_mutant_caught: true`. Every mutant's failed-check set and sha256 equal the stored report. 244 s. |
| `python3.13/3.12/3.11 test_p008o.py --protocol-dir … --m-dir … --p008-dir $S/code/protocol-008-original …` | 36 checks counted on 3.13; 35 plus a skipped NumPy check on 3.12/3.11. Cases sha256 `5ed61381…` on all three. Check entries equal the stored ones apart from the skipped OLS check. 57.6 / 58.7 / 53.3 s. |
| `python3.13 mutate_p008o.py … --jobs 2` | 22/22 killed; the control passes. Failed-check sets and mutant sha256 equal the stored ones. 746 s, against 667 s stored; my run overlapped other jobs. |
| `p008m.py calendar-check` | as above |

## 6. Handoffs (Mac Linux VM, aarch64, CPython 3.10.12)

- **`handoff-008M-v1.3-001`:**
  - The synthetic results (76/76) have the same cases digest and check map as the container.
  - The capture tests (19/19) have the same check map and the same code sha256.
  - The dry run `plan2` gives `DATA_GATE_PHASE1_NOT_RETRIEVED`. All 10 evidence pins and the plan pin equal the inputs file, and plan2 names the v1.3 receipt contract.
- **`handoff-008O-v1.1-001`:**
  - The synthetic results (36 checks, NumPy 2.2.6) have the same cases digest. The OLS maximum relative difference is 1.96e-12, against 1.47e-12 in the container.
  - The dry run with the real inputs file gives DATA GATE at A2 only: metadata outputs and capture record missing. A1 (14/14 evidence), A3 (SOL pin and header) and A4 (BTC manifest, receipts, pins) pass, and every digest equals its pin. `argv` holds file names only.
- **Agreement.** Both handoffs agree with the container results.

## 7. Adversarial scripts

Scripts are in `$S/adv/scripts/`, with their outputs next to them. The previous reviewer's scripts were copied, unchanged, to `$S/adv/scripts/prev/` and re-run against v1.3 / v1.1. One was adapted, because B0 now gates, and is marked below.

After the runs I deleted my scratch copies of the older frozen folders, because they contain private paths. `$S/code/protocol-008-original/` keeps only `p008.py` and `test_p008.py`, which is all the 008-O scripts import. To re-run, copy the folders from `inputs/` again.

| Script | Question | Output |
|---|---|---|
| `cmp_008m_fixtures.py` | Do the 008-M fixture runs match the stored results, the frozen record and the VM? | `cmp_008m_fixtures.out.json` |
| `cmp_capture_tests.py` | Do the capture tests match the stored results and the VM? | `cmp_capture_tests.out.json` |
| `cmp_008m_mutants.py` | Do the 008-M mutants match the stored report? | `cmp_008m_mutants.out.json` |
| `cmp_008o_fixtures.py` | Do the 008-O fixture runs match the stored results, the frozen record and the VM? | `cmp_008o_fixtures.out.json` |
| `cmp_008o_mutants.py` | Do the 008-O mutants match the stored report? | `cmp_008o_mutants.out.json` |
| `adv_r1_known_date_random.py` | R1 hunt: do filings known on or after d change any row filed on d? (160 random worlds, every file date, `efts_only` and `both` modes) | `adv_r1_known_date_random.v2.seed1301.out.json`, `….v2.seed2717.out.json`. The first-run files `….seed1301/2717.out.json` show 3 `followup`-only artifacts of my harness, fixed in v2. `….mutant-watchlist-by-file-date.out.json` is the sensitivity control. |
| `adv_r1_coverage_knockon.py` | F1: does a primary's own coverage change other rows? | `adv_r1_coverage_knockon.out.json` |
| `adv_r1_coverage_knockon_008o.py` | F1 end to end: does 008-O trade the row? | `adv_r1_coverage_knockon_008o.out.json` |
| `adv_mutants_008m.py` | F3: are the known-date details pinned by the suite? (4 mutants, plus the random search) | `adv_mutants_008m.out.json` |
| `adv_r1_never_known.py` | F3: v1.3 against the fallback mutant in the reviewer's world 2 | `adv_r1_never_known.out.json` |
| `adv_capture13.py` | F2/F7: status-line echo, bracketed e-mail, cap-straddling echo, bad Content-Length, late watchdog | `adv_capture13.out.json` |
| `adv_mutants_008o.py` | F4: six extra 008-O mutants (3.13; the forecast mutant also on 3.12) | `adv_mutants_008o.py313.out.json`, `adv_mutants_008o.py312-yhat.out.json` |
| `adv_008o_counts.py` | F4: are the reported counts and exclusions exact? | `adv_008o_counts.out.json` |
| `adv_replay_ols_008o.py` | F4: exact replay of features, labels and the OLS forecast | `adv_replay_ols_008o.py312.out.json`, `adv_replay_ols_008o.mutant-yhat.out.json` |
| `adv_008o_record.py` | F6: what the capture record does and does not catch | `adv_008o_record.out.json` |
| `prev/adv_f1_adjusted.py`, `prev/adv_f1_adjusted_primary.py` | R1 retest | `prev/adv_f1_adjusted.v13.out.json`, `prev/adv_f1_adjusted_primary.v13.out.json` |
| `prev/adv_schema_residuals.py` | R4/R8 retest | `prev/adv_schema_residuals.v13.out.json` |
| `prev/adv_capture.py` | R5/R6 retest (K1–K6) | `prev/adv_capture.v13.out.json` |
| `prev/adv_008o_v11adapted.py` (adapted from `adv_008o.py`), `prev/adv_008o_t3b.py` | R2 (T1), R7 (T2), R1 end to end (T3, T3b) | `prev/adv_008o_v11adapted.out.json`, `prev/adv_008o_t3b.v11.out.json` |
| `prev/adv_f1_prefix_random.py` | F1 of v1.1 in filing-date order (60 worlds): 3,800 comparisons, 0 violations | `prev/adv_f1_prefix_random.v13.60.out.json` |
| `test_capture_008m.py` against `$S/code/cap-no-late-send-check/` | Does the copy without the post-connect check fail exactly one check? | `capture-tests-without-no-late-send-check.out.json` |

## 8. Integrity of the inputs at the end

| Check | Result |
|---|---|
| `sha256sum -c inputs-SHA256SUMS-before.txt` | 80/80 OK |
| Files under `inputs/` | 80. None is newer than the before-list. |
| `__pycache__` or `.pyc` under `inputs/` | none |
| `protocol-008M-v1.3.sha256` / `protocol-008O-v1.1.sha256` | 14/14 / 10/10 OK |
| `protocol-008M-v1.2.sha256` / `protocol-008O.sha256` (v1.0) | 14/14 / 9/9 OK |
| Handoff `SHA256SUMS` (008-M / 008-O) | 4/4 / 3/3 OK |
| `protocol-008-original` against `protocol-008.frozen.json` | 5/5 local files match |

The disk of the work volume filled once during my runs, from fixture work directories in my scratch area. Two of my background jobs were lost. I deleted only my own scratch work directories, re-ran both jobs, and report only the re-runs. Every output file cited above was checked to be complete JSON.
