# Morpho Midnight probe 001 — results (data feasibility only; no backtest, forecast, PnL or candidate)

One run on 2026-11-15 from 09:18:49.0Z to 09:19:06.3Z (17.3 s), under `probe-001.md` (frozen 09:17:14Z, before any market or position read).
- **Code integrity:** the in-page sha256 of the worker (`289e4a7e…`) and the launcher (`f823bd07…`) matched the frozen values before the start.
- **Reads:** 18, all HTTP 200: 8 Morpho API and 10 Base RPC. 68,462 bytes. No stop, retry or fallback.
- **Spacing:** the minimum gap between request starts was 1,010 ms.
- **LST:** the LST recorder was the only live instance and was not touched.
- **Files:** raw `raw/probe-001-raw.json.gz` (sha256 eb1466dbfae01ab7ca43ead617d9940159f6a67ae0a69a3368629cd59e89b6de), labels in `probe-001-summary.json`.

## Labels (frozen decoder)

| Label | Result |
|---|---|
| SCHEMA | **PASS** |
| PRESENCE | **CURRENT EVENTS PRESENT: 1** matured position with debt ≥ 1 unit, in 1 of 4 sample markets. It is dust; see below. |
| COMPLETENESS | **COMPLETE for the frozen sample.** No positions page was truncated. The discovery cursor is non-null, so older matured markets exist beyond this single page and are outside the sample. |
| ACCESS | **Morpho API:** anonymous and accessible from the browser (CORS works). **Base public RPC:** accessible. **Liquidator gate:** zero in all 10 page items, so the contract is ungated. **U.S. trading eligibility:** UNVERIFIED. |

## Evidence
1. **Chain and deployment.**
   - `eth_chainId` = 0x2105 (8453).
   - Midnight `0xAdedD8ab…A18A` has 24,557 bytes of code at block 57,719,814 (code keccak `0x94dfc372…`). That code is not compared with the source.
   - For the focus market `0x2e7a025c…5435`, the on-chain code decodes as `abi.encode(Market)` and re-encodes canonically. The id recomputed by keccak equals the API id. The embedded midnight address is the SDK's Base address, and the embedded chain id is 8453.
2. **Parameters, on-chain equal to API:**
   - loan USDC, collateral WETH only;
   - LLTV 0.915, cursor 0.3, so `maxLif` = 1.026167;
   - oracle `0xfea2d58c…`;
   - maturity 2026-10-30T15:00:00Z;
   - rcf_threshold 5,000,000,000;
   - enter and liquidator gates zero.
3. **Decimals:** USDC 6 and WETH 18 on-chain.
4. **Indexing and timing.**
   - The API `last_indexed_block` was 57,719,792, which is 22 blocks behind the chain head.
   - The head block timestamp was 09:18:58Z, and our local receipt came 0.18 s later.
   - Oracle price: 1,838.34 USDC per WETH.
   - `eth_gasPrice`: 6,002,715 wei.
5. **Sample.**
   - The one discovery page held 10 matured, ungated markets with a USDC loan and WETH among the collaterals. Maturities run 2026-09-29 to 2026-10-30. The frozen rule kept 4: exactly one collateral, WETH.
   - The 4 kept markets are unlisted and tiny: `total_units` 0, 0.40, 3.50 and 1.00 USDC-units. `total_units` counts units, not debt.
   - All 3 listed (app) markets on the page are WETH + USDC dual-collateral, so the rule excluded them. Their positions were not censused.
6. **Debt and collateral, census at 09:18:52Z, without `active_only`.**
   - Three kept markets have no matured debt.
   - One position remains: debt 43 raw units (0.000043 USDC), collateral 0.000143924 WETH (about $0.26), unpaid 15.8 days after maturity.
   - On-chain `debt()` = 43 and `collateral()` = 143,923,802,887,169 at block 57,719,814, both exactly equal to the API.
7. **Liquidation events, focus market.**
   - 0 `full_liquidation`.
   - 1 `partial_liquidation`, at 2026-10-30T15:33:37Z, which is 33 min 37 s after maturity:
     - `post_maturity_mode: true`, `repaid_units` 1,001,899, `seized_assets` 456,076,197,112,831 (0.000456 WETH), `bad_debt` 0;
     - caller, payer and receiver are the same address;
     - it left exactly the 43-unit dust.
   - The payload carries timestamp, tx hash, borrower, amounts and the post-maturity flag. It is undocumented, and completeness against on-chain `Liquidate` logs (topic0 `0xb137b989…`) was not checked.
8. **Partial repayment.**
   - The source at HEAD and this observed event both show partial post-maturity liquidation. The concept page's "no partial liquidation" is wrong or ambiguous on this point.
   - There is no minimum amount beyond "> 0".
   - Collateral reaches the receiver before payment is pulled, so a callback can fund repayment from the seized collateral. That path was not tested.
9. **Capital, hypothetical $1k and $10k total.**
   - The gas reserve is assumed: 10 × 1M gas at the observed gas price, about $0.11.
   - The only current position allows repaying 0.000043 USDC, for a theoretical gross bonus of about $0.000001 at `maxLif`. That is economically nil and below any gas cost.

## What this does and does not show
- **Shown:**
  - the schema and access needed to measure post-maturity liquidations on Base exist and verify on-chain;
  - an ungated contract path exists;
  - one real post-maturity partial liquidation was cleared 33.6 minutes after maturity.
- **Not shown:**
  - Census presence here is dust, not an opportunity.
  - One event shows nothing about auction survival, typical clearing time or competition.
  - +1/+5/+15-minute survival needs complete timestamped events and state.
  - No executable profit: collateral exit cost, real gas, latency, failed attempts, competitors and U.S. eligibility are unresolved.
  - The sample excludes the listed dual-collateral markets and markets older than the first page.
  - "NO CURRENT EVENTS" would not have meant unprofitability either.
- **Scope:** the same economic family as the earlier Kamino maturity concept, on a different venue with different rules. It is not an industry novelty.

`probe-001-falsification-test-proposal.md` gives one finite falsification test. It is a proposal only: not started, and no recorder is running.
