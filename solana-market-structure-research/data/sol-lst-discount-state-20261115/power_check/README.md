# Synthetic power check for protocol 005 (test data only; never mixed with study data)

Written 2026-11-15 before the 24h recording started. Each generator copies real pilot record templates
(`raw/pilot-20261115T0456Z/seg-0000.ndjson.gz`): the same state accounts, quote JSON and GeckoTerminal trade
objects, with synthetic supply, reserve, discount and trade paths over 24 hours.

Run (example): `python3 gen_syn_lagged.py <pilot seg-0000> <out_study> rec24-synG1 1.0`, then
`python3 -I ../analysis_005.py <out_study> rec24-synG1` and `python3 -I ../replay_005.py <out_study> rec24-synG1`.

| Synthetic design | Planted effect | IR (disc, $1k, 60 min) | Bootstrap 95% CI of mean d | Decision |
|---|---|---|---|---|
| Lagged selling raises later discount change | 1.0 | 0.220 (halves 0.219, 0.220) | [−0.226, 6.069] | INCOMPLETE (8 episodes) |
| Same, null | 0 | −0.007 | [−0.147, 0.161] | STOP-ECON |
| Contemporaneous selling shock (already in m*) | 1.0 | −0.111 | [−2.387, 0.485] | INCOMPLETE |
| Same, null | 0 | −0.055 | [−0.099, −0.003] | INCOMPLETE |
| Reserve shifts equilibrium, reserve random walk | 1.0 / 3.0 | 0.043 / 0.019 | [−0.135, 0.221] / [−0.809, 0.713] | INCOMPLETE |

What this shows:
- `analysis_005.py` and the independently written `replay_005.py` agreed to about 1e-13 on IR, the bootstrap CI, evaluation counts, episode counts and cost gates in every run.
- The pipeline finds a genuinely predictive state effect (IR about 0.22, stable across halves), and finds none under the null.
- A 24h sample is weakly powered. Even the detectable planted effect left the CI spanning zero, and the 20-episode minimum bound at 8 synthetic episodes. A real 24h result is therefore most likely INCOMPLETE, STOP-ECON or NOT SUPPORTED. Only a strong and stable effect could pass.
- Effects that show up immediately in the current discount, or that ride a random-walk state, are not forecastable beyond the baseline. That is the intended behaviour, not a bug.
