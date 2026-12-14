# Solana market-structure research: no edge found (summary, 2026-11-27; updated 2026-12-14 with 011)

**Bottom line.** No mechanism screened so far has credible evidence of a tradable edge for a US account of $1k–$10k without a speed race. Every pre-registered test that reached real data came back NOT SUPPORTED or INCOMPLETE. The feasibility and data probes found no verified profit. No result was retuned after its outcome was seen. This is the defensible failure the project's rules prefer to a false claim of alpha.

## Pre-registered tests on real data
| # | Mechanism | Decision | Key numbers |
|---|---|---|---|
| 001 | Epoch stake-unlock pressure: short SOL after boundaries with high deactivating stake | NOT SUPPORTED | 140 trades; −23.1 bp net per trade at 5 bp a side, 95% CI −68.3 .. +21.0; slope of the wrong sign; fails all five tests |
| 002 | Funding-settlement rebound: long SOL after high-funding Binance settlements | NOT SUPPORTED | 170 trades; −13.3 bp net, CI −34.9 .. +3.5; fails all six tests |
| 003 | Perp deleveraging rebound: long SOL after sharp falls in open interest and price | NOT SUPPORTED | 157 trades; +36.0 bp gross but −44.1 bp net per 12 h at 40 bp a side, CI −110.0 .. +20.1; also fails before costs |
| 004 | Retail positioning squeeze: long SOL when accounts are crowded short | NOT SUPPORTED | 177 trades; +20.1 bp net per 48 h, CI −95.2 .. +136.0; halves +86.9 / −46.0; a $1k real-cash replay ends at $853.53 |
| 006 | US spot premium continuation: Coinbase premium over Binance predicts SOL | NOT SUPPORTED | 192 trades; −44.4 bp net at 10 bp a side, CI −87.2 .. −0.02 |
| 007a | Solana's share of USDC supply predicts SOL | NOT SUPPORTED | 78 trades; fails five of seven criteria; excess +0.41%, CI −2.32% .. +3.20%; second half −2.77% |
| 008 | SOL-treasury 8-K filings (Item 3.02): mandated buying | INCOMPLETE | 5 trades against 15 needed; mean +7.60%, CI −6.18% .. +27.44%; −3.75% without the top 3 |
| 009 | Staked carry: long JitoSOL, short SOL perp, against T-bills | NOT SUPPORTED | −0.56%/yr excess at 25 bp, CI includes 0; +1.23%/yr with no costs (hurdle 2%); 4 liquidations; total +17.1% against T-bills +20.0% over 47 months |
| 011 | JitoSOL DEX price vs stake-pool value (buy below and redeem; sell above and re-mint), 0.01% pools, hourly | NOT SUPPORTED (both legs) | 0 trades in 136 days at θ = 25 bp; DEX price / fair − 1 between −12.8 and +0.4 bp in 98% of hours (median −6.2 bp), inside the 10 bp unstake fee; Kobe matched the chain exactly |

## Earlier screens and probes (no verified profit)
- **Hylo rebalance:** all 172 usable conversion margins were negative.
- **Orca stablecoin LP:** both 24 h jobs stopped with unresolved clock or stall outcomes. No verified alpha.
- **Jito native-SOL reserve redemption:** the fixed $1,000 expected quote cycle was negative.
- **Public SOL directional and funding-increment rules:** both rejected; no profitable edge.
- **Raydium buyback flow:**
  - the wallet-delay test failed its 30 s entry gate;
  - the later pilots measured the fee-to-RAY conversion flow (about $351 an hour in one 12-minute window) but no economics;
  - the broader flow test was never frozen.
- **Keeper bounties, Meteora LP, Manifest SOL/USDC spot:**
  - keeper bounties failed their route gates;
  - Meteora was excluded as a funded US venue;
  - Manifest had no verified alpha.
- **LST discount state (005/005b):** the 24 h recording failed its frozen data gate (the Mac slept), so the mechanism remains **untested**, not rejected.
- **Morpho Midnight maturity liquidations:** only dust or below-size events; executable economics unknown.
- **Dated crypto basis:** the source gap was resolved, but eligibility and execution risk are unresolved.

## What the evidence says
- **Price-signal rules on SOL (001–004, 006, 007a) did not survive retail costs.** Where there was gross movement (003, 004), costs, halves or the top-few-trades checks removed it.
- **The JitoSOL DEX price is held to its stake-pool value (011).** Over 2026-07-01..11-14 it stayed within about 13 bp of fair value, tighter than the cost of redeeming, so a slow-capital arbitrage had nothing to take. This also bears on the untested LST discount state (005): on hourly DEX closes, JitoSOL showed no discount worth trading in that window.
- **Structural carry (009) is real but too small.** Staking plus funding earned about 6.5% a year of capital. Rebalancing, liquidations in rallies and a 4–5% T-bill rate took all of it.
- **Two mechanisms were never truly tested:**
  - LST discount state (data gate);
  - the US-venue half of 009: Coinbase Derivatives' instrument list now needs authentication.
  Neither failure is evidence against the mechanism.
- **The rules held.**
  - Every test was frozen before its data were read.
  - Every frozen test was reviewed independently.
  - Nothing was relabelled: 007a's NOT SUPPORTED, rec24's data gate and the Hylo, Orca and Jito failures stand as recorded.

## Where everything is
- **Study folders:** `data/<study>/`. Each holds its protocol, frozen hashes, raw inputs, analysis and results files.
- **Run log:** `data/autopilot/runs.ndjson`.
- **Workflow and queue:** `data/autopilot/WORKFLOW.md`.
- **Independent reviews:** `data/autopilot/reviews/`.
- **009 outcome:** `data/sol-staked-carry-20261126/outcome-009-v1.6-001/REPORT-009-v1.6-001.md`.
- **011 outcome:** `data/sol-jitosol-dex-gap-20261201/outcome-011-001/REPORT-011-v1.2-001.md`.

## Next
Nothing new starts without the operator's decision (workflow Queue 2). Options worth a decision, none started:
1. stop here and keep this as the project's result;
2. a separately frozen US-venue carry study, if a public or keyless US perp funding source exists, with its window starting no earlier than 2026-11-06;
3. a new LST discount-state recording on a host that stays awake.
