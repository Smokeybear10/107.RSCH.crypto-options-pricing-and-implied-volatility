# Probe 011-P3: the fee of each JitoSOL/SOL pool, read from the chain (feasibility only)

**Why.** Probe 011-P2 (record `cfd6f2ac…`) found 1 qualifying pool, and study 011 needs at least 2. An Orca and a Meteora pool failed only because GeckoTerminal writes no fee tier in their names. P3 is a pre-data revision of one thing, the source of the fee. No price inside the study window has been requested or seen.

**What stays the same:**
- The tokens are JitoSOL and wSOL, and the pool was created on or before 2026-06-01.
- `reserve_in_usd` is at least $1M, as recorded by P2 on 2026-12-02.
- The fee is at most 0.05%.
- The first 3 pools in GeckoTerminal's order are taken, and at least 2 are needed.

**Candidates.** They come from P2's record, which is pinned by sha256: every pool P2 accepted, or rejected only for its fee. There are three, in this order:
1. Orca `Hp53XEtt…`
2. Meteora `ERgpKaq5…`
3. Raydium `2uoKbPEi…`

**What it does.** At most 12 keyless JSON-RPC reads to `https://api.mainnet-beta.solana.com`, 3 s apart, with no retries and no redirects. The expected number is 8 or 9. Each read names a byte range (`dataSlice`), so the server returns only the account type, the mints and the fee settings. The bytes that hold a price, tick, active bin, liquidity, reserve or volume are never requested.

**Fee rule per program:**
- **Orca Whirlpool:** `fee_rate`. An adaptive-fee pool is ineligible.
- **Raydium CLMM:** `trade_fee_rate` of the pool's config. A dynamic-fee pool is ineligible.
- **Meteora DAMM v1:** `trade_fee_numerator / trade_fee_denominator`.
- **Meteora DLMM:** the maximum total fee (base plus the largest possible variable fee), because its fee moves with volatility.

**Decision:**
- `SELECTED`: at least 2 pools qualify.
- `DATA_GATE`: fewer than 2 qualify. Study 011 stops there.
- `INCOMPLETE`: any candidate's fee could not be read, or the Raydium fee on the chain differs from the 0.01% in its name. Nothing is selected.

**Run (attended, once):**
```
cd "$HOME/Local Files/Projects/Research/sol-research-staging-20261115/data/sol-jitosol-dex-gap-20261201/probe-011-P3" && shasum -a 256 -c probe-011-P3.sha256 && python3 -B -I probe_jitosol_fees_011_p3.py probe-011-P3-001.json
```

**Limits:**
- The fees are today's. A pool's owner can change a fee, and P3 does not show what it was during the window. P2's name-based fees had the same limit.
- P2 checked the candle history only for the Raydium pool. P3 requests no candles, so the history of the other two is unchecked until the capture, where gate B covers it.

**Testing.** `test_probe_011_p3.py` runs the probe against a fake server on 127.0.0.1. It covers:
- the fee rules, the 0.05% boundary, the selection order and the three decisions;
- every request failing in turn (429, 500, bad JSON, RPC error, redirect);
- that no requested byte range touches a price, liquidity or volume field.

The byte offsets come from the published sources: `orca-so/whirlpools`, `raydium-io/raydium-clmm`, `MeteoraAg/dlmm-sdk` and `MeteoraAg/damm-v1-sdk`, read on 2026-12-02.
