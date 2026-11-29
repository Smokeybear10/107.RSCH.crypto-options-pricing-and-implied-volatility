"""Lists the frozen fixture worlds whose analysis has readings (sign/unit verdict 'unverifiable' with the US gate passing), to
support restricting the reviewer-mutant scoring to those worlds. Runs the frozen suite() on the copy (synthetic only).
usage: python3 -B -I worlds_with_readings.py WORK OUT.json"""
import contextlib, io, json, os, shutil, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import harness as H
T = H.T
work, outp = sys.argv[1], sys.argv[2]
seen = {}
orig = T.run_world


def rw(w, work_, pdir_src, checks, cases):
    got = orig(w, work_, pdir_src, checks, cases)
    if got is not None:
        res = got[2]
        us = res.get('us') or {}
        seen[w['name']] = {'verdict': (us.get('premium_checks') or {}).get('verdict'), 'us_gate': (us.get('gate') or {}).get('pass'),
                           'has_readings': 'readings' in us}
    return got


T.run_world = rw
with contextlib.redirect_stdout(io.StringIO()):
    checks, cases = T.suite(H.COPY, work)
out = {'worlds': len(seen), 'with_readings': sorted(k for k, v in seen.items() if v['has_readings']),
       'unverifiable_any_gate': sorted(k for k, v in seen.items() if v['verdict'] == 'unverifiable'),
       'all_checks_pass': all(v is True for v in checks.values())}
print(json.dumps(out, indent=1))
H.dump(out, outp)
shutil.rmtree(work, ignore_errors=True)
