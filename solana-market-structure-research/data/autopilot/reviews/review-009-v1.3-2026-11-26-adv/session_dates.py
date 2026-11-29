"""New F1: Coinbase Derivatives' documented trading-date rule leaves the last 26 hours of the US window in a session date that
the frozen plan never requests, so the v1.3 per-day rule (>= 12 funded hours on every UTC day, including the last) fails the
US gate on the real venue.

Documented rule (docs.cdp.coinbase.com/derivatives/introduction/market-hours, read 2026-11-26): each cleared date runs from
4:00 PM CT the previous day to 3:59 PM CT on that date; "Trades executed Friday after 5:00 PM CT through Sunday will be
recorded with a Monday trading date"; Saturday and Sunday have no trading date; markets close Friday 4:00-4:50 PM CT. The
funding-rate endpoint takes `trading_session_date` and says nothing more (no statement about which events a date holds).

The window ends 2026-11-01 00:00 UTC (a Sunday). Fri 2026-10-30 17:00 CT (22:00 UTC) .. Sat 2026-10-31 23:00 UTC therefore
belong to trading date Mon 2026-11-02, but plan2() requests dates only up to session_date_last = 2026-11-01.

Worlds (the frozen 'pass' world otherwise; real capture_009.py on the frozen fake network, real p009.py analyze):
  0 control                 the frozen generator (every calendar date D holds D-2h .. D+21h UTC)
  a documented, weekend []  events grouped by the documented trading date; Sat/Sun dates return 200 []
  b documented, weekend 400 the same, but Sat/Sun dates return HTTP 400 (the reference's only documented error)
  c = a with the plan's session_date_last moved to 2026-11-04 (the minimal repair; fixture re-pins the plan)
Synthetic data only.  usage: python3 -B -I session_dates.py WORK OUT.json"""
import datetime, json, os, shutil, sys, urllib.parse, zoneinfo
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import harness as H
T, kt, HOUR, DAY = H.T, H.kt, H.HOUR, H.DAY
CT = zoneinfo.ZoneInfo('America/Chicago')
UTC = datetime.timezone.utc
work, outp = sys.argv[1], sys.argv[2]
os.makedirs(work)
ORIG = T.session_events


def trade_date(t):
    """Documented Coinbase Derivatives trading date of an event at unix time t (no holidays modelled)."""
    loc = datetime.datetime.fromtimestamp(t, CT)
    d = loc.date()
    wd = loc.weekday()                      # Mon 0 .. Sun 6
    if wd <= 3 and loc.hour >= 16:
        d += datetime.timedelta(days=1)
    elif wd == 4 and loc.hour >= 16:
        d += datetime.timedelta(days=3)
    elif wd == 5:
        d += datetime.timedelta(days=2)
    elif wd == 6:
        d += datetime.timedelta(days=1)
    return d.isoformat()


def closed(t):
    loc = datetime.datetime.fromtimestamp(t, CT)
    return loc.weekday() == 4 and loc.hour == 17        # the event for Fri 16:00-17:00 CT (market closed 16:00-16:50): none


def documented_events(w, date):
    d0 = kt(*(int(x) for x in date.split('-')))
    hours = set(t for t in range(d0 - 4 * DAY, d0 + 2 * DAY, HOUR) if trade_date(t) == date and not closed(t))
    out = []
    for cal in sorted(set(T.iday(t + 2 * HOUR) for t in hours)):
        for e in ORIG(w, cal):                        # the frozen generator's event for each hour, then regrouped
            t = int(datetime.datetime.strptime(e['event_time'][:19], '%Y-%m-%dT%H:%M:%S').replace(tzinfo=UTC).timestamp())
            if t in hours:
                out.append(e)
    return out


def weekend_400(m, u, b, n):
    if '/rest/funding-rate' in u:
        d = urllib.parse.parse_qs(urllib.parse.urlsplit(u).query)['trading_session_date'][0]
        if datetime.date.fromisoformat(d).weekday() >= 5:
            return 400, b'{"message":"Bad request - invalid parameters"}'
    return None


def extend(plan):
    plan['phase2']['session_date_last'] = '2026-11-04'


out = {'trading_date_of': {iso: trade_date(kt(*v)) for iso, v in (
    ('2026-10-30T20:00Z', (2026, 10, 30, 20)), ('2026-10-30T22:00Z', (2026, 10, 30, 22)), ('2026-10-31T12:00Z', (2026, 10, 31, 12)),
    ('2026-10-31T23:00Z', (2026, 10, 31, 23)), ('2025-09-01T01:00Z', (2025, 9, 1, 1)))}}
print(json.dumps(out['trading_date_of']))
for tag, documented, kw in (('0_control_frozen_generator', False, {}),
                            ('a_documented_dates_weekend_empty', True, {}),
                            ('b_documented_dates_weekend_400', True, {'faults': weekend_400}),
                            ('c_documented_dates_plan_to_2026-11-04', True, {'plan_mod': extend})):
    T.session_events = documented_events if documented else ORIG
    try:
        s, root = H.world(tag, work, **kw)
    finally:
        T.session_events = ORIG
    res = json.load(open(os.path.join(root, 'out-%s' % tag, 'results.json')))
    u = res['us']
    keep = {k: s[k] for k in ('capture_exit', 'gate_A', 'gate_B', 'us_gate', 'us_problems', 'us_coverage', 'decision')}
    keep.update(days_below_min_hours=u.get('days_below_min_hours'), failed_session_dates=len(u.get('failed_session_dates') or []),
                hours_with_funding=u.get('hours_with_funding'), hours=u.get('hours'), requests=u.get('requests'),
                non_200=u.get('non_200'), missing_hours_bounds=(u.get('missing_hours_bounds') or {}).get('hours'),
                C8=(s['criteria'] or {}).get('C8_us_venue_hurdle_and_funding'), C9=(s['criteria'] or {}).get('C9_us_10k_contracts'))
    out[tag] = keep
    print(tag, json.dumps(keep), flush=True)
    shutil.rmtree(root, ignore_errors=True)
json.dump(out, open(outp, 'x'), indent=1, sort_keys=True)
shutil.rmtree(work, ignore_errors=True)
