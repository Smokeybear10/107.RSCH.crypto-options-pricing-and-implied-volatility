# Lead 4 — SOL retail-positioning squeeze: results of protocol 004

**Decision: NOT SUPPORTED.** 3 of 8 frozen criteria pass (beats low funding, survives a one-hour delay, sample size). It fails the main tests: the interval includes zero, there is no meaningful gain over a plain recent-drop rule, and it fails the second half, the 5-best removal, stress cost and the real cash account.

- Protocol `protocol-004.md`, sha256 `f7fb0658b10dbcfbc8652021efbfa4ec501c91d9f3fe65a7e588f80c2935a344`, frozen 2026-11-15T04:15:16Z, before any outcome was computed. Nothing was changed afterwards.
- Primary `analysis_004.py`. Second, independently written `replay_004.py`: 0 mismatches, covering every criterion, interval, cash account and the 177-trade list.
- Retrospective test, not a holdout. The long/short column came from files downloaded for lead 3; only its presence and emptiness were checked before freezing. Coinbase prices and Binance funding had been used in leads 1–3. The archive timestamps carry lead 3's caveat: `create_time` is not a proven publication time, and most files were rewritten later.
- Costs come from `../sol-execution-routes-20261115/execution-routes-001.md`: base 10 bps per side (Binance.US published taker 0.02% plus an 8 bps book/slippage allowance), stress 62 bps per side (Kraken $2.5k-tier taker 0.60% plus 2 bps).
- No orders, signatures, transfers, purchases, accounts or new permissions.

## Data
`count_long_short_ratio` from the 1,796 verified Binance daily metrics files: 517,091 rows, 5,790 invalid (empty), mostly January 2022. Window 2022-01-01 to 2026-10-29: 42,289 hours, 457 missing the ratio (1.1%, limit 5%) and 15 missing a price (limit 1%).

## Decision criteria

| # | Criterion | Result | Pass |
|---|---|---|---|
| 1 | Mean net > 0, month-block 95% CI > 0 | +20.10 bps per 48 h trade, CI [−95.15, +135.97] (177 trades, 51 months) | no |
| 2 | Beats recent-drop rule B2 by ≥ 25 bps, joint CI > 0 | +10.68 bps, CI [−130.65, +155.22]; B2 +9.42 bps (217 trades) | no |
| 3 | Beats low-funding rule B3 | +76.93 bps; B3 −56.82 bps (166 trades) | yes |
| 4 | Both chronological halves > 0 | +86.91 / −45.95 bps | no |
| 5 | > 0 without the 5 best; > 0 at stress cost | −33.03 / −83.57 bps | no |
| 6 | Entry one hour later > 0 | +12.38 bps | yes |
| 7 | Cash accounts ($1k and $10k, all cash each trade, no leverage) end above start | $1,000 → $853.53 and $10,000 → $8,535.32 (−14.65%, −3.23% a year, worst drawdown −70.99%) | no |
| 8 | ≥ 30 trades in ≥ 10 months | 177 in 51 | yes |

Clock-only (B1): −2.86 bps net over 48 h (n 42,259).

## Descriptive only
- 24-hour hold +17.36 bps net; 72-hour hold +65.23 bps; minute-level entry at h+15 min +7.39 bps (177 of 177 with data).
- By year (trades, mean net bps): 2022 35, −179.21 · 2023 27, +413.51 · 2024 43, +88.96 · 2025 36, −82.93 · 2026 36, −60.38. The average depends on 2023.
- Gross 48 h returns are wide: median +81 bps, interquartile range −3.5% to +4.2%, 55% positive. The positive arithmetic mean does not survive compounding: the cash account loses about 15% and at one point was down 71%.
- Mirror check: after crowded-long hours (rank ≥ 0.95), the 48-hour mean was −140.89 bps net (202 trades). This was not a decision criterion. Having now been seen, it cannot serve as an untouched test of a sell-when-crowded rule later.
- At stress cost, $1,000 → $135.44.

## Files
`raw/coinbase-SOL-USD-1m-candles-traded.csv` and `raw/coinbase-SOL-USD-1m-requests.csv` (with response sha256). The shared inputs are the lead-3 metrics zips, the lead-2 funding archive and the shared Coinbase hourly file. Code and outputs are listed in `provenance-004.json`.
