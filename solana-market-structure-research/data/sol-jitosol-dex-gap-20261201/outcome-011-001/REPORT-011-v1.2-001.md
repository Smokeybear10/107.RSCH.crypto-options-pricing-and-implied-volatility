# Protocol 011 v1.2 outcome 001: NOT SUPPORTED (both legs)

From 2026-07-01 to 2026-11-14 (136 days, 3,264 hours), the JitoSOL/SOL price on the three 0.01% DEX pools never moved 25 bp from the stake-pool value in either direction. Neither leg made a single trade. The hourly price, a median across pools, sat a steady 6 bp below the lower fair-value bound: 98% of hours were between −12.8 bp and +0.4 bp. That band is narrower than the 10 bp direct-unstake fee. Both legs are NOT SUPPORTED under the frozen decision rule (§6 of `protocol-011-v1.2/protocol-011-v1.2.md`). The result is final for 011: nothing is retuned.

## Custody
- **Frozen protocol:** `protocol-011-v1.2/`, list sha256 `8ecb350b1b273f0bd2dbe3a1fc88f875ffc62a480878c38a920016533ce0b025`. Its fresh-agent review gave PASS WITH NOTES (`autopilot/reviews/review-011-v1.2-2026-12-14.md`).
- **Capture:**
  - Approved by the operator in the chat. Run once, attended and natively on the MacBook, with CPython 3.13.5, from 2026-12-14T18:57:46Z to 19:00:55Z.
  - Exit 0, COMPLETED. All 25 requests answered HTTP 200 on the first attempt: 12 Kobe windows, 1 stake-pool account read and 12 GeckoTerminal pages. 0 retries, 1,219,261 bytes.
  - The pre-check (fair value only) passed before the first DEX request.
- **Pin:**
  - `capture_record_sha256` is `74f44764976d68c90e59ee480c8071cc9db11caa5e49c20304ca6c27fdd44ff9`.
  - It was sent in the chat and written to `autopilot/runs.ndjson` before any analysis, and it equals the file on disk.
- **Analysis:**
  - `p011.py analyze` ran twice with CPython 3.13.5, into `run-a/` and `run-b/`. Both gave D NOT SUPPORTED and P NOT SUPPORTED, with `results_canonical_sha256` `2f3a2364e5c65b41dc8cb597a099acc4c5ebc6f36f89acbb169367bcbd6c171a`.
  - The two folders are byte-identical except `run-info.json`. `results.json` sha256 is `33276b8c1c7e0c04614fc7a9e69635eab54d40d54a9fbd61873ab233ff717bfd`.
- **Raw data:** the GeckoTerminal answers in `capture-011-v1.2/raw/` stay on this Mac. They are not to be pushed or exported.

## Gates
- **Gate A passed** (custody, pins and files), with no problems.
- **Gate B passed**, with no problems:
  - **Coverage:** 3,238 of 3,264 hours priced (99.2%). The lowest weekly priced share was 92.9%, and at least one pool traded in every hour.
  - **Pools, all three used:**
    | Pool | Candles | Median disagreement with the others |
    |---|---|---|
    | Orca `Hp53XEtt…` | 3,258 | 0.72 bp |
    | Meteora `ERgpKaq5…` | 2,786 | 0.79 bp |
    | Raydium `2uoKbPEi…` | 3,172 | 0.65 bp |
  - **Fair value:**
    - 174 Kobe snapshots; no window hour lacked a fair value.
    - The 7-day rise was 5.7–11.7 bp over 166 spans, inside the 2–20 bp band.
    - The chain rate 1.31672738 equals Kobe's last snapshot: chain − Kobe = 7×10⁻¹² (0.0000001 bp).

## Criteria
| | Criterion | D (buy below, redeem) | P (sell above, re-mint) |
|---|---|---|---|
| | Trades | 0 | 0 |
| C1 | n ≥ 15 | false | false |
| C2 | Mean > 0 and bootstrap CI > 0 | false (no trades) | false (no trades) |
| C3 | Both halves > 0 | false | false |
| C4 | Excess over holding JitoSOL ≥ 1%/yr | false: −4.75%/yr | false: 0.00%/yr |
| C5 | Excess at 25 bp stress cost ≥ 0 | false: −4.75%/yr | true: 0.00%/yr |
| C6 | Mean without the top 3 > 0 | false | false |
| | **Decision** | **NOT SUPPORTED** | **NOT SUPPORTED** |

- **D's −4.75%/yr** is the staking a SOL holder forgoes. With no trade, D holds SOL while the benchmark JitoSOL rose 1.83% over the window (B = 1.018311).
- **P's 0.00%** is JitoSOL held throughout, which equals the benchmark.

## What the market did
The hourly DEX price is the raw median close across the pools. Its distance from the lower fair-value bound r_lo, over all priced hours:

| Percentile | 1% | 5% | 50% | 95% | 99% |
|---|---|---|---|---|---|
| Price / r_lo − 1 | −12.8 bp | −10.1 bp | −6.2 bp | −0.9 bp | +0.4 bp |

- No hour was below r_lo by θ (25 bp), and no hour was above r_hi by θ.
- JitoSOL traded at a small, stable discount. Arbitrage held it inside the cost of redeeming: the 0.1% unstake fee plus the wait. No gap was there to take.

**Descriptive variants**, which do not decide anything:

| Variant | D | P |
|---|---|---|
| θ = 10 bp | 2 trades, mean −6.7 bp | 0 trades |
| θ = 15 bp | 1 trade, +1.3 bp | 0 trades |
| θ = 50 bp | 0 trades | 0 trades |
| Best pool price each hour (cherry-picked, not tradable as a rule) | 6 trades, mean −13.2 bp | 9 trades, mean −19.8 bp |

All other variants gave 0 trades for both legs: no costs, no entry delay, a 3 h delay, a 168 h lock, the raw median close, and for P a 1 h cooldown.

## Review F1 reporting rule (fixed before the capture)
- **Chain − Kobe deviation:** +0.0000001 bp. Kobe matched the chain exactly.
- **P's `mean_g_stress`:** not defined (0 trades).
- **Effect:** the fragility rule does not apply, because P is not SUPPORTED. The 5–9 bp Kobe error that the review flagged is not present.

## Limits
- **Hourly closes are trade prices, not quotes.** A gap that opened and closed within the hour would not show. Catching one is a subsecond-to-minutes speed race, which is outside this project's scope.
- **The window is the six months of free GeckoTerminal history.** A depeg outside it is not ruled out; this window had none.
- **Costs are not the cause.** With zero cost there were still no trades. With the signal lowered to 10 bp, D found 2 trades that lost money on average, and P found none. No gap existed for costs to eat.

## Conclusion
- **011 is NOT SUPPORTED** for both legs. On these pools, JitoSOL's DEX price tracks its stake-pool value within about 13 bp. That is tighter than the redemption cost, so a slow-capital arbitrage has nothing to take at this account size.
- **Final:** never retune or re-capture 011.
