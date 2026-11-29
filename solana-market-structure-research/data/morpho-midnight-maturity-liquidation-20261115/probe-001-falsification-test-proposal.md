# Proposed finite falsification test (NOT STARTED): does a post-maturity window survive for a slow liquidator?

## Status
- Proposal only. Not frozen as a protocol, not started, no recorder running. Starting it requires Thomas's direction.
- Probe 001 data (census of 2026-11-15) is development-only and excluded.

## Claim under test
- **C:** in ungated Base Midnight markets, debt outstanding after maturity often survives past +5 minutes, and the ramped incentive at that time exceeds the cost of exiting the seized collateral.
- **Markets covered:** chain 8453, USDC loan, WETH among the collaterals, `liquidator_gate` = 0, listed or unlisted, single- or multi-collateral.
- **Why +5 minutes:** that is the realistic floor for a small liquidator without a dedicated low-latency bot.
- The test is built to **falsify** C. It is not a backtest or a return forecast.

## Universe (fixed at start)
- The next 4 distinct maturity timestamps after the start among those markets, or 30 days, whichever comes first.
- **At-risk set A_M:** borrow positions whose on-chain `debt()` ≥ 100 USDC at the last block before maturity M.
- Discovery uses `list-markets` with `active_only` unset and `maturity_gte` = start. Each market's positions page is read to completion via cursor. Units are never treated as debt.

## Measurement per maturity M (window M−10 min to M+120 min)
1. **At M−10 min:**
   - an API positions census;
   - on-chain `debt()` and `collateral()` for every member of A_M;
   - oracle `price()`;
   - `eth_gasPrice`.
2. **Liquidation logs:**
   - `eth_getLogs` on Midnight `0xAdedD8ab…A18A` with topic0 = `Liquidate` (`0xb137b989…`) and topic1 = market id, over blocks [M, M+120 min];
   - this is the complete event source;
   - the API `partial_liquidation`/`full_liquidation` items are cross-checked against it.
3. **State at checkpoints +1, +5, +15, +60 and +120 min:**
   - on-chain `debt()` per member, with the block number, block timestamp and local receipt time;
   - oracle `price()` at +5 min.
4. **Exit cost:** a size-specific, anonymous, no-cost WETH→USDC quote on Base at the seized size, taken at +5 min.
   - The quote source is **not yet verified**.
   - If none qualifies, exit cost is UNKNOWN and the test ends at a DATA GATE before any economic decision.

## Completeness gates (any failure → INCOMPLETE, never a rejection)
- For each member, debt(M) − debt(t) equals the sum of `repaidUnits` from that position's `Liquidate` logs plus any repayment, exactly, at every checkpoint.
- Every checkpoint read succeeds, and every log range returns without truncation.
- At least 20 at-risk positions across at least 3 distinct maturities. Otherwise INCOMPLETE, which is not a rejection and not support.

## Pre-registered decision
- **Definitions:**
  - S5 = the debt-weighted share of A_M debt still outstanding at +5 min.
  - For that surviving debt, hurdle h = exit-quote round trip at the seized size + gas, valued at the observed gas price × 1,000,000 gas.
  - Incentive margin = lif(+5 min) − 1, with lif linear from 1 to `maxLif` over 3,600 s per source.
- **C FALSIFIED** if either holds:
  - S5 < 10%;
  - for more than 90% of the surviving debt, the incentive margin is ≤ h.
- **C SURVIVES (data fact only)** if both hold:
  - S5 ≥ 25%;
  - for at least half of the surviving debt, the incentive margin exceeds h.
- **INCONCLUSIVE** otherwise.
- None of these labels is profit. Real gas, failed attempts, latency, competitor behaviour, partial-fill sizing within $1k–$10k total capital and U.S. eligibility remain separate prerequisites. A survival result would only justify a separate execution-feasibility review, with no orders.

## Bounds
- ≤ 300 public reads and ≤ 20 MB per maturity window; at most 4 windows.
- ≥ 1 s between requests. Stop on HTTP 429 or a JSON-RPC error, with no automatic restart.
- **Allowed sources:** the Morpho public API and the Base public RPC only.
- **Not allowed:** keys, wallets, signatures, or simulated liquidation transactions.
