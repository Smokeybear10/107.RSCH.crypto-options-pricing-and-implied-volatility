**REPAIR REQUIRED**

# Independent review of Protocol 009 v1.4 ("SOL staked carry")

Reviewer: a fresh agent doing an adversarial review before any real outcome is computed. I did not write the protocol.

**What I read.**
- The frozen folder `/home/claude/work/p009v14_final`, through a byte-identical copy in `copy/`.
- The v1.3, v1.2, v1.1 and v1.0 reviews, and the v1.3 and v1.2 reviewers' demonstration scripts.
- Public documentation only, no data host:
  - Coinbase Derivatives' market-hours page (cleared dates for 24x7 products);
  - the funding-rate API reference;
  - the instrument-details API reference (`POST /rest/instruments`), new in this review;
  - Jito's stake-pool API page;
  - two web searches (one to find the instrument page, one for the SOL contract's launch news). I did not look up any funding level.

**What I did not do.** I sent no request to a data host and read no real data. All scripts and outputs are in `/home/claude/work/review009v14`. The frozen folder is unchanged: its list re-checks 10/10 OK at the end.

**How the demonstrations work.** Every demonstration runs synthetic worlds from the frozen generator through the real `capture_009.py`, on the frozen fake network and clock, and then the real `p009.py analyze`. A few instead call the frozen pure functions directly. Synthetic numbers show how the rules behave. They say nothing about real SOL carry.

**Why REPAIR REQUIRED.** Every v1.3 repair is real and complete, and every earlier demonstration now behaves as the document says. But two fail-closed rules remain that can change the decision on plausible real data. Neither can produce a false pass.
- **F1 (Medium). The F2 repair covers only three answers to a non-trading date.**
  - A weekend or holiday date is a date without a session only if it is answered with a 200 JSON array, a 400 or a 404.
  - Common "no rows" answers each end v1.4 INCOMPLETE (US venue unverified), although no trading hour is lost: a 200 `null` (a nil list serialized by Go's `encoding/json`), an empty 200 body, a 204, a 200 error object or a 422.
  - The capture even exits 0 for three of them.
  - The per-day rule already catches a lost trading date, so the extra rule buys no protection. I show the repair on a patched copy.
- **F2 (Low–Medium). An "unverifiable" sign/unit check turns a C8 that is false under every reading into unresolved.**
  - With a small US premium and realistic snapshot noise, neither check is informative, so the US gate fails.
  - The fixtures' own noise (±6 bp) does this at a 0.12 bp mean premium; 14 bp noise does it at 0.36 bp. C8 is false there under the published rate, a flipped sign, percent units and a 12-hour figure alike.
  - Shown end to end: the same world is NOT SUPPORTED with exact marks and INCOMPLETE with noisy marks.
- **F3 (Low).** The `funding_interval_minutes` = 60 rule gates on a field whose documented example is 10. It protects nothing that the hourly-event and sign/unit checks do not already protect.

## 1. Reproduction

| Item | Result |
|---|---|
| `sha256sum -c protocol-009-v1.4.sha256` (frozen folder, copy) | 10/10 OK, at the start and at the end |
| sha256 of the list file | `aeed76d4767064dca18a384199935db39c7efd12720c0398c4c22645a5b3b414`, as expected |
| Consistency of §13, `frozen.json` `files_sha256`, `CAPTURE_SHA256` in `p009.py`, `plan_sha256` in the inputs and the fixture record's tool hashes | consistent (`p009.py` fc183793…, `capture_009.py` 0519755b…, plan d16e7ab9…, inputs bed53a5b…) |
| CPython 3.13.18 (`python3.13 -B -I test_p009.py --protocol-dir <copy> --work <new> --out <json>`) | 825/825 pass, 158 s, cases digest `f26a77aa16e29462f07ca51b447db5f0ebcc3b7f5aad940ddd8059c6e030ba43` |
| CPython 3.12.3 | 825/825 pass, 173 s, same digest |
| CPython 3.11.18 | 825/825 pass, 176 s, same digest |
| Frozen record (`synthetic-tests-009-v1.4-001.json`, `frozen.json` `fixtures`) | same digest, 825 checks, 94 worlds |
| Mutation record | 165 mutants, 165 caught (159 by failed checks, 6 by a harness error), inputs unchanged; not re-run in full |

- Outputs are in `runs/`: `t313.json`, `t312.json` and `t311.json`, each with a log.
- 3.13 and 3.12 ran at the same time; 3.11 ran alone.
- All work directories were deleted afterwards. The review folder is under 1 MB.

**Demonstration scripts** (all in `/home/claude/work/review009v14/demos/`; each writes the JSON and log of the same name):

| Script | What it shows |
|---|---|
| `harness.py` | shared helpers: the frozen generator, fake network and analysis from the copy (adapted from the v1.3 reviewer's) |
| `nontrading_answers.py` | **F1**: non-trading dates answered `[]`, 400, `null`, an empty body, 204, an error object or 422. Also the v1.3 reviewer's own cleared-date model (their `trade_date()`) against v1.4 |
| `f1_repair_check.py` | **F1** repair on a patched copy in the work folder (never the frozen one): non-trading answers pass; a trading date answered `null` or 503 is still gated |
| `low_premium_unverifiable.py` | **F2** end to end: the same world with exact marks and with noisy marks |
| `premium_grid_v14.py` | **F2** and the sign/unit grid: the venue formula with 6-decimal rates, ticks, 8–16 bp snapshot noise, near-zero premia and a closed hour a week |
| `reviewer_mutants_v14.py` | four reviewer mutants, scored with the frozen `mutate_p009.score()` |
| `small_checks.py` | notes N1 (NaN crash), N2 (margin unit) and N3 (Kobe start) |
| `rerun_v13_*.py` | the v1.3 reviewer's demonstrations re-run on v1.4: cash × fill corner, retry budgets and the Kobe first window. Also the v1.2 demonstrations as the v1.3 reviewer ported them: inputs swap, missing days, gate-A crash, proxy port, Phase-2 set-up interrupt |

## 2. The v1.3 findings and their repairs

| v1.3 finding | Repair in v1.4 | Judgement |
|---|---|---|
| F1: the last weekend clears as Monday 2026-11-02, which was never requested | `session_date_last` is 2026-11-04 (plan); the fixture groups events by the documented cleared-date table | **Complete.** `nontrading_answers.py` re-runs the v1.3 reviewer's own model (their `trade_date()`, closure event at Fri 17:00 CT, no holidays) with weekends answered `[]` and 400: both give **PROVISIONALLY SUPPORTED**, with 10,162/10,223 funded hours, no thin day and 444 requests. The fixture's model also checks out against the market-hours page (§7). |
| F2: weekend and holiday dates had to be 200 arrays | 400/404 read as no session (p009.py:72, 1251-1252); exit 0 on those (capture_009.py:359-361) | **Partial.** Complete for 400 and 404 (frozen worlds, and my re-run: 137 no-session dates, the same numbers as pass). Any other "no rows" answer still gates: new **F1**. |
| F3: the (0%, +A) corner never evaluated | `cash_fill` variants (p009.py:1347-1350, 1362-1364); joint cause in `decide` (1067-1077) | **Complete.** `rerun_v13_cash_fill_corner.py` at the v1.3 reviewer's level (`var_rate(6e-6)`): C8 is false at 6% (all fills) and at 0% unfilled, and true only at (0%, +A). The result is now **INCOMPLETE** ("cash series not retrieved and hours without a US funding event together decide C8"), not NOT SUPPORTED. The reconstruction matches p009 to 1e-12. |
| F4: three fill-rule mutants survived | replay of the fill in every world with missing hours; world `us_neg_tail` | **Complete.** In the frozen record, `fill_skips_integer_replay_C9` and `fill_quantile_25pct` are caught by the `pass` replay, `fill_bound_upper_tail_only` by `us_neg_tail`, and `failed_dates_buffer_zero` by `us_object_body`, all by failed checks. |
| N1: unused pre-launch Jito windows | windows start 2022-11-16 (97) | **Complete.** No window lies wholly before T0 − 5 d. Window 000 is now needed: a 404 or a `{"ratios":null}` there gates B, correctly, because no ratio would exist at T0 (`rerun_v13_kobe_prelaunch_window.py`). |
| N2: level-check mutant caught only by a crash | unit test fixed | **Complete.** `premium_level_t_50` is caught by a unit check in the frozen record. The lower boundary is still unpinned (§6, `level_t_min_2`). |
| N3: running-maximum text | §6.B | **Complete.** |
| N4: proxy user without password | `u.username and u.password` (capture_009.py:118) | **Complete** (capture test). |
| N5: margin unit | stated in `QUALIFICATION` and §3 | **Partial.** The new statement that the reference gives "no unit" is wrong: the reference says basis points (N2 below). |
| N6: malformed manifest crashed | `bad_manifest` (p009.py:701-708, 1117-1120) | **Complete** (tamper worlds). A related crash on a NaN in the instruments body remains (N1 below). |
| N7, N8, N10, N11 | §2, §3, §8, §11 | **Complete** as statements. The "0.1% a year" swing is optimistic (N5 below). |
| N9: reused names | renamed (`kline_fills`, `kobe_obs`, `us_missing`, `us_rates`, `fill_sums`) | **Complete.** |
| v1.2 demonstrations re-run | — | All correct. **Inputs swap:** the frozen manifest gives NOT SUPPORTED; an in-place edit, a second manifest and a copy elsewhere each give INCOMPLETE (A). **Missing days:** complete gives NOT SUPPORTED; with 37 failed dates INCOMPLETE. **Gate-A crash:** 5, true, "x" and [] give INCOMPLETE (A). **Proxy port:** :443 when the port is missing, :3128 when named. **Phase-2 set-up interrupt:** STOPPED and the record are written and gate A passes. **Retry budgets:** 30 × 60 s timeouts finish Phase 1 in 2,064 s; 40 × 30 s finish Phase 2 in 1,666 s; exit 0. |

## 3. New findings (ranked by severity)

### F1 (Medium; fail-closed on plausible real answers; can change the decision). A non-trading date answered with anything but a 200 array, 400 or 404 fails the US gate

**Where.**
- p009.py:1248-1263: a receipt is "no session" only when status ∈ {400, 404} and there is no error. Otherwise every date from u0 − 2 d must be a 200 JSON array, or it is a failed date that gates.
- p009.py:524-529 with 1297-1298: every 200 body that is not a JSON array is also one bad entry. The cap is 1% of the window's hours (102).
- md:191 and 198-201 (§6.US), md:81 (§3), md:364 (§11, which mentions only "another status (a 5xx, say)").
- capture_009.py:359-361: exit 0 accepts 200, 400 and 404 only.

**What.**
- Under the documented cleared-date table, Saturdays, Sundays and holidays have no trading date. From 2025-08-18 to 2026-11-04 there are 137 such dates, 135 of them on or after d_min.
- The reference documents a 200 array and a single error (400). It says nothing about a date without a session.
- A venue that answers such a date with an empty result in another form fails v1.4. Common forms:
  - a 200 `null` (the standard output of a Go service for a nil list);
  - an empty 200 body;
  - a 204 No Content;
  - a 200 error object;
  - a 422.
- The array rule adds no protection here. A lost trading date is already caught by the per-day rule under every reading the plan considers:
  - cleared dates: a lost Tuesday–Friday date leaves its main UTC day with 2–3 hours, and a lost Monday date empties Saturday and Sunday;
  - UTC dates: the day is emptied;
  - the v1.3 grouping (D − 2 h .. D + 21 h): 2 hours are left.
- Any partial loss that remains is bounded by the ±A fill.

**Demonstration** (`nontrading_answers.py`; the frozen `pass` world otherwise, with non-trading dates per the fixture's own table):

| Non-trading dates answered | Capture exit | US gate | Bad entries | Decision |
|---|---|---|---|---|
| (control, pass world) | 0 | pass | 0 | PROVISIONALLY SUPPORTED |
| 200 `[]` | 0 | pass | 0 | PROVISIONALLY SUPPORTED |
| 400 | 0 | pass (137 no-session dates) | 0 | PROVISIONALLY SUPPORTED |
| **200 `null`** | **0** | **fail**: 135 dates not arrays; 137 bad entries (max 102) | 137 | **INCOMPLETE (US venue unverified)** |
| **200, empty body** | **0** | fail (same two rules) | 137 | **INCOMPLETE** |
| **204, empty** | 3 | fail: 135 dates not arrays | 0 | **INCOMPLETE** |
| **200 `{"message":…}`** | **0** | fail (same two rules) | 137 | **INCOMPLETE** |
| **422** | 3 | fail: 135 dates not arrays | 0 | **INCOMPLETE** |

In every row the funded hours are 10,162/10,223, the same as the control: no trading hour is lost.

**Can it change the decision?** Yes. C8 and C9 become unresolved, so PROVISIONALLY SUPPORTED, or a NOT SUPPORTED that rests on C8/C9, becomes INCOMPLETE. §9 makes that final for v1.4, and three of the five cases look like a successful capture (exit 0). It never fails open.

**Likelihood.** It requires the cleared-date reading (the more likely one, by the parameter's name and the instrument object's own `trading_session_date` field), and a no-rows answer other than `[]`, 400 or 404. `[]` and 400 are probably the most likely answers. `null` from a Go back end is a well-known pattern, and the back end is not documented.

**Minimal repair** (checked in `f1_repair_check.py` on a patched copy).
- Read every Phase-2 answer that is not a 200 JSON array as a date with no events, counted and reported. Do not count it as a failed date or as a bad entry.
- Let the per-day, monthly and overall coverage rules and the ±A fill decide.
- Align the capture's exit-0 rule.

With that patch:
- `null`, 204 and an error object on non-trading dates give PROVISIONALLY SUPPORTED, the same as pass;
- a trading date (Wednesday 2026-03-04) answered `null` or 503 twice is still gated: "1 UTC days have fewer than 12 hours with funding (first 2026-03-04)".

A narrower alternative is to add `null`, an empty body and 204 to the no-session reading. Either way, add a world for each.

### F2 (Low–Medium; decision rule; can change NOT SUPPORTED → INCOMPLETE). "Unverifiable" leaves C8 unresolved even where every reading of the rate makes it false

**Where.**
- p009.py:604-606: no informative check means "unverifiable", which becomes a US-gate problem (1284, 1304).
- p009.py:1353: the US gate failing sets C8 and C9 to None.
- md:203-210 (§6.US) and md:365 (§11), which mentions only a snapshot *bias* at a tiny premium.

**What.**
- The check is informative only when the daily-mean correlation is at least 0.5 or the mean premium is at least 5 standard errors from 0.
- When the US premium is small and stable, snapshot noise on the captured marks makes both uninformative, so the US gate fails.
- That is the region where C8 is clearly false. In the fixture world (7% staking, 4% cash), C8's break-even is about 1.2 bp of mean premium, or about 4.5% a year of funding.
- In that region every alternative the check exists to separate gives a smaller or negative funding leg:
  - a flipped sign;
  - percent units (÷100);
  - a 12-hour cumulative figure (÷12);
  - a per-day figure (÷24).
- So C8 is false under every reading, yet it is reported unresolved.

**Demonstration, end to end** (`low_premium_unverifiable.py`; the `pass` world with US funding `var_rate(L)` and the fixture's own noisy-mark mode):

| Mean premium (funding/yr on notional) | Marks | Check | US gate | C8 | Decision |
|---|---|---|---|---|---|
| 0.12 bp (0.44%) | exact | level t = 174, ratio 1.00 | pass | false (US excess −0.51%/yr) | **NOT SUPPORTED** |
| 0.12 bp | fixture noise ±6 bp | corr −0.05, t = 3.1: unverifiable | fail | None | **INCOMPLETE (US venue unverified)** |
| 0.36 bp (1.31%) | exact | pass | pass | false (US excess +0.02%/yr) | NOT SUPPORTED |
| 0.36 bp | ±6 bp | t = 9.9, ratio 1.02 | pass | false | NOT SUPPORTED |
| 0.36 bp | ±14 bp | corr −0.07, t = 4.0: unverifiable | fail | None | **INCOMPLETE** |

**Grid** (`premium_grid_v14.py`).
- Setup:
  - the v1.2 reviewer's venue-formula generator (TWAP of 20 three-minute samples, EMA 0.75/0.25), reused verbatim;
  - rates rounded to 6 decimals, marks rounded to the 0.01 tick;
  - one closed hour a week;
  - persistent premia with hourly sd 0.2–1 bp and snapshot noise of 8–16 bp.
- Results for the correct unit:
  - with a mean premium of 0–0.5 bp, 18 of 20 cases are unverifiable;
  - with 1 bp and 3 bp, 8/8 pass;
  - in all 18 unverifiable cases, the funding leg under any reading is at most 1.4% of capital a year, while C8 needs about 2.8%.
- Results for wrong readings:
  - a flipped sign and ×3, ×8, ×12, ×24 and ×100 never pass (0/10 informative cases each);
  - ×2 passes 8/10 and ×0.5 passes 2/10, by design.
- So the check never passes a wrong sign or unit, and it never rejects the correct unit when it is informative. Its only failure mode is "unverifiable", and that sits where C8 is false.

**Can it change the decision?** Yes: NOT SUPPORTED becomes INCOMPLETE whenever C1–C7 hold. C1–C7 follow largely from the public Binance interest term (§2), so this is the likely case. It needs a small US premium and snapshot noise of several bp. That is plausible for a thin retail contract whose futures mark and spot index are sampled at one instant. It never produces a false pass.

**Minimal repair.** When no check is informative and every other US rule passes, evaluate C8 and C9 under the readings ×1, ×−1, ×1/100, ×1/12 and ×1/24, with the fills. Keep a value only when all readings agree, as for the cash and fill bounds; otherwise the criterion is unresolved. A pass stays impossible, because the ×−1 reading makes the funding leg negative. Or, if v1.5 keeps the rule, state the trade-off in §11.

### F3 (Low; fail-closed; can change the decision if the field differs). The `funding_interval_minutes` = 60 rule

**Where.** p009.py:1238-1239; md:192.

**What.**
- The instrument reference describes the field as "Funding interval for perpetual contracts in minutes", with the example value **10**.
- The venue accrues funding hourly and pays it at two daily margin runs (§3).
- If the field reports anything but 60, the US venue is unresolved. That could be the payment interval (720), a computation interval (10), or a value of 60 sent as the string "60.0".
- The rule protects nothing that the other rules do not:
  - events are required on the hour;
  - coverage is counted hourly;
  - an 8-hour or 12-hour rate is caught by the sign/unit check (ratio 8 or 12).
- Reviewer mutant `interval_rule_removed` is caught only by the world built to test this very rule (`interval_480`).

**Repair.** Report the field instead of gating on it.

## 4. Notes

**N1 (p009.py:779 with 143-144 and 490-493; capture_009.py:348; `small_checks.py` (a)). A NaN in a SOL-perp candidate crashes `analyze`.**
- `json.loads` accepts `NaN`. `select_instrument` copies `short_initial_margin`, `instrument_id` and other fields into the candidate. The capture writes them into the Phase-2 plan, because `json.dumps` allows NaN.
- In gate A, `canonical(again)` (`allow_nan=False`) then raises `ValueError`, so `analyze` crashes instead of reporting a problem.
- This is a standards-violating body and very unlikely, but §6.A says "never a crash".
- Fix: compare `canonical(clean(…))`, or reject non-finite numbers in the instrument body.

**N2 (md:70; p009.py:503-508; test_p009.py:1391; `small_checks.py` (b)). The instrument reference states the unit of `short_initial_margin`.**
- The page reads: "type: integer, int32, description: Initial margin requirement for short positions **in basis points**, example: 5000", i.e. 50%. §3 says the reference gives "no unit".
- `venue_margin()` therefore skips the replay for every plausible value (2000–5000 bps) and would read 50 bps as 50%. The unit test pins 5000 → None.
- The replay is descriptive, so the decision is unaffected, but §11 relies on it as reported information.
- Read the field as bps (value / 10,000), keep the raw value, and correct §3.

**N3 (md:88; `small_checks.py` (c)).** §3 says gate B fails permanently "if Kobe's history starts after 2022-11-26". It fails only if no entry is dated in [2022-11-26, 2022-12-01 00:00]. A history whose first entry is 2022-11-29 22:55 passes gate B and gives PROVISIONALLY SUPPORTED in the `pass` world. The risk is smaller than stated.

**N4 (md:188).** "The last 3 [dates fall] after [the window]": 2026-11-01 .. 11-04 is 4 dates. Under the cleared reading, 11-02 holds the window's last 26 hours. Wording only.

**N5 (md:251, 362).** The fill's swing for the weekly closures (about 61 hours) is roughly 61 × A × 0.625 over 1.17 years. That is 0.1%/yr only for A ≈ 3e-5. A 99th-percentile hourly rate near 1e-4 (a 24 bp premium hour, plausible in a squeeze) gives about 0.33%/yr each way. "Of order 0.1%" understates how often the fill will leave C8 unresolved.

**N6 (p009.py:1340-1350).** The fills bound C8 and C9 only if each is monotone in the filled rates. C9 includes a liquidation count and margin-band rebalances, which are path-dependent, so an intermediate fill could in principle differ from both ends. This is a second-order effect; state it, or also evaluate the zero fill (which is the main replay).

**N7 (test_p009.py:271-273).** The page says the weekly maintenance window "moves to Thursday" when Friday is a holiday (2026-04-03). The fixture's `closed()` always drops the Friday 16:00 CT event. No rule depends on this, and the closure hour is labelled a fixture assumption. DST switches and the holiday list check out (§7).

**N8 (test_p009.py:131-139).** Every world uses a constant DGS3MO of 4.00. The cash publication lag and the monthly cash product are therefore pinned only by one unit test: shifting a month's cash days by one is invisible in every world. This is negligible on real data, but untested.

**N9 (capture_009.py:362-364; md:308).** The record is written once, at the end. A power loss or SIGKILL during Phase 2 leaves no record, so gate A fails and C1–C7 are lost with the US venue. A Phase-1 record (or a record per phase) would contain the damage. Hardening only; it is disclosed.

**N10.** Six frozen mutants are still caught only by a harness error rather than a named check: `hurdle_zero`, `c8_forced_true`, `plan2_no_floor`, `contract_size_unchecked`, `fill_ignored` and `record_only_on_exception`. The same was noted at v1.3.

**N11 (§11, md:364-365).** Until repaired, §11 should name F1 (no-rows answers other than `[]`, 400 and 404), F2 (an "unverifiable" check exactly where C8 is false) and F3.

## 5. Economic design (judgement)

- **Costs.**
  - 25 bps per side on both legs is a fair blend. A US retail JitoSOL leg (spot taker of about 40–60 bps plus the stake-pool step) is above it; the nano perp's per-contract fees (a few bps) are below it.
  - S3 at 62 bps covers the all-taker case.
  - Fixed transfer fees are disclosed.
- **Margin.**
  - Leaning toward a fail, all disclosed: daily-only rebalancing, liquidation on hourly highs, idle margin cash, and a 23-hour unhedged gap after a liquidation.
  - Leaning toward a pass, disclosed: instant transfers between wallet and FCM, and C9 at 25% maintenance.
  - The table in §2 is arithmetically right: 16.0% from the floor, 28.0% from the target, 7.4% at 35%.
- **Benchmark.**
  - DGS3MO/365, compounded and used from D + 1, is correct and slightly conservative.
  - 6.00% is a valid upper bound, and the two-bound rule (now with the joint corner) is sound.
- **Primary premium.**
  - Binance funding includes the 0.01%/8 h interest term, about 11%/yr on 62.5% of equity. So C1–C4 and C7 follow largely from public facts.
  - §2 says this plainly and does not overclaim.
- **The informative part is C8/C9.**
  - With no interest term at the US venue, C8 needs roughly a 1 bp mean premium (about 4%/yr of funding) at current bills. That is a genuine, low-power test.
  - F1 and F2 can each turn its answer into INCOMPLETE. F2 does so precisely when the answer is negative, so the protocol is tilted toward "no decision" on its only new evidence.
- **Hurdle and C9.** 2%/yr is reasonable. C9 ≥ 0 at 25% maintenance is lenient, disclosed, and argued in §4.
- **Venue-margin variants.** Descriptive only, and currently skipped for the documented unit (N2).
- **Tilt.**
  - Nothing toward a pass is hidden.
  - Toward INCOMPLETE: F1, F2, F3, the always-running fill (N5) and the one-shot capture (N9).
- **§2** is honest and complete. The only addition is that this review read the instrument reference.
- **§11** is adequate on live checks, the unused later window and the items not modelled. It should add N11.

## 6. Fixtures and mutation design

**Reviewer mutants** (`reviewer_mutants_v14.py`, frozen `score()`):

| Mutant | Rule it changes | Result |
|---|---|---|
| `beta_plain_ols` (p009.py:590) | the noise-corrected slope becomes the plain OLS slope | caught (unit: "correct unit passes on the regression alone under noise") |
| `level_t_min_2` (p009.py:76) | the level check becomes informative at \|t\| ≥ 2 instead of 5 | **survives**: no world or unit test has 2 ≤ \|t\| < 5. This threshold decides the F2 region |
| `quantile_index_truncated` (p009.py:512) | the percentile index is truncated, not rounded | survives (equivalent in every world: tails are flat) |
| `interval_rule_removed` (p009.py:1238) | the interval rule is removed | caught by `interval_480` only (F3) |

**Untested behaviours that matter:**
- non-trading dates answered `null`, with an empty body, 204, an error object or 422 (F1);
- a small, noisy US premium, where the check is unverifiable and C8 false (F2); every near-zero fixture has exact marks or a strong daily wave;
- the lower boundary of the level threshold;
- a NaN in the instrument body (N1);
- the documented bps unit of the margin field (N2);
- time-varying DGS3MO (N8);
- a reading under which one lost date takes at most 12 hours from each of two UTC days (for example a noon-UTC roll). The loss is then bounded only by the fill.

**Shared conventions.** As at v1.3, the reference engine is independent in code but shares the document's conventions: spot notional, staking first, and now the fixture's cleared-date grouping. A shared misreading would survive both. F1 and F2 are of that kind: both engines agree, and the rules are what is wrong.

## 7. Checked and found correct

- **Hourly order (p009.py:902-952).**
  - Staking first.
  - The open check (M < 25% · Q · P_prev closes at P_prev), then the high check closing at (M + Q·P_prev)/(1.25·Q), else the mark.
  - Funding strictly inside the window, on the post-liquidation Q at the close.
  - At 00:00, the mark comes before any trade, then the rebalance with reasons in the documented order. The integer rule is the nearest count of J·R versus Q, at least one contract.
  - Liquidation pays a 1% penalty plus the perp cost, sets Q = 0 and rehedges at the next 00:00.
  - The component identity holds. Equity stays positive for |rate| ≤ 1%, and no division by zero is reachable.
- **Entry, exit and months.** Entry and exit as documented. The first month starts from the capital before costs; the last ends at the exit equity. x = Ec/Ea − Π(1 + DGS3MO/36500), with the value dated D used from D + 1 and staleness at most 7 days.
- **Cash fallback.** The trigger matches §3 (non-200, missing receipt, size cap, or a first line other than `observation_date,DGS3MO` or `DATE,DGS3MO`). Blanks and "." are missing days.
- **Statistics.** mulberry32 seed 9009; blocks of 6; indices 250/9749; halves 23/24; the top-3 drop; the sample sd; drawdown on the daily marks plus the exit equity.
- **Criteria C1–C9, `merge_bounds` and `decide`** match §8, including precedence and the four named causes. The least favourable corners are always evaluated, so no bound can produce a false pass.
- **US window.**
  - The start is the first month start at or after max(first, 2025-08-01) + 2 d: 2025-09-01 and 14 months for a 2025-08-18 launch. The plan has 444 dates.
  - Hours lie strictly inside the window; months start at u0 + 1 h; UTC days include the 23-hour first day.
  - Bad entries are as defined; Phase-2 completion and a receipt per request are required.
- **Trading dates.**
  - The fixture's `cleared_date()` matches the market-hours table: Tuesday–Friday from 4:00 PM CT the day before, Friday 5:00 PM to Sunday as Monday, holidays to the next trading day.
  - The DST instants are right: 2025-03-09 08:00, 2025-11-02 07:00, 2026-03-08 08:00 and 2026-11-01 07:00 UTC.
  - The holidays are the standard US exchange set, with the correct 2025–26 dates (Good Friday 2026-04-03, Independence observed 2026-07-03).
  - Every calendar date through 2026-11-04 is requested, so the cleared, UTC, Chicago-local and v1.3 readings all cover the window, the first hours (Labor Day → Tuesday 2025-09-02) and the last weekend (Monday 2026-11-02).
  - At most 3–4 consecutive non-trading dates, far below the stop at 20 consecutive failures.
- **Sign/unit check.**
  - Daily means, the noise-corrected slope, the level ratio and the annual cap are as documented.
  - It never passed a wrong sign or a ×3, ×8, ×12, ×24 or ×100 unit in my grid or the v1.3 one, including 6-decimal rates and tick-rounded marks.
- **Gate A.**
  - The list lines and both pins.
  - The manifest's name and list hash.
  - The input pins and the plan pin.
  - The record's protocol, tool hashes and list hash, with `files_sha256` as an object.
  - The record's listing against disk, ignoring only Finder files, which cannot hide a referenced file.
  - Receipts against the plan and against their bodies, for both phases.
  - STOPPED reads; plan2 reproduction; READY with a readable list.
  - I found no way for a tampered or partial capture to pass with the chat pin.
- **Gate B.**
  - Jito entries are validated in [T0 − 5 d, T1], with the as-of, staleness and running-maximum rules.
  - Binance settlements are validated strictly inside the window, with the 8 h 05 min gap rule counting the edges.
  - Klines: the CHECKSUM's first token, ms and µs timestamps, an optional header, every row parsed; close and high used; a candle missing from both sources gates.
  - The documented Kobe request body needs no `bucket_type`, and its `{"ratios":[{"data","date":"…Z"}]}` response parses.
- **Capture tool.**
  - It refuses (exit 2) before anything is created.
  - The preflight sends no HTTP request to a data host: TLS with SNI only, or through the proxy a CONNECT that carries only the proxy's own credentials when both a user and a password are given. It follows urllib's proxy choice: environment or macOS settings, `no_proxy`, a schemeless proxy as http://, port 443 when none is given, and plain TCP to the proxy as urllib does.
  - The self-hash refusal works.
  - No redirects. One retry within the budgets, after Retry-After clamped to [5, 60] s, which fits both caps.
  - Byte, time and consecutive-failure stops; exit codes 0/1/3; a fixed User-Agent with no personal data.
  - Atomic writes; signals blocked from the first signal and during set-up; the record written on every exit except SIGKILL or power loss.
- **Reproducibility.** Identical digests on 3.11, 3.12 and 3.13.

Sources consulted (documentation only, no data host):
- [Coinbase Derivatives: market hours](https://docs.cdp.coinbase.com/derivatives/introduction/market-hours)
- [Coinbase Derivatives API: historical funding rates](https://docs.cdp.coinbase.com/api-reference/derivatives-api/rest-api/funding-rate/get-historical-funding-rates.md)
- [Coinbase Derivatives API: get instrument details](https://docs.cdp.coinbase.com/api-reference/derivatives-api/rest-api/instruments/get-instrument-details.md)
- [Jito stake pool API](https://www.jito.network/docs/jitosol/jitosol-liquid-staking/for-developers/stake-pool-api/)
- Launch news only, no prices: [Invezz, 2025-07-30](https://invezz.com/news/2025/07/30/coinbase-to-launch-nano-xrp-and-solana-futures-on-august-18/)
