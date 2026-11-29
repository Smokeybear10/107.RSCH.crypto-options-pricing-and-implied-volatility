# Protocol 005b — causal lagged-flow test of LST discount dynamics (a revised rule, not an untouched one)

Frozen before any 005 or 005b outcome was computed. It uses the rec24 recorder already running (`rec24-20261115T0518Z`, ends 2026-11-16T05:18:29Z), with its cadence, guards and quote sizes unchanged. Timing follows amendment 005a (rules A1–A6). The test sample is only observations whose inputs were all received after this protocol's freeze time T_b (in `protocol-005b.frozen`). Earlier rec24 data are development-only.

## Why a new test
Under amendment 005a, the exact trailing-60-min DEX flow d60 of protocol 005 is never known at prediction time with 120-minute polling. Protocol 005 is therefore a DATA/IMPLEMENTATION GATE.

005b asks the same economic question with a DEX flow that is genuinely available, a lagged window that ends at the latest poll. It is a new, post-design rule: designed after the pilot, after the timestamp-only audit of the rec24 prefix, and after synthetic tests, but before any rec24 discount or flow outcome was computed.

## Hypothesis (unchanged from H5)
Observed selling that exceeds the LST pool's liquid reserve widens the accrual-adjusted discount, which then narrows. So pool state (reserve against selling) predicts the next hour's discount change and redemptions beyond the current discount level and recent flow. The time-to-epoch-boundary component remains INCOMPLETE: there is no boundary in the window.

## Variables (per LST i, quote cycle c; bps unless noted)
- **Prediction time** τ: the later receipt of the $1k buy and sell quotes at (c, i) (A1).
- **Quote values** at τ:
  - m*_1k is defined as in 005 §8, using the state last known at τ (A2);
  - rt_1k = ask − bid;
  - Δm* = m*_1k(c) − m*_1k(c − 12).
- **f60**: 1e4·(supply(S(τ)) − supply(S(τ − 60 min)))·R/TVL, with both states last known as of their reference times (A2).
- **d_lag (new; replaces the unavailable d60, which stays recorded as missing).** For each recorded pool of LST i:
  - take the latest poll received at or before τ, at receipt p_pool;
  - set E_i = min over the LST's pools of (p_pool − 5 min), and use the window W = (E_i − 60 min, E_i];
  - d_lag = 1e4·D_lag/TVL, where D_lag = net LST sold (positive) in W, counting only trades first seen at or before τ, converted at R in SOL.
  - It is available only if every pool's polls received by τ cover W (A3), and every pool's latest poll was received within the previous 125 minutes. Otherwise it is missing.
  - The window's age A = τ − E_i is recorded.
- **Reserve and selling state** (state as of τ):
  - SP_lag = max(−F60, D_lag) in SOL;
  - rc = ln(1 + Res/S10_SOL);
  - rs_lag = SP_lag/(Res + S10_SOL).
- **Targets:**
  - Y_disc = m*_1k(c + 12) − m*_1k(c);
  - Y_flow = 1e4·(supply(S(τ(c + 12))) − supply(S(τ)))·R/TVL.
  - Both need A6 alignment. Each label is known at τ(c + 12, i) (A4).
- **Admissible observation:** τ > T_b; every input (both quote pairs, both states, every poll used) received after T_b; nothing missing.

## Models and evaluation (005 §9 structure; d_lag replaces d60)
- Pooled OLS with LST intercepts. Regressors with zero training variance are dropped, and the drops are recorded.
  - B_disc: m*_1k, Δm*, f60, d_lag.
  - A_disc: B_disc + rc + rs_lag.
  - B_flow: f60, d_lag, m*_1k.
  - A_flow: B_flow + rc + rs_lag.
- Sequential evaluation:
  - Evaluate observations with τ at least 4 h after the first admissible observation.
  - At each prediction, fit on admissible observations whose labels were known strictly before τ (A4).
  - IR = 1 − Σe_A²/Σe_B².
  - d = e_B² − e_A².
  - Non-overlapping 60-minute blocks by cycle index; block bootstrap of mean d (B = 10,000, mulberry32 seed 20261120).

## Decision (005 §10 order and thresholds, unchanged; every number is reported)
1. **STOP-DATA:** fewer than 2 LSTs are complete. Complete means:
   - ≥ 90% of the scheduled quote cycles after T_b have a valid $1k pair;
   - no gap over 30 minutes;
   - ≥ 95% of the scheduled state samples after T_b are valid.
2. **STOP-ECON:** for every complete LST, at both sizes, P90(|Y_disc,s|) < median(rt_s), over admissible observations.
3. **INCOMPLETE:**
   - fewer than 20 independent selling episodes, or episodes in fewer than 2 LSTs. An episode starts when SP_lag ≥ max(S10_SOL, Res), with 180 minutes per LST between starts; starts within 60 minutes across LSTs merge.
   - or fewer than 16 complete evaluation blocks (≥ 10 of 12 cycles evaluated for ≥ 2 LSTs).
4. **SUPPORTED** only if all hold; otherwise NOT SUPPORTED:
   - IR_disc ≥ 0.10;
   - bootstrap 95% lower bound > 0;
   - IR > 0 in both halves;
   - IR > 0 for ≥ 2 LSTs;
   - mean of |Ŷ_A| − median rt_1k over the top decile > 0.

The flow target is mechanism evidence only.

Even SUPPORTED would mean statistical predictability in one window of under a day, nothing more. Any PnL needs a longer prospective recording under $1k and $10k cash and inventory limits.

## Descriptive only
- the d_lag age distribution;
- trades indexed late (first seen in a later poll although their block time fell inside an earlier poll's coverage);
- the gaps between prediction and nominal time;
- the 005 descriptive list (§11), computed under A1–A6.

## Process
- The analysis code is frozen by sha256 before any outcome is computed.
- It is tested on synthetic data that contain deliberate leaks:
  - a future DEX trade;
  - a future state;
  - a label not yet received.
- It must show no gain from those leaks.
- Results are reported under the name 005b, never as 005 and never as untouched.
