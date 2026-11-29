# Execution routes for a $1k–$10k US SOL account — snapshot 2026-11-15 04:09–04:15Z (SOL ≈ $71.1)

Raw responses (three order-book snapshots per venue, four Jupiter quotes, route-account priority fees) are in `raw/route-snapshots-20261115T0409Z.json.gz`. This is one 6-minute window, not a distribution. Costs widen in stress.

| Route | Fee (primary source) | Size-specific cost per side vs mid, from public books/quotes ($1k / $10k) | Other costs and risks |
|---|---|---|---|
| Kraken Pro SOL/USD | Official schedule, kraken.com/pro/fees (not region-labelled). Taker 0.80% / 0.60% / 0.38% / 0.35% and maker 0.40% / 0.30% / 0.22% / 0.20% at 30-day volume $0+ / $2.5k+ / $10k+ / $25k+ | 0.7–1.7 / 0.7–2.1 bps (spread 1.4 bps) | Limit-order (maker) fills are not assumed. Availability in Thomas's state not checked |
| Coinbase Advanced SOL-USD | Official tier table requires sign-in (help.coinbase.com), so unverified | 0.7–2.1 / 1.4–2.8 bps (spread 1.4 bps) | Fee unknown until order preview |
| Binance.US SOL/USD | Official page binance.us/fees: VIP 1 (under $10k 30-day volume) 0.00% maker and 0.0190% taker (the prose says 0.02%). The 0%/0.01% "Tier 0" applies to BNB/USD only. SOL/USD's tier is not named | 3.1–4.2 / 5.0–5.3 bps (spread 2.8 bps, thin top of book) | Thin book: larger or stressed orders cost more. State availability not checked |
| Jupiter aggregator (Solana DEX) | Docs: no platform fee unless an integrator adds one. Pool fees are inside quotes. Swap v1 is no longer maintained (v2 supersedes it) | Indicative quotes vs Coinbase mid: buy +5.2 / +7.0 bps, sell −7.5 / −6.5 bps (DEX price about 6 bps above Coinbase at quote time; round trip about −2 / +0.5 bps) | Base fee 5,000 lamports per signature. Priority fee on the route's accounts: median 300,416 micro-lamports/CU (p90 2.0M), about $0.01 per swap at 400k CU (p90 about $0.06). Failed transactions still pay fees. Fills are not guaranteed: realized slippage can reach the 50 bps tolerance, and sandwich/MEV risk applies. Needs on-chain USDC and wallet signing. Jupiter's terms page could not be retrieved, so US access is unverified |

Takeaways for test design:
- Fees, not book depth, dominate at this size on Kraken and Coinbase. Binance.US's published taker rate makes it the cheapest verified centralized route, at about 2 bps fee plus 3–5 bps of book.
- None of this validates protocol 003. That failure is gross-level (zero-cost interval [−29.97, +100.08] bps; gross mean −3.96 bps without its 5 best trades), and its gates stay as frozen.
- Cost assumptions for protocol 004 come from this table. Base: 10 bps per side (Binance.US 0.02% plus 8 bps, about 1.5× the worst measured $10k book walk). Stress: 62 bps per side (Kraken $2.5k-tier taker 0.60% plus 2 bps).
