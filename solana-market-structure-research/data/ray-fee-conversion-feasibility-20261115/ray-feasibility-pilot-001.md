# RAY fee-to-conversion data-feasibility pilot 001 (frozen before any discovery or state observation)

**Scope.** Data feasibility only: can each input and the target be measured from no-cost public sources? No price, PnL, edge or alpha is computed. This is not the rejected 2–10-second wallet-funding trade; that result and every earlier negative RAY result (research-sources `ray_protocol_buyback`) stand unchanged.

## Correction under test
Lead-ranking-003 and protocol 005 §1 said "nothing else approved enumerates pools". Official sources document pool discovery that is separate from the RPC's 10-account limit:
- Raydium API v3 `/pools/info/list-v2` (cursor pagination, `size` up to 1000);
- `getProgramAccounts` on the program IDs (the docs' integration guide).

This pilot checks whether one documented discovery request actually works from the approved route. If it does, the earlier claim is corrected.

## Pinned sources (copies in `sources/`, hashes in `sources-SHA256SUMS.txt`)
- raydium-docs-v1 @ `7023f95844fb79abd1c36f1650278d024de5e175`:
  - `api-reference/api-v3/overview.mdx`
  - `sdk-api/rest-api.mdx`
  - `resources/license.mdx`
  - `ray/treasury.mdx`
  - `ray/ray-buybacks.mdx`
  - `reference/program-addresses.mdx`
- raydium-sdk-V2 @ `32a184eb0aea15ddbb485e24a1a73d3723fd94d6`:
  - `src/api/api.ts`
  - `src/api/url.ts`
  - `src/raydium/cpmm/layout.ts`
  - `src/raydium/clmm/layout.ts`
  - `src/raydium/clmm/libraries/constants.ts`
  - `src/common/programId.ts`

Layout sizes computed from these sources:
- CLMM pool 1,544 bytes, with REWARD_NUM = 3 and an 80-byte dynamic-fee block;
- CPMM pool 637 bytes;
- CLMM AmmConfig 117 bytes;
- CPMM AmmConfig 236 bytes.

## Access guidance (official docs; verified before any request)
- API v3 hosts sit behind Cloudflare with progressive per-IP rate limiting. Bursts get HTTP 429 with Retry-After.
- The APIs are "operated as a public good" under implicit terms: "reasonable rate limits, no abuse, and no claims of warranty".
- Responses are edge-cached for 5–60 s ("1–5 minutes stale"). They are "a lookup hint, not a settlement source".
- This pilot makes 2 API requests. Anonymous, no key.

## Four concepts kept separate
1. **Pool discovery.** One API page, which is an API lookup hint. The panel built from it is not all pools and not a historical point-in-time universe.
2. **Uncollected fee stock.** On-chain pool counters, in raw token units per mint, never summed across mints and never priced:
   - CLMM: `protocolFeesTokenA/B`, `fundFeesTokenA/B`;
   - CPMM: `protocolFeesMintA/B`, `fundFeesMintA/B`, `creatorFeesMintA/B`.

   API aggregate fee fields (for example 24h fee totals) are flows, not stock, and are not used as stock.
3. **Actual collections.** `CollectProtocolFee` / `CollectFundFee` transactions, signed by the config's stored owner or the program admin. The change in a counter between snapshots is accrual minus collections; a decrease implies a collection, but an increase does not exclude one. Collections need transaction evidence.
4. **Later conversion to RAY.** Routing out of the documented collection wallets:
   - CLMM `projjosVCPQH49d5em7VYS7fJZzaqKixqKtus7yk416`, CPMM `ProCXqRcXJjoUd1RNoo28bSizAA6EEqt9wURZYPDc5u`;
   - to RAY at the buyback holding `DdHDoz94o2WJmD9myRobHCwtx1bESpHTd4SSPe6VEZaz`, or to the USDC treasuries.

   Conversion may be partial, batched or delayed. Forecasting RAY demand needs both source and transaction evidence.

## Steps and bounds (one run; built-in browser tab main thread; four short foreground calls; no timer, worker or background job)
- **Bounds:**
  - ≤ 5 minutes from the first to the last request;
  - ≤ 20 requests in total;
  - ≤ 10 MB received;
  - batches of ≤ 10 accounts;
  - the Mac must have ≥ 5 GB free (checked first).
  - On any HTTP 429, any HTTP or RPC error, or any cap, stop with no retry.
  - Only public, no-key REST (api-v3.raydium.io) and RPC (PublicNode). No Helius or Pyth.
- **S0 Preflight.**
  - The LST recorder `rec24-20261115T0518Z` is alive and is not touched.
  - No other RAY capture exists, in the page or in staging.
  - The Mac has ≥ 5 GB free.
- **S1 Access:** `GET https://api-v3.raydium.io/main/version`.
- **S2 Discovery:** `GET https://api-v3.raydium.io/pools/info/list-v2?size=100&hasReward=false&sortField=liquidity&sortType=desc`. This is exactly the SDK's default `getPoolList` call.
- **S3 Panel selection (frozen rule).**
  - Walk the received list in its received order (API liquidity, descending).
  - Keep items whose `programId` is CLMM `CAMMCzo5YL8w4VFF8KVHrK22GGUsp5VTaW7grrKgrWqK` or CPMM `CPMMoo8L3F4NbTegBCKVNunggL7H1ZpdTHKxQB5qKP1C`.
  - Take the first 20; if the page holds fewer, take them all.
  - No other filtering.
- **S4 State snapshots.**
  - Up to 3 snapshots, at least 60 s apart.
  - Each snapshot is `getMultipleAccounts` (base64, confirmed) on the panel in batches of ≤ 10.
  - After snapshot 1, the distinct AmmConfig accounts named in the pool states are read in ≤ 2 calls.
- **S5 Transaction evidence.**
  - `getSignaturesForAddress` (limit 10, confirmed) for the CLMM wallet, the CPMM wallet and the buyback holding.
  - Then `getTransaction` (jsonParsed, `maxSupportedTransactionVersion: 0`) for the newest successful signature of each.
- Every response is saved raw, with local send and receive times. The browser code (`ray_pilot_001.js`) and the decoder (`decode_ray_pilot_001.py`) are frozen with this file.

## Gates (frozen; each failure is an exact DATA GATE, and the pilot stops at the first one)
- **G1 Access.** S1 returns HTTP 200 with a readable JSON body (CORS allows it).
- **G2 Discovery.**
  - S2 returns HTTP 200 with `success: true` and a parseable list.
  - The list contains at least 1 CLMM or CPMM item with `id`, `programId`, and `mintA`/`mintB` address and decimals.
  - The browser's selection equals this rule recomputed offline.
- **G3 Layout.** A pool passes only if all of these hold:
  - the account exists and its owner equals its `programId`;
  - the data length equals the pinned size;
  - the first 8 bytes (discriminator) are identical within each type;
  - the decoded mints equal the API mints in the same order;
  - the decoded decimals equal the API decimals.

  Pools that fail are listed with the reason. Fewer than 15 passing pools (or fewer than 75% of a smaller panel) is DATA GATE (layout).
- **G4 Coherence.** Within a snapshot, batch context slots differ by ≤ 150 and receipts by ≤ 10 s. Across snapshots, slots strictly increase. Fewer than 2 coherent snapshots is DATA GATE (coherence).
- **G5 Fee-stock units.** Every counter decodes as an unsigned 64-bit integer and is reported per mint with its decimals. The number of counter increases, decreases and unchanged values between snapshots is reported. Fewer than 1 counter changing in 3 snapshots is reported as "stock not observed moving in about 2 minutes"; that is a limitation, not a gate.
- **G6 Collection authority.** Decoded config owners (CLMM `owner`, CPMM `protocolOwner`; fund owners too) are compared with the documented wallets. Any mismatch is listed. It means a different collection authority for that config, not a failure.
- **G7 Target evidence.**
  - Each fetched transaction is classified from its log messages and token-balance changes as one of: collect-protocol or collect-fund (an instruction log line); swap into RAY (`4k3Dyjzvzp8eMZWUXbBCjEvwSkkk59S5iCNLY3QrkX6R`); RAY moved to `DdHDoz…`; USDC route; or unclassified.
  - If no fetched transaction shows a collection or a RAY conversion, it is DATA GATE (target). The forecasting test cannot be proposed as measurable until a larger, separately frozen transaction study shows it.

## If every gate passes
- Save the checksummed raw responses.
- Write a proposed prospective 30–180-minute conversion-flow test, without starting it:
  - **Target:** RAY bought, or value routed out of the collection wallets, in the next window.
  - **Predictors:** the panel's uncollected fee stock.
  - **Baseline:** recent conversions.
  - **Relevance:** RAY depth and cost.
- Nothing is started. No prices, PnL or alpha.
