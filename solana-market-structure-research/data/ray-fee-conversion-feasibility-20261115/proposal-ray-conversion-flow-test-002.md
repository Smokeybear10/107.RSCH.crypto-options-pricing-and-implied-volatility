# Proposal 002 (NOT STARTED): prospective RAY conversion-flow test

## Status
- Fully specified so it could be frozen as written. It is not frozen as a protocol, not started, and no recorder is running.
- Starting it needs Thomas's direction. Starting means a new bounded long recorder.
- Its sha256 is recorded in research-sources, so any later edit is visible.
- Pilot 002's window is development data and is excluded from every test.
- It supersedes the first proposal, `proposal-ray-conversion-flow-test.md`, which is kept unchanged.

## Hypothesis
- **H1:** protocol fees awaiting collection and conversion predict the RAY the channel acquires over the next W ∈ {30, 60, 180} minutes better than a recent-conversion baseline does. Those fees are:
  - uncollected protocol-fee stock in pools whose AmmConfig owner is a documented collector;
  - the collectors' non-RAY balances.
- **H0:** no improvement over the baseline.

## Prior evidence and expected outcome
- In pilot 002, conversion followed collection 2–5 s later (median 3 s), and both collectors' USDC balances were 0 at both snapshots. The channel converts on collection, so the timing of its RAY demand is set by the collector's collection timing.
- The measured scale was small: about $351/hour paid in USDC, and 57.2 RAY (about $78) in 12 minutes.
- The cost side is larger: the round trip costs 0.156% at $1k, and the price impact at $10k is 0.15%.
- So the economic gate E below is expected to fail. It is evaluated before any forecast and ends the test.

## Universe (fixed at start)
- The collectors, holding, canonical token accounts and program admin are exactly those of pilot 002.
- **Fee-stock panel:** the first 20 CLMM/CPMM items of one `list-v2` page sorted by fee24h, taken once at start and fixed for the run. A pool whose config owner is not a documented collector is excluded.
- **Priced amounts:** USDC at 1.0, and RAY at the latest quote. Every other mint is UNKNOWN: it is kept in raw units per mint, left out of USD totals, and never summed across mints.

## Measurement
Every 10 minutes, at UTC boundary + 130 s, using pilot 002's methods and its decoder rules unchanged:
- `getMultipleAccounts` (jsonParsed) on the five canonical accounts: 1 read.
- `getMultipleAccounts` (base64) on the panel: 2 reads.
- `getSignaturesForAddress` on the 9 watched addresses with `until` set to the last signature seen for that address: ≥ 9 reads.
- `getTransaction` (jsonParsed) for every new successful signature: about 15 per cycle at pilot rates.

Every 60 minutes, 4 Jupiter quotes ($1k and $10k buy, then sell back), sent only in the safe phase while the LST recorder is still running.

**Interval gates.** Each 10-minute interval must pass R1–R5 of pilot 002. An interval that fails R5 is missing: never imputed, never backfilled.

**Target.** The RAY acquired by the channel in (t, t+W]:
- SWAP_ACQUISITION RAY by slot, reconciled to the canonical-account deltas.
- RAY-fee collections, holding transfers and incoming transfers stay separate and are not purchases.

**Predictors at origin t** (only data received by t, with the causal receipt rules of amendment 005a):
- USDC protocol-fee stock (panel counters on the USDC side), plus collector USDC;
- RAY-denominated protocol stock;
- the number of panel pools with non-zero protocol stock;
- time since the last observed collect.

**Baseline.** RAY acquired in (t−W, t], plus UTC hour of day.

## Bounds
- **Duration:** 72 hours.
- **Rates and caps:**
  - ≤ 1 request/s overall, and ≥ 3.01 s between Jupiter calls;
  - ≤ 60 reads per 10-minute cycle, ≤ 26,000 reads in total;
  - ≤ 2 GB received;
  - ≥ 5 GB free disk, and the study folder ≤ 2 GB.
- **Cycle budget.** If a cycle has more new signatures than its budget, it is marked PARTIAL and its window is excluded.
- **Failures:**
  - a failed request ends that cycle as incomplete;
  - three consecutive incomplete cycles, any HTTP 429 or any JSON-RPC error stop the recorder.
- No automatic restart and no duplicate instance.
- Checksummed segment exports every 6 hours.

## Decision gates, in order
1. **STOP-DATA:** fewer than 80% of intervals pass R5.
2. **STOP-LINK:** fewer than 50 linked protocol legs over the run.
3. **STOP-ECON:** the flow is too small to matter at $1k.
   - Measure the 90th percentile of USD-valued RAY acquired per non-overlapping 60-minute window, counting USDC-paid amounts plus RAY at the hourly quote.
   - Its price impact is interpolated from the $1k and $10k quote impacts, scaling linearly below $1k.
   - STOP-ECON if that impact is below half the median $1k round-trip cost.
   - A flow that cannot move the price by its own cost leaves nothing to forecast for profit.
4. **INCOMPLETE:** fewer than 30 non-overlapping 60-minute windows containing at least one collect, or data on fewer than 2 of the 3 UTC days.
5. **Forecast:**
   - Regress log(1 + RAY acquired over the next W) on the baseline plus the predictors.
   - Use rolling-origin, non-overlapping origins.
   - Compare mean absolute error with the baseline's, using a day-block bootstrap (seed 20261122), the dependence-robust rule of amendment 005c.
   - SUPPORTED requires a 95% CI for the improvement above 0 and an improvement in both halves.
   - Otherwise NOT SUPPORTED.
6. **Paper PnL**, only after gates 1–5 pass:
   - $1k and $10k cash accounts, long-only spot RAY, no leverage, at most one open position;
   - entry and exit at sequential public quotes, with all quoted costs;
   - holding period W;
   - labelled hypothetical, with no orders.

## Not included
- No live orders, signatures, transfers, paid data, Helius or Pyth.
- No claim of income or edge from any part of this proposal.
