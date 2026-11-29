# Protocol 003 — SOL perp deleveraging rebound (frozen before data)

## Hypothesis
In hours when Binance USD-M SOLUSDT open interest (contracts) falls sharply while SOL also falls sharply, part of the drop is forced selling (liquidations and de-risking). SOL spot then partly rebounds over the next 12 hours. Who pays: liquidated or de-risking perp holders who sell at market. Buyers who supply liquidity after the cascade are paid by the reversal.

## Data (public, read-only)
- Open interest: `https://data.binance.vision/data/futures/um/daily/metrics/SOLUSDT/SOLUSDT-metrics-YYYY-MM-DD.zip` for every day 2021-12-01 to 2026-10-31, each checked against its published `.CHECKSUM`. Use `create_time` (parsed as UTC) and `sum_open_interest` (contracts) only. Keep every raw CSV locally.
- Price: Coinbase Exchange SOL-USD hourly candles, `data/shared-coinbase-SOL-USD-1h/coinbase-SOL-USD-1h-2021-12-01_2026-11-15.csv` (sha256 recorded in provenance). P(h) = open of the candle starting at hour h.
- Minute candles (Coinbase, granularity 60) for the traded events only, used for the minute descriptive check.

## Definitions
- OI(h): `sum_open_interest` of the row with `create_time` exactly h. If absent, use the last row with `create_time` in [h − 15 min, h). Otherwise missing.
- d_oi(h) = OI(h)/OI(h − 1h) − 1. r1(h) = P(h)/P(h − 1h) − 1. Missing if any input is missing.
- Trailing rank of x at hour h: over the previous 720 hours with non-missing x, rank = (lt + 0.5·eq)/n. A rank needs n ≥ 600, otherwise none.
- Signal at hour h: rank(d_oi) ≤ 0.02 **and** rank(r1) ≤ 0.02 **and** r1 ≤ −0.015.
- Decision time h + 15 min. Entry at P(h + 1h). Exit at P(h + 13h) (12-hour hold). Long only, one position at a time. Signals during an open position are skipped.
- Window: signal hours from 2022-01-01T00:00Z to 2026-10-31T00:00Z.

## Costs and capital
- Base cost 40 bps per side (Kraken Pro taker 0.38% at the $10k+ 30-day tier, plus 2 bps slippage). Stress cost 90 bps per side (entry-tier taker 0.80%–0.90% plus slippage). No leverage. Fixed notional $1,000 and $10,000. Net return = exit/entry − 1 − 2·cost.

## Baselines
- B1 price-only: the same rule without the open-interest condition (rank(r1) ≤ 0.02 and r1 ≤ −0.015), non-overlapping on its own.
- B2 clock-only: long 12 h from P(h + 1h) for every window hour (unconditional drift).
- B3 open-interest-only: rank(d_oi) ≤ 0.02 without the price condition (descriptive only).

## Decision criteria (all must pass for SUPPORTED)
1. Mean net at base cost > 0, and the month-block bootstrap 95% CI lower bound > 0 (B = 10,000; mulberry32 seed 20261117; blocks = UTC month of entry).
2. Rule mean net minus B1 mean net > 0, with the joint month-block 95% CI lower bound > 0. This is the test that open interest adds something beyond a plain price drop.
3. Both chronological halves (split by trade count) have mean net > 0 at base cost.
4. Mean net > 0 without the 5 best trades, and > 0 at the stress cost.
5. Entry one hour later (P(h + 2h) to P(h + 14h)) has mean net > 0 at base cost.
6. At least 30 trades across at least 10 distinct months. Otherwise the result is INCOMPLETE and not supported.

INCOMPLETE also if more than 2% of window hours lack OI(h), or more than 1% lack P(h).

## Descriptive only (never a criterion)
- 4-hour and 24-hour holds; minute-level entry at h + 15 min; B2 and B3; per-trade distribution.
- $1k and $10k per trade, per year, total and worst drawdown, plus break-even cost per side.

## Process
Download and verify the data, save the raw files and code locally, compute once, and report every number, including failures. No threshold, window, horizon or cost changes after outcomes are seen. A second Python implementation must reproduce the decision from the local files.
