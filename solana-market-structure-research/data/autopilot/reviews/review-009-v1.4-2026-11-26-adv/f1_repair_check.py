"""F1, checking the proposed minimal repair on a patched COPY of p009.py (the frozen folder is not touched): a Phase-2 date
answered with anything but a 200 JSON array is read as a date with no events (counted, not a failed date, not a bad entry);
the per-day, monthly and overall coverage rules and the +-A fill then decide. Shows that (1) the non-trading-date answers that
gate v1.4 (200 null, empty 200 body, 204, 200 error object) then give the same result as the pass world, and (2) a TRADING
date answered the same way (2026-03-04, a Wednesday) is still gated by the day rule, so the repair does not fail open on a
lost trading date. Synthetic data only.  usage: python3 -B -I f1_repair_check.py WORK OUT.json"""
import json, os, shutil, sys, urllib.parse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import harness as H
T, kt = H.T, H.kt
work, outp = sys.argv[1], sys.argv[2]
os.makedirs(work)
patched = os.path.join(work, 'patched')
os.makedirs(patched)
for fn in ('p009.py', 'capture_009.py', 'capture-plan-009.json'):
    shutil.copyfile(os.path.join(H.COPY, fn), os.path.join(patched, fn))
src = open(os.path.join(patched, 'p009.py')).read()
edits = [
    ("            if body is None and r.get('status') in US_NO_SESSION_STATUSES and not r.get('error'):\n",
     "            try:\n                _arr = body is not None and isinstance(json.loads(body), list)\n            except ValueError:\n"
     "                _arr = False\n            if not _arr:\n"),
    ("        except ValueError:\n            bad += 1\n            continue\n        if not isinstance(arr, list):\n            bad += 1\n            continue\n",
     "        except ValueError:\n            continue\n        if not isinstance(arr, list):\n            continue\n"),
]
for old, new in edits:
    assert src.count(old) == 1, old
    src = src.replace(old, new)
open(os.path.join(patched, 'p009.py'), 'w').write(src)


def qdate(u):
    return urllib.parse.parse_qs(urllib.parse.urlsplit(u).query)['trading_session_date'][0]


def answer_on(pred, ans):
    return lambda m, u, b, n: ans if '/rest/funding-rate' in u and pred(qdate(u)) else None


nontrading = lambda d: not T.trading_day(kt(*(int(x) for x in d.split('-'))))
cases = [('control_pass', {}),
         ('nontrading_200_null', {'faults': answer_on(nontrading, (200, b'null'))}),
         ('nontrading_204', {'faults': answer_on(nontrading, (204, b''))}),
         ('nontrading_200_object', {'faults': answer_on(nontrading, (200, b'{"message":"no trading session"}'))}),
         ('trading_date_2026-03-04_200_null', {'faults': answer_on(lambda d: d == '2026-03-04', (200, b'null'))}),
         ('trading_date_2026-03-04_503_twice', {'faults': answer_on(lambda d: d == '2026-03-04', (503, b'down'))})]
out = {}
for tag, kw in cases:
    w = T.base_world(tag, **kw)
    root, pdir = T.build_root(w, work, patched)
    code, exc = H.capture(w, root, pdir)
    res, o, pm = T.run_analyze(root, pdir, w)
    s = H.summary(tag, code, exc, res)
    out[tag] = {k: s[k] for k in ('capture_exit', 'gate_A', 'us_gate', 'us_problems', 'days_below_min_hours', 'bad_entries', 'decision')}
    out[tag]['decision'] = out[tag]['decision'][:110]
    print(tag, json.dumps(out[tag]), flush=True)
    shutil.rmtree(root, ignore_errors=True)
json.dump(out, open(outp, 'x'), indent=1, sort_keys=True)
shutil.rmtree(work, ignore_errors=True)
