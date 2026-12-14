# Probe 011-P2: JitoSOL/SOL pool selection and history depth (feasibility only)

**This probe supersedes 011-P1.** P1 was never run. A pre-freeze review of protocol 011 found two problems with it:
- P1 would have requested a few candles inside the study window.
- Its pool rule had no fee or liquidity floor, so a thin or high-fee pool could fake a gap (review findings F1 to F3).

P2 requests **no candle inside the window** (2026-06-15T00:00Z to 2026-11-14T00:00Z). The P1 files are kept unchanged.

**What it does.** At most 8 keyless GeckoTerminal GETs, 15 s apart:
1. **The JitoSOL token's pool list:** `GET /networks/solana/tokens/<JitoSOL>/pools?page=1`, in the order GeckoTerminal returns.
2. **Pool selection.** It takes the first 3 pools that meet all of these:
   - the tokens are JitoSOL and wSOL;
   - the pool was created on or before 2026-06-01;
   - the fee tier written in the pool name is at most 0.05%;
   - today's `reserve_in_usd` is at least $1M.
3. **For each selected pool:** 3 hourly candles ending just before the window (2026-06-14 21:00 to 23:00Z) and 3 just after it (2026-11-14 00:00 to 02:00Z).
4. **For the first pool:** 3 candles ending 2026-05-25. This checks whether history older than six months is refused.

**What it keeps:**
- for each listed pool: its identifiers, name, fee tier, creation time, today's liquidity and whether it qualifies;
- the attribute key names of the first pool;
- for candles: counts, start times, a count of candles inside the window (must be 0), and one true/false flag saying whether every close lies in [1.0, 2.0].

It never keeps or prints a price or a volume.

**Run (attended, once):**
```
cd "$HOME/Local Files/Projects/Research/sol-research-staging-20261115/data/sol-jitosol-dex-gap-20261201/probe-011-P2" && shasum -a 256 -c probe-011-P2.sha256 && python3 -B -I probe_jitosol_pools_011_p2.py probe-011-P2-001.json
```

**Testing:** run offline against a fake server. The tests checked:
- the selection rule (fee, liquidity, creation date, tokens, order);
- the 8-request plan;
- that no `before_timestamp` can return a window candle;
- that no price or volume appears in the output or the printout.

Data source: GeckoTerminal (CoinGecko) keyless public API, used for non-commercial research with attribution.
