# Lead 3 — SOL perp deleveraging rebound: results of protocol 003

**Decision: NOT SUPPORTED.** Five of six frozen criteria fail. Only the sample-size criterion passes. No edge.

- Protocol: `protocol-003.md`, sha256 `1e65d32065cd91f368956de4baf24f0f9d029bdb578661f637824631fb9bac32`, frozen 2026-11-15T02:31:36Z. All open-interest data was downloaded after that, 03:03–03:07Z (only `.CHECKSUM` availability had been probed before freezing). Rules, costs, baselines and gates were not changed.
- What kind of test this is: a retrospective mechanism test on history. **It is not an untouched holdout.** The Coinbase hourly prices for the whole window were already loaded and used in leads 1–2, though never conditioned on open interest.
- Primary implementation `analysis_003.py`. Second, independently written implementation `replay_003.py`: 0 mismatches on every criterion, interval and the 157-trade list.
- No orders, signatures, transfers, purchases, accounts or new permissions.

## Data

- Binance USD-M SOLUSDT daily metrics archive: 1,796 daily zips (2021-12-01 to 2026-10-31). Every one matched its published `.CHECKSUM`. 517,091 five-minute rows. Eleven days have fewer than 288 rows; the minimum is 163.
- Window 2022-01-01T00Z to 2026-10-31T00Z: 42,337 hours. OI(h) missing for 10 (0.02%), price missing for 15 (0.04%). Both are under the INCOMPLETE limits. An exact on-the-hour OI row exists for 42,325 hours.
- Data defect not covered by the protocol: 201 rows (23 days, mostly 2022-03-07/08) report open interest = 0, which is impossible for this contract. They were treated as missing. Read literally instead (zero kept), the result is 155 trades, −53.21 bps net, CI [−116.31, +6.45], still NOT SUPPORTED (`replay-003-literal-zero-stdout.txt`).
- Prices: Coinbase SOL-USD hourly opens (shared file). Minute candles were fetched for the 157 trades only (descriptive check).

## Decision criteria (base cost 40 bps per side, stress 90 bps per side)

| # | Criterion | Result | Pass |
|---|---|---|---|
| 1 | Mean net > 0 and month-block 95% CI > 0 | −44.05 bps, CI [−109.97, +20.08] (157 trades, 53 months) | no |
| 2 | Rule minus price-only baseline > 0, joint CI > 0 | +18.80 bps, CI [−36.76, +76.30]; price-only −62.84 bps net (568 trades) | no |
| 3 | Both chronological halves > 0 | −21.06 / −66.74 bps | no |
| 4 | > 0 without the 5 best trades, and > 0 at stress cost | −83.96 / −144.05 bps | no |
| 5 | Entry one hour later (h+2h → h+14h) > 0 | −37.06 bps | no |
| 6 | ≥ 30 trades in ≥ 10 months | 157 trades, 53 months | yes |

Signals 173. Non-overlapping trades 157 (2022: 33, 2023: 46, 2024: 28, 2025: 30, 2026: 20), about 32.6 per year. Bootstrap: 10,000 month-block draws, mulberry32 seed 20261117.

## What the numbers say

- Before costs there is a small rebound: +35.95 bps per 12-hour trade. That compares with +17.16 for a plain price-drop rule and +4.17 for any hour (clock-only, n 42,307). But it is noisy: the middle half of 12-hour trade returns runs from −1.01% to +2.03%, and the extremes are −28.1% and +22.3%. The open-interest condition's +18.80 bps improvement over price-only is not distinguishable from zero.
- The trade breaks even at 17.98 bps per side, below any public retail fee level checked (next section).
- Descriptive, not criteria: 4-hour hold −72.73 bps net. 24-hour hold +1.84 bps net. Minute-level entry at h+15 min −33.60 bps net (157 of 157 with data). Open-interest-only baseline −67.37 bps net (631 trades). Gross 12-hour returns: median +26 bps, 56% positive.
- Hypothetical account at base cost: $1k gives −$4.40 per trade, −$144 a year, −$692 in total, worst drawdown −$869. $10k gives −$44.05 per trade, −$1,437 a year, −$6,915 in total, worst drawdown −$8,694. At stress cost: $1k −$2,262 total, $10k −$22,615 total.

## Qualifications

- **Open-interest timing is not proven publication time.** `create_time` is the snapshot time in Binance's archive, not when the value was published. Most archive files were rewritten long after their date: median 286 days later, with batches in Jun 2023 and Jul–Aug 2026; 1,448 of 1,796 files were last modified more than 7 days after their date. Archived values may therefore differ from what was visible live. The rule assumes a value is usable 15 minutes after its timestamp; the entry one hour later fails too.
- **Execution route and fees from official primary sources.** Kraken's official schedule (kraken.com/pro/fees, read 2026-11-15; the page is not labelled by region) lists spot taker / maker fees of 0.80% / 0.40% from $0, 0.60% / 0.30% from $2.5k, 0.38% / 0.22% from $10k and 0.35% / 0.20% from $25k of 30-day volume. At about 2.7 trades a month, a $1k account trades about $5.4k a month, which is the $2.5k tier (0.60% taker), so the frozen 40 bps is optimistic for it. A $10k account trades about $54k a month, the $25k tier (0.35% taker), which is close to the base cost. Coinbase's official fee table needs a signed-in account (its help page says so), so it was not used. Even maker fills at 0.20% per side would exceed the 17.98 bps break-even. Eligibility for Thomas's state was not checked.
- Slippage of 2 bps per side is optimistic right after cascades, when spreads widen. That only strengthens the negative result.
- Binance is offshore data used as a signal only. It says nothing about US trading eligibility.

## Files

`raw/binance-metrics-zip/` (1,796 zips as published), `raw/binance-metrics-manifest.json` (per file: sha256, `.CHECKSUM` text, Last-Modified, fetch time, CSV sha256), `raw/coinbase-SOL-USD-1m-candles-traded.csv` and `raw/coinbase-SOL-USD-1m-requests.csv` (with response sha256), `analysis_003.py` and its outputs, `replay_003.py` and its outputs, `analysis-browser-003.js`, `provenance-003.json`.
