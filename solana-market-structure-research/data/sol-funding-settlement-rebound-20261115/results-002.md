# Lead 2 — SOL funding-settlement rebound: results of protocol 002

**Decision: NOT SUPPORTED.** All six pre-registered criteria fail. No edge.

- Protocol: `protocol-002.md`, sha256 `1f68ef96516b4bd3919a4ebcb7be2cbcd3ec30e2a909ef4e95a04f63b7755436`, frozen 2026-11-15T01:35:45Z, before any funding data was downloaded or any lead-2 outcome was computed. (Coinbase hourly prices from 2024-02 on were already in browser memory from lead 1, but they had not been lined up against funding.) The frozen file sits in the original study folder `~/Documents/Codex/2026-11-01/can/work/quant-research/data/sol-funding-settlement-rebound-20261115/`, which disappeared from the Mac at about 02:03Z on 2026-11-15 (not deleted by this session). This copy was written to `~/sol-research-staging-20261115/` instead.
- Run: browser pane on Thomas's Mac, public endpoints, no account or key; data retrieved 2026-11-15 01:36–01:45Z. Independent Python replay from the saved local files: `replay_002.py` (standard library only).
- No orders, signatures, transfers or purchases.

## What was tested

Hypothesis: after Binance USD-M SOLUSDT funding settlements that follow unusually high positive funding, SOL spot rises over the next hour (paid by perp longs who close or hedge around settlement).

- Predictor `f_prev`: the previous settlement's final rate scaled to 8 h (`rate × 8 / interval`). It is fully public before the decision. Final funding of the settlement being traded is never used.
- Trade at settlement T if `f_prev > 0.0001` and its trailing rank among the previous 90 events, `(lt + 0.5·eq)/90`, is ≥ 0.9. Buy at the Coinbase SOL-USD open of hour T, sell at the open of T+1h. Cost 5 bps per side plus $0.02 per side; $1k and $10k fixed notional.
- Window: settlements 2022-01-01T00:00Z to 2026-10-31T16:00Z (5,370 events; 2 lack an hourly price, 0.04%).
- Baselines: clock-only (every settlement) and recent-return (q = P(T−1h)/P(T−8h) − 1, trailing rank ≥ 0.9 and q > 0).

## Decision criteria (all required)

| # | Criterion | Result | Pass |
|---|---|---|---|
| 1 | Mean net > 0 and month-block 95% CI > 0 | −13.32 bps, CI [−34.89, +3.51] (170 trades, 17 months) | no |
| 2 | Rule minus clock-only > 0, joint month-block CI > 0 | −2.48 bps, CI [−24.34, +14.27]; clock-only −0.84 bps gross (n 5,368) | no |
| 3 | Rule gross > recent-return rule gross | −3.32 vs +0.04 bps (n 591) | no |
| 4 | Both chronological halves > 0 | −33.65 / +7.02 bps | no |
| 5 | > 0 without the 5 best trades, and at 15 bps per side | −26.28 / −33.32 bps | no |
| 6 | Minute-level entry T+2 min, exit T+62 min, net > 0 | −16.03 bps (170 of 170 with data) | no |

Bootstrap: 10,000 month-block draws, mulberry32 seed 20261116. The Python replay ports the generator bit-exactly and reproduces every interval.

Trades: 170 (2023: 65, 2024: 103, 2025: 2). First 2023-01-14T16:00Z, last 2025-08-14T16:00Z. Trades cluster in a few high-funding episodes (early 2023, Nov 2023–Jan 2024, Feb–Mar 2024, late May–Jun 2024, Nov–Dec 2024).

## Descriptive checks (not decision criteria)

- Short the hour before settlement (same 170 events): −6.37 bps net, CI [−15.01, +3.84].
- Mirror branch, short after negative funding (`f_prev < 0`, rank ≤ 0.1): −9.62 bps net, CI [−22.54, +2.56], n 563.
- One hour later (T+1h → T+2h): −1.07 bps net.
- All above-baseline funding events (`f_prev > 0.0001`, any rank): −7.61 bps gross, n 349.
- Next-hour gross return by trailing-rank decile (n, bps): 0: 584, +0.91 · 1: 494, −3.44 · 2: 503, −6.80 · 3: 493, +4.06 · 4: 504, −0.48 · 5: 568, +3.82 · 6: 457, −0.23 · 7: 588, −1.93 · 8: 628, −1.87 · 9: 549, −2.60. No monotone pattern.
- Break-even cost: −1.66 bps per side. The rule loses before costs.

## Hypothetical account (fixed notional, arithmetic returns)

| | $1,000 | $10,000 |
|---|---|---|
| Per trade | −$1.37 | −$13.36 |
| Per year (65.8 trades/yr over the 2.58-year active span) | −$90, CI [−$232, +$20] | −$879, CI [−$2,300, +$228] |
| Total, 170 trades | −$233 | −$2,270 |
| Worst drawdown | −$335 | −$3,321 |

## Point-in-time and execution notes

- Margin from `f_prev`'s settlement to entry: at least 8 h for every trade (all trades fell in 8-hour-interval periods). Across all window events the minimum is 2 h, in 2-hour-interval periods (98 events under 3 h; none traded). Measured to a decision at T−1h, these are 7 h and 1 h. The protocol text's "at least 3 h" is wrong for 2-hour periods; no trade is affected.
- Binance funding is offshore data used only as a public signal. It says nothing about US trading eligibility. The traded leg is Coinbase SOL-USD spot, long only.
- Prices come from one venue (Coinbase). The 1-hour result was rechecked at minute resolution (criterion 6).
- Costs: the frozen 5 bps per side is far below what a $1k–$10k account pays (Kraken Pro publishes 0.22%–0.80% per side depending on tier; see `../sol-perp-deleveraging-rebound-20261115/lead-ranking-002.md`). The rule loses before costs (−3.32 bps gross), so the decision does not depend on the fee level.

## Reproduction

- `decode_inputs_002.py` rebuilds the 60 verbatim monthly funding CSVs (NUL-joined digest `4fae2d11…`, all published `.CHECKSUM` files matched at download) and the canonical opens file (`19b05fde…`).
- `replay_002.py` re-implements events, ranks, rule, baselines, criteria, descriptives and account arithmetic from those files. It matches the browser run on all 24 compared items, including the 170-trade list and every bootstrap interval (`replay-002-stdout.txt`, `replay-002-output.json`).
- Browser state at decision time is saved in `../../browser-state/` (sha256 in `SHA256SUMS-browser-state.txt`).
