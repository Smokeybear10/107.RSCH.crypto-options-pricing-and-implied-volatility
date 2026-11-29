# RAY data-feasibility pilot 001 — results (data only; no prices, PnL or alpha)

Run 2026-11-15, about 07:09:00–07:11:45Z, under `ray-feasibility-pilot-001.md` (frozen 07:07:57Z, before any discovery).
- 14 requests, all HTTP 200; 356,631 bytes received; 165 s from first to last request; no 429, no error, no stop.
- The LST recorder was alive and untouched throughout. No other RAY capture existed.
- Raw responses: `raw/ray-pilot-001-raw.json.gz` (sha256 8062b5f0…). Gates: `pilot-001-summary.json`. Descriptive detail: `pilot-001-inspection.json`.

## Verdict against the frozen gates
**FEASIBLE at pilot scale.** It is provider-conditional and pilot-scale only, and the limits listed below are material.

| Gate | Result |
|---|---|
| G1 access | Pass. `/main/version` returned HTTP 200, `success: true`, readable from the built-in browser. |
| G2 discovery | Pass. `/pools/info/list-v2` returned 100 items with `nextPageId` (cursor pagination). The frozen rule selected 20 pools (16 CLMM, 4 CPMM), and the browser's selection matches the rule recomputed offline. |
| G3 layout | Pass. All 20 pools match their program owner, the pinned size (1,544 / 637 bytes), the shared PoolState discriminator `f7ede3f5d7c3de46`, and the API's mints and decimals in the same order. |
| G4 coherence | Pass. 3 snapshots: slot spread within each ≤ 1, strictly increasing across them. |
| G5 fee-stock units | Pass. Every counter decodes as an unsigned 64-bit integer, reported per mint; 76 of 88 counters are non-zero. Across snapshots, 4 counter pairs rose, 0 fell and 172 were unchanged. |
| G6 collection authority | Pass. All 6 AmmConfig accounts (4 CLMM, 2 CPMM) store the documented protocol and fund owners. Their rates are protocol 120000 and fund 40000 (×1e-6 of the trade fee), matching the documented 12%/4% split. |
| G7 target evidence | Pass. The newest successful transaction of the CLMM collection wallet `projjos…` was a routed swap in which the wallet paid 11,082,184 raw USDC and received 8,029,459 raw RAY. The buyback holding `DdHDoz…`'s newest transaction received 102 raw RAY. |

## Correction
Protocol 005 §1 said nothing approved enumerates Raydium pools. That is wrong for discovery: the documented API v3 `/pools/info/list-v2` worked anonymously and is paginated. Discovery is separate from the 10-account limit on state reads. The earlier statement that no free route has historical pool-fee state still stands.

## The four concepts, kept separate
1. **Discovery works, but ranking by API liquidity gives an unrepresentative panel.**
   - 19 of the 20 selected pools had no byte change at all between snapshot 1 and snapshot 3 (about 2.5 minutes).
   - Only USD1/USDC traded: its price, fee growth and protocol/fund counters moved together.
   - The API-reported TVL leaders include pools with tens of $M in TVL and near-zero 24h volume, and a cluster of pools with near-identical figures (about $32M TVL, $0.28M volume).
   - API TVL is a lookup hint, not a fee-flow ranking. The panel is a panel, not all pools, and not a historical point-in-time universe.
2. **Uncollected fee stock is readable and well defined.** The counters accumulate and are not swept every few seconds. In several pools protocol:fund is about 3:1, consistent with 12%:4%. In 2.5 minutes they moved only in the one active pool.
3. **Actual collections were not observed.** There were no counter decreases, and neither fetched transaction contains a `CollectProtocolFee` or `CollectFundFee` instruction. The link from stock to collection is still unmeasured. A counter change is accrual minus collections, so collections need instruction-level transaction evidence.
4. **Conversion to RAY was observed directly.**
   - The CLMM collection wallet itself swapped USDC into RAY.
   - The CLMM wallet's last 10 transactions span 75 s, so it is active minute by minute.
   - The buyback holding's last 10 transactions span about 10 h.
   - The CPMM collection wallet's last 10 transactions in 33 s all failed, so there is no successful CPMM evidence yet.
   - Conversion may run through USDC and the treasuries and may be partial. RAY demand cannot be forecast from fee stock without the collection link.

## Limits
- One API page and 20 pools selected by API TVL. API values are cached for 5–60 s and come with no warranty.
- 2.5 minutes of state. Only 2 transactions were inspected, and none from CPMM.
- No price, depth, PnL or edge was computed. All earlier negative RAY results stand (research-sources `ray_protocol_buyback`).
