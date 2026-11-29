# Amendment 005c — conservative dependence sensitivity (prospective; 005b is preserved unchanged)

Written and frozen before any 005b outcome (discount, move, flow target, residual) was computed for rec24. It changes no 005b variable, threshold, model or decision rule, and adds no new data.

## Why
005b's block bootstrap resamples non-overlapping 60-minute blocks of evaluation cycles. Each observation's target spans the next 60 minutes, so an observation near the end of a block shares part of its target window with observations in the following block. The blocks are therefore not independent, and the frozen 005b CI is likely too narrow.

**The frozen 005b CI (and the gate that uses it) is reported as computed, but labelled descriptive.**

## Sensitivity rule (005c)
Applies to the 005b primary evaluation (Y_disc, $1k, 60 min), using exactly 005b's evaluated observations and their out-of-sample squared errors.
1. **Thinned sample.** Keep only evaluated observations at cycles c with (c − c_first_evaluated) mod 12 = 0. That leaves one per LST per hour, and their 60-minute targets do not overlap.
2. **Hourly series.** For each kept hour, d_h is the mean over LSTs of d = e_B² − e_A². Hours with fewer than 2 LSTs are dropped.
3. **IR_thin** = 1 − Σe_A²/Σe_B² over the kept observations.
4. **CI.** A circular block bootstrap over the hourly series in time order: 3-hour blocks, B = 10,000, mulberry32 seed 20261121, percentile 95% interval of the mean of d_h.
5. **Halves.** IR_thin over the first ⌊n/2⌋ kept hours and over the rest.
6. **Dependence-robust** only if IR_thin ≥ 0.10, the CI lower bound is above 0 and both halves are above 0.

## How it is used
- The 005b decision is computed and reported exactly as frozen.
- 005c can only qualify it. A 005b SUPPORTED becomes "SUPPORTED (005b, descriptive CI) — NOT DEPENDENCE-ROBUST (005c)" unless the 005c rule holds.
- 005c never upgrades STOP-DATA, STOP-ECON, INCOMPLETE or NOT SUPPORTED, and it cannot rescue a failed 005b gate.
- The same statistics are reported for the flow target, as descriptive only.
- It is implemented in `replay_005b.py` (`sensitivity_005c`). The frozen `analysis_005b.py` is not modified.
- Any further statistical change needs another prospective amendment.
