# Lead 1 — timing check and recomputation (adds to results-001 and addendum-001; changes neither)

**Timing reproduced from saved, timestamped full candles: PASSED.**

- Inputs (all in `raw/`, saved 2026-11-15): `trillium-boundaries.json` (sha256 `816a8e36…`, same file as the original study), `primary-candles-1h.csv` (X, role, hour start, OHLCV for the entry and 12-hour exit of all 511 boundary events, sha256 `22a3824c…`), `stakehistory-rpc-response.json` (the raw `getAccountInfo SysvarStakeHistory` response from PublicNode, slot 469541162, sha256 `ea186bab…`), plus the complete hourly file `../shared-coinbase-SOL-USD-1h/coinbase-SOL-USD-1h-2021-12-01_2026-11-15.csv`.
- For every one of the 511 events, recomputing B (Trillium min block time of epoch X+1) and h0 = ceil((B + 600)/3600)·3600 gives exactly the entry candle used; the exit candle is exactly h0 + 12 h. No event needed the missing-candle fallback. Every saved candle equals the complete hourly file at the same hour.
- Recomputed from the raw RPC response (U = deactivating/effective, trailing rank over the previous 60 boundaries ≥ 2/3, short h0 → h0+12h, 5 bps per side): 141 signals, 1 dropped (epoch 1085 had no boundary time yet), 140 trades. Mean net −23.1167 bps with log returns (results-001) and −26.8694 bps with exact arithmetic returns (addendum-001). Both match.
- Limits: prices are from one venue (Coinbase). The check confirms timing and arithmetic, not a second price source. Deactivating stake measures stake that could be sold, not actual selling.
- Code: `timing_check_001.py` (standard library only). Output: `timing-check-001-output.txt`.
