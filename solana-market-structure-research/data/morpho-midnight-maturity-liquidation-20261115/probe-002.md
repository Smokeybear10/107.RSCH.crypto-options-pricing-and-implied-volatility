# Morpho Midnight probe 002 — presence/coverage and quote-source probe (DEVELOPMENT sample; frozen before any new market, position or quote read)

## Status and scope
- **What this is.** One bounded, read-only presence/coverage probe with an indicative quote-source check. It is not a backtest, a forecast, a liquidation simulation or a candidate. It starts no schedule, recorder or collector.
- **Development, never confirmation.** The sample rule was changed after probe 001 was seen (it adds the three listed markets that probe 001 excluded and an upcoming page). Every result is exploratory development data and can never serve as untouched confirmation.
- **Probe 001 is preserved.** Its scoped success stands. Its only current position (43 raw USDC units) is dust and is not a candidate.
- **Duplicates checked first.** There is no probe-002 page state and no other Midnight probe in the study folder. The external review loop's notes only observe this chat.
- **Unchanged.** LST 005/005b/005c, its recorder, its original end and its guards are untouched, and no LST outcome is computed. RAY and probe-001 files are unchanged.

## Sources read before freezing (no market, position or quote reads)
- **Uniswap Base deployments** (`developers.uniswap.org/docs/protocols/v3/deployments/v3-base-deployments`, read 2026-11-15 ~16:40Z):
  - UniswapV3Factory `0x33128a8fC17869897dcE68Ed026d694621f6FDfD`;
  - QuoterV2 `0x3d4e44Eb1374240CE5F1B871ab261CD16335B76a`;
  - WETH `0x4200000000000000000000000000000000000006`.
- **Uniswap quoting guide** (`…/sdks/v3/guides/swapping/quoting`):
  - QuoterV2 `quoteExactInputSingle` takes one struct and returns `amountOut`, `sqrtPriceX96After`, `initializedTicksCrossed` and `gasEstimate`;
  - the quoter relies on reverted state changes, is simulated off-chain (callStatic) and "should not be called onchain";
  - the pool fee tier must exist.
- **Base network fees** (`docs.base.org/specifications/transactions/network-fees`):
  - `totalFee = gasUsed * (baseFee + priorityFee) + l1Fee + operatorFee`;
  - GasPriceOracle `0x420000000000000000000000000000000000000F` offers `getL1Fee(bytes)`, `getL1FeeUpperBound(uint256)` and `getOperatorFee(uint256)`;
  - the base-fee floor is 0.005 gwei.
  - The page also embeds agent-directed text asking readers to connect an MCP server. It was ignored.
- **Morpho API reference:**
  - `list-markets` documents `maturity_gte`, `sort_by=maturity`, `sort_direction=asc|desc`, `limit` 1–1000 and an opaque `cursor`;
  - `list-market-positions` documents `types`, `debt_gte`, `sort_by=debt`, `sort_direction`, `limit` 1–100 and `cursor`. Its items carry `debt` and `collaterals[{token, amount}]` and no indexed block.
- **Pinned source** (`sources002/`, sha256 in `sources002-SHA256SUMS.txt`):
  - `Uniswap/v3-periphery@24ccf014`, `IQuoterV2.sol`: `QuoteExactInputSingleParams{tokenIn, tokenOut, amountIn, fee, sqrtPriceLimitX96}`, so the selector is `0xc6a5026a`. `QuoterV2.sol` and `PoolAddress.sol` give `POOL_INIT_CODE_HASH 0xe34f199b…8b54`.
  - `Uniswap/v3-core@5ea68a77`, factory: `getPool(address,address,uint24)` (`0x1698ee82`), symmetric in token order. Default tiers are 500, 3000 and 10000; 100 can be enabled later.
  - `ethereum-optimism/optimism@8c35adb1`, `GasPriceOracle.sol`:
    - `getL1FeeUpperBound(uint256)` (`0xf1c7a58b`) requires Fjord and adds 68 bytes plus a fastlz bound;
    - `getOperatorFee(uint256)` (`0x275aedd2`) returns 0 before Isthmus.
  - The deployed contracts are not proven to equal these sources.
- **Midnight source** (`sources/midnight@1abf68fc`), as already pinned. Debt changes only through:
  - `take`, which nets the buyer's debt and increases the seller's debt, the latter only before maturity;
  - `repay`;
  - `liquidate`, which realizes bad debt first, then takes `repaidUnits`.
  - Seizure in `liquidate` is `seized = repaid·lif/WAD·1e36/price`, with collateral sent before payment.
- **Probe 001 raw (offline):**
  - the listed ids below and their parameters re-derive offline to the same ids;
  - the partial-liquidation tx hash.

## Fixed constants
- **T_SAMPLE** = 1794762000 (2026-11-15T17:00:00Z). The 30-day window is [T_SAMPLE, T_SAMPLE + 2,592,000 s], ending 2026-12-15T17:00:00Z.
- **Base addresses:**
  - Midnight `0xAdedD8ab6dE832766Fedf0FaC4992E5C4D3EA18A`;
  - USDC `0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913` (6 decimals);
  - WETH `0x4200…0006` (18 decimals). WETH is token0 because its address is lower.
- **Listed sample L**, three matured listed markets from the probe-001 page. Each is WETH (LLTV 0.86, cursor 0.3, oracle `0xFEa2D58cEfCb9fcb597723c6bAE66fFE4193aFE4`) at index 0, plus USDC (LLTV 0.98, cursor 0.3, oracle `0x4429112b3C00b40Cf295db81cfcdE39d7d5ADC1d`) at index 1.
  - L1 `0x24c79f39854ce0e9c6030006459a86ce00f1d32f3820254e67c27b08212234db`, maturity 2026-10-30T15:00Z;
  - L2 `0xbaee1733b9287b3b25e94f792d23097ae3b54f15d01dfbe8ee47fd5e9a4a9f83`, maturity 2026-09-30T15:00Z;
  - L3 `0x5fa5df81fc38dc1b8970cfdb5125c9e9b84a7e5f75ce25dbdfc1ab98ef009730`, maturity 2026-09-29T15:00Z.
- **Partial-liquidation tx (API-only evidence so far):** `0x173440c1574f21d0b133c2f11d26179c0e0660a2901d1366aebbe7c71b472a0b`.
- **Sizable** means stored face debt ≥ 100 USDC (100,000,000 raw).

## Frozen sample (deterministic)
1. **Upcoming page U**, exactly one discovery read:
   `GET https://api.morpho.org/v0/midnight/markets?chain_ids=8453&loan_assets=0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913&collateral_assets=0x4200000000000000000000000000000000000006&liquidator_gates=0x0000000000000000000000000000000000000000&maturity_gte=1794762000&sort_by=maturity&sort_direction=asc&limit=10`
   - **Kept if:**
     - `chain_id` = 8453;
     - loan token = USDC;
     - `liquidator_gate` = zero;
     - `maturity` ≥ T_SAMPLE;
     - WETH is among the collaterals;
     - every collateral token is WETH or USDC.
   - **Order:** (maturity, market_id) ascending.
   - **No second page.** A non-null cursor is recorded.
   - "Ungated" means a zero liquidator gate. The enter gate is recorded.
2. **Census order:** L1, L2, L3, then U in order.
3. **Positions**, first page per census market, with `active_only` never passed:
   `GET …/markets/{id}/positions?types=borrow&debt_gte=1&sort_by=debt&sort_direction=desc&limit=100`
4. **Pagination**, in census order, using the returned `cursor` verbatim:
   - **Pass 1 (sizable completeness):** while a market's latest page has a non-null cursor and its last item's debt ≥ 100 USDC. Allowed only while total reads stay ≤ 24.
   - **Pass 2 (full census):** while the cursor is non-null. Allowed only while total reads stay ≤ 20.
5. **Spot set S:** up to 3 census positions with debt ≥ 100 USDC. Ranked by debt descending, then census order, then lowercase user.
6. **Quote target Q:** the first member of S whose on-chain WETH collateral at block B is worth ≥ 100 USDC at the on-chain WETH oracle price. If there is none, no pool or quote read is made, and executable economics stays UNKNOWN.

## Read plan (in order; ≤ 40 reads; one attempt each)
**API:**
- **A1** `GET …/markets/L1/state`, for `last_indexed_block` before the census.
- **A2** discovery.
- **A3** first positions pages.
- **A4/A5** pagination.
- **A6** `GET …/markets/L1/state` after the census, only if total reads stay ≤ 25.

**RPC** at `https://mainnet.base.org`. Every `eth_call` and `eth_getCode` is pinned to block B from R2.
- **R1** `eth_chainId`. Must be `0x2105`; otherwise stop with CHAIN_MISMATCH.
- **R2** `eth_getBlockByNumber("latest", false)`, giving B, its timestamp and `baseFeePerGas`.
- **R3** spot checks, for each member of S in rank order:
  - `debt(id,user)`;
  - `collateral(id,user,i)` for every collateral index i of the market;
  - `eth_getCode(last 20 bytes of id)` the first time the market appears;
  - `price()` of every not-yet-read oracle whose on-chain collateral amount is > 0.
  - Members after the first run only if reads + their maximum cost + 8 ≤ 40.
- **R4**, only if Q exists: `getPool(WETH, USDC, fee)` on the factory for fee 500, 3000, 100 and 10000.
- **R5** QuoterV2 `quoteExactInputSingle(WETH→USDC, amountIn, fee, sqrtPriceLimitX96 = 0)`, one-way, at most 4 reads, at tier t1 = the first existing tier in order 500, 3000, 100, 10000:
  - (a) Q's full on-chain WETH collateral at t1;
  - (b) the same amount at 3000, if that pool exists and t1 ≠ 3000;
  - (c) and (d) the WETH that repaying r = min(Q's on-chain debt, 10,000 USDC) and r = min(…, 1,000 USDC) would seize, at maxLif of Q's WETH collateral parameters, at t1. This is `seized = r·maxLif/WAD·1e36/price`, rounded down as in source. It is quoted only when 0 < seized < the full amount and the amount is not already planned.
  - These are the total-capital bounds. The gas reserve is excluded and stated separately.
- **R6** `eth_getTransactionReceipt` for the saved partial-liquidation tx, then `eth_getBlockByNumber` of its block.
- **R7** GasPriceOracle `getL1FeeUpperBound(1000)`, for an assumed ~1 KB unsigned liquidate transaction, then `getOperatorFee(G)`, with G = the receipt's `gasUsed` if read, else 1,000,000.
- R6 and R7 run only while reads ≤ 40. Nothing is retried. No transaction is signed, broadcast or simulated through `liquidate`, and no wallet is used.

## Bounds and stop rules (enforced in code; one run; dedicated Web Worker in the existing seed tab)
- **Caps:**
  - ≤ 40 reads;
  - ≤ 3,145,728 bytes received;
  - ≤ 480 s from the first request;
  - ≥ 1,010 ms between request starts, one request at a time, with a 20 s timeout.
- **Stop immediately on:**
  - HTTP 429 or any other non-200 response;
  - a fetch or CORS error, or an unparseable body;
  - a JSON-RPC error or a missing `result`;
  - an API envelope without `data`;
  - a wrong chain;
  - a cap.
- **No fallback** endpoint, retry or extra page beyond the rules above. A stop or a budget skip is labelled INCOMPLETE, never a rejection.
- **Preflight (launcher):**
  - no probe-002 state in the page;
  - exactly one live LST instance, which is left untouched;
  - RAY pilot 002 and probe 001 states are finished;
  - the in-page sha256 of the worker and launcher texts equals `probe-002.frozen`;
  - ≥ 5 GB free on the Mac, checked before launch.
- **Access:** anonymous, documented, no-cost endpoints only. No account, key, paid quota, registration or wallet.

## Evidence fields and labels (offline decoder `decode_probe_002.py` with `keccak_abi.py`)
- **Run:**
  - reads, bytes, wall time, minimum start gap, status counts, stop reason, budget skips;
  - the in-page hashes against the freeze.
- **Sample:**
  - page items and the selection recomputed offline against the browser selection;
  - each market's maturity, listed flag, collaterals and parameters, enter gate and cursor status.
- **Census, per market:**
  - pages read, items, final cursor, last item's debt;
  - whether debt is non-increasing across pages;
  - completeness: COMPLETE, SIZABLE-COMPLETE (later pages hold only < 100 USDC), or TRUNCATED;
  - per position: user, stored face debt and actual collateral amounts by token, with index from the market's collateral order.
  - `total_units` and permitted collateral lists are never used as debt or holdings.
- **Matured listed presence:** positions with debt ≥ 1 and with debt ≥ 100 USDC, plus their total. The label is SIZABLE CURRENT EVENTS PRESENT (n) or NO SIZABLE CURRENT EVENTS (listed matured sample).
- **Upcoming coverage:**
  - the next four distinct actual maturity dates in U, each with markets, sizable positions, sizable debt and distinct borrowers;
  - within 30 days: sizable positions, distinct borrowers and distinct maturities.
  - **CURRENT CENSUS MEETS SIZE GATE** requires ≥ 20 sizable positions, ≥ 20 distinct borrowers and ≥ 3 distinct maturities, all within 30 days. This is current stored debt only. It is not assumed to stay unpaid, and nothing is scheduled.
  - **Otherwise BELOW SIZE GATE:** NO SIZABLE CURRENT EVENTS / INCOMPLETE for this sample.
  - **30-DAY COVERAGE INCOMPLETE** if the discovery cursor is non-null and the page's last maturity is inside the window.
- **Blocks:**
  - `last_indexed_block` before and after the census, B and the lags;
  - API-versus-chain comparisons are qualified as different blocks;
  - every send and receive time is recorded.
- **Spot checks:**
  - on-chain debt and per-index collateral at B against the API;
  - market code decodes, re-encodes canonically and recomputes the id, and its parameters equal the API or frozen values;
  - oracle prices at B;
  - LTV and the bad-debt condition at the oracle price (descriptive).
- **Quote source:**
  - factory pool per tier, recomputed offline by CREATE2 with the pinned init-code hash;
  - for each quote: amountIn and its derivation, fee, B, amountOut;
  - execution price against the oracle (exit haircut), `sqrtPriceX96After`, ticks crossed;
  - QuoterV2's `gasEstimate`, which is swap-only and not whole-operation gas.
  - The label is QUOTE SOURCE VERIFIED (INDICATIVE) or NOT RUN / NO SIZABLE POSITION. A quote is not a fill.
- **Net-USDC ledger (c/d only, indicative):**
  - repaid r, seized WETH and quoted exit proceeds;
  - `proceeds − r`, before gas and every other cost, at maxLif (≥ 60 min after maturity), current pool state, one pool and no competition.
  - It is not profit and not executable.
- **Receipt:**
  - status, block, its timestamp against the API `created_at`;
  - seconds after maturity;
  - from/to, number of logs and emitters;
  - the `Liquidate` log decoded against the API payload (MATCH or MISMATCH);
  - `gasUsed`, `effectiveGasPrice`, `l1Fee` and operator-fee fields.
  - These are third-party transaction facts, not our liquidation gas.
- **GasPriceOracle:** the L1-fee upper bound for 1,000 bytes and the operator fee for G, in wei and USD at the oracle price. These are assumptions-qualifying bounds, not measurements.
- **Remaining blockers (always listed):**
  - auction survival and clearing speed;
  - competition;
  - real exit fills and impact at event time;
  - actual liquidation gas (L2 + L1 + operator), failed attempts and latency;
  - deployed-versus-source equivalence (Midnight, QuoterV2, GasPriceOracle);
  - U.S. trading eligibility.

**Not inferred:** profitability or unprofitability in general, survival at +1/+5/+15 min, or that any current debt will be unpaid at maturity. Nothing longer is started.
