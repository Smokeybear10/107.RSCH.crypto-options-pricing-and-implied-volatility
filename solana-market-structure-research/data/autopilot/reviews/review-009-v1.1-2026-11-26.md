**REPAIR REQUIRED**

# Independent review of Protocol 009 v1.1 ("SOL staked carry")

Reviewer: a fresh agent doing an adversarial review before any real outcome is computed. I did not write the protocol. I read the frozen folder `/home/claude/work/p009v11_final`, the v1.0 review it answers (`/home/claude/work/review009/review-009-v1.0.md`) and nothing else of the author's. All copies, scripts and outputs are in `/home/claude/work/review009v11`. I sent no request to any data host and read no real data. For public documentation I used one web search and two pages: Jito's API docs and Coinbase's Derivatives API reference on docs pages, and a CFTC filing on cftc.gov. None of these is a data host.

Every demonstration runs synthetic worlds from the frozen generator (`test_p009.py`) through the real `capture_009.py` (on the frozen fake network and clock) and the real `p009.py analyze`, or calls the frozen pure functions directly. Synthetic numbers show how the rules behave. They say nothing about real SOL carry.

**Why REPAIR REQUIRED.** Three defects can change the decision, and each is shown end to end:
- **F1 (fail-open, US gate).** A Phase 2 that stops early still passes the US gate, and the missing tail of the window is paid zero funding. One world gives NOT SUPPORTED with a complete capture. The same world gives **PROVISIONALLY SUPPORTED** when a slow gateway hits the 1,500 s cap (capture exit 0) or when Ctrl-C is pressed at 92%.
- **F2 (fail-open and fail-closed, US sign/unit check).** The venue publishes its own formula: an hourly TWAP of 3-minute samples, then an EMA with α = 0.75. Under that formula, once the captured marks are noisy, the binned slope check rejects the correct unit and accepts the 8×, 12× (and sometimes 24×) units. One world is NOT SUPPORTED in truth. Captured in the right unit it gives INCOMPLETE; reported at 12× it gives **PROVISIONALLY SUPPORTED**. Separately, breaking ties on the rate lets a rate unrelated to the premium, or even of the opposite sign, pass.
- **F3 (a missing input decides).** If the FRED CSV is not retrieved, cash is set to 5.60%. That is about 1.5 to 2 points a year above 3-month bills in the US window, roughly the size of the C8 hurdle. A FRED 403 turns PROVISIONALLY SUPPORTED into a final **NOT SUPPORTED**.

Four more findings make the one-shot capture or the claim fragile:
- **F4:** the 600 s Phase-1 cap is used up after 8 recovered timeouts, so the retry budget of 30 can never be reached.
- **F5:** a second signal 1–3 ms after the first loses the capture record.
- **F6:** §2 calls C5/C6 informative, yet both can be computed from data already on disk.
- **F7:** the venue's margin is captured but never used.

**F8:** §10 claims unit tests that do not exist, and 13 of my 14 mutants survive the frozen suite.

The criteria C1–C9, the decision precedence, the engine, the statistics and gates A and B otherwise match the document (§7 below).

## 1. Reproduction

| Item | Result |
|---|---|
| `sha256sum -c protocol-009-v1.1.sha256` (frozen folder) | all 10 files OK; the list's own sha256 is `f953967cd55d4a40ceb53c3f54db926f9046f8c0ff007b3d6ed8f0b478d4e4d8` (as expected); re-checked at the end of the review: still OK |
| §13 table, `protocol-009-v1.1.frozen.json` `files_sha256`, `CAPTURE_SHA256` in `p009.py`, `plan_sha256` in the inputs | all consistent: `p009.py` 45a248af…, `capture_009.py` 8e5ce4cb…, plan 4274148a…, inputs 4a30f988… |
| CPython 3.13.18: `python3.13 -B -I test_p009.py --protocol-dir <copy> --work <new> --out <json>` | 402/402 pass, 120 s, cases digest `a7f4143d442784dde6a758a7ac5a8287bec87f600255024961208ac2c091cecb` |
| CPython 3.12.3 | 402/402 pass, 128 s, same digest |
| CPython 3.11.18 | 402/402 pass, 125 s, same digest |
| Frozen record (`synthetic-tests-009-v1.1-001.json`, `frozen.json` `fixtures`) | same digest, 402 checks, `p009`/`capture` sha256 identical |

The three runs went in parallel on 2 cores, which is why they took longer than the 75–90 s the prompt quotes. Outputs: `fx_3.13.json`, `fx_3.12.json`, `fx_3.11.json` (each with a `.log`). I did not run `mutate_p009.py` in full. I scored 14 mutants of my own with its `score()` function (§6).

**Demonstration scripts** (all in `/home/claude/work/review009v11/demos/`; each writes the JSON named next to it):

| Script | What it shows | Output |
|---|---|---|
| `harness.py` | shared helpers: the frozen generator, fake network and analysis from the byte-identical copy | – |
| `worlds_demo.py` | full-pipeline worlds for F1 (`tail`), F3 (`fred`), F2 (`units`), F4 (`timecap`) | `worlds_A.json`, `worlds_BCD.json` |
| `units_control.py` | the truth for the F2 world (exact marks): NOT SUPPORTED | `units_control.json` |
| `premium_venue_formula.py` | F2: the frozen check on series built with the venue's published formula | `premium_venue_formula.json` |
| `premium_demo.py`, `tie_explore.py` | F2: smoothing and noise grids; tie-breaking by the rate | `premium_demo.json`, `tie_explore.json` |
| `premium_repair_check.py` | F2: the proposed repair (daily means) separates the units | `premium_repair_check.json` |
| `double_signal.py` | F5: the real capture tool in a child process gets two signals | `double_signal.json` |
| `reviewer_mutants.py` | §6: 14 reviewer mutants scored by the frozen `mutate_p009.score` | `reviewer_mutants.json`, `.log` |
| `gateA_crash.py` | N1: malformed custody files crash `analyze` | `gateA_crash.json` |
| `proxy_parse.py` | N6: how the preflight and urllib choose a proxy (parsing only) | stdout |

## 2. Earlier findings (v1.0 review) and their repairs

| v1.0 finding | Repair in v1.1 | Judgement |
|---|---|---|
| F1 missing candle hides a liquidation | 15 known gaps filled from checksum-verified Binance klines; a candle missing from both gates B; no carry-forward (`price_path`, p009.py:696-720) | **Complete.** `fill_spike` and `sol_missing` exercise it. |
| F2 US funding sign/unit unchecked | binned-slope check of rate on premium/24 plus \|mean\|·8760 ≤ 1 (p009.py:509-537) | **Partial.** It catches the sign flip and percent units only with exact marks. Under the venue's own smoothing it rejects correct data and passes 8×/12× (new F2). The 12-hour and spread unit tests claimed in §10 do not exist (new F8). |
| F3 C8 had no hurdle | C8 ≥ 2%/yr and funding ≥ 0; new C9 (p009.py:928-934) | **Complete** as a rule. The cash fallback can now decide C8 (new F3). |
| F4 early listing could never pass | US start ≥ 2025-08-01 + 2 days (p009.py:1092) | **Complete.** `early_instrument` and `first_late_august` exercise it. |
| F5 one-shot fragility | TLS preflight, self-hash refusal, SIGTERM/SIGHUP handlers, Retry-After, Phase-1 budget 30, Finder files ignored, STOPPED counts lines | **Partial.** Single signals and the self-hash are fixed and tested. But the 600 s cap makes the 30-retry budget unreachable (new F4), and a second signal loses the record (new F5). The preflight is TLS-only and cannot see HTTP-level refusals. The "one new run if nothing was observed" rule was not adopted ("repairs are new versions"). |
| F6 undocumented or out-of-window gate rules | Binance and Jito validated only in-window; US bad entries absorbed up to 1%; rules listed in §6 | **Mostly complete.** Residue: every kline row of the 3 months is validated, which §6.B does not state; whole unreadable US bodies count as one bad entry (N3, N4). |
| F7 fixtures blind to decision bugs | pure criteria/decision functions with per-criterion and precedence unit tests; worlds for each US rule; tamper worlds; reviewer mutants added | **Partial.** Precedence and every criterion are now pinned. Still untested: wrong-symbol US entries, Jito/Binance duplicate conflicts, the in-window Binance and US \|rate\| caps, the annual-rate cap, the spread rule, the 12× case, Retry-After bounds and the 9-month boundary. Thirteen of 14 reviewer mutants survive (§6). |
| F8 economic design | maintenance 25% with 15/35% variants; 25 bps; DGS3MO with a lag; 6-month blocks; claim limited to about $10,000; §2/§11 expanded | **Partial.** See new F3 (the fallback's size in the US window), F6 (C5/C6 are computable from exposed data; the new band widens the worst in-band liquidation buffer) and F7 (the venue margin is captured but unused). |
| N1–N15 | as listed in §12 | Mostly done. N7 is partial: three malformed custody files still crash `analyze` (N1 below). N14: the capture requires Python 3.10 or later, but `analyze` has no version check. |

## 3. New findings (ranked by severity)

### F1 (High; fail-open; can change the decision). A Phase 2 that stops early passes the US gate, and the tail of the window is zero-filled

**Where.**
- p009.py:1098-1112: the US gate checks only total coverage ≥ 0.90 of hours, the bad-entry fraction and the premium check.
- md:88 (§6.US).
- capture_009.py:169-171: TIME_CAP between requests.
- md:135: exit 0 "the US venue may still be … partial".
- The Phase-2 `STOPPED.json` reason is never read by `p009.py`.

**What.**
- Phase 2 requests session dates in chronological order.
- Any early stop drops a contiguous block at the **end** of the US window: TIME_CAP at 1,500 s, 20 consecutive failures, Ctrl-C, or SIGHUP when the Terminal window is closed.
- The hours in that block are simply missing, so the engine pays no funding on them.
- Coverage of 0.90 tolerates a missing tail of about 42 days. Nothing bounds a contiguous gap (Binance has its 8 h 05 min rule; the US venue has none), and nothing requires Phase 2 to have COMPLETED.

**Demonstration** (`worlds_demo.py tail` → `worlds_BCD.json`):
- The world has US funding of 6e-6/h, then a negative stretch of −4e-5/h from 2026-10-03.

| Capture | Phase-2 STOPPED | Coverage | US S1 excess | Decision |
|---|---|---|---|---|
| complete | COMPLETED, 441 reads | 1.000 | 0.82%/yr; C8 and C9 false | **NOT SUPPORTED** |
| gateway takes 3.6 s per GET (inside the 30 s timeout) | **TIME_CAP**, 411 reads; capture **exit 0** | 0.932 | 2.26%/yr | **PROVISIONALLY SUPPORTED** |
| Ctrl-C at the 412th funding GET | INTERRUPTED, 411 reads | 0.932 | 2.26%/yr | **PROVISIONALLY SUPPORTED** |

**Scenario.**
- Phase 2 takes about 4.5 minutes when the gateway is fast.
- Several stops leave a truncated tail that still clears the coverage bar:
  - a slow gateway averaging about 3.4–3.75 s per GET;
  - about 34–35 recovered 30 s timeouts;
  - 20 consecutive failures near the end;
  - Ctrl-C, or a closed Terminal window, in the last ~10% of the requests.
- If that tail is a negative-funding stretch, which is when a squeezed perp's gateway is most likely to be slow, C8 passes on funding that was never observed.

**Can it change the decision?** Yes: NOT SUPPORTED becomes PROVISIONALLY SUPPORTED.

**Minimal repair.** Treat the US venue as unresolved unless both hold:
- the Phase-2 `STOPPED.json` reason is COMPLETED and every planned request has a receipt;
- no contiguous run of missing hours inside the window exceeds, say, 72 h, and every calendar month has at least 80% coverage.

Add a `us_tail_truncated` world.

### F2 (High; fail-open and fail-closed; can change the decision). The US sign/unit check cannot separate the correct unit from 8×/12×/24× under the venue's own smoothing, and its tie-breaking leaks the rate into the binning

**Where.**
- p009.py:509-537 (`premium_checks`), p009.py:515 (sorted by `(premium/24, rate)`), p009.py:67 (band (0.25, 4)).
- md:91.

**What.**

1. **The band is too wide for the noise.**
   - The venue's formula is: Premium = TWAP over 1 hour, sampled every 3 minutes, of (F − S)/S/24; FundingRate = 0.75·Premium + 0.25·previous rate. The marks themselves are 3-minute VWAPs.
   - Source: CFTC filing, Coinbase Derivatives submission 2026-44. That filing is for its US500 perp-style future; I did not see the SOL contract's filing, and I assume the mechanism is shared.
   - The captured `future_mark_price` and `spot_mark_price` are one snapshot at the event. Regressing the smoothed hourly rate on a noisy snapshot attenuates the slope by var(signal)/(var(signal)+var(noise)).
   - The fixture's marks are built exactly as rate × 24 (slope 1.000), so this is never exercised.
   - With attenuation s, a correct series fails once s < 0.25. A k× series passes whenever 0.25/k ≤ s ≤ 4/k: for 12×, s in [0.021, 0.33]; for 8×, s in [0.031, 0.5].
   - The annual cap |mean|·8760 ≤ 1 lets 12× through at any true funding below 8.3%/yr, and 24× below 4.2%/yr.
   - The doc itself names "a 12-hour cumulative figure" as the case the check must catch. The same filing says funding is "aggregated at the mid-day and end-of-day margin runs".
2. **Ties are broken on the rate.**
   - Sorting by (x, y) puts lower rates into lower bins whenever premiums tie, as they do with tick-rounded marks. So the bin means of y increase by construction.

**Demonstrations.**

- `premium_venue_formula.py` simulates the venue formula, with hour-to-hour premium sd σm and 3-minute mark noise σe:

| σm (bps) | σe (bps) | correct (1×) | 8× | 12× | 24× |
|---|---|---|---|---|---|
| 1 | 0 | PASS 0.97 | fail 7.74 | fail 11.6 | fail 23.2 |
| 1 | 2 | **fail 0.22** | **PASS 1.78** | **PASS 2.67** | fail 5.34 |
| 1 | 4 | **fail 0.09** | **PASS 0.74** | **PASS 1.11** | **PASS 2.22** |
| 2 | 4 | **fail 0.21** | **PASS 1.66** | **PASS 2.50** | fail 4.99 |
| 4 | 8 | **fail 0.23** | **PASS 1.86** | **PASS 2.80** | fail 5.59 |

  (cells show the verdict and the binned slope; true funding about 4%/yr in every row)

- Full pipeline (`worlds_demo.py units`, `units_control.py`). True US funding is about 0.9%/yr and the marks carry about 0.7 bp of snapshot noise:
  - exact marks, correct unit (the truth): **NOT SUPPORTED**, C8 and C9 false, US excess −0.24%/yr;
  - noisy marks, correct unit: **INCOMPLETE** (slope 0.214);
  - noisy marks, rate reported at 12×: slope 2.57, US excess 5.67%/yr, **PROVISIONALLY SUPPORTED**.
- Tie-breaking (`premium_demo.py`, `tie_explore.py`). Marks are rounded to a $0.01 tick at $200 (premium mostly 0 or ±1 tick):
  - a rate unrelated to the premium passes (slope 0.44); the same data with ties broken by time gives 0.11 and fails;
  - in the `tie_explore.json` grid (rate noise 0.8–2e-5, premium sd 0.45–0.55 ticks), an unrelated rate passes in 6 of 9 cells, and an exactly sign-flipped rate (−p/24 plus noise) passes in 5 of 9 (slopes 0.34–2.4).

**Can it change the decision?** Yes, both ways:
- a correct series makes the US venue unresolved, giving INCOMPLETE instead of NOT SUPPORTED or PROVISIONALLY SUPPORTED;
- an 8×/12× series inflates US funding and turns NOT SUPPORTED into PROVISIONALLY SUPPORTED.

**Minimal repair** (validated in `premium_repair_check.py`, 24 venue-formula cases):
- Average the rate and the snapshot premium/24 over each UTC day.
- Regress the daily means with no binning and no tie-break on the rate.
- Correct for the noise in the marks: β = slope / corr². The smoothed rate itself is nearly noise-free.
- Pass when corr ≥ 0.5 and β is in [0.5, 2]. When |corr| < 0.5 the series is "unverifiable". Anything else fails, including a sign flip (corr < 0).
- Result:
  - The correct unit passes in 23 of 24 cases (β 0.98–1.03) and is unverifiable in 1 (8:1 noise ratio).
  - It never fails.
  - No 8×, 12× or 24× series passes (β ≈ 8, 12, 24).
- Without the corr² correction, the daily-mean slope alone falls to 0.19–0.60 at 4:1 to 8:1 noise, and one 8× series then passes. So the correction matters.
- Also pre-register the unit of `funding_rate` from the venue's rulebook in §3. The public API reference (docs.cdp.coinbase.com, `GET /rest/funding-rate`) gives no unit or sign for `funding_rate`. It also lists a `fair_value_price` field that the protocol ignores.

### F3 (High–Medium; a missing input decides; can change the decision). The 5.60% fallback turns a FRED failure into a final NOT SUPPORTED

**Where.** p009.py:75, p009.py:1044-1046; md:30, md:63.

**What.**
- Any non-200, a missing receipt, or an unexpected first line silently replaces DGS3MO with 5.60% for both windows.
- That is conservative for a pass. But the decision stays final ("nothing in 009 is retuned").
- In the US window, public Fed decisions put 3-month bills at roughly 3.5–4.1%. The fallback therefore overstates cash by about 1.5–2 points a year, which is the whole C8 hurdle.
- So a FRED 403, two 5xx in a row, or a stop before the FRED request (the 106th of 107) nearly fixes C8 = false, whatever the venue paid.

**Demonstration** (`worlds_demo.py fred` → `worlds_A.json`; US funding 6e-6/h, fixture FRED level 4.00%):

| FRED | Primary S1 | US S1 | Decision |
|---|---|---|---|
| retrieved | 5.87%/yr | 2.48%/yr | **PROVISIONALLY SUPPORTED** |
| 403 (fallback 5.60%) | 4.26%/yr | 0.87%/yr, C8 false | **NOT SUPPORTED** |

**Can it change the decision?** Yes: PROVISIONALLY SUPPORTED becomes NOT SUPPORTED, from a capture failure rather than from the venue's data. The prompt's definition of fail-open (a missing input yielding NOT SUPPORTED instead of INCOMPLETE) applies.

**Minimal repair.**
- Under the fallback, also evaluate the excess-based criteria (C1–C4, C7, C8, C9) with cash at a lower bound, for example 0, or the window's minimum DGS3MO from public knowledge, frozen now.
- A criterion false at 5.60% but true at the bound becomes unresolved, giving INCOMPLETE (data gate: cash).
- And move `fred-dgs3mo` (and `cde-instruments`) to the front of Phase 1 (F4).

### F4 (Medium; one-shot fragility; permanent INCOMPLETE). The 600 s Phase-1 cap makes the retry budget of 30 unreachable, and FRED and the instrument list come last

**Where.**
- `capture-plan-009.json` phase-1 limits: `seconds` 600, `retries_total` 30, `timeout_s` 60.
- capture_009.py:169-171 (cap checked before each request) and capture_009.py:183-187 (one retry after 5–60 s).
- Request order: plan lines 1147 and 1153 put `fred-dgs3mo` and `cde-instruments` at indices 105–106.
- md:125, md:166 (the "Phase-1 retry budget 30" repair).

**What.**
- 107 requests at 1.1 s take 118 s. Each recovered timeout costs 60 s plus 5 s plus the retry, about 65 s.
- So 8 recovered timeouts, about a quarter of the "budget", exhaust 600 s. A Retry-After of 60 s on 429 responses behaves the same.
- Because FRED and the instrument list are the last two Phase-1 requests, a stop just after the klines exits **0** with no cash series (F3's fallback) and no US venue (the decision cannot exceed INCOMPLETE). The operator is told the capture succeeded.

**Demonstration** (`worlds_demo.py timecap`):
- 7 recovered timeouts on Jito windows: COMPLETED in 571.7 s, exit 0, PROVISIONALLY SUPPORTED.
- 8: **TIME_CAP** after 81 reads, exit **1**, **INCOMPLETE (data gate: B)**. That is permanent for v1.1.

**Can it change the decision?** It turns any result into INCOMPLETE (a new version is needed). With F3 it can also give a NOT SUPPORTED. It does not fail open.

**Minimal repair.**
- Set the Phase-1 cap consistent with the budget, e.g. 118 s + 30 × 125 s ≈ 3,900 s, or a no-progress timer.
- Put FRED and the instrument list first.
- State in §9 that exit 0 can still mean "no FRED, no US venue".

### F5 (Medium; custody hole; fail-closed). A second signal within milliseconds of the first loses the capture record or STOPPED.json

**Where.**
- capture_009.py:283-284: the `finally` restores the default SIGTERM/SIGHUP handlers **before** writing the record at capture_009.py:285-297.
- capture_009.py:207-215: `run_phase`'s `finally` writes STOPPED with no protection.
- md:133 ("written once on every exit … including … SIGHUP (closing the Terminal window)").

**What.**
- Closing a Terminal window can deliver SIGHUP twice: the tty hangup to the foreground process group, then the shell's own HUP to its jobs.
- A second SIGHUP or SIGTERM after the handlers are restored kills the process mid-record.
- A second SIGINT raises inside either `finally`.
- The record is not written atomically, so it can also be left truncated.

**Demonstration** (`double_signal.py` → `double_signal.json`). The real tool runs in a child process, blocked on Phase-2 request 400 with about 510 files on disk, and receives two signals Δ apart (3 trials each):

| Signal | single | Δ = 0 | Δ = 1 ms | Δ = 3 ms | Δ ≥ 10 ms |
|---|---|---|---|---|---|
| SIGHUP | 3/3 OK | 3/3 OK | **2/3 no record** | **3/3 no record** | 3/3 OK |
| SIGTERM | 3/3 OK | **2/3 no STOPPED** | **2/3 no record** | **3/3 no record** | 3/3 OK |
| SIGINT | 3/3 OK | 3/3 OK | **1/3 no record** | **3/3 no record** | 3/3 OK |

The window grows with the number and size of files to hash and with disk latency (Spotlight, FileVault).

**Can it change the decision?** No record (or no STOPPED) means gate A fails forever: INCOMPLETE for v1.1. It does not fail open.

**Minimal repair.**
- At the start of both `finally` blocks, set SIGINT, SIGTERM and SIGHUP to `SIG_IGN`.
- Write STOPPED and the record to a temp file, `fsync`, then `os.replace`.
- Restore the handlers last.
- Add a double-signal test.

### F6 (Medium; honesty of §2; affects what a pass means). C5 and C6 are computable today from exposed data, and the v1.1 band widened the worst in-band buffer

**Where.** md:16-17 (§2), `QUALIFICATION` (p009.py:85-101), md:169 (F8 repair).

**What.**
- §2 says "the informative parts are C5 and C6 … and C8 and C9". But C5 and C6 depend only on:
  - the pinned Coinbase SOL candles (used by 001–008);
  - the Binance funding (used by 002 and the funding-increment study);
  - the frozen margin rule;
  - the Jito ratio, whose effect on M is second order and whose level is the public APY;
  - 15 fill candles.
- Anyone with the Mac data could compute C5/C6 now, with R ≈ public APY. Their blindness rests on trust, not on unseen data. Only C8/C9 rest on data no one has seen.
- The v1.0 → v1.1 margin change was made by an author with that exposure, and it is presented as stricter. The intraday rally that liquidates from the band floor, (m_low − mm)/(1 + mm), went from **13.0%** (v1.0: 0.30 floor, 15%) to **16.0%** (v1.1: 0.45 floor, 25%). The worst in-band state became more tolerant, not less. From the target it fell slightly (30.4% to 28.0%). At the 35% variant it is 7.4%.
- "SOL's largest rallies were not inspected for this study" leaves open whether 001–008 inspected them.

**Can it change the decision?** No. It changes what a pass of C5/C6 is evidence of.

**Minimal repair.**
- State in §2 and `QUALIFICATION` that C1–C7 are, to second order, a function of data already on disk.
- State which earlier protocols computed SOL intraday or daily extremes.
- Rest the claim on C8/C9 and the later unused window.

### F7 (Low–Medium; economic design). The venue's margin is captured but never used; the US replays run only at an assumed 25% maintenance

**Where.**
- p009.py:463: `short_initial_margin` and `long_initial_margin` are copied from the instrument list into `selected` and then ignored.
- p009.py:1128-1130: US replays use `PRM` (25%) only. Maintenance variants are primary-only (p009.py:1073-1075).
- md:54, md:112.

**What.**
- C9 asks a $10,000 whole-contract account to survive at a 25% maintenance it may not have. The fixture's own SOL perp record carries `short_initial_margin` "0.4".
- If the venue or the FCM requires about 40% initial and about 35% maintenance, a short at the 0.45 band floor is a 7% rally from liquidation, and C9 (and the "about $10,000" claim) is lenient.
- If the venue requires less, it is strict. Either way the protocol already holds the number and does not use it.

**Can it change the decision?** Not on the frozen data path. It changes what PROVISIONALLY SUPPORTED claims for the US account.

**Minimal repair.**
- Run the US S1 and $10,000 integer replays also at max(25%, the captured short margin × a frozen factor) and at 35%.
- Make C9 use the stricter one, or at least name the venue figure in `QUALIFICATION`.

### F8 (Low–Medium; doc/test mismatch; fixtures). §10 claims tests that do not exist, and important gate rules are unpinned

**Where.** md:145 versus test_p009.py:858-871.

**What.**
- §10 lists premium-check unit tests for "12-hour cumulative" and "too little spread". Neither exists. The unit tests cover only slope 1, the sign flip, percent units and too few marks.
- Phase-1 retries and the Phase-1 consecutive-failure stop are untested (only Phase 2's are).
- No test asserts Retry-After's bounds.
- Thirteen of 14 reviewer mutants survive the full frozen suite (§6).

**Can it change the decision?** Not by itself. It leaves F2 invisible to the fixtures, and it misstates the evidence in the pre-registration.

**Minimal repair.**
- Add the two claimed unit tests: a ×12 series, and a spread below 1e-6.
- Add worlds for each surviving mutant (§6).
- Add worlds for F1 (a truncated tail) and F2 (noisy marks).
- Correct §10.

## 4. Notes

- **N1** (p009.py:582, 658, 687). Three malformed custody files crash `analyze` instead of gating (`gateA_crash.py`):
  - a stray line in the list file: `ValueError` at `ln.split(None, 1)`;
  - a record whose `tools_sha256` is a list: `AttributeError`;
  - a plan2 file with status READY but no `requests`: `KeyError`.
  All three also break a pin, so they fail closed. But §6.A promises "a problem, never a crash".
- **N2** (p009.py:734; md:78). "Never falling by more than 0.1%" is checked step by step, so a cumulative fall in small steps passes. Say so, or check against the running maximum.
- **N3** (p009.py:324-326). Every row of the three kline months is validated, and one malformed unneeded row gates B. §6.B does not say so, and the F6 repair claims "validation limited to the data the engine uses".
- **N4** (p009.py:480-490). Bad US entries also include whole bodies that are not JSON or not arrays (one per body) and unreadable `event_time` anywhere, not only "inside the window" as md:89 says.
- **N5** (p009.py:456-459). A SOL perp candidate with an unreadable first-session date is skipped with only a plan2 problem note, so a later-listed decoy can win the selection. Make an unreadable candidate block the selection (no instrument).
- **N6** (capture_009.py:93-112; `proxy_parse.py`). The preflight reads only `HTTPS_PROXY`/`https_proxy`, while urllib also honours `NO_PROXY` and, on macOS, the System Settings proxies.
  - A schemeless `HTTPS_PROXY=proxy:3128`, which urllib accepts, makes the preflight connect to host `None` and refuse. That refusal is recoverable, since nothing is created.
  - The other direction (preflight direct, urllib through a system proxy) can pass the preflight while every request goes elsewhere.
  - Use `urllib.request.getproxies()` and `proxy_bypass()` in the preflight.
- **N7.** A TLS handshake cannot see HTTP-level refusals: a WAF 403 on the fixed User-Agent, a geo 451, or a 405 if `/rest/instruments` is not a POST. A Jito refusal is exit 1, final for v1.1. Jito's public docs do match the planned body (`range_filter` only, no `bucket_type`) and the response shape `{"ratios":[{"data","date"}]}` with one entry per day at about 22:55 UTC.
- **N8.** After SIGHUP the final `print` of the record sha256 goes to a dead tty and raises. The record is already on disk, but §9 should tell the operator to compute the pin with `shasum -a 256` if nothing was printed.
- **N9.** Kobe's `date` (about 22:55 UTC daily) is taken as the as-of instant. If it labels a day's value computed later, R leads by at most a day. This is immaterial (about 0.02% of accrual), but "as-of" should be defined.
- **N10.** Funding notional uses the Coinbase spot close rather than the venue's futures mark × multiplier, and the perp's own basis P&L (the perp versus spot marks) is not modelled. Add both to §11.
- **N11.** A repeated capture (the operator deletes `capture-009-v1.1/` and reruns) is detectable only through the chat log and `runs.ndjson`. Say in §9 that the first printed pin is the only valid one.
- **N12.** Phase 2 starts at max(first session, 2025-08-01), while the window starts at 2025-09-01 at the earliest. 14–31 requests are spent outside the window and count against the 1,500 s cap (F1, F4).
- **N13.** The FRED trigger list in md:30 omits a 200 marked `BODY_TOO_LARGE`. It is trivial and conservative.
- **N14.** Costs. S1's 25 bps per side is probably below a $0–10k retail taker fee on the JitoSOL leg (a spot taker fee plus a swap). It is probably above the perp leg's per-contract fees. The two roughly offset, so this is not a tilt, but §4 should say so.
- **N15.** `mutation-sensitivity-009-v1.1-001.json` embeds absolute scratch paths from the author's machine in three traces. It is harmless, but not portable.

## 5. Economic design (judgement)

- **Costs.** About right in total (N14). C4 at 62 bps is a useful stress. Fixed transfer fees and taxes are disclosed in §11.
- **Margin policy.** Daily-only rebalancing on hourly highs, with no intraday top-up, leans toward a fail on C5, and margin cash earning nothing also leans toward a fail. Both are fine. But the 25% maintenance has no venue source, the captured venue margin is unused (F7), and the new band is more tolerant at the floor than v1.0's (F6).
- **Benchmark.** DGS3MO compounded daily at /365 slightly favours cash, so it is conservative. The one-day lag is harmless. The 5.60% fallback is not merely conservative: it is the size of the hurdle in the US window (F3).
- **Binance as the primary premium with a US check.** Sound in structure: the decision requires C8/C9. But the US check is the weak link (F1, F2), and C8 has no uncertainty requirement (14 months, acknowledged).
- **Hurdle.** 2%/yr on equity for C2/C8 is reasonable. C9 at ≥ 0 is a weaker complement, which is fine.
- **Tilt.** Toward a pass: F1, F2 (12×), F7, and pre-tax (disclosed). Toward a fail: F3, F4/F5 (INCOMPLETE), daily-only rebalancing, and unpaid margin cash. Nothing in the primary is stacked. Its result is mostly known from public facts, as §2 says, and C5/C6 are computable from exposed data (F6).
- **§2** is honest about the public facts but overstates the blindness of C5/C6 (F6).
- **§11** is adequate on live checks and the later window. It should add:
  - the venue margin (F7);
  - basis and futures-mark effects (N10);
  - that C1–C7 are a function of exposed data (F6);
  - that a FRED failure can decide the result (F3).

## 6. Fixtures and mutation design

**Reviewer mutants** (`reviewer_mutants.py`; each is scored by the frozen `mutate_p009.score`: unit tests, then every fixture group until a check fails; capture mutants run the capture, HTTP and signal tests):

**13 of 14 survive.** Every check passes (`reviewer_mutants.json`):

| Mutant | Rule it removes | Result |
|---|---|---|
| `premium_band_accepts_x12` | slope band (0.25, 4) → (0.25, 13): 12× units pass | **survives** (§10 claims a 12-hour test) |
| `premium_spread_unchecked` | the premium/24 spread ≥ 1e-6 rule | caught only by a harness crash (`ZeroDivisionError` at zero spread); a spread in (0, 1e-6) is untested |
| `premium_annual_cap_removed` | \|mean rate\|·8760 ≤ 1 | **survives** |
| `cde_symbol_unchecked` | US entries of another symbol are bad | **survives** |
| `cde_rate_cap_removed` | US \|rate\| ≤ 1% | **survives** |
| `kobe_dup_ignored` | Jito conflicting duplicates | **survives** |
| `kobe_unreadable_date_ignored` | a Jito entry with an unreadable date is a problem | **survives** |
| `binance_dup_ignored` | Binance conflicting duplicates | **survives** |
| `binance_rate_cap_removed` | in-window Binance \|rate\| ≤ 1% | **survives** |
| `us_min_months_8` | US minimum 9 months → 8 | **survives** |
| `fund_gap_edges_ignored` | the window edges in the Binance 8 h 05 min gap rule | **survives** |
| `phase2_dir_absent_ignored` | "phase-2 run directory absent" | **survives** |
| `retry_after_cap_ignored` (capture) | Retry-After capped at 60 s | **survives** |
| `retry_after_floor_ignored` (capture) | Retry-After floor of 5 s | **survives** |

Each of these is a documented gate or capture rule in §6/§9 that no fixture pins. None changes a fixture outcome.

**Untested behaviours that matter** (beyond the survivors):
- a truncated Phase-2 tail (F1);
- noisy or smoothed marks, and tick-rounded marks (F2);
- a FRED failure that flips a criterion (F3; `fred_blocked` passes with room to spare);
- a Phase-1 time cap under realistic timeouts (F4; the cap test sets `seconds` to 3);
- double signals (F5);
- malformed custody JSON (N1);
- the window-edge part of the Binance gap rule;
- the US 9-month and 0.90 boundaries;
- the 1% bad-entry boundary;
- a liquidation in the US window that makes C9 false end to end.

Every NOT SUPPORTED world fails for one designed reason, which is an improvement on v1.0. But no world has noisy US marks or a partial Phase 2.

## 7. Checked and found correct

- **Hourly order** (staking, then the liquidation check or the mark, then funding), then the 00:00 mark before any trade, then the rebalance. Funding at 00:00 is paid on the pre-rebalance position and belongs to the month that ends there. This matches §4 and the reference engine.
- **Liquidation.**
  - The "already below 25% at P_prev" branch closes at P_prev (unit-tested).
  - The breach price (M + Q·P_prev)/(1.25·Q) lies in [P_prev, H].
  - The penalty and perp cost are on Q·P_liq, and Q becomes 0.
  - No funding is paid while unhedged. The rehedge happens at the next 00:00.
  - Equity stays positive: M ≥ (0.25 − 0.01 − 0.0062)·Q·P_liq after a liquidation, and |rate| ≤ 1% bounds the "already below" case.
- **Funding.** Positive means the short receives. The notional is Q·P at the event. Only events strictly inside the window count, in both windows (unit-tested at the edges).
- **Rebalancing.** The band triggers are strict inequalities. The 2% drift rule holds, and so does the integer rule (nearest whole-contract count of J·R versus Q, at least one contract). The costs are |ΔL| and |ΔQ|·P, and M = E − L2 − cost. Entry and exit costs are as documented. No division by zero is reachable (J, Q > 0 when used; the spread rule guards the slope).
- **Months and cash.** The first month starts from capital before entry costs and the last ends at the exit equity. Cash is Π(1 + DGS3MO/100/365) with the value dated D used from D + 1 day. Staleness is ≤ 7 days, and x = (1 + r) − (1 + cash). The FRED fallback trigger matches md:30, apart from N13.
- **Statistics.** All match §7:
  - the circular block bootstrap (mulberry32 seed 9009, blocks of 6, ceil(n/6) starts, wrap, truncate; indices 250/9749);
  - halves 23/24, the top-3 drop and the sample sd;
  - the drawdown on daily marks plus the exit equity.
- **Criteria C1–C9 and the decision precedence** match §8 exactly: gates, then any false criterion, then unresolved, then supported.
- **The US window start** (max(first, 2025-08-01) + 2 days, then the next month start), the month count, coverage over the hours strictly inside the window, `funding_interval_minutes` = 60, and the 1% bad-entry rule all match the doc.
- **Instrument rule.** JSON `true` or the string "true", `contract_unit` naming SOL/Solana, size 5, earliest date, a tie meaning no instrument. The plan2 date range and the 500 cap match. Plan2 reproduction is checked in gate A.
- **Gate A.**
  - The list check, both pins, input pins and the plan pin.
  - The record's protocol, tool and list hashes.
  - Listing against disk, ignoring `.DS_Store` and `._*`.
  - Receipt-to-plan match (id, method, URL, request-body sha256), body hashes, and STOPPED reads equal to the receipt lines.
  - All checked. With the record pin from the chat, I found no way for a tampered capture to pass.
- **Gate B.**
  - Jito: only entries in [T0 − 5 d, T1] are validated, an unreadable date is a problem, and as-of, staleness and the step-drop rule are applied.
  - Binance: only in-window settlements are validated, and the 8 h 05 min gap rule includes the window edges.
  - Klines: the CHECKSUM is matched, ms and µs timestamps are accepted, the close and high are used, and a candle missing from both sources gates.
- **Tolerated formats.** These are handled and fixture-tested:
  - Jito `{"ratios":[{"data","date":"…Z"}]}` (with `+00:00` and fractions);
  - FRED `observation_date,DGS3MO` or `DATE,DGS3MO`, quoted, with "." or blank;
  - kline zips with `<sha256>  <name>` CHECKSUM files;
  - Coinbase Derivatives arrays with string or numeric rates and fractional `event_time`;
  - Binance `calc_time,funding_interval_hours,last_funding_rate`.
  The planned Jito body matches Jito's public docs.
- **Capture tool.**
  - It refuses before any request (exit 2) on Python < 3.10, a list mismatch, a non-frozen running copy, an existing capture directory, or a failed preflight. Nothing is created.
  - The preflight sends no HTTP request to the data hosts: only SNI, plus a CONNECT with the proxy's own credentials to the proxy.
  - No redirect is followed. There is one retry on 429, 5xx or a network error, within the budgets, after Retry-After clamped to 5–60 s.
  - Spacing is applied before every attempt. The byte and time caps work, and so do the consecutive-failure stops.
  - The User-Agent is fixed (no e-mail, cookie or key).
  - A single SIGINT, SIGTERM or SIGHUP writes STOPPED and the record (tested; confirmed in `double_signal.py`).
- **Reproducibility.** The fixtures are byte-identical across 3.11, 3.12 and 3.13. The analysis is deterministic apart from `run-info.json`.

Sources consulted for public formats (not data hosts): [Jito stake pool API docs](https://www.jito.network/docs/jitosol/jitosol-liquid-staking/for-developers/stake-pool-api/), [Coinbase Derivatives API: get historical funding rates](https://docs.cdp.coinbase.com/api-reference/derivatives-api/rest-api/funding-rate/get-historical-funding-rates.md), [CFTC filing, Coinbase Derivatives submission 2026-44 (perp-style funding formula)](https://www.cftc.gov/filings/ptc/ptc07302612474.pdf).
