# Morpho Midnight probe 002: results (DEVELOPMENT sample; data feasibility only; no backtest, forecast, liquidation simulation, PnL or candidate)

## Run
- **Window:** 2026-11-15, 17:01:25.9Z to 17:01:59.4Z (33.5 s), under `probe-002.md`. That protocol was frozen at 16:59:12Z, before any market, position, quote, receipt or GasPriceOracle read of probe 002.
- **Integrity:** the in-page sha256 of the worker (`9a6df357…`) and the launcher (`78920e6a…`) matched `probe-002.frozen` before the start.
- **Reads:** 34 in total (12 Morpho API, 22 Base RPC), all HTTP 200, 52,039 bytes received.
- **Spacing:** the minimum gap between request starts was 1,010 ms.
- **Limits:** no stop, retry, fallback or budget skip.
- **LST:** the recorder `rec24-20261115T0518Z` was the only live instance and was not touched.
- **Files:**
  - raw: `raw/probe-002-raw.json.gz`, sha256 `cce35fb8044ee2314a696868e9dc86194fc693a32ed81f3e2eba443d31f75b66`;
  - labels: `probe-002-summary.json`, sha256 `e9d3217e…`.
  - Re-running the frozen decoder on the Mac from the raw file reproduces the summary byte for byte.

## Labels (frozen decoder)

| Label | Result |
|---|---|
| SAMPLE | DEVELOPMENT: 3 listed matured markets + 6 upcoming markets, selected from 10 page items. Never untouched confirmation. |
| CENSUS | COMPLETE. All 9 markets fit in one page each, with no truncation. |
| MATURED_LISTED_PRESENCE | **NO SIZABLE CURRENT EVENTS.** L1 holds 2 positions of 1 raw unit each (0.000001 USDC). L2 and L3 hold none. |
| UPCOMING_30D | **BELOW SIZE GATE: NO SIZABLE CURRENT EVENTS / INCOMPLETE for this sample.** 2 sizable positions, 2 borrowers, 1 maturity within 30 days, against a gate of 20/20/3. |
| COVERAGE_30D | The page covers the window. Its last maturity, Dec 25, is past the window end of 2026-12-15T17:00Z. The cursor is non-null. |
| SPOT_CHECKS | 2 positions at block B = 57,858,617 (17:01:39Z). Both match the API exactly. |
| MARKET_CODE | PASS. The id re-derives from on-chain code, and its parameters equal the API's. |
| QUOTE_SOURCE | VERIFIED (INDICATIVE): official addresses, the pool tier exists (CREATE2 recomputed), eth_call at B. A quote is not a fill. |
| RECEIPT | The on-chain `Liquidate` log matches the API payload in all 12 fields, and the block timestamp equals `created_at`. |
| EXECUTABLE_ECONOMICS | **UNKNOWN** |
| ACCESS | API anonymous; RPC accessible; liquidator gate zero; U.S. eligibility UNVERIFIED. |

## Presence and coverage (stored face debt; `total_units` and permitted collateral lists not used)
- **Discovery page.** It holds 10 ungated USDC-loan markets with WETH collateral, maturing from Nov 19 to Dec 25.
  - The frozen rule kept 6 and dropped 4. The 4 dropped markets pair WETH with an unidentified second collateral token, `0xe690a58E…4dF1` (LLTV 0.98). They mature Nov 19, Nov 27, Dec 17 and Dec 25.
  - Two of the dropped markets have the largest `total_units` on the page: about 6.9k and 7.7k USDC-units. Their positions were not read.
- **Next maturities.**
  - On the full page, the next four distinct dates are 2026-11-19T00:00Z, 11-27T15:00Z, 12-17T00:00Z and 12-25T15:00Z.
  - In the selected sample there are only two: **2026-11-27T15:00Z** (3 markets) and **2026-12-25T15:00Z** (3 markets). The latter is outside the 30-day window.
- **Positions with debt ≥ 100 USDC, Nov 27:** both are in the listed WETH+USDC market `0xd0f00456…887f`.
  - 1,034.19 USDC, borrower `0xd37d…1ADf`, 1.2 WETH at collateral index 0;
  - 507.93 USDC, borrower `0xA447…EeaA`, 0.4351 WETH at index 0.
  - Neither holds any USDC at index 1.
  - Total: 1,542.12 USDC.
- **Smaller positions:**
  - 4 more in `0xd0f0…` (5.01, 0.51, 0.036 and 0.00006 USDC);
  - Dec 25: 4 positions, all ≤ 4.05 USDC.
- **On-chain spot checks at B**, against API indexed blocks 57,858,551 before and 57,858,604 after the census:
  - debt and per-index collateral are equal for both positions. The blocks differ, so this is equality at those reads only.
  - At the WETH oracle price of 1,814.01 USDC/WETH, the LTVs are 0.475 and 0.644 against an LLTV of 0.86. Neither is liquidatable before maturity, and neither has bad debt at current prices.
- **Not assumed:** either position may be repaid or netted (via `take`) before Nov 27. Nothing is scheduled.

## Quote source (QuoterV2 `0x3d4e44Eb…B76a`, factory `0x33128a8f…FDfD`, block B; one-way WETH→USDC eth_call; no transaction, signature or wallet)
- **Pools.** All four WETH/USDC tiers exist: 100, 500, 3000 and 10000. Each factory result equals the CREATE2 address recomputed offline with the pinned init-code hash. The 0.05% pool is `0xd0b53D92…F224`.
- **Quotes at the oracle price of 1,814.01 USDC/WETH:**

| Quantity | Tier | Quoted output | USDC/WETH | vs oracle | Ticks crossed | Quoter `gasEstimate` (swap only) |
|---|---|---|---|---|---|---|
| 1.2 WETH (top position's full collateral) | 0.05% | 2,179.59 USDC | 1,816.33 | +0.13% | 2 | 111,597 |
| same | 0.3% | 2,169.07 USDC | 1,807.56 | −0.36% | 1 | 72,924 |
| 0.5951 WETH (repaying all 1,034.19 USDC at maxLif 1.04384) | 0.05% | 1,080.95 USDC | — | — | 1 | — |
| 0.5754 WETH (repaying 1,000 USDC at maxLif) | 0.05% | 1,045.22 USDC | — | — | 1 | — |

- **Pool versus oracle.** The 0.05% pool quoted above the oracle at this block. The "exit haircut" therefore measured a pool-versus-oracle basis at one instant, not an exit cost.
- **Indicative net-USDC ledger** (exit proceeds − repaid, before **all** costs):
  - +46.76 USDC on 1,034.19 repaid;
  - +45.22 USDC on 1,000 repaid.
  - Both use maxLif, which applies only ≥ 60 min after maturity, and today's pool for a position that matures on Nov 27.
  - At +5 min, the frozen ramp gives lif − 1 = 0.37%, against 4.38% at maxLif.
  - Neither figure is profit or executable: no fill, no competition, gas and failed attempts not subtracted, survival unknown.

## Saved partial liquidation, now verified on-chain (`0x1734…0a0b`)
- **Transaction:**
  - status 1, block 53,292,535;
  - block time 2026-10-30T15:33:37Z, equal to the API's `created_at` and 2,017 s after maturity;
  - the EOA `0xd9ff…76c3` called contract `0x5ac9…95bd`, which was the caller, payer and receiver.
- **Logs.** There are 9: the Midnight `Liquidate` log, WETH and USDC Transfer/Approval logs, and a V2-style Swap and Sync on `0xab06…9fdb`. This is consistent with selling the seized WETH inside the same transaction.
- **Fees.** `gasUsed` 271,371 at an `effectiveGasPrice` of 6,118,666 wei gives an L2 fee of 1.660e12 wei. `l1Fee` is 3.61e10 wei. The receipt has no operator-fee fields. The total is ≈ 1.70e12 wei, about **$0.003** at today's oracle price (not the October price).
  - This is a third-party transaction's cost for its own operation. It is not our liquidation gas.

## GasPriceOracle (read-only, at B)
- `getL1FeeUpperBound(1000)` = 1.66e10 wei (≈ $0.00003).
- `getOperatorFee(271,371)` = 0.
- The base fee at B was 5,000,359 wei (≈ the 0.005 gwei floor).
- These bounds qualify assumptions. They measure nothing about our gas, priority fees under competition, or failed attempts.

## What this shows and does not show
- **Shown, in this development sample:**
  - the census and quote path works end to end on anonymous sources;
  - the listed matured markets hold only dust;
  - in the next 30 days, the WETH/USDC-restricted ungated markets have one maturity with 2 sizable positions and about 1.5k USDC of stored debt;
  - a size-specific one-way exit quote is obtainable at a pinned block;
  - the API's liquidation evidence now verifies on-chain;
  - one observed liquidation transaction cost ≈ $0.003.
- **Not shown:**
  - any executable profit, or survival past maturity;
  - competition, clearing speed, fills at event time, our actual gas or failed attempts;
  - deployed-versus-source equivalence;
  - U.S. eligibility.
  - Too few events exist for the 20/20/3 gate, so no maturity-window test is justified by this sample.
  - This is **not** global unprofitability. The excluded WETH+`0xe690…` markets, other loan or collateral types, and later maturities are outside the sample.
- **Started:** nothing. No 30-day schedule, no recorder. The falsification proposal stays unfrozen and NOT STARTED; see addendum A.
