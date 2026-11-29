"""F1 (v1.3 F2 repair partial): v1.4 reads a session date as 'no session' only when it is answered HTTP 400 or 404. Any other
answer to a Saturday, Sunday or holiday date (which has no trading date under the venue's documented cleared-date table) is a
failed date (array rule, from u0 - 2 d) and a bad entry (one per non-array body; at most 1% of the window's hours).
Common 'no rows' answers are a 200 'null' (a nil slice marshalled by Go's encoding/json), an empty 200 body, a 204 No Content
or a 200 error object. Each ends v1.4 INCOMPLETE (US venue unverified), although no trading hour is lost.
Also re-runs the v1.3 reviewer's own documented-date model (their trade_date(), the closure event at Fri 17:00 CT, no
holidays) against v1.4, with weekends answered [] and 400.
Frozen 'pass' world otherwise; real capture_009.py on the frozen fake network, real p009.py analyze. Synthetic data only.
usage: python3 -B -I nontrading_answers.py WORK OUT.json"""
import datetime, json, os, shutil, sys, urllib.parse, zoneinfo
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import harness as H
T, kt, HOUR, DAY = H.T, H.kt, H.HOUR, H.DAY
work, outp = sys.argv[1], sys.argv[2]
os.makedirs(work)
CT = zoneinfo.ZoneInfo('America/Chicago')
UTC = datetime.timezone.utc


def qdate(u):
    return urllib.parse.parse_qs(urllib.parse.urlsplit(u).query)['trading_session_date'][0]


def nontrading(answer):
    def f(m, u, b, n):
        if '/rest/funding-rate' in u and not T.trading_day(kt(*(int(x) for x in qdate(u).split('-')))):
            return answer
        return None
    return f


# --- the v1.3 reviewer's independent cleared-date model (no holidays; closure = the event stamped Fri 17:00 CT)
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


cases = [
    ('control_pass', False, {}),
    ('nontrading_200_empty_array', False, {'faults': nontrading((200, b'[]'))}),
    ('nontrading_400', False, {'faults': nontrading((400, b'{"message":"Bad request - invalid parameters"}'))}),
    ('nontrading_200_null', False, {'faults': nontrading((200, b'null'))}),
    ('nontrading_200_empty_body', False, {'faults': nontrading((200, b''))}),
    ('nontrading_204_no_content', False, {'faults': nontrading((204, b''))}),
    ('nontrading_200_message_object', False, {'faults': nontrading((200, b'{"message":"no trading session for date"}'))}),
    ('nontrading_422', False, {'faults': nontrading((422, b'{"message":"invalid trading session date"}'))}),
    ('v13_model_weekend_empty', True, {'faults': weekend((200, b'[]'))}),
    ('v13_model_weekend_400', True, {'faults': weekend((400, b'{"message":"Bad request - invalid parameters"}'))}),
]
out = {}
for tag, v13, kw in cases:
    T.session_events = events_v13 if v13 else ORIG
    try:
        s, root = H.world(tag, work, **kw)
    finally:
        T.session_events = ORIG
    res = json.load(open(os.path.join(root, 'out-%s' % tag, 'results.json')))
    u = res['us']
    keep = {k: s[k] for k in ('capture_exit', 'gate_A', 'gate_B', 'us_gate', 'us_problems', 'no_session_dates',
                              'failed_session_dates', 'bad_entries', 'days_below_min_hours', 'decision')}
    keep.update(hours_with_funding=u.get('hours_with_funding'), hours=u.get('hours'), requests=u.get('requests'),
                non_200=u.get('non_200'), C8=(s['criteria'] or {}).get('C8_us_venue_hurdle_and_funding'),
                C9=(s['criteria'] or {}).get('C9_us_10k_contracts'))
    out[tag] = keep
    print(tag, json.dumps(keep), flush=True)
    shutil.rmtree(root, ignore_errors=True)
json.dump(out, open(outp, 'x'), indent=1, sort_keys=True)
shutil.rmtree(work, ignore_errors=True)
