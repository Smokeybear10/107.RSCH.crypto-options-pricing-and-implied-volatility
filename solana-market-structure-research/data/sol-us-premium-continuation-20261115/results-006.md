# Protocol 006 results: U.S. spot premium continuation in SOL: NOT SUPPORTED

## Status
- **One frozen test.** The protocol was frozen at 2026-11-15T22:32:11Z (`protocol-006.frozen`, sha256 `827092d1…`), before any retrieval or outcome. It ran once, unchanged.
- **Exact frozen code.** The browser ran the frozen `p006.js` (sha256 of the injected source `ff5e9aae…`, equal to the frozen file).
- **Exploratory, not a holdout.** The SOL outcome series had already been used in protocols 001–004, so this is a retrospective falsification test.
- **No action taken:** no orders, accounts, keys, transfers or other financial actions.

## Retrieval and data gates
| Item | Result |
|---|---|
| Requests | 119 anonymous GETs (34 data.binance.vision, 85 api.exchange.coinbase.com), all HTTP 200, no retries |
| Received | 2,741,031 bytes in 167.7 s (22:35:03–22:37:51Z); caps were 120 requests, 25 MB and 15 min |
| G1 retrieval | pass |
| G2 alignment | pass: every bucket on the hour; 34/34 zip CRC32 matches; no conflicting duplicates; 468 SOL-USD hours outside the grid discarded unread |
| G3 coverage | pass: premium defined in 8,730/8,735 evaluation and 3,498/3,504 training hours |
| G4 stablecoin reference | pass: USDT-USD in [0.97, 1.03] for 12,421/12,421 hours |
| G5 bad prints | pass: 0 hours with \|p\| > 300 bps |
| G6 revision check | 43/43 Coinbase SOL-USD responses byte-identical to the earlier local capture |
| Missing hours (no fill) | C 10, U 11, B 0, X 0 |

- **No sign of later revision.** Binance Last-Modified dates fall on the first Monday after each month.
- **Saved evidence:**
  - per-response sha256 in `run/receipts-001.txt`;
  - input digest `0942f5a2…`;
  - raw bodies were not saved.

## Signal-side facts (no outcomes)
- **The common-currency premium is tiny.** In evaluation hours, its 1st–99th percentile range is −4.1 to +3.8 bps (median −0.03); it is positive 49% of the time.
- **Threshold.** The training τ (95th percentile of the abnormal premium) is 2.18 bps.
- **USDT/USD dominates the raw difference** (post hoc description, not a criterion).
  - The unadjusted SOL-USD minus SOL-USDT difference has a median of +2.9 bps in training and −5.2 bps in evaluation, close to ln(USDT/USD) itself (+2.8 and −4.9 bps).
  - Its sign differs from the adjusted premium's in 40% and 46% of hours.
  - So without the stablecoin conversion, the "premium" would mostly measure USDT, not SOL demand.

## Frozen result (evaluation 2025-11 … 2026-10; 192 non-overlapping 24-h trades, 16 a month)
| Statistic (bps per trade; month-block 95% interval) | Value |
|---|---|
| Common SOL return | −24.2 [−66.9, +20.2] |
| Coinbase SOL-USD return | −24.3 [−67.2, +20.0] |
| **Control-adjusted excess** (beyond momentum, BTC and time of day) | **−5.2 [−48.9, +40.0]** |
| Net at 10 bps per side | −44.4 [−87.2, −0.02] |
| Halves (excess) | −34.1 / +25.0 |
| Excess without the 5 best | −25.8 |
| One more hour of delay (net) | −49.4 |
| Baseline: momentum rule | +12.2 (34 trades) |
| Baseline: BTC rule | −38.7 (59 trades) |
| Baseline: time-of-day mean | −18.5 |

- **Criteria.** C1 (sample) passes; C2–C7 all fail. **Decision: NOT SUPPORTED.**
- **No reversal finding.** The direction was fixed in advance, and no mean-reversion rule is implied or should be adopted from this result.

## Economics (signal/cost diagnostic, conditional PnL; not executable profit)
- **No break-even cost.** The mean gross return per trade is negative, so the break-even cost per side is negative (−12.2 bps). No fee level, maker rebate or route makes the rule profitable in this window.
- **Cash simulations** (long/cash, all-in per trade, compounding on Coinbase closes, no leverage):

  | Scenario | $1,000 → | $10,000 → | Maximum drawdown |
  |---|---|---|---|
  | Gross | $626.67 | $6,266.70 | −52% |
  | 10 bps per side | $426.76 | $4,267.63 | −64% |
  | Kraken Pro verified taker tiers + 2.1 bps (dynamic 30-day volume) | $83.85 | $2,076.93 | −92% / −80% |
  | Stress, 62 bps per side | $57.52 | $575.24 | −94% |

- **Fees checked:**
  - Kraken Pro tiers (kraken.com/pro/fees) and Binance.US Tier I VIP fees (binance.us/fees) were read on 2026-11-15.
  - Coinbase Advanced tiers require sign-in and stay unverified.
  - State eligibility for Kraken and Binance.US is unresolved.

## Verification
- **Synthetic tests before the freeze.** JS and the independent Python implementation agreed on every compared quantity (0 mismatches). A planted large effect was detected, and every gate failure fired.
- **Real run recheck.** The independent Python recheck from the exported trade table and raw closes (`run/p006-export-001.json`, sha256 `19d59536…`) found 0 problems:
  - every trade's premium, timing, signal condition and non-overlap was checked;
  - it reproduced the outcomes, intervals, criteria and cash results with 0 mismatches against the browser run.

## Limitations
- **Exposure.** The outcomes are reused, and the analyst may know the broad 2025–2026 path. The control-adjusted excess is measured against the evaluation-period conditional mean, so it does not reward knowing the period's drift.
- **Power.** The 95% upper bound on the incremental effect is about +40 bps per 24 h, so small effects are not excluded. They would be uneconomic against verified retail costs.
- **Data limits:**
  - candles are last trades; asynchrony and bounce inside the hour are unmeasured;
  - bar timestamps are not historical receipt times;
  - there is no historical bid/ask, depth, queue or latency data;
  - spreads come from a single 2026-11-15 snapshot.
- **One period, one regime.** SOL's average 24-h return was about −18 bps over the evaluation year.
- **Confirmation window moot.** The pre-registered window (2026-11-16 … 2027-02-15) applied only to a SUPPORTED result. It should not be run as a rescue.
