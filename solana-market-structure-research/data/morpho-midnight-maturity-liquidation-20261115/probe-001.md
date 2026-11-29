# Morpho Midnight post-maturity liquidation — presence/schema probe 001 (frozen before any market or position read)

## Status and scope
- **What this is.** One bounded, read-only data-feasibility probe. It is not a backtest, a return forecast or a positive candidate, and it starts no collector.
- **Relation to earlier work.** It is related to the earlier Kamino scheduled-maturity concept (research-sources `kamino_maturity_liquidation_screen`). It is the same economic family on a different venue with a different rule set. It is not industry novelty and not a new economic family.
- **Payer.** The proposed economic payer is an overdue borrower's collateral, through the post-maturity liquidation incentive. Competition may remove all surplus.
- **No duplicates.** Checked first: no Morpho or Midnight entry in research-sources, no Morpho or Midnight study folder on the Mac, and no page state. The only related file is the external review loop's status note for this request.
- **Unchanged.** LST 005/005b/005c and every RAY file are not touched. No LST outcome is computed.

## Official sources (read 2026-11-15 ~09:00Z; current versions)
- **Learn and blog pages:**
  - `docs.morpho.org/learn/concepts/midnight/liquidations/`: health-based and post-maturity paths. Post-maturity means debt outstanding strictly after maturity; LIF starts at 1.0 and ramps to `maxLif` over 60 minutes; `maxLif = 1/(1 − cursor·(1 − LLTV))`, with the enabled cursor 0.3.
  - `…/midnight/gates/`: liquidator gates are set at market creation and cannot be changed.
  - Blog `morpho.org/blog/now-live-morpho-midnight/`: live 21 Jul 2026, Base only at launch, with cbBTC/USDC at launch.
- **Developer and API pages:**
  - `docs.morpho.org/developers/midnight/tutorials/get-data/` and `…/display-positions/`: public REST `https://api.morpho.org/v0/midnight/...` with no key in the examples. Positions take `active_only`, which must be omitted to keep matured positions. Cursor pagination.
  - `docs.morpho.org/api/`: public limit 750 requests/minute per IP; 429 with Retry-After.
  - API reference pages:
    - `list-markets`: filters `chain_ids`, `loan_assets`, `collateral_assets`, `liquidator_gates`, `maturity_lte`; `sort_by=maturity`; `limit` 1–1000.
    - `list-market-positions`: `types`, `debt_gte`, `sort_by=debt`; `limit` 1–100; `active_only` excludes matured markets.
    - `get-market-state`: `last_indexed_block`; `total_units` is not defined as debt.
    - `list-market-transactions`: event types include `partial_liquidation` and `full_liquidation`; their payload is undocumented.
- **Other official references:**
  - `docs.base.org` connecting-to-base: public RPC `https://mainnet.base.org`, chain 8453, "free, rate limited, and best effort".
  - `morpho.org/terms-of-use`, version of 11 Sep 2026. Restricted Territories are comprehensive-sanction territories only; U.S. persons are not named. The terms prohibit "substantial" database extraction. This probe makes ≤ 14 API reads.
- **Source code** (`sources/`, sha256 in `sources-SHA256SUMS.txt`):
  - `morpho-org/midnight` @ `1abf68fcd9e9cb6ae6131f32f1bc7b8850dbbdca`:
    - `liquidate(market, collateralIndex, seizedAssets, repaidUnits, borrower, postMaturityMode, receiver, callback, data)`;
    - the gate check is `liquidatorGate == 0 || canLiquidate(msg.sender)`; post-maturity requires `block.timestamp > maturity`;
    - `lif = min(maxLif, 1 + (maxLif − 1)·(t − maturity)/3600)`, linear per second;
    - in post-maturity mode the code applies no RCF and accepts any `repaidUnits`/`seizedAssets` > 0 up to the debt and collateral. The concept page says "no partial liquidation", and that discrepancy is recorded;
    - collateral is sent to the receiver before the optional callback and before the loan token is pulled;
    - the market id is a CREATE2 hash of `abi.encode(market)` under the Midnight address, and the market struct is stored as code at the id's last 20 bytes.
  - `morpho-org/sdks` @ `56f1ed62827a7aab39d979c0143d1fbf970c37ca` `addresses.ts`: Base (8453) `midnight = 0xAdedD8ab6dE832766Fedf0FaC4992E5C4D3EA18A`, `usdc = 0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913`, `wNative (WETH) = 0x4200000000000000000000000000000000000006`.
  - **Offline check:** the docs' example market id `0xcc9418ea…6738` re-derives exactly from its parameters with that Base Midnight address. The tutorial's `0x2F7a3AA7…` does not reproduce it and is treated as stale.
  - The deployed bytecode is not proven to equal source HEAD.

## Frozen sample (deterministic)
- **T_SAMPLE** = 1794733920 (2026-11-15T09:12:00Z).
- **Discovery:** exactly one page:
  `GET https://api.morpho.org/v0/midnight/markets?chain_ids=8453&loan_assets=0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913&collateral_assets=0x4200000000000000000000000000000000000006&liquidator_gates=0x0000000000000000000000000000000000000000&maturity_lte=1794733919&sort_by=maturity&sort_direction=desc&limit=10`
- **Selection.** Received order is kept. An item is retained if all of the following hold:
  - `chain_id` = 8453;
  - `loan_token` = USDC;
  - exactly one collateral, and it is WETH;
  - `liquidator_gate` = the zero address;
  - `maturity` < T_SAMPLE.

  At most 10 items. A non-null discovery cursor means more matured markets exist beyond the sample. That is recorded, and no second page is read.
- **Positions**, one page per selected market, in selection order, with `active_only` never passed:
  `GET …/markets/{id}/positions?types=borrow&debt_gte=1&sort_by=debt&sort_direction=desc&limit=100`
  A non-null cursor means that market's census is truncated, which makes the probe INCOMPLETE.
- **Focus position.** The largest `debt` among all retained positions. Ties go to the earlier market, then the lower user address.
- **Focus market.** The focus position's market, or else the first selected market.
- **Further API reads, focus market only:** `GET …/markets/{focus}/state`, then `…/transactions?event_types=full_liquidation&limit=100` and `…/transactions?event_types=partial_liquidation&limit=100`.
- **RPC** at `https://mainnet.base.org`. All calls after `eth_getBlockByNumber` are pinned to that block number B:
  - `eth_chainId`;
  - `eth_getBlockByNumber("latest", false)`;
  - `eth_getCode(Midnight)`;
  - `eth_getCode(last 20 bytes of the focus id)`;
  - `decimals()` on USDC and on WETH;
  - `price()` on the focus market's WETH oracle;
  - `eth_gasPrice`;
  - if a focus position exists, `debt(id, user)` (0x93af51c2) and `collateral(id, user, 0)` (0xecdcc72d).

## Bounds (enforced in code; one run; a dedicated Web Worker in the existing seed tab)
- **Caps:** ≤ 25 reads in total, ≤ 2,097,152 bytes received, ≤ 300 s from the first request. At most 24 reads are planned.
- **Spacing:** ≥ 1,010 ms between request starts, one request at a time, with a 20 s timeout.
- **Stop:** immediately on any non-200, fetch or CORS error, unparseable body, JSON-RPC error or cap. No retries, no fallback endpoint, no extra pages.
- **Preflight:**
  - no probe-001 state in the page;
  - exactly one live LST instance, which is left untouched;
  - RAY pilot 002 state is finished;
  - ≥ 5 GB free on the Mac.
- **Integrity:** the in-page sha256 of the worker and launcher texts must equal `probe-001.frozen`.
- **Access:** anonymous documented no-cost endpoints only. No keys, no registration, no wallet, no signing, no simulation transaction.

## Evidence fields and labels (offline decoder `decode_probe_001.py`, using `keccak_abi.py`)
**Fields:**
- **Chain and deployment:**
  - `eth_chainId` = 0x2105;
  - Midnight code is present at B;
  - the focus market's code decodes as `abi.encode(Market)` and re-encodes canonically;
  - the decoded `midnight` equals the SDK Base address;
  - the decoded `chainId` = 8453;
  - the id recomputed by keccak equals the API `market_id`.
- **Parameters:** API values match on-chain values for loan token, collateral token, LLTV, cursor, oracle, maturity, rcf_threshold and both gates. `maxLif` is computed from these.
- **Decimals:** USDC = 6 and WETH = 18 on-chain.
- **Indexing and timing:**
  - `last_indexed_block` against B, the lag in blocks;
  - B's timestamp against the local receipt time;
  - every response's send and receive times.
- **Debt and collateral:**
  - the API `debt` (loan-token units owed) and `collaterals` for every retained position;
  - for the focus position, the on-chain `debt` and `collateral` at B against the API;
  - `total_units` is reported as units, never as debt.
- **Constraints** for hypothetical total capital K ∈ {$1,000, $10,000}, including a gas reserve:
  - the reserve is an assumption, not a measurement: 10 attempts × 1,000,000 gas × `eth_gasPrice` × the WETH oracle price;
  - the largest repayable amount is min(debt, K − reserve), with partial repayment allowed per source;
  - seized collateral = repaid × lif / price;
  - the gross theoretical bonus is repaid × (lif − 1), capped by collateral;
  - lif at the local receipt time follows the ramp.
  - All of this is theoretical and not executable profit. Collateral exit, gas, latency, failed attempts and competition remain unresolved.

**Labels:**
- **SCHEMA:** PASS, or DATA GATE (list of missing or mismatched fields).
- **PRESENCE:** CURRENT EVENTS PRESENT (n matured positions with debt ≥ 1 at census), or NO CURRENT EVENTS. Neither is global profitability or unprofitability.
- **COMPLETENESS:** COMPLETE for the frozen sample, or INCOMPLETE (stop or truncation reason).
- **ACCESS:**
  - the API is anonymous and accessible, or an ACCESS GATE;
  - the RPC is accessible, or an ACCESS GATE;
  - the liquidator gate is zero in the sample, which means ungated at contract level;
  - U.S. trading eligibility is UNVERIFIED, with no legal conclusion and no access expansion.

**Not inferred:**
- No auction survival or speed of clearance from a census.
- Any +1/+5/+15-minute claim needs complete timestamped events and state.

A finite falsification test is proposed only if SCHEMA and PRESENCE pass. Nothing longer is started.
