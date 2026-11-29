# Protocol 005 — LST discount dynamics conditional on reserve and observed selling
Forward data-quality pilot, then a prospective 24-hour recording. Frozen before any pilot or recording data exist.

## 1. Why this mechanism (choice between the two requested candidates)
- (a) RAY fee accrual → later buyback conversion. Not chosen. Forward state exists per pool, but the forecasting input "uncollected protocol fees across all Raydium pools at time t" needs program-wide account enumeration. The free PublicNode RPC caps `getMultipleAccounts` at 10 accounts, and nothing else approved enumerates pools. The target, conversion purchases, needs per-transaction parsing of about 170 collector transactions an hour. Prior evidence (research-sources `ray_protocol_buyback`) shows conversion 2–10 s after collection, in small amounts (median 3.85 RAY). That is a continuous trickle, so a forecastable 30–180-minute demand is implausible to exceed route costs. Exact missing field: pool-level uncollected protocol-fee balances for the full Raydium pool set over time.
- (b) LST discount. Chosen. The whole state is a small fixed set of accounts (pool, mint and reserve per LST, plus epoch info). It decodes with built-in self-checks and is readable every minute from a free public RPC. Size-specific quotes come from Jupiter's free quote API, and signed DEX trades from GeckoTerminal's free API. Historical state is unavailable, so the test must be forward.

## 2. Prior exposure (pre-freeze probe, 2026-11-15 04:40–04:48Z, raw responses saved in `raw/probe/`)
Seen before freezing:
- decoded state of 7 SPL-layout pools (TVL, redemption rate, reserve, fees, epoch);
- one JitoSOL buy/sell Jupiter quote pair at $1k (format check only; no discount computed);
- GeckoTerminal pool lists (24h volume, liquidity);
- one JitoSOL trades response (format and time span);
- Sanctum's LST list (`raw/probe/sanctum-lst-list.toml`, sha256 dfd0e32c…).

Design facts learned:
- PublicNode allows at most 10 accounts per call.
- Reserves are tiny next to TVL: 0–674 SOL against 0.9–10.5M SOL.
- Per-epoch yield from pool state is about 1.3–1.4 bps.
- BNSOL and dSOL restrict SOL withdrawal to an authority.
- 300 trades of at least $1k span about 7.3 h on the busiest JitoSOL pool (262 KB).
- Epoch 1087 was 3.5% complete, so no epoch boundary falls inside a 24h window starting now (next boundary about 2026-11-17).

No future discount change, flow outcome or relationship between them was computed.

## 3. Economic hypothesis (H5)
For SPL-stake-pool LSTs, the market price relative to pool redemption value is a liquidity-constrained arbitrage spread:
- Arbitrageurs can close a discount instantly through the pool's liquid reserve (`withdraw_sol`, 0.1% fee), but only up to the reserve balance.
- Beyond the reserve, exits use delayed unstake, which pays SOL after the next epoch boundary.
- So observed selling larger than the reserve should widen the accrual-adjusted discount, and the discount should narrow over the following 30–180 minutes.
- Pool state should therefore predict the next-hour discount change and the next-hour net redemptions beyond what the current discount level and recent flow predict. Pool state here means reserve relative to selling, plus time to the epoch boundary.

Who pays: impatient sellers buying immediacy. Who earns: holders of SOL inventory who buy the discount.

The time-to-boundary part cannot be identified in this 24h window: there is no boundary, and time-to-boundary is collinear with clock time. It is INCOMPLETE by design and needs at least 3 boundaries.

## 4. Forward universe (fixed)
Rule: among probed SPL-layout pools whose SOL withdrawal is public (no `sol_withdraw_authority`), take the top 3 by 24h DEX volume in LST/SOL pools.

| LST | Pool (owner program) | Mint | 24h LST/SOL DEX volume at probe |
|---|---|---|---|
| JitoSOL | Jito4APyf642JPZPx3hGc6WWJ8zPKtRbRs4P815Awbb (SPoo1…) | J1toso1uCk3RLmjorhTtrVwY9HJ7X8V9yYac6Y7kGCPn | $14.3M |
| JupSOL | 8VpRhuxa7sUUepdY3kQiTmX9rS5vx4WgaXiAnXq4KCtr (SPMBz…) | jupSoLaHXQiZZTSfEWMTRRgpnyFm8f6sZdosWBjx93v | $2.05M |
| bbSOL | 2aMLkB5p5gVvCwKkdSo5eZAL1WwhZbxezQr1wxiynRhq (SP12t…) | Bybit2vBJGhPF52GBdNaQfUJ6ZpThSgHBobjWZpLPb4B | $0.96M |

Reserve accounts are read from each pool state at every sample.

DEX pools: the LST/SOL pools with probe 24h volume ≥ $50k, at most 2 per LST:
- JitoSOL: Hp53XEtt4S8SvPCXarsLSdGfZBuUr5mMmZmX2DRNXQKp (Orca), BoeMUkCLHchTD31HdXsbDExuZZfcUppSLpYtV3LZTH6U (Meteora)
- JupSOL: DtYKbQELgMZ3ihFUrCcCs9gy4djcUuhwgR7UpxVpP2Tg (Orca), bNcdL9Hy85c9qb4hRavAUFtJUiyRPh3u96jerFqZQq6 (Meteora)
- bbSOL: 87pbGHxigtjdMovzkAAFEe8XFVTETjDomoEFfpSFd2yD (Byreal)

## 5. Recorder (one instance at a time; built-in browser pane, public GETs/POSTs only)
| Stream | Cadence (local wall clock) | Calls |
|---|---|---|
| STATE | every minute at second 2 | `getMultipleAccounts` on 3 pools, 3 mints and 3 reserves (base64, confirmed; reserves with a zero-length data slice), then `getEpochInfo` (PublicNode) |
| QUOTES | every 5 minutes at second 10 | Coinbase SOL-USD ticker, then 12 Jupiter `lite-api` quotes, in order per LST: buy $1k, sell $1k, buy $10k, sell $10k (spacing ≥ 3.0 s, `slippageBps=50`, otherwise defaults) |
| CLOCK | every 10 minutes at minute ≡ 7 (mod 10), second 30 | `getBlockTime` for the latest valid STATE context slot |
| PERF | every 30 minutes at minute ≡ 17 (mod 30), second 40 | `getRecentPerformanceSamples(1)` |
| DEX | at start + 60 s, then every 120 minutes | GeckoTerminal trades with `trade_volume_in_usd_greater_than=1000` for the 5 pools (spacing ≥ 4 s) |

Quote sizes:
- Fixed at each instance's start from the Coinbase price P0 and the start redemption rate R0.
- SOL in: S1 = round(1000/P0·1e9) lamports, and S10 = 10·S1.
- LST in: L1 = round(S1/R0), and L10 = 10·L1.

Each record stores the stream and label, the request URL and body, and:
- `send_ms` and `recv_ms` (local Mac clock, `Date.now`);
- `perf_ms` (`performance.timeOrigin + performance.now()` at receipt, a monotonic cross-check);
- HTTP status, error and the full raw response text.

Chain time comes from response context slots and the CLOCK calibration. Records are gzip-compressed into 30-minute segments in memory, each with its own sha256. Segments are exported through the tool channel, verified by sha256, and written to `raw/<instance>/` in staging.

## 6. Resource guards and stop rules
- Wall time:
  - The pilot is 20 minutes (no request after start + 20 min).
  - The 24h instance stops making requests at start + 24h00m.
  - There is no automatic restart. A crashed instance may be replaced at most once by a new instance id. The replacement keeps the original end time; the gap is documented and never filled.
- Duplicates: start is refused while another instance's heartbeat is less than 180 s old. Every instance records its id. Ingest refuses overlapping instances.
- Request caps for the 24h instance:
  - RPC 4,800; Jupiter 3,700; Coinbase 320; GeckoTerminal 90 (total 8,910).
  - A capped stream stops; the instance continues.
  - Pilot caps: RPC 100, Jupiter 60, Coinbase 6, GeckoTerminal 10.
- Backoff:
  - After HTTP 429 or a network error: Jupiter pauses 30 s, RPC 10 s, GeckoTerminal 60 s.
  - 5 consecutive failures pause a stream for 10 minutes.
- Bytes:
  - Stop when received bytes exceed 150 MB.
  - Stop when compressed segments held in memory exceed 50 MB.
  - Flush a segment early once the raw buffer passes 20 MB.
- Data failure: stop if fewer than 50% of STATE samples in the trailing 60 minutes are valid at 3 consecutive 5-minute checks after the first hour.
- Disk: commit to the Mac only if it has at least 5 GB free and the study folder stays under 300 MB; otherwise stop the instance.
- No signing, wallets, orders, fills or paid endpoints. Helius and Pyth are not used.

## 7. Validity, alignment and missing data (never filled or interpolated)
- STATE is valid only if all of these hold:
  - HTTP 200 and no RPC error;
  - all 9 accounts non-null;
  - owners match the expected programs;
  - `pool_mint` and the token program match;
  - mint supply equals `pool_token_supply`;
  - the context slot is above the previous valid one.
- Redemption rate R = total_lamports/pool_token_supply. It is stale, and that LST's derived values are missing, if `last_update_epoch` differs from the same cycle's `getEpochInfo` epoch.
- A quote is valid if HTTP 200, `outAmount` > 0, `inAmount` equals the request and `contextSlot` is present.
- A (bid, ask) pair at a size is valid if both directions are valid, their sends are no more than 60 s apart, and a valid STATE record no more than 120 s old exists at the first send.
- Targets need a valid pair at the cycle exactly 12 cycles later (60 min); otherwise missing.
- DEX trades are deduplicated by GeckoTerminal id. Direction comes from `from_token_address`: the LST mint means the LST was sold.
- A DEX poll leaves a coverage gap when its oldest trade is newer than the previous poll's newest trade. Flows over windows touching a gap are missing.
- A trade's `block_timestamp` marks when it was public on-chain. Recorder fetch lag is reported but not used to gate.
- Clock: median |recv_ms − 1000·blockTime(slot)| above 30 s is flagged (descriptive).

## 8. Variables (per LST i, cycle t, size s ∈ {1k, 10k}; bps unless noted)
- Redemption-relative quotes:
  - bid_s = SOL_out/(L_s·R) − 1;
  - ask_s = S_s/(LST_out·R) − 1;
  - mid_s = (bid_s + ask_s)/2;
  - rt_s = ask_s − bid_s, a sequential-quote round trip (two quotes seconds apart, not an executable atomic trade; negative values are counted and labelled).
- Accrual adjustment:
  - y = R/R_prev − 1 (R_prev from the pool's `last_epoch_*` fields);
  - φ = slotIndex/slotsInEpoch;
  - m*_s = mid_s − 1e4·y·φ.
- Reserve: Res, the reserve account balance in SOL.
- Protocol flow:
  - F60 = (supply(t) − supply(t − 60 min))·R in SOL, using STATE samples within ±90 s;
  - f60 = 1e4·F60/TVL.
- DEX flow:
  - D60 = net LST sold over (t − 60 min, t] in the recorded pools, in SOL at R;
  - d60 = 1e4·D60/TVL.
- Selling and reserve state:
  - SP = max(−F60, D60);
  - rc = ln(1 + Res/S10_SOL);
  - rs = SP/(Res + S10_SOL).
- Targets:
  - Y_disc = m*_1k(t + 60) − m*_1k(t);
  - Y_flow = 1e4·(supply(t + 60) − supply(t))·R/TVL.

## 9. Baselines, models and evaluation (primary: $1k, H = 60 min)
- Pooled OLS with LST intercepts. Regressors with zero training variance are dropped, and the drops are recorded.
  - B_disc: m*_1k, Δm*_1k over (t − 60, t], f60, d60.
  - A_disc: B_disc + rc + rs.
  - B_flow: f60, d60, m*_1k.
  - A_flow: B_flow + rc + rs.
- Sequential out-of-sample evaluation:
  - Evaluate cycles t from the first valid cycle + 4 h.
  - At each t, fit on observations s with s + 60 min ≤ t, then predict t.
  - IR = 1 − Σe_A²/Σe_B².
  - d_t = e_B² − e_A² (squared prediction errors of the baseline minus the augmented model).
  - Non-overlapping 60-minute evaluation blocks; block bootstrap of mean d (B = 10,000, mulberry32 seed 20261120).
- If the DEX stream fails the pilot, d60 is removed from every model and SP = −F60.

## 10. Decision (in order; every computed number is reported regardless)
1. STOP-DATA:
   - pilot core gates fail twice; or
   - fewer than 2 LSTs are complete, meaning ≥ 90% of 288 quote cycles with a valid $1k pair, no gap over 30 min, and ≥ 95% of STATE samples valid.
2. STOP-ECON: for every complete LST, at both sizes, P90(|Y_disc,s|) < median(rt_s). Potential 60-minute moves are then below route costs.
3. INCOMPLETE:
   - fewer than 20 independent selling episodes, or episodes in fewer than 2 LSTs; or
   - fewer than 16 complete evaluation blocks (≥ 10 of 12 cycles valid for ≥ 2 LSTs).
   - A selling episode starts at t if SP ≥ max(S10_SOL, Res) with no episode for that LST in the previous 180 min. Episodes in different LSTs starting within 60 min of the last counted one merge.
4. SUPPORTED only if all hold; otherwise NOT SUPPORTED:
   - IR_disc ≥ 0.10;
   - bootstrap 95% lower bound of mean d > 0;
   - IR > 0 in both halves of the evaluation blocks;
   - IR > 0 for at least 2 LSTs;
   - the mean of |Ŷ_A| − median rt_1k(LST) over the top decile of |Ŷ_A| is above 0.

The flow target gets the same statistics as mechanism evidence only. A 24h SUPPORTED would still need a longer prospective recording before any PnL. Any later PnL uses $1k and $10k cash accounts with inventory limits: no selling LST not held, `withdraw_sol` limited by the reserve, and delayed unstake locking capital until the boundary.

## 11. Descriptive only
- the $10k version; H = 30 and 180 minutes;
- dislocation frequency P(m* < −rt);
- negative sequential round trips (not arbitrage);
- availability of instant exit (Res ≥ size) and the `withdraw_sol` exit cost against the DEX bid;
- quote latency and route labels; clock offsets; DEX coverage;
- the 24h distribution of quoted costs. This is not a stress-cost distribution, and LST↔SOL costs are not SOL↔USD costs.

## 12. Pilot (data quality only; its data are excluded from the test)
Core gates:
- P1: ≥ 95% of STATE samples valid, with every self-check passing and context slots increasing.
- P2: ≥ 95% of quotes valid, zero HTTP 429 and spacing ≥ 3.0 s.
- P4: at least one CLOCK calibration, with median |local − chain| ≤ 30 s.
- P5: a second start is refused.
- P6: one export is decoded, sha256-verified, committed to the Mac and re-verified there.
- P7: pilot rates scaled to 24h stay within the caps.
- P8: every valid quote gives |bid|, |ask| < 500 bps (unit sanity; values are not reported).

Non-core gate:
- P3: all DEX polls return HTTP 200 and parse. If not, the DEX stream is dropped as in section 9.

If a core gate fails, only its mechanical cause may be fixed (documented), and the pilot rerun once. Analysis code is frozen by sha256 before the 24h instance starts. Only mechanical fixes found on pilot data are allowed before that, and each is listed.
