# Pre-pull rules for the 008-M v1.4 capture and the 008-O v1.2 run (binding; written before any SEC request)

**Status.** Written on 2026-11-22, after the independent review of 008-M v1.4 and 008-O v1.2 and before any SEC request, any real metadata and any real outcome. The review is `autopilot/reviews/review-008M-v1.4-008O-v1.2-2026-11-22.md` (PASS WITH NOTES, sha256 `e7391d38601999056efad40efad684b3d4a82a6fd5d2c5d78c4e763846b3c6c8`). These rules change no frozen file. Each rule can only stop or qualify a result; none allows a result that the frozen protocols would stop. If a rule and a frozen protocol disagree, the stricter one applies.

## R1. Which code governs this capture
- The capture runs once, attended, with the frozen `protocol-008M-v1.4/run_008m_v14.py` (list `protocol-008M-v1.4.sha256` = `2f35c2d3…`).
- The metadata written by that run's own `p008m.py` v1.4 governs this capture. No later validator version is applied to these captured runs.
- 008-O runs with the frozen `protocol-008O-v1.2/p008o.py` (list `protocol-008O-v1.2.sha256` = `197b7452…`).
- A stage that gates, fails or refuses after Phase 1 has started is final (md §5 recovery rule). There is no re-pull and no re-validation.

## R2. Co-filed primary issuers (review N1), decided after the pull and before 008-O
The review showed that the v1.4 guarantee "later filings can only fail closed" is false when an accession carries two or more fetched CIKs. Whether that happens is a fact of the captured data, so it is checked mechanically, by `check_cofiled_008m.py` in this folder:

- **F** = the CIKs whose submissions body was fetched in Phase 2 (the keys of `coverage_by_cik` in `metadata-008M.json`).
- **L** = every row of `accessions-008M.csv` whose `ciks` hold two or more CIKs of F.
- **If the stage is not accepted:** nothing to check; 008-O gates on its own.
- **If L is empty:** `N1_NOT_APPLICABLE`. N1 cannot occur in this capture, and 008-O may run.
- **If L is not empty:** 008-O's result is reported as DATA GATE (`DATA_GATE_N1_COFILED_PRIMARY_ISSUERS`), unless every row of L is clear. A row is clear when, for every CIK c of F among its `ciks`:
  - c's body holds the accession;
  - its five fields (filingDate, acceptanceDateTime, form, items, primaryDocument) are the same in every such body;
  - its file date is inside c's coverage: c's response is complete, or the file date is after both the earliest filing date of c's recent rows and the latest `filingTo` of c's older pages.

  No exemption applies, not even for rows already `UNRESOLVED_SOURCE_CONFLICT`.
- The check's output file is written beside the metadata outputs, and its status is recorded in `autopilot/runs.ndjson`, before 008-O runs.

**Fixtures** (`synthetic-tests-check-cofiled-001.json`; CPython 3.13.18, 3.12.3 and 3.11.18 agree). Eight synthetic worlds, built with the frozen 008-M v1.4 fixture builders and run through the frozen `p008m.py`, each first checked to reach the 008-M path it is meant to test:

| World | 008-M v1.4 | Check |
|---|---|---|
| single-CIK filings, plus a co-filing with an unfetched CIK | accepted | `N1_NOT_APPLICABLE` |
| a clean co-filing of two primary issuers | accepted, X `REGULAR` | `N1_CLEAR` |
| review W1 A: the co-filing conflicts (exempt in v1.4) | accepted, X `UNRESOLVED_SOURCE_CONFLICT` | gate |
| review W1 B2: the conflicting copy moved to an older page | accepted, X `REGULAR` (the review's fail-open path a) | gate |
| review W3 B: a co-registrant primary outside one body's coverage (path b) | accepted | gate |
| review W4: the exempt conflict that times another row (path c) | accepted | gate |
| review W5: a 13(b)-style row in one recent response (N5) | `DATA_GATE_SUBMISSIONS_DISAGREE` | `STAGE_NOT_ACCEPTED` |
| a co-filing in both recent responses but before the end of one CIK's older pages | accepted | gate |

Five mutants of the check (exempting conflict rows, skipping the coverage test, ignoring the older pages' end, listing rows with one fetched CIK, skipping the row comparison) each change at least one expected status.

## R3. If the stage gates with `DATA_GATE_SUBMISSIONS_DISAGREE` (review N5)
The gate is final (R1). Before reporting it, write down the listed accessions, both bodies' rows, and each body's earliest recent filing date and `filings.files` range. The report then says whether this was a real disagreement or the boundary case N5. Neither case is re-pulled or re-validated.

## R4. The User-Agent (review N6, N3)
- **In a session run by Claude:** `SEC_UA` is set only in the environment of one non-interactive command. Nothing is typed into an interactive shell, so no shell history exists.
- **In a native run on the Mac:** type `read -r SEC_UA` and then `export SEC_UA`, and paste the User-Agent at the prompt. Never use the inline `SEC_UA='…' python …` form shown in md §6, because zsh saves that line to `$HOME/.zsh_history`.
- **Before any run file is shared:** search the run directories case-insensitively for the e-mail's local part, its domain and each name word. A hit in a `headers` field of `receipts.ndjson` is the N3 case. It is reported, and that file is not shared.

## R5. Do not interrupt the run (review N4)
- Once Phase 1 has started, nobody interrupts the runner.
- If it is interrupted anyway, no capture record exists. Then:
  - delete nothing;
  - write the sha256 of every file under the two run directories and the two output directories into a new file;
  - treat the stage as gated.

## R6. Pin the capture record
- The runner prints `capture_record_sha256`. It is written to `autopilot/runs.ndjson` at once.
- Before any 008-O result is reported, the capture-record sha256 that `results.json` quotes must equal that pin. Otherwise the result is reported as MEASUREMENT GATE.

## R7. Corrections to quote with any 008-O result
The review found these frozen statements untrue as written. Any 008-O report quotes these corrections next to `results.json`:

- **008-M v1.4 md §3a condition 4, and 008-O v1.2 `QUALIFICATION`** ("can only fail closed"; "a primary outside its own coverage is never traded and blocks no comparator day"): false when an accession carries two or more fetched CIKs. R2 decides whether this capture is affected.
- **008-M v1.4 md §3c** ("If that is false, the stage gates"): not for exempt rows, and not once the disagreeing copy is outside a body's coverage.
- **008-M v1.4 md §5:**
  - the capture record is not written after Ctrl-C or a signal;
  - encoded or cut echoes of the User-Agent, and the headers of failed responses, can reach disk;
  - `received_bytes` is 0 after a privacy stop;
  - spaced brackets are accepted in the User-Agent;
  - exit 1 also follows an accepted stage without a resolved primary;
  - exit 2 does not show whether a record was written.
- **008-M v1.4 md §7:** one v1.3 check was renamed and now expects the v1.4 plan name.
- **008-O v1.2 md** (fixtures): the replay recomputes everything from the momentum features onward, but takes the features themselves from the outputs (review N7).

## R8. Order
1. The attended pull: `run_008m_v14.py`, with both `efts.sec.gov` and `data.sec.gov` reachable (R4, R5).
2. Pin the capture record (R6).
3. If the stage gated: R3, and stop.
4. Run R2's check, and record it. If it gates, stop.
5. Run 008-O v1.2 twice natively, compare the two runs, and check R6's pin.
6. Report every number, whatever the decision, with R7's corrections.
