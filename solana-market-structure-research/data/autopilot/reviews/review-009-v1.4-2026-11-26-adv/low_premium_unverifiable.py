"""F2: when the US premium is small, snapshot noise on the captured marks makes the sign/unit check 'unverifiable' (no
informative check), the US gate fails and C8/C9 become unresolved, so a result that is NOT SUPPORTED under every reading of
the rate (as published, sign-flipped, /100 for percent, /12 for a cumulative figure) is reported INCOMPLETE.
Worlds: the frozen 'pass' world with US funding var_rate(L) (constant daily mean L per hour) and the fixture's own noisy-mark
mode (snapshot noise uniform within +-N of premium/24 per event; the frozen fixtures use N = 2.5e-5, i.e. +-6 bp of premium).
For each (L, N): the real capture_009.py on the frozen fake network and the real p009.py analyze; the control is the same
world with exact marks (no noise), where the level check is exact. Synthetic data only.
usage: python3 -B -I low_premium_unverifiable.py WORK OUT.json"""
import json, os, shutil, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import harness as H
T = H.T
work, outp = sys.argv[1], sys.argv[2]
os.makedirs(work)
out = {}
N0 = T.NOISE
for L in (5e-7, 1.5e-6):
    for mode, N in (('exact', None), ('noisy', 2.5e-5), ('noisy', 6e-5)):
        tag = 'L_%.1e_%s_%s' % (L, mode, N)
        T.NOISE = N if N is not None else N0
        try:
            s, root = H.world(tag, work, cde_rate=T.var_rate(L), cde_mode='ok' if mode == 'exact' else 'noisy')
        finally:
            T.NOISE = N0
        res = json.load(open(os.path.join(root, 'out-%s' % tag, 'results.json')))
        pc = res['us'].get('premium_checks') or {}
        row = {'L_rate_per_hour': L, 'mean_premium_bp': L * 24 * 1e4, 'funding_on_notional_per_year': L * 8760,
               'snapshot_noise_halfwidth_bp_of_premium': None if N is None else N * 24 * 1e4,
               'us_gate': s['us_gate'], 'us_problems': s['us_problems'], 'corr': pc.get('corr'), 'level_t': pc.get('level_t'),
               'level_ratio': pc.get('level_ratio'), 'C8': (s['criteria'] or {}).get('C8_us_venue_hurdle_and_funding'),
               'C9': (s['criteria'] or {}).get('C9_us_10k_contracts'), 'us_S1_annualized_excess': s['us_S1_annualized_excess'],
               'decision': s['decision'][:160]}
        out[tag] = row
        print(tag, json.dumps(row), flush=True)
        shutil.rmtree(root, ignore_errors=True)
json.dump(out, open(outp, 'x'), indent=1, sort_keys=True)
shutil.rmtree(work, ignore_errors=True)
