# Protocol 009 v1.6: SOL staked carry (pre-registered measurement of a paid premium)

**Status.** Frozen 2026-11-26T20:23:43Z before any outcome data for this protocol was read. v1.6 repairs v1.5 after its independent review (`autopilot/reviews/review-009-v1.5-2026-11-26.md`, REPAIR REQUIRED). Each earlier version also failed its own review (`review-009-v1.0-…` to `review-009-v1.4-…`, all REPAIR REQUIRED). All are preserved unchanged and none was run on real data: `protocol-009/` (list `599b47ae…`), `protocol-009-v1.1/` (list `f953967c…`), `protocol-009-v1.2/` (list `1e504514…`), `protocol-009-v1.3/` (list `82fc9ce4…`), `protocol-009-v1.4/` (list `aeed76d4…`) and `protocol-009-v1.5/` (list `58051185…`).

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
- **The margin policy was revised by the same author, with that exposure.** v1.1's band (kept through v1.6) is not uniformly stricter than v1.0's. The intraday rally that liquidates the short from the band floor is (m_low − mm)/(1 + mm):

  | | Floor | Maintenance | Rally from floor | Rally from target |
  |---|---|---|---|---|
  | v1.0 | 0.30 | 15% | 13.0% | 30.4% |
  | v1.1–v1.6 | 0.45 | 25% | 16.0% | 28.0% |
  | 35% variant | 0.45 | 35% | 7.4% | — |

  SOL's largest rallies were not inspected for this study.
- **The non-funding parts of C8 and C9** (staking, the price path, liquidations, costs and cash) are likewise computable from exposed data. Only the US venue's funding level was not inspected for this study; the venue publishes it on its site and its keyless API, so "nobody has seen it" cannot be verified.
- **The claim rests on that funding** (C8, C9) and on a later unused window (§11).
- **Earlier looks at related data.**
  - Codex's 2026-11-08 staking-carry note looked only at current Coinbase dated-futures quotes.
  - Jito exchange rates may have been seen in Codex's Jito redemption study.
- **Counted, not inspected.** The 15 missing Coinbase candles inside the window were counted to plan their fill: hour stamps only, no prices (§3).
- **The six reviews used synthetic data only.** The second to sixth read public documentation: the API references, a CFTC filing and launch news; the fourth to sixth the venue's market-hours page with its trading-date table and the Jito and funding-rate API pages; the fifth and sixth also the instrument-details reference. For v1.5 the author read the market-hours page again (the Friday-holiday maintenance move). From those pages: `trading_session_date` is optional ("defaults to today's date"); the funding response documents no units and no pagination (example `funding_rate` "0.000100", `event_time` on the hour); `short_initial_margin` is in basis points; `funding_interval_minutes` has the example 10. Nothing there contradicts this protocol. No funding level or price was looked up.

Any positive result is therefore a provisional measurement of a premium, not alpha (§11).

## 3. Data (all public, keyless; no account, key or personal data)
| Series | Source | Use | Status |
|---|---|---|---|
| SOL/USD hourly OHLC | `shared-coinbase-SOL-USD-1h/coinbase-SOL-USD-1h-2021-12-01_2026-11-15.csv` (Coinbase Exchange) | Marks, the hourly high for the liquidation check, and the funding notional | On disk, pinned (`5e41eccf…`) |
| Fill for missing candles | Binance SOLUSDT spot 1h klines from `data.binance.vision/data/spot/monthly/klines/SOLUSDT/1h/SOLUSDT-1h-{2023-03,2025-10,2026-05}.zip`, with their `.CHECKSUM` files | Close and high for the 15 Coinbase candles missing in the window (hour starts 2023-03-04 17–21h, 2025-10-25 16–20h and 2026-05-08 02–06h UTC). USDT is taken as USD | Captured; each zip must match its published sha256 |
| Binance SOLUSDT funding | `sol-funding-settlement-rebound-20261115/raw/decoded/SOLUSDT-fundingRate-YYYY-MM.csv` (60 files) | Primary premium: the rate per settlement, positive meaning longs pay shorts | On disk; each file is pinned, as are the NUL-joined digest `4fae2d11…`, the encoded file and `provenance-002.json` |
| JitoSOL/SOL ratio | Jito `kobe` API, `POST /api/v1/jitosol_sol_ratio`: 97 windows of up to 15 days (2022-11-16 .. 2026-11-02; none lies wholly before T0 − 5 days). Each entry's `date` is the instant its ratio is taken as known (an assumption: the API documents it only by example) | Staking accrual (R) | Captured |
| 3-month Treasury | FRED `fredgraph.csv?id=DGS3MO` (2022-09-01 .. 2026-11-01), investment-yield basis | Cash benchmark. If the CSV is not retrieved, cash is the constant **6.00% a year** (above any plausible value of the window: the Fed funds target peaked at 5.25–5.50%) and every criterion is also evaluated at **0%** (§8). Not retrieved means any of: a non-200 status, a missing receipt, a body cut at the size cap, or a first line that is not `observation_date,DGS3MO` or `DATE,DGS3MO` once quotes and spaces are removed | Captured (first request) |
| Coinbase Derivatives instruments | `POST https://api.exchange.fairx.net/rest/instruments` (empty filter) | Selects the US SOL perp. Its `short_initial_margin` is documented as an integer number of basis points (example 5000 = 50%): an integral value in [1, 10000] is read as bps; the raw value is always reported, and any other value skips its replay (§4). `funding_interval_minutes` (documented example 10) is reported, not used | Captured (second request) |
| Coinbase Derivatives funding | `GET /rest/funding-rate?symbol=…&trading_session_date=…`, one per calendar date through 2026-11-04 (see the trading dates below) | US-venue premium (see the funding rule below) | Captured in Phase 2 |

**The venue's funding rule (assumed for the SOL contract, then checked).** The public API reference gives no unit or sign for `funding_rate`. The venue's CFTC filing for its US500 perp-style future (Coinbase Derivatives submission 2026-44, Appendix D) defines:
- **Premium:** the 1-hour TWAP, sampled every 3 minutes, of (futures mark − spot mark)/spot mark/24.
- **Funding rate:** 0.75 × premium + 0.25 × the previous rate. No interest term and no cap are mentioned.
- **Payment:** rate × quantity × multiplier × futures mark × −1, so a long pays when the rate is positive.
- **Timing:** no rate is published for an hour in which the market was closed throughout. Payments are aggregated at the mid-day and end-of-day margin runs.

**Trading dates (the reading the plan must survive).** The venue's market-hours page clears 24x7 products by trading date, in America/Chicago time: a Tuesday–Friday date runs from 4:00 PM CT the day before to 3:59 PM CT; Friday 5:00 PM CT through Sunday clears as Monday; a holiday clears on the next trading day; there is a weekly closure on Friday 4:00–4:50 PM CT. The funding endpoint is keyed by `trading_session_date` and documents nothing more, so either reading may hold: the cleared trading date (most likely) or the UTC date of `event_time`. The plan works under both:
- it requests every calendar date through **2026-11-04**. Under the cleared reading the window's last weekend (Friday 2026-10-30 22:00 UTC .. Saturday 23:00 UTC) belongs to Monday 2026-11-02; two more dates cover a holiday;
- **any answer that is not a 200 JSON array** is read as a date without events, counted by kind (`[]` is an array without events): a 400 or 404 (the reference's one documented error), a 204, a 422, a 200 `null`, an empty 200 body, a 200 error object, a 5xx or a network error. A weekend or holiday has no trading date under the cleared reading, and the reference does not say how such a date is answered. A real trading date lost this way loses its hours, which the per-day rule (§6) then catches;
- events outside the window are ignored, so extra dates cost only requests.

The protocol assumes the SOL contract uses the same rule. It verifies the sign and unit from the captured `future_mark_price` and `spot_mark_price` (§6). That check verifies the rate against the premium. It does not verify who pays: the payment sign (a long pays a positive rate) is taken from the US500 filing. The `fair_value_price` field is not used.

**Accepted one-shot risks.**
- The reference lists API-key headers for the instrument list but marks the operation as public. A 401 there leaves the US venue unresolved (exit 3).
- Jito's page documents no earliest date. JitoSOL launched on 2022-10-31. Gate B needs an observation at or before T0 that is at most 5 days old at T0, so it fails permanently only if Kobe has no entry dated in [2022-11-26, 2022-12-01 00:00]; a history starting later than that fails.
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
- in the US window, the $10,000 replay also at 35% maintenance, and at the captured `short_initial_margin` used as the maintenance level (when it reads as basis points, §3). The raw venue figure is reported with the results.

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
- The frozen list `protocol-009-v1.6.sha256` matches. A line that is not "64-hex-digit hash, name" is a problem.
- `--inputs` is the frozen `protocol-009-v1.6-inputs.json`: that file name, named in the verified list with the same sha256, and a readable JSON object. A second manifest, even a byte-identical copy under another name, is a problem; nothing it names is then checked.
- Every on-disk input matches its pin, and the capture plan matches its pin.
- The capture record:
  - is protocol `009 v1.6`;
  - names the frozen `capture_009.py` (its sha256 is embedded in `p009.py`), this `p009.py` and the frozen list;
  - has `tools_sha256` and `files_sha256` as objects.
- The record lists exactly the files in `capture-009-v1.6/`, and every hash matches. Finder's `.DS_Store` and `._*` files are ignored.
- Every receipt matches its plan request (id, method, URL and request-body sha256) and its saved body.
- `STOPPED.json` read counts match the receipts.
- The frozen `plan2()` rule reproduces the saved Phase-2 plan. A plan marked READY must hold a readable request list.
- Unreadable JSON in the manifest, the record, `STOPPED.json`, receipts or plan is a problem, never a crash. An instrument body holding NaN, Infinity or a number that overflows is read as no instrument (§6.US), so it never reaches the plan or a canonical comparison.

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
- **Phase 2 requests.** One per calendar date, from max(first session, 2025-08-01) to min(last session, 2026-11-04), at most 500 (444 for a 2025-08-18 launch). Up to about 31 of these dates fall before the window and the last 4 after it (2026-11-01 .. 11-04; under the cleared reading 11-02 holds the window's last 26 hours); events outside the window are ignored.
- **The gate requires:**
  - **Phase 2 completed.** Its `STOPPED.json` reason is `COMPLETED`, and every planned request has a receipt. A stop for any reason leaves the US venue unresolved: time cap, byte cap, consecutive failures, Ctrl-C or a closed Terminal.
  - **Answers that are not arrays** are dates without events (§3), counted by kind and reported. They are not a gate problem by themselves: the coverage rules below decide whether trading hours were lost. `funding_interval_minutes` is reported, not gated (the events are required on the hour and the sign/unit check catches an 8- or 12-hour figure).
  - At least 9 full months.
  - **Coverage.** Hourly funding events cover:
    - at least 90% of the hours strictly inside the US window;
    - at least **80% of the hours in every calendar month**;
    - at least **12 hours of every UTC day** in the window, including its first and last days. So no run of hours without an event is longer than 24 h, and a trading date lost under either reading (any non-array answer on a trading date, or an empty array) leaves at most 3 hours in at least one UTC day.
  - **Bad entries are at most 1% of the window's hours**, and they count as missing hours. A bad entry is any of:
    - an entry whose `event_time` cannot be read (anywhere);
    - inside the window: an entry of another symbol, more than 60 s off the hour, or with an unreadable rate or |rate| > 1%.
  - No conflicting duplicates.
  - **Sign and unit check.** In-window events that carry both marks are averaged per UTC day: x = mean premium/24 and y = mean rate, over days with at least 12 such events. At least 120 such days are needed. Two checks are made:
    - **Regression.** It is informative when |corr(x, y)| ≥ 0.5. It passes when the noise-corrected slope var(y)/cov(x, y) lies in [0.5, 2]. This slope is the OLS slope divided by corr²; it removes the attenuation caused by snapshot noise in the marks. A negative correlation gives a negative slope and fails.
    - **Level.** It is informative when the mean of x is at least 5 standard errors from 0, or when x has no spread. It passes when mean(y)/mean(x) lies in [0.5, 2].

    The outcome:
    - any informative check that fails fails the gate: the protocol does not decide on a series that contradicts the documented formula. At a tiny premium a systematic snapshot bias of a fraction of a basis point can do this, so C8 stays unresolved although it is false under every reading (§11);
    - with no informative check the sign and unit are **unverifiable**. This is not a gate problem: C8 and C9 are then evaluated under every reading of the rate (§8), so the result can be NOT SUPPORTED or INCOMPLETE but never PROVISIONALLY SUPPORTED;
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
| C8 | US window (Coinbase Derivatives funding, S1): 12 × mean monthly excess ≥ 2.0% a year **and** the funding component ≥ 0. Low power (about 14 months, no interval required). Unresolved when the US gate fails, or (with an unverifiable sign/unit check) when the readings disagree |
| C9 | US window, $10,000 with whole 5-SOL contracts at 25% maintenance (S1): 12 × mean monthly excess ≥ 0 and zero liquidations. Unresolved as C8 |

**Cash fallback.** When the FRED CSV was not retrieved, C1–C9 are evaluated twice: at 6.00% cash and at 0% cash. A criterion with the same value at both keeps it. One that differs is unresolved, because a missing input must not decide it.

**Missing US hours.** An in-window hour without a readable funding event is paid nothing in the main replay: the venue publishes no rate for an hour in which it was closed. C8 and C9 are also evaluated with every such hour filled at −A and at +A, where A = max(|1st percentile|, |99th percentile|) of the observed in-window rates (index floor(q·(n−1)+0.5)). A criterion that differs from the main replay at either fill is unresolved: missing hours must not decide it. Under the cash fallback the fills are evaluated at both cash levels, so the most favourable corner (0% cash, +A) and the least favourable (6.00%, −A) are both checked.
- **The swing.** The weekly closure (Friday 4:00–4:50 PM CT, Thursday when Friday is a holiday) leaves about 61 such hours in any real window, so the fill always runs. The venue's quarterly weekend maintenance (3–4 hours, about five in the window) and any ad hoc window add roughly 10–20 more, so about 70–80 hours in all. For C8 the swing is about h × A × 0.625 (h hours, 0.625 the short notional per unit of equity) over the window's 1.17 years: about 0.1–0.13% a year at A = 3e-5, and about 0.33–0.44% a year each way at A = 1e-4 (a 24 bp premium hour, plausible in a squeeze). A C8 or C9 within that swing of its threshold is unresolved. This is conservative by design. A single maintenance window that takes more than 12 hours of one UTC day gates the US venue (§6).
- **A is taken from the observed hours only.** If the venue omitted its own most extreme hours (at most 12 a day and 10% of the window under the gate), A would not bound them (§11).
- **Three points, not a proof.** The fills bound C8 and C9 only if each is monotone in the filled rates. C8's funding component is; its excess is to first order. C9 also counts liquidations and margin-band rebalances, which are path-dependent, so an intermediate fill could in principle differ from both ends. The main replay (the zero fill) is compared too, so three points are checked. This is a second-order effect and is accepted.

**Unverifiable sign and unit.** When the US gate passes but no sign/unit check is informative (§6), the rate's sign and unit are not known from the data. C8 and C9 are then evaluated with the captured rates read five ways: as published (×1), with the sign flipped (×−1), as percent (÷100), as a 12-hour figure (÷12) and as a 1-day figure (÷24). Each reading also gets its own fills (±|factor|·A) and, under the fallback, both cash levels. A criterion keeps its value only when every reading, fill and cash level agrees; otherwise it is unresolved. Every documented alternative reading shrinks the funding leg or flips its sign, so:
- PROVISIONALLY SUPPORTED needs C8 and C9 to hold under every reading, the flipped sign included. A positive funding leg at ×1 is negative at ×−1, which fails C8's funding condition, so a pass can only come from a funding leg too small to change C8 or C9 under any reading, when the reading does not matter;
- a small premium (a C8 false under every reading) gives NOT SUPPORTED instead of INCOMPLETE. This holds for an unverifiable check only: a failed check fails the gate (§6, §11);
- a premium large enough to matter gives INCOMPLETE, naming the reading.

**Decision.**
1. If gate A or B fails: **INCOMPLETE (data gate)**.
2. Otherwise, if any criterion is false: **NOT SUPPORTED**. Under the fallback this means false at both cash levels, and with an unverifiable sign/unit check false under every reading. It outranks any unresolved criterion.
3. Otherwise, if any criterion is unresolved: **INCOMPLETE**, naming each cause:
   - "US venue unverified", with the gate's reasons (C8/C9);
   - "US funding sign and unit unverifiable (…): the reading of the rate (x1, x-1, /100, /12, /24) decides …" (the readings);
   - "US venue unverified: hours without a US funding event decide …" (the fills);
   - "cash series not retrieved" (criteria that differ between the two cash levels);
   - "cash series not retrieved and hours without a US funding event together decide …" (criteria that differ only at 0% cash with the fill).
4. Otherwise: **PROVISIONALLY SUPPORTED**. This means a paid carry premium under retail frictions, not alpha.

## 9. Capture (operator, native, attended, once)
**Command.** `"$PY" -B -I $PROTO/capture_009.py --data-root $D`, run in Terminal on the Mac:
- with the quant-platform venv's CPython 3.13 (any Python ≥ 3.10 is accepted);
- the sandboxes cannot reach these hosts;
- attended, with the operator's approval in that session, never from a scheduled run. The capture exceeds the autopilot's default pull limits (at most 20 GETs, 5 MB and 120 s, no retries).

Do not open `capture-009-v1.6/` in Finder until the analysis has run (Finder files are ignored anyway).

**Before any request, it refuses (exit 2) if any of these holds:**
- the Python is older than 3.10;
- any file of the frozen list differs;
- the running `capture_009.py` is not the listed one (run the copy in `protocol-009-v1.6/`);
- `capture-009-v1.6/` already exists: a capture is never repeated or overwritten;
- the **TLS preflight** fails. It makes a TLS handshake with each of the four hosts and sends no HTTP request; nothing is created. It goes through the proxy urllib would use: the environment, or the macOS system settings when the environment has none, honouring `no_proxy`, reading a proxy without a scheme as `http://` and a proxy without a port on 443, and sending proxy credentials only when the proxy URL has both a user and a password, as urllib does for HTTPS.

  A TLS handshake cannot see HTTP-level refusals (a 403 for the User-Agent, a 451, a 405). A Jito refusal therefore gives exit 1, which is final for v1.6.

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
- Stops after 20 consecutive failures; retry budget 40. Any answer other than a 200 counts toward the stop; a 4xx other than 429 is not retried. Under the cleared-date reading at most 3 non-trading dates are consecutive (a holiday next to a weekend).
- **Retries and non-trading dates.** If the venue answers non-trading dates with a 5xx or a 429, each is retried once and the budget of 40 runs out by about the 40th of the 137 non-trading dates. A later transient error on a trading date is then not retried, its date is lost and the per-day rule gates the US venue (world `us_nontrading_500_late_503`; with 400s the same error is retried and changes nothing). The budget is not raised: the worst case (a 60 s `Retry-After` on every retry) must stay within the 3,600 s cap, and 40 × 60 s + 444 × 0.6 s is about 2,670 s.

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
- The capture record is written once on every exit after `capture-009-v1.6/` is created. It is not written after SIGKILL or power loss: then gate A fails and C1–C7 are lost with the US venue. A record per phase would contain that damage; it is not added, because the capture is attended and a new custody path is a larger risk than this one.
- The record lists:
  - every file's sha256;
  - the tool and list hashes;
  - the phase statuses;
  - the preflight result.

**The pin.** The record's sha256 is printed.
- If nothing was printed (a closed Terminal), compute it with `shasum -a 256 capture-009-v1.6/capture-record-009.json`.
- The operator pastes it into the chat, and root records it in `autopilot/runs.ndjson`. It is passed to `analyze` as `--record-pin`.
- Only the first printed pin is valid. A capture directory deleted and captured again is detectable only through the chat and `runs.ndjson`.

**Exit codes.**
- **0:** every Phase-1 request returned HTTP 200; Phase 2 completed with a receipt per request, and every Phase-2 answer has a status below 500 other than 401, 403, 407, 408 and 429 (refusals, timeouts and rate limits, after any retry), with no network error. A non-array Phase-2 answer is a date without events. The analysis still applies every US rule.
- **1:** a Jito window or kline file is missing; the primary series cannot be built.
- **3:** the primary series are complete, but the FRED CSV, the instrument list, the Phase-2 plan or Phase 2 is missing, partial or stopped early, or a Phase-2 date was answered with a 5xx, a 401, 403, 407, 408 or 429, or a network error. The analysis then decides as §8 says.

A stage that gates is final for v1.6; repairs are new versions.

**Analysis.** Run twice:

`"$PY" -B -I $PROTO/p009.py analyze --data-root $D --inputs $PROTO/protocol-009-v1.6-inputs.json --out <new dir> --record-pin <chat pin> --list-pin <list sha256>`

The two runs are compared byte for byte, except `run-info.json`.

## 10. Fixtures and mutation sensitivity
- `test_p009.py`: 1102 checks, all pass on container CPython 3.13.18, CPython 3.12.3, CPython 3.11.18 with the identical cases digest `d2f04ec1c2f659c9933a29f3186f8849d56566074f3998e45903b69183b62668` (the digest covers every number, decision and problem list, and excludes capture timestamps and pins).
- **112 synthetic worlds** over the real windows, each with its own pins: `binance_gap`, `binance_offhour_in_window`, `binance_out_of_window_bad`, `calm_drift`, `cash_stale`, `cash_varying`, `ds_store`, `early_instrument`, `fill_spike`, `first_late_august`, `formats`, `fred_bad_rows`, `fred_blocked`, `fred_blocked_fill_corner`, `fred_blocked_flip`, `fred_blocked_no_marks`, `fred_blocked_no_marks_negative`, `fred_blocked_us_negative`, `fred_html`, `instrument_ambiguous`, `instrument_nan`, `instrument_none`, `instrument_unreadable`, `interval_480`, `kline_checksum_bad`, `kobe_prelaunch_null`, `kobe_window_failed`, `last_session_early`, `liquidation`, `liquidation_mid`, `neg_funding`, `no_funding_drift`, `pass`, `precedence`, `ratio_drop`, `ratio_out_of_range`, `ratio_stale`, `sol_missing`, `tamper_body`, `tamper_body_and_record`, `tamper_extra_file`, `tamper_files_sha256_number`, `tamper_inputs_alt_manifest`, `tamper_inputs_manifest`, `tamper_list_stray_line`, `tamper_list_without_manifest`, `tamper_manifest_array`, `tamper_manifest_malformed`, `tamper_phase2_receipts_dropped`, `tamper_phase2_removed`, `tamper_plan2`, `tamper_plan2_no_requests`, `tamper_receipt_request_body`, `tamper_receipt_url`, `tamper_record_tools`, `tamper_record_tools_list`, `tamper_stopped_reads`, `tamper_stopped_reason`, `thin_carry`, `us_8_months`, `us_9_months`, `us_bad_few`, `us_bad_many`, `us_coverage`, `us_coverage_overall`, `us_dates_failed`, `us_dates_shifted`, `us_dates_utc`, `us_day_thin`, `us_dup_conflict`, `us_first_day_thin`, `us_gap_12h`, `us_gap_96h`, `us_head_empty`, `us_instruments_403`, `us_last_day_thin`, `us_low_biased`, `us_low_funding`, `us_low_noisy`, `us_missing_decides`, `us_month_thin`, `us_neg_tail`, `us_negative`, `us_no_marks`, `us_no_marks_negative`, `us_noisy`, `us_nontrading_204`, `us_nontrading_400`, `us_nontrading_400_late_503`, `us_nontrading_404`, `us_nontrading_422`, `us_nontrading_429`, `us_nontrading_500`, `us_nontrading_500_late_503`, `us_nontrading_empty`, `us_nontrading_errobj`, `us_nontrading_null`, `us_object_body`, `us_offhour_few`, `us_percent`, `us_short`, `us_sign_flip`, `us_tail_empty`, `us_tail_truncated`, `us_trading_date_400`, `us_trading_date_503`, `us_trading_date_null`, `us_x12_noisy`, `us_x12_zero_mean`, `us_zero_mean_ok`, `wrong_list_pin`, `wrong_record_pin`.
  - Each world is captured by the real `capture_009.py` against a fake HTTP layer, clock and preflight, then analyzed by `p009.py` with the record and list pins. Fault worlds add slow gateways, timeouts, omitted hours and snapshot noise on the US marks (uniform within 2.5e-5 of premium/24 per event), failed, empty or non-array session dates, thin days, and non-trading dates answered `[]`, 400, 404, `null`, an empty body, 204, an error object or 422, low premia under noisy marks (the sign/unit check unverifiable) or with a snapshot bias (the check failed), published rates of the wrong sign without marks, 5xx and 429 answers on non-trading dates with a later transient 503, and a time-varying DGS3MO. US events are grouped by the venue's documented cleared trading dates (America/Chicago, Friday 5 PM to Monday, holidays to the next trading day, no event in the Friday 4:00-4:50 PM CT closure, moved to Thursday when Friday is a holiday); worlds also cover the UTC-date and the v1.3 grouping.
  - The `tamper_*`, `wrong_*_pin` and `ds_store` worlds edit a finished capture (a body, the Phase-2 plan, the record's tool hashes or their type, a body with a matching record, a receipt URL, a receipt request-body hash, the STOPPED read counts or reason, dropped Phase-2 receipts, the Phase-2 run folder, an extra file, a stray list line, the inputs manifest, a second manifest under another name, a numeric files_sha256, a malformed or non-object manifest, a READY plan without requests, the pins, a Finder file) and must gate or leave the US venue unresolved, except `ds_store`, which must not.
  - The primary S1 and S3 months, statistics, funding-only and maintenance variants, the US window, the US Binance comparison and the integer replays (also at 35% and at the venue initial margin) and the missing-hour fill (the hours, the two-tailed bound A, and the S1 and $10,000 replays at -A and +A at each cash level) and, where the sign/unit check is unverifiable, every reading with its fills are recomputed by an independent reference engine in the test file and agree to 1e-9 relative.
- **Unit tests** of the pure functions: each criterion C1–C9 true, false and unresolved; decision precedence, including the cash bounds; the sign/unit check (exact marks, sign flip, percent units, ×12, ×12 caught by each check alone, the correct unit passing on each check alone under noise, unverifiable series, 120 days, 12 events a day, the annual cap); the US, Jito and Binance parser rules (other symbols, |rate| caps, unreadable rates and times, conflicting duplicates, which answers are arrays); the level check informative at |t| between 5 and 50 and not at 2 <= |t| < 5; the quantile index; the cash and missing-hour bounds, their joint corner, the readings of an unverifiable rate, and how the decision names each; the venue margin in basis points; instrument bodies with NaN, Infinity or an overflowing number; FRED blanks and the DATE header; the Binance gap at the window edges; the ratio rule against the running maximum; the instrument rule; klines in ms and µs; the cash publication lag; engine edges.
- **Capture tests:** the preflight refuses before anything is created and follows urllib's proxy choice; the self-hash refusal; an existing capture or a list mismatch is refused; a portless proxy is reached on 443; proxy credentials only with a user and a password; FRED and the instruments go first; one retry after a 500, honouring `Retry-After` within [5, 60] s; a 3xx is not retried; Ctrl-C still writes the record; exit 1 for a missing Jito window or kline file; exit 3 for FRED, the instrument list or Phase-2 failures (a date failing with 500 or a network error); exit 0 with Phase-2 dates answered 400, 204, 422 or `null`, exit 3 with dates still answered 429 after their retry; 12 recovered 60 s timeouts fit the Phase-1 cap; the Phase-1 and Phase-2 retry budgets and consecutive-failure stops; spacing, time and byte caps; record completeness; no temporary file left; printing to a closed terminal.
- **Signal tests:** a real subprocess about 80 requests into Phase 1 receives SIGTERM, SIGHUP or SIGINT; then two signals 1–2 ms apart; then a second signal sent from inside every file write, and a signal sent right after the capture folder or the phase folder is created, both deterministic. STOPPED and the record must be written, readable and complete each time.
- **HTTP tests** (loopback only) of the real `_http()`: a 301 is not followed, a 200 body is returned, the body cap holds, a 500 is returned with its body, and the User-Agent carries no e-mail address.
- `mutate_p009.py`: **186/186 mutants caught** (149 of `p009.py`, 37 of `capture_009.py`, including the 13 applicable v1.1 reviewer mutants, all 7 of the v1.2 reviewer's, the v1.3 reviewer's 4, the v1.4 reviewer's 3 that still apply and the v1.5 reviewer's 2): 186 by failed checks, 0 by a harness error (a mutant that makes the analysis or a test crash). Each p009 mutant runs the unit tests and then every world, in groups, until a check fails; each capture mutant runs the capture, HTTP and signal tests. The mutation record names the sha256 of the six protocol files it scored (unchanged during the run), and the freeze checks them against this folder.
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
- **A missing Treasury series, missing US hours, or an unverifiable rate cannot decide a criterion** (§8), alone or together. Each can still leave the result INCOMPLETE. The closures alone make C8 or C9 unresolved when it lies within its fill swing of the threshold: about 0.1–0.13% a year at A = 3e-5 and about 0.33–0.44% at A = 1e-4 (§8).
- **The fill bound comes from the observed hours.** If the venue itself withheld its most extreme hours, A would not bound them. The per-day, monthly and coverage rules make a large hidden loss unlikely, but they cannot exclude one. Nor do they see a reading of `trading_session_date` under which one lost date takes at most 12 hours from each of two UTC days (a roll at noon UTC, say): that loss is bounded only by the fill.
- **The trading-date reading is assumed, not documented** (§3). The plan covers the cleared-date and UTC-date readings. Any answer that is not a 200 array is a date without events, so how the venue answers a non-trading date does not decide anything by itself; the coverage rules decide whether a trading date was lost. One side effect: 5xx or 429 answers on non-trading dates use up the Phase-2 retry budget, so a later transient error on a trading date can lose that date (§9).
- **The sign/unit check verifies the rate's formula, not who pays.** The payment sign is assumed from the venue's US500 filing (§3). The check passes ×2 and ×0.5 errors by design; a positive snapshot bias can also let a ×3 rate pass (not a documented unit; a flipped sign is never passed). **A failed check fails the US gate**, so at a tiny premium a systematic gap of a fraction of a basis point between the captured marks and the venue's hourly average (a dip at the funding instant, a last-trade mark against a mid-based average, an index sampled at another moment) leaves C8 unresolved although it is false under every reading: INCOMPLETE where NOT SUPPORTED would be right. This is kept: the protocol does not decide on a series that contradicts its documented formula (world `us_low_biased`). When it is unverifiable (a small premium under noisy snapshot marks, or no marks), the five readings decide (§8): a pass then needs C8 and C9 to hold with the sign flipped too, and a premium too small to matter under any reading gives NOT SUPPORTED. A larger premium under noise too heavy for either check gives INCOMPLETE, by design: its sign is not known.
- **The venue margin** is read in the documented basis points (§3), as reported information; C9 stays at 25%.
- **A power loss or SIGKILL during the capture** leaves no record, so gate A fails for everything (§9). Accepted for an attended, one-shot capture.
- **Other one-shot, fail-closed risks.** The hourly-event model and the 60 s rule on `event_time` come from the US500 filing; if the SOL contract published 10-minute events (the instrument reference's example interval is 10), five in six entries would be bad and the US gate would fail. A rate-limited Kobe API would end Phase 1 with exit 1. Both are final for v1.6.
- **Not alpha.** The premium is compensation for bearing these risks.

## 12. Changes from v1.5 (answering the v1.5 review)
The economics, criteria, thresholds and decision rules are unchanged from v1.5; v1.6 changes one capture exit code, the tests and the text. §12a keeps the v1.5 changes.

| Review | Repair in v1.6 |
|---|---|
| F1: at a tiny premium a snapshot bias of a fraction of a basis point fails the level check, so C8 stays unresolved although false under every reading; v1.5 dropped v1.4's disclosure of this | Kept as a rule and disclosed: a failed check fails the US gate (§6), §8's NOT SUPPORTED statement is limited to an unverifiable check, and §11 states the case and its causes. Running the readings on a failed check was not adopted: a failed check can mean the published rate is smaller than the true one, which the readings (all at most ×1 in size) would not cover. World `us_low_biased` (0.12 bp premium, +0.14 bp bias: level ratio 0.46, INCOMPLETE) pins it |
| N1: no world had a C8 false as published and true under another reading | Worlds `us_no_marks_negative` (C8 true only at ×−1) and `fred_blocked_no_marks_negative` (true only at ×−1 with 0% cash), both INCOMPLETE naming the reading; the reviewer's mutants `reading_false_kept` and `reading_lower_cash_not_merged` are in `mutate_p009.py` |
| N2: the quarterly maintenance windows | Counted in the fill swing (§8, §11) |
| N3: 5xx answers on non-trading dates use up the retry budget | Stated in §9 and §11; worlds `us_nontrading_500` (pass numbers, exit 3), `us_nontrading_500_late_503` (a later transient 503 loses its date: INCOMPLETE) and `us_nontrading_400_late_503` (the same 503 is retried: pass) |
| N4: exit 0 accepted 429s; §9 said no 4xx is retried | Exit 0 now also requires no 401, 403, 407, 408 or 429 after any retry (`US_EXIT0_FAILED_4XX`); §9 says a 429 is retried. World `us_nontrading_429` (pass numbers, exit 3) and a capture test |
| N5: a positive bias lets ×3 pass | Stated in §11 |
| N6: documentation read by the review | §2 |
| N7: 10-minute events and a rate-limited Kobe API | Stated in §11 |

## 12a. Changes from v1.4 (made in v1.5, answering the v1.4 review)
The economics, criteria and thresholds are unchanged from v1.4. Earlier changes are listed in each earlier version's §12.

| Review | Repair in v1.5 |
|---|---|
| F1: a non-trading date answered with anything but a 200 array, 400 or 404 (a 200 `null`, an empty body, a 204, an error object, a 422) failed the US gate although no trading hour was lost | Every Phase-2 answer that is not a 200 JSON array is a date without events, counted by kind (§3, §6); a non-array body is no longer a bad entry; the coverage, per-day and monthly rules decide. The capture exits 0 when every Phase-2 answer is below 500 with no network error (§9). Worlds `us_nontrading_null`, `_empty`, `_204`, `_errobj`, `_422` (137 dates without events; same numbers as pass) and `us_trading_date_null`, `us_trading_date_503` (a lost trading date is gated by the day rule); capture tests for 204, 422, `null`, a 503 and a network error |
| F2: an unverifiable sign/unit check left C8 unresolved even where it is false under every reading | Unverifiable is a verdict, not a gate problem; C8 and C9 are evaluated under ×1, ×−1, ÷100, ÷12 and ÷24, each with its fills and at each cash level, and keep a value only when all agree (§8); a pass needs every reading, the flipped sign included. Worlds `us_low_noisy` (0.12 bp premium under the fixtures' noise: \|level t\| between 2 and 5, NOT SUPPORTED), `us_no_marks` and `fred_blocked_no_marks` (C8 true as published, false sign-flipped: INCOMPLETE naming the reading); the readings are replayed by the reference engine |
| F3: the `funding_interval_minutes` = 60 rule gated on a field documented with the example 10 | Reported, not gated (§6). World `interval_480` now gives the pass world's numbers |
| N1: a NaN in the instrument body crashed `analyze` | The instrument body is parsed rejecting NaN, Infinity and overflowing numbers: no instrument, a problem, no crash (world `instrument_nan`, unit tests) |
| N2: the reference gives `short_initial_margin` in basis points | Read as integer bps in [1, 10000] (§3, `QUALIFICATION`, unit tests); the fixture instrument carries 4000 |
| N3: Kobe's start date | §3 states the real condition (an entry dated in [2022-11-26, 2022-12-01 00:00]) |
| N4: "the last 3" dates | 4 (§6) |
| N5: the fill swing | §8 and §11 give the formula and both examples |
| N6: the fill bound assumes monotone criteria | Stated in §8 (three points, the zero fill included) |
| N7: the maintenance window moves to Thursday when Friday is a holiday | The fixture's `closed()` does so (2026-04-03, 2026-07-03); still 61 hours |
| N8: DGS3MO was constant in every world | World `cash_varying` (a daily-varying series), replayed with the one-day lag |
| N9: no record after a power loss | Kept and disclosed (§9, §11) |
| N10: six mutants caught only by harness errors | The tests that crashed on a mutated result now read it defensively, so a named check fails |
| N11: §11 should name the trade-offs | §11 names the fill swing, the two-day loss reading, the readings and the power-loss risk |
| Reviewer mutants | `level_t_min_2` (now caught by a unit test at 2 ≤ \|t\| < 5 and by `us_low_noisy`), `quantile_index_truncated` (a unit test of the index rule), `beta_plain_ols`; `interval_rule_removed` no longer applies (F3) and is replaced by `interval_rule_restored` |

## 13. Files
| File | sha256 |
|---|---|
| `p009.py` | `baaa8cbcada2151b93152e8a24cf85d7637ab050f1180b4111320566cc5a615a` |
| `capture_009.py` | `a5aaacb860b545389aa271fd713bf933a48d9f3d7f2cd40f513f4c81c30b712b` |
| `capture-plan-009.json` | `02b55e67f2cdd61e4a8f1089bbe2767c9e4b61628eb4938d7d82d11785bd6ca1` |
| `protocol-009-v1.6-inputs.json` | `34a3ea35346b16cb08a373092836195ac3503ff969175a26691dd21c2282f183` |
| `test_p009.py` | `3285285fafc14c3ba4f18838218ee7e6dc6fce99c1678708890f5bfa6e430b1b` |
| `mutate_p009.py` | `0c43ebe7c745e244083baaabf69b532ee75b4125c854a3d4ff654aac878815d9` |
| `synthetic-tests-009-v1.6-001.json` | `36e86cf1ce7efc0649a711b7acb23257711ca2aa1d680f03ca1cfad3afceaf6e` |
| `mutation-sensitivity-009-v1.6-001.json` | `d418398c07e91641dd02f28ab511ac6832be25b244d7432bc6ca6afd7ca99c44` |

`protocol-009-v1.6.frozen.json` records these hashes, and `protocol-009-v1.6.sha256` lists every file of this folder, including this document. Its sha256 is the `--list-pin`.

