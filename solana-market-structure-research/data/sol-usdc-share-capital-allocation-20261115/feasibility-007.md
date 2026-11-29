# Protocol 007 feasibility: Solana's share of USDC supply → SOL appreciation: DATA GATE (no retrieval)

## Status
- **Protocol ID:** 007 (unused; 001–006 are taken).
- **Stopped before any data request.** The study stopped at the source and measurement gate:
  - zero data GETs;
  - no price, return, threshold, coefficient or PnL computed;
  - nothing frozen, because no consistently defined predictor exists to freeze a test on.
- **Not a finding about the mechanism.** This is a measurement gate, not evidence that the mechanism is absent. It is also not a claim of novelty or profit.

## Hypothesis, who would pay, and rival explanations
- **Hypothesis.** Growth in Solana's share of globally outstanding Circle-issued USDC predicts SOL appreciation over the next 7 days, beyond momentum and market effects.
  - Starting specification: the trailing 7-day change in that share, available with a fixed 2-day lag.
- **Who would pay.** Suppose dollar liquidity moved onto Solana is deployed into SOL and Solana assets gradually, over days. Then the payers are:
  - later buyers who absorb that flow's price impact;
  - holders who sell SOL to the flow before it completes.
  
  A long rule would front-run slow capital deployment.
- **Rival explanations: share growth that is not SOL buying.**
  1. **Issuer treasury inventory.** USDC may be minted into issuer or partner reserve wallets ahead of demand. DefiLlama tracks "unreleased" reserve wallets through an address list whose completeness and history are unknown.
  2. **Bridge and CCTP transfers.** Burn-and-mint moves between chains by market makers, arbitrageurs or exchanges are inventory rebalancing, not directional demand.
  3. **Exchange custody.** Centralized-exchange hot wallets on Solana may be rebalanced.
  4. **Accounting and methodology changes.** An aggregator may add or remove chains, bridged categories or reserve addresses and backfill history.
  5. **Price-responsive issuance.** USDC may follow past SOL rallies (reverse causality), so a lagged SOL momentum baseline would be needed.
  6. **Common crypto beta and denominator effects.** The share also rises when other chains' supply falls.
  7. **Unrelated uses.** Yield and incentive programs, payments and real-world-asset settlement may have nothing to do with SOL demand.
- **Supply is not buying.** Supply capacity is not proof of customer buying, venue balances or deployed capital.

## The measurement that would have to be defined
- **Numerator.** Native, Circle-issued USDC on Solana (mint `EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v`, from Circle's contract-address page), circulating.
  - Excludes issuer reserve wallets.
  - Excludes every bridged or wrapped USDC representation.
- **Denominator.** Circle-issued native USDC circulating across all chains, with bridged representations excluded (no double counting) and issuer reserves excluded.
- **Units and timing.** USDC tokens, on UTC daily boundaries. Each value must be as known on its date (point-in-time), with a known publication lag.
- **Constituents.** The chain set and reserve-address lists must be as known at the time, with a documented revision and backfill policy.

## Source review (primary documentation only; no data request)
| Source | What it offers | Gate |
|---|---|---|
| Circle `GET /v1/stablecoins` (issuer; developers.circle.com) | Current per-chain circulating amounts, net of secondary-market burns, with each chain's `updateDate`. No date parameters. Rate limit 1 call per minute per IP. The docs conflict on whether auth is required | **No history: FAIL** for a historical test |
| Circle transparency page | Monthly attestation PDFs and weekly reserve disclosures, both aggregate. No per-chain history. "In circulation" is undefined there, and issuer-held supply is not addressed | **No per-chain history: FAIL** |
| Circle USDC contract addresses | The Solana mint above. The native vs bridged distinction is stated only for X Layer | Partial |
| DefiLlama free API docs (`api.llama.fi`, no key) | `/stablecoincharts/{chain}?stablecoin=`, `/stablecoincharts/all?stablecoin=` and `/stablecoin/{id}` give full daily history. Per-chain charts are documented as `{date, totalCirculating}` only. No date-range parameters | Methodology, units, timestamps, native/bridged netting, global aggregation, constituent changes and revision/backfill policy are **all undocumented: FAIL (definition)** |
| DefiLlama `peggedassets-server` (GitHub source) | README: `minted` = issued on that chain (not bridged); `unreleased` = reserve wallet, never circulating; adapters are evaluated at historical timestamps and blocks. USDC adapter: Solana = native minted plus bridged-from Ethereum, BSC, Polygon, Avalanche, Celo and Fantom categories; unreleased comes from an address list | Server-side netting and global aggregation are not visible. The address-list `config.ts` page could not be read (GitHub rate-limited twice): **UNRESOLVED** |

- **No point-in-time history exists.** None of these sources provides vintage (as-of) data.
- **The DefiLlama history is reconstructed.** It comes from evaluating current adapters at historical blocks. That makes it a current, revised reconstruction: address-list and methodology changes apply retroactively.
- **The lag can't be checked.** The 2-day availability lag cannot be verified.

## Durable export (root's critical requirement)
- **Fixture test passed** (`export-path-fixture/`). A synthetic 2,066-byte body went from browser page to saved file to the Mac with an identical sha256 (`12cabbb9…`).
  - Its canonical aligned table (header `date_utc,unix,value,missing`) reproduced on the Mac's Linux VM (Python 3.10.12) and in the container (Python 3.13.18): digest `d396723e…`.
  - The page was closed only after read-back.
- **Capacity is too small for the real bodies.** Every byte on this route passes through my own output, so only small bodies are practical; protocol 006's 45,556-byte export was the practical upper range.
  - The DefiLlama history endpoints have no date-range parameters. Using the documented minimal row shape over about 6 years, each body is **at least ~150 KB** (estimated, not measured; measuring needs a request), and two are needed.
  - So durable raw-body export through this route is unavailable at the required size, and the rule says to stop before retrieval.
- **No local BTC series.** There is no local daily or hourly BTC series (the old Codex folder is absent), so baselines would need new requests. Not attempted.
- **SOL prices are exposed.** The local Coinbase SOL-USD hourly series (2021-12 … 2026-11-15) exists, but its outcomes were used in protocols 001–006.

## Decision
**DATA GATE (measurement and durable export).**
- The specified predictor cannot be defined consistently, as a point-in-time native Solana share of globally outstanding Circle-issued USDC, from documented no-cost sources.
- The only historical feed cannot be durably saved by this route.
- No variable, asset or source was swapped in, and nothing was tested.

## What could change this (root's decision; not done)
- **A documented point-in-time source.** For example, a forward collection of issuer per-chain snapshots. That would be a future forward study; collectors are not allowed in this job, and it would take months to accumulate.
- **On-chain reconstruction.** Native USDC mint and burn on Solana and on every USDC chain, rebuilt from an archive with documented completeness. No qualified no-cost archive is known; CryptoHouse's history semantics are unqualified.
- **Explicitly exploratory only.** DefiLlama's current revised history, retrieved and durably saved by a route that can store about 1 MB bodies (such as root's native route), with every methodology gap above disclosed as unresolved. That would still not be point-in-time or a clean test.
