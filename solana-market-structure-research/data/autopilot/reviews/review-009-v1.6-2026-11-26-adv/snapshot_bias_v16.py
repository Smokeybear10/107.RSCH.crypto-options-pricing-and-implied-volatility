"""F1 (new): the v1.6 F2 repair covers an 'unverifiable' sign/unit check only. In the same region (a US premium so small that
C8 is false under every reading of the rate), a small systematic difference between the captured snapshot premium and the
hourly TWAP premium the venue uses (a 'snapshot bias' of a fraction of a basis point) makes the level check informative and
failing (mean rate / mean premium/24 outside [0.5, 2]). The verdict is then 'failed', which is a US-gate problem, so C8 and C9
are unresolved and a result that is NOT SUPPORTED under every reading becomes INCOMPLETE. v1.4's section 11 disclosed this
("fails closed on a small snapshot bias when the mean premium is tiny"); v1.6's section 11 no longer does.
Worlds: the frozen 'pass' world with US funding var_rate(L) (mean L per hour, C8 false in the fixture world) and marks built by
the fixture's 'noisy' mode with the snapshot noise set to 0 (exact) or the fixture's +-6 bp, plus a constant bias b added to
premium/24 at each snapshot (b is given below in rate units and in bp of premium). Real capture_009.py on the frozen fake
network, real p009.py analyze. Synthetic data only.  usage: python3 -B -I snapshot_bias.py WORK OUT.json"""
import json, os, shutil, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import harness as H
T = H.T
work, outp = sys.argv[1], sys.argv[2]
os.makedirs(work)
out = {}
N0, SN0 = T.NOISE, T.snap_noise
CASES = []
for L in (5e-7, 1.5e-6):
    for noise in (0.0, 2.5e-5):
        for b in (0.0, -0.4e-6, -0.8e-6, 0.6e-6, 1.6e-6):
            CASES.append((L, noise, b))
for L, noise, b in CASES:
    tag = 'L%.1e_noise%.1e_bias%+.1e' % (L, noise, b)
    T.NOISE = noise
    T.snap_noise = (lambda bb: (lambda t: SN0(t) + bb))(b)
    try:
        s, root, res = H.world(tag, work, cde_rate=T.var_rate(L), cde_mode='noisy')
    finally:
        T.NOISE, T.snap_noise = N0, SN0
    rd = (res['us'].get('readings') or {}).get('criteria') or {}
    row = {'L_rate_per_hour': L, 'mean_premium_bp': round(L * 24 * 1e4, 3), 'snapshot_noise_halfwidth_bp': round(noise * 24 * 1e4, 2),
           'bias_rate_units': b, 'bias_bp_of_premium': round(b * 24 * 1e4, 3),
           'verdict': s['verdict'], 'corr': s['us_corr'], 'beta': s['us_beta'], 'level_t': s['us_level_t'], 'level_ratio': s['us_level_ratio'],
           'us_gate': s['us_gate'], 'us_problems': s['us_problems'][:2],
           'C8': (s['criteria'] or {}).get('C8_us_venue_hurdle_and_funding'), 'C9': (s['criteria'] or {}).get('C9_us_10k_contracts'),
           'readings_C8_all_false': (all(v['C8_us_venue_hurdle_and_funding'] is False for v in rd.values()) if rd else None),
           'decision': s['decision'][:120]}
    # what C8 would be under the published rate (the gate is not consulted): replay the US S1 window from the result's own
    # numbers when the gate passed; otherwise rerun the same world with exact, unbiased marks for comparison (below)
    out[tag] = row
    print(tag, json.dumps(row), flush=True)
    shutil.rmtree(root, ignore_errors=True)
H.dump(out, outp)
shutil.rmtree(work, ignore_errors=True)
