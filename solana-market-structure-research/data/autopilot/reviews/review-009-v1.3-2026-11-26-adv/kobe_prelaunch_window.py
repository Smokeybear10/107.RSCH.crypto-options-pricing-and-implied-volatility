"""Note: the plan's first two Jito windows (2022-10-17 .. 2022-11-16) lie wholly before T0 - 5 days (2022-11-26), so nothing in
them is used, yet gate B and the capture's exit code require each to be HTTP 200 with a 'ratios' array. A pre-inception range
answered with an error (404 here) or with {"ratios": null} ends v1.3 (exit 1 / gate B, final). Frozen 'pass' world otherwise;
real capture_009.py on the frozen fake network, real p009.py analyze; synthetic only.
usage: python3 -B -I kobe_prelaunch_window.py WORK OUT.json"""
import json, os, shutil, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import harness as H
T = H.T
work, outp = sys.argv[1], sys.argv[2]
os.makedirs(work)
first = lambda b: '"start":"2022-10-17' in (b or b'').decode()
cases = {'window_000_404': lambda m, u, b, n: (404, b'{"error":"no data for range"}') if 'jitosol' in u and first(b) else None,
         'window_000_ratios_null': lambda m, u, b, n: (200, b'{"ratios":null}') if 'jitosol' in u and first(b) else None}
out = {}
for tag, f in cases.items():
    s, root = H.world(tag, work, faults=f)
    res = json.load(open(os.path.join(root, 'out-%s' % tag, 'results.json')))
    out[tag] = {'capture_exit': s['capture_exit'], 'gate_B': s['gate_B'], 'gate_B_problems': res['gates']['B']['problems'][:3],
                'decision': s['decision']}
    print(tag, json.dumps(out[tag]), flush=True)
    shutil.rmtree(root, ignore_errors=True)
json.dump(out, open(outp, 'x'), indent=1, sort_keys=True)
shutil.rmtree(work, ignore_errors=True)
