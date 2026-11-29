# Probe 002, addendum A: scope qualifications (`probe-002-results.md` and every frozen file are unchanged)

## Independent audit, as reported
- 11/11 freeze hashes, 6/6 pinned-source hashes and 46/46 artifact hashes pass.
- A pure re-run of the decoder on the raw file reproduces the summary.
- The probe's scoped result stands: development sample, NO SIZABLE CURRENT EVENTS / below the size gate, quote source verified (indicative), executable economics UNKNOWN.

## Qualifications
1. **The two Nov 27 borrowers are not events or candidates.**
   - At block 57,858,617 their LTVs were 0.475 and 0.644 at the oracle price, against an LLTV of 0.86, so neither is liquidatable now.
   - Either may repay, or net through `take`, before 2026-11-27T15:00Z.
   - Their stored debt (1,034.19 and 507.93 USDC) is a current fact, not a forecast of unpaid debt at maturity.
2. **The ≈ $0.003 is not our cost.**
   - It is one third-party transaction's recorded L2 execution fee plus L1 data fee: 1.660e12 + 3.61e10 wei.
   - The receipt carried no operator-fee fields. Today's `getOperatorFee` returns 0, but the historical operator fee is unverified. The figure therefore holds only if no extra operator fee applied.
   - It was converted at today's oracle price, not the October price.
   - It covers that caller's own operation (liquidation plus an in-transaction swap). It is not a measurement of our liquidation gas, our priority fees under competition, or our failed attempts.
3. **Take/netting reconstruction needs whole-block, transaction-order reconciliation.**
   - The `Take` event does not state the per-position debt change. It depends on the buyer's and seller's credit and debt just before that transaction.
   - Addendum A §2 of the proposal therefore needs, for every block in the window:
     - all `Take`, `Repay` and `Liquidate` logs in transaction and log-index order;
     - each member's pinned debt before and after every transaction that touches it.
   - Checkpoint-only reads are not enough. Anything unexplained stays INCOMPLETE.
4. **Nothing more starts now.** No maturity schedule, no recorder and no larger census. The falsification proposal stays unfrozen and NOT STARTED.
