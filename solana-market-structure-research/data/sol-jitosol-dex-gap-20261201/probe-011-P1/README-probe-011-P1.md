# Probe 011-P1: JitoSOL/SOL pools and free hourly history (feasibility only)

**Study idea (011, not yet pre-registered).** Does JitoSOL ever trade on Solana DEXs far enough below (or above) its exact stake-pool value, for long enough, that a $1k–$10k account could buy it and redeem it through Jito's delayed unstake (0.1% fee, up to one epoch) without racing anyone? Fair value would come from Jito's public Kobe `jitosol_sol_ratio`; DEX prices from GeckoTerminal's keyless hourly candles.

**What this probe answers before anything is frozen:**
1. Which JitoSOL/wSOL pools GeckoTerminal ranks highest and whether they existed by 2026-06-01.
2. Whether keyless hourly candles reach back to the planned window start (2026-06-15) and stop before 6 months (2026-05-25 test).
3. Whether `currency=token&token=<JitoSOL mint>` gives SOL per JitoSOL (a true/false flag: every close in [1.0, 2.0]).

**What it keeps:** statuses, byte counts, pool identifiers and creation times, candle counts and candle start times, and that one flag. It never stores or prints a price, volume or liquidity figure, so nothing it writes is outcome data. At most 6 GETs, 15 s apart, to `api.geckoterminal.com`. No account or key. Redirects are not followed.

**Planned window, recorded here before any price is seen:** 2026-06-15T00:00Z to 2026-11-14T00:00Z. It ends before 2026-11-14 because earlier work saw JitoSOL market data from the evening of 2026-11-14 onward (protocol 005's probe trades response and 2026-11-15 quote recordings, none used to compute a discount).

**Run (attended, once):**
```
cd "$HOME/Local Files/Projects/Research/sol-research-staging-20261115/data/sol-jitosol-dex-gap-20261201/probe-011-P1" && shasum -a 256 -c probe-011-P1.sha256 && python3 -B -I probe_jitosol_pools_011.py probe-011-P1-001.json
```

Tested offline against a fake server: the selection rule, the six-request plan, the redirect refusal and the absence of any price, volume or liquidity string in the output and printout.

Data source: GeckoTerminal (CoinGecko) keyless public API, used for non-commercial research with attribution.
