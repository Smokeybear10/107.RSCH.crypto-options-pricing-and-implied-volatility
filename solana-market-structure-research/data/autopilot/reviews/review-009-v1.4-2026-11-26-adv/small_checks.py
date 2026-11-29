"""Notes N1-N3 of the v1.4 review, each shown on the frozen code (synthetic data only).
 (a) N: a non-finite number (NaN) in a SOL-perp candidate's copied fields (here short_initial_margin) is accepted by
     json.loads, written by the capture into the Phase-2 plan, and then crashes analyze in gate A (canonical() refuses NaN),
     instead of giving a gate-A or US problem (section 6.A: 'never a crash').
 (b) N: the venue reference documents short_initial_margin as an int32 'in basis points' (example 5000 = 50%); venue_margin()
     reads 5000 as unknown (replay skipped) and a value of 1-100 bps as 1-100 percent.
 (c) N: section 3 says gate B fails permanently 'if Kobe's history starts after 2022-11-26'; it fails only when no Kobe entry is
     dated in [2022-11-26, 2022-12-01 00:00]: a history starting 2022-11-29 passes.
usage: python3 -B -I small_checks.py WORK OUT.json"""
import json, os, shutil, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import harness as H
T, kt, DAY = H.T, H.kt, H.DAY
work, outp = sys.argv[1], sys.argv[2]
os.makedirs(work)
out = {}
# (a) NaN in the instruments body
w = T.base_world('nan_margin', instruments=[T.BTC_PERP, T.SOL_DATED, dict(T.SOL_PERP, short_initial_margin=float('nan'))])
root, pdir = T.build_root(w, work, H.COPY)
code, exc = H.capture(w, root, pdir)
plan2_text = open(os.path.join(root, T.STUDY, T.CAPTURE_NAME, 'plan2-001', 'phase2-request-plan-009.json')).read()
try:
    res, o, pm = T.run_analyze(root, pdir, w)
    out['a_nan_in_instruments'] = {'capture_exit': code, 'plan2_contains_NaN': 'NaN' in plan2_text, 'analyze': 'returned', 'decision': res['decision']}
except Exception as e:
    out['a_nan_in_instruments'] = {'capture_exit': code, 'plan2_contains_NaN': 'NaN' in plan2_text, 'analyze': 'CRASHED',
                                   'exception': '%s: %s' % (type(e).__name__, str(e)[:120])}
print('a', json.dumps(out['a_nan_in_instruments']), flush=True)
shutil.rmtree(root, ignore_errors=True)
# (b) venue margin reading
pm = T.load(os.path.join(H.COPY, 'p009.py'), 'p009_small')
out['b_venue_margin'] = {repr(v): pm.venue_margin(v) for v in (5000, 2500, 50, 100, '0.4')}
out['b_venue_margin']['documented_unit'] = 'basis points (docs.cdp.coinbase.com ... get-instrument-details: "Initial margin requirement for short positions in basis points", example 5000)'
print('b', json.dumps(out['b_venue_margin']), flush=True)
# (c) Kobe history starting 2022-11-29 22:55
w = T.base_world('kobe_late_start')
w['ratio'] = [(t, v) for t, v in w['ratio'] if t >= kt(2022, 11, 29)]
root, pdir = T.build_root(w, work, H.COPY)
code, exc = H.capture(w, root, pdir)
res, o, pm2 = T.run_analyze(root, pdir, w)
out['c_kobe_history_from_2022_11_29'] = {'first_entry': T.iso(w['ratio'][0][0]), 'capture_exit': code, 'gate_B': res['gates']['B']['pass'],
                                         'gate_B_problems': res['gates']['B']['problems'][:3], 'decision': res['decision'][:60]}
print('c', json.dumps(out['c_kobe_history_from_2022_11_29']), flush=True)
shutil.rmtree(root, ignore_errors=True)
json.dump(out, open(outp, 'x'), indent=1, sort_keys=True)
shutil.rmtree(work, ignore_errors=True)
