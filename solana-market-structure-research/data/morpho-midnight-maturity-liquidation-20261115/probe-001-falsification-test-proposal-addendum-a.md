# Addendum A to the unfrozen falsification proposal (`probe-001-falsification-test-proposal.md`, sha256 a35f4925…, left unchanged)

## Status
- The proposal stays **unfrozen and NOT STARTED**. No maturity schedule, recorder or collector exists.
- The probe-002 development census found 2 sizable positions at one maturity within 30 days, against the gate's 20 positions, 20 borrowers and 3 maturities. That census is current debt only, not a forecast. The proposal is therefore not runnable on the present sample.
- Probe 001 and probe 002 data are development data and are excluded from any future test.
- The corrections below replace the conflicting parts of the original before any freeze.

## 1. The at-risk set must be defined at the last pre-maturity block, not by an M−10 min census
- **The block.** Let b*(M) be the last block with timestamp ≤ M. Post-maturity mode requires `block.timestamp > maturity`, so b* is the last state before liquidations in post-maturity mode can start.
- **The set.** A_M = {(id, user) : `debt(id,user)` at b* ≥ 100 USDC}, read on-chain at b*. An API census at M−10 min is only a candidate list. It can miss:
  - positions whose debt increases through `take` (seller side), which is allowed until maturity;
  - positions opened or changed after the census;
  - positions the indexer has not yet seen. Probe 002 measured the indexer at 13–66 blocks behind head.
- **Candidate superset.**
  - The API census at M−10 min and again at M;
  - plus every borrower or seller appearing in `Take`, `Repay` or `Liquidate` logs of the market between the census block and b*;
  - each member then confirmed with `debt()` and every `collateral(index)` pinned at b*.
- **Provider retention.** Reads pinned at b* need the provider to still serve that state. Base blocks now arrive about every 0.2 s, by probe 001→002 block arithmetic. If a pinned read fails, the result is a DATA GATE, never a fallback to "latest".

## 2. Debt transitions: take/netting and bad-debt realization
Per the pinned source (`midnight@1abf68fc`), a borrower's stored debt changes only through:
- **`Repay(units)`:** debt − units.
- **`Liquidate`:**
  - bad debt is realized first, as debt − `badDebt`, which the lenders write off;
  - then debt − `repaidUnits` on one collateral index.
  - A pure bad-debt realization has zero repaid and zero seized.
- **`Take`:**
  - as buyer, debt is netted down by `units − buyerCreditIncrease`;
  - as seller, debt rises by `units − sellerCreditDecrease`, which is allowed only until maturity.
  - The event does not state the per-position debt change directly.

**Reconciliation rule.** For each member between checkpoints:
- Δdebt (on-chain, pinned blocks) = Σ`Repay.units` + Σ`Liquidate.repaidUnits` + Σ`Liquidate.badDebt` + (netting from `Take`).
- The `Take` part is derived from pinned `debt()` reads at the blocks just before and after each `Take` that touches the member.
- Any unexplained remainder makes the test INCOMPLETE.
- Debt that leaves through bad debt or `take` netting is **not** available to a liquidator. Survival S5 must count only debt that is still repayable through `liquidate` at +5 min.

## 3. A dimensionally valid net-USDC ledger (replaces the "hurdle h")
The original hurdle "exit-quote round trip + gas" is invalid on two counts:
- it adds gas dollars to a bonus fraction;
- it charges a spot round trip that the liquidation never makes. The liquidator sells the seized collateral once, one way.

**Replacement,** for a hypothetical repayment r (USDC) on collateral index i at time t:
- seized s = ⌊⌊r·lif(t)/WAD⌋·10³⁶/Pᵢ(t)⌋, per source, with:
  - lif(t) = min(maxLifᵢ, 1 + (maxLifᵢ − 1)·(t − M)/3600);
  - maxLifᵢ from the seized collateral's own LLTV and cursor;
  - Pᵢ the on-chain oracle at t's block.
- **π(t) = X(s, t) − r − C(t),** all in USDC, where:
  - **X** is the one-way, size-specific exit proceeds for s at t. For WETH, use QuoterV2 or a fill, labelled "quote" unless it is a fill. For USDC collateral, X = s at face value, with no swap.
  - **C** is every cost, converted to USDC at the same timestamp:
    - Base fees of the liquidation transaction and of any separate exit transaction (§4);
    - expected failed-attempt fees;
    - any flash or callback costs;
    - any price-limit or slippage reservation.
- **Comparisons as fractions** are allowed only as π/r, or as lif·X/(s·P) − 1 − C/r. A fixed gas amount never enters a fraction as dollars.
- **Multi-collateral markets** need each borrower's actual indexes and amounts. Bad debt is computed across all of a borrower's collaterals at their own maxLif, as `liquidate` does, before any repayment.
- **Decision variables.** S5 and π are evaluated per member at the block of the +5 min checkpoint. The original 10%/25%/90%/50% decision thresholds stay, but they are applied to the debt-weighted share with π > 0 instead of "margin > h".

## 4. Base fees and what can and cannot be bounded
- **The fee.** Per `docs.base.org/specifications/transactions/network-fees`: totalFee = gasUsed·(baseFee + priorityFee) + l1Fee + operatorFee. The original "observed gas price × 1,000,000 gas" omits the L1 data fee, the operator fee and the priority fee, and it assumes the gas.
- **GasPriceOracle (`0x4200…000F`) bounds** may qualify assumptions:
  - `getL1FeeUpperBound(size)` for an assumed unsigned transaction size;
  - `getOperatorFee(gas)` for an assumed gas.
  - At probe-002 block B these were 1.66e10 wei for 1,000 bytes, and 0 for 271,371 gas. The base fee was ≈ the 0.005 gwei floor.
  - These are bounds on assumptions, not measurements.
- **Actual liquidation gas is unmeasured.** No transaction was simulated or sent.
  - QuoterV2's `gasEstimate` (≈ 73k–112k in probe 002) covers the swap only, not `liquidate` + callback + transfers.
  - The one observed third-party liquidation used 271,371 gas and cost ≈ $0.003 (L2 + L1; the receipt had no operator-fee fields). That is a reference for that caller's own operation, not ours.
  - Priority fees under competition and failed attempts are unknown. They can dominate a few-dollar incentive.

## 5. Still unverified
- **Deployed-versus-source equivalence** for Midnight, QuoterV2 and GasPriceOracle. Probe 002 verified the market ids and parameters, the pool addresses (CREATE2), and one log against the API, but no bytecode-to-source proof.
- **U.S. trading eligibility.** It is not established by API access or an ungated contract, and there is no legal conclusion.
- **Size gate.** Add "≥ 20 distinct borrowers" to the gate, for independence. If a later census still falls below 20/20/3, the proposal stays INCOMPLETE and nothing is scheduled. That is not a rejection.
