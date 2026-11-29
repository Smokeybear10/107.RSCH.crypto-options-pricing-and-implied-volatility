**REPAIR REQUIRED**

# Independent review of Protocol 009 v1.0 ("SOL staked carry")

Reviewer: a fresh agent doing an adversarial review before any real outcome is computed. I did not write the protocol. I only read the frozen folder `/home/claude/work/p009_frozen_v10`; I re-checked it at the end and all 10 files are still OK. All copies, scripts and outputs are in `/home/claude/work/review009`. I sent no network request and read no real data.

Every demonstration below runs synthetic worlds from the frozen generator (`test_p009.py`) through the real `capture_009.py` (on the frozen fake HTTP layer and clock) and the real `p009.py analyze`. Synthetic numbers show rules only. They say nothing about real SOL carry.

**Why REPAIR REQUIRED.**
- **F1:** a demonstrated fail-open path turns NOT SUPPORTED into PROVISIONALLY SUPPORTED.
- **F2:** the input that decides C8 (the sign and unit of the US funding rate) is never checked, although the data needed to check it is captured.
- **F3:** C8 does not require a US funding premium at all.
- **F4, F5:** several defects turn the one-shot capture into a permanent INCOMPLETE under plausible conditions.
- **F6:** some gate rules exist in the code but not in the protocol text.
- **F7:** the fixtures cannot detect a broken decision precedence, broken C1/C3/C4/C6/C7 expressions, or several broken gate rules. All 21 of my own mutants survive the 149 checks.

The criteria C1–C8 and the decision order in the code do match §8 of the document.

## 1. Reproduction

| Item | Result |
|---|---|
| `sha256sum -c protocol-009.sha256` (frozen folder) | all 10 files OK; the list's own sha256 is `599b47ae578bd94cf651d960a6b6df123462279a5fc8cf83470b3304f2dbb40c` (as expected) |
| §12 table vs list; `CAPTURE_SHA256` in `p009.py`; `plan_sha256` in the inputs | all consistent (`p009.py` 74d87724…, `capture_009.py` 7ed90a3f…, plan 57c35766…, inputs abf43ccad…) |
| CPython 3.13.18 (`python3.13 -B -I test_p009.py …`, cwd /tmp) | 149/149 pass, 33 s, cases digest `b4f1fed94a937b7fe1ccb42e7268ecdbdacb37c94be5aa6226eb8e7caadbaa92` |
| CPython 3.12.3 | 149/149 pass, 41 s, same digest |
| CPython 3.11.18 | 149/149 pass, 41 s, same digest |
| Frozen record (`synthetic-tests-009-001.json`, `protocol-009.frozen.json`) | same digest `b4f1fed9…aa92` |

The run outputs are `fixtures-3.13.json`, `fixtures-3.12.json` and `fixtures-3.11.json` (each with a `.log`) in `/home/claude/work/review009`. I deleted the work dirs afterwards. I did not run `mutate_p009.py`; I ran my own mutants instead (F7).

**Demonstration scripts** (all in `/home/claude/work/review009/demos/`, run with `python3.13 -B -I <script> <out.json>` from /tmp):

| Script | What it does | Output |
|---|---|---|
| `harness.py` | shared helpers: reuses the frozen world generator, fake network and capture runner from a copy of the folder | – |
| `demos.py` | 10 adversarial worlds | `demos-results.json` |
| `mutants.py` | 21 reviewer mutants against the full frozen suite, plus "killer" worlds | `mutants-results.json`, `mutants.log` |
| `signal_capture.py` | the real capture tool in a child process, killed by SIGTERM, SIGHUP or SIGINT | `signal-results.json` |
| `stale_tool.py` | an edited copy of the capture tool run from another folder | `stale-results.json` |

## 2. Findings (ranked by severity)

### F1 (High; can change the decision; fail-open). A missing SOL candle hides a liquidation

**Where.**
- `p009.py:559-564`: a missing candle becomes `(t, prev, prev)`, so its high equals the previous close.
- `p009.py:650-655`: the liquidation check uses `Hx = max(Hh, Pp)`.
- Gate B (`p009.py:854`; §6.B, md line 96) tolerates up to 0.5% missing hours. That is 171 of the 34,344 primary hours.

**What.** A missing hour is treated as if the price did not move. C5 (zero liquidations) hinges on the hourly high, and the protocol fills missing highs in the most favourable way for the short.

**Demonstration.** `demos.py`, entry `missing_spike_candle`:
- The frozen `liquidation` world gives **NOT SUPPORTED**: 1 liquidation; C1, C3, C4, C5 and C6 false; primary S1 excess 3.13% a year.
- Removing that world's single spike candle (2024-03-15 13:00) gives **PROVISIONALLY SUPPORTED**: 0 liquidations, every criterion true, 7.43% a year. Gate B passes because one missing hour is far inside the 0.5% tolerance.

**Scenario.** The candle file is a stored download from an earlier study. Coinbase API gaps cluster around volatile periods, which is exactly when a short could be liquidated.

**Can it change the decision?** Yes, from NOT SUPPORTED to PROVISIONALLY SUPPORTED.

**Minimal repair** (any one of these):
- (a) Require zero missing candles in the primary window while the short is open. The SOL file is already exposed, so the operator can count missing in-window hours now without computing any outcome; record the count in the protocol.
- (b) Fill a missing hour's high from a second pinned source.
- (c) Make C5 unresolved, gating to INCOMPLETE, when a missing hour falls while the short is open and the margin ratio at the last close was below about 0.5.

Also report the missing hours by date.

### F2 (High; the US gate fails open on the input that decides C8). The US funding rate's sign, unit and meaning are never checked

**Where.**
- `p009.py:367-394` (`parse_cde`), `p009.py:62` (`FUNDING_ABS_MAX = 0.01`), `p009.py:667-670` (funding paid to the short).
- §6.US (md lines 107-111).

**What.**
- The code assumes `funding_rate` is a fraction per hourly event and that a positive rate is paid by longs to shorts. Neither the protocol nor the code cites the venue's convention.
- The only guard is |rate| ≤ 1% per hourly event. That is about 87× a year, so it cannot tell a fraction from a percent (100×), or a per-hour rate from a 12-hour cumulative "settled twice daily" figure.
- The response already carries `future_mark_price` and `spot_mark_price` for every event, which would allow a sign and magnitude cross-check. The code ignores them.

**Demonstration.** `demos.py`, entry `sign_unit`:
- Every event has the future 1% **below** spot (under the usual convention shorts would pay) with a positive rate. Result: **PROVISIONALLY SUPPORTED**, with no flag.
- The fixture's hourly rates quoted in percent (100×). Every gate passes; the US annualized excess is reported as **915%**, and the decision is PROVISIONALLY SUPPORTED.
- Together with `c8_weak`: a world whose true US funding is −1.3% a year is **NOT SUPPORTED**. The same world read with the opposite sign convention would pass C8.

**Can it change the decision?** Yes. C8 is the only US-venue criterion, and the capture can happen only once.

**Minimal repair.** Pre-register a US-gate check that uses fields already captured:
- the sign of `funding_rate` agrees with the sign of (future_mark − spot_mark) on at least 80% of events where |premium| > 5 bps;
- the median of rate ÷ (premium/spot) lies in a band derived from the venue's published formula;
- |window-mean rate| × 8760 ≤ 1.0.

Cite the venue rulebook's formula and unit in §3.

### F3 (High; economic design; tilted toward a pass on the headline claim). C8 does not test whether a US premium exists

**Where.** `p009.py:941`; §8, C8 (md line 135) versus C2 (md line 129).

**What.** C2 demands at least 2% a year "as a margin for the operational, custody and venue risks the backtest omits". C8 is the only check on the venue a US account can actually use, yet it needs only US mean excess > 0: no hurdle, no confidence interval, 14 months. Staking alone nearly beats T-bills in the US window:

  excess ≈ (2/3)(staking + funding) − cash − cost drag.

**Demonstration.** `demos.py`, entry `c8_weak`:
- **Zero** US funding gives **PROVISIONALLY SUPPORTED**: US S1 excess +0.25% a year, funding component exactly 0.
- US funding of −1.3% a year gives NOT SUPPORTED.

The rough public magnitudes for the US window (JitoSOL about 7–8%, 3-month bills about 3.6–4.2%) behave the same way: C8 passes with zero, or slightly negative, US funding.

**Can it change the decision?** Yes. A US-venue excess far below the protocol's own 2% margin, or no US funding premium at all, still yields PROVISIONALLY SUPPORTED for "a US $1k–$10k account".

**Minimal repair.** C8 := US-window S1 annualized excess ≥ `HURDLE_ANNUAL`, and US-window funding component ≥ 0. State plainly that C8 has low power.

### F4 (Medium; the US gate can never pass for an early listing). The US window start disagrees with the Phase-2 request floor

**Where.**
- `p009.py:910`: the US window starts at the first month start on or after the first session date + 2 days.
- `p009.py:410`: Phase-2 requests start at max(first session, 2025-08-01).
- §5 (md line 77) versus §6.US (md line 105).

**What.** If the selected instrument's `first_trading_session_date` is on or before 2025-06-29, the US window starts on or before 2025-07-01. No funding is ever requested before 2025-08-01, so coverage is at most about 0.937, below 0.95. The US gate fails by construction, however complete the capture is.

**Demonstration.** `demos.py`, entry `early_instrument`:
- First session 2025-07-21: passes (window 2025-08 .. 2026-10, coverage 1.0).
- 2025-06-29, 2025-06-28 and 2025-06-02: all **INCOMPLETE (US venue unverified: US funding covers 0.9367 of hours)**.

**Can it change the decision?** Yes, from PROVISIONALLY SUPPORTED to INCOMPLETE. The doc expects a mid-August 2025 listing, but the rule is frozen before the instrument list is seen.

**Minimal repair.** u0 = first month start ≥ max(first + 2 days, 2025-08-01 + 2 days); or request funding from the window start.

### F5 (Medium; one-shot custody is fragile; each case gives a permanent INCOMPLETE)

The capture cannot be repeated and "a stage that gates is final for v1.0". Each item below kills the study without any data problem.

**(a) Finder `.DS_Store`.**
- Where: `p009.py:512-520`. Every file under `capture-009/` must be listed in the record.
- Opening the folder in Finder on the Mac creates `.DS_Store`. Demonstration (`demos.py`, entry `ds_store`): the pass world becomes **INCOMPLETE (data gate: A)**: "listed files differ from the files on disk".
- Repair: lock the folder read-only right after capture (`chmod -R a-w`) and tell the operator not to open it in Finder. Or pre-register that `.DS_Store` and `._*` are ignored.

**(b) SIGTERM or SIGHUP leaves no record.**
- Where: `capture_009.py:177-216`. `try/finally` only covers Python exceptions; there is no signal handler.
- Closing the Terminal window (SIGHUP) or a `kill` (SIGTERM) leaves neither `STOPPED.json` nor `capture-record-009.json`. A second capture refuses (exit 2, 0 requests), and analysis gives INCOMPLETE (A).
- Demonstration (`signal_capture.py`): SIGTERM and SIGHUP gave 35 and 36 receipts, no STOPPED, no record. A SIGINT control writes both.
- So §9's "written once on every exit … including after Ctrl-C" is false for these signals.
- Repair: install SIGTERM and SIGHUP handlers that raise KeyboardInterrupt. Document SIGKILL and power loss as unrecoverable.

**(c) The capture tool does not check itself.**
- Where: `capture_009.py:160-161` checks the frozen list in `DATA_ROOT/<study>/protocol-009`, but the code that runs, and that is hashed into the record (line 208), is `__file__`, possibly from `$PROTO` elsewhere.
- Demonstration (`stale_tool.py`): a copy run from another folder, differing by one comment, passes every refusal check and sends all **542 requests** (exit 0). Analysis then gives **INCOMPLETE (A)**: "tool hashes are not the frozen ones".
- Repair: refuse (exit 2) unless `sha_file(__file__)` equals the listed `capture_009.py` hash, or unless `dirname(__file__)` is the protocol dir.

**(d) Phase-1 fragility** (not demonstrated; reasoning).
- 99 unauthenticated POSTs at 1.1 s spacing against an API with unknown rate limits.
- Only 10 retries in total, `Retry-After` ignored, a stop after 10 consecutive failures.
- No TLS preflight. The python.org macOS build has no CA bundle until "Install Certificates" is run, which would make every request fail.
- Any of these ends in exit 1 and a permanent INCOMPLETE.
- Repair: a no-data TLS preflight before `capture-009/` is created, and a pre-registered rule that allows one new run when no 200 body was ever received (nothing was observed).

**Can it change the decision?** Each case turns any result into INCOMPLETE for v1.0. None fails open.

### F6 (Medium; doc/code mismatches on gate conditions; spurious fail-closed). Gate rules that are not in the protocol, applied outside the windows

**Binance** (`p009.py:241-274`; §6.B md lines 99-101).
- Every row of all 60 files (2021-11 .. 2026-10) is validated, not only the primary window.
- |rate| ≤ 1% and interval > 0 are applied to Binance, but §6.B lists |rate| ≤ 1% for the US venue only.
- Demonstration (`demos.py`, entry `binance_out_of_window`):
  - one rate of −1.25% on 2022-11-09, a month before the window, gives **INCOMPLETE (B)**;
  - one settlement 2 minutes off the hour in 2021-12 gives **INCOMPLETE (B)**.
- The FTX month (2022-11) is outside the window yet can gate the study.

**Jito** (`p009.py:277-302`; §6.B md line 97).
- The doc says the ratio is "within [1, 2]" at every 00:00 mark. The code applies the range, and readability, to **every** returned entry in all 99 windows.
- Window 000 is 2022-10-17 .. 11-01, which is two weeks before JitoSOL existed.
- Demonstration (`demos.py`, entry `prelaunch_kobe`): pre-launch entries with `data` 0, or `data` null, each give **INCOMPLETE (B)**, although the primary window starts 2022-12-01.

**US funding** (`p009.py:378-385`).
- One unreadable entry fails the whole US gate, whatever the coverage. Demonstration (`demos.py`, entry `cde_one_null`): one null rate out of about 10,000 gives coverage 0.99990 yet **INCOMPLETE (US)**.
- The same applies to any entry with a different `symbol` (relevant if the contract was renamed or re-listed) or a non-array body. None of these rules is listed in §6.US.

**Can it change the decision?** Yes, toward INCOMPLETE, and the text does not tell the reader these rules exist.

**Repair.**
- Validate only the observations the engine uses: Jito observations from the last one at or before T0 through T1; Binance settlements inside the window.
- Let US coverage absorb unreadable entries: treat them as missing hours, and gate only if they exceed a small count.
- List every gate rule in §6.

### F7 (Medium; the fixtures cannot see decision-relevant bugs). All 21 reviewer mutants survive the frozen suite

**Method.** `mutants.py` applies each mutant to a copy of the file. It runs the **complete** frozen suite (all 26 worlds, unit, capture-tool and loopback HTTP tests; 149 checks for `p009.py`, 18 for the capture tool), then my killer worlds.

**Result.** All 21 survive: 149/149 (or 18/18) still pass. `mutants-results.json` has the details.

| Mutant (reviewer) | What it breaks | Killer world (frozen → mutant) |
|---|---|---|
| `precedence_us_first` | checks "C8 unresolved" before "any criterion false" | primary fails and no US instrument: NOT SUPPORTED → **INCOMPLETE (US)** |
| `funding_interval_unchecked` | drops the `funding_interval_minutes = 60` gate | 480-minute instrument: INCOMPLETE (US) → **PROVISIONALLY SUPPORTED** |
| `plan2_last_ignored` | ignores the instrument's last session date | last session 2026-06-30: INCOMPLETE (coverage 0.711) → **PROVISIONALLY SUPPORTED** |
| `us_buffer_zero` | 0-day instead of 2-day US start buffer | first session 2025-08-31: window 2025-10 (13 months) → 2025-09 (14 months) |
| `plan2_no_floor` | drops the 2025-08-01 request floor | – (not exercised) |
| `c1_upper_bound`, `c3_or`, `c4_always_true`, `c6_threshold_minus_50pct`, `c7_always_true` | the C1, C3, C4, C6, C7 expressions | no fixture world has one of these as its only false criterion |
| `liq_case1_removed` | "already below 15% at the previous close" liquidation | never exercised |
| `cde_parse_lenient`, `cde_dup_ignored` | US on-the-hour, |rate| and duplicate rules | – |
| `binance_60s_and_dup_unchecked`, `kobe_range_and_dup_unchecked`, `kobe_non200_ignored` | gate-B rules | – (analysis never sees a non-200 Jito receipt) |
| `gateA_receipt_plan_match_unchecked`, `gateA_listing_unchecked`, `gateA_stopped_unchecked` | gate-A custody rules | – (no tamper test for these three) |
| `capture_ua_with_email` | puts an email address in the User-Agent | – (request headers are never asserted) |
| `capture_no_timeout` | sends requests with no timeout | – |

**Why.** The frozen 43/43 mutants test mostly the arithmetic, through the reference-engine replays. Every NOT SUPPORTED world has several false criteria, and every US-unresolved world has a passing primary.

**Can it change the decision?** Not by itself. But the precedence and the US gate are decision rules that nothing verifies.

**Repair.** Add worlds that:
- (a) fail the primary and leave the US unresolved;
- (b) fail only C1's lower bound, only C3, only C4, only C6 and only C7;
- (c) have `funding_interval_minutes` ≠ 60, an early first session, a last session before T1, and US off-hour, duplicate and wrong-symbol entries;
- (d) tamper with receipts, STOPPED and the file listing;
- (e) assert the request headers and the timeout.

Then re-run the mutation study with these mutants added.

### F8 (Medium; economic design and honesty of §2 and §11)

1. **The primary evidence is almost fixed by public facts.**
   - Binance's USDⓈ-M funding includes a fixed interest term: funding is 0.01% per 8 h whenever the premium is small, about 11% a year.
   - JitoSOL's APY is published, and the T-bill path is public.
   - So, unless there is a liquidation or a long negative-funding stretch, C1, C2, C4 (and very likely C3 and C7) follow from known numbers.
   - The margin policy (50% target, [0.30, 0.80] band, 15% maintenance) was chosen after the SOL price path was exposed (§2), so C5 and C6 are not blind either.
   - §2 is honest but incomplete: it should say that the evidential content lies mainly in C5/C6 and C8, and whether the margin parameters were chosen with SOL's largest daily rallies in view.
   - The Binance interest term may not exist at Coinbase Derivatives. The statistically strong part of the test is therefore about a venue the account cannot use (this is why F3 matters).
2. **The 15% maintenance has no source.** For a US futures broker (FCM) offering nano SOL futures, margin is set by the broker and is likely well above 15% of notional. Binance's is far lower. C5 and C6 are evaluated at 15%, which is lenient for the US account. Report a variant at a maintenance level taken from the venue, and either make it a criterion or state the gap in §11.
3. **The "$1k" end of the claim is not testable as specified.**
   - At $1,000 the long leg is L = $667. One 5-SOL contract at SOL $150, $200 and $250 leaves the account net short 0.56, 1.67 and 2.33 SOL.
   - The margin ratio at entry is 0.444, 0.333 and 0.267 (the last is already below the 0.30 band), and a rally of 25.6%, 15.9% and 10.1% liquidates.
   - The integer replay is only descriptive. Either drop "$1k" from §1 or make the $1k integer replay part of C8.
4. **Costs.**
   - S1 (10 bps per side on the JitoSOL leg) uses one recent route snapshot for 2022–2026, and assumes a cheap spot route.
   - Retail taker fees at the $0–10k tiers of major US exchanges are typically tens of bps, close to S3.
   - Fixed per-transfer costs (on-chain, withdrawal, bank or FCM transfers on each rebalance) are not modelled, and they matter at $1k.
   - C2 is evaluated only at S1, while C4 asks only S3 > 0. Consider evaluating C2 at S3, or at a middle scenario.
5. **Benchmark and omissions.**
   - DTB3 is a discount-basis rate. Dividing by 365 understates the investment yield by about 10–15 bps at 5% rates, a small tilt toward a pass. DGS3MO, or a converted rate, is the fairer series.
   - Taxes are not in "not modelled". Staking income is ordinary income, futures fall under 60/40 rules, and T-bill interest is exempt from state income tax. A pre-tax comparison favours the carry for a US filer.
   - Daily-only rebalancing (no intraday margin top-up) is conservative for C5. The 5.30% fallback is conservative. Margin cash earning nothing is conservative. These lean toward a fail and are fine.
6. **The qualification (§11 and `QUALIFICATION`) should add:** F3 (C8's bar), F8.2 (maintenance), F8.3 ($1k), taxes, transfer frictions, and the overlap of the US window with the primary window.

## 3. Notes

- **N1** (`capture_009.py:5-10`). The capture docstring is stale: it says 19 requests and "17 Jito … quarterly ranges", while the plan has 101 and 99. The docstring is printed to the operator on a usage error.
- **N2** (`p009.py:831-849`; md line 29). The FRED fallback also triggers when there is no FRED receipt at all (Ctrl-C or the time cap before request 100), and on a 200 that carries an error. The doc lists only "non-200 status or non-CSV body". This is conservative.
  - Demonstration (`demos.py`, entry `interrupt_before_fred`): the capture is interrupted at FRED, gate A passes, the fallback is used and a decision results.
  - Also, a valid CSV whose header is quoted or has trailing spaces silently switches to 5.30%.
  - The trigger is otherwise as documented, and it cannot fail open: every excess-based criterion only gets harder.
- **N3** (`p009.py:858, 864`). Gate B fails without any problem message when the FRED CSV has a header but no values, or when Jito returns only empty arrays.
- **N4** (`p009.py:717`). C6's sequence includes the exit equity after exit costs, while the doc says "daily equity marks". The effect is negligible.
- **N5** (`p009.py:591-604`). The DTB3 value dated D is used from 00:00 UTC of D, although it is published after D. This is a one-day look-ahead in the benchmark only, and immaterial. "As of" in §5 is loose.
- **N6** (`capture_009.py:132-134`). A Ctrl-C between the receipt flush and `n += 1` leaves STOPPED reads one short, so gate A fails. The window is microseconds.
- **N7.** Some malformed inputs crash `analyze` instead of producing INCOMPLETE: a corrupt record or STOPPED JSON, or a FRED body with a valid header but invalid UTF-8 later on. A crash invites ad-hoc "fixes". Catch these and gate.
- **N8.** The two custody pins (the record sha256 from the chat, and the list sha256 `599b47ae…`) are compared by hand only. Pass them to `analyze` as arguments and fail gate A on a mismatch.
- **N9.** The integer-contract drift rule (rehedge whenever the nearest contract count changes) is not in §4. The unhedged interval of up to 23 h after a liquidation, which lasts until the next 00:00, is not stated either.
- **N10.** US coverage of 0.95 sits just below 23/24 = 0.958, which a daily one-hour break would give. Any further regular gap, such as weekly maintenance, fails the gate.
- **N11.** `first_trading_session_date` with a time component, or a dashed symbol (the regex is `^[A-Z0-9]{2,16}$`), fails the US check closed. `is_perp` must be the JSON value `true`, not the string "true".
- **N12.** The component breakdown cannot be checked: the residual is a plug, so a wrong staking or funding attribution goes unnoticed. This is descriptive only.
- **N13.** The 3-month bootstrap block may understate how long funding regimes persist, which narrows the C1 interval a little.
- **N14.** The interpreter on the Mac is not pinned. The fixtures cover 3.11–3.13; macOS `/usr/bin/python3` is 3.9. The code looks 3.9-compatible, but this is untested.
- **N15.** Dead constants: `US_SESSION_MIN`, `US_SESSION_LAST`, `PROTOCOL_DIR` and `CAPTURE_DIR` (`p009.py:43-47`) are unused; plan2 reads the plan instead. Docstring: "its first full month" versus the +2-day rule. §3 says "99 windows of 15 days", but the last window is 7 days.

## 4. Checked and found correct

- **Order of hourly steps** (staking, then the liquidation check or the mark, then funding), followed by the 00:00 mark before any trade, then the rebalance. Matches §4 and the reference engine. The 00:00 funding is paid on the pre-rebalance position and falls in the month that ends at that instant.
- **Liquidation.** The breach price (M + Q·P_prev)/(1.15·Q) is algebraically right. The breach lies in [P_prev, H]. The "already below at the previous close" branch uses P_prev. The penalty and perp cost are on Q·P_liq, and Q becomes 0. Equity stays positive.
- **Funding.** Sign: positive means the short receives. Notional is Q·P at the event. Only events strictly inside the window count (t_start < t < t_end), in both windows. No funding is paid after a liquidation.
- **Rebalancing and costs.** Triggers, |ΔL| and |ΔQ|·P costs, M = E − L2 − cost, and the entry and exit costs all match the doc. No division by zero is reachable (Q > 0 and J > 0 whenever they are used).
- **Months and cash.** The first month starts from capital before entry costs and the last ends at the exit equity. Cash compounds as Π(1 + DTB3/100/365) over each month's days; x = (1+r) − (1+cash).
- **Statistics.** The circular block bootstrap (mulberry32, seed 9009, ceil(n/3) blocks, wrap-around, truncate to n, indices 250 and 9749), the halves (23/24), the top-3 drop, the sample sd and the drawdown all match §7.
- **Criteria and decision.** C1–C8 and the decision precedence match §8. The US window start and the month count match §5. US coverage is counted over the hours strictly inside the window.
- **Gate A.** The list check, input pins, plan pin, record protocol and tool hashes, list hash, record listing against disk, receipt-to-plan match (id, method, URL, body sha256), body hashes, STOPPED reads and plan2 reproduction are all implemented. A consistent rewrite of bodies plus receipts plus record is caught only by the chat pin (N8).
- **Capture tool** (by code reading):
  - no redirect is followed (`_NoRedirect`);
  - one retry after 5 s, only on 429, 5xx or a network error, within the budget;
  - spacing applies before every attempt;
  - the time cap is checked before each request; the byte cap after each body;
  - consecutive-failure stops are in place;
  - only User-Agent, Accept and Content-Type are sent, with no cookies, keys or personal data;
  - it refuses an existing `capture-009/` or a list mismatch before any request;
  - the record is written in `finally` after Ctrl-C (confirmed by the SIGINT control in `signal_capture.py`).
- **Tolerated formats.** Jito `{"ratios":[{"data","date":"…Z"}]}` (with `+00:00` and fractional seconds), FRED `observation_date,DTB3` or `DATE,DTB3` with "." and a BOM, string or numeric US funding rates, and Binance `calc_time,funding_interval_hours,last_funding_rate` are all handled.
- **Reproducibility.** The analysis is deterministic apart from `run-info.json`.
