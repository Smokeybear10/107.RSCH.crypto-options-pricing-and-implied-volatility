# RAY collection-link and target-measurement pilot 002 (frozen before any call of this pilot)

## Status and scope
- One bounded run: a measurement pilot, not a long collector and not a forecast backtest. No automatic restart, and no second run without Thomas's direction.
- Pilot 001, addendum A and every earlier negative RAY result stand.
- LST protocols 005/005b/005c and their recorder are untouched. No LST outcome is computed.
- **Questions:**
  1. Can a pool's successful `CollectProtocolFee` be linked to the recipient mint and raw amount?
  2. Can the RAY purchase flow be measured from instruction evidence plus balance reconciliation, without confusing transfers with swaps?
  3. Descriptively: what scale do current $1k/$10k public RAY quotes and the measured conversions show?
- No prices beyond those quotes, no PnL, no forecast, no alpha.

## Prior exposure
Pilot 001 saw a TVL-ranked panel, 3 snapshots and 2 transactions:
- one Router (tag 0) → CLMM `swap_v2` USDC-to-RAY swap by `projjos…`;
- one separate 102-raw RAY transfer into the buyback holding from an account owned by `PNLCEX…`.

No collection was seen. The fee24h panel below is a revised exploratory rule chosen after pilot 001. It is not an untouched universe.

## Pinned sources
- Everything pinned in pilot 001 (`sources-SHA256SUMS.txt`).
- raydium-docs-v1 @ `7023f95844fb79abd1c36f1650278d024de5e175`:

  | File | sha256 |
  |---|---|
  | `products/clmm/instructions.mdx` | 266e99080f466ab15439284e2689aa11fabdef4f157fb221bfb90d313cdcb3a4 |
  | `products/cpmm/instructions.mdx` | 93d1e5dc6c9a70b2a66aff97ac38c862f64208cbf0cae536df29133ec09eca3a |
  | `products/amm-v4/instructions.mdx` | 3d28da1c6b22d3111bb77aa776fceed5d5653a2544fb58eb527a14c0702282b0 |
  | `products/routing/instructions.mdx` | 13df4ccd3c591942da75997e48980cc4129867d7e8fd0404561dbb0d95193d38 |

- **Collect account order (0-based):**
  - CLMM: 0 owner, 1 pool_state, 2 amm_config, 3 token_vault_0, 4 token_vault_1, 5 vault_0_mint, 6 vault_1_mint, 7 recipient_token_account_0, 8 recipient_token_account_1, 9 token_program, 10 token_program_2022.
  - CPMM: 0 owner, 1 authority, 2 pool_state, 3 amm_config, 4 token_0_vault, 5 token_1_vault, 6 vault_0_mint, 7 vault_1_mint, 8 recipient_token_0_account, 9 recipient_token_1_account, 10 token_program, 11 token_program_2022.
  - Signer: the config's owner (`owner` / `protocol_owner`, or `fund_owner` for the fund variant) or the shared program admin.
- **Anchor discriminators,** sha256("global:<name>")[:8]:

  | Program | Instruction | Discriminator |
  |---|---|---|
  | CLMM/CPMM | collect_protocol_fee | `8888fcddc2427e59` |
  | CLMM/CPMM | collect_fund_fee | `a78a4e95dfc2067e` |
  | CPMM | collect_creator_fee | `1416567bc61cdb84` |
  | CPMM | collect_creator_fee_permissionless | `caca2253e27a91e5` |
  | CLMM | swap | `f8c69e91e17587c8` |
  | CLMM | swap_v2 | `2b04ed0b1ac91e62` |
  | CLMM | swap_router_base_in | `457d73daf5baf2c4` |
  | CPMM | swap_base_input | `8fbe5adac41e33de` |
  | CPMM | swap_base_output | `37d96256a34ab4ad` |

- **One-byte tags:**
  - AMM v4: swaps 9, 11, 16, 17; WithdrawPnl 7.
  - Router: swaps 0, 1, 8, 9; wSOL utilities 5, 6.
- **Vault offsets:**
  - CLMM pool vaultA 137, vaultB 169.
  - CPMM pool vaultA 72, vaultB 104.
  - All other offsets as in pilot 001.

## Exact identities
- **Programs:**
  - CLMM `CAMMCzo5YL8w4VFF8KVHrK22GGUsp5VTaW7grrKgrWqK`
  - CPMM `CPMMoo8L3F4NbTegBCKVNunggL7H1ZpdTHKxQB5qKP1C`
  - AMM v4 `675kPX9MHTjS2zt1qfr1NYHuzeLXfQM9H24wFSUt1Mp8`
  - Router `routeUGWgWzqBWFcrCfv8tritsqukccJPu3q5GPP3xS`
  - Jupiter v6 `JUP6LkbZbjS1jKKwapdHNy74zcZ3tLUZoi5QNyVTaV4` (not pinned; used only to recognize a swap context)
- **Watched owners:**
  - CLMM protocol-fee collector `projjosVCPQH49d5em7VYS7fJZzaqKixqKtus7yk416`
  - CPMM protocol-fee collector `ProCXqRcXJjoUd1RNoo28bSizAA6EEqt9wURZYPDc5u`
  - RAY buyback holding `DdHDoz94o2WJmD9myRobHCwtx1bESpHTd4SSPe6VEZaz`
  - shared program admin `GThUX1Atko4tqhN2NaiTazWSeFWMuiUvfFnyJyUghFMJ` (an accepted collect signer; watched for coverage only)
- **Separate channels (classified, never merged with the RAY channel):**
  - Fund-fee owners: CLMM `FundHfY8oo8J9KYGyfXFFuQCHe7Z1VBNmsj84eMcdYs4`, CPMM `FUNDduJTA7XcckKHKfAoEnnhuSud2JUCUZv6opWEjrBU`.
  - USDC treasuries: `CHynyGLd4fDo35VP4yftAZ9724Gt49uXYXuqmdWtt68F` (CLMM), `FS3HipLdf13nhaeN9NhRfGr1cnH84GdNEam3WHhUXVYJ` (CPMM).
  - CPMM creator fees.
  - AMM v4 `WithdrawPnl`.
- **Mints:** RAY `4k3Dyjzvzp8eMZWUXbBCjEvwSkkk59S5iCNLY3QrkX6R`, USDC `EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v`.
- **Canonical token accounts.** These are the associated token accounts: PDA of [owner, SPL Token program, mint] under `ATokenGPvbdGVxr1b2hvZbsiqW5xWH25efTNsLJA8knL`, derived offline. The derivation reproduced all four accounts seen in pilot 001 (these three plus `PNLCEX…`'s RAY account).

  | Owner | Mint | Account |
  |---|---|---|
  | CLMM collector | RAY | `CAVvfNWWPK3E3omyEDkvh55B9YeYAoydiJpagMY7M6KX` |
  | CLMM collector | USDC | `J2qVJJK9CeCVSMQtbUwi8KJiMZfETZUHSawM3E4AgJpS` |
  | CPMM collector | RAY | `2UYALq5MMJbDsxyftrjWjP1jDfQ3iQHXTEXh6zGxoo9H` |
  | CPMM collector | USDC | `GSM8xeYHgjfgvYsq1tAV1uYMu7wdKpGFr3NGzM1jCnAe` |
  | holding | RAY | `BEVT2yGq2rvvPCnMipktFWxJaouidExC7scW9GHhMuzi` |

- **Why these accounts and not all of the owner's token accounts:**
  - `getTokenAccountsByOwner` has not been verified on PublicNode, and an RPC error would end the single run.
  - `getMultipleAccounts` was verified on PublicNode in pilot 001 and protocol 005.
  - So non-canonical token accounts are not snapshotted. If a fetched transaction moves a channel-owned RAY or USDC account that is not canonical, the target can only be PARTIAL.
- **The RAY channel is:**
  - protocol fees (not fund or creator fees) collected to the two documented collectors;
  - their conversion swaps;
  - RAY reaching the holding.
- Protocol fees collected in RAY are "collected RAY fees", never purchases.

## Panel
- One request: `GET https://api-v3.raydium.io/pools/info/list-v2?size=100&hasReward=false&sortField=fee24h&sortType=desc`. `sortField=fee24h` is documented in raydium-sdk-V2 @32a184eb `src/api/url.ts`.
- The panel is the first 20 CLMM/CPMM items in received order. It is a panel: not all fees, not all pools, and not a historical universe.
- Panel pools are the named source pools. Collects of non-panel pools are recorded and labelled non-panel.

## Schedule
One automatic run in a dedicated Web Worker in the existing seed tab. It stops by itself.

| Step | What | Reads |
|---|---|---|
| S1 | discovery | 1 |
| S3 | balances A: one `getMultipleAccounts` (jsonParsed, confirmed) on the five canonical accounts. A missing account means a zero balance. | 1 |
| S4 | state A: `getMultipleAccounts` (base64, confirmed) on the panel in batches of ≤ 10, then on the distinct AmmConfigs read from those pool accounts | ≤ 4 |
| wait | until 720 s after S3's response. No requests. | 0 |
| S5 | balances B (the same call) | 1 |
| S6 | state B (panel) | 2 |
| pause | 15 s, so lagging RPC nodes can catch up | 0 |
| S7 | signature lists (below) | 9–27 |
| S8 | transactions (below) | the rest |
| S9 | 4 Jupiter lite-api quotes (below) | 4 |

**S7, signature lists:**
- **Watched addresses:** the five canonical accounts, then the four watched owner wallets.
- `getSignaturesForAddress` (limit 1000, confirmed). The first page is newest-first; later pages use `before`.
- Paging stops when a page is shorter than 1000 or reaches a slot ≤ window_lo.
- At most 3 pages per address; still uncovered after that is a PAGINATION GAP.

**S8, transactions:**
- **Window.**
  - window_lo = the S3 context slot.
  - window_hi = the S5 context slot.
  - Candidates are distinct successful signatures with window_lo < slot ≤ window_hi.
- **Order.** Priority 1 is any signature on a token-account list; priority 2 the rest. Within each, ascending (slot, signature).
- **Call.** `getTransaction` (jsonParsed, `maxSupportedTransactionVersion: 0`, confirmed), each signature once.
- **Budget.** Fetching stops before read 247 or after 1080 s from the first request, which leaves the quote reserve. Unfetched candidates are a selected-sample gap.
- **Record keeping.**
  - Failed signatures are kept from the lists and not fetched.
  - A `null` result is kept as unavailable.
  - Failed transactions cannot move token balances.

**S9, quotes:**
- USDC→RAY for 1,000 USDC (1e9 raw), then RAY→USDC for that quote's `outAmount`. The same again for 10,000 USDC (1e10 raw).
- `slippageBps=50`, the same endpoint shape as the LST recorder.
- **Timing.** Each quote is sent only when (UTC epoch ms mod 300000) ∈ [80000, 290000]. The LST recorder's Jupiter bursts start at offset 10 s of each 5-minute mark, and the documented keyless limit is 0.5 RPS combined. Otherwise the worker waits.

## Bounds (enforced in code)
- **Caps:** ≤ 250 reads total, ≤ 30 MB of response bodies, ≤ 1200 s from the first request.
- **Spacing:**
  - ≥ 1010 ms between request starts, strictly one at a time;
  - ≥ 3010 ms between Jupiter starts;
  - 30 s timeout per fetch.
- **Stop** at once, with no retry, on:
  - HTTP 429, any non-200 or a fetch error;
  - an unparseable body;
  - a JSON-RPC `error` or missing `result`;
  - a Raydium API `success` that is not true;
  - any cap.
- After a stop the worker only finalizes and checksums what it holds.
- **Preflight:**
  - exactly one live LST instance, not touched;
  - no pilot 002 state in the page;
  - pilot 001's page state has no worker or timer;
  - Mac free space ≥ 5 GB and study folder < 100 MB, checked before the launch.
- **Integrity.** The launcher refuses to start unless the sha256 of the worker and launcher function texts equals the values in `ray-collection-link-pilot-002.frozen`.
- **Access.**
  - Anonymous public REST and PublicNode RPC only.
  - No Helius, no Pyth, no wallet, no signing, no SDK transaction building.
- **Raw data.** The raw export (all response bodies, request bodies, send/receive times, stop reason) is sha256-checked in the page, again in the cloud workspace and again on the Mac. It stays local.

## Classification (offline, `decode_ray_pilot_002.py`)
**Instruction kinds.** Top-level and inner instructions are walked as a tree (`stackHeight`), and each node gets a kind:
- **COLLECT_PROTOCOL / COLLECT_FUND / COLLECT_CREATOR:** CLMM/CPMM collect discriminators.
- **SWAP:**
  - CLMM/CPMM swap discriminators;
  - AMM v4 tags 9/11/16/17;
  - Router tags 0/1/8/9;
  - any Jupiter v6 instruction.
- **AMM_V4_PNL:** AMM v4 tag 7.
- **ROUTER_UTILITY:** Router tags 5/6.
- **Benign:** System, ComputeBudget, Associated Token Account and Memo programs.
- **OTHER_PROGRAM:** anything else.

**Flows.**
- A token flow is a parsed SPL Token / Token-2022 instruction:
  - `transfer`, `transferChecked` (net of `feeAmount` when present);
  - `mintTo`/`mintToChecked`, `burn`/`burnChecked`.
- A flow takes the kind of its nearest classified ancestor.
- A flow with no classified ancestor is DIRECT when every ancestor is benign or top-level, and OTHER_PROGRAM otherwise.

**Per-account reconciliation.**
- Every RAY and USDC token account in a transaction must satisfy post − pre = net parsed flow.
- Accounts of other mints are checked and reported, but not gated (Token-2022 transfer fees).
- wSOL accounts are skipped, because of `syncNative` and lamport wraps.
- An unparsed token-program instruction makes the transaction unreconciled.

**Components** for the RAY-channel owners (CLMM collector, CPMM collector, holding), per transaction:
- **SWAP_ACQUISITION:** the channel's net RAY in SWAP flows is > 0 and the channel paid at least one other mint, net, in SWAP flows. It is counted once per transaction, with RAY received per owner and paid amounts per mint.
- **SWAP_DISPOSAL:** net swap RAY < 0.
- **NON_RAY_SWAP:** swap flows without net RAY.
- **SWAP_ANOMALY:** net RAY > 0 with nothing paid. Counts as unclassified.
- **COLLECTED_RAY_FEE:** RAY legs of COLLECT_PROTOCOL into a collector.
- **COLLECT_FUND / COLLECT_CREATOR legs:** separate.
- **DIRECT RAY flows:**
  - BUYBACK_HOLDING_TRANSFER (collector → holding, counted once per flow);
  - HOLDING_INFLOW_OTHER;
  - RAY_TRANSFER_IN;
  - RAY_TRANSFER_OUT;
  - SELF_TRANSFER.
- **DIRECT USDC flows:**
  - TREASURY_SWEEP (collector → documented treasury);
  - USDC_TRANSFER_IN;
  - USDC_TRANSFER_OUT.
- **UNCLASSIFIED:** OTHER_PROGRAM or ROUTER_UTILITY flows of RAY.

A balance change plus an outgoing transfer is never treated as a purchase.

**Collection-link leg.** A leg is one inner transfer of a collect instruction, from vault i to recipient i. It records pool, side, mint, raw amount, recipient account and recipient owner. Checks:
- **identity:**
  - source and destination equal the documented account slots;
  - the mint equals the vault-mint slot;
  - the vault's owner is the pool_state (CLMM) or the authority (CPMM);
  - for panel pools, the vault equals the pool's stored vault;
- **reconciliation:** the recipient account satisfies post − pre = net parsed flow.

**Channel per leg:**
- RAY channel: a protocol leg to a documented collector, non-RAY mint;
- collected RAY fee: a protocol leg in RAY;
- separate otherwise.

## Gates and labels
- **R1 identity:**
  - ≥ 15 of 20 panel pools (or 75% of fewer) pass pilot 001's layout checks;
  - the decoder re-derives the five canonical accounts independently, and they match;
  - every existing snapshot account has the requested owner and mint and the SPL Token program;
  - config owners are reported against the documented ones.
- **R2 coverage:** every watched list (five accounts and four wallets) reached slot ≤ window_lo or the end of its history, with no pagination gap.
- **R3 availability.** R3a: every priority-1 candidate was fetched and is non-null. R3b: the same for all candidates.
- **R4 reconciliation and classification:** every fetched transaction that moves a RAY-channel owner's RAY passes per-account reconciliation for RAY and USDC, and has no UNCLASSIFIED or SWAP_ANOMALY component.
- **R5 window reconciliation** (evaluated only if R2 and R3a pass): for each canonical account, the balance at B minus the balance at A equals the sum of that account's per-transaction deltas over fetched successful transactions with slot in (window_lo, window_hi]. Exact integers.
- **Panel cross-check:**
  - a panel counter decrease (protocol, fund or creator) between state A and state B with no observed collect for that pool in (state-A slot, state-B slot] is a collection-coverage gap;
  - it bears on collection-link completeness, not on the RAY target.
- **Collection link:**
  - **ESTABLISHED:** at least 1 successful `CollectProtocolFee` leg passes identity and reconciliation.
  - **UNKNOWN:** no collect observed. This is not an economic rejection.
  - **FAILED:** collects were observed and every protocol leg fails identity or reconciliation.
  - Completeness is reported separately (R3b and the panel cross-check).
- **Target measurement:**
  - **MEASURED:** R1, R2, R3a, R3b, R4 and R5 pass, and no non-canonical channel-owned RAY or USDC account moved in a fetched transaction.
  - **PARTIAL:** R2, R3a or R3b is incomplete, or a non-canonical account moved, and nothing explicit failed. It is a selected sample, so no window totals are reported.
  - **FAILED:** an explicit R1, R4 or R5 failure.
  - **INCOMPLETE:** the run stopped before balances B.

## Economic scale (descriptive only)
- **Quotes:** implied USDC per RAY at 1,000 and 10,000 USDC, `priceImpactPct`, and the sequential round trip (USDC back / USDC in − 1).
- **Measured acquisitions:** RAY and the paid mint, in raw units; USDC-paid amounts are also shown in USDC. Other mints stay unpriced (UNKNOWN). Raw units are never summed across mints.
- **Totals:** window totals and rates only if MEASURED, compared with the quote sizes.
- **Limits:**
  - sequential quotes are not fills;
  - a route snapshot is not a universal impact bound;
  - 20 minutes cannot establish a 30–180-minute P90 flow, a forecast edge or income.
- If the collection link is ESTABLISHED and the target MEASURED, a fully frozen prospective flow-test proposal may be saved. Nothing longer is started.
