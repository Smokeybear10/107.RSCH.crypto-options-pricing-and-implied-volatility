# Pilot report — protocol 005 (data quality only)

Instance `pilot-20261115T0456Z`, 2026-11-15 04:56:47–05:16:47Z (20 minutes), 102 records, 101 requests, 0 failures.
Raw data: `raw/pilot-20261115T0456Z/` (2 segments, sha256-verified on export, ingest and on the Mac). Gate output: `pilot-check-005.json`.
No discount, move or flow value was computed for this report. Pilot data are excluded from the test.

| Gate | Result | Evidence |
|---|---|---|
| P1 state | PASS | 20 of 20 scheduled samples valid; 0 failures across owner, mint, token-program, reserve, mint-supply and slot-order checks |
| P2 quotes | PASS | 48 of 48 valid; no HTTP 429 on any stream; minimum Jupiter spacing 3,006 ms |
| P3 DEX (non-core) | PASS | 5 of 5 GeckoTerminal polls parsed; the DEX stream stays in the 24h run |
| P4 clock | PASS | 2 calibrations; median local-vs-chain offset 1.05 s |
| P5 duplicate guard | PASS | a second start during the pilot was refused ("instance … alive") |
| P6 export chain | PASS | export decoded, sha256-checked, committed to the Mac and re-verified there (gzip and raw hashes) |
| P7 projection | PASS | 24h projection: about 21.7 MB received (cap 150 MB); RPC 3,216 of 4,800, Jupiter 3,456 of 3,700, Coinbase 288 of 320, GeckoTerminal 65 of 90 |
| P8 unit sanity | PASS | 24 bid/ask pairs, none at or beyond ±500 bps |

All core gates passed on the first pilot and no mechanical fix was needed. The 24h instance starts with the same code.
