# Protocol 006: U.S. spot premium continuation in SOL

## Status
- **Frozen before any retrieval or outcome.** This file, `p006.js` and `p006_check.py` were frozen before any new data were retrieved, and before any premium, return, coefficient, threshold or PnL was computed.
- **A falsification and feasibility test**, not an alpha claim. Rejection, INCOMPLETE or DATA GATE are acceptable outcomes.
- **Separate from other work.** The data-quality recorder stays frozen, and the LST lead (protocol 005) stays unresolved and separate.

## Hypothesis (direction fixed before outcomes)
- **Mechanism.** Segmented U.S. spot buying pressure shows up as a positive Coinbase SOL premium in a common currency. That premium predicts subsequent common SOL appreciation (continuation), beyond recent SOL and BTC returns and time of day.
- **What is fixed.** Direction: continuation (long). There is one horizon (24 h) and one entry rule.
- **Mean reversion is not tested.** It is not an alternative primary hypothesis.

## Prior exposure (audit)
- **Coinbase SOL-USD hourly prices are exposed.**
  - The series from 2021-12-01 to 2026-11-15 is already on disk (`shared-coinbase-SOL-USD-1h`).
  - It was used as outcomes in protocols 001–004, over 2022-01 to 2026-11 at signal-specific hours.
  - The evaluation window below is therefore **not an untouched holdout**.
  - Any positive result is exploratory and provisional.
- **Daily data also seen.** Daily Coinbase SOL and BTC candles from 2021 to 2026-11-06 were used in `public_sol_directional`.
- **The premium itself is new.**
  - It was ranked second in lead rankings 002 and 003, with the note "sign ambiguous", but it was never computed.
  - No Binance spot klines, Coinbase USDT-USD or hourly BTC data were retrieved before this freeze.
- **The analyst may know the broad path.** The analyst's general knowledge may include SOL's broad 2025–2026 price path. The primary statistic is the control-adjusted excess, measured against the evaluation-period conditional mean, so it does not reward knowing the period's drift.
- **How the window was chosen.** It is the latest 17 complete months that fit the request budget, chosen without looking at any outcome.

## Sources, market types, coverage (anonymous, no cost, no key)
| Series | Market | Route | Coverage |
|---|---|---|---|
| C: Coinbase SOL-USD | U.S. spot, USD | `api.exchange.coinbase.com/products/SOL-USD/candles?granularity=3600` | 43 windows of 300 h on the existing local grid (start 1706745600 + k·1,080,000 s, k = 38…80) |
| U: Coinbase USDT-USD | U.S. spot, USD (stablecoin reference) | same API, product USDT-USD | 42 windows of ≤ 300 h from 2025-06-01T00:00Z |
| B: Binance spot SOLUSDT | offshore spot, USDT. **Signal source only, not an execution venue** | `data.binance.vision/data/spot/monthly/klines/SOLUSDT/1h/SOLUSDT-1h-YYYY-MM.zip` | 17 monthly zips, 2025-06 … 2026-10 |
| X: Binance spot BTCUSDT | offshore spot, USDT (common-market control) | same archive, BTCUSDT | 17 monthly zips, 2025-06 … 2026-10 |

- **Hours used.** The analysis grid has N = 12,432 hours, 2025-06-01T00:00Z … 2026-10-31T23:00Z (index i, t_i = 1748736000 + 3600·i).
  - Fetched hours outside the grid are discarded when parsed, without inspection. That covers May 21–31 in the first SOL-USD window and Nov 1–9 in the last.
- **Not substituted:** no perpetual basis, funding, or other venue or currency pair.

### Retrieval manifest and budget (frozen; root cap: ≤ 120 requests, 25 MB, 15 min)
- **Requests: 119 GET in total.**

  | Host | GETs | Byte cap |
  |---|---|---|
  | data.binance.vision | 34 | 8 MB |
  | api.exchange.coinbase.com | 85 | 12 MB |

- **Global caps:** 25 MB received and 900 s from the first request.
- **Pacing.** One request at a time, at least 1.1 s between starts. That is below Coinbase's published 10 requests/s per IP; the Binance archive publishes no limit.
- **Request settings:** `cache: no-store`, no credentials, no redirects followed.
- **No retries.** The first non-200, transport, redirect or parse failure stops all retrieval, and the result is a DATA GATE.
- **Route.** The built-in browser pane on Thomas's Mac, from an already-allowed origin. Raw bodies stay in page memory and are not saved. Per-response URL, status, bytes, sha256, Last-Modified and fetch times are saved.
- **Primary docs read before the freeze** (not data requests):
  - Coinbase candles: max 300 candles; no data for intervals without ticks.
  - Coinbase rate limits: 10 requests/s per IP, bursts up to 15.
  - Binance public data README: spot timestamps are in microseconds from 2025-01-01; monthly files appear on the first Monday of the month; archived files may be updated later.
  - Fee pages (see Costs).

## Bars, units, time zone, availability
- **Bars and closes.**
  - Every bar is [t, t+3600 s) in UTC.
  - Coinbase `time` is the bucket start in Unix seconds. Binance `open_time` is in ms before 2025 and µs from 2025, and is converted to seconds.
  - A close is the last trade in the bucket. Buckets without trades are missing.
  - No series is filled, forward-filled or zero-filled.
- **Asynchrony.** The two venues' last trades fall at different moments inside the final seconds of the hour. Candles do not reveal trade times, so this asynchrony and bid-ask bounce add signal noise. That noise biases the test toward the null.
- **Receipt time unknown.** Neither a candle timestamp nor an archive proves when the value was actually received historically.
- **Availability lag (conservative).**
  - The premium of bar i is computable only after bar i closes, at t_i + 3600.
  - Entry is at the close of bar i+1, at least 59 minutes after the signal bars close. Real-time APIs publish completed bars within seconds, so this lag is conservative.
  - Exit is at the close of bar i+25 (24 h hold).

## Premium and stablecoin conversion
- **Usable hour.** An hour i is usable if C_i, B_i and U_i all exist, U_i ∈ [0.97, 1.03], and |p_i| ≤ 300 bps. Hours that fail are flagged and excluded.
- **Common-currency premium:** p_i = ln C_i − ln(B_i · U_i), using Coinbase's contemporaneous USDT-USD close as the USDT/USD reference.
- **Common log price:** L_i = ½[ln C_i + ln(B_i·U_i)] (usable hours only).
- **Coinbase log price:** K_i = ln C_i.
- **BTC in USD:** Z_i = ln(X_i · U_i), when X_i and U_i exist and U_i ∈ [0.97, 1.03].
- **Abnormal premium:** a_i = p_i − median{p_j : i−168 ≤ j ≤ i−1, p_j usable}, defined only if p_i is usable and at least 120 of the 168 hours are usable.
  - Even counts use the mean of the two middle values.
  - The trailing median removes slowly varying structural offsets, such as fees, on/off-ramp costs and the conversion basis.
- **Controls:**
  - SOL momentum: m1_i = L_i − L_{i−1} and m24_i = L_i − L_{i−24};
  - BTC: b1_i = Z_i − Z_{i−1} and b24_i = Z_i − Z_{i−24};
  - time-of-day block of t_i: 00–05, 06–11, 12–17 and 18–23 UTC.

## Primary rule (continuation, long only)
- **Signal:** s_i = 1 if p_i > 0 and a_i ≥ τ. τ is the training-period 95th percentile of a (nearest rank: the smallest value with at least 95% of values ≤ it).
- **Trades.** Decision hours are scanned in order. When flat and s_i = 1:
  - buy at the close of bar i+1 and sell at the close of bar i+25;
  - the next decision hour allowed is i+25 (no overlap, no double allocation);
  - if any of L or K is missing at i+1 or i+25, the signal is skipped and counted, never filled.
- **Delay stress.** The same rule, with entry at the close of i+2 and exit at the close of i+26.

## Training and evaluation (chronological)
- **Burn-in:** indices 0–167 (2025-06-01 … 06-07). Used only for trailing windows.
- **Training:** decision indices 168–3671 (2025-06-08T00:00Z … 2025-10-31T23:00Z).
  - Uses only signal-side quantities. No forward return is computed.
  - Training sets τ (the 95th percentile of a), the robust scale 1.4826·MAD(a) (for reporting z only), and the 95th percentiles of m24 and b24 (for the baseline rules).
- **Evaluation:** decision indices 3672 to 12406, from 2025-11-01T00:00Z. Index 12406 is the last whose exit i+25 is inside the grid; 12405 under the delay stress.
  - Twelve calendar months, 2025-11 … 2026-10.
  - Halves: 2025-11 … 2026-04 and 2026-05 … 2026-10 (index 8016 starts the second half).

## Outcomes (log, bps)
- **Common return:** rc = L_{i+25} − L_{i+1}. This is the statistical outcome, i.e. global SOL appreciation in USD.
- **U.S. route proxy:** rk = K_{i+25} − K_{i+1}, the Coinbase SOL-USD close-to-close return.
  - This is the economic outcome.
  - Its difference from rc is half the premium change, i.e. any convergence that a U.S. buyer would bear.

## Baselines (evaluation period, same mechanics)
- **B0, no trade:** 0 return.
- **B1, momentum rule:** m24_i ≥ the training 95th percentile of m24.
- **B2, common-market rule:** b24_i ≥ the training 95th percentile of b24.
- **B3, time of day:** for each primary trade, the mean rc of all evaluation decision hours at the same UTC hour of day.
- **Control-adjusted excess (primary statistical metric):** e = rc − f(x).
  - f is the OLS fit of rc on [1, m1, m24, b1, b24, three time-of-day block dummies (06–11, 12–17, 18–23)].
  - It is fitted on every evaluation decision hour with a defined rc and defined controls (overlapping; a benchmark only, which never sees the premium).

## Uncertainty (dependence-aware)
- **Month-block bootstrap.** Each trade belongs to the month of its decision hour.
  - Each replicate draws 12 evaluation months with replacement and takes the mean over the pooled trades.
  - 10,000 replicates, mulberry32 seed 6006, with the same draws for every statistic.
  - Replicates with no trade are dropped and counted.
- **Interval:** nearest-rank 2.5% and 97.5% points, sorted[floor(q·(R−1) + 0.5)] over the R replicates that were kept.
- **f is not refitted.** f is held fixed, because it is a benchmark.

## Costs, turnover and cash
- **No historical executable prices.** Execution is proxied by Coinbase hourly closes: last trades, not bid/ask, depth or queue position. Results are therefore a **signal/cost diagnostic with conditional PnL, not validated executable profit**.
- **Cost scenarios (proportional per side, fee plus spread/slippage):**

  | Scenario | Cost per side | Basis |
  |---|---|---|
  | S0 | 0 | gross |
  | S1 base | 10 bps | Binance.US Tier I VIP 1–8 taker 0.0190% (official binance.us/fees, read 2026-11-15) plus about 8 bps for the book, about 1.5× the worst $10k book walk measured on 2026-11-15. Binance.US state eligibility is unresolved: CT and NY are listed as unsupported, and Thomas's state is unconfirmed. |
  | S2 Kraken Pro | verified taker tier by the strategy's own trailing-30-day traded notional, plus 2.1 bps book | Tiers from kraken.com/pro/fees (read 2026-11-15): $0+ 0.80%, $2.5K+ 0.60%, $10K+ 0.38%, $25K+ 0.35%, $50K+ 0.30%, $100K+ 0.25%, $250K+ 0.22%, $500K+ 0.20%, $1M+ 0.18%. Maker fills are not assumed. State availability is unchecked. |
  | S3 stress | 62 bps | Kraken $2.5K-tier taker plus 2 bps |

- **Coinbase Advanced** fee tiers require sign-in, so they are **unverified** and not used as a route fee.
- **Cash policy.** Start with $1,000 or $10,000; long or cash only; no leverage or shorting; idle cash earns 0.
  - Each trade puts all current equity in: E ← E·(1−c_in)·(P_exit/P_entry)·(1−c_out).
  - Position size is finite and fractional SOL is allowed. There is only ever one position, so cash is never double-allocated.
- **Reported:** final equity, trade-level maximum drawdown, trades per month, traded notional, and the approximate break-even cost per side (mean rk / 2).

## Data gates (evaluated before any outcome is computed)
| Gate | Rule |
|---|---|
| G1 | All 119 manifest requests return 200 and parse (no retries) |
| G2 | Every candle and kline time is a multiple of 3600 inside its request window or month; no conflicting duplicates; each zip holds one CSV member whose CRC32 matches |
| G3 | Defined p in ≥ 95% of evaluation decision hours and ≥ 90% of training hours |
| G4 | U ∈ [0.97, 1.03] in ≥ 99% of hours where U exists |
| G5 | ≤ 0.5% of hours that have C and B and an in-range U have \|p\| > 300 bps |
| G6 (report only) | Coinbase SOL-USD response sha256 compared with the local capture's per-window sha256. A mismatch means a revision or reformat; it is disclosed, not hidden. |

Any failure of G1–G5 → **DATA GATE**, and no outcome is computed.

## Decision criteria (all on the evaluation period)
| Criterion | Rule |
|---|---|
| C1 sample | ≥ 30 primary trades |
| C2 incremental | mean e > 0, and the bootstrap 95% lower bound > 0 |
| C3 economic | at S1, mean net rk (rk + 2·ln(1−c)) > 0, and its bootstrap 95% lower bound > 0 |
| C4 beats naive rules | mean rc of the primary rule > mean rc of B1, and > mean rc of B2 |
| C5 stable | mean e > 0 in both halves |
| C6 delay | mean net rk at S1 with the delay stress > 0 |
| C7 not outlier-driven | mean e excluding the five largest e > 0 |

- **SUPPORTED-PROVISIONAL** only if C1–C7 all pass. Even then it is still not alpha: exposure, an untouched window and executable checks remain.
- **INCOMPLETE** if C1 fails.
- **NOT SUPPORTED** if C1 passes and any of C2–C7 fails.

## Untouched confirmation window (pre-registered, not inspected)
- **When.** Only if the result is SUPPORTED-PROVISIONAL, a later separate job applies this exact rule, with τ unchanged, to decision hours 2026-11-16T00:00Z … 2027-02-15T23:00Z, after that window ends.
- **Confirmation requires:** ≥ 15 trades, mean e > 0 and mean net rk at S1 > 0.
- **Still not alpha.** Executable bid/ask, depth, latency and adverse-selection checks would still be required before any alpha notice.

## Power (design note, from synthetic data only)
- **What is detectable.** With about 150–180 trades and 24-h SOL volatility near 4%, the 95% interval for mean e spans roughly ±65 bps.
  - In the frozen synthetic tests, a planted +400 bps-per-event effect passed every criterion.
  - A planted +40 bps effect was not detected.
- **What a fail means.** A NOT SUPPORTED result therefore rejects large effects, not small ones. Small effects would also be economically marginal against the 20–160 bps round-trip costs of the verified routes.

## What this can and cannot show
- **Can show:** whether a common-currency Coinbase premium has incremental predictive content for 24-h SOL returns in one 12-month period, and whether its gross size and frequency could plausibly exceed verified retail route costs.
- **Cannot show:**
  - executable fills, queue position, latency or historical depth;
  - U.S. or state account eligibility;
  - causality ("retail identity");
  - performance outside 2025-06 … 2026-10.
