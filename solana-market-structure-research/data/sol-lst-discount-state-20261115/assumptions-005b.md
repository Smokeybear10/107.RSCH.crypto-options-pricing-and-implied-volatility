# Assumptions and qualifications for protocol 005b (status register; written before any 005b outcome)

Status labels: VERIFIED (checked against primary data or code), PROVIDER-CONDITIONAL (true only as far as the provider's feed is), UNKNOWN (not established), QUALIFIED (holds, with the stated limit).

## Labels that stay fixed
- Protocol 004: rejected (NOT SUPPORTED, 3 of 8).
- Protocol 005 forecast test: DATA/IMPLEMENTATION GATE (amendment 005a).
- Protocol 005b: frozen. It is a revised rule, not an untouched one.
- rec24 inputs received at or before T_b are development-only.
- The recorder keeps its original end time, 2026-11-16T05:18:29Z, with no restart and no extension.

## Freeze and cutoff record (UTC, 2026-11-15)
| Item | Time | Record |
|---|---|---|
| Protocol 005 | 04:49:25 | `protocol-005.frozen` |
| 005 analysis code | 05:18:21 | `protocol-005-analysis.frozen` |
| rec24 start | 05:18:29 | raw config record |
| Amendment 005a, protocol 005b, cutoff T_b | 05:38:08 | `protocol-005b.frozen` |
| 005b analysis code | 05:44:34 | `protocol-005b-analysis.frozen` |
| Amendment 005c, this register, replay and entry-point check | see `protocol-005c.frozen` | `protocol-005c.frozen` |

Admissible 005b observations cannot begin before the first DEX poll received after T_b, scheduled about 07:19:29Z. Evaluation needs 4 more hours.

## DEX flow (GeckoTerminal) — completeness UNKNOWN; inputs are provider-conditional observed-feed flow
Primary sources: the public API spec (`api.geckoterminal.com/docs/v2/swagger.json`, version 20230203), CoinGecko's keyless-API page, and the CoinGecko API Terms.
- **Endpoint semantics (VERIFIED from the spec).** "Past 24 Hour Trades by Pool Address": "the last 300 trades in the past 24 hours".
  - `trade_volume_in_usd_greater_than` filters by USD size.
  - `include_anomalous` defaults to false, so trades GeckoTerminal flags as anomalous are excluded. The recorder did not set it.
  - The spec recommends the header `Accept: application/json;version=20230203`. The recorder did not send it, so responses are the provider's default version.
- **Freshness (PROVIDER-CONDITIONAL).**
  - The spec says endpoints are "cached for 1 minute".
  - It says data are "updated as fast as 2-3 seconds after a transaction is confirmed … subject to the network's availability".
  - That is a best case, not a guarantee. 005b's 5-minute margin (coverage up to poll receipt minus 5 min) is an assumption, not proof that indexing was complete by then.
- **Completeness (UNKNOWN).**
  - The terms disclaim any warranty that data are "timely … accurate … omission-free".
  - Fewer than 300 returned trades, or zero, means only that the feed returned that many non-anomalous trades of at least $1k. It does not prove complete activity over 24 hours.
  - A zero d_lag is an observed-feed zero, not a verified absence of selling. A failed poll stays missing, never zero.
- **Scope.** Only 5 recorded pools and only trades of at least $1k are covered. Pools GeckoTerminal does not index, routes such as Sanctum Infinity, order books and smaller trades are all outside the feed.
  - d_lag is therefore causal observed-feed net LST flow in those pools.
  - It is not all selling, not sell-side intent, and not redemptions.
- **Late indexing (to be measured, timestamps only).** A trade first seen in a later poll although its block time lies inside an earlier poll's coverage counts as late-indexed. `replay_005b.py` reports this count. So far it is 0, because only one rec24 poll exists.
- **Provider guidance (flag for Thomas).**
  - The keyless API allows "about 5 calls per minute" (the spec says about 10). Keyless endpoints are "not recommended for production" and "not suitable for … scheduled polling".
  - Attribution ("Powered by CoinGecko") is required when data are displayed.
  - The terms "do not encourage caching or storage of Data".
  - The recorder makes 5 calls per poll, at least 4 s apart, every 120 minutes (about 65 a day), with 0 HTTP 429 so far. Raw responses stay local. Continuing is Thomas's call.

## Pool state
- **Supply delta (f60, Y_flow) — QUALIFIED.** It is the net change in LST supply, that is, mints minus burns. That includes deposits, both kinds of withdrawal and manager-fee mints at epoch updates. It is not identified redemptions and not identified selling.
- **Reserve (Res, rc, rs) — QUALIFIED.** Res is the reserve stake account's lamport balance. It is not executable instant-exit capacity, which is lower or unavailable because:
  - `withdraw_sol` must leave the account rent-exempt;
  - it pays the SOL withdrawal fee;
  - it needs the pool to be updated for the current epoch;
  - it may require a fork-specific `sol_withdraw_authority`, which the analysis checks per sample;
  - stake lockups and custodians can apply;
  - other users compete for the same reserve.
- **Redemption rate R = total_lamports/pool_token_supply — QUALIFIED.** It is accounting NAV per token, not a tradable price or a guaranteed redemption value. It is stale until the epoch update runs, and the accrual adjustment assumes rewards accrue linearly within the epoch.

## Quotes and time
- **Quotes — QUALIFIED.**
  - Jupiter lite-api quotes are sequential, not simultaneous; they are not fills.
  - They exclude network and priority fees, and routes can change between quotes.
  - rt is a sequential-quote round trip, and a negative rt is not arbitrage.
  - The 24h cost distribution is not a stress distribution.
- **Clocks — VERIFIED (pilot).** The local Mac clock is within about 1 s of chain block time (median). Prediction time is quote receipt time, 3–34 s after the nominal cycle stamp.

## Statistics
- **Bootstrap dependence — QUALIFIED.** Hourly blocks contain 60-minute targets that overlap into the next block. The frozen 005b CI is descriptive. Amendment 005c adds a conservative check that can only downgrade the result.
- **Power — QUALIFIED.** A 24h window is weakly powered (`power_check/`); INCOMPLETE is the likely outcome.

## Code and entry points
- **`--tb` is caller-supplied** and `analysis_005b.py` does not enforce it. The frozen script is unchanged on purpose. `final_check_005b.py` reads T_b from `protocol-005b.frozen`, verifies every frozen hash and prints the exact final command. It runs that command only after the recorder's end.
- **`causality_check/nonanticipation.py` writes perturbed copies** (`raw/<instance>-pert/`) into the study it is pointed at. It is a synthetic-fixture test, not a raw-data verifier, and it was never run on this study: no `-pert` folder exists here. The read-only raw-data verifier is `replay_005b.py` (`--timestamps-only` before the end of the window).
- **The scheduled final-analysis task** still contains the old protocol-005 commands, because its update was not approved. Those commands must not be used for decisions. The final run follows amendments 005a and 005c and protocol 005b via `final_check_005b.py`.
