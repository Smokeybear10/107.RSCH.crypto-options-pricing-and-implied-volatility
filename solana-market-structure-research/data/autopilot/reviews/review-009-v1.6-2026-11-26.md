**PASS WITH NOTES**

# Independent review of Protocol 009 v1.6 ("SOL staked carry")

Reviewer: a fresh agent doing an adversarial review before any real outcome is computed. I did not write the protocol.

**What I read.**
- The frozen folder `/home/claude/work/p009v16_final`, through a byte-identical copy in `copy/`.
- The v1.5 review and its demonstration scripts, and the v1.4, v1.3, v1.2, v1.1 and v1.0 reviews. I reused the v1.2 reviewer's venue-formula generator through the v1.5 grid script.
- Public documentation only, no data host: the Coinbase Derivatives market-hours page, the funding-rate API reference, the instrument-details API reference and the Jito stake-pool API page. I looked up no funding level and no price.

**What I did not do.** I sent no request to a data host and read no real data. Every script and output is in `/home/claude/work/review009v16`. The frozen folder is unchanged.

**How the demonstrations work.** Each one runs synthetic worlds from the frozen generator through the real `capture_009.py`, on the frozen fake network and clock, and then the real `p009.py analyze`. A few call the frozen pure functions directly. Where a script needs a changed rule (a reviewer variant or a mutant), it edits a copy in my work folder, never the frozen file. Synthetic numbers show how the rules behave; they say nothing about real SOL carry.

**Why PASS WITH NOTES.**
- Code and document agree on every decision rule I checked (§9 below).
- Every v1.5 repair is real, and the v1.5 demonstrations behave on v1.6 exactly as §12 says. v1.6 changes only the capture's exit-0 rule and text. Its analysis logic is byte-for-byte that of v1.5, apart from names and constants.
- v1.5's F1 is now a deliberate fail-closed rule. It is disclosed in §6, §8, §11, §12 and the results' qualification text, and pinned by world `us_low_biased`.
  - The §12 reason holds where the world pins it: a failure on the low side, a ratio below 0.5.
  - It does not hold for a failure on the high side or of the sign. There §6's policy reason carries the rule alone (N1). That is a scope note, not a wrong reason.
- I found no fail-open gate, no custody hole and no doc/code mismatch on a decision rule. I also found no defect that can change the decision under the protocol's documented assumptions.
- The notes are disclosure gaps and test gaps. The most useful:
  - an undocumented page cap on the funding answer either gates the US venue or loses fill-bounded hours (N2);
  - the readings ignore the captured `funding_interval_minutes` (N3);
  - one reviewer mutant of the level check survives the full frozen suite (N4).

## 1. Reproduction

| Item | Result |
|---|---|
| `sha256sum -c protocol-009-v1.6.sha256` (frozen folder via the copy) | 10/10 OK, at the start and at the end |
| sha256 of the list file | `93dda52b38eb013ae68c47100b78d456291a7109fc7c9dccd52fae3ddf14fce0`, as expected |
| §13, `frozen.json` `files_sha256`, `CAPTURE_SHA256` in `p009.py`, `plan_sha256` in the inputs, the mutation record's `inputs_sha256` | all consistent (`p009.py` baaa8cbc…, `capture_009.py` a5aaacb8…, plan 02b55e67…, inputs 34a3ea35…) |
| CPython 3.13.18 (`python3.13 -B -I test_p009.py --protocol-dir <copy> --work <new> --out <json>`) | 1102/1102 pass, 215 s, cases digest `d2f04ec1c2f659c9933a29f3186f8849d56566074f3998e45903b69183b62668` |
| CPython 3.12.3 | 1102/1102 pass, 227 s, same digest |
| CPython 3.11.18 | 1102/1102 pass, 225 s, same digest |
| Frozen record (`synthetic-tests-009-v1.6-001.json`, `frozen.json` `fixtures`) | same digest, 1102 checks, 112 worlds. The world list in §10 equals the record's cases and `frozen.json`. |
| Mutation record | 186 mutants, 186 caught (all by failed checks, 0 by a harness error), inputs unchanged. Not re-run in full. I re-scored the two v1.5 reviewer mutants and one new mutant (§6). |

- Outputs: `runs/t313.json`, `runs/t312.json`, `runs/t311.json`, each with a log. 3.13 and 3.12 ran at the same time; 3.11 ran alone.
- All work directories were deleted afterwards. The review folder is about 1.1 MB, most of it the copy.
- The frozen folder re-checks 10/10 OK at the end.

**Demonstration scripts** (all in `/home/claude/work/review009v16/demos/`; each writes the JSON and log of the same name):

| Script | What it shows |
|---|---|
| `harness.py` | shared helpers, adapted from the v1.5 reviewer's, pointed at this copy |
| `premium_grid_v16.py` | the v1.5 grid (the v1.4 grid, the v1.2 variants and the snapshot-bias sweep) on v1.6. The summary is identical to v1.5's. |
| `snapshot_bias_v16.py` | the v1.5 F1 demonstration on v1.6: 20/20 cases identical to v1.5 |
| `phase2_edges_v16.py` | the v1.5 N3/N4 demonstrations and the reading cases on v1.6 |
| `failed_check_readings.py` | N1: whether the §12 reason for not running the readings on a failed check holds, for low-side, high-side and sign failures |
| `pagination_sweep.py`, `trading_date_readings.py` | N2 and other trading-date readings: page caps, the CT-local date, the noon-UTC roll, a twice-listed instrument, the closure hour |
| `reviewer_mutants_v16.py`, `disc_level_quick.py` | the v1.5 reviewer mutants re-scored; the new mutant `level_one_sided` and its discriminating world (N4) |
| `proxy_match.py` | the preflight's proxy choice against urllib's real `ProxyHandler`, for 13 environments |

## 2. The v1.5 findings and their repairs

| v1.5 finding | Repair in v1.6 | Judgement |
|---|---|---|
| F1: at a tiny premium a snapshot bias fails the level check, so C8 stays unresolved although false under every reading; v1.5 had dropped the disclosure | Kept as a rule (the v1.5 reviewer's option b) and disclosed in §6 (md:206), §8 (md:256), §11 (md:373), §12 (md:384) and the results' `QUALIFICATION` (p009.py:132-134); world `us_low_biased` | **Complete as a disclosure.** `snapshot_bias_v16.py` reproduces v1.5's table exactly: 0.12 bp with +0.14 bp gives INCOMPLETE, and with no bias NOT SUPPORTED. `us_low_biased` gives INCOMPLETE with level ratio 0.463. The §6 and §11 text states the consequence ("INCOMPLETE where NOT SUPPORTED would be right"). The §12 reason covers only part of the failed region (N1). |
| N1: no world had C8 false as published and true under another reading | worlds `us_no_marks_negative`, `fred_blocked_no_marks_negative`; both reviewer mutants in `mutate_p009.py` | **Complete.** Re-scored here with the frozen `score()`. `reading_false_kept` is caught by `us_no_marks_negative` (56 s). `reading_lower_cash_not_merged` is caught by `fred_blocked_no_marks_negative` (67 s). |
| N2: quarterly maintenance windows | §8 (md:250), §11 (md:370) | **Complete.** The 70–80 h count and the 0.1–0.13% / 0.33–0.44% swings recompute correctly. |
| N3: 5xx on non-trading dates use up the retry budget | §9 (md:303), §11 (md:372); three worlds | **Complete.** `phase2_edges_v16.py`: 500s use all 40 retries; a later 503 on 2026-09-16 then gives INCOMPLETE ("1 UTC days have fewer than 12 hours…"); with 400s the same 503 is retried and the result is PROVISIONALLY SUPPORTED. |
| N4: exit 0 accepted 429s; §9 said no 4xx is retried | `US_EXIT0_FAILED_4XX` (p009.py:74, capture_009.py:360-362); §9 text | **Complete.** 137 non-trading dates answered 429 now give exit 3, where v1.5 gave exit 0. §9 now says a 429 is retried. Other refusal codes (451, 418) still allow exit 0 (N9). The analysis is unaffected. |
| N5: a positive bias lets ×3 pass | §11 (md:373), `QUALIFICATION` | **Complete.** The grid is unchanged: ×3 verified in 7/40 part-3 cases; a flipped sign is never verified. |
| N6: documentation read by the review | §2 (md:58) | **Complete**, and consistent with what I read (§10). |
| N7: 10-minute events and a rate-limited Kobe API | §11 (md:376) | **Complete.** |
| Reviewer mutants `reading_false_kept`, `reading_lower_cash_not_merged` | in the frozen list | **Complete** (re-scored above) |

## 3. New findings

None at repair level. Every item below either fails closed, is bounded by the fill, or needs a unit the protocol's documents do not support. The highest-ranked notes give the full detail a finding would.

## 4. Notes (ranked)

### N1 (scope of the §12 reason; md:384, p009.py:1348 and 1397; `failed_check_readings.py`). The stated reason for keeping v1.5's F1 covers low-side failures only

**What §12 says.** It refuses to run the readings on a failed check because "a failed check can mean the published rate is smaller than the true one, which the readings (all at most ×1 in size) would not cover".

**Where that holds.** For a failure on the low side (level ratio or slope below 0.5) the reason is right, and here it decides:
- At a 0.96 bp mean premium with a +0.96 bp snapshot bias (ratio 0.50), C8 is false under all five readings and true at ×1/ratio.
- So with the readings alone a reviewer variant would say NOT SUPPORTED, which is unsafe if the true rate is larger than the published one.
- At v1.6's own pinned point (0.12 bp, +0.14 bp, ratio 0.46) C8 is false at ×1/ratio too.

**Where it does not hold.** For a failure on the high side (ratio above 2) or of the sign (negative ratio), every alternative the check points to is smaller than ×1 or sign-flipped, and lies inside the five readings:
- 0.12 bp with a −0.10 bp bias: ratio 5.0.
- 0.36 bp with −0.19 bp: ratio 2.14.
- 0.12 bp with −0.19 bp: ratio −1.67.

In all three, C8 is false under every reading, so NOT SUPPORTED would be safe. v1.6 still returns INCOMPLETE. Only §6's policy reason ("the protocol does not decide on a series that contradicts the documented formula") supports the rule there.

**Judgement.** This is a deliberate, disclosed, fail-closed rule (§6, §11 cover both signs of bias). The reason given is not wrong, but it does not cover the high-side and sign failures.

**Decision impact.** NOT SUPPORTED becomes INCOMPLETE. It is the same tilt as v1.5's F1 and never produces a pass.

**Minimal repair** (optional):
- either say in §12 that the low-side reason is the only one that applies there, and that high-side and sign failures stay INCOMPLETE by §6's policy;
- or run the readings on high-side and sign failures, plus ×1/ratio on low-side failures. The reviewer variant in the script does this.

### N2 (undocumented pagination; md:58 and md:376, p009.py:1306-1325; `pagination_sweep.py`, `trading_date_readings.py`). A page cap on the funding answer either gates the US venue or loses hours bounded only by the fill

**Why it matters.** The reference documents no pagination. Under the documented cleared dates, a Monday date holds about 71 hourly events. A Tuesday after a Monday holiday, or a Monday after a Friday holiday, holds 95.

**Sweep** (first-N and last-N truncation, the gate's own rules):
- **N ≤ 80** fails the US gate through thin days: a cut 95-hour session leaves one UTC day of that long weekend with fewer than 12 hours, and N ≤ 56 also fails the 90% rule.
  - The gate is final for v1.6, so page sizes such as 25 or 50 end with the US venue unresolved.
  - End to end: N = 50 gives coverage 0.85 and 69 thin days, INCOMPLETE.
- **84 ≤ N ≤ 94** passes every coverage rule while losing 21–88 hours, on the long holiday sessions only. Caps of 81–83 were not tried.
  - End to end: N = 88 gives 117 fill hours instead of 61; the result is PROVISIONALLY SUPPORTED, with the fill bounding the loss.
- **N ≥ 95** loses nothing.

**Decision impact.** Fail-closed (INCOMPLETE) or fill-bounded; never a wrong decision beyond what the fill allows.

**Repair:** add "a page size below about 81–84 events per answer" to §11's one-shot, fail-closed risks. For the same class, add a history-retention limit: dates older than the venue serves would answer 4xx, and 20 in a row stop Phase 2 (capture_009.py:273).

### N3 (p009.py:79, 1331, 1397; md:191, md:254). The readings ignore the captured `funding_interval_minutes`

**What happens.** Under an unverifiable check the five readings cover every factor in [−1, 1] to first order. The instrument field "funding interval for perpetual contracts in minutes" is captured and reported, but not used.

**Failure scenario.** The SOL perp reports, say, 10 (the reference's example value). Events still arrive hourly, and each hourly event carries the per-interval rate, paid 60/k times an hour. Then the true hourly funding is ×6 the published rate, and NOT SUPPORTED from the readings could be wrong.

**Why it is only a note.**
- An informative check would fail it (ratio about 1/6), and the result would be INCOMPLETE.
- The funding reference shows on-the-hour `event_time`, and the US500 filing defines an hourly rate.
- The reference's example of 10 belongs to an example dated future (`is_perp` false).

So the scenario contradicts the protocol's documented assumption (§3). The v1.5 review called ×6 undocumented, and I agree.

**Cheap guard:** when the field reads as an integer k with 0 < k < 60, add the reading ×60/k. Alternatively, let an unverifiable check give at most INCOMPLETE.

### N4 (test gap; p009.py:634; `reviewer_mutants_v16.py`, `disc_level_quick.py`). Mutant `level_one_sided` (the level check informative only for a positive mean premium) survives the whole frozen suite

Scored with the frozen `score()`: the unit tests, then every world group, with no failed check (414 s; `reviewer_mutants_v16.json`).

**Why the tests miss it.** Every level-only unit series has a positive mean (test_p009.py:1367-1405). `us_negative` and `fred_blocked_us_negative` use exact marks, where the daily regression decides.

**Discriminating world** (not in the frozen suite): `var_rate(−6e-6)`, about −1.4 bp, under the fixture's noisy marks.
- Frozen code: verified (level t = −40.6, ratio 0.99), C8 false, **NOT SUPPORTED**.
- Mutant: unverifiable; ×−1 makes C8 true; **INCOMPLETE**.
- At −3e-6 both give NOT SUPPORTED.

The frozen code is right.

**Repair:** a unit test of a negative-mean, level-only series, or the world above.

### N5 (md:359). The suggested later window overlaps data this capture saves

§11's example holdout is 2026-11-01 .. 2027-04-30. Phase 2 requests dates through 2026-11-04 (md:188), so the saved bodies hold about 94–96 hours of US funding inside that window, from 2026-11-01 00:00 UTC to about 11-04 21:00 UTC under the cleared reading (to 23:00 under the UTC reading). They are ignored by the analysis but on disk, and printed counts or a glance at a body would expose them.

**Repair:** start the example holdout at 2026-11-05 or later, or state the overlap.

### N6 (p009.py:527; `trading_date_readings.py` (d)). The same SOL perp listed twice gives "no instrument"

Two candidates with the same symbol and first date tie, and plan2 returns `US_SKIPPED_NO_UNIQUE_INSTRUMENT`; the US venue is then unresolved (exit 3). A repeated row is unlikely, and this fails closed. Deduplicating rows that are identical would remove the case.

### N7 (p009.py:1114-1116; md:262-267). A criterion decided only by the joint (reading, 0% cash) corner is named as a reading cause only

In `fred_blocked_no_marks_negative`, C8 is true only at (×−1, 0% cash). The decision text names "the reading of the rate", not the cash series. §12 says so ("INCOMPLETE naming the reading"). §8's list of causes has a joint fill-and-cash cause but no joint reading-and-cash cause. Cosmetic.

### N8 (p009.py:110-111). Stale text in `QUALIFICATION`

It still reads "The v1.1 margin band, kept in v1.2". It should read "kept through v1.6", as md:43 does. The string is written into `results.json`.

### N9 (capture_009.py:360-362). The exit-0 refusal list is closed

A 451, 418 or 406 refusal (a WAF or geo block) on some Phase-2 dates still allows exit 0. The analysis decides correctly through the coverage rules, so this affects only what the operator is told.

### N10 (capture_009.py:279-280, 364-366). Residual signal window

A first signal that lands between the start of a `finally:` and `_Deferred.__enter__` raises before STOPPED or the record is written. The window is a few bytecodes after a phase ends normally, and it was examined in v1.2 (signal_race.py). It is negligible for an attended Ctrl-C. "Written once on every exit" is true except in this window and after SIGKILL.

## 5. Economic design (judgement)

**Costs.**
- 25 bps per side on both legs is a fair blend for one US venue stack: a retail spot or JitoSOL taker fee of tens of bps, against a few bps for the nano perp's per-contract fee. S3 at 62 bps covers the all-taker case.
- C8 and C9 are judged at S1 only. Moving the US window from S1 to S3 costs about 0.8% a year of equity on entry and exit alone (0.37% × 2 legs × 0.625 × 2 / 1.17 years), plus rebalances, and C8's 2% hurdle absorbs part of it.
- US S3 is reported. This is a judgement call, disclosed, and not stacked: the hurdle exists for it.

**Margin.**
- Leaning toward a fail, all disclosed: daily-only rebalancing, liquidation on hourly highs, idle margin cash, a 23-hour unhedged gap.
- Leaning toward a pass: C9 at 25% maintenance.
  - The venue's initial margin (the reference's example is 5000 bps) may exceed the 0.45 floor; then the policy would face margin calls the replay does not model.
  - §4 (md:133) and §11 say so. The venue-IM replay is reported, and the broker's maintenance is a live check before capital.
- The §2 table recomputes: 13.0/30.4% (v1.0), 16.0/28.0%, 7.4% at 35%.

**Benchmark.**
- DGS3MO/365 compounded daily, used from D + 1, is correct and slightly conservative.
- Two bounds (6% and 0%) suffice: every criterion is monotone in each day's cash rate, the C1 bootstrap and C7 order statistics included. So a value shared by both bounds holds on the true path.

**Primary premium.**
- Binance's 0.01%/8 h interest term on 62.5% of equity (about 6.8% a year) makes C1–C4 and C7 close to a function of public facts. §2 says so plainly.
- C5 and C6 turn on SOL's largest intraday and same-day rallies from exposed candles, which §2 treats as seen. A known rally year could decide NOT SUPPORTED from exposed data alone. That is disclosed, not hidden.

**The informative part is C8/C9.** With no interest term at the US venue, C8 needs roughly a 1 bp mean premium. The F1 rule (N1) makes INCOMPLETE a realistic outcome of a negative US answer whenever the snapshot marks are biased by about half the tiny premium. This is disclosed and fail-closed.

**Tilt.**
- Nothing toward a pass is hidden. Under an unverifiable check a pass needs ×−1 to hold. A failed check never passes. A wrong payment sign is the only unverified assumption that could flip a pass, and it is stated (md:84, md:373).
- Toward INCOMPLETE: F1 (kept), the one-shot capture, the undocumented page size (N2) and the 12-hours-a-day rule against unannounced outages.

**§2** is honest and complete. **§11** is adequate; add N2 and N5.

## 6. Fixtures and mutation design

**Reviewer mutants** (`reviewer_mutants_v16.py`, scored with the frozen `score()`):

| Mutant | Rule it changes | Result |
|---|---|---|
| `reading_false_kept` (v1.5 reviewer) | a criterion false as published stays false whatever the readings give | caught by `us_no_marks_negative` |
| `reading_lower_cash_not_merged` (v1.5 reviewer) | the 0%-cash readings are not merged | caught by `fred_blocked_no_marks_negative` |
| `level_one_sided` (new) | p009.py:634, `abs(mx / se)` becomes `mx / se` | **survives** the full frozen suite (unit tests and every world; N4); discriminating world: frozen NOT SUPPORTED, mutant INCOMPLETE |

**Untested behaviours that matter:**
- the venue formula itself (hourly TWAP, EMA 0.75, one snapshot per event). The fixture builds marks as rate × 24 plus noise, so only reviewer grids exercise it. They behave as before (`premium_grid_v16.py`: identical to v1.5);
- a page-capped or truncated funding answer (N2);
- a high-side or sign failure caused by a bias rather than a wrong unit (N1); `us_percent` and `us_x12_*` cover wrong units;
- a negative premium with only the level check informative (N4);
- the instrument's `funding_interval_minutes` other than 60 or 480 under an unverifiable check (N3).

**Shared conventions.** As before, the reference engine is independent in code but shares the document's conventions: spot notional, staking first, the cleared-date grouping, and the reading set. A shared misreading would survive both.

## 7. Trading dates (against the market-hours page)

**The fixture against the page.** `cleared_date()`, `closed()`, `CT_SWITCH` and `HOLIDAYS` (test_p009.py:248-279) match the page's table:
- trade dates roll at 4:00 PM CT;
- Friday 5:00 PM through Sunday clears as Monday;
- a holiday clears on the next trading day;
- the weekly closure is Friday 4:00–4:50 PM CT, moved to Thursday when Friday is a holiday;
- the DST instants are right.

The page lists no holiday dates; it points to a calendar. The fixture's 11 holidays are plausible and do not matter, because every calendar date is requested.

**Readings tried end to end** (`trading_date_readings.py`):
- the CT-local calendar date (a midnight CT roll) gives the pass numbers;
- moving the missing closure event to the hour that ends at the 5 PM reopen changes nothing;
- a noon-UTC roll with one lost Wednesday loses 24 hours silently and passes. This is the case §11 (md:371) discloses, now shown end to end.

**Readings checked by reasoning** (the earlier reviews ran the cleared, UTC and v1.3 groupings end to end):
- under the cleared, UTC-date, CT-local, start-of-session-date and settlement-date (T+1, T+2) readings, every window hour falls on a requested date;
- a lost date leaves at most 3 hours in some UTC day, so it is gated;
- duplicates across dates must agree; out-of-window events are ignored;
- a date the venue ignores (the "today" default) gives coverage 0, so it is gated.

## 8. Capture tool

**Preflight** (`proxy_match.py`):
- `_proxy_for()` picks the same proxy host and port as urllib's real `ProxyHandler` in all 13 environments tried (one IPv6 row differs only in bracket formatting);
- the environments: none, lower- or upper-case `https_proxy`, schemeless, portless (443), `https://` proxy, user without password, `no_proxy` suffix, `*` and upper-case, `http_proxy` or `all_proxy` only, IPv6, trailing slash;
- it sends no HTTP request to a data host and no personal data (proxy credentials only with a user and a password, as urllib does);
- it can pass while a host refuses at HTTP level. That is disclosed (md:285).

**Caps and budgets.**
- Phase 1: 105 × 1.1 s + 30 × (60 s timeout + 5 s) ≈ 2,070 s < 4,000 s. A 60 s `Retry-After` comes with a fast answer, not a timeout, so a retry never costs more than about 65 s.
- Phase 2: 40 × 60 s + 444 × 0.6 s ≈ 2,670 s < 3,600 s.
- Consecutive-failure stops at 10 and 20; at most 3 non-trading dates in a row.

**Other behaviour.**
- No redirects. One retry on 429, 5xx or a network error, never on a size cap.
- Atomic STOPPED, plan2 and record. Signals blocked from the first signal and during set-up.
- Exit codes match §9.
- Self-hash and list refusals happen before anything is created.

## 9. Checked and found correct

**Hourly order** (p009.py:944-994):
- staking first;
- the open breach at P_prev, then the hourly-high breach at (M + Q·P_prev)/(Q·(1 + mm)), else the mark;
- on a liquidation, a 1% penalty plus the perp cost, Q = 0 until 00:00;
- funding strictly inside the window, on the post-check Q at the close;
- at 00:00 the mark before any trade; the rebalance reasons in order; the integer rule (nearest count of J·R, at least one contract);
- exit at both legs' costs; the identity holds; no reachable division by zero; equity stays positive (after a high-breach liquidation M = (0.24 − cp)·Q·P_liq > 0).

**Months and cash.**
- The first month starts from the capital, the last ends at the exit equity.
- Cash is Π(1 + DGS3MO/36500) with the value dated D used from D + 1 and at most 7 days stale.
- The fallback trigger (non-200, missing receipt, size cap, wrong first line) and the two-bound rule with the joint corner.

**Statistics.** mulberry32 seed 9009, blocks of 6, indices 250/9749, halves 23/24, the top-3 drop, the sample sd, drawdown on the daily marks plus the exit equity.

**Criteria and decision.**
- C1–C9 as in §8.
- `merge_bounds` and `decide`: precedence (false outranks unresolved) and the five named causes.
- All 30 corners under an unverifiable check and the fallback: 5 readings × 3 fills × 2 cash levels.

**US window and gate.**
- The start is the first month start at or after max(first, 2025-08-01) + 2 days. The plan has 444 dates for a 2025-08-18 launch, at most 500.
- Phase-2 completion and a receipt per request are required.
- Every non-array answer is a date without events, counted by kind.
- Bad entries as defined, at most 1%. Coverage is 90% overall, 80% per month and 12 hours per UTC day (the first day has 23).
- Daily-mean sign/unit check: the noise-corrected slope, the level ratio with |t| ≥ 5, the annual cap.
- The fill is two-tailed with index floor(q(n−1)+0.5).
- The strict instrument parse; the margin read as integer bps.

**Gate A.**
- The list lines and both pins.
- The manifest's name and list hash; the input and plan pins.
- The record's protocol, tool and list hashes; `files_sha256` as an object.
- The listing against disk, ignoring only Finder files.
- Receipts against the plan and their bodies, in both phases; STOPPED reads; plan2 reproduction; READY with a readable list.
- Unreadable JSON is a problem, never a crash.
- I found no way for a tampered or partial capture to pass with the chat pin.

**Gate B.**
- Every SOL row.
- Jito entries in [T0 − 5 d, T1] with the as-of, staleness and running-maximum rules. The Jito page's example ("2025-08-15T22:55:06Z", about 1.2246) parses and lies in [1, 2].
- FRED rows and blanks.
- Binance settlements strictly inside with the 8 h 05 min edge rule.
- Klines: CHECKSUM first token, ms or µs, optional header, close and high used, no carry-forward.

**Documentation.**
- The funding reference: `symbol` required; `trading_session_date` optional (today by default); string fields with `additionalProperties: false`; only a 400 error; no pagination, units or limits.
- The instrument reference: an array; `funding_interval_minutes`, `short_initial_margin` in bps.
- Both agree with §2, §3 and §6.

Sources consulted (documentation only, no data host):
- [Coinbase Derivatives: market hours](https://docs.cdp.coinbase.com/derivatives/introduction/market-hours)
- [Coinbase Derivatives API: historical funding rates](https://docs.cdp.coinbase.com/api-reference/derivatives-api/rest-api/funding-rate/get-historical-funding-rates.md)
- [Coinbase Derivatives API: get instrument details](https://docs.cdp.coinbase.com/api-reference/derivatives-api/rest-api/instruments/get-instrument-details.md)
- [Jito stake pool API](https://www.jito.network/docs/jitosol/jitosol-liquid-staking/for-developers/stake-pool-api/)
