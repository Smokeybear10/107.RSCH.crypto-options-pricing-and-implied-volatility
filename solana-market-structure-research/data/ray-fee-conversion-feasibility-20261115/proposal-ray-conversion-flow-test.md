# Proposal (NOT STARTED): prospective 30–180-minute RAY conversion-flow test

Status: proposal only. Nothing is scheduled or running, and nothing will start without Thomas's direction. It is not frozen as a test protocol. A separate frozen protocol, with its own pilot, would be needed first.

## Question
Do inventories awaiting conversion predict the RAY the protocol acquires over the next 30, 60 and 180 minutes, beyond a recent-conversion baseline? The inventories are the uncollected pool-fee stock plus non-RAY tokens held by the collection wallets. Even if they do, is the flow large enough, relative to RAY depth and cost, to matter at $1k–$10k?

## Measurement (all no-cost public reads; amended after pilot 001)
- **Panel rule (new, to be frozen before collection).** Rank CLMM/CPMM pools by API `fee24h` (sortField `fee24h`, desc), not by TVL. Pilot 001 showed that TVL leaders are mostly inactive. Take at most 20 from one received page and label it a panel.
- **Inputs, state each minute (`getMultipleAccounts`, at most 10 accounts per call):**
  - panel protocol and fund counters, in raw units per mint;
  - the collection wallets' token accounts for the main fee mints.
- **Target:** RAY acquired by the documented collection wallets (CLMM `projjos…`, CPMM `ProCX…`), measured as RAY balance change plus RAY moved to the buyback holding `DdHDoz…`.
  - Measured from balance snapshots, so no per-transaction parse is needed.
  - Semantics are checked on a fixed, pre-registered sample of transactions: collect, swap and transfer instructions.
- **Collections:** counter decreases, plus `CollectProtocolFee`/`CollectFundFee` instructions in sampled transactions. Pilot 001 saw none, so this link must be shown before any forecast.
- **Relevance:** RAY depth and cost from size-specific public quotes at $1k and $10k. Gate: STOP-ECON if the 90th percentile of RAY acquired in a window is small relative to that depth.

## Baselines and decision
- **Baseline:** RAY acquired in the previous window, plus time of day.
- **Augmented model:** adds fee stock and wallet inventories. Evaluated with causal receipt-time rules as in amendment 005a, and dependence-robust inference as in 005c.
- **Gates, in order:** data completeness; collection-link evidence; economic relevance; minimum independent episodes; then out-of-sample improvement.
- Any later PnL would use $1k/$10k cash accounts and inventory limits.

## Known obstacles
- **Continuous trickle.** The CLMM collection wallet is active every few seconds and converts in small amounts (earlier median 3.85 RAY), so forecastable lumpy demand may not exist.
- **Uncertain collection link.** The collection schedule and partial routing through USDC and the treasuries are unknown.
- **Load on public endpoints.** Every-minute reads for 24h or more need a bounded recorder like the LST one. That means another collector, which would require direction.
