# Pilot 002 addendum A — qualifications (all pilot 002 files unchanged)

An independent review reproduced every pilot 002 field, 8 of 8 freeze hashes and 39 of 39 artifact hashes:
- 40 reads, 1,952,236 bytes, 775 s;
- 9 swap acquisitions totalling 57.162150 RAY.

The measurement result stands, as do all earlier failures. The collection link is ESTABLISHED, and the target is MEASURED at pilot scope.

1. **Net closure is not gross completeness.**
   - R5 shows each canonical account's net balance change matching the fetched transactions exactly. That cannot rule out missed transactions whose gross flows offset each other: an in-and-out pair inside the window, or an unfetched transaction that nets to zero for that account.
   - Upper-edge freshness is also unverified: only 1 of the 9 lists held a signature at or after window_hi.
   - So completeness of the gross transaction set is provider-conditional, not proven. "MEASURED" means the fetched ledger reconciles to the canonical net balances within the pilot's scope.
2. **Value each purchase once.**
   - "USDC paid" (70.305834 for the USDC-paid subset) and "RAY acquired" (57.162150 RAY, about $78 at the quote) describe the same purchases from the two sides of each swap.
   - Any dollar value of the flow uses one side only, such as acquired RAY × quote, and never their sum.
   - The results file lists them separately and forms no sum. Proposal 002's economic gate did combine them; see `proposal-ray-conversion-flow-test-002-addendum-a.md`.
3. **One window is not an economic rejection.**
   - Twelve minutes cannot establish the 30–180-minute flow distribution, its tails, or universal unprofitability.
   - "Small" in `pilot-002-results.md`, and "expected to fail" in the README and the proposal, describe this window only. They are not a decisive economic rejection.
