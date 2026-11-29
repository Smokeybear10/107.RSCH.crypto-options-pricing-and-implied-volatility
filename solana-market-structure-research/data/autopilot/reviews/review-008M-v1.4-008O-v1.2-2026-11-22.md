# Independent review: protocol 008-M v1.4 (metadata stage, capture tool, runner) and protocol 008-O v1.2 (outcome stage)

**Scope.** I did not write any of the code under review.

- I only read the files under `inputs/`. At the end, all 137 inputs still match `inputs-SHA256SUMS-before.txt`, every shipped checksum list still passes, and no `__pycache__` or `.pyc` exists under `inputs/` (section 7).
- All work ran in `/tmp/claude-0/review14-scratch/` (`S` below). I probed copies in `$S/code/`, each checked against its frozen list first.
- No request went to any SEC/EDGAR host or price endpoint. I never ran:
  - `run_008m_v14.py` against a real data root;
  - `capture_008m.py phase1/phase2` from the command line;
  - the real TLS preflight.

  Capture and runner probes used an in-process stand-in or a server on 127.0.0.1, under `env -i` (no proxy variables), with synthetic User-Agents only.
- No real SEC data or outcome exists. Everything below is synthetic.
- Runtimes: CPython 3.13.18 (NumPy 2.5.3), 3.12.3 and 3.11.18 (no NumPy), on Linux x86_64 with glibc 2.39 and 2 cores. This is not native macOS 3.13.5.
- The Mac Linux-VM handoff was not included. The partial VM result quoted in the brief (82/82, cases digest `870dc976…`) equals mine.

## 1. Verdict: PASS WITH NOTES

The capture tool and the runner are ready for the attended SEC pull, with the caveats below. The validator and 008-O are correct for the data they will most likely see: small issuers that file alone.

But the F1 repair is only partial. v1.4 states a guarantee that later filings can only fail closed, and 008-O's frozen `QUALIFICATION` repeats it into every `results.json`. The guarantee is false when co-registrant filings link two fetched CIKs. Whether that happens is a fact of the captured data, so caveat 1 settles it after the pull and before 008-O runs.

**What holds:**

- **Reproduction.** Every frozen result reproduces exactly:

  | Suite | Result |
  |---|---|
  | 008-M fixtures | 82/82 on all three interpreters; cases digest `870dc976…` |
  | Capture and runner tests | 38/38 on all three |
  | Capture mutants | 33/33, each caught by one of its own checks |
  | Validator mutants | 28/28 on all three |
  | 008-O fixtures | 42 checks on 3.13, and 41 plus the skipped NumPy check on 3.12 and 3.11; cases digest `148bf416…`; 70,518 replayed values |
  | 008-O mutants | 32/32, 10/10 by an intended check |

  Failed-check sets and mutant hashes equal the stored reports. All eight shipped diffs rebuild the new files byte for byte.
- **The named repairs work for the named cases:**
  - The reviewer's S1–S4: S2 and S3 gate in world B, S4 gates in both worlds, and S1 fails closed.
  - The never-known branch is pinned.
  - The six F4 mutants are caught. The forecast mutant is also caught on 3.12 and 3.11 without NumPy.
  - Probes P1–P7 of the previous capture review are all closed.
  - A Phase-2 refusal writes the record. The runner checks the frozen list and records the tool hashes.
- **The R1 known-date rule still holds.** The previous reviewer's random search, run on v1.4, found 0 violations in 784 row comparisons.
- **008-O is still exact:**
  - The previous reviewer's recount of every count and exclusion matches in two worlds.
  - Their independent replay of features, labels and the OLS forecast gives 0 mismatches over 1,334 forecast days.
  - The issuer key built from CIK components is used only by C1 and C9.

**What does not:**

1. **The body-agreement gate does not make the coverage dependence fail closed (N1).** Three paths remain, and I ran all three end to end in 008-O:
   - more later filings push the disputed accession out of the co-registrant's response too, and v1.4 then trades the row exactly as v1.3 did;
   - a co-registrant primary loses its only timing source, so comparators in its window become tradable. This needs no body disagreement at all;
   - the `UNRESOLVED_SOURCE_CONFLICT` exemption lets a conflicting acceptance date decide when another row may be timed.

   All three need an accession that carries two or more fetched CIKs. In 300 random worlds where every filing has one CIK, there were 0 such changes.
2. **Privacy:** the privacy stop misses encoded and cut echoes, and it saves the headers of failed responses (N3).
3. **Ctrl-C after Phase 1 leaves no capture record (N4).**
4. **One coverage edge case can gate the stage needlessly (N5).**
5. **Smaller gaps** in the fixtures and the claims (N2, N6–N8).

**Caveats for the attended pull** (no code change needed):

1. **Before 008-O runs, check the captured data for N1, and commit to this rule now.**
   - Use `metadata-008M.json` (`coverage_by_cik`) and `accessions-008M.csv`. List every accession whose `ciks` hold two or more fetched CIKs.
   - If there is none, N1 cannot occur in this capture, and the md §3a guarantee holds for it.
   - If there is one, report 008-O as gated unless, for every listed accession:
     - every fetched body of its CIKs holds it with equal rows;
     - every such body's coverage reaches its file date.

     No exemption applies.
2. **Keep the User-Agent out of the shell history (N6).** Supply `SEC_UA` with `read -r SEC_UA; export SEC_UA`, not inline as md §6 shows.
   - Before sharing any run file, search the run directories case-insensitively for the e-mail's local part, its domain and each name word.
   - A hit in a `headers` field of `receipts.ndjson` is the N3 case.
3. **Do not interrupt the run.** If it is interrupted after Phase 1 has started, no record is written (N4).
   - Delete nothing.
   - Write down the sha256 of every file under the two run directories and the two output directories.
   - Treat the stage as gated, as the md's recovery rule says.
4. **If the stage gates with `DATA_GATE_SUBMISSIONS_DISAGREE`, it may be N5 rather than a real disagreement.** Before concluding, write down:
   - the listed accessions;
   - both bodies' rows;
   - each body's earliest recent filing date and its `filings.files` range.
5. **Root pins `capture_record_sha256` as soon as it is printed**, as the md says.
6. **Correct the false claims before reporting any 008-O result** (N1, section 4). Until then, quote the correction next to `results.json`, because `QUALIFICATION` says "can only fail closed".

## 2. Findings, most severe first

To avoid a clash with the previous review's F1–F8, my findings are N1–N8.

### N1 (low probability; fails open; the stated guarantee and the shipped QUALIFICATION are false): the body-agreement gate closes S2–S4 but not the mechanism

**Where:**

- `p008m.py:928-944` (`body_disagreements`):
  - a fetched body that does not hold the accession counts only if the accession's date is inside that body's coverage (`:938-939`);
  - rows that are already `UNRESOLVED_SOURCE_CONFLICT` are skipped (`:936`).
- `p008m.py:845-851`: the known date is read from the primary's own smallest-CIK body only. `:879`: timing sources. `:884-897`: found rows and conflicts.
- **Claims:**
  - `protocol-008M-v1.4.md:88` (condition 4): "such a change can only fail closed"; "A row loses a timing source … so it becomes unresolved, outside coverage or untimed"; "the primary itself is then outside its own coverage, so it is not REGULAR";
  - `:122`: "If that is false, the stage gates"; `:18`;
  - `p008o.py:113-115` (`QUALIFICATION`): "that can only fail closed, and a primary outside its own coverage is never traded and blocks no comparator day";
  - `protocol-008O-v1.2.md:15`: "so the remaining dependence fails closed"; `:278`: "fail-closed under §3c".

**Scenarios (run):**

- `adv_f1_residual_worlds.py` builds worlds with the shipped fixture builders and runs the frozen `p008m.py` (plan2, then metadata), on v1.4 and on v1.3.
- `adv_f1_residual_008o.py` runs the same patterns end to end through the frozen `p008o.py`. It uses the null world, seed 801, where 2025-07-02 is a flat comparator day.
- CIKs are a < c. Between worlds, only the start of one CIK's recent response moves, as it would after more later filings by that CIK.

**(a) The disputed accession leaves the co-registrant's response too.** W1 is S2 and W2 is S3, each with a third world B2:

| World | c's recent response starts | v1.3 | v1.4 |
|---|---|---|---|
| W1 A | before P | X `UNRESOLVED_SOURCE_CONFLICT` | same; accepted |
| W1 B (the review's world B) | 2025-04-01 (after P) | X `REGULAR…` | `DATA_GATE_SUBMISSIONS_DISAGREE` |
| W1 B2 | 2025-07-01 (after P and X) | X `REGULAR…` | **X `REGULAR…`; accepted** |
| W2 A / B / B2 | as above | Cx conflict / `ELIGIBLE_ASOF` / `ELIGIBLE_ASOF` | Cx conflict / gate / **`ELIGIBLE_ASOF`; accepted** |

End to end, world S3x: P1 [a] 2025-05-01; P [c] 2025-05-15; Cx [a, c] 2025-07-01, whose row in c's body conflicts.

| World | Result | Comparator trades |
|---|---|---|
| A | Cx not traded | 16 |
| B | DATA GATE | — |
| B2 (c's response starts 2025-07-15) | **Cx traded on 2025-07-02** | 18 |

The gate fires only for a middle amount of later filing by c. With more, v1.4 behaves exactly like v1.3, because the gate sees only bodies that still hold the accession, and the conflicting copy has moved to c's older page.

**(b) A co-registrant primary loses its only timing source, with no disagreement anywhere.** World W3, end to end S4x:

- Q [a, c] 3.02, filed 2025-06-25:
  - a's recent response starts 2025-07-15, so Q is in a's older page;
  - c's body holds Q;
  - c is on the watch list through P [c], filed 2025-05-15.
- Pe [e] filed 2025-05-01; Ce [e], non-3.02, filed 2025-07-01.

| World | Q | Ce | Comparator trades |
|---|---|---|---|
| A (c's response covers P) | `REGULAR…`, traded 2025-06-26; blocks 2025-07-02 | not traded | 16 |
| B (P in c's older page) | `UNKNOWN_OUTSIDE_RECENT_COVERAGE` | **traded 2025-07-02** | 18 |

- v1.3 and v1.4 give the same result: the gate is not involved.
- World A also contradicts `QUALIFICATION`. Q lies outside its own smallest-CIK coverage, yet it is traded and blocks a comparator day.
- The md covers "the primary itself" (P). Q's change is a knock-on of P's lost known status, and it opens comparator days.

**(c) The exemption tolerates a disagreement about a primary's own acceptance date.** World W4, end to end EX:

- P0 [d, a] 3.02 2025-05-01, whose smallest CIK is d; Pb [b] 3.02 2025-05-15.
- X [a, b] 3.02, filed 2025-06-30. a's body says it was accepted 2025-06-30 12:00; b's body says 2025-07-03 12:00.
- R [a], non-3.02, filed 2025-07-01.

What happens:

- X is `UNRESOLVED_SOURCE_CONFLICT`, so the gate skips it.
- X's known date comes from a's body only (06-30). That puts a on the watch list, so R is timed and `ELIGIBLE_ASOF`, and **008-O trades R on 2025-07-02** (17 comparator trades).
- With the two bodies swapped, R is `UNRESOLVED_NOT_FETCHED` and is not traded (16).
- Under b's date, X was not in EDGAR when R was decided. v1.3 behaves the same.

**Random search** (`adv_f1_coverage_random.py`):

- It calls the frozen `resolve()` and `body_disagreements()` in-process, on structures shaped exactly as `metadata_stage()` builds them.
- Each world has 4 CIKs and 10–16 filings. Some CIKs' recent responses already start inside the window.
- Each fetched CIK's recent response is then moved later, to every file date in turn. Every row is compared with the earlier capture, and each cut with the cut before it.

| Setting | Worlds | Row comparisons | Fail-open trades | Lost blockers | Gates lifted by more later filings |
|---|---|---|---|---|---|
| Disagreeing body on 22 % of co-registrant rows, lacking body on 6 % (seeds 4101, 7919) | 600 | 60,643 | 196 | 87 | 132 |
| No disagreement at all (same seeds) | 600 | 103,164 | **0** | **187** | 0 |
| Single-CIK filings only (seed 4101) | 300 | 38,251 | 0 | 0 | 0 |
| Candidate repair below, with and without disagreements | 1,200 | 18,474 | 0 | 0 | 0 |

- A fail-open trade is a row that is not tradable in the earlier capture and is tradable in the later one, with the stage accepted in both.
- A lost blocker is a `REGULAR` primary that becomes unresolved although its own coverage did not change, so it stops blocking comparator days in 008-O.
- Most fail-open trades are path (a). Ten are cascades of it: a conflicted primary becomes `REGULAR`, and later comparators become `ELIGIBLE_ASOF`.
- In 34 worlds with a conflicted primary, the exemption check found no opened row. The generator rarely builds W4's shape, which W4 shows directly.

**Why it matters:**

- Later filings, most of them made after the affected rows' decisions, still change what 008-O trades in the fail-open direction. v1.4 set out to prevent exactly this, and the frozen `QUALIFICATION` text says it did.
- **When it can happen:**
  - every path needs an accession whose CIKs include two fetched CIKs (smallest CIKs of primaries), that is, a co-filing between two SOL-treasury primary issuers;
  - one of them must be a heavy filer, with more than 1,000 filings after the event;
  - paths (a) and (c) also need a body disagreement, which md §3c assumes real EDGAR never has. Path (b) needs none.
- For small issuers that file alone, this is moot, and caveat 1 checks it exactly.
- Path (b) adds comparator trades that start inside a resolved primary's drift window. That probably makes C5 harder to pass, not easier, but it is contamination, not protection.

**Smallest repair:**

- **Make §3c monotone and drop the exemption.** The stage also gates when an accession with two or more fetched bodies among its CIKs lies outside the coverage of one of them, and it gates on every disagreement, with no exemption.
  - The check stays stage-wide and selects no rows.
  - More later filings can only add such accessions.
  - In the random search (last row above), it leaves 0 fail-open trades, 0 lost blockers and 0 lifted gates.
  - Its cost: in my co-registrant-heavy worlds it gates much more often. 69–144 of 300 earliest captures are accepted, against 195–293 without it. On real data it fires only if such co-filings exist.
- **For (c) alone:** treat a primary whose bodies disagree as never known. That mutant passes all 82 frozen checks and closes W4 (`adv_mutants_008m_v14.py`, `adv_f1_residual_worlds.repair-conflicted-never-known.out.json`).
- **Otherwise:** keep the code, correct the claims listed under "Where", and use caveat 1.

### N2 (verification gap): the fixtures pin only acceptance-time disagreements

- **Where:** `test_p008m.py` S2 and S3 use `conflict_acc` only. `p008m.py:940`. md `:115` says the gate compares "filing date, acceptance time, form, items or primary document".
- **Scenario (run; `adv_mutants_008m_v14.py`).** The mutant `gate_compares_acceptance_only` compares `x['acceptance_raw']` in place of the canonical row. It passes all 82 checks. The other gate mutants are caught:

  | Mutant | Caught by |
  |---|---|
  | coverage ignored | 3 checks |
  | every unresolved row exempt | S4 |
  | comparators skipped | S2/S3 |
  | exemption removed | 15 checks |
- **Why it matters:** a weaker gate would go unnoticed.
- **Smallest repair:** add one fixture each in which co-registrant bodies differ only in form, items, filing date or primary document. Each must gate.

### N3 (low; privacy): encoded and cut echoes are written, and failed responses keep their headers

- **Where:**
  - `capture_008m.py:126-131`: the needles are the exact User-Agent and the exact address.
  - `:279-290`: every response's `headers`, failed or not, go into `receipts.ndjson`.
  - `p008m.py:303-324` never reads them.
- **Claims:** md `:19`, `:143`, `:150-152`; the plan's `privacy`; the docstring `:15-16` and `:24-26`.

**Scenarios (run; `adv_capture14.py`).** The real `capture()` ran against 127.0.0.1 with the synthetic User-Agent `Synthetic Probe synthetic.probe@example.invalid`.

| Case | Response | Stop reason | Found on disk (case-insensitive) |
|---|---|---|---|
| E1 | 200; header = the User-Agent, percent-encoded | `COMPLETED` | `synthetic.probe%40…` in `receipts.ndjson` |
| E2 | 200; JSON body with the address written `synthetic.probe@…` | `COMPLETED` | in `raw/00.body` |
| E3 | 200; header with `&#64;` for `@` | `COMPLETED` | in `receipts.ndjson` |
| E5 | 403; header = the User-Agent, percent-encoded | `FAILED: HTTP 403` | in `receipts.ndjson` (body dropped, headers kept) |
| E6 | 200; header = the User-Agent cut after 28 characters | `COMPLETED` | name and `synthetic.pr` |
| E7 | 200; header = the User-Agent in base64 | `COMPLETED` | the base64 form |
| E8 | 200; header `synthetic.probe at example.invalid` | `COMPLETED` | the local part |
| E4, E9, E10 (controls) | the bare address in a 403 header, a 200 body, a status reason | privacy stop / `HTTP 404` | nothing |

After a privacy stop, `received_bytes` is 0 (E4, E9). md `:152` says it "records what arrived".

**Why it matters:**

- It needs a server or proxy that reflects the User-Agent in an encoded or cut form, which is unlikely for SEC hosts.
- These forms still identify the operator, and the md's stated limit names only the name words.
- Saving headers buys nothing: the validator never reads them.

**Smallest repair:**

- Save no response headers, or only `content-type`, `content-length` and `date`. Dropping failed responses' headers passes all 38 frozen checks (`adv_mutants_capture_v14.py`).
- Make the address's local part a needle in headers and in error text.
- For this pull, use caveat 2.

### N4 (low; operational; fails closed): Ctrl-C or a signal after Phase 1 leaves no capture record

- **Where:**
  - `run_008m_v14.py:114`: the Phase-1 call is outside any handler.
  - `:132-135`: `except Exception` lets `KeyboardInterrupt` and `SystemExit` through.
  - There are no signal handlers.
- **Claims:** md `:21`, `:157` and `:183` ("on every exit once Phase 1 has started"); the runner docstring `:9-10`.
- **Scenario (run; `adv_capture14.py`).** A stand-in `run` writes the Phase-1 run directory with one receipt, standing for one spent GET.
  - A `KeyboardInterrupt` comes during Phase 1, or during plan2.
  - In both cases `pipeline()` raises and no record exists.
  - The shipped tests cover only a `RuntimeError` crash: the mutant `runner_record_on_runtimeerror_only` passes all 38 checks.
- **Why it matters:**
  - An attended operator is the most likely person to press Ctrl-C.
  - Then GETs are spent with no record: the previous F5 situation.
  - 008-O gates at A2, so this fails closed.
- **Smallest repair:**
  - From the Phase-1 call on, use `try/finally` (or `except BaseException`), and write the record whenever the Phase-1 run directory exists.
  - Make SIGTERM and SIGHUP raise `SystemExit`.
  - Catching `BaseException` in `steps()` passes all 38 frozen checks.

### N5 (low; can block the stage needlessly): the coverage boundary is the earliest filing date in the recent response

- **Where:** `p008m.py:1047-1048` (`recent_min_filing_date`), used at `:887` and `:938-939`. `filings.files[*].filingTo` is not used.
- **Scenario (run; W5 in `adv_f1_residual_worlds.py`):**
  - c's recent response starts 2025-07-01, but it holds one 13(b)-style row: filing date 2025-06-20, accepted 2025-07-01.
  - Y [a, c] non-3.02, filed 2025-06-25, is in c's older page and in a's recent response.

  | | v1.3 | v1.4 |
  |---|---|---|
  | With that row | accepted; Y `ELIGIBLE_ASOF` | `DATA_GATE_SUBMISSIONS_DISAGREE` |
  | Without it | accepted | accepted |
- **Why it matters:**
  - md §3b does not document whether the split between the recent response and the older pages follows filing date or acceptance order.
  - The same boundary decided `NOT_FOUND` in v1.3 for one row only. v1.4 turns it into a stage gate.
  - Under the recovery rule, a gate after Phase 1 is final for v1.4, so a needless gate costs the whole pull.
  - It needs a co-filing between two primary issuers near one issuer's response boundary, which is very unlikely.
- **Smallest repair:** treat a date on or before the latest `filingTo` in `filings.files` as outside coverage, for the gate and for `NOT_FOUND` alike. For this pull, use caveat 4.

### N6 (note; privacy, outside the tools): the documented command writes the User-Agent into the shell history

- **Where:** md `:172`, the plan's `validator_commands` and the runner's usage line all give the inline form `SEC_UA='…' python … run_008m_v14.py`.
- **Why it matters:** with default zsh settings on macOS, that line, e-mail address included, is saved to `$HOME/.zsh_history`. The tools never write the User-Agent, but it still reaches disk.
- **Repair:** caveat 2.

### N7 (verification gaps found with extra mutants; the frozen code is right today)

| Mutant | Target | Frozen suite |
|---|---|---|
| `gate_compares_acceptance_only` | p008m | **survives** (N2) |
| `conflicted_primary_never_known` (N1c repair) | p008m | passes all 82, as a repair should |
| `momentum_window_6_days` | p008o | **survives.** The exact replay and the NumPy check both take `sol_mom7`/`btc_mom7` from `decisions.csv`, and nothing recomputes them from `aligned_daily_table.csv`. The previous review's independent replay does, and the frozen code passes it (0 mismatches). |
| `runner_pin_unchecked_at_A2` | p008o | survives: no gate case swaps the runner. B0 still compares the record's runner hash. |
| `record_protocol_unchecked` | p008o | survives; harmless, because the other record fields catch an older record |
| `decision_window_unchecked` | p008o | survives; harmless, because 008-M's file window bounds every decision |
| `feature_entry_candle_lookahead` (1 h look-ahead) | p008o | caught by `causality` |
| `comparator_window_13_days` | p008o | caught by the signal check |
| `component_root_not_smallest` | p008o | caught (3 checks) |
| `runner_list_checks_required_only` | runner | survives: the fixture list holds only the five required files. The frozen runner does refuse a changed, listed file outside them (`adv_capture14.py`). |
| `runner_record_on_runtimeerror_only` | runner | survives (N4) |
| `ua_line_allows_tab` | capture | survives; harmless |
| `echoes_ignores_headers` | capture | caught (3 checks) |
| `REPAIR_failed_response_headers_dropped`, `REPAIR_runner_record_on_any_exit` | capture, runner | pass all 38, as repairs should |

**Smallest repairs:**

- In `replay_case`, recompute both momenta from `sol_F_close_2300` and `btc_close_day` at T−1 and T−8, and `r14` from E.
- Add a listed, non-required file to the fixture list and change it.
- Add a `KeyboardInterrupt` stand-in and a swapped-runner gate case.

### N8 (wording)

- **md `:149`** says "no `<>`, `()`, quotes":
  - `ua_ok` accepts `Name < addr >` and `Name ( addr )`, because the brackets are separate words;
  - it also accepts `.probe@…`, `probe..x@…` and `@-example…`, which are not valid addresses.

  This is harmless: the needle is still the exact bare token.
- **md `:158` and the runner docstring** say exit 1 means "a gate, a failed step or a runner error":
  - `METADATA_ACCEPTED_NO_RESOLVED_PRIMARY` and `…_EMPTY_PRIMARY_SET` also exit 1;
  - exit 2 does not show whether a record was written, because both a runner refusal and a Phase-2 refusal (record written) return it.
- **md `:189`** says "All 76 v1.3 checks are kept, with unchanged expectations":
  - one check is renamed (`plan2_receipt_contract_names_v1_3` → `…_this_version`) and now expects the v1.4 plan name;
  - all 87 v1.3 cases have identical summaries.

## 3. Previous findings and caveats: status in v1.4 / v1.2

| Item (previous review) | Status | Evidence |
|---|---|---|
| F1: known status depends on coverage | **Partly fixed** | Previous `adv_r1_coverage_knockon.py` on v1.4: S1 is `ELIGIBLE_ASOF` in A and untimed in B; S2 and S3 are accepted with the conflict in A and gate in B; S4 gates in both. Residual paths (a)–(c): N1. |
| F2: privacy reflections | **Fixed for the reported cases** | Previous `adv_capture13.py` on capture 1.3: P1 is a privacy stop with nothing on disk; `ua_ok` refuses the bracketed User-Agent of P3 and P4; P5 saves nothing. Residual: N3. |
| F3: never-known branch untested | **Fixed** | Check `f3_never_known_primary_changes_no_other_row`; `known_date_falls_back_to_file_date` is caught by 3 checks. Previous `adv_r1_never_known.py`: v1.4 leaves C at `UNRESOLVED_NOT_FETCHED` in both variants; the mutant makes it `ELIGIBLE_ASOF`. |
| F4: schedule, components, exclusions and forecast not pinned | **Fixed** | All six mutants caught on 3.13. On 3.12 and 3.11 (no NumPy), the forecast, T+15, components and exclusions mutants are each caught by their intended check. Previous `adv_008o_counts.py`: every count and exclusion matches in two worlds. `adv_replay_ols_008o.py`: 0 mismatches over 72 trades. Remaining gap: the features (N7). |
| F5: no record after a Phase-2 refusal | **Fixed for that path and for exceptions; not for Ctrl-C or signals** | `runner_phase2_refusal_writes_the_record`; N4 |
| F6: record not anchored; tools not recorded | **Fixed as far as code can go** | The list check runs before Phase 1; the record holds the list and tool hashes; B0 compares them. Adapted `adv_008o_record_v12.py`: R0 (forged runs, record kept) is a MEASUREMENT GATE; R1 (the same forgery with the record rewritten by `write_record`) is accepted, with 31 primaries instead of 32. Only root's external pin catches R1, as the md says. |
| F7: no-late-send check; malformed Content-Length | **Fixed** | P6 fails cleanly and writes `STOPPED.json`; P7 sends nothing |
| F8: wording | **Fixed** | The ASCII body-`cik` rule (`gate_cik_underscored`, `gate_cik_arabic_indic`); the 008-O Status wording; md §5 on late worker results |
| Caveat 1 (bare address; case-insensitive search) | **Enforced in code** | By `ua_ok` and case-insensitive needles. The search is still advised (N3, caveat 2). |
| Caveat 2 (run `shasum` first) | **Fixed** | The runner checks every listed file |
| Caveat 3 (stop after a Phase-2 exit 2 or 3) | **Fixed** | The record is written and the recovery rule is stated |
| Caveat 4 (scan for body disagreements) | **Partly obsolete** | The gate covers visible disagreements only. Replaced by caveat 1 here. |
| Caveat 5 (root pins the record) | **Still manual** | Now a documented step |
| Caveat 6 (run the native fixtures with NumPy) | **Obsolete** | The forecast mutant is caught without NumPy |

## 4. Claims checked

I checked every factual claim in both md files against the code and the results. Everything is true except the items below.

**Not true as written:**

| Claim | Why |
|---|---|
| 008-M `:88` (condition 4): "can only fail closed"; "loses a timing source … becomes unresolved"; "the primary itself … is not REGULAR" | N1 (a)–(c). A row that loses its disagreeing source becomes `REGULAR`. A primary outside its own coverage stays `REGULAR` when a co-registrant timing source holds it (W3 A). |
| 008-M `:122`: "If that is false, the stage gates" | Not for exempt rows, nor once the disagreeing copy is outside a body's coverage (N1) |
| 008-M `:21`, `:157`, `:183`: the record is written "on every exit once Phase 1 has started" | Not after Ctrl-C or a signal (N4) |
| 008-M `:19`, `:143`, `:150-152`; plan `privacy`: the tools never write the User-Agent; `received_bytes` records what arrived | Encoded and cut echoes, the headers of failed responses, and 0 after a privacy stop (N3) |
| 008-M `:149`: "no `<>`, `()`, quotes" | Spaced brackets are accepted (N8) |
| 008-M `:158`: exit 1 means "a gate, a failed step or a runner error" | Accepted statuses without a resolved primary also exit 1 (N8) |
| 008-M `:189`: the v1.3 checks are kept "with unchanged expectations" | One is renamed and points to v1.4 (N8) |
| 008-O `:15`, `:278`; `QUALIFICATION`: "can only fail closed"; "a primary outside its own coverage is never traded and blocks no comparator day" | N1, run end to end (S3x B2, S4x, EX) |

**Verified true** (selection):

- **008-M:**
  - 82 checks over 100 cases, with the 6 new checks as listed; all 87 v1.3 cases have identical summaries.
  - 38 capture checks: the 19 v1.3 checks kept, plus the 19 listed.
  - The calendar: 455 business days, 1,820 edges, minimum margin 5,400 s at 2025-01-02T17:30:00.
  - 28 validator mutants: 27 caught by checks, and `cutoff_treated_as_22h` by a harness error. 33 capture mutants, each caught by one of its own checks.
  - The Phase-1 request digest `93175148…` and the shared capture rule.
  - The F7 and F8 rules as described, including the list check refusing a changed file that is listed but not required.
  - The hard-coded and listed hashes agree.
  - The source contract states zero GETs and no reading (self-reported).
- **008-O:**
  - 17 evidence pins; every one whose file is local matches (both root reviews, all three reviews, the 008 freeze, the 008-M v1.3 and v1.4 freezes, the 008-O v1.1 list).
  - The list pin `2f35c2d3…` and the five hard-coded hashes.
  - 42 checks (the 36 old ones and the 6 named); 20 gate cases.
  - All 33 cases equal v1.1 in decision, criteria, trades, issuers, means, comparators and events. The tally and the failing criteria per world match the table.
  - Overlap shares 11.7–34.7 %, 10.4–29.0 % and 1.3–15.5 %. Supported mean r 13.7–39.2 %.
  - Issuer rules: the smallest-CIK rule differs in 3 cases and the every-CIK rule in 14. The co-filed case goes from 7 issuers to 6, and stays at 7 with primaries only.
  - 761 blocked days. 32 full replays, 70,518 values.
  - Float-OLS agreement: at most 1.1e-14 under the md's floored measure (`adv_forecast_precision.py`).
  - 32 mutants, 10 caught by an intended check.
  - "Every statistic behind C1–C9" is recomputed given the feature columns. The features themselves are taken from the outputs (N7).

**Not verifiable here:**

- the author's GET and documentation counts;
- root writing the pin to `autopilot/runs.ndjson`;
- the Mac Linux-VM handoff;
- native macOS 3.13.5;
- whether real co-registrant bodies agree;
- how EDGAR splits the recent response from the older pages.

## 5. Reproduction

`S=/tmp/claude-0/review14-scratch`. Every run used `-B -I` and `env -i`, on copies in `$S/code/` that I checked against their lists first. Two cores were shared, so wall times under load are longer than the stored ones.

| Command | Result | Wall time |
|---|---|---|
| `sha256sum -c` on the 137-file list and the shipped lists | 137/137; v1.4 21/21; v1.2 11/11; v1.3 14/14; v1.1 10/10. OK before and after. | — |
| `test_p008m.py` on 3.13 / 3.12 / 3.11 | 82/82 on each. Cases sha256 `870dc976…` on all three, equal to the frozen record. Checks, cases, diagnostics, the calendar and the code, plan and inputs hashes equal the stored results. | 11.9 / 11.4 / 10.8 s |
| `test_capture_008m.py` on 3.13 / 3.12 / 3.11 | 38/38 on each; checks and notes identical to the stored file | 43.3 / 43.2 / 43.2 s |
| `mutate_capture_008m.py --jobs 2` on 3.13 | 33/33, each caught by one of its own checks; 0 harness errors; failed-check sets and mutant sha256 equal the stored ones | 781 s |
| `mutate_p008m.py` on 3.13 / 3.12 / 3.11 | 28/28 on each (27 by checks, 1 by harness error); failed-check sets and code sha256 equal the stored ones | 1,030 / 450 / 363 s |
| `test_p008o.py` on 3.13 / 3.12 / 3.11 | 42 checks counted on 3.13; 41 plus the skipped NumPy check on 3.12 and 3.11. Cases sha256 `148bf416…` on all three. Check entries equal the stored ones, apart from the skipped NumPy check. | 62.1 / 63.3 / 59.8 s |
| `mutate_p008o.py --jobs 2` on 3.13 | 32/32 killed; the control passes; 10/10 by an intended check; equal to the stored report | 1,218 s; the work directory peaked at 6.9 GB (the brief estimated 5 GB) |
| `mutate_p008o.py --only` the forecast, T+15, components and exclusions mutants, on 3.12 / 3.11 | 4/4 killed on each, each by its intended check; the control passes. `yhat_without_btc_term` fails only `independent_replay_every_case`. | 238 / 175 s |
| The eight shipped diffs | Each rebuilds the new file byte for byte from the previous version | — |

`cmp_reproduction.py` holds every comparison in `cmp_reproduction.out.json`. The raw result files and timing logs are in `adv/scripts/reproduction/`.

## 6. Adversarial scripts

The scripts are in `$S/adv/scripts/`, with their outputs next to them. I copied the previous reviewer's scripts unchanged to `$S/adv/scripts/prev/` and re-ran them against v1.4 / v1.2. One was adapted, and is marked.

My scratch copy of `protocol-008-original/` keeps only `p008.py` and `test_p008.py`. Three preserved files of that input folder, and one root review, carry the operator's macOS home path, so I deleted my copies of them. The v1.4 and v1.2 folders contain no home path and no name.

| Script | Question | Output |
|---|---|---|
| `adv_f1_residual_worlds.py` | N1 (a)–(c) and N5 in full 008-M worlds, on v1.4 and v1.3 | `adv_f1_residual_worlds.v14.out.json`, `….v13.out.json`, `….repair-conflicted-never-known.out.json` |
| `adv_f1_residual_008o.py` | N1 end to end: does 008-O v1.2 trade the row? | `adv_f1_residual_008o.out.json` |
| `adv_f1_coverage_random.py` | N1 random search (fail-open trades, lost blockers, lifted gates), plus the no-disagreement, single-CIK and repair variants | `adv_f1_coverage_random.v14.seed4101.out.json`, `….v14.seed7919…`, `….v14.noconflict.seed*…`, `….v14.single_cik.seed4101…`, `adv_f1_coverage_random.repair.*.out.json` |
| `adv_mutants_008m_v14.py` | N2: which details of the gate do the fixtures pin? Is the N1c repair compatible? | `adv_mutants_008m_v14.out.json` |
| `adv_capture14.py` | N3, N4, N8: encoded and cut echoes, User-Agent shapes, Ctrl-C after Phase 1, the list check | `adv_capture14.out.json` |
| `adv_mutants_capture_v14.py` | N7: capture and runner gaps, and the cost of the N3/N4 repairs | `adv_mutants_capture_v14.out.json` |
| `adv_mutants_008o_v12.py` | N7: record protocol, runner pin, feature definition and look-ahead, clear window, component key, decision window | `adv_mutants_008o_v12.out.json` |
| `adv_008o_record_v12.py` (adapted from `prev/adv_008o_record.py`: v1.4 inputs name, `write_record` step) | F6 retest | `adv_008o_record_v12.out.json` |
| `adv_forecast_precision.py` | Does the md's "about 1e-14" hold? | `adv_forecast_precision.out.json` |
| `cmp_reproduction.py` | Do all reproduced results equal the stored files and the frozen records? | `cmp_reproduction.out.json` |
| `prev/adv_r1_coverage_knockon.py` | F1 retest (S1–S4) | `prev/adv_r1_coverage_knockon.v14.out.json` |
| `prev/adv_r1_never_known.py` | F3 retest, with the fallback mutant in `$S/code/mut-fallback-v14/` | `prev/adv_r1_never_known.v14.out.json` |
| `prev/adv_capture13.py` | F2 and F7 retest (P1–P7) | `prev/adv_capture13.v14.out.json` |
| `prev/adv_008o_counts.py` | F4 retest: recount every count and exclusion | `prev/adv_008o_counts.v12.out.json` |
| `prev/adv_replay_ols_008o.py` | F4 retest: exact replay of features, labels and the forecast | `prev/adv_replay_ols_008o.v12.out.json` |
| `prev/adv_r1_known_date_random.py` | R1 regression on v1.4 (40 worlds, seed 1301): 0 violations in 784 row comparisons, 164 of them on tradable rows. 12 of the 40 full worlds now stop at `DATA_GATE_SUBMISSIONS_DISAGREE`, because that generator plants disagreements. | `prev/adv_r1_known_date_random.v14.seed1301.40.out.json` |

## 7. Integrity of the inputs at the end

| Check | Result |
|---|---|
| `sha256sum -c inputs-SHA256SUMS-before.txt` | 137/137 OK |
| Files under `inputs/` | 137; none is newer than the before-list |
| `__pycache__` or `.pyc` under `inputs/` | none |
| `protocol-008M-v1.4.sha256` / `protocol-008O-v1.2.sha256` | 21/21 / 11/11 OK |
| `protocol-008M-v1.3.sha256` / `protocol-008O-v1.1.sha256` | 14/14 / 10/10 OK |
| Previous review's `SHA256SUMS` | 56/56 OK |
| `protocol-008-original` against `protocol-008.frozen.json` | 5/5 local files match |

I deleted only my own scratch work directories, after reading their results. The disk never ran low: at least 21 GB stayed free.
