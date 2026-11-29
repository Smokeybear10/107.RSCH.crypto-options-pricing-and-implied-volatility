# Protocol 009 v1.4: SOL staked carry (pre-registered measurement of a paid premium)

**Status.** Frozen 2026-11-26T16:01:28Z before any outcome data for this protocol was read. v1.4 repairs v1.3 after its independent review (`autopilot/reviews/review-009-v1.3-2026-11-26.md`, REPAIR REQUIRED). Each earlier version also failed its own review (`review-009-v1.0-…`, `review-009-v1.1-…` and `review-009-v1.2-…`, all REPAIR REQUIRED). All are preserved unchanged and none was run on real data: `protocol-009/` (list `599b47ae…`), `protocol-009-v1.1/` (list `f953967c…`), `protocol-009-v1.2/` (list `1e504514…`) and `protocol-009-v1.3/` (list `82fc9ce4…`).

Nothing below has been retrieved: the Jito ratio history, the Binance kline fills, the Treasury series, and the Coinbase Derivatives instrument list and funding history. The Binance funding files and the SOL hourly candles are on the Mac from earlier studies (§2). Paths are relative to `$HOME/sol-research-staging-20261115/data`. The operator is named by role.

## 1. Question
Does a delta-neutral SOL carry position beat cash for a US account of about $10,000, after retail costs and without being liquidated?

The position:
- holds staked SOL (JitoSOL);
- shorts the same quantity of SOL in a perpetual future.

A $1,000 account is reported but not claimed, because one 5-SOL contract cannot hedge it cleanly (§4).

**Who pays.**
- Stakers receive network inflation plus MEV tips, which dilute non-stakers. JitoSOL accrues them through its redemption ratio.
- When leveraged longs push a perp above its index, they pay funding to shorts.

**What the holder bears.**
- Funding can turn negative.
- A fast rally forces margin top-ups or liquidation.
- JitoSOL can trade below its redemption value in stress.
- Venue, custody and smart-contract risk.
- US venues may pay different funding than offshore ones.

This is a known trade, not a discovery. The test asks whether it survives retail frictions at a venue a US account can use.

## 2. Exposure, stated before any result
- **Data already used by earlier studies.** Protocols 001–008 used the SOL prices. Protocol 002 and the earlier funding-increment study used Binance USD-M SOLUSDT funding.
- **Much of the primary evidence follows from public facts:**
  - Binance USD-M funding includes a fixed interest term: 0.01% per 8 h whenever the premium is small, about 11% a year.
  - JitoSOL publishes its APY.
  - The Treasury path is public.
- **C1–C7 can be computed from data already on disk, to second order.** They depend on:
  - the Coinbase SOL candles used by 001–008;
  - the Binance funding used by 002 and the funding-increment study;
  - the frozen margin rule;
  - the public staking yield;
  - 15 fill candles.

  Anyone with the Mac data could therefore compute C1–C7 now, with R set to the public APY. That they have not been computed rests on trust, not on data nobody has seen. Whether 001–008 inspected SOL's intraday extremes is not recorded, so treat them as seen.
- **The margin policy was revised by the same author, with that exposure.** v1.1's band (kept through v1.4) is not uniformly stricter than v1.0's. The intraday rally that liquidates the short from the band floor is (m_low − mm)/(1 + mm):

  | | Floor | Maintenance | Rally from floor | Rally from target |
  |---|---|---|---|---|
  | v1.0 | 0.30 | 15% | 13.0% | 30.4% |
  | v1.1–v1.4 | 0.45 | 25% | 16.0% | 28.0% |
  | 35% variant | 0.45 | 35% | 7.4% | — |

  SOL's largest rallies were not inspected for this study.
- **The non-funding parts of C8 and C9** (staking, the price path, liquidations, costs and cash) are likewise computable from exposed data. Only the US venue's funding level was not inspected for this study; the venue publishes it on its site and its keyless API, so "nobody has seen it" cannot be verified.
- **The claim rests on that funding** (C8, C9) and on a later unused window (§11).
- **Earlier looks at related data.**
  - Codex's 2026-11-08 staking-carry note looked only at current Coinbase dated-futures quotes.
  - Jito exchange rates may have been seen in Codex's Jito redemption study.
- **Counted, not inspected.** The 15 missing Coinbase candles inside the window were counted to plan their fill: hour stamps only, no prices (§3).
- **The four reviews used synthetic data only.** The second to fourth read public documentation: the API references, a CFTC filing and launch news, and (the fourth) the venue's market-hours page with its trading-date table and the Jito and funding-rate API pages.

Any positive result is therefore a provisional measurement of a premium, not alpha (§11).

## 3. Data (all public, keyless; no account, key or personal data)
| Series | Source | Use | Status |
|---|---|---|---|
| SOL/USD hourly OHLC | `shared-coinbase-SOL-USD-1h/coinbase-SOL-USD-1h-2021-12-01_2026-11-15.csv` (Coinbase Exchange) | Marks, the hourly high for the liquidation check, and the funding notional | On disk, pinned (`5e41eccf…`) |
| Fill for missing candles | Binance SOLUSDT spot 1h klines from `data.binance.vision/data/spot/monthly/klines/SOLUSDT/1h/SOLUSDT-1h-{2023-03,2025-10,2026-05}.zip`, with their `.CHECKSUM` files | Close and high for the 15 Coinbase candles missing in the window (hour starts 2023-03-04 17–21h, 2025-10-25 16–20h and 2026-05-08 02–06h UTC). USDT is taken as USD | Captured; each zip must match its published sha256 |
| Binance SOLUSDT funding | `sol-funding-settlement-rebound-20261115/raw/decoded/SOLUSDT-fundingRate-YYYY-MM.csv` (60 files) | Primary premium: the rate per settlement, positive meaning longs pay shorts | On disk; each file is pinned, as are the NUL-joined digest `4fae2d11…`, the encoded file and `provenance-002.json` |
| JitoSOL/SOL ratio | Jito `kobe` API, `POST /api/v1/jitosol_sol_ratio`: 97 windows of up to 15 days (2022-11-16 .. 2026-11-02; none lies wholly before T0 − 5 days). Each entry's `date` is the instant its ratio is taken as known (an assumption: the API documents it only by example) | Staking accrual (R) | Captured |
| 3-month Treasury | FRED `fredgraph.csv?id=DGS3MO` (2022-09-01 .. 2026-11-01), investment-yield basis | Cash benchmark. If the CSV is not retrieved, cash is the constant **6.00% a year** (above any plausible value of the window: the Fed funds target peaked at 5.25–5.50%) and every criterion is also evaluated at **0%** (§8). Not retrieved means any of: a non-200 status, a missing receipt, a body cut at the size cap, or a first line that is not `observation_date,DGS3MO` or `DATE,DGS3MO` once quotes and spaces are removed | Captured (first request) |
| Coinbase Derivatives instruments | `POST https://api.exchange.fairx.net/rest/instruments` (empty filter) | Selects the US SOL perp. Its `short_initial_margin` is reported raw, and is read as a fraction when in (0, 1) or as a percent when in [1, 100]. The public reference types it as an integer (example 5000) without a unit; any other value is reported raw and its replay skipped (§4) | Captured (second request) |
| Coinbase Derivatives funding | `GET /rest/funding-rate?symbol=…&trading_session_date=…`, one per calendar date through 2026-11-04 (see the trading dates below) | US-venue premium (see the funding rule below) | Captured in Phase 2 |

**The venue's funding rule (assumed for the SOL contract, then checked).** The public API reference gives no unit or sign for `funding_rate`. The venue's CFTC filing for its US500 perp-style future (Coinbase Derivatives submission 2026-44, Appendix D) defines:
- **Premium:** the 1-hour TWAP, sampled every 3 minutes, of (futures mark − spot mark)/spot mark/24.
- **Funding rate:** 0.75 × premium + 0.25 × the previous rate. No interest term and no cap are mentioned.
- **Payment:** rate × quantity × multiplier × futures mark × −1, so a long pays when the rate is positive.
- **Timing:** no rate is published for an hour in which the market was closed throughout. Payments are aggregated at the mid-day and end-of-day margin runs.

**Trading dates (the reading the plan must survive).** The venue's market-hours page clears 24x7 products by trading date, in America/Chicago time: a Tuesday–Friday date runs from 4:00 PM CT the day before to 3:59 PM CT; Friday 5:00 PM CT through Sunday clears as Monday; a holiday clears on the next trading day; there is a weekly closure on Friday 4:00–4:50 PM CT. The funding endpoint is keyed by `trading_session_date` and documents nothing more, so either reading may hold: the cleared trading date (most likely) or the UTC date of `event_time`. The plan works under both:
- it requests every calendar date through **2026-11-04**. Under the cleared reading the window's last weekend (Friday 2026-10-30 22:00 UTC .. Saturday 23:00 UTC) belongs to Monday 2026-11-02; two more dates cover a holiday;
- a date answered **400 or 404** is read as a date without a session (no events). That is the reference's one documented error, and a weekend or holiday has no trading date under the cleared reading. A 400 on a real trading date loses its hours, which the per-day rule (§6) then catches;
- events outside the window are ignored, so extra dates cost only requests.

The protocol assumes the SOL contract uses the same rule. It verifies the sign and unit from the captured `future_mark_price` and `spot_mark_price` (§6). That check verifies the rate against the premium. It does not verify who pays: the payment sign (a long pays a positive rate) is taken from the US500 filing. The `fair_value_price` field is not used.

**Accepted one-shot risks.**
- The reference lists API-key headers for the instrument list but marks the operation as public. A 401 there leaves the US venue unresolved (exit 3).
- Jito's page documents no earliest date. JitoSOL launched on 2022-10-31; if Kobe's history starts after 2022-11-26, gate B fails permanently.
- FRED values are used from D + 1 at 00:00 UTC, and Kobe's `date` is taken as the snapshot time. Each convention allows at most about a day of look-ahead on a slowly moving series, which is negligible.

## 4. Position and accounting (`simulate` in `p009.py`)
**State.**
- J JitoSOL, a short of Q SOL, and margin cash M at the perp venue.
- Equity is E = J·R·P + M, where R is the as-of ratio and P is the close of the SOL hourly candle ending at that instant.
- Margin cash earns nothing.

**Entry, at the window start.** L = E/(1 + 0.60), J = L/(R·P), Q = L/P, and M = E − L − costs, so the short starts with margin of 60% of its notional.

**Every hour (t−1h → t), in this order:**
1. **Staking.** Staking accrues through R.
2. **Liquidation check**, if the short is open:
   - If M is already below 25% of Q·P_prev, the short closes at P_prev.
   - Otherwise, if the hour's high H (at least P_prev) would take M below 25% of Q·H, the short closes at the breach price P_liq = (M + Q·P_prev)/(1.25·Q).
   - On a liquidation the holder pays a 1% penalty plus the perp cost on Q·P_liq. Q becomes 0, and the long stays unhedged until the next 00:00 UTC (up to 23 h).
   - Otherwise the short is marked: M −= Q·(P − P_prev).
3. **Funding.** Each funding event at an instant strictly inside the window pays rate·Q·P to the short; a negative rate is paid by the short. The notional is the spot close, not the venue's futures mark × multiplier (§11).

**Every 00:00 UTC.** The equity mark is recorded before any trade. The position is rebalanced to the 60% target when any of these holds:
- the short was liquidated;
- M/(Q·P) is below 0.45 or above 0.90;
- |Q − J·R|/(J·R) > 2%; in integer-contract replays, the nearest whole-contract count for J·R differs from Q.

Rebalance costs are the JitoSOL-leg cost on |ΔL| plus the perp cost on |ΔQ|·P.

**Exit at the window end.** Both legs are closed at their costs.

**Costs per side**, as a fraction of traded notional:
- **S0:** 0.
- **S1 (base):** 25 bps on each leg, a retail mix of maker and taker fees at the $0–10k tiers. This is probably below a retail taker fee plus a swap on the JitoSOL leg and above the perp's per-contract fees; the two roughly offset.
- **S3 (stress):** 62 bps on each leg (the Kraken $2.5k-tier taker fee plus 2 bps).

Fixed transfer and withdrawal fees are not modelled. The 1% liquidation penalty applies in all scenarios.

**Maintenance.** 25% of the short notional is an assumption: the venue or the broker may require more.

**Variants** (descriptive, not decision criteria):
- maintenance 15% and 35% in the primary window;
- funding-only (R fixed at 1: spot SOL instead of JitoSOL);
- in the US window, the same engine with Binance funding instead;
- integer replays with 5-SOL contracts (at least one) for $1,000 and $10,000. The $10,000 replay is criterion C9;
- in the US window, the $10,000 replay also at 35% maintenance, and at the captured `short_initial_margin` used as the maintenance level (when it reads as a fraction or a percent, §3). The raw venue figure is reported with the results.

C9 stays at 25%. An initial margin is not a maintenance level, and a trader facing a higher venue requirement would raise the margin target, which this protocol does not test. §11 therefore makes the broker's maintenance a live check before any capital.

**Components.** Staking, the long leg's price change, the short's marks, funding, costs and liquidation penalties are attributed directly, and they sum exactly to the equity change. The identity error is reported.

## 5. Windows
- **Primary.** 2022-12-01 00:00 UTC to 2026-11-01 00:00 UTC: 47 calendar months, Binance funding.
- **US.** Coinbase Derivatives funding, from the first month start at or after max(the selected instrument's first trading session date, 2025-08-01) + 2 days, to 2026-11-01.
  - For a mid-August 2025 launch this is 2025-09 .. 2026-10, 14 months.
  - The US window lies inside the primary period. It checks the venue a US account can use, not a new period.
- **Monthly returns.**
  - r_m = E(end)/E(start) − 1. The first month starts from the capital before entry costs; the last ends at the exit equity.
  - Cash is Π(1 + DGS3MO/100/365) over the month's days, as of each 00:00 UTC. The value dated D is used from D + 1 day 00:00 UTC, because it is published after D. Under the fallback, cash is 6.00% and 0% (§8). `results.json` names the source.
  - Excess is x_m = (1 + r_m) − (1 + cash_m).

## 6. Gates
**A. Provenance and custody.** All must hold:
- `p009.py analyze` receives two pins on the command line, and both must match:
  - the capture-record sha256 pasted in the chat;
  - the frozen-list sha256.
- The frozen list `protocol-009-v1.4.sha256` matches. A line that is not "64-hex-digit hash, name" is a problem.
- `--inputs` is the frozen `protocol-009-v1.4-inputs.json`: that file name, named in the verified list with the same sha256, and a readable JSON object. A second manifest, even a byte-identical copy under another name, is a problem; nothing it names is then checked.
- Every on-disk input matches its pin, and the capture plan matches its pin.
- The capture record:
  - is protocol `009 v1.4`;
  - names the frozen `capture_009.py` (its sha256 is embedded in `p009.py`), this `p009.py` and the frozen list;
  - has `tools_sha256` and `files_sha256` as objects.
- The record lists exactly the files in `capture-009-v1.4/`, and every hash matches. Finder's `.DS_Store` and `._*` files are ignored.
- Every receipt matches its plan request (id, method, URL and request-body sha256) and its saved body.
- `STOPPED.json` read counts match the receipts.
- The frozen `plan2()` rule reproduces the saved Phase-2 plan. A plan marked READY must hold a readable request list.
- Unreadable JSON in the manifest, the record, `STOPPED.json`, receipts or plan is a problem, never a crash.

**B. Primary series.** All must hold.
- **The SOL file:** every row of the pinned file (2021-12 .. 2026-11-15, not only the window) parses, with consistent OHLC and strictly increasing hours.
- **Jito ratio windows and klines:**
  - every Jito ratio window and every kline zip and CHECKSUM file returned 200;
  - every row of the three kline files parses.
- **SOL candles:** every Coinbase candle in the window exists, or is filled from a kline whose zip matches its published CHECKSUM. There is no carry-forward.
- **Jito entries** dated inside [T0 − 5 days, T1]:
  - are readable, within [1, 2], with no conflicting duplicates;
  - entries dated outside are ignored, and an entry with an unreadable date is a problem;
  - there is an observation at or before every hour, at most 5 days old at every 00:00 UTC;
  - on the hourly as-of path from T0 (the values the accounting uses), no value is more than 0.1% below the running maximum, which catches a fall in small steps as well as a single drop. A fall between two entries before T0, or an entry replaced within one hour, is not checked; neither enters the accounting.
- **Treasury CSV**, when it was retrieved: every row is readable, values lie within [0, 20], and every day has a published value at most 7 days old.
- **Binance settlements** strictly inside the window:
  - the rate is readable with |rate| ≤ 1%, the interval is > 0, and the settlement is within 60 s of an hour;
  - there are no conflicting duplicates;
  - no gap is longer than 8 h 05 min, counting the window edges;
  - rows outside the window are ignored, except that an unreadable `calc_time` anywhere is a problem.

**US. The US-venue window.**
- **Instrument selection.**
  - Candidates have `is_perp` true (JSON true or the string "true"), a `contract_unit` naming SOL or Solana, and `contract_size` 5.
  - The earliest `first_trading_session_date` (date part) wins.
  - No instrument is selected if two candidates tie on that date, or if any candidate's symbol or first date cannot be read.
- **Phase 2 requests.** One per calendar date, from max(first session, 2025-08-01) to min(last session, 2026-11-04), at most 500 (444 for a 2025-08-18 launch). Up to about 31 of these dates fall before the window, and the last 3 after it; their events are ignored.
- **The gate requires:**
  - **Phase 2 completed.** Its `STOPPED.json` reason is `COMPLETED`, and every planned request has a receipt. A stop for any reason leaves the US venue unresolved: time cap, byte cap, consecutive failures, Ctrl-C or a closed Terminal.
  - **Every date from 2 days before the window start was retrieved:** HTTP 200 with a body that is a JSON array, or HTTP 400 or 404 (a date without a session, counted and reported). Any other status, a network error or a 200 that is not an array leaves the US venue unresolved, because its funding is unknown rather than zero.
  - `funding_interval_minutes` = 60.
  - At least 9 full months.
  - **Coverage.** Hourly funding events cover:
    - at least 90% of the hours strictly inside the US window;
    - at least **80% of the hours in every calendar month**;
    - at least **12 hours of every UTC day** in the window, including its first and last days. So no run of hours without an event is longer than 24 h, and a trading date lost under either reading (a 400 on a trading date, an empty array) empties at least one UTC day.
  - **Bad entries are at most 1% of the window's hours**, and they count as missing hours. A bad entry is any of:
    - a body that is not a JSON array (one per body);
    - an entry whose `event_time` cannot be read (anywhere);
    - inside the window: an entry of another symbol, more than 60 s off the hour, or with an unreadable rate or |rate| > 1%.
  - No conflicting duplicates.
  - **Sign and unit check.** In-window events that carry both marks are averaged per UTC day: x = mean premium/24 and y = mean rate, over days with at least 12 such events. At least 120 such days are needed. Two checks are made:
    - **Regression.** It is informative when |corr(x, y)| ≥ 0.5. It passes when the noise-corrected slope var(y)/cov(x, y) lies in [0.5, 2]. This slope is the OLS slope divided by corr²; it removes the attenuation caused by snapshot noise in the marks. A negative correlation gives a negative slope and fails.
    - **Level.** It is informative when the mean of x is at least 5 standard errors from 0, or when x has no spread. It passes when mean(y)/mean(x) lies in [0.5, 2].

    The outcome:
    - any informative check that fails fails the gate;
    - with no informative check, the sign and unit are unverifiable, and the gate fails;
    - separately, |mean rate| × 8760 ≤ 1.

    How wrong series are caught:
    - a flipped sign gives a negative slope and ratio;
    - percent units give about 100;
    - a 12-hour cumulative figure gives about 12.

    There is no binning and no ordering by the rate.

## 7. Statistics (S1 unless stated)
- **Mean monthly excess.** It is annualized as 12 × the mean and reported with the sample sd.
- **Bootstrap.** A circular block bootstrap of the mean: blocks of 6 months, 10,000 replicates, mulberry32 seed 9009. The 95% interval is sorted[floor(q·(R−1)+0.5)] for q = 0.025 and 0.975.
- **Robustness.**
  - The halves: the first floor(n/2) months and the rest.
  - The mean without the 3 best months.
- **Risk.**
  - Maximum drawdown of the daily 00:00 equity marks, followed by the exit equity.
  - Liquidations and rebalances.
- **Breakdown.** Components as a share of capital, with the identity error.
- **Where every number is reported:**
  - S0, S1 and S3;
  - the funding-only and maintenance variants;
  - the US window (S1, S3), the US-window Binance comparison and the integer replays.

  Under the cash fallback, the primary S1/S3 and the US S1/$10,000 summaries are also given at 0% cash.

## 8. Criteria and decision
| Criterion | Requirement |
|---|---|
| C1 | Mean monthly excess > 0, and its 95% interval lower bound > 0 |
| C2 | 12 × mean monthly excess ≥ 2.0% a year: a margin for the operational, custody and venue risks the backtest omits |
| C3 | Mean excess > 0 in both halves |
| C4 | S3 (62 bps per side) mean excess > 0 |
| C5 | Zero liquidations (S1, primary) |
| C6 | Maximum drawdown ≥ −10% |
| C7 | Mean excess without the 3 best months > 0 |
| C8 | US window (Coinbase Derivatives funding, S1): 12 × mean monthly excess ≥ 2.0% a year **and** the funding component ≥ 0. Low power (about 14 months, no interval required). Unresolved when the US gate fails |
| C9 | US window, $10,000 with whole 5-SOL contracts at 25% maintenance (S1): 12 × mean monthly excess ≥ 0 and zero liquidations. Unresolved when the US gate fails |

**Cash fallback.** When the FRED CSV was not retrieved, C1–C9 are evaluated twice: at 6.00% cash and at 0% cash. A criterion with the same value at both keeps it. One that differs is unresolved, because a missing input must not decide it.

**Missing US hours.** An in-window hour without a readable funding event is paid nothing in the main replay: the venue publishes no rate for an hour in which it was closed. C8 and C9 are also evaluated with every such hour filled at −A and at +A, where A = max(|1st percentile|, |99th percentile|) of the observed in-window rates (index floor(q·(n−1)+0.5)). A criterion that differs from the main replay at either fill is unresolved: missing hours must not decide it. Under the cash fallback the fills are evaluated at both cash levels, so the most favourable corner (0% cash, +A) and the least favourable (6.00%, −A) are both checked. The weekly Friday closure leaves about 61 such hours in any real window, so the fill always runs, and a C8 or C9 within its swing of the threshold (of order 0.1% a year for those hours alone) is unresolved. This is conservative by design. A is taken from the observed hours only; if the venue omitted its own most extreme hours (at most 12 a day and 10% of the window under the gate) A would not bound them (§11).

**Decision.**
1. If gate A or B fails: **INCOMPLETE (data gate)**.
2. Otherwise, if any criterion is false: **NOT SUPPORTED**. Under the fallback this means false at both cash levels. It outranks any unresolved criterion.
3. Otherwise, if any criterion is unresolved: **INCOMPLETE**, naming each cause:
   - "US venue unverified", with the gate's reasons (C8/C9);
   - "US venue unverified: hours without a US funding event decide …" (the fills);
   - "cash series not retrieved" (criteria that differ between the two cash levels);
   - "cash series not retrieved and hours without a US funding event together decide …" (criteria that differ only at 0% cash with the fill).
4. Otherwise: **PROVISIONALLY SUPPORTED**. This means a paid carry premium under retail frictions, not alpha.

## 9. Capture (operator, native, attended, once)
**Command.** `"$PY" -B -I $PROTO/capture_009.py --data-root $D`, run in Terminal on the Mac:
- with the quant-platform venv's CPython 3.13 (any Python ≥ 3.10 is accepted);
- the sandboxes cannot reach these hosts;
- attended, with the operator's approval in that session, never from a scheduled run. The capture exceeds the autopilot's default pull limits (at most 20 GETs, 5 MB and 120 s, no retries).

Do not open `capture-009-v1.4/` in Finder until the analysis has run (Finder files are ignored anyway).

**Before any request, it refuses (exit 2) if any of these holds:**
- the Python is older than 3.10;
- any file of the frozen list differs;
- the running `capture_009.py` is not the listed one (run the copy in `protocol-009-v1.4/`);
- `capture-009-v1.4/` already exists: a capture is never repeated or overwritten;
- the **TLS preflight** fails. It makes a TLS handshake with each of the four hosts and sends no HTTP request; nothing is created. It goes through the proxy urllib would use: the environment, or the macOS system settings when the environment has none, honouring `no_proxy`, reading a proxy without a scheme as `http://` and a proxy without a port on 443, and sending proxy credentials only when the proxy URL has both a user and a password, as urllib does for HTTPS.

  A TLS handshake cannot see HTTP-level refusals (a 403 for the User-Agent, a 451, a 405). A Jito refusal therefore gives exit 1, which is final for v1.4.

**Phase 1: 105 requests**, in this order:
1. the FRED CSV and the instrument list;
2. the 97 Jito ratio windows;
3. the 3 kline zips and their 3 CHECKSUM files.

Limits:
- requests at least 1.1 s apart, a 60 s timeout, bodies ≤ 20 MB, ≤ 60 MB in total;
- **≤ 4,000 s** in total, which fits 105 requests plus the whole retry budget of 30 recovered 60 s timeouts. The caps are checked before each request, so a request already in flight can add up to its timeout;
- stops after 10 consecutive failures.

**`plan2`.** The frozen rule.

**Phase 2: one funding GET per calendar date** (§6).
- Requests at least 0.6 s apart, a 30 s timeout, bodies ≤ 2 MB, ≤ 60 MB in total.
- **≤ 3,600 s** in total.
- Stops after 20 consecutive failures; retry budget 40. A 400 or 404 counts toward the stop but is not retried; under the cleared-date reading at most 3 non-trading dates are consecutive (a holiday next to a weekend).

**Every request:**
- no redirect is followed;
- at most one retry on a 429, a 5xx or a network error, after `Retry-After` (between 5 and 60 s) or 5 s;
- every final body is saved with a receipt;
- `STOPPED.json` counts the receipt lines.

**Signals and files.** SIGINT, SIGTERM and SIGHUP stop the capture.
- From the first signal, further signals are blocked until the capture record has been written. Closing a Terminal window can deliver SIGHUP twice.
- Signals are also blocked while `STOPPED.json`, the Phase-2 plan or the record is being written, and while the capture folder or a phase folder is being set up. A signal arriving then is delivered once the step can record it.
- After a signal the process ends through the interrupt (in Terminal, status 130 or similar), not with exit 0, 1 or 3. The record tells what was captured.
- `STOPPED.json`, the Phase-2 plan and the record are written atomically: a temporary file, fsync, then rename.
- The capture record is written once on every exit after `capture-009-v1.4/` is created. It is not written after SIGKILL or power loss.
- The record lists:
  - every file's sha256;
  - the tool and list hashes;
  - the phase statuses;
  - the preflight result.

**The pin.** The record's sha256 is printed.
- If nothing was printed (a closed Terminal), compute it with `shasum -a 256 capture-009-v1.4/capture-record-009.json`.
- The operator pastes it into the chat, and root records it in `autopilot/runs.ndjson`. It is passed to `analyze` as `--record-pin`.
- Only the first printed pin is valid. A capture directory deleted and captured again is detectable only through the chat and `runs.ndjson`.

**Exit codes.**
- **0:** every request of both phases returned HTTP 200 (in Phase 2 also 400 or 404, a date without a session) and Phase 2 completed. The analysis still applies every US rule.
- **1:** a Jito window or kline file is missing; the primary series cannot be built.
- **3:** the primary series are complete, but the FRED CSV, the instrument list, the Phase-2 plan or Phase 2 is missing, partial or stopped early. The analysis then decides as §8 says.

A stage that gates is final for v1.4; repairs are new versions.

**Analysis.** Run twice:

`"$PY" -B -I $PROTO/p009.py analyze --data-root $D --inputs $PROTO/protocol-009-v1.4-inputs.json --out <new dir> --record-pin <chat pin> --list-pin <list sha256>`

The two runs are compared byte for byte, except `run-info.json`.

## 10. Fixtures and mutation sensitivity
- `test_p009.py`: 825 checks, all pass on container CPython 3.13.18, CPython 3.12.3, CPython 3.11.18 with the identical cases digest `f26a77aa16e29462f07ca51b447db5f0ebcc3b7f5aad940ddd8059c6e030ba43` (the digest covers every number, decision and problem list, and excludes capture timestamps and pins).
- **94 synthetic worlds** over the real windows, each with its own pins: `binance_gap`, `binance_offhour_in_window`, `binance_out_of_window_bad`, `calm_drift`, `cash_stale`, `ds_store`, `early_instrument`, `fill_spike`, `first_late_august`, `formats`, `fred_bad_rows`, `fred_blocked`, `fred_blocked_fill_corner`, `fred_blocked_flip`, `fred_blocked_us_negative`, `fred_html`, `instrument_ambiguous`, `instrument_none`, `instrument_unreadable`, `interval_480`, `kline_checksum_bad`, `kobe_prelaunch_null`, `kobe_window_failed`, `last_session_early`, `liquidation`, `liquidation_mid`, `neg_funding`, `no_funding_drift`, `pass`, `precedence`, `ratio_drop`, `ratio_out_of_range`, `ratio_stale`, `sol_missing`, `tamper_body`, `tamper_body_and_record`, `tamper_extra_file`, `tamper_files_sha256_number`, `tamper_inputs_alt_manifest`, `tamper_inputs_manifest`, `tamper_list_stray_line`, `tamper_list_without_manifest`, `tamper_manifest_array`, `tamper_manifest_malformed`, `tamper_phase2_receipts_dropped`, `tamper_phase2_removed`, `tamper_plan2`, `tamper_plan2_no_requests`, `tamper_receipt_request_body`, `tamper_receipt_url`, `tamper_record_tools`, `tamper_record_tools_list`, `tamper_stopped_reads`, `tamper_stopped_reason`, `thin_carry`, `us_8_months`, `us_9_months`, `us_bad_few`, `us_bad_many`, `us_coverage`, `us_coverage_overall`, `us_dates_failed`, `us_dates_shifted`, `us_dates_utc`, `us_day_thin`, `us_dup_conflict`, `us_first_day_thin`, `us_gap_12h`, `us_gap_96h`, `us_head_empty`, `us_instruments_403`, `us_last_day_thin`, `us_low_funding`, `us_missing_decides`, `us_month_thin`, `us_neg_tail`, `us_negative`, `us_no_marks`, `us_noisy`, `us_nontrading_400`, `us_nontrading_404`, `us_object_body`, `us_offhour_few`, `us_percent`, `us_short`, `us_sign_flip`, `us_tail_empty`, `us_tail_truncated`, `us_trading_date_400`, `us_x12_noisy`, `us_x12_zero_mean`, `us_zero_mean_ok`, `wrong_list_pin`, `wrong_record_pin`.
  - Each world is captured by the real `capture_009.py` against a fake HTTP layer, clock and preflight, then analyzed by `p009.py` with the record and list pins. Fault worlds add slow gateways, timeouts, omitted hours and snapshot noise on the US marks (uniform within 2.5e-5 of premium/24 per event), failed, empty or non-array session dates, thin days, and non-trading dates answered 400 or 404. US events are grouped by the venue's documented cleared trading dates (America/Chicago, Friday 5 PM to Monday, holidays to the next trading day, no event in the Friday 4:00-4:50 PM CT closure); worlds also cover the UTC-date and the v1.3 grouping.
  - The `tamper_*`, `wrong_*_pin` and `ds_store` worlds edit a finished capture (a body, the Phase-2 plan, the record's tool hashes or their type, a body with a matching record, a receipt URL, a receipt request-body hash, the STOPPED read counts or reason, dropped Phase-2 receipts, the Phase-2 run folder, an extra file, a stray list line, the inputs manifest, a second manifest under another name, a numeric files_sha256, a malformed or non-object manifest, a READY plan without requests, the pins, a Finder file) and must gate or leave the US venue unresolved, except `ds_store`, which must not.
  - The primary S1 and S3 months, statistics, funding-only and maintenance variants, the US window, the US Binance comparison and the integer replays (also at 35% and at the venue initial margin) and the missing-hour fill (the hours, the two-tailed bound A, and the S1 and $10,000 replays at -A and +A at each cash level) are recomputed by an independent reference engine in the test file and agree to 1e-9 relative.
- **Unit tests** of the pure functions: each criterion C1–C9 true, false and unresolved; decision precedence, including the cash bounds; the sign/unit check (exact marks, sign flip, percent units, ×12, ×12 caught by each check alone, the correct unit passing on each check alone under noise, unverifiable series, 120 days, 12 events a day, the annual cap); the US, Jito and Binance parser rules (other symbols, |rate| caps, unreadable rates, times and bodies, conflicting duplicates); the level check at |t| between 5 and 50; the cash and missing-hour bounds, their joint corner, and how the decision names them; the venue margin units; FRED blanks and the DATE header; the Binance gap at the window edges; the ratio rule against the running maximum; the instrument rule; klines in ms and µs; the cash publication lag; engine edges.
- **Capture tests:** the preflight refuses before anything is created and follows urllib's proxy choice; the self-hash refusal; an existing capture or a list mismatch is refused; a portless proxy is reached on 443; proxy credentials only with a user and a password; FRED and the instruments go first; one retry after a 500, honouring `Retry-After` within [5, 60] s; a 3xx is not retried; Ctrl-C still writes the record; exit 1 for a missing Jito window or kline file; exit 3 for FRED, the instrument list or Phase-2 failures (a date failing with 500); exit 0 with Phase-2 dates answered 400; 12 recovered 60 s timeouts fit the Phase-1 cap; the Phase-1 and Phase-2 retry budgets and consecutive-failure stops; spacing, time and byte caps; record completeness; no temporary file left; printing to a closed terminal.
- **Signal tests:** a real subprocess about 80 requests into Phase 1 receives SIGTERM, SIGHUP or SIGINT; then two signals 1–2 ms apart; then a second signal sent from inside every file write, and a signal sent right after the capture folder or the phase folder is created, both deterministic. STOPPED and the record must be written, readable and complete each time.
- **HTTP tests** (loopback only) of the real `_http()`: a 301 is not followed, a 200 body is returned, the body cap holds, a 500 is returned with its body, and the User-Agent carries no e-mail address.
- `mutate_p009.py`: **165/165 mutants caught** (130 of `p009.py`, 35 of `capture_009.py`, including the 13 applicable v1.1 reviewer mutants, all 7 of the v1.2 reviewer's and the v1.3 reviewer's 4): 159 by failed checks, 6 by a harness error (a mutant that makes the analysis or a test crash). Each p009 mutant runs the unit tests and then every world, in groups, until a check fails; each capture mutant runs the capture, HTTP and signal tests. The mutation record names the sha256 of the six protocol files it scored (unchanged during the run), and the freeze checks them against this folder.
- The generator uses + − × ÷ only, so the cases digest is platform-independent.
- Fixtures exercise the rules, not power: no synthetic result says anything about real SOL carry.

## 11. What a result means
- **NOT SUPPORTED or INCOMPLETE.** The result is reported with every number. Nothing in 009 is retuned: not the margin target, band or maintenance, the costs, the hurdle, the windows, the venue rule or any threshold.
- **PROVISIONALLY SUPPORTED** is the strongest possible outcome: a measured premium net of modelled frictions, for an account of about $10,000. Before any capital it still needs:
  - live checks on the US venue in the operator's account: eligibility in the operator's state, actual fees, the broker's margin and **maintenance** (C9 assumes 25%; the venue's initial margin and the 35% replay are reported), funding and fills;
  - a separately frozen, genuinely unused later window on the US venue, for example 2026-11-01 .. 2027-04-30.

  The primary criteria C1–C7 are largely functions of exposed data and public facts (§2). The evidence a pass adds is C8/C9 and that later window.
- **Not modelled:**
  - venue- or broker-specific margin, beyond the reported variants;
  - auto-deleveraging, funding caps and withdrawal delays;
  - fixed transfer fees, which are material at $1,000;
  - a JitoSOL market discount beyond the leg cost;
  - the funding notional at the venue's futures mark × multiplier, and the perp's basis P&L (futures mark versus spot);
  - smart-contract, custody and counterparty risk;
  - **taxes:** staking rewards are ordinary income, US futures are taxed 60/40, and Treasury interest is exempt from state income tax. The comparison is pre-tax, which favours the carry for a US filer.
- **A missing Treasury series, or missing US hours, cannot decide a criterion** (§8), alone or together. Either can still leave the result INCOMPLETE; the weekly closure alone makes C8 or C9 unresolved when it lies within about 0.1% a year of its threshold.
- **The fill bound comes from the observed hours.** If the venue itself withheld its most extreme hours, A would not bound them. The per-day, monthly and coverage rules make a large hidden loss unlikely, but they cannot exclude one.
- **The trading-date reading is assumed, not documented** (§3). The plan covers the cleared-date reading and the UTC-date reading, and a 400/404 on any date. A venue that answered non-trading dates with another status (a 5xx, say) would leave the US venue unresolved.
- **The sign/unit check verifies the rate's formula, not who pays.** The payment sign is assumed from the venue's US500 filing (§3). The check passes ×2 and ×0.5 errors by design, and fails closed on a small snapshot bias when the mean premium is tiny.
- **The venue's margin unit is unknown** (§3, §4).
- **Not alpha.** The premium is compensation for bearing these risks.

## 12. Changes from v1.3 (answering the v1.3 review)
The economics, criteria and thresholds are unchanged from v1.3. Earlier changes are listed in each earlier version's §12.

| Review | Repair in v1.4 |
|---|---|
| F1: the last 26 hours of the US window sit in a trading date (Monday 2026-11-02) that was never requested, so the per-day rule failed on the venue's documented format | Dates are requested through 2026-11-04 (§3, §6). The fixture generator now groups events by the documented cleared-date table (America/Chicago with its DST switches, Friday 5 PM to Monday, holidays to the next trading day, the Friday closure), and the earlier groupings are kept as worlds `us_dates_utc` and `us_dates_shifted`. The pass world covers the last weekend; `us_tail_empty` now empties the Monday date that holds it |
| F2: weekend and holiday dates had to be 200 JSON arrays | A 400 or 404 is read as a date without a session (§3, §6); any other failure still gates, and the per-day rule catches a lost trading date. The capture exits 0 on such answers. Worlds `us_nontrading_400` and `us_nontrading_404` (137 non-trading dates; same numbers as pass) and `us_trading_date_400` (a trading date answered 400 is gated by the day rule); capture tests for both exit codes |
| F3: under the cash fallback the fills ran at 6.00% only, so (0%, +A) was never evaluated | The fills are evaluated at both cash levels; a criterion that differs only there is named as the joint cause (§8). World `fred_blocked_fill_corner` (the reviewer's construction: C8 true only at 0% with +A) and unit tests |
| F4: three mutants of the fill rule survived | Every world with missing hours (the pass world included, through the closure) now replays the fill independently: the hour count, A from both tails at the 1st/99th percentile, and the S1 and $10,000 replays at −A and +A at each cash level. World `us_neg_tail` (|1st percentile| > 99th) makes only the two-tailed A flip C8. The reviewer's mutants are in `mutate_p009.py` |
| N1: two unused Jito windows could end the protocol | The plan's windows start at 2022-11-16, the last window start before T0 − 5 days; 97 windows |
| N2: the level-check mutant was caught only by a test crash | The unit test no longer indexes a missing ratio |
| N3: the running-maximum text | §6.B now describes the hourly as-of path the code checks |
| N4: proxy credentials with a user and no password | Sent only with both, as urllib (capture test) |
| N5: the venue margin unit | The assumption is stated next to the raw value (`QUALIFICATION`, §3) |
| N6: a malformed or non-object manifest crashed `analyze` | A gate-A problem; nothing else is read (tamper worlds `tamper_manifest_malformed`, `tamper_manifest_array`) |
| N7, N8, N10, N11 | Stated in §2, §3, §8 and §11 |
| N9: reused variable names in `analyze` | Renamed |

## 13. Files
| File | sha256 |
|---|---|
| `p009.py` | `fc183793fbbebf1c872979391af9d0e46616249af1462b20ef0c2dc5a9140d12` |
| `capture_009.py` | `0519755b04abde30ad92bc91c1a49249031ab27553efaca079ff1b7016049d06` |
| `capture-plan-009.json` | `d16e7ab989335972e0f76d9f730393ff196632f2fb3a214b371876bdb0f3c248` |
| `protocol-009-v1.4-inputs.json` | `bed53a5be707abc7ca4c64ec1880398ab96fbacc0d6563915012a8340c0b3ab8` |
| `test_p009.py` | `7ba10d58d615f892fa58fbc30575591b31e631d6173c88439dc262d68ce345b7` |
| `mutate_p009.py` | `402426cddaec2ce200b36b9e8353c5fdba5f4b3d15fd296ef85736b1deacecf8` |
| `synthetic-tests-009-v1.4-001.json` | `b87315707dcf9b93eb0f64e8a2f9fbe4772116d4ef3c75f983366cc8f514497d` |
| `mutation-sensitivity-009-v1.4-001.json` | `6e57700ce6b05c12a4dc64ab7ccdcae6a432b4b2139dc2805c0de246d6daaf7e` |

`protocol-009-v1.4.frozen.json` records these hashes, and `protocol-009-v1.4.sha256` lists every file of this folder, including this document. Its sha256 is the `--list-pin`.

