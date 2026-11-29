"""Small end-to-end checks of v1.6 Phase-2 and reading behaviour (synthetic data only; real capture_009.py on the frozen fake
network, real p009.py analyze):
  (a) N: non-trading dates answered 500 are dates without events (v1.6 F1 repair), but each is retried once, so they use up the
      Phase-2 retry budget (40) within the first ~15 weeks; a single transient 503 on a trading date late in Phase 2 is then not
      retried, the date is lost and the US gate fails. With non-trading dates answered 400 (not retried) the same transient
      error is retried and the result is unchanged. Control: no transient error.
  (b) N: a Phase-2 date answered 429 after its retry is a date without events and the capture still exits 0.
  (c) the unverifiable-reading rule with a sign that is wrong as published: US funding published negative (var_rate(-L)), no
      marks (unverifiable). C8 is false as published and may be true sign-flipped: the frozen code must give INCOMPLETE naming the
      reading, not NOT SUPPORTED. No frozen world has a C8 that is false as published and true under another reading.
usage: python3 -B -I phase2_edges.py WORK OUT.json"""
import json, os, shutil, sys, urllib.parse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import harness as H
T, kt = H.T, H.kt
work, outp = sys.argv[1], sys.argv[2]
os.makedirs(work)
out = {}


def qdate(u):
    return urllib.parse.parse_qs(urllib.parse.urlsplit(u).query)['trading_session_date'][0]


def faults(nontrading_answer, transient_date):
    seen = {}

    def f(m, u, b, n):
        if '/rest/funding-rate' not in u:
            return None
        d = qdate(u)
        seen[d] = seen.get(d, 0) + 1
        if nontrading_answer is not None and not T.trading_day(kt(*(int(x) for x in d.split('-')))):
            return nontrading_answer
        if d == transient_date and seen[d] == 1:          # first attempt only: a retry would succeed
            return (503, b'temporarily unavailable')
        return None
    return f


def run(tag, **kw):
    s, root, res = H.world(tag, work, **kw)
    stopped = json.load(open(os.path.join(root, T.STUDY, T.CAPTURE_NAME, 'phase2-run-001', 'STOPPED.json'))) \
        if os.path.isfile(os.path.join(root, T.STUDY, T.CAPTURE_NAME, 'phase2-run-001', 'STOPPED.json')) else None
    row = {k: s[k] for k in ('capture_exit', 'us_gate', 'us_problems', 'dates_without_events', 'us_hours_with_funding', 'verdict',
                             'readings_C8', 'unresolved_by', 'decision')}
    row['phase2_retries'] = (stopped or {}).get('retries')
    row['C8'] = (s['criteria'] or {}).get('C8_us_venue_hurdle_and_funding')
    row['C9'] = (s['criteria'] or {}).get('C9_us_10k_contracts')
    row['decision'] = row['decision'][:160]
    out[tag] = row
    print(tag, json.dumps(row), flush=True)
    shutil.rmtree(root, ignore_errors=True)


LATE = '2026-09-16'      # a Wednesday, after the retry budget is spent by the 500s
run('a_control_nontrading_500_no_transient', faults=faults((500, b'{"message":"internal"}'), None))
run('a_nontrading_500_plus_one_transient_503', faults=faults((500, b'{"message":"internal"}'), LATE))
run('a_nontrading_400_plus_one_transient_503', faults=faults((400, b'{"message":"Bad request - invalid parameters"}'), LATE))
run('b_nontrading_429', faults=faults((429, b'{"message":"rate limited"}'), None))
for L in (1.25e-5, 3e-6):
    run('c_negative_published_no_marks_L%.2e' % L, cde_rate=T.var_rate(-L), cde_mode='no_marks')
H.dump(out, outp)
shutil.rmtree(work, ignore_errors=True)
