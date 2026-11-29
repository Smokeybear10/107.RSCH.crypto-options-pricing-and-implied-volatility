# Causality checks for amendment 005a / protocol 005b (synthetic data only; never mixed with study data)

The generators copy real pilot record templates and use the recorder's real timing: state every minute, quotes every 5 minutes in the real order, DEX polls every 120 minutes starting 60 s after start.
Usage: `python3 gen_trap_pure.py <pilot seg-0000.ndjson.gz> <out_study> rec24-pure-leak leak 0.3`, then
`python3 -I nonanticipation.py <out_study> rec24-pure-leak` and `python3 -I nonanticipation_frozen.py <out_study> rec24-pure-leak`.

## Future-perturbation invariance (the decisive test)
Every response received after X = start + 12 h is perturbed: quote amounts ±0.2%, DEX trade amounts ×0.1–10, reserve balances ×0–3. Everything dated before X must then be unchanged.
- `analysis_005b.py` passes. Of 430 observations with prediction time before X, 0 change in any feature. Of 250 predictions before X, 0 change. All 398 later predictions change.
- The frozen `analysis_005.py` fails. Of 396 rows at least 1 h before X, 301 change their DEX features (d60, SP, rs). This is the leak described in amendment 005a.

## Planted-signal traps (IR of the augmented over the baseline model, $1k, 60 min)
| Data | Frozen 005 | 005b |
|---|---|---|
| Lagged control (effect driven by the causally available lagged DEX window) | 0.318 | 0.982 (CI of mean d [2.20, 22.20]; both halves ~0.95–0.99; all 3 LSTs) |
| Pure leak (effect driven only by trades after the latest poll's coverage, unknown at prediction time) | 0.555 (CI [0.37, 3.04]) | 0.144 (CI [−0.004, 1.43]) |
| Null | −0.018 | −0.021 |

On the pure-leak data, 005b's remaining 0.144 comes from information that really was available: later polls reveal the past selling that drives the planted reversal of the current discount. The invariance test above shows that 005b uses nothing received after its prediction time. The frozen code's gain comes from data received up to two hours late.
