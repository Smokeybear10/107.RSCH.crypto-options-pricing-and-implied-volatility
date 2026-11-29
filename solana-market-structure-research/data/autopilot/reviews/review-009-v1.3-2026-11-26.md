**REPAIR REQUIRED**

# Independent review of Protocol 009 v1.3 ("SOL staked carry")

Reviewer: a fresh agent doing an adversarial review before any real outcome is computed. I did not write the protocol.

**What I read.**
- The frozen folder `/home/claude/work/p009v13_final`, through a byte-identical copy in `copy/`.
- The v1.2, v1.1 and v1.0 reviews, and the v1.2 reviewer's demonstration scripts.
- Public documentation only, no data host:
  - Coinbase Derivatives' market-hours page, which gives the trading-date rule for 24x7 products;
  - the funding-rate API reference;
  - Jito's stake-pool API page;
  - one web search to find the market-hours page.

**What I did not do.** I sent no request to a data host and read no real data. All scripts and outputs are in `/home/claude/work/review009v13`. The frozen folder is unchanged: the list re-checks OK at the end.

**How the demonstrations work.** Every demonstration runs synthetic worlds from the frozen generator through the real `capture_009.py`, on the frozen fake network and clock, and then the real `p009.py analyze`. A few instead call the frozen pure functions directly. Synthetic numbers show how the rules behave. They say nothing about real SOL carry.

**Why REPAIR REQUIRED.** Two of the v1.2 repairs bring in new fail-closed defects on the venue's documented format. Both can change the decision, and the first is shown end to end.
- **F1 (High). The US window's last 26 hours sit in a session date that is never requested.**
  - Coinbase Derivatives documents that for 24x7 products, Friday 5:00 PM CT to Monday 3:59 PM CT clears as **Monday**. Saturday and Sunday have no trading date.
  - The window ends Sunday 2026-11-01 00:00 UTC. So the hours from Friday 2026-10-30 22:00 UTC to Saturday 23:00 UTC belong to Monday **2026-11-02**.
  - `plan2()` stops at `session_date_last` = 2026-11-01.
  - The new per-day rule (≥ 12 funded hours on every UTC day, the F2(b) repair) then fails the US gate on 2026-10-31.
  - The frozen `pass` world goes from **PROVISIONALLY SUPPORTED** to **INCOMPLETE (US venue unverified)**, and the capture still exits 0. Moving `session_date_last` to 2026-11-04 restores the result.
- **F2 (Medium). Weekend and holiday dates must be HTTP 200 JSON arrays.**
  - The F2(a) repair requires every calendar date from the window start minus 2 days to return a 200 JSON array. The venue has no trading date for Saturdays, Sundays or holidays.
  - If the endpoint answers such a date with its one documented error (400), 124 weekend dates fail the gate, even after the F1 repair.
- **F3 (Low–Medium). The cash and missing-hour bounds are never combined.** Under the FRED fallback the corner (0% cash, missing hours at +A) is never evaluated. A C8 that is true only there is reported false: the result is NOT SUPPORTED, where §8's own rules give INCOMPLETE (shown end to end). It cannot produce a false pass.
- **F4 (Low).** The C9 half of the missing-hour fill and the choice of A (1st/99th percentiles, both tails) are unpinned. Three reviewer mutants survive.

**What is otherwise in order.**
- The v1.2 F1 repair (inputs manifest) is complete.
- N1, N2, N3 and N8 are complete.
- Every v1.2 demonstration now behaves correctly (§2).
- The sign/unit check is unchanged, and it still never passes a wrong sign or a ×8, ×12, ×24 or ×100 unit. That includes the API's 6-decimal rates (`premium_rounding.py`).

## 1. Reproduction

| Item | Result |
|---|---|
| `sha256sum -c protocol-009-v1.3.sha256` (frozen folder and copy) | 10/10 OK |
| sha256 of the list file | `82fc9ce48b5e575f761e0647c9e43f2cab4ec3e0987d70f484cf7925bd79ca68`, as expected |
| Consistency of §13, `frozen.json` `files_sha256`, `CAPTURE_SHA256` in `p009.py`, `plan_sha256` in the inputs, the fixture record's tool hashes | all consistent (`p009.py` 8081c49c…, `capture_009.py` 4a955075…, plan f2912654…, inputs 67a22ea8…) |
| CPython 3.13.18: `python3.13 -B -I test_p009.py --protocol-dir <copy> --work <new> --out <json>` | 625/625 pass, 136 s, cases digest `53c15a0641e74b0227f7e117cd3208f19b26865c2db55ee39e4cddcf69c3421f` |
| CPython 3.12.3 | 625/625 pass, 152 s, same digest |
| CPython 3.11.18 | 625/625 pass, 145 s, same digest |
| Frozen record (`synthetic-tests-009-v1.3-001.json`, `frozen.json` `fixtures`) | same digest, 625 checks, 84 worlds |
| End of review | frozen folder unchanged; list re-checked OK; work directories deleted (review folder < 1 MB) |

- Outputs are in `runs/` (`r313.json`, `r312.json`, `r311.json`, each with a log).
- I ran 3.12 and 3.11 at the same time, as allowed.
- I did not run `mutate_p009.py` in full. I scored 5 mutants with its frozen `score()` (§6).

**Demonstration scripts** (all in `/home/claude/work/review009v13/demos/`; each writes the JSON of the same name):

| Script | What it shows |
|---|---|
| `harness.py` | shared helpers: the frozen generator, fake network and analysis from the copy |
| `session_dates.py` | **F1, F2**: the venue's documented trading-date grouping. (a) Weekend dates return `[]`. (b) Weekend dates return 400. (c) The plan extended to 2026-11-04 |
| `cash_fill_corner.py` | **F3**: C8 at all six cash × fill corners, recomputed with the frozen engine and matching p009 to 1e-12 |
| `reviewer_mutants_v13.py`, `score_one.py` | **F4**, N2: reviewer mutants scored by the frozen `mutate_p009.score` |
| `rerun_v12_inputs_swap.py` | the v1.2 F1 demo re-run on v1.3 |
| `rerun_v12_missing_days_bias.py` | the v1.2 F2 demo re-run on v1.3 |
| `rerun_v12_gateA_crash_v12.py` | the v1.2 N2 demo re-run on v1.3 |
| `rerun_v12_proxy_port.py` | the v1.2 N1 demo re-run on v1.3 |
| `rerun_v12_phase2_setup_interrupt.py` | v1.2 N3 re-run. I changed it to send two real SIGHUPs inside the set-up, because v1.3 blocks signals there and an exception raised from `open()` would not model a signal |
| `premium_rounding.py` | the sign/unit check with 6-decimal published rates and tick-rounded marks, built with the v1.2 reviewer's venue-formula generator |
| `budget_30_timeouts.py` | §9's budget claims: 30 recovered 60 s timeouts in Phase 1 and 40 recovered 30 s timeouts in Phase 2 |
| `kobe_prelaunch_window.py` | N1: an unused pre-launch Jito window can end v1.3 |

## 2. The v1.2 findings and their repairs

| v1.2 finding | Repair in v1.3 | Judgement |
|---|---|---|
| F1: inputs manifest never verified | p009.py:696-697: the base name must be `protocol-009-v1.3-inputs.json`, named in the verified list with the same sha256 | **Complete.** The v1.2 `inputs_swap` demo re-run: the frozen manifest gives NOT SUPPORTED. An in-place edit, a second manifest in the frozen folder and a manifest in a copy all give **INCOMPLETE (A)** (previously two of them gave PROVISIONALLY SUPPORTED). A byte-identical folder copy elsewhere still needs the same list pin, so it pins the same inputs. |
| F2: missing US hours paid zero | (a) every session date from u0 − 2 d must be a 200 JSON array (p009.py:1225-1240); (b) ≥ 12 funded hours on every UTC day (1256-1276); (c) C8/C9 re-run with missing hours at ±A (1310-1334) | **Complete for the v1.2 scenario, partial as a rule.** The v1.2 `missing_days_bias` re-run: complete gives NOT SUPPORTED; with 38 dates returning 500 it gives **INCOMPLETE**: 37 of those dates fall from u0 − 2 d, and they leave 37 thin days. But (a) and (b) introduce new F1/F2 under the venue's documented trading dates. (c) omits the (0%, +A) corner under the fallback (new F3), and its C9 half and percentile are unpinned (F4). |
| F3: venue margin replay silently empty | `venue_margin`: (0, 1) is a fraction and [1, 100] a percent; anything else is reported raw and the replay skipped (§3, §4, `QUALIFICATION`) | **Complete**, as the v1.2 reviewer's second option ("say plainly"). A residual ambiguity is in N5. |
| N1: portless proxy on :80 | `u.port or 443` | **Complete.** Re-run: urllib and the preflight both connect to `proxy.invalid:443`, and to `:3128` when given. |
| N2: numeric `files_sha256` crash | gate-A problem | **Complete.** Re-run: 5, true, "x" and [] all give INCOMPLETE (A), and so do a STOPPED list or a string `reads`. |
| N3: signal windows before `try:` | `_block()` before the folder set-up, `_restore()` inside `try:` | **Complete.** Re-run with two real SIGHUPs during the Phase-2 set-up: STOPPED and the record are written, gate A passes, NOT SUPPORTED, as with a Ctrl-C at the first GET. Small residual: `plan2-001/` is created unblocked, which is harmless because it is inside `try:`. |
| N4: sign/unit residuals and who pays | §3, §11, `QUALIFICATION` | **Complete** (stated). |
| N5: SOL file validated in full | §6.B | **Complete** (stated). |
| N6: caps checked between requests | §9 | **Complete** (stated). `budget_30_timeouts.py`: 30 recovered 60 s timeouts complete Phase 1 in 2,067 s (cap 4,000); 40 recovered 30 s timeouts complete Phase 2 in 1,664 s (cap 3,600); exit 0. |
| N7: exit after a signal | §9 | **Complete.** |
| N8: 5.60% not an upper bound | 6.00% | **Complete.** |
| N9: §2 on C8/C9 exposure | §2, `QUALIFICATION` | **Complete.** |
| N10: "all 14" mutants | §12 | **Complete.** |
| N11: accepted one-shot risks | §3 | **Complete.** |
| N12: test gaps and 7 reviewer mutants | unit tests and worlds added; mutants in `mutate_p009.py` | **Complete in substance.** §12 says the level-check threshold is caught by a "unit test, no crash". The frozen mutation record and my re-score show `premium_level_t_50` is still caught only by a **harness error**: a `TypeError` at test_p009.py:1082-1083 (N2). |

## 3. New findings (ranked by severity)

### F1 (High; fail-closed on the venue's documented format; can change the decision). The last 26 hours of the US window fall in an unrequested trading date, and the per-day rule fails the gate

**Where.**
- `capture-plan-009.json:1173`: `"session_date_last": "2026-11-01"`.
- p009.py:624-629: `plan2` requests every calendar day up to min(last session, 2026-11-01).
- p009.py:1256-1260 and 1275-1276: the per-day rule.
- md:182, 191 (§6.US).
- test_p009.py:242-268: the fixture gives every calendar date D the hours D−2h .. D+21h UTC, which is not the venue's rule.

**What.**
- Coinbase Derivatives' market-hours page gives the cleared dates for 24x7 products:
  - **Monday:** Friday 5:00 PM CT to Monday 3:59 PM CT.
  - **Tuesday to Friday:** the previous day 4:00 PM CT to 3:59 PM CT.
  - "Trades executed Friday after 5:00 PM CT through Sunday will be recorded with a Monday trading date."
  - A holiday clears on the next trading day.
  - There is a weekly closure on Friday from 4:00 to 4:50 PM CT.
- The funding endpoint is keyed by `trading_session_date` and documents nothing more. Its natural reading is this cleared date.
- T1 = 2026-11-01 00:00 UTC is a Sunday. The window's last 26 hours, Friday 2026-10-30 22:00 UTC (5:00 PM CDT) to Saturday 2026-10-31 23:00 UTC, therefore clear as **Monday 2026-11-02**. `plan2` never requests that date.
- 2026-10-31 then has no funded hour, so the US gate fails ("1 UTC days have fewer than 12 hours with funding (first 2026-10-31)").
- In v1.2 the same 26-hour tail passed the 72 h run rule. The v1.3 per-day rule makes it fatal.
- The pre-window side got a 2-day buffer; the end got none.

**Demonstration** (`session_dates.py`). The frozen `pass` world, with funding events grouped by the documented cleared-date table (America/Chicago, no holidays):

| World | Capture exit | Requests | Funded / window hours | US gate | Decision |
|---|---|---|---|---|---|
| 0: frozen generator (control) | 0 | 441 | 10,223 / 10,223 | pass | **PROVISIONALLY SUPPORTED** |
| a: documented dates, Saturday/Sunday dates return `[]` | **0** | 441 | 10,136 / 10,223 | **fail**: 2026-10-31 has 0 funded hours | **INCOMPLETE (US venue unverified)** |
| b: documented dates, Saturday/Sunday dates return 400 | 3 | 441 (126 non-200) | 10,136 / 10,223 | fail: 124 dates from 2025-08-30 not arrays, plus 2026-10-31 thin | INCOMPLETE (US venue unverified) |
| c: as (a), with `session_date_last` = 2026-11-04 | 0 | 444 | 10,162 / 10,223 (the 61 missing are the weekly closures) | pass; the ±A fill leaves C8/C9 unchanged | **PROVISIONALLY SUPPORTED** |

The script also prints each hour's cleared date:
- 2026-10-30 20:00 UTC clears as 2026-10-30;
- 2026-10-30 22:00, 2026-10-31 12:00 and 2026-10-31 23:00 UTC clear as 2026-11-02.

**Can it change the decision?** Yes.
- Any outcome that rests on C8 or C9 becomes INCOMPLETE: PROVISIONALLY SUPPORTED, or NOT SUPPORTED from C8/C9 alone.
- §9 makes a stage that gates final for v1.3, and in (a) the capture even reports success (exit 0).
- Only a false C1–C7, which is largely computable from exposed data (§2), could still decide.
- It does not fail open.

**Likelihood.** It depends on whether the endpoint's `trading_session_date` is the cleared date. The parameter's name, the venue's own vocabulary and the "trading date" wording suggest it is. If it were the UTC date of `event_time`, the frozen plan would work. One cannot tell before the one-shot capture, and requesting three more dates costs nothing (out-of-window events are already ignored).

**Minimal repair.**
- Request session dates through the cleared date of T1 − 1 h plus a holiday margin, for example `session_date_last` = 2026-11-04.
- State the session-date assumption in §3 and §6.
- Make the fixture generator group events by the documented cleared-date table: a roll at 4:00 PM CT, Friday 5:00 PM to Monday, a holiday to the next trading day, and the Friday closure.
- Add a world for the window's last weekend.

### F2 (Medium; fail-closed; can change the decision). Every calendar date, weekends and holidays included, must return a 200 JSON array

**Where.**
- p009.py:626-629: one request per calendar day.
- p009.py:1225-1240: `failed_dates` for every date ≥ u0 − 2 d.
- md:185 (§6.US).

**What.**
- Under the documented rule, Saturdays, Sundays and holidays have no trading date.
- The reference documents a single error, `400 "Bad request - invalid parameters"`, and says nothing about a date without a session.
- If the venue answers a non-trading date with an error, 124 weekend dates from 2025-08-30, plus holidays such as 2025-09-01, fail the v1.3 rule. The US gate fails even after the F1 repair (`session_dates.py` (b)).
- v1.2 tolerated such dates, because only coverage counted. The F2(a) repair made them fatal.
- The rule's purpose, preventing a whole day from being lost silently, is already served by the per-day rule: a lost Monday date empties three UTC days.

**Can it change the decision?** Yes, as in F1, if the venue rejects non-trading dates. It is fail-closed, and its likelihood is unknown (a 200 `[]` may be more likely).

**Minimal repair.** Pre-register how a non-trading date is handled. Either request only Monday–Friday dates, or treat a 4xx for a Saturday, Sunday or exchange-holiday date as "no events", relying on the per-day and coverage rules. Keep the array rule for trading dates. Add a fixture.

### F3 (Low–Medium; decision rule incomplete; can change NOT SUPPORTED ↔ INCOMPLETE). Under the cash fallback, the missing-hour fills are never combined with the 0% cash bound

**Where.**
- p009.py:1308-1335: `variants['cash']` is the 0% cash with missing hours paid zero; `variants['fill']` uses the 6.00% cash only.
- md:243 and 245 ("Under the cash fallback, the fills use the 6.00% cash").

**What.**
- Under the fallback, cash is unknown within [0, 6.00%] and missing hours are bounded by [−A, +A]. C8 and C9 rise with funding and fall with cash.
- p009 evaluates four combinations: (6%, 0), (0%, 0), (6%, −A) and (6%, +A). It never evaluates the most favourable one, (0%, +A).
- A C8 or C9 that is false at all four but true at (0%, +A) is reported **false**. The missing hours then decide it at the cash lower bound, which §8 forbids twice: "a missing input must not decide it" and "missing hours must not decide it".
- The reverse cannot happen: the least favourable corner (6%, −A) is evaluated, so there is no false pass.

**Demonstration** (`cash_fill_corner.py`). The `pass` world with:
- FRED blocked (403, so the fallback applies);
- JitoSOL ratio flat from 2025-08-01, so US returns are funding only;
- US funding at `var_rate(6e-6)`;
- 1 hour in 12 without a published rate: 852 missing hours, A = 8e-6, and every per-day and coverage rule passes.

| C8 corner | Annualized excess | Funding / capital | C8 | Evaluated by p009 |
|---|---|---|---|---|
| 6%, zero (main) | −4.22% | 3.48% | false | yes |
| 0%, zero (cash bound) | 1.80% | 3.48% | false | yes |
| 6%, −A | −4.57% | 3.05% | false | yes |
| 6%, +A | −3.86% | 3.91% | false | yes |
| 0%, −A | 1.44% | 3.05% | false | (implied) |
| **0%, +A** | **2.15%** | 3.91% | **true** | **no** |

- p009 decides **NOT SUPPORTED**, with C8 false and C1–C7 true.
- By §8 the decision should be INCOMPLETE: the cash series and the hours without a US funding event decide C8.
- The recomputation matches p009's own four numbers to 1e-12.

**Can it change the decision?** Yes, from INCOMPLETE to NOT SUPPORTED. That needs both FRED missing and missing US hours, and C8 or C9 within the fill swing of its threshold at 0% cash. It is conservative in direction.

**Minimal repair.** Under the fallback, also run the fills at 0% cash, or just the (0%, +A) corner. Name the cause "cash series not retrieved and hours without a US funding event". Add a world like this one.

### F4 (Low; the F2(c) repair is partly unpinned). Three reviewer mutants of the fill rule survive the frozen fixtures

Scored with the frozen `mutate_p009.score` (`reviewer_mutants_v13.py`):

| Mutant | Rule it removes | Result |
|---|---|---|
| `fill_skips_integer_replay_C9` (p009.py:1320, `ff` → `fund_c`) | C9 is re-evaluated with the missing hours filled | **survives** |
| `fill_bound_upper_tail_only` (p009.py:1314) | A uses the lower tail too | **survives** |
| `fill_quantile_25pct` (p009.py:70) | A at the 1st/99th percentile, not the 25th/75th | **survives** |
| `failed_dates_buffer_zero` (p009.py:71) | the 2-day pre-window buffer of the array rule | caught (`us_object_body`) |

**Why the survivors matter.**
- `us_missing_decides` is the only world that exercises the fill, and in it only C8 flips. Its positive, narrow rates make the two tails of A and the percentile choice equivalent.
- A bug that left C9 or a fat negative tail out of the bound would therefore ship. That is the correlated-loss direction F2 was meant to close.

**Minimal repair.** Add a world in which C9 alone flips at −A, and one with a heavy negative tail (|1st percentile| > 99th percentile) where only the two-tailed A flips C8.

## 4. Notes

**N1 (capture-plan-009.json, phase-1 requests 000–001; p009.py:1150-1157; `kobe_prelaunch_window.py`). Two unused Jito windows can end v1.3.**
- The first two Jito windows (2022-10-17 .. 2022-11-16) lie wholly before T0 − 5 d (2022-11-26). Nothing in them is used, yet both must be HTTP 200 with a `ratios` array.
- A pre-inception range answered with 404 gives capture exit 1 and gate B fails. `{"ratios":null}` gives exit 0, but gate B still fails ("no ratios array").
- Both outcomes are final for v1.3.
- Fix: drop the two windows, or gate only windows that overlap [T0 − 5 d, T1].

**N2 (md:372; test_p009.py:1082-1083).** §12 claims the level-check threshold is caught by a "unit test, no crash". `premium_level_t_50` is still caught only by a harness error (`score_one.py`, `premium_level_t_50.json`), as in the frozen mutation record. The first premium unit test indexes a `None` level ratio. The mutant is caught either way, so only the claim is inaccurate.

**N3 (p009.py:813-833; md:165-169).** §6.B applies the running-maximum rule to "Jito entries dated inside [T0 − 5 days, T1]". The code applies it to the hourly as-of path from T0. A fall between two entries before T0, or an entry replaced within the hour, is not checked. The accounting uses only the as-of path, so the result is unaffected. Align the text or the code.

**N4 (capture_009.py:116).** The preflight sends `Proxy-Authorization` whenever the proxy URL has a user name. urllib sends it only when both a user and a password are present. With `http://user@proxy:port`, the preflight can pass while every request gets a 407, which ends v1.3 at the Jito step (exit 1). This is rare. Match urllib (`if u.username and u.password`).

**N5 (p009.py:498-503).** A `short_initial_margin` in [1, 100] is read as a percent. If the field is in USD per contract, a plausible value of $75–250 for a 5-SOL contract at $150–200 would read as 75% or be skipped. This is descriptive only, but the reported replay would mislead. State the assumption next to the raw value.

**N6 (p009.py:1100, 698).** `analyze` reads `--inputs` with `json.load` before gate A, and indexes `cfg['sol']` right after the name and hash check. A malformed or wrong manifest crashes instead of giving INCOMPLETE (A). It fails closed, but §6.A's "never a crash" spirit suggests a gate-A problem.

**N7 (md:245; `session_dates.py` (c)).** The documented weekly closure (Friday 4:00–4:50 PM CT) and the quarterly maintenance windows give about 61 or more missing hours in any real US window. So the ±A fill always runs, and these hours are true zeros treated as unknown. C8/C9 become unresolved within about 0.1%/yr of their thresholds. That is by design and conservative; say so in §8/§11.

**N8 (p009.py:1313-1314).** A comes from the observed hours only. If the venue itself omitted its most extreme hours (at most 12 a day and 10% of the window), the fill would not bound them. The per-day and array rules make this unlikely. It is a residual of v1.2 F2 worth one sentence in §11.

**N9 (p009.py:1158/1315, 1165/1313, 1175/1311).** `analyze` reuses the names `fills` (kline fills, then the fill simulations), `obs` (Jito observations, then US rates) and `missing` (missing candles, then missing US hours). Gate B is filled in before the reuse, so nothing changes today, but it is a maintenance hazard.

**N10 (§3, §5).** Two as-of conventions are assumptions. Kobe's `date` (example `2025-08-15T22:55:06Z`) is undocumented as a snapshot time, and FRED values are used from D + 1 at 00:00 UTC. Each allows at most about a day of look-ahead on slowly moving series, which is negligible.

**N11 (§2, §11).** Add that this review read Coinbase Derivatives' market-hours page (the cleared-date table) and the Jito and funding-rate API pages. Until repaired, §11 should list F1–F3 and N7.

## 5. Economic design (judgement)

- **Costs.**
  - 25 bps per side on both legs is a fair blend: high for the perp's per-contract fees (a few bps on a ~$1,000 nano contract) and low for a taker-only retail JitoSOL leg (spot taker fee plus swap).
  - C4 at 62 bps covers the retail-taker case.
  - Fixed transfer fees are disclosed.
- **Margin policy.**
  - Daily-only rebalancing, liquidation checked on hourly highs, and idle margin cash all lean toward a fail.
  - Instant cash movement between the JitoSOL wallet and the FCM leans toward a pass; it is disclosed as "withdrawal delays".
  - C5 (no liquidation over 47 months) is the main primary risk: from the 0.45 floor, a 16.0% rally within a day liquidates. It is computable from the exposed candles, and §2 says so.
- **Benchmark.**
  - DGS3MO/365 compounded daily and used from D + 1 is slightly conservative.
  - 6.00% is a valid upper bound for the window.
  - The two-bound rule is sound by monotonicity, apart from the missing corner (F3).
- **Binance funding as the primary premium.**
  - C1–C4 and C7 follow almost entirely from public facts: the 0.01%/8 h interest term (about 11%/yr) and about 7% staking, both on 62.5% of equity, against cash of 4–5%. §2 says this plainly and honestly.
  - The informative evidence is C8/C9.
  - With no interest term at the US venue, C8 needs roughly 3–4%/yr of funding on the short notional (a mean premium near 1 bp) to clear 2% over bills. That is a genuine test with low power (14 months, no interval), which is disclosed.
- **Hurdle.** 2%/yr for C2/C8 is reasonable. C9 ≥ 0 at 25% maintenance is lenient. The §4 argument (an initial margin is not a maintenance level; a trader would raise the target) is reasonable, and the 35% replay is reported.
- **Venue-margin variants.** Descriptive only (N5).
- **Tilt.**
  - Toward a pass, all disclosed: C9 at 25%, pre-tax comparison, instant transfers, valuation at the redemption ratio.
  - Toward a fail or INCOMPLETE: F1 and F2 (likely to make C8/C9 unresolved on the real venue, so the protocol would end INCOMPLETE or rest NOT SUPPORTED on exposed data alone), F3, N1, N7, daily-only rebalancing, idle margin, high perp costs.
  - Nothing toward a pass is hidden.
  - The serious risk is that the one informative part (C8/C9) is lost to F1 or F2 in a one-shot capture.
- **§2** is honest and complete; add N11.
- **§11** is adequate on live checks, the later unused window and not-modelled items. It needs F1–F3 and N7.

## 6. Fixtures and mutation design

**Reviewer mutants** (`reviewer_mutants_v13.py`, frozen `score()`):
- 3 of 4 new mutants survive (F4).
- `premium_level_t_50` is caught only by a harness error (N2).
- 11 of the frozen 149 mutants are caught only by harness errors, including `hurdle_zero`, `c8_forced_true` and `fill_bounds_ignored`. Each is caught by a test crashing on a missing key, not by a check that names the rule. A refactor of the test could turn these into survivors.

**Untested behaviours that matter:**
- the venue's documented trading-date grouping: weekend → Monday, a holiday → the next trading day, and the window's last weekend (F1);
- non-trading dates answered with an error (F2);
- the cash × fill corner (F3);
- C9 flipping under the fill; a heavy negative tail; the percentile of A (F4);
- an error or a null `ratios` on the unused pre-launch Jito windows (N1);
- a proxy URL with a user name but no password (N4);
- an integer or USD-like `short_initial_margin` in [1, 100] (N5);
- a malformed manifest (N6).

**Shared conventions.** The reference engine is independent in code but shares the document's conventions: spot notional, staking first, and the fixture's calendar-day sessions. A shared misreading, like F1's session model, therefore survives both.

## 7. Checked and found correct

- **Hourly order (p009.py:891-941).**
  - Staking first, then the open check (M < 25%·Q·P_prev closes at P_prev), then the high check, closing at (M + Q·P_prev)/(1.25·Q) within [P_prev, H], else the mark.
  - Funding strictly inside the window, on the post-liquidation Q at the close.
  - At 00:00, the mark comes before any trade, then the rebalance. 00:00 funding belongs to the month ending there.
- **Liquidation.** 1% penalty plus the perp cost on Q·P_liq; Q = 0; rehedged at the next 00:00. M stays positive for |rate| ≤ 1%. No reachable division by zero.
- **Rebalancing.**
  - Strict band inequalities, the 2% drift rule, and the integer rule (nearest count of J·R versus Q, at least one contract).
  - Costs on |ΔL| and |ΔQ|·P; M = E − L2 − cost.
  - Entry and exit costs as documented. The component identity holds (fixtures < 1e-9).
- **Months and cash.**
  - The first month starts from the capital before costs; the last ends at the exit equity.
  - Cash is Π(1 + DGS3MO/36500) with the value dated D used from D + 1, staleness ≤ 7 days, and x = Ec/Ea − Π.
  - The fallback trigger matches §3: non-200, missing receipt, size cap, or wrong first line (BOM, quotes and spaces stripped).
  - FRED blanks and "." are missing days, and the `DATE` header is accepted.
- **Statistics.**
  - mulberry32 is the reference algorithm, seed 9009; blocks of 6, ceil(n/6) starts with wrap, truncated; indices 250/9749.
  - Halves 23/24; the top-3 drop; the sample sd; drawdown on the daily marks plus the exit equity.
- **Criteria C1–C9 and the decision precedence** match §8. `merge_bounds` and `decide` name each cause. The fill and cash bounds cannot produce a false pass (the worst corner is evaluated).
- **US window.**
  - Start is max(first, 2025-08-01) + 2 d, then the next month start: 2025-09-01, 14 months.
  - Hours lie strictly inside the window. Monthly coverage excludes the u0 hour. Days are UTC with the first day's 23 hours.
  - The bad-entry definition matches §6.US.
  - Phase-2 completion and a receipt per request are required.
- **Sign/unit check.** Unchanged from v1.2, so the v1.2 reviewer's 22-case grid applies unchanged. My 12 cases (`premium_rounding.py`) had rates rounded to 6 decimals as in the API example, marks tick-rounded to 0.01, mean premiums of 0.3–5 bp, a zero-mean wave and negative stretches:
  - the correct unit passed 12/12;
  - a sign flip and ×8, ×12, ×24 and ×100 passed 0/12 each;
  - ×2 passed 2/12 and ×0.5 passed 4/12, by design.
- **Instrument rule and `plan2`.**
  - JSON true or "true"; `\bsol(ana)?\b`; size 5; the earliest date wins; a tie or an unreadable candidate gives no instrument.
  - Date range, 500 cap and URL quoting are correct. `plan2` is deterministic and is reproduced in gate A.
- **Gate A.**
  - The list lines and both pins.
  - The manifest name and its list hash (F1 repair).
  - Input pins and the plan pin.
  - The record's protocol, tool hashes (as an object), list hash and `files_sha256` (as an object).
  - The listing against disk, ignoring Finder files.
  - Receipts against the plan and against their bodies, for both phases.
  - STOPPED reads; plan2 reproduction; READY with a readable list.
  - I found no way for a tampered or partial capture to pass with the chat pin.
- **Gate B.**
  - Jito is validated only in [T0 − 5 d, T1], with the as-of, staleness and running-maximum rules (N3).
  - Binance is validated only inside the window, with the 8 h 05 min gap rule counting the edges.
  - Klines: the CHECKSUM's first token, ms and µs timestamps, an optional header, every row parsed; close and high used; a candle missing from both sources gates.
- **Capture tool.**
  - It refuses before any request (exit 2), creating nothing.
  - The preflight sends no HTTP request to the hosts: TLS with SNI, and through a proxy a CONNECT carrying only the proxy's own credentials. It follows `getproxies()`/`proxy_bypass()`, schemeless proxies as http://, and port 443 (N4 aside).
  - No redirects; one retry on 429, 5xx or a network error within the budgets, after Retry-After clamped to [5, 60] s.
  - Byte, time and consecutive-failure stops; exit codes 0/1/3; a fixed User-Agent with no personal data.
  - Atomic STOPPED, plan2 and record writes; signals blocked from the first signal and during set-up; the record written on every exit.
  - Both retry budgets fit their caps (`budget_30_timeouts.py`).
- **Reproducibility.** Identical digests on 3.11, 3.12 and 3.13. `results.json` carries no machine path, and two runs differ only in `run-info.json`.

Sources consulted (documentation only, no data host):
- [Coinbase Derivatives: market hours (cleared dates for 24x7 products)](https://docs.cdp.coinbase.com/derivatives/introduction/market-hours)
- [Coinbase Derivatives API: historical funding rates](https://docs.cdp.coinbase.com/api-reference/derivatives-api/rest-api/funding-rate/get-historical-funding-rates.md)
- [Jito stake pool API](https://www.jito.network/docs/jitosol/jitosol-liquid-staking/for-developers/stake-pool-api/)
