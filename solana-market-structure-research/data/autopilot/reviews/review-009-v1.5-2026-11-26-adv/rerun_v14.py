"""Re-runs the v1.4 reviewer's demonstrations against the frozen v1.5 code (synthetic data only, real capture_009.py on the
frozen fake network, real p009.py analyze):
  F1  non-trading dates (Saturdays, Sundays, holidays under the documented cleared-date table) answered 200 [], 400, 200 null,
      an empty 200 body, 204, a 200 error object, 422; new here: 500 (retried once within the budget) and 429; also the v1.3
      reviewer's own cleared-date model (their trade_date(), closure event at Fri 17:00 CT, no holidays) with weekends answered
      [] and 400; and the F1 repair check: a trading date (Wed 2026-03-04) answered null or 503 twice must still be gated.
  F2  the low-premium worlds: var_rate(L) with exact marks and with the fixture's noisy marks at +-6 bp and +-14 bp.
  N1  NaN in the instrument body; N2 venue margin readings; N3 a Kobe history starting 2022-11-29 22:55.
usage: python3 -B -I rerun_v14.py WORK OUT.json"""
import datetime, json, os, shutil, sys, urllib.parse, zoneinfo
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import harness as H
T, kt, HOUR, DAY = H.T, H.kt, H.HOUR, H.DAY
work, outp = sys.argv[1], sys.argv[2]
os.makedirs(work)
CT = zoneinfo.ZoneInfo('America/Chicago')
UTC = datetime.timezone.utc
KEEP = ('capture_exit', 'gate_A', 'gate_B', 'us_gate', 'us_problems', 'dates_without_events', 'bad_entries', 'days_below_min_hours',
        'us_hours_with_funding', 'us_hours', 'verdict', 'us_corr', 'us_level_t', 'us_level_ratio', 'us_S1_annualized_excess',
        'us_S1_funding_component', 'readings_C8', 'unresolved_by', 'decision')


def qdate(u):
    return urllib.parse.parse_qs(urllib.parse.urlsplit(u).query)['trading_session_date'][0]


def nontrading(answer):
    def f(m, u, b, n):
        if '/rest/funding-rate' in u and not T.trading_day(kt(*(int(x) for x in qdate(u).split('-')))):
            return answer
        return None
    return f


def trade_date_v13(t):
    loc = datetime.datetime.fromtimestamp(t, CT)
    d, wd = loc.date(), loc.weekday()
    if wd <= 3 and loc.hour >= 16:
        d += datetime.timedelta(days=1)
    elif wd == 4 and loc.hour >= 16:
        d += datetime.timedelta(days=3)
    elif wd == 5:
        d += datetime.timedelta(days=2)
    elif wd == 6:
        d += datetime.timedelta(days=1)
    return d.isoformat()


def closed_v13(t):
    loc = datetime.datetime.fromtimestamp(t, CT)
    return loc.weekday() == 4 and loc.hour == 17


ORIG = T.session_events


def events_v13(w, date):
    d0 = kt(*(int(x) for x in date.split('-')))
    hours = set(t for t in range(d0 - 4 * DAY, d0 + 2 * DAY, HOUR) if trade_date_v13(t) == date and not closed_v13(t))
    w2 = dict(w, cde_dates='utc', closure=False)
    out = []
    for cal in sorted(set(T.iday(t) for t in hours)):
        for e in ORIG(w2, cal):
            t = int(datetime.datetime.strptime(e['event_time'][:19], '%Y-%m-%dT%H:%M:%S').replace(tzinfo=UTC).timestamp())
            if t in hours:
                out.append(e)
    return out


def weekend(answer):
    def f(m, u, b, n):
        if '/rest/funding-rate' in u and datetime.date.fromisoformat(qdate(u)).weekday() >= 5:
            return answer
        return None
    return f


def one_date(date, answer):
    return lambda m, u, b, n: answer if '/rest/funding-rate' in u and qdate(u) == date else None


out = {}


def run(tag, v13=False, noise=None, **kw):
    N0 = T.NOISE
    T.session_events = events_v13 if v13 else ORIG
    if noise is not None:
        T.NOISE = noise
    try:
        s, root, res = H.world(tag, work, **kw)
    finally:
        T.session_events, T.NOISE = ORIG, N0
    row = {k: s[k] for k in KEEP}
    row['us_stats_sha'] = T.sha_b(json.dumps((res.get('us') or {}).get('stats'), sort_keys=True).encode())
    row['criteria'] = s['criteria']
    out[tag] = row
    print(tag, json.dumps(row), flush=True)
    shutil.rmtree(root, ignore_errors=True)


# ---- F1
run('control_pass')
for tag, ans in (('nt_200_empty_array', (200, b'[]')), ('nt_400', (400, b'{"message":"Bad request - invalid parameters"}')),
                 ('nt_200_null', (200, b'null')), ('nt_200_empty_body', (200, b'')), ('nt_204', (204, b'')),
                 ('nt_200_message_object', (200, b'{"message":"no trading session for date"}')), ('nt_422', (422, b'{"message":"x"}')),
                 ('nt_500', (500, b'{"message":"internal error"}')), ('nt_429', (429, b'{"message":"slow down"}'))):
    run(tag, faults=nontrading(ans))
run('v13_model_weekend_empty', v13=True, faults=weekend((200, b'[]')))
run('v13_model_weekend_400', v13=True, faults=weekend((400, b'{"message":"Bad request - invalid parameters"}')))
run('trading_date_2026_03_04_null', faults=one_date('2026-03-04', (200, b'null')))
run('trading_date_2026_03_04_503', faults=one_date('2026-03-04', (503, b'unavailable')))
# ---- F2
for L in (5e-7, 1.5e-6):
    for mode, N in (('exact', None), ('noisy', 2.5e-5), ('noisy', 6e-5)):
        run('F2_L_%.1e_%s_%s' % (L, mode, N), noise=N, cde_rate=T.var_rate(L), cde_mode='ok' if mode == 'exact' else 'noisy')
# ---- N1
run('N1_nan_margin', instruments=[T.BTC_PERP, T.SOL_DATED, dict(T.SOL_PERP, short_initial_margin=float('nan'))])
# ---- N2
pm = T.load(os.path.join(H.COPY, 'p009.py'), 'p009_small')
out['N2_venue_margin'] = {repr(v): pm.venue_margin(v) for v in (5000, 2500, 50, 100, '0.4', 4000.0, '4000', 0, 10001)}
print('N2', json.dumps(out['N2_venue_margin']), flush=True)


# ---- N3
def late(w):
    w['ratio'] = [(t, v) for t, v in w['ratio'] if t >= kt(2022, 11, 29)]


run('N3_kobe_history_from_2022_11_29', w_mod=late)
H.dump(out, outp)
shutil.rmtree(work, ignore_errors=True)
