"""End-to-end checks of v1.6 under trading_session_date readings and answer shapes the fixtures do not model (synthetic data
only; real capture_009.py on the frozen fake network, real p009.py analyze):
  a  the CT local calendar date (midnight America/Chicago roll) as the session key: must pass like 'pass';
  b  a noon-UTC roll (date D = D 12:00 .. D+1 11:00 UTC) with one Wednesday date answered null: 24 hours lost, 12 from each of two
     UTC days (section 11 discloses this case; shown here end to end);
  c  an undocumented page cap: each answer keeps only its first N events in time (N = 88: the 95-hour holiday Tuesdays and the
     Juneteenth/July-3 Mondays are cut; N = 50: every Monday date is cut);
  d  the SOL perp listed twice in the instrument answer (the same row repeated);
  e  the US500 filing's pause rule read strictly: no rate for the hour that ends at the 5:00 PM CT reopen (the fixture drops the
     4:00 PM event instead), to show the closure-hour choice does not matter.
usage: python3 -B -I trading_date_readings.py WORK OUT.json"""
import datetime, json, os, shutil, sys, urllib.parse, zoneinfo
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import harness as H
T, kt, HOUR, DAY = H.T, H.kt, H.HOUR, H.DAY
work, outp = sys.argv[1], sys.argv[2]
os.makedirs(work)
CT = zoneinfo.ZoneInfo('America/Chicago')
ORIG_DH, ORIG_CLOSED = T.date_hours, T.closed
out = {}
KEEP = ('capture_exit', 'us_gate', 'us_problems', 'us_coverage', 'us_hours_with_funding', 'us_hours', 'dates_without_events',
        'days_below_min_hours', 'fill_hours', 'fill_A', 'verdict', 'us_S1_annualized_excess', 'criteria', 'unresolved_by', 'decision')


def run(tag, **kw):
    s, root, res = H.world(tag, work, **kw)
    row = {k: s[k] for k in KEEP}
    row['decision'] = row['decision'][:150]
    out[tag] = row
    print(tag, json.dumps({k: row[k] for k in ('capture_exit', 'us_gate', 'us_coverage', 'us_hours_with_funding', 'fill_hours', 'us_problems', 'decision')}), flush=True)
    shutil.rmtree(root, ignore_errors=True)


def ct_date_hours(w, date):
    d0 = kt(*(int(x) for x in date.split('-')))
    return [t for t in range(d0 - DAY, d0 + 2 * DAY, HOUR) if datetime.datetime.fromtimestamp(t, CT).date().isoformat() == date]


def noon_hours(w, date):
    d0 = kt(*(int(x) for x in date.split('-')))
    return list(range(d0 + 12 * HOUR, d0 + 36 * HOUR, HOUR))


try:
    run('control_pass')
    T.date_hours = lambda w, d: ct_date_hours(w, d) if w['name'].startswith('a_') else ORIG_DH(w, d)
    run('a_ct_local_date')
    T.date_hours = lambda w, d: noon_hours(w, d) if w['name'].startswith('b_') else ORIG_DH(w, d)
    run('b_noon_utc_roll_one_date_null', faults=lambda m, u, b, n: (200, b'null') if u.endswith('=2026-03-04') else None)
    run('b_noon_utc_roll_control')
finally:
    T.date_hours = ORIG_DH


def capped(N):
    def wrap(net, clock):
        def f(method, url, body, timeout, max_bytes):
            st, hd, b, err = net(method, url, body, timeout, max_bytes)
            if '/rest/funding-rate' in url and st == 200 and err is None:
                arr = json.loads(b)
                arr = sorted(arr, key=lambda e: e['event_time'])[:N]
                b = json.dumps(arr).encode()
            return st, hd, b, err
        f.calls = net.calls
        return f
    return wrap


run('c_page_cap_88', net_wrap=capped(88))
run('c_page_cap_50', net_wrap=capped(50))
run('d_instrument_listed_twice', instruments=[T.BTC_PERP, T.SOL_DATED, T.SOL_PERP, dict(T.SOL_PERP)], capture_code=3)
try:
    T.closed = lambda t: ORIG_CLOSED(t - HOUR)          # the 5:00 PM CT event (the hour 4-5 PM) is the missing one
    run('e_closure_hour_ends_at_reopen')
finally:
    T.closed = ORIG_CLOSED
H.dump(out, outp)
shutil.rmtree(work, ignore_errors=True)
