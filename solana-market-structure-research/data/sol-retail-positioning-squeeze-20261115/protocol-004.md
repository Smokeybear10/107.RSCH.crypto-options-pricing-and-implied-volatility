# Protocol 004 — SOL retail-positioning squeeze (frozen before any outcome is computed)

## Hypothesis
When Binance USD-M SOLUSDT's global account long/short ratio is extremely low against its own trailing distribution (accounts crowded short), SOL rises over the next 48 hours as crowded shorts cover. Long only, US spot execution.

## Data (local, public, already downloaded)
- `../sol-perp-deleveraging-rebound-20261115/raw/binance-metrics-zip/` (1,796 daily files, all matching published checksums; see that study's manifest). Column used: `count_long_short_ratio` with `create_time` (UTC). Empty, unparseable or non-positive values are missing.
- Prices: `../shared-coinbase-SOL-USD-1h/coinbase-SOL-USD-1h-2021-12-01_2026-11-15.csv`. P(h) = open of the hour starting at h.
- Funding (baseline B3 only): `../sol-funding-settlement-rebound-20261115/raw/decoded/SOLUSDT-fundingRate-*.csv` (verbatim archive rows).
- Minute candles for traded events (Coinbase, granularity 60), for the minute descriptive check only.

## Definitions
- L(h): ratio from the row whose `create_time` is exactly h. If absent, the last valid row in [h − 15 min, h). Otherwise missing.
- Trailing rank of x at h: over the previous 720 clock hours with non-missing x, rank = (lt + 0.5·eq)/n, requiring n ≥ 600.
- Signal at hour h: rank(L) ≤ 0.05.
- Decision at h + 15 min. Entry at P(h + 1h), exit at P(h + 49h) (48-hour hold). One position at a time; signals while a position is open are skipped. A signal whose entry or exit price is missing is skipped.
- Window: signal hours 2022-01-01T00:00Z to 2026-10-29T00:00Z.

## Costs and cash
- Base 10 bps per side (from `../sol-execution-routes-20261115/execution-routes-001.md`). Stress 62 bps per side.
- Net return per trade = (exit/entry)·(1 − c)/(1 + c) − 1.
- Cash-constrained accounts start with $1,000 and $10,000. Each entry invests all available cash (notional = cash/(1 + c)), with no leverage and no borrowing. No entry is allowed below a $10 order. Report final cash, maximum drawdown and annualized return.

## Baselines (same entry/exit timing, 48-hour holds, non-overlapping on their own)
- B1 clock-only: every window hour.
- B2 recent drop: rank of r24(h) = P(h)/P(h − 24h) − 1 ≤ 0.05.
- B3 low funding: the latest funding rate settled at or before h, scaled to 8 h, with trailing rank among the previous 90 settlements ≤ 0.05.

## Decision criteria (all must pass for SUPPORTED)
1. Mean net at base cost > 0, with month-block bootstrap 95% CI lower bound > 0 (B = 10,000; mulberry32 seed 20261118; blocks = UTC month of entry).
2. Rule minus B2 mean net ≥ +25 bps, with joint month-block CI lower bound > 0.
3. Rule minus B3 mean net > 0.
4. Both chronological halves (by trade count) have mean net > 0 at base cost.
5. Mean net > 0 without the 5 best trades, and > 0 at stress cost.
6. Entry one hour later (P(h + 2h) to P(h + 50h)) has mean net > 0 at base cost.
7. Both cash-constrained accounts end above their starting cash at base cost.
8. At least 30 trades in at least 10 distinct months. Otherwise INCOMPLETE. INCOMPLETE also if more than 5% of window hours lack L(h) or more than 1% lack P(h).

## Descriptive only
24-hour and 72-hour holds; minute-level entry at h + 15 min; the crowded-long mirror (48-hour returns after rank(L) ≥ 0.95); results by year.

## Process
Compute once from local files, report every number, and change no threshold afterwards. A second, independently written implementation must reproduce the decision.
