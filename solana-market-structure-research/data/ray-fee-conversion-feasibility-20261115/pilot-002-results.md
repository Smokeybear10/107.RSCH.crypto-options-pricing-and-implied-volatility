# RAY collection-link pilot 002 — results (measurement only; no forecast, PnL or alpha)

One run on 2026-11-15, 08:11:19.9Z–08:24:14.9Z (775 s), under `ray-collection-link-pilot-002.md`, frozen 08:08:54Z before any call.
- **Code integrity:** the in-page sha256 of the worker (`34e16f44…`) and launcher (`4408df42…`) matched the frozen values before the start.
- **Requests:** 40 reads, all HTTP 200: 1 Raydium API, 35 PublicNode RPC, 4 Jupiter. 1,952,236 bytes. No stop, no retry, no restart.
- **Spacing:** the minimum start-to-start gap was 1,012 ms. The 4 Jupiter quotes were ≥ 3,011 ms apart, sent at 245.8–254.9 s past the 5-minute mark, so outside the LST recorder's Jupiter bursts.
- **LST:** the 24h LST recorder (`rec24-20261115T0518Z`) was the only live instance and was not touched.
- **Files:**
  - Raw: `raw/ray-pilot-002-raw.json.gz`, sha256 0d89f40c130cccf6a81b10374b169ab03000645d341177083d50f93300f09456. It matches the page header, the cloud workspace and the Mac.
  - Gates: `pilot-002-summary.json`. Per transaction: `pilot-002-flows.json`. Descriptive pairing, written after the gates: `pilot-002-inspection.json`.

## Labels (frozen decoder)
- **Collection link: ESTABLISHED.**
- **Target measurement: MEASURED**, within the pilot's scope: the five canonical token accounts and four watched wallets, over one ~12-minute window.

| Gate | Result |
|---|---|
| R1 identity | Pass. 20 of 20 fee24h-panel pools (18 CLMM, 2 CPMM) pass the layout checks. All 11 AmmConfigs store the documented protocol and fund owners. The decoder re-derived the five canonical accounts, and all exist. |
| R2 coverage | Pass. All 9 lists reached back before window_lo in one page. Window: slots 469657815–469661166. |
| R3 availability | Pass. 18 of 18 successful in-window signatures were fetched, 0 null. 199 failed in-window signatures are kept, all from the CPMM collector. |
| R4 reconciliation | Pass. All 9 transactions that move channel RAY reconcile for RAY and USDC per account. 0 unclassified. |
| R5 window | Pass, exact to the raw unit. CLMM collector RAY +55,695,636. CPMM collector RAY +1,466,514. Holding RAY 0. Both collectors' USDC 0 → 0. |
| Panel cross-check | The only protocol-counter decrease in the panel (`BTccxx…`) matches an observed collect. 6 fund/creator decreases are unobserved; their signers are not watched. |

## Findings, kept separate
1. **Collections.**
   - 9 `CollectProtocolFee` transactions: 4 CLMM and 5 CPMM, from 9 pools, 2 of them in the panel. All were signed by the documented collectors and sent to their accounts.
   - 14 legs. 11 pass identity and reconciliation: the instruction moves vault i to recipient i, and the recipient's balance change equals the amount.
   - The 3 that fail are Token-2022 mints: the recipient received 1.0%, 3.0% and 1.0% less than the instruction amount (a withheld transfer fee). By the frozen rule they do not count as linked.
   - No fund-fee, creator-fee or AMM v4 legs appeared in the watched lists.
2. **Conversion to RAY.**
   - 9 swap acquisitions through the Raydium Router, 57.162150 RAY in total. That exactly equals the collectors' RAY balance changes (R5).
   - Descriptively, each followed a collect of the same mint into the same collector 2–5 s earlier (median 3 s, integer blockTime). 6 of the 9 paid exactly the collected amount.
   - USDC-paid: 3 swaps, 70.305834 USDC for 51.562423 RAY (1.3635 USDC/RAY).
   - Paid in other mints: 6 swaps, 5.599727 RAY. Those mints are unpriced (UNKNOWN), and some are near-worthless: 4.6 billion raw units of one Token-2022 mint bought 0.0028 RAY.
   - Kept separate and not counted as purchases:
     - none occurred in the window: no transfer to the buyback holding, no treasury sweep, no other RAY transfer;
     - 5 collected legs (4 mints) were not converted within the window.
3. **Economic scale** (descriptive; quotes taken at 08:24Z):

   | USDC in | RAY out | USDC/RAY | Price impact | Hops | Sell-back round trip |
   |---|---|---|---|---|---|
   | 1,000 | 730.95 | 1.3681 | ~0 | 2 | −0.156% |
   | 10,000 | 7,297.60 | 1.3703 | 0.15% | 4 | −0.427% |

   - Over the 720 s window the measured USDC-paid conversion was 70.31 USDC: about 0.07 × the $1k quote size, or about $351/hour.
   - All RAY the collectors acquired in the window (57.2 RAY) is worth about $78 at the quoted price.
   - Sequential quotes are not fills, and one route snapshot is not an impact bound. 12 minutes cannot give a 30–180-minute P90 flow, a forecast or income.

## Limits
- One window, one panel page, and a panel rule revised after pilot 001.
- **Activity rate.** Pilot 001's impression of about 8 collector transactions per minute did not hold: the CLMM collector had 8 successful transactions in 12.5 minutes.
- **Scope.** Non-canonical token accounts were not snapshotted; none moved in the fetched transactions.
- **Upper-edge coverage.** Only the CPMM wallet list had a signature at or after window_hi.
  - For the other lists, "no later activity" cannot be told apart from RPC lag.
  - R5's exact match rules out missed RAY or USDC changes of the canonical accounts, but a wallet-only collect at the very edge could still be missed.
- **Not measured:**
  - fund-fee owners are not watched, so their collections are not measured;
  - other-mint inventories are not priced.
- blockTime is not our receipt latency.
- Pilot 001, addendum A, and every earlier negative RAY result stand.

`proposal-ray-conversion-flow-test-002.md` is a fully specified prospective test. It is a proposal only: not started, no recording running.
