**REPAIR REQUIRED**

# Independent review of Protocol 009 v1.5 ("SOL staked carry")

Reviewer: a fresh agent doing an adversarial review before any real outcome is computed. I did not write the protocol.

**What I read.**
- The frozen folder `/home/claude/work/p009v15_final`, through a byte-identical copy in `copy/`.
- The v1.4 review and its demonstration scripts; the v1.3, v1.2, v1.1 and v1.0 reviews; the v1.2 reviewer's venue-formula generator.
- Public documentation only, no data host: Coinbase Derivatives' market-hours page, the funding-rate API reference and the instrument-details API reference. I looked up no funding level and no price.

**What I did not do.** I sent no request to a data host and read no real data. Every script and output is in `/home/claude/work/review009v15`. The frozen folder is unchanged: its list re-checks 10/10 OK at the start and at the end.

**How the demonstrations work.** Each one runs synthetic worlds from the frozen generator through the real `capture_009.py`, on the frozen fake network and clock, and then the real `p009.py analyze`. A few call the frozen pure functions directly. Synthetic numbers show how the rules behave; they say nothing about real SOL carry.

**Why REPAIR REQUIRED.** Every v1.4 repair is real, and every v1.4 demonstration now behaves as v1.5 says. One decision-changing defect remains, in the same place as v1.4's F2. It fails closed and cannot produce a false pass.
- **F1 (Low–Medium). The F2 repair covers an "unverifiable" check, not a "failed" one, and v1.5 dropped v1.4's disclosure of the failed case.**
  - Where the US premium is so small that C8 is false under every reading, a systematic snapshot bias of a fraction of a basis point makes the level check informative and failing.
  - The verdict is then "failed", a US-gate problem, so C8 and C9 are unresolved. NOT SUPPORTED becomes INCOMPLETE.
  - Shown end to end: at a 0.12 bp mean premium, the result is NOT SUPPORTED with unbiased marks and INCOMPLETE with a +0.14 bp snapshot bias.
  - v1.4's §11 said the check "fails closed on a small snapshot bias when the mean premium is tiny". v1.5's §11 drops that sentence. §8 and §11 now state, for an unverifiable check, that a premium too small to matter gives NOT SUPPORTED. Nothing says that the "failed" route still gives INCOMPLETE.

Everything else I found is minor (notes N1–N7). The most useful are two fixture gaps in the new reading rule and a retry-budget interaction created by the F1 repair.

## 1. Reproduction

| Item | Result |
|---|---|
| `sha256sum -c protocol-009-v1.5.sha256` (frozen folder and copy) | 10/10 OK, at the start and at the end |
| sha256 of the list file | `580511858cf1939bdb429b4b20f94c52309b38d714b17fb158082628c939cbe3`, as expected |
| §13, `frozen.json` `files_sha256`, `CAPTURE_SHA256` in `p009.py`, `plan_sha256` in the inputs, the fixture record's tool hashes | consistent (`p009.py` 5320b13e…, `capture_009.py` aff1506d…, plan 501d68da…, inputs 81386111…) |
| CPython 3.13.18 (`python3.13 -B -I test_p009.py --protocol-dir <copy> --work <new> --out <json>`) | 1016/1016 pass, 189 s, cases digest `401f454a7c9516d5a847b476d24801dc7d1919fed97effee656ad5b49cf0f4a7` |
| CPython 3.12.3 | 1016/1016 pass, 204 s, same digest |
| CPython 3.11.18 | 1016/1016 pass, 203 s, same digest |
| Frozen record (`synthetic-tests-009-v1.5-001.json`, `frozen.json` `fixtures`) | same digest, 1016 checks, 105 worlds |
| Mutation record | 182 mutants, 182 caught (all by failed checks, none by a harness error), inputs unchanged; not re-run in full |

- Outputs: `runs/r313.json`, `runs/r312.json`, `runs/r311.json`, each with a log. 3.13 and 3.12 ran at the same time; 3.11 ran alone.
- All work directories were deleted afterwards. The review folder is about 1.3 MB, about half of it the copy.

**Demonstration scripts** (all in `/home/claude/work/review009v15/demos/`; each writes the JSON and log of the same name):

| Script | What it shows |
|---|---|
| `harness.py` | shared helpers: the frozen generator, fake network and analysis from the copy (adapted from the v1.4 reviewer's) |
| `rerun_v14.py` | the v1.4 demonstrations re-run on v1.5: F1 (non-trading answers, the v1.3 model, a lost trading date), F2 (low premium with noise), N1–N3. Also new non-trading answers: 500 and 429 |
| `snapshot_bias.py` | **F1** end to end: small premia with exact or noisy marks, with and without a snapshot bias |
| `premium_grid_v15.py` | the v1.4 grid and the v1.2 realistic variants on the v1.5 check (verdicts), plus a snapshot-bias sweep at small premia |
| `phase2_edges.py` | N3 (500s on non-trading dates use up the retry budget), N4 (429 and exit 0), and the reading rule with a sign that is wrong as published |
| `reviewer_mutants_v15.py` | two reviewer mutants of the reading merge, scored with the frozen `score()`, plus a discriminating world for each |
| `worlds_with_readings.py` | which frozen worlds have readings (to justify scoring the mutants on those worlds only) |

## 2. The v1.4 findings and their repairs

| v1.4 finding | Repair in v1.5 | Judgement |
|---|---|---|
| F1: non-trading dates answered with anything but `[]`, 400 or 404 failed the US gate | every non-array answer is a date without events (p009.py:1290-1303); exit 0 below 500 (capture_009.py:359-361) | **Complete.** `rerun_v14.py`: non-trading dates answered `[]`, 400, `null`, an empty body, 204, an error object, 422, 500 or 429 all give **PROVISIONALLY SUPPORTED**, with the US stats byte-identical to the control and 10,162/10,223 funded hours. The v1.3 reviewer's own model also gives PROVISIONALLY SUPPORTED with weekends answered `[]` or 400. A trading date (Wed 2026-03-04) answered `null` or 503 is still gated: "1 UTC days have fewer than 12 hours with funding (first 2026-03-04)". See N3 and N4 for two side effects. |
| F2: an unverifiable check left C8 unresolved where it is false under every reading | readings ×1, ×−1, ÷100, ÷12, ÷24 with fills and cash levels (p009.py:1393-1412, 1427-1432) | **Complete for "unverifiable"; partial as a repair of the region (new F1).** `rerun_v14.py` at the v1.4 reviewer's levels: 0.12 bp with ±6 bp and ±14 bp noise and 0.36 bp with ±14 bp noise are now unverifiable with C8 false under all 12 readings, so **NOT SUPPORTED** (v1.4: INCOMPLETE). The exact-mark controls are NOT SUPPORTED too. A wrong-sign published rate with no marks gives INCOMPLETE naming the reading when the flipped sign would pass C8, and NOT SUPPORTED when it would not (`phase2_edges.py` (c)). The same small premium with a small snapshot bias still ends INCOMPLETE through a "failed" verdict (F1). |
| F3: the `funding_interval_minutes` = 60 rule | reported, not gated (p009.py:1328) | **Complete.** `interval_480` gives the pass numbers. |
| N1: NaN in the instrument body crashed `analyze` | `strict_json` (p009.py:225-239, 495) | **Complete.** No crash: gate A passes, plan2 is `US_SKIPPED_NO_UNIQUE_INSTRUMENT`, the US venue is unresolved. |
| N2: margin in basis points | `venue_margin` (p009.py:530-536) | **Complete.** 5000 → 0.5, 4000 or "4000" → 0.4, 50 → 0.005, 0.4 or 10001 → unknown. |
| N3: Kobe's start date | §3 (md:88) | **Complete.** A history starting 2022-11-29 22:55 gives PROVISIONALLY SUPPORTED. |
| N4: "the last 3" dates | md:188 | **Complete.** |
| N5: the fill swing | md:250, 369 | **Complete** as a formula. The "about 61 hours" count leaves out the quarterly maintenance windows (N2 below). |
| N6: monotone fills | md:252 | **Complete.** |
| N7: Thursday maintenance when Friday is a holiday | `closed()` (test_p009.py:272-277) | **Complete.** It matches the page: "In the event of a Friday holiday, the maintenance window is pushed up to Thursday." |
| N8: constant DGS3MO | world `cash_varying` | **Complete.** It is replayed with the one-day lag. |
| N9: no record after power loss | md:315, 374 | **Complete** (disclosed). |
| N10: mutants caught only by harness errors | defensive reads | **Complete.** 0 of 182 are caught that way. |
| N11: §11 trade-offs | md:369-374 | **Partial.** The new trade-offs are named, but v1.4's sentence on the snapshot bias was removed (F1). |
| Reviewer mutants | `level_t_min_2`, `quantile_index_truncated`, `beta_plain_ols`, `interval_rule_restored` | **Complete.** All four are in the frozen record, caught by unit checks or by `interval_480`. |

## 3. New findings

### F1 (Low–Medium; fail-closed; can change NOT SUPPORTED to INCOMPLETE). A small snapshot bias at a tiny US premium fails the sign/unit check

**Where.**
- p009.py:628-639: the level check is informative when |mean x| ≥ 5 standard errors; a ratio outside [0.5, 2] gives verdict "failed" and a gate problem.
- p009.py:1345-1347: those problems fail the US gate. p009.py:1394: the readings run only for "unverifiable".
- md:206 (§6), md:254-257 (§8: "a small premium … gives NOT SUPPORTED instead of INCOMPLETE"), md:372 (§11).
- v1.4 md:365 disclosed this behaviour; v1.5 md:372 dropped the sentence.

**What.**
- The level ratio is mean(rate)/mean(premium/24). Its band [0.5, 2] is relative to the mean premium.
- When the mean premium is a fraction of a basis point, an absolute snapshot bias b fails it: b < −p/2 or b > p.
- Such a bias is a systematic gap between the captured `future_mark_price`/`spot_mark_price` at `event_time` and the hourly TWAP the venue uses. Possible causes:
  - a dip at the funding instant (the v1.2 reviewer's case);
  - a last-trade futures mark against a mid-based TWAP on a thin contract;
  - an index sampled at a different moment.
- At these premia the noise is small enough for |t| ≥ 5. So the check is informative and fails. It is not unverifiable, and the v1.5 readings never run.
- This is the region the v1.5 F2 repair was meant for. C8 is false there under every reading: in the fixture world C8 needs about a 1.2 bp mean premium.

**Demonstration, end to end** (`snapshot_bias.py`; the `pass` world with US funding `var_rate(L)` and the fixture's noisy-mark mode with a constant bias added to premium/24 at each snapshot):

| Mean premium | Snapshot noise | Bias | Check | US gate | C8 | Decision |
|---|---|---|---|---|---|---|
| 0.12 bp | none | 0 | verified (t = 174, ratio 1.00) | pass | false | **NOT SUPPORTED** |
| 0.12 bp | none | +0.14 bp | **failed** (ratio 0.455) | fail | None | **INCOMPLETE (US venue unverified: … sign or unit check failed)** |
| 0.12 bp | none | −0.10 bp | failed (ratio 5.0) | fail | None | INCOMPLETE |
| 0.12 bp | ±6 bp | 0 | unverifiable (t = 3.1) | pass | false under all 12 readings | NOT SUPPORTED |
| 0.12 bp | ±6 bp | +0.14 bp | **failed** (t = 7.2, ratio 0.47) | fail | None | **INCOMPLETE** |
| 0.36 bp | ±6 bp | 0 | verified (t = 9.8, ratio 1.02) | pass | false | NOT SUPPORTED |
| 0.36 bp | ±6 bp | +0.38 bp | **failed** (ratio 0.49) | fail | None | **INCOMPLETE** |
| 0.36 bp | none | −0.19 bp | failed (ratio 2.14) | fail | None | INCOMPLETE |

The 20 cases are in `snapshot_bias.json`. With a bias of −0.10 or +0.14 bp at 0.36 bp, or of −0.10 or −0.19 bp under noise at 0.12 bp, the check stays verified or unverifiable and the result is NOT SUPPORTED. So the outcome turns on a bias of a fifth of a basis point.

**Grid** (`premium_grid_v15.py`, the venue formula with 6-decimal rates, tick 0.01 and a closed hour a week):
- Part 1 re-runs the v1.4 grid. The correct unit gives 10 verified, 0 failed and 18 unverifiable. A flipped sign and ×3, ×8, ×12, ×24 and ×100 are never verified. ×2 passes 8/10 and ×0.5 2/10, by design.
- Part 2 re-runs the v1.2 variants. The two funding-instant dips (0.5 and 0.7 bp below the TWAP on a 1 bp mean) fail the correct unit, with ratios 2.29 and 4.17.
- Part 3 is new: mean premia 0.2–0.8 bp with snapshot biases of ±0.15–0.6 bp.
  - The correct unit **fails in 10 of 40 cases**. Every one has funding of 0.45–1.28% of capital a year, under the roughly 2.8% C8 needs in the fixture world.
  - A flipped sign and ×8 or more are never verified.
  - A positive bias lets ×3 pass in 7 of 40 cases (not a documented unit).

**Can it change the decision?** Yes. NOT SUPPORTED becomes INCOMPLETE when C1–C7 hold, which is likely, since they follow largely from the public Binance interest term (§2). It never produces a false pass. The tilt is the one v1.4's F2 was repaired for: toward "no decision" exactly when the US answer is negative.

**Likelihood.** It needs a small US premium (well under 1 bp), noise low enough for |t| ≥ 5, and a systematic snapshot-versus-TWAP gap of about half the premium or more. At $150 SOL, 0.14 bp is $0.002, a fifth of a tick. I cannot judge from documentation how the venue's snapshot marks relate to its TWAP.

**Minimal repair** (either one):
- (a) Treat a failed verdict like an unverifiable one: evaluate C8 and C9 under the readings, and keep a value only when all agree.
  - A pass stays impossible, because ×−1 is among the readings.
  - Every alternative the check exists to catch (sign, percent, 12-hour, 1-day) is a reading. So NOT SUPPORTED then means false under the truth too.
  - Optionally add 1/ratio as a reading when the level ratio is positive, so that a published rate smaller than the true one is covered.
- (b) Keep the rule. Restore v1.4's §11 sentence, qualify §8's "gives NOT SUPPORTED" as applying to an unverifiable check only, and add a world (for example 0.12 bp with a +0.14 bp bias).

Either way, add a world for it.

## 4. Notes

**N1 (test gap; p009.py:1088-1095 with 1427-1429; `reviewer_mutants_v15.py`). No frozen world has a C8 that is false as published and true under another reading.**
- Every frozen world with readings has C8 either true as published (`us_no_marks`, `fred_blocked_no_marks`) or false under every reading (`us_low_noisy`, `no_funding_drift`).
- So a merge that lets a false published C8 stand, whatever the other readings say, is not caught. That merge is the error the task asks about: NOT SUPPORTED although the sign-flipped reading makes C8 true. Mutant `reading_false_kept` changes only the `reading` source in `merge_bounds`.
- Likewise `reading_lower_cash_not_merged` drops the 0%-cash readings from the merge. Under the fallback, a C8 true only at (0% cash, ×−1) then becomes false.
- The frozen code is right. On my discriminating worlds it gives INCOMPLETE naming the reading (`phase2_edges.py` (c): published −1.25e-5/h with no marks; C8 true only at ×−1).
- Add `us_no_marks_negative`, and a fallback variant at a level where only (0%, ×−1) passes C8.
- Results are in §6.

**N2 (md:250, 369). The fill-hour count leaves out the quarterly maintenance windows.**
- The market-hours page also lists a 3–4 hour weekend maintenance window every quarter, plus ad hoc windows. The v1.3 review's N7 noted it.
- A 14-month window has about five of them, roughly 10–20 more hours without a rate. So the fill swing is about 15–30% larger than "61 × A × 0.625" (§8, §11).
- A single ad hoc window longer than 12 hours in one UTC day would gate the US venue.
- Wording only; the fill handles it.

**N3 (capture_009.py:251-254; md:81, 302; `phase2_edges.py` (a)). With the F1 repair, 5xx answers on non-trading dates are accepted, but each one uses up the Phase-2 retry budget.**
- A 500 on a non-trading date is now a date without events, so the result stands (control: PROVISIONALLY SUPPORTED, exit 3).
- But each 500 is retried once, and the budget of 40 runs out at the 40th non-trading date (2025-12-27, request 131 of 444).
- After that, one transient 503 on a trading date is not retried. That date is lost and the US gate fails: "1 UTC days have fewer than 12 hours with funding (first 2026-09-16)", INCOMPLETE.
- The same transient error with non-trading dates answered 400 is retried and changes nothing.
- It needs a venue that answers non-trading dates with a 5xx. Before v1.5 that alone failed the gate, so v1.5 is strictly better.
- Repair: state the interaction in §9 and add a world. Any change to the retry rule must keep the worst case (a 60 s Retry-After on every retried request) within the 3,600 s cap. Today that is 40 × 60 s + 444 × 0.6 s ≈ 2,670 s, so the budget cannot simply be raised to 137.

**N4 (capture_009.py:360; md:328; `rerun_v14.py`, `phase2_edges.py` (b)). Exit 0 counts a 429, 401, 403 or 408 as a clean Phase-2 answer.**
- Exit 0 needs only status < 500 and no network error. So a date still rate-limited after its retry gives exit 0 (137 dates answered 429 gave exit 0).
- The analysis is unaffected: the coverage rules decide.
- But exit 0 is meant to tell the operator the capture was clean. Treating 429 like a 5xx for the exit code would be more honest.
- Also md:302 says "a 4xx is not retried", while md:306 and the code retry a 429.

**N5 (premium check, by design; `premium_grid_v15.py` part 3).** A positive snapshot bias lets a ×3 rate pass the level check (7 of 40 small-premium cases), and widens the ×2 and ×0.5 passes (17 and 7 of 40). None is a documented unit and the sign is never passed. Worth one clause in §11 next to "×2 and ×0.5 pass by design".

**N6 (md:58, §2).** For the next version's exposure list: this review read the market-hours page, the funding-rate API reference and the instrument-details reference.
- From the funding-rate reference: `trading_session_date` is optional and "defaults to today's date if absent". The response object has `additionalProperties: false` and no field descriptions. The example is `funding_rate` "0.000100" and `event_time` "2025-08-13T12:00:00Z". Pagination, limits and units are not documented.
- From the instrument reference: `is_perp` (boolean), `contract_size` (double), `short_initial_margin` in basis points (example 5000), `funding_interval_minutes` (example 10). The request filter also offers `trading_states` including `EXPIRED`.
- Nothing there contradicts v1.5.

**N7 (one-shot fragility, disclosed).** The 60 s rule on `event_time` and the hourly-event model are assumptions taken from the US500 filing. If the SOL contract published 10-minute events (the instrument reference's example interval is 10), five in six entries would be bad entries and the US gate would fail closed. A rate-limited Kobe API would end Phase 1 with exit 1, final for v1.5. Both are fail-closed and implicit in §3/§9. A sentence in §11 would make them explicit.

## 5. Economic design (judgement)

- **Costs.**
  - 25 bps per side on both legs is a fair blend. A retail JitoSOL leg (a Coinbase-tier taker fee of about 40–60 bps plus a swap) is above it; the nano perp's per-contract fees (a few bps) are below it.
  - S3 at 62 bps covers the all-taker case. Fixed transfer fees are disclosed.
- **Margin.**
  - Leaning toward a fail, all disclosed: daily-only rebalancing, liquidation on hourly highs, idle margin cash, a 23-hour unhedged gap after a liquidation.
  - Leaning toward a pass: C9 at 25% maintenance and instant wallet–FCM transfers. Both are disclosed, and §11 makes the broker's maintenance a live check.
  - The §2 table is arithmetically right: 13.0/30.4% (v1.0), 16.0/28.0% (v1.1–v1.5), 7.4% at 35%.
- **Benchmark.**
  - DGS3MO/365 compounded daily, used from D + 1, is correct and slightly conservative.
  - 6.00% is above any plausible DGS3MO value of the window, and the two-bound rule with the joint corner is sound.
- **Primary premium.**
  - Binance's 0.01%/8 h interest term, on 62.5% of equity, makes C1–C4 and C7 close to a function of public facts.
  - §2 says so plainly; C5 and C6 depend on SOL's intraday rallies, which §2 treats as seen.
- **The informative part is C8/C9.**
  - With no interest term at the US venue, C8 needs about a 1 bp mean premium. That is a genuine, low-power test.
  - The v1.5 readings remove the noise route to "no decision" on a negative US answer. F1 is the remaining route.
- **Hurdle, C9, venue margin.** 2%/yr is reasonable. C9 ≥ 0 is lenient and argued. The venue-margin replays are descriptive and now read the documented unit.
- **Tilt.**
  - Nothing toward a pass is hidden. The reading rule makes a pass impossible whenever the reading of the rate matters.
  - Toward INCOMPLETE: F1, the always-running fill (N2), N3, and the one-shot capture.
- **§2** is honest and complete; add N6.
- **§11** is adequate on live checks, the unused later window and the items not modelled. It needs F1 (if kept), N2, N3 and N7.

## 6. Fixtures and mutation design

**Reviewer mutants** (`reviewer_mutants_v15.py`):
- Both change only the `reading` source of `merge_bounds`, so they are inert in every world without readings.
- They were scored with the frozen `score()`, restricted to the unit tests and the four frozen worlds that have readings. That is equivalent to the full run, which takes about 35 minutes per survivor on this machine; a full run was started and stopped.
- `worlds_with_readings.py` confirms those four on the frozen suite. Of the 82 worlds that run through `run_world`, only `fred_blocked_no_marks`, `no_funding_drift`, `us_low_noisy` and `us_no_marks` have readings. The other 23 are tamper edits of `pass`: gate A or the US gate fails there, or the check is verified.

| Mutant | Rule it changes | Frozen worlds with readings and the unit tests | Discriminating world (not in the frozen suite) |
|---|---|---|---|
| `reading_false_kept` (p009.py:1091) | a criterion false under the published reading stays false, whatever the other readings give | **survives** (no failed check) | published −1.25e-5/h, no marks: frozen **INCOMPLETE** (the reading decides C8, C9; C8 true at ×−1 with both fills); mutant **NOT SUPPORTED** |
| `reading_lower_cash_not_merged` (p009.py:1429) | under the fallback, the 0%-cash readings are reported but not merged | **survives** | FRED blocked, published −4.5e-6/h, no marks (C8 true only at ×−1 at 0% cash): frozen **INCOMPLETE**; mutant **NOT SUPPORTED** |

Both survivors are test gaps, not defects: the frozen code is right on both discriminating worlds (N1).

**Untested behaviours that matter:**
- a small snapshot bias at a small premium (F1); no world has a biased snapshot;
- a C8 false as published and true under another reading (N1), and the fallback corner (0%, ×−1);
- non-trading dates answered 5xx together with a later transient error (N3); a persistent 429 (N4);
- the quarterly maintenance window (N2);
- as before, a reading under which one lost date takes at most 12 hours from each of two UTC days (disclosed in §11).

**Shared conventions.** As at v1.4, the reference engine is independent in code but shares the document's conventions: spot notional, staking first, the cleared-date grouping, and now the reading set. A shared misreading would survive both. F1 is of that kind: both engines agree, and the rule is what is incomplete.

## 7. Checked and found correct

- **Hourly order (p009.py:941-991).**
  - Staking accrues first.
  - The open check (M < 25% · Q · P_prev closes at P_prev) comes before the high check, which closes at (M + Q·P_prev)/(1.25·Q); otherwise the short is marked.
  - On a liquidation: a 1% penalty plus the perp cost, Q = 0, and a rehedge at the next 00:00.
  - Funding is paid strictly inside the window, on the post-check Q at the close.
  - At 00:00 the mark comes before any trade. The rebalance reasons are in the documented order. The integer rule is the nearest count of J·R versus Q, at least one contract.
  - The component identity holds. No division by zero is reachable, and equity stays positive.
- **Entry, exit, months, cash.**
  - Entry and exit are as documented. The first month starts from the capital before costs; the last ends at the exit equity.
  - x = Ec/Ea − Π(1 + DGS3MO/36500), with the value dated D used from D + 1 and staleness at most 7 days.
  - The fallback trigger matches §3 (non-200, missing receipt, size cap, or a first line other than the two headers). Blank and "." values are missing days.
- **Statistics.** mulberry32 seed 9009, blocks of 6, indices 250/9749, halves 23/24, the top-3 drop, the sample sd, drawdown on the daily marks plus the exit equity.
- **Criteria and decision.**
  - C1–C9, `merge_bounds` and `decide` match §8, including precedence and the five named causes.
  - Every corner is evaluated: cash × fill, and reading × fill × cash.
  - Under an unverifiable check, a pass needs the ×−1 reading to hold, which makes it impossible unless the funding leg is nil.
  - The five readings cover every factor in [−1, 1] to first order: ÷8, ÷10,000 and the sign-flipped percent lie between evaluated points. Only factors above 1 (×2, ×6) are not covered, and none is a documented unit.
- **US window and gate.**
  - The start is the first month start at or after max(first, 2025-08-01) + 2 d. The plan has 444 dates for a 2025-08-18 launch.
  - Hours are strictly inside the window, and UTC days include the 23-hour first day.
  - Phase-2 completion and a receipt per request are required. Bad entries are as defined. Non-array answers are counted by kind.
  - The 90%, monthly-80% and 12-hours-a-day rules are as stated. The fill is two-tailed, at both cash levels, with the joint cause named.
- **Trading dates** (against the market-hours page).
  - The fixture's `cleared_date()` and `closed()` match the table: the trade date rolls at 4:00 PM CT; Friday 5 PM to Sunday clears as Monday; a holiday clears on the next trading day; maintenance is Friday 4:00–4:50 PM, moved to Thursday before a Friday holiday.
  - The DST instants are right.
  - Every calendar date through 2026-11-04 is requested. So the cleared, UTC, Chicago-local and v1.3 readings all cover the window's first hours (Labor Day → Tuesday 2025-09-02) and its last weekend (Monday 2026-11-02).
  - Under each of these readings a lost trading date leaves at most 3 hours in some UTC day, and is gated.
  - Answers for non-trading dates, or the same events returned under two dates, cannot pass the gate falsely: duplicates must agree, and outside events are ignored.
- **Sign/unit check.**
  - Daily means, the noise-corrected slope, the level ratio and the annual cap are as documented.
  - Without a bias it never passed a wrong sign or a documented wrong unit in my grid or the v1.2/v1.4 ones, including 6-decimal rates and tick-rounded marks.
- **Gate A.**
  - The list lines and both pins.
  - The manifest's name and list hash; the input and plan pins.
  - The record's protocol, tool and list hashes, and `files_sha256` as an object.
  - The listing against disk, ignoring only Finder files.
  - Receipts against the plan and their bodies, in both phases; STOPPED reads; plan2 reproduction; READY with a readable list.
  - The strict instrument parse.
  - I found no way for a tampered or partial capture to pass with the chat pin.
- **Gate B.** Jito entries in [T0 − 5 d, T1] with the as-of, staleness and running-maximum rules. Binance settlements strictly inside the window with the 8 h 05 min gap rule. Klines: the CHECKSUM's first token, ms and µs timestamps, an optional header, close and high used, no carry-forward.
- **Capture tool.**
  - It refuses (exit 2) before anything is created.
  - The TLS preflight sends no HTTP request to a data host and uses urllib's proxy choice: `getproxies`/`proxy_bypass`, a schemeless proxy as http://, port 443 when none is given, credentials only with a user and a password. Its default SSL context matches urllib's, so a Python without CA certificates is refused rather than failing mid-capture.
  - The self-hash refusal works.
  - No redirects. One retry after Retry-After clamped to [5, 60] s, within budgets that fit both caps.
  - Byte, time and consecutive-failure stops; a fixed User-Agent with no personal data.
  - Atomic writes; signals blocked from the first signal and during set-up; the record written on every exit except SIGKILL or power loss.
- **Reproducibility.** Identical digests on 3.11, 3.12 and 3.13.

Sources consulted (documentation only, no data host):
- [Coinbase Derivatives: market hours](https://docs.cdp.coinbase.com/derivatives/introduction/market-hours)
- [Coinbase Derivatives API: historical funding rates](https://docs.cdp.coinbase.com/api-reference/derivatives-api/rest-api/funding-rate/get-historical-funding-rates.md)
- [Coinbase Derivatives API: get instrument details](https://docs.cdp.coinbase.com/api-reference/derivatives-api/rest-api/instruments/get-instrument-details.md)
