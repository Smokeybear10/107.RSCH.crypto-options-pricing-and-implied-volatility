#!/usr/bin/env python3
"""Synthetic fixtures for protocol 009 v1.6 (p009.py and capture_009.py). No network: the capture tool runs against a fake HTTP
layer, fake TLS preflight and fake clock; loopback-only tests exercise the real _http(); subprocess tests send real signals.

usage: python3 -B -I test_p009.py --protocol-dir PDIR --work NEW_WORK_DIR --out RESULTS.json [--only NAME,NAME]
Each world is built over the real frozen windows (2021-12 .. 2026-11) with the 15 real Coinbase gaps, copied with the frozen
p009.py, capture_009.py and capture-plan-009.json into its own data root with its own pins, captured, analyzed, and compared
with an independent reference engine written separately in this file. The generator uses + - * / only, and kline zips are
stored uncompressed, so the cases digest is the same on every platform. Standard library only.
"""
import contextlib
import datetime
import hashlib
import http.server
import importlib.util
import io
import json
import math
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
import zipfile

sys.dont_write_bytecode = True
UTC = datetime.timezone.utc
DAY, HOUR = 86400, 3600
STUDY = 'sol-staked-carry-20261126'
PROTO_NAME, CAPTURE_NAME = 'protocol-009-v1.6', 'capture-009-v1.6'
LIST_NAME, INPUTS_NAME = 'protocol-009-v1.6.sha256', 'protocol-009-v1.6-inputs.json'
SOL_REL = 'shared-coinbase-SOL-USD-1h/coinbase-SOL-USD-1h-2021-12-01_2026-11-15.csv'
BIN_REL = 'sol-funding-settlement-rebound-20261115'
MT, ML, MH, MM, DMAX, LP = 0.60, 0.45, 0.90, 0.25, 0.02, 0.01
S1, S3 = 0.0025, 0.0062
FALLBACK = 6.00


def kt(y, m, d, h=0, mi=0):
    return int(datetime.datetime(y, m, d, h, mi, tzinfo=UTC).timestamp())


def iso(t):
    return datetime.datetime.fromtimestamp(t, UTC).strftime('%Y-%m-%dT%H:%M:%SZ')


def iday(t):
    return datetime.datetime.fromtimestamp(t, UTC).strftime('%Y-%m-%d')


def sha_b(b):
    return hashlib.sha256(b).hexdigest()


def sha_f(p):
    return sha_b(open(p, 'rb').read())


def mul32(seed):
    s = [seed & 0xFFFFFFFF]

    def r():
        s[0] = (s[0] + 0x6D2B79F5) & 0xFFFFFFFF
        t = s[0]
        t = ((t ^ (t >> 15)) * (t | 1)) & 0xFFFFFFFF
        t ^= (t + (((t ^ (t >> 7)) * (t | 61)) & 0xFFFFFFFF)) & 0xFFFFFFFF
        return ((t ^ (t >> 14)) & 0xFFFFFFFF) / 4294967296.0
    return r


SOL_H0, SOL_H1 = kt(2021, 12, 1), kt(2026, 11, 15)
T0, T1 = kt(2022, 12, 1), kt(2026, 11, 1)
REAL_GAPS = tuple(list(range(kt(2023, 3, 4, 17), kt(2023, 3, 4, 22), HOUR)) + list(range(kt(2025, 10, 25, 16), kt(2025, 10, 25, 21), HOUR)) +
                  list(range(kt(2026, 5, 8, 2), kt(2026, 5, 8, 7), HOUR)))


# ---------------- world generation ----------------
def gen_prices(seed, spikes=(), vol=0.024):
    rnd = mul32(seed)
    p, rows, sp = 40.0, [], dict(spikes)
    for h in range(SOL_H0, SOL_H1, HOUR):
        u = (rnd() - 0.5) * vol + (60.0 - p) / 60.0 * 0.0005
        o, c = p, p * (1.0 + u)
        hi = (o if o > c else c) * (1.0 + rnd() * 0.003)
        lo = (o if o < c else c) * (1.0 - rnd() * 0.003)
        if h in sp:
            hi = (o if o > c else c) * sp[h]
        o, hi, lo, c = (float('%.6f' % v) for v in (o, hi, lo, c))
        rows.append((h, o, hi, lo, c))
        p = c
    return rows


def gen_binance(rate_fn, drop=(), extra=()):
    by_month, dr = {}, set(drop)
    for t in range(kt(2021, 11, 1), kt(2026, 11, 1), 8 * HOUR):
        if t in dr:
            continue
        r = float('%.8f' % rate_fn(t))
        by_month.setdefault(datetime.datetime.fromtimestamp(t, UTC).strftime('%Y-%m'), []).append((t * 1000 + 3, 8, repr(r)))
    for ms, iv, txt in extra:
        by_month.setdefault(datetime.datetime.fromtimestamp(ms // 1000, UTC).strftime('%Y-%m'), []).append((ms, iv, txt))
    for m in by_month:
        by_month[m].sort()
    return by_month


def gen_ratio(growth=1.000371, drop_at=None, gap=None, prelaunch_null=False, bad_at=None, flat_from=None):
    obs, r, k = [], 1.0, 0
    t = kt(2022, 10, 31, 22, 55)
    while t < kt(2026, 11, 3):
        if k % 2 == 0 and k > 0 and (flat_from is None or t < flat_from):
            r = r * growth
        v = float('%.10f' % r)
        if drop_at is not None and drop_at <= t < drop_at + DAY:
            v = float('%.10f' % (r * 0.98))
        if bad_at is not None and bad_at <= t < bad_at + DAY:
            v = 2.5
        if gap is None or not (gap[0] <= t < gap[1]):
            obs.append((t, v))
        t += DAY
        k += 1
    pre = [(kt(2022, 11, 16) + i * DAY, None if i % 2 else 0) for i in range(10)] if prelaunch_null else []   # before T0 - 5 d
    return obs, pre


def gen_fred(level='4.00', blank=(), level_fn=None):
    rows, bl = [], set(blank)
    for t in range(kt(2022, 9, 1), kt(2026, 11, 2), DAY):
        d = datetime.datetime.fromtimestamp(t, UTC)
        if d.weekday() >= 5:
            continue
        v = '.' if (d.month, d.day) in ((1, 1), (7, 4), (12, 25)) or iday(t) in bl else (level_fn(t) if level_fn else level)
        rows.append((iday(t), v))
    return rows


SOL_PERP = {'symbol': 'SLPZ30', 'product_code': 'SLP', 'is_perp': True, 'contract_unit': 'Solana', 'contract_size': '5',
            'first_trading_session_date': '2025-08-18', 'last_trading_session_date': '2030-12-20', 'funding_interval_minutes': 60,
            'instrument_id': 7001, 'trading_state': 'OPEN', 'short_initial_margin': 4000, 'long_initial_margin': 4000}
BTC_PERP = {'symbol': 'BIPZ30', 'product_code': 'BIP', 'is_perp': True, 'contract_unit': 'Bitcoin', 'contract_size': '0.01',
            'first_trading_session_date': '2025-07-21', 'last_trading_session_date': '2030-12-20', 'funding_interval_minutes': 60,
            'instrument_id': 7000, 'trading_state': 'OPEN'}
SOL_DATED = {'symbol': 'SLCZ26', 'product_code': 'SLC', 'is_perp': False, 'contract_unit': 'Solana', 'contract_size': '5',
             'first_trading_session_date': '2025-02-18', 'last_trading_session_date': '2026-12-18', 'instrument_id': 6001}
CDE_BASE = lambda t: 0.0000125 + 0.000002 * (((t // HOUR) % 5) - 2) / 2.0


def base_world(name, **kw):
    w = {'name': name, 'seed': kw.get('seed', 11),
         'bin_rate': kw.get('bin_rate', lambda t: 0.0001 + 0.00002 * (((t // (8 * HOUR)) % 7) - 3) / 3.0),
         'cde_rate': kw.get('cde_rate', CDE_BASE), 'cde_mode': kw.get('cde_mode', 'ok'), 'cde_bad': kw.get('cde_bad'),
         'cde_shift': kw.get('cde_shift'), 'capture_code': kw.get('capture_code', 0),
         'spikes': kw.get('spikes', ()), 'remove': set(REAL_GAPS) | set(kw.get('remove', ())), 'drop': kw.get('drop', ()),
         'ratio_kw': kw.get('ratio_kw', {}), 'fred_kw': kw.get('fred_kw', {}),
         'instruments': kw.get('instruments', [BTC_PERP, SOL_DATED, SOL_PERP]), 'faults': kw.get('faults'),
         'fmt': kw.get('fmt', {}), 'plan_mod': kw.get('plan_mod'), 'expect': kw.get('expect'),
         'cash_fallback': kw.get('cash_fallback', False), 'bin_extra': kw.get('bin_extra', ()),
         'cde_omit': kw.get('cde_omit'), 'p2_slow': kw.get('p2_slow'), 'timeouts': kw.get('timeouts'),
         'cde_dates': kw.get('cde_dates', 'cleared'), 'cde_nontrading': kw.get('cde_nontrading'), 'closure': kw.get('closure', True),
         'snap_bias': kw.get('snap_bias', 0.0)}
    w['rows'] = gen_prices(w['seed'], w['spikes'], kw['vol']) if 'vol' in kw else gen_prices(w['seed'], w['spikes'])
    w['close'] = {h: c for h, o, hi, lo, c in w['rows']}
    w['bin'] = gen_binance(w['bin_rate'], w['drop'], w['bin_extra'])
    w['ratio'], w['ratio_pre'] = gen_ratio(**w['ratio_kw'])
    w['fred'] = gen_fred(**w['fred_kw'])
    return w


# ---------------- data root, fake network, capture ----------------
def write_list(pdir):
    names = ['capture-plan-009.json', 'capture_009.py', 'p009.py', INPUTS_NAME]
    open(os.path.join(pdir, LIST_NAME), 'w').write(''.join('%s  %s\n' % (sha_f(os.path.join(pdir, n)), n) for n in names))


def build_root(w, work, pdir_src, files_override=None):
    root = os.path.join(work, w['name'])
    os.makedirs(os.path.join(root, os.path.dirname(SOL_REL)))
    with open(os.path.join(root, SOL_REL), 'w', newline='') as f:
        f.write('hour_start_unix,open,high,low,close,volume\n')
        for h, o, hi, lo, c in w['rows']:
            if h not in w['remove']:
                f.write('%d,%s,%s,%s,%s,1000\n' % (h, repr(o), repr(hi), repr(lo), repr(c)))
    dd = os.path.join(root, BIN_REL, 'raw', 'decoded')
    os.makedirs(dd)
    files = {}
    for m in sorted(w['bin']):
        name = 'SOLUSDT-fundingRate-%s.csv' % m
        text = 'calc_time,funding_interval_hours,last_funding_rate\n' + ''.join('%d,%d,%s\n' % r for r in w['bin'][m])
        open(os.path.join(dd, name), 'w', newline='').write(text)
        files[name] = sha_f(os.path.join(dd, name))
    nul = sha_b(b'\x00'.join(open(os.path.join(dd, n), 'rb').read() for n in sorted(files)))
    open(os.path.join(root, BIN_REL, 'provenance-002.json'), 'w').write('{"fixture": true}\n')
    open(os.path.join(root, BIN_REL, 'raw', 'binance-SOLUSDT-fundingRate-2021-11_2026-10.encoded.txt'), 'w').write('fixture\n')
    pdir = os.path.join(root, STUDY, PROTO_NAME)
    os.makedirs(pdir)
    for fn in ('p009.py', 'capture_009.py', 'capture-plan-009.json'):
        src = (files_override or {}).get(fn) or os.path.join(pdir_src, fn)
        shutil.copyfile(src, os.path.join(pdir, fn))
    if w.get('plan_mod'):
        plan = json.load(open(os.path.join(pdir, 'capture-plan-009.json')))
        w['plan_mod'](plan)
        open(os.path.join(pdir, 'capture-plan-009.json'), 'w').write(json.dumps(plan, indent=1, sort_keys=True) + '\n')
    enc = os.path.join(root, BIN_REL, 'raw', 'binance-SOLUSDT-fundingRate-2021-11_2026-10.encoded.txt')
    inputs = {'protocol': '009 v1.6', 'what': 'fixture manifest',
              'sol': {'path': SOL_REL, 'sha256': sha_f(os.path.join(root, SOL_REL))},
              'binance': {'dir': BIN_REL + '/raw/decoded', 'files': files, 'nul_joined_sha256': nul,
                          'provenance': {'path': BIN_REL + '/provenance-002.json', 'sha256': sha_f(os.path.join(root, BIN_REL, 'provenance-002.json'))},
                          'encoded': {'path': BIN_REL + '/raw/binance-SOLUSDT-fundingRate-2021-11_2026-10.encoded.txt', 'sha256': sha_f(enc)}},
              'capture': {'dir': STUDY + '/' + CAPTURE_NAME, 'plan': 'capture-plan-009.json',
                          'plan_sha256': sha_f(os.path.join(pdir, 'capture-plan-009.json'))}}
    open(os.path.join(pdir, INPUTS_NAME), 'w').write(json.dumps(inputs, indent=1, sort_keys=True) + '\n')
    write_list(pdir)
    return root, pdir


def kline_zip(w, month):
    y, m = (int(v) for v in month.split('-'))
    a, b = kt(y, m, 1), kt(y + (m == 12), m % 12 + 1, 1)
    micro = y >= 2025
    lines = []
    for h, o, hi, lo, c in w['rows']:
        if a <= h < b:
            ot = h * 1000000 if micro else h * 1000
            lines.append('%d,%s,%s,%s,%s,100.0,%d,0,1,0,0,0\n' % (ot, repr(o), repr(hi), repr(lo), repr(c), ot + 3599999))
    name = 'SOLUSDT-1h-%s.csv' % month
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w', zipfile.ZIP_STORED) as z:
        z.writestr(zipfile.ZipInfo(name, date_time=(2026, 1, 1, 0, 0, 0)), ''.join(lines))
    return buf.getvalue()


NOISE = 2.5e-5      # premium/24 snapshot noise of the noisy modes: uniform in [-NOISE, NOISE] per event


def snap_noise(t):
    return NOISE * (2.0 * mul32(t // HOUR + 7919)() - 1.0)


# The venue's documented trading dates for 24x7 products (America/Chicago): Tuesday-Friday dates run from 4:00 PM CT the day
# before to 3:59 PM CT; Friday 5:00 PM CT through Sunday clears as Monday; a holiday clears on the next trading day; no funding
# event during the weekly Friday 4:00-4:50 PM CT closure, which moves to Thursday when Friday is a holiday. The holiday list and
# the closure hour (the event at 4:00 PM CT) are fixture assumptions.
CT_SWITCH = ((kt(2025, 3, 9, 8), -5), (kt(2025, 11, 2, 7), -6), (kt(2026, 3, 8, 8), -5), (kt(2026, 11, 1, 7), -6))
HOLIDAYS = {'2025-09-01', '2025-11-27', '2025-12-25', '2026-01-01', '2026-01-19', '2026-02-16', '2026-04-03', '2026-05-25',
            '2026-06-19', '2026-07-03', '2026-09-07'}


def ct_local(t):
    off = -6
    for a, o in CT_SWITCH:
        if t >= a:
            off = o
    return t + off * HOUR


def trading_day(d):
    return datetime.datetime.fromtimestamp(d, UTC).weekday() < 5 and iday(d) not in HOLIDAYS


def cleared_date(t):
    lt = ct_local(t)
    d = lt // DAY * DAY + (DAY if lt % DAY >= 16 * HOUR else 0)
    while not trading_day(d):
        d += DAY
    return iday(d)


def closed(t):
    lt = ct_local(t)
    if lt % DAY != 16 * HOUR:
        return False
    wd, d = datetime.datetime.fromtimestamp(lt, UTC).weekday(), lt // DAY * DAY
    return (wd == 4 and iday(d) not in HOLIDAYS) or (wd == 3 and iday(d + DAY) in HOLIDAYS)


CLEARED = {}
for _t in range(kt(2025, 6, 1), kt(2026, 11, 20), HOUR):
    CLEARED.setdefault(cleared_date(_t), []).append(_t)


def date_hours(w, date):
    d0 = kt(*(int(x) for x in date.split('-')))
    if w['cde_dates'] == 'shifted':                  # the v1.3 fixture model: D-2h .. D+21h
        return list(range(d0 - 2 * HOUR, d0 + 22 * HOUR, HOUR))
    if w['cde_dates'] == 'utc':                      # events grouped by the UTC date of event_time
        return list(range(d0, d0 + DAY, HOUR))
    return CLEARED.get(date, [])


def us_hour_missing(w, t):
    return bool((w['closure'] and closed(t)) or (w['cde_omit'] and w['cde_omit'](t)))


def session_events(w, date):
    out, mode = [], w['cde_mode']
    for t in date_hours(w, date):
        if us_hour_missing(w, t):
            continue
        r = float('%.10f' % w['cde_rate'](t))
        s = w['close'].get(t - HOUR, 50.0)
        if mode in ('noisy', 'x12'):
            fmark = s * (1.0 + 24.0 * (r + snap_noise(t) + w['snap_bias']))
        else:
            fmark = s * (1.0 - 24.0 * r) if mode == 'sign_flip' else s * (1.0 + 24.0 * (r + w['snap_bias']))
        rep = r * 100.0 if mode == 'percent' else (12.0 * r if mode == 'x12' else r)
        e = {'symbol': SOL_PERP['symbol'] if w['fmt'].get('symbol_override') is None else w['fmt']['symbol_override'],
             'funding_rate': ('%.12f' % rep) if not w['fmt'].get('cde_num') else rep,
             'event_time': (iso(t)[:-1] + '.000Z') if w['fmt'].get('cde_frac') else iso(t),
             'future_mark_price': '0' if mode == 'no_marks' else '%.8f' % fmark, 'spot_mark_price': '0' if mode == 'no_marks' else '%.8f' % s}
        if w['cde_bad'] and w['cde_bad'](t):
            e['funding_rate'] = None
        if w['cde_shift'] and w['cde_shift'](t):
            e['event_time'] = iso(t + 300)
        out.append(e)
    if w['fmt'].get('cde_dup') and out:
        d = dict(out[0])
        d['funding_rate'] = '%.12f' % (float(out[0]['funding_rate']) + 1e-6)
        out.append(d)
    return out


class FakeNet:
    """Routes requests to synthetic bodies; fault(method, url, body, n) may return (status, body[, headers]), raise, or None."""

    def __init__(self, w, clock):
        self.w, self.clock, self.calls = w, clock, []

    def __call__(self, method, url, body, timeout, max_bytes):
        self.clock[0] += 0.05
        self.calls.append((method, url, body, self.clock[0], timeout))
        if self.w.get('p2_slow') and '/rest/funding-rate' in url:
            self.clock[0] += self.w['p2_slow']
        to = self.w.get('timeouts')
        if to and to(method, url, body, len(self.calls)):
            self.clock[0] += timeout
            return None, {}, b'', 'TimeoutError: fixture timeout'
        f = self.w.get('faults')
        if f:
            got = f(method, url, body, len(self.calls))
            if got is not None:
                st, b = got[0], got[1]
                hd = got[2] if len(got) > 2 else {}
                return (st, hd, b[:max_bytes], 'BODY_TOO_LARGE') if len(b) > max_bytes else (st, hd, b, None)
        u = urllib.parse.urlparse(url)
        fmt = self.w['fmt']
        if u.netloc == 'kobe.mainnet.jito.network':
            q = json.loads(body)['range_filter']
            a = int(datetime.datetime.strptime(q['start'], '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=UTC).timestamp())
            b = int(datetime.datetime.strptime(q['end'], '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=UTC).timestamp())
            lo = a - (DAY if fmt.get('kobe_overlap') else 0)
            sel = [{'data': v, 'date': (iso(t)[:-1] + '+00:00') if fmt.get('kobe_plus') else iso(t)}
                   for t, v in self.w['ratio_pre'] + self.w['ratio'] if lo <= t < b]
            out = json.dumps({'ratios': sel}).encode()
        elif u.netloc == 'data.binance.vision':
            month = u.path.rsplit('-', 2)[-2] + '-' + u.path.rsplit('-', 1)[-1][:2]
            z = kline_zip(self.w, month)
            if u.path.endswith('.CHECKSUM'):
                h = sha_b(z) if not fmt.get('bad_checksum') else '0' * 64
                out = ('%s  SOLUSDT-1h-%s.zip\n' % (h, month)).encode()
            else:
                out = z
        elif u.netloc == 'fred.stlouisfed.org':
            head = 'DATE,DGS3MO' if fmt.get('fred_DATE') else ('"observation_date","DGS3MO"' if fmt.get('fred_quoted') else 'observation_date,DGS3MO')
            out = (head + '\n' + ('2024-01-02,abc\n' if fmt.get('fred_garbage') else '') + ''.join('%s,%s\n' % r for r in self.w['fred'])).encode()
            if fmt.get('fred_html'):
                out = b'<!DOCTYPE html><html><body>Please verify you are a human</body></html>'
        elif u.path == '/rest/instruments':
            out = json.dumps(self.w['instruments']).encode()
        elif u.path == '/rest/funding-rate':
            qs = urllib.parse.parse_qs(u.query)
            dq = qs['trading_session_date'][0]
            if self.w['cde_nontrading'] and self.w['cde_dates'] == 'cleared' and not trading_day(kt(*(int(x) for x in dq.split('-')))):
                nt = self.w['cde_nontrading']
                st_, b_ = nt if isinstance(nt, tuple) else (nt, b'{"message":"Bad request - invalid parameters"}')
                return st_, {}, b_, None
            out = json.dumps(session_events(self.w, dq)).encode()
        else:
            return 404, {}, b'not found', None
        if len(out) > max_bytes:
            return 200, {}, out[:max_bytes], 'BODY_TOO_LARGE'
        return 200, {'content-type': 'application/json'}, out, None


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def run_capture(w, root, pdir, net=None, plan2_override=None, preflight=None, cap_path=None):
    clock = [1000.0]
    cap = load(cap_path or os.path.join(pdir, 'capture_009.py'), 'cap_%s' % w['name'])
    net = net or FakeNet(w, clock)
    cap.HTTP, cap.CLOCK = net, (lambda: clock[0])
    cap.PREFLIGHT = preflight or (lambda host: None)

    def sleep(s):
        clock[0] += s
    cap.SLEEP = sleep
    real = cap.importlib.util.module_from_spec
    if plan2_override:
        def patched(spec):
            m = real(spec)
            orig_exec = spec.loader.exec_module

            def ex(mod):
                orig_exec(mod)
                mod.plan2 = plan2_override(mod.plan2)
            spec.loader.exec_module = ex
            return m
        cap.importlib.util.module_from_spec = patched
    buf, exc = io.StringIO(), None
    with contextlib.redirect_stdout(buf):
        try:
            code = cap.main(['capture_009.py', '--data-root', root])
        except BaseException as e:
            code, exc = None, e
    cap.importlib.util.module_from_spec = real
    return code, exc, net, buf.getvalue()


def record_sha(root):
    p = os.path.join(root, STUDY, CAPTURE_NAME, 'capture-record-009.json')
    return sha_f(p) if os.path.isfile(p) else 'none'


def run_analyze(root, pdir, w, record_pin=None, list_pin=None, inputs=None):
    pm = load(os.path.join(pdir, 'p009.py'), 'p009_%s' % w['name'])
    out = os.path.join(root, 'out-%s' % w['name'])
    with contextlib.redirect_stdout(io.StringIO()):
        res = pm.analyze(root, inputs or os.path.join(pdir, INPUTS_NAME), out, record_pin or record_sha(root),
                         list_pin or sha_f(os.path.join(pdir, LIST_NAME)))
    return res, out, pm


# ---------------- independent reference ----------------
def ref_inputs(w, t_start, t_end):
    rows = {h: (o, hi, lo, c) for h, o, hi, lo, c in w['rows']}
    Ts, Ps, Hs = [t_start], [rows[t_start - HOUR][3]], [rows[t_start - HOUR][3]]
    for t in range(t_start + HOUR, t_end + 1, HOUR):
        c = rows[t - HOUR]
        Ts.append(t); Ps.append(c[3]); Hs.append(c[1])
    obs, Rs, j = w['ratio'], [], -1
    for t in Ts:
        while j + 1 < len(obs) and obs[j + 1][0] <= t:
            j += 1
        Rs.append(obs[j][1])
    fb = {}
    for m in w['bin']:
        for ms, iv, txt in w['bin'][m]:
            s = int(round(ms / 1000.0))
            hb = (s + 1800) // HOUR * HOUR
            if T0 < hb < T1:
                fb[hb] = float(txt)
    if w.get('cash_fallback'):
        return Ts, Ps, Hs, Rs, fb, {d: FALLBACK / 100.0 / 365.0 for d in range(T0, T1, DAY)}
    fv = {}
    for d, v in w['fred']:
        if v != '.':
            fv[kt(*(int(x) for x in d.split('-')))] = float(v)
    days = sorted(fv)
    cash, j = {}, -1
    for d in range(T0, T1, DAY):
        while j + 1 < len(days) and days[j + 1] + DAY <= d:
            j += 1
        cash[d] = fv[days[j]] / 100.0 / 365.0
    return Ts, Ps, Hs, Rs, fb, cash


def ref_engine(Ts, Ps, Hs, Rs, fund, cs, cp, contract=None, capital=1.0, fixed_ratio=False, mm=MM):
    if fixed_ratio:
        Rs = [1.0] * len(Rs)

    def tgt(E, r, p):
        L = E / (1.0 + MT)
        q = L / p if contract is None else contract * max(1, int(math.floor(L / p / contract + 0.5)))
        return L / (r * p), q, L
    J, Q, L = tgt(capital, Rs[0], Ps[0])
    M = capital - L - (cs * L + cp * Q * Ps[0])
    marks, liqs, rebs, last = {Ts[0]: capital}, 0, 0, Ts[-1]
    fund_sum = 0.0
    for i in range(1, len(Ts)):
        t, p, hi, r, p0 = Ts[i], Ps[i], Hs[i], Rs[i], Ps[i - 1]
        if Q > 0:
            top = hi if hi > p0 else p0
            b_open = M < mm * Q * p0
            b_top = (M - Q * (top - p0)) < mm * Q * top
            if b_open or b_top:
                pl = p0 if b_open else (M + Q * p0) / (Q * (1.0 + mm))
                M = M - Q * (pl - p0) - LP * Q * pl - cp * Q * pl
                Q, liqs = 0.0, liqs + 1
            else:
                M = M - Q * (p - p0)
        if Q > 0 and t != last and t in fund:
            M = M + fund[t] * Q * p
            fund_sum += fund[t] * Q * p
        if t % DAY == 0:
            E = J * r * p + M
            marks[t] = E
            if t != last:
                if contract is None:
                    dr = abs(Q - J * r) / (J * r) > DMAX if Q > 0 else True
                else:
                    dr = contract * max(1, int(math.floor(J * r / contract + 0.5))) != Q
                if Q <= 0 or M / (Q * p) < ML or M / (Q * p) > MH or dr:
                    J2, Q2, L2 = tgt(E, r, p)
                    c = cs * abs(L2 - J * r * p) + cp * abs(Q2 - Q) * p
                    J, Q, M, rebs = J2, Q2, E - L2 - c, rebs + 1
    E_final = J * Rs[-1] * Ps[-1] + M - (cs * J * Rs[-1] * Ps[-1] + cp * Q * Ps[-1])
    return {'marks': marks, 'E_final': E_final, 'liq': liqs, 'reb': rebs, 'capital': capital, 'funding': fund_sum}


def ref_months(sim, cash, a, b):
    bounds, d = [], datetime.datetime.fromtimestamp(a, UTC)
    while True:
        t = int(d.timestamp())
        bounds.append(t)
        if t >= b:
            break
        d = datetime.datetime(d.year + (d.month == 12), d.month % 12 + 1, 1, tzinfo=UTC)
    xs = []
    for s, e in zip(bounds[:-1], bounds[1:]):
        Ee = sim['E_final'] if e == b else sim['marks'][e]
        cm = 1.0
        for dd in range(s, e, DAY):
            cm *= 1.0 + cash[dd]
        xs.append(Ee / sim['marks'][s] - cm)
    return xs


def ref_boot(x, reps=10000, seed=9009, block=6):
    n = len(x)
    rnd = mul32(seed)
    nb = (n + block - 1) // block
    ms = []
    for _ in range(reps):
        acc = []
        for _ in range(nb):
            s = int(rnd() * n)
            for j in range(block):
                acc.append(x[(s + j) % n])
        ms.append(math.fsum(acc[:n]) / n)
    ms.sort()
    return ms[int(math.floor(0.025 * (reps - 1) + 0.5))], ms[int(math.floor(0.975 * (reps - 1) + 0.5))]


def close(a, b, rel=1e-9, ab=1e-12):
    if a is None or b is None:
        return a is None and b is None
    return abs(a - b) <= ab + rel * max(abs(a), abs(b))


def ref_dd(sim, a, b):
    seq = [sim['marks'][t] for t in range(a, b, DAY)] + [sim['E_final']]
    pk, worst = seq[0], 0.0
    for e in seq:
        pk = max(pk, e)
        worst = min(worst, e / pk - 1.0)
    return worst


def us_start(first):
    f0 = max(kt(*(int(v) for v in first.split('-'))), kt(2025, 8, 1)) + 2 * DAY
    d = datetime.datetime.fromtimestamp(f0, UTC)
    return f0 if (d.day == 1 and f0 % DAY == 0) else kt(d.year + (d.month == 12), d.month % 12 + 1, 1)


def replay_checks(w, res, out, checks, us_first='2025-08-18'):
    n = w['name']
    if 'primary' not in res:
        checks['%s: primary results exist for the replay' % n] = False
        return
    Ts, Ps, Hs, Rs, fb, cash = ref_inputs(w, T0, T1)
    s1 = ref_engine(Ts, Ps, Hs, Rs, fb, S1, S1)
    x = ref_months(s1, cash, T0, T1)
    got = [float(ln.split(',')[3]) for ln in open(os.path.join(out, 'monthly-primary-S1.csv')).read().split('\n')[1:] if ln]
    P = res['primary']['S1']
    checks['%s: primary S1 monthly excess replay' % n] = len(got) == len(x) == 47 and all(close(a, b) for a, b in zip(got, x))
    lo, hi = ref_boot(x)
    h = len(x) // 2
    rest = sorted(x)[:-3]
    checks['%s: primary S1 statistics replay' % n] = (
        close(P['mean_x'], math.fsum(x) / len(x)) and close(P['ci_x']['lo95'], lo) and close(P['ci_x']['hi95'], hi)
        and close(P['mean_x_half1'], math.fsum(x[:h]) / h) and close(P['mean_x_half2'], math.fsum(x[h:]) / (len(x) - h))
        and close(P['mean_x_without_top3'], math.fsum(rest) / len(rest)) and close(P['max_drawdown_daily'], ref_dd(s1, T0, T1))
        and P['liquidations'] == s1['liq'] and P['rebalances'] == s1['reb'] and close(P['components_over_capital']['funding'], s1['funding']))
    checks['%s: component identity holds in every simulation' % n] = all(
        abs(v['components_over_capital']['identity_error']) < 1e-9 for v in res['primary'].values())
    s3 = ref_engine(Ts, Ps, Hs, Rs, fb, S3, S3)
    x3 = ref_months(s3, cash, T0, T1)
    checks['%s: primary S3 replay' % n] = close(res['primary']['S3']['mean_x'], math.fsum(x3) / len(x3))
    so = ref_engine(Ts, Ps, Hs, Rs, fb, S1, S1, fixed_ratio=True)
    xo = ref_months(so, cash, T0, T1)
    checks['%s: funding-only replay' % n] = close(res['primary']['funding_only_S1']['mean_x'], math.fsum(xo) / len(xo))
    ok = True
    for mmv in (0.15, 0.35):
        sv = ref_engine(Ts, Ps, Hs, Rs, fb, S1, S1, mm=mmv)
        g = res['primary']['maintenance_%d_S1' % int(round(mmv * 100))]
        ok = ok and close(g['total_return'], sv['E_final'] - 1.0) and g['liquidations'] == sv['liq']
    checks['%s: maintenance variants replay' % n] = ok
    if res['us']['gate']['pass']:
        u0 = us_start(us_first)
        k0 = (u0 - T0) // HOUR
        fc = {}
        for t in range(u0 + HOUR, T1, HOUR):
            if (w.get('cde_bad') and w['cde_bad'](t)) or (w.get('cde_shift') and w['cde_shift'](t)) or us_hour_missing(w, t):
                continue
            fc[t] = float('%.10f' % w['cde_rate'](t))
        su = ref_engine(Ts[k0:], Ps[k0:], Hs[k0:], Rs[k0:], fc, S1, S1)
        xu = ref_months(su, cash, u0, T1)
        gu = [float(ln.split(',')[3]) for ln in open(os.path.join(out, 'monthly-us-S1.csv')).read().split('\n')[1:] if ln]
        checks['%s: US S1 replay' % n] = len(gu) == len(xu) and all(close(a, b) for a, b in zip(gu, xu)) and \
            close(res['us']['stats']['S1']['mean_x'], math.fsum(xu) / len(xu)) and \
            close(res['us']['stats']['S1']['components_over_capital']['funding'], su['funding'])
        ok = True
        for acct in (1000.0, 10000.0):
            si = ref_engine(Ts[k0:], Ps[k0:], Hs[k0:], Rs[k0:], fc, S1, S1, contract=5.0, capital=acct)
            g = res['us']['stats']['integer_contracts_usd_%d' % int(acct)]
            xi = ref_months(si, cash, u0, T1)
            ok = ok and close(g['total_return'], si['E_final'] / acct - 1.0) and g['liquidations'] == si['liq'] and \
                close(g['annualized_mean_x'], 12.0 * math.fsum(xi) / len(xi))
        checks['%s: US integer-contract replay' % n] = ok
        ok = True
        for tag, mmv in (('maintenance_35', 0.35), ('maintenance_venue_initial', 0.4)):
            si = ref_engine(Ts[k0:], Ps[k0:], Hs[k0:], Rs[k0:], fc, S1, S1, contract=5.0, capital=10000.0, mm=mmv)
            g = res['us']['stats']['integer_contracts_usd_10000_%s' % tag]
            ok = ok and g is not None and close(g['total_return'], si['E_final'] / 10000.0 - 1.0) and g['liquidations'] == si['liq']
        checks['%s: US $10k replays at 35%% and at the venue initial margin (0.4)' % n] = ok and res['us']['stats']['venue_short_initial_margin'] == 0.4
        sb = ref_engine(Ts[k0:], Ps[k0:], Hs[k0:], Rs[k0:], fb, S1, S1)
        xb = ref_months(sb, cash, u0, T1)
        checks['%s: US-window Binance comparison replay' % n] = close(res['us']['stats']['binance_funding_same_window_S1']['mean_x'],
                                                                         math.fsum(xb) / len(xb))
        # the missing-hour fill: hours, the bound A (two-tailed, 1st/99th percentile) and the S1 and $10k replays at -A and +A
        miss = [t for t in range(u0 + HOUR, T1, HOUR) if t not in fc]
        mb = res['us'].get('missing_hours_bounds')
        if miss:
            v = sorted(fc.values())
            qi = lambda q: v[int(math.floor(q * (len(v) - 1) + 0.5))]
            A = max(abs(qi(0.01)), abs(qi(0.99)))
            ok = mb is not None and mb['hours'] == len(miss) and close(mb['rate_bound'], A)
            cash0 = {d: 0.0 for d in cash}
            for tag, sgn in (('low', -1.0), ('high', 1.0)):
                ff = dict(fc)
                ff.update({t: sgn * A for t in miss})
                s1f = ref_engine(Ts[k0:], Ps[k0:], Hs[k0:], Rs[k0:], ff, S1, S1)
                sif = ref_engine(Ts[k0:], Ps[k0:], Hs[k0:], Rs[k0:], ff, S1, S1, contract=5.0, capital=10000.0)
                for ctag, cs_ in ((tag, cash),) + (((tag + '_at_lower_cash', cash0),) if w.get('cash_fallback') else ()):
                    g = (mb or {}).get(ctag)
                    x1, xi = ref_months(s1f, cs_, u0, T1), ref_months(sif, cs_, u0, T1)
                    ok = ok and g is not None and close(g['S1']['mean_x'], math.fsum(x1) / len(x1)) and \
                        close(g['S1']['components_over_capital']['funding'], s1f['funding']) and \
                        close(g['integer_contracts_usd_10000']['annualized_mean_x'], 12.0 * math.fsum(xi) / len(xi)) and \
                        g['integer_contracts_usd_10000']['liquidations'] == sif['liq']
            ok = ok and (('low_at_lower_cash' in mb) == bool(w.get('cash_fallback')))
            checks['%s: missing-hour fill replay (%d hours, A, S1 and $10k at -A and +A)' % (n, len(miss))] = ok
        else:
            checks['%s: no missing hours, no fill' % n] = mb is None
        # an unverifiable sign/unit check: C8 and C9 under each reading (rates x factor; fills at -|factor|A and +|factor|A)
        rd = res['us'].get('readings')
        if res['us']['premium_checks']['verdict'] == 'unverifiable':
            ok = rd is not None and [f_ for f_, _ in rd['factors']] == [1.0, -1.0, 0.01, 1.0 / 12.0, 1.0 / 24.0]
            cash0 = {d: 0.0 for d in cash}
            for fac, rtag in ((-1.0, 'x-1'), (0.01, '/100'), (1.0 / 12.0, '/12'), (1.0 / 24.0, '/24')) if ok else ():
                fk = {t: fac * v for t, v in fc.items()}
                series_ = [(rtag, fk)]
                if miss:
                    for ftag, sgn in (('low', -1.0), ('high', 1.0)):
                        ff = dict(fk)
                        ff.update({t: sgn * abs(fac) * A for t in miss})
                        series_.append(('%s_fill_%s' % (rtag, ftag), ff))
                for tag, ff in series_:
                    s1r = ref_engine(Ts[k0:], Ps[k0:], Hs[k0:], Rs[k0:], ff, S1, S1)
                    sir = ref_engine(Ts[k0:], Ps[k0:], Hs[k0:], Rs[k0:], ff, S1, S1, contract=5.0, capital=10000.0)
                    for ctag, cs_ in ((tag, cash),) + (((tag + '_at_lower_cash', cash0),) if w.get('cash_fallback') else ()):
                        g = rd['stats'].get(ctag)
                        x1, xi = ref_months(s1r, cs_, u0, T1), ref_months(sir, cs_, u0, T1)
                        ok = ok and g is not None and close(g['S1']['mean_x'], math.fsum(x1) / len(x1)) and \
                            close(g['S1']['components_over_capital']['funding'], s1r['funding']) and \
                            close(g['integer_contracts_usd_10000']['annualized_mean_x'], 12.0 * math.fsum(xi) / len(xi)) and \
                            g['integer_contracts_usd_10000']['liquidations'] == sir['liq']
            ok = ok and len(rd['stats']) == 4 * (3 if miss else 1) * (2 if w.get('cash_fallback') else 1)
            checks['%s: reading replay (x-1, /100, /12, /24 with their fills)' % n] = ok
        else:
            checks['%s: a verified or failed check has no readings' % n] = rd is None


# ---------------- worlds ----------------
def fault_every(path_part, every, status=500):
    def f(method, url, body, n):
        if path_part in url:
            k = int(urllib.parse.parse_qs(urllib.parse.urlparse(url).query).get('trading_session_date', ['2000-01-01'])[0].replace('-', ''))
            if k % every == 0:
                return status, b'{"message":"fixture fault"}'
        return None
    return f


def transient_503(date):
    """A fault that answers the first request for one Phase-2 date with a 503 (a retry then gets the normal answer)."""
    state = {'n': 0}

    def f(method, url, body, n):
        if '/rest/funding-rate' in url and url.endswith('=' + date):
            state['n'] += 1
            if state['n'] == 1:
                return 503, b'unavailable'
        return None
    return f


def var_rate(level):
    return lambda t: level + 0.000002 * (((t // HOUR) % 5) - 2) / 2.0


def zero_mean_daily(amp=8e-6):
    """US rate whose daily means vary over an 11-day cycle and average 0 over each cycle (the regression check decides)."""
    return lambda t: amp * ((((t // DAY) % 11) - 5) / 5.0)


def hours_in(a, n):
    return lambda t: a <= t < a + n * HOUR


CORNER_LEVEL, NEG_TAIL = 0.000006, 0.0001
LOW_NOISY = 5e-7      # a mean premium of 0.12 bp under the noisy marks: |level t| between 2 and 5, no daily wave
SNAP_BIAS = 5.8e-7    # a constant snapshot bias of +0.14 bp of premium (premium/24 units) on exact marks: level ratio 0.46


def worlds():
    W = []
    P, N, I = 'PROVISIONALLY SUPPORTED', 'NOT SUPPORTED', 'INCOMPLETE (US venue unverified'
    U = 'INCOMPLETE (US funding sign and unit unverifiable'
    B = 'INCOMPLETE (data gate: B'
    W.append(base_world('pass', expect=P))
    W.append(base_world('neg_funding', bin_rate=lambda t: -0.00005, expect=N))
    W.append(base_world('liquidation', spikes=((kt(2024, 3, 15, 13), 1.7),), expect=N))
    W.append(base_world('liquidation_mid', spikes=((kt(2023, 5, 10, 13), 1.30), (kt(2024, 2, 7, 9), 1.40), (kt(2025, 1, 15, 17), 1.33),
                                                   (kt(2026, 3, 3, 5), 1.45)), expect=N))
    W.append(base_world('fill_spike', spikes=((kt(2025, 10, 25, 18), 1.7),), expect=N))
    W.append(base_world('us_negative', cde_rate=var_rate(-0.00001), expect=N))
    W.append(base_world('us_low_funding', cde_rate=var_rate(0.000003), expect=N))
    W.append(base_world('us_instruments_403', faults=lambda m, u, b, n: (403, b'{"message":"forbidden"}') if u.endswith('/rest/instruments') else None,
                        capture_code=3, expect=I))
    W.append(base_world('precedence', bin_rate=lambda t: -0.00005, capture_code=3,
                        faults=lambda m, u, b, n: (403, b'{"message":"forbidden"}') if u.endswith('/rest/instruments') else None, expect=N))
    W.append(base_world('us_coverage', faults=fault_every('/rest/funding-rate', 8), capture_code=3, expect=I))
    W.append(base_world('us_sign_flip', cde_mode='sign_flip', expect=I))
    W.append(base_world('us_percent', cde_mode='percent', expect=I))
    W.append(base_world('us_no_marks', cde_mode='no_marks', expect=U))
    W.append(base_world('us_bad_few', cde_bad=lambda t: t in (kt(2025, 12, 3, 5), kt(2026, 1, 9, 11), kt(2026, 4, 2, 2)), expect=P))
    W.append(base_world('us_bad_many', cde_bad=lambda t: (t // HOUR) % 50 == 0, expect=I))
    W.append(base_world('early_instrument', instruments=[dict(SOL_PERP, first_trading_session_date='2025-06-02')], expect=P))
    W.append(base_world('interval_480', instruments=[dict(SOL_PERP, funding_interval_minutes=480)], expect=P))
    W.append(base_world('last_session_early', instruments=[dict(SOL_PERP, last_trading_session_date='2026-06-30')], expect=I))
    W.append(base_world('binance_gap', drop=(kt(2024, 6, 10, 8),), expect=B))
    W.append(base_world('binance_out_of_window_bad', bin_extra=((kt(2022, 11, 9, 4) * 1000, 8, '-0.0125'), (kt(2021, 12, 5, 4) * 1000 + 120000, 8, '0.0001')),
                        expect=P))
    W.append(base_world('ratio_stale', ratio_kw={'gap': (kt(2024, 1, 10), kt(2024, 1, 20))}, expect=B))
    W.append(base_world('ratio_drop', ratio_kw={'drop_at': kt(2025, 2, 3, 22, 55)}, expect=B))
    W.append(base_world('kobe_prelaunch_null', ratio_kw={'prelaunch_null': True}, expect=P))
    W.append(base_world('cash_stale', fred_kw={'blank': [iday(t) for t in range(kt(2023, 3, 1), kt(2023, 3, 13), DAY)]}, expect=B))
    W.append(base_world('sol_missing', remove=tuple(range(kt(2024, 1, 1), kt(2024, 1, 1) + 3 * HOUR, HOUR)), expect=B))
    W.append(base_world('kline_checksum_bad', fmt={'bad_checksum': True}, expect=B))
    decoy = dict(SOL_PERP, symbol='SLLZ30', product_code='SLL', contract_size='100', first_trading_session_date='2025-06-02')
    W.append(base_world('formats', fmt={'fred_quoted': True, 'cde_num': True, 'cde_frac': True, 'kobe_overlap': True, 'kobe_plus': True},
                        instruments=[decoy, BTC_PERP, SOL_DATED, dict(SOL_PERP, is_perp='true', first_trading_session_date='2025-08-18T00:00:00')],
                        expect=P))
    W.append(base_world('instrument_ambiguous', instruments=[SOL_PERP, dict(SOL_PERP, symbol='SLPZ35')], capture_code=3, expect=I))
    W.append(base_world('instrument_none', instruments=[BTC_PERP, SOL_DATED], capture_code=3, expect=I))
    W.append(base_world('instrument_unreadable', instruments=[dict(SOL_PERP, symbol='SLLZ30', first_trading_session_date='soon'), SOL_PERP],
                        capture_code=3, expect=I))
    W.append(base_world('us_short', instruments=[dict(SOL_PERP, first_trading_session_date='2026-03-10')], expect=I))
    W.append(base_world('no_funding_drift', bin_rate=lambda t: 0.0, cde_rate=lambda t: 0.0, expect=N))
    W.append(base_world('thin_carry', bin_rate=lambda t: 0.00002, expect=N))
    W.append(base_world('calm_drift', vol=0.002, expect=P))   # calm prices: the margin band rarely binds, so the 2% hedge-drift rule must trigger
    fred403 = lambda m, u, b, n: (403, b'blocked') if 'fred.stlouisfed.org' in u else None
    W.append(base_world('fred_blocked', faults=fred403, cash_fallback=True, capture_code=3, expect=P))
    W.append(base_world('fred_blocked_flip', faults=fred403, cash_fallback=True, capture_code=3, cde_rate=var_rate(0.000003),
                        expect='INCOMPLETE (cash series not retrieved'))
    W.append(base_world('fred_blocked_us_negative', faults=fred403, cash_fallback=True, capture_code=3, cde_rate=var_rate(-0.00001), expect=N))
    W.append(base_world('fred_html', fmt={'fred_html': True}, cash_fallback=True, expect=P))
    W.append(base_world('fred_bad_rows', fmt={'fred_garbage': True}, expect=B))
    W.append(base_world('first_late_august', instruments=[dict(SOL_PERP, first_trading_session_date='2025-08-31')], expect=P))
    W.append(base_world('us_offhour_few', cde_shift=lambda t: t in (kt(2025, 11, 4, 7), kt(2026, 2, 14, 19), kt(2026, 8, 1, 0)), expect=P))
    W.append(base_world('us_dup_conflict', fmt={'cde_dup': True}, expect=I))
    W.append(base_world('binance_offhour_in_window', bin_extra=((kt(2024, 5, 1, 4) * 1000 + 120000, 8, '0.0001'),), expect=B))
    W.append(base_world('ratio_out_of_range', ratio_kw={'bad_at': kt(2024, 9, 9, 22, 55)}, expect=B))
    W.append(base_world('kobe_window_failed', capture_code=1,
                        faults=lambda m, u, b, n: (503, b'down') if 'jitosol' in u and '"start":"2024-01-10' in (b or b'').decode() else None, expect=B))
    # v1.2: Phase-2 completion, gaps and monthly coverage (F1)
    W.append(base_world('us_tail_truncated', p2_slow=8.5, capture_code=3, expect=I))
    W.append(base_world('us_gap_96h', cde_omit=hours_in(kt(2026, 2, 10), 96), expect=I))
    W.append(base_world('us_gap_12h', cde_omit=hours_in(kt(2026, 2, 10, 6), 12), expect=P))
    W.append(base_world('us_day_thin', cde_omit=hours_in(kt(2026, 2, 10, 6), 13), expect=I))
    empty = lambda dates: (lambda m, u, b, n: (200, b'[]') if '/rest/funding-rate' in u and u.rsplit('=', 1)[1] in dates else None)
    W.append(base_world('us_tail_empty', faults=empty(('2026-11-02',)), expect=I))     # the Monday date that holds the last weekend
    W.append(base_world('us_head_empty', faults=empty(('2025-09-01', '2025-09-02')), expect=I))
    W.append(base_world('us_first_day_thin', cde_omit=hours_in(kt(2025, 9, 1, 1), 12), expect=I))
    W.append(base_world('us_last_day_thin', cde_omit=hours_in(kt(2026, 10, 31, 11), 13), expect=I))
    neg11 = lambda t: -0.00004 if int(cleared_date(t).replace('-', '')) % 11 == 0 else 0.000006
    W.append(base_world('us_dates_failed', cde_rate=neg11, faults=fault_every('/rest/funding-rate', 11), capture_code=3, expect=I))
    W.append(base_world('us_object_body', faults=lambda m, u, b, n: (200, b'{"message":"maintenance"}') if u.endswith('=2026-03-04') else None,
                        expect=I))
    W.append(base_world('us_missing_decides', cde_rate=var_rate(0.0000055), cde_omit=lambda t: (t // HOUR) % 12 == 5, expect=I))
    W.append(base_world('us_month_thin', cde_omit=lambda t: kt(2026, 1, 1) <= t < kt(2026, 2, 1) and (t // HOUR) % 4 == 0, expect=I))
    W.append(base_world('us_coverage_overall', cde_omit=lambda t: (t // HOUR) % 12 in (3, 9), expect=I))
    W.append(base_world('us_9_months', instruments=[dict(SOL_PERP, first_trading_session_date='2026-01-20')], expect=P))
    W.append(base_world('us_8_months', instruments=[dict(SOL_PERP, first_trading_session_date='2026-02-20')], expect=I))
    # v1.2: sign and unit under snapshot noise (F2)
    W.append(base_world('us_noisy', cde_mode='noisy', expect=P))
    W.append(base_world('us_x12_noisy', cde_mode='x12', expect=I))
    W.append(base_world('us_zero_mean_ok', cde_mode='noisy', cde_rate=zero_mean_daily(), expect=N))
    W.append(base_world('us_x12_zero_mean', cde_mode='x12', cde_rate=zero_mean_daily(), expect=I))
    # v1.4: trading dates (F1, F2), the cash x fill corner (F3), the fill bound (F4)
    W.append(base_world('us_dates_utc', cde_dates='utc', expect=P))
    W.append(base_world('us_dates_shifted', cde_dates='shifted', expect=P))
    W.append(base_world('us_nontrading_400', cde_nontrading=400, expect=P))
    W.append(base_world('us_nontrading_404', cde_nontrading=404, expect=P))
    W.append(base_world('us_trading_date_400', faults=lambda m, u, b, n: (400, b'{"message":"Bad request - invalid parameters"}')
                        if u.endswith('=2026-03-04') else None, expect=I))
    W.append(base_world('fred_blocked_fill_corner', faults=fred403, cash_fallback=True, capture_code=3, ratio_kw={'flat_from': kt(2025, 8, 1)},
                        cde_rate=var_rate(CORNER_LEVEL), cde_omit=lambda t: (t // HOUR) % 12 == 7,
                        expect='INCOMPLETE (cash series not retrieved'))
    W.append(base_world('us_neg_tail', cde_rate=lambda t: -NEG_TAIL if (t // HOUR) % 40 == 0 else 0.0000125,
                        cde_omit=lambda t: (t // HOUR) % 12 == 7, expect='INCOMPLETE (US venue unverified: hours without a US funding event decide C8'))
    # v1.5: any non-array answer is a date without events (F1); an unverifiable sign/unit check (F2); the interval field (F3); N1, N8
    for tag_, nt_, code_ in (('null', (200, b'null'), 0), ('empty', (200, b''), 0), ('204', (204, b''), 0),
                             ('errobj', (200, b'{"message":"no funding rates for this trading session date"}'), 0),
                             ('422', (422, b'{"message":"unprocessable"}'), 0)):
        W.append(base_world('us_nontrading_' + tag_, cde_nontrading=nt_, capture_code=code_, expect=P))
    W.append(base_world('us_trading_date_null', faults=lambda m, u, b, n: (200, b'null') if u.endswith('=2026-03-04') else None, expect=I))
    W.append(base_world('us_trading_date_503', faults=lambda m, u, b, n: (503, b'unavailable') if u.endswith('=2026-03-04') else None,
                        capture_code=3, expect=I))
    W.append(base_world('us_low_noisy', cde_mode='noisy', cde_rate=var_rate(LOW_NOISY), expect=N))
    W.append(base_world('fred_blocked_no_marks', faults=fred403, cash_fallback=True, capture_code=3, cde_mode='no_marks', expect=U))
    W.append(base_world('cash_varying', fred_kw={'level_fn': lambda t: '%.2f' % (3.0 + 2.0 * ((t // DAY) % 37) / 36.0)}, expect=P))
    W.append(base_world('instrument_nan', instruments=[BTC_PERP, dict(SOL_PERP, short_initial_margin=float('nan'))], capture_code=3, expect=I))
    # v1.6: the failed check at a tiny premium (F1, kept and disclosed), readings that decide a false published C8 (N1), 5xx and
    # 429 answers on non-trading dates and the Phase-2 retry budget (N3, N4)
    W.append(base_world('us_low_biased', cde_rate=var_rate(LOW_NOISY), snap_bias=SNAP_BIAS, expect=I))
    W.append(base_world('us_no_marks_negative', cde_mode='no_marks', cde_rate=var_rate(-0.0000125), expect=U))
    W.append(base_world('fred_blocked_no_marks_negative', faults=fred403, cash_fallback=True, capture_code=3, cde_mode='no_marks',
                        cde_rate=var_rate(-0.0000045), expect=U))
    W.append(base_world('us_nontrading_500', cde_nontrading=(500, b'{"message":"internal error"}'), capture_code=3, expect=P))
    W.append(base_world('us_nontrading_429', cde_nontrading=(429, b'{"message":"too many requests"}'), capture_code=3, expect=P))
    W.append(base_world('us_nontrading_500_late_503', cde_nontrading=(500, b'{"message":"internal error"}'), faults=transient_503('2026-09-16'),
                        capture_code=3, expect=I))
    W.append(base_world('us_nontrading_400_late_503', cde_nontrading=400, faults=transient_503('2026-09-16'), capture_code=0, expect=P))
    return W


# ---------------- main suite ----------------
def run_world(w, work, pdir_src, checks, cases):
    root, pdir = build_root(w, work, pdir_src)
    try:
        code, exc, net, txt = run_capture(w, root, pdir)
        res, out, pm = run_analyze(root, pdir, w)
    except Exception as e:                # a crash is a failed check (gates must give INCOMPLETE, never a crash)
        checks['%s: capture and analysis run without an exception' % w['name']] = False
        cases[w['name']] = {'error': type(e).__name__}
        return None
    checks['%s: capture and analysis run without an exception' % w['name']] = True
    checks['%s: capture exit code' % w['name']] = code == w['capture_code'] and exc is None
    checks['%s: every request had a positive timeout' % w['name']] = all(c[4] and c[4] > 0 for c in net.calls)
    dec = res['decision']
    checks['%s: decision %s' % (w['name'], w['expect'])] = dec.startswith(w['expect'])
    cases[w['name']] = {'decision': dec, 'criteria': res.get('criteria'),
                        'primary_S1': {k: res['primary']['S1'][k] for k in ('mean_x', 'liquidations', 'rebalances', 'max_drawdown_daily')} if 'primary' in res else None,
                        'us_gate': res.get('us', {}).get('gate', {}).get('pass'),
                        'us_mean_x': res['us']['stats']['S1']['mean_x'] if res.get('us', {}).get('gate', {}).get('pass') else None,
                        'numbers_sha256': sha_b(json.dumps({k: v for k, v in res.items() if k not in ('capture', 'results_canonical_sha256', 'pins')},
                                                           sort_keys=True, separators=(',', ':')).encode())}
    return root, pdir, res, out, net


def tamper(w, work, pdir_src, name, edit, checks, cases, expect_problem, pins=None):
    w2 = dict(w, name=name)
    r2, p2 = build_root(w2, work, pdir_src)
    run_capture(w2, r2, p2)
    rec_before = record_sha(r2)
    edit(r2, p2)
    rp, lp = (pins(r2, p2, rec_before) if pins else (None, None))
    try:
        res, _, _ = run_analyze(r2, p2, w2, rp, lp)
    except Exception as e:                # a crash is a failed check
        checks['%s: A gate (%s)' % (name, expect_problem)] = False
        cases[name] = {'error': type(e).__name__}
        return
    checks['%s: A gate (%s)' % (name, expect_problem)] = res['decision'] == 'INCOMPLETE (data gate: A provenance/custody)' and \
        any(expect_problem in p for p in res['gates']['A']['problems'])
    cases[name] = {'decision': res['decision']}


def rewrite_record(r, rel_changes):
    cd = os.path.join(r, STUDY, CAPTURE_NAME)
    rp = os.path.join(cd, 'capture-record-009.json')
    R = json.load(open(rp))
    for rel in rel_changes:
        R['files_sha256'][rel] = sha_f(os.path.join(cd, rel))
    open(rp, 'w').write(json.dumps(R, indent=1, sort_keys=True) + '\n')


def suite(pdir_src, work, only=None):
    checks, cases = {}, {}
    sel = [w for w in worlds() if not only or w['name'] in only]
    roots = {}
    for w in sel:
        got = run_world(w, work, pdir_src, checks, cases)
        if got is not None:
            roots[w['name']] = (w,) + got
    if 'pass' in roots:
        checks['pass: results have the primary and US sections'] = {'primary', 'us'} <= set(roots['pass'][3])
    if 'pass' in roots and checks['pass: results have the primary and US sections']:
        w, root, pdir, res, out, net = roots['pass']
        replay_checks(w, res, out, checks)
        C = res['criteria']
        checks['pass: every criterion true'] = C is not None and all(v is True for v in C.values()) and len(C) == 9
        N1 = len(json.load(open(os.path.join(pdir, 'capture-plan-009.json')))['phase1']['requests'])
        checks['pass: capture made phase-1 + plan2 requests, all 200, no retry'] = (
            len(net.calls) == N1 + res['us']['requests'] and res['us']['non_200'] == 0 and res['us']['requests'] == 444)
        spac = [b[3] - a[3] for a, b in zip(net.calls[:N1 - 1], net.calls[1:N1])]
        checks['pass: phase-1 spacing >= 1.1 s'] = min(spac) >= 1.1 - 1e-9
        checks['pass: US window starts 2025-09-01, 14 months'] = res['us']['window'][0] == '2025-09-01T00:00:00Z' and res['us']['months'] == 14
        checks['pass: the 15 Coinbase gaps are filled from Binance klines'] = len(res['gates']['B']['sol_candles_filled_from_binance']) == 15 and \
            not res['gates']['B']['sol_candles_missing']
        pc = res['us']['premium_checks']
        checks['pass: both sign/unit checks informative and passing near 1'] = pc['regression_pass'] is True and pc['level_pass'] is True and \
            abs((pc['beta'] or 0) - 1.0) < 0.01 and abs((pc['level_ratio'] or 0) - 1.0) < 0.01 and pc['days_used'] >= 400
        n_closed = sum(1 for t in range(kt(2025, 9, 1, 1), T1, HOUR) if closed(t))
        mb = res['us'].get('missing_hours_bounds') or {}
        checks['pass: phase 2 completed, every date an array, every day and month covered, only the Friday closures missing'] = \
            res['us']['phase2_stopped'] == 'COMPLETED' and res['us']['longest_missing_hours'] == 1 and n_closed == 61 and \
            res['us']['hours_with_funding'] == res['us']['hours'] - 61 and min(res['us']['monthly_coverage'].values()) > 0.99 and \
            len(res['us']['monthly_coverage']) == 14 and res['us']['days'] == 426 and not res['us']['days_below_min_hours'] and \
            res['us']['dates_without_events'] == {} and mb.get('hours') == 61 and \
            mb.get('criteria_low') == C and mb.get('criteria_high') == C and res['unresolved_by'] == {} and \
            res['us']['stats']['venue_short_initial_margin_raw'] == 4000 and res['us']['funding_interval_minutes'] == 60 and \
            pc['verdict'] == 'verified' and 'readings' not in res['us']
        checks['pass: cash source is FRED DGS3MO'] = res['gates']['B']['cash_source'] == 'FRED DGS3MO'
        checks['pass: inputs pinned in results'] = len(res['inputs_sha256']) == 1 + 60 + N1 + res['us']['requests']
        cd = lambda r: os.path.join(r, STUDY, CAPTURE_NAME)
        tamper(w, work, pdir_src, 'tamper_body', lambda r, p: open(os.path.join(cd(r), 'phase2-run-001', 'raw', '010.body'), 'ab').write(b' '),
               checks, cases, 'does not match')

        def wrap(orig):
            def p2(phase1_dir, plan):
                pl = orig(phase1_dir, plan)
                pl['requests'] = pl['requests'][:-1]
                return pl
            return p2
        w3 = dict(w, name='tamper_plan2')
        r3, p3 = build_root(w3, work, pdir_src)
        run_capture(w3, r3, p3, plan2_override=wrap)
        res3, _, _ = run_analyze(r3, p3, w3)
        checks['tamper_plan2: A gate (plan2 not reproduced)'] = res3['decision'] == 'INCOMPLETE (data gate: A provenance/custody)' and \
            any('plan2 is not reproduced' in p for p in res3['gates']['A']['problems'])
        cases['tamper_plan2'] = {'decision': res3['decision']}

        def tools(r, p):
            rp = os.path.join(cd(r), 'capture-record-009.json')
            R = json.load(open(rp))
            R['tools_sha256']['capture_009.py'] = '0' * 64
            open(rp, 'w').write(json.dumps(R, indent=1, sort_keys=True) + '\n')
        tamper(w, work, pdir_src, 'tamper_record_tools', tools, checks, cases, 'tool hashes')

        def body_rec(r, p):
            open(os.path.join(cd(r), 'phase1-run-001', 'raw', '005.body'), 'ab').write(b' ')
            rewrite_record(r, ['phase1-run-001/raw/005.body'])
        tamper(w, work, pdir_src, 'tamper_body_and_record', body_rec, checks, cases, 'does not match its receipt')

        def receipt_url(r, p):
            fp = os.path.join(cd(r), 'phase1-run-001', 'receipts.ndjson')
            lines = open(fp).read().split('\n')
            d = json.loads(lines[3])
            d['url'] = d['url'].replace('kobe', 'kobe2')
            lines[3] = json.dumps(d, sort_keys=True)
            open(fp, 'w').write('\n'.join(lines))
            rewrite_record(r, ['phase1-run-001/receipts.ndjson'])
        tamper(w, work, pdir_src, 'tamper_receipt_url', receipt_url, checks, cases, 'does not match the plan')

        def receipt_request_body(r, p):
            fp = os.path.join(cd(r), 'phase1-run-001', 'receipts.ndjson')
            lines = open(fp).read().split('\n')
            d = json.loads(lines[3])
            assert d['method'] == 'POST' and d['request_body_sha256']
            d['request_body_sha256'] = sha_b(b'{"bucket_type":"Daily","range_filter":{"start":"2020-01-01T00:00:00Z"}}')
            lines[3] = json.dumps(d, sort_keys=True)
            open(fp, 'w').write('\n'.join(lines))
            rewrite_record(r, ['phase1-run-001/receipts.ndjson'])
        tamper(w, work, pdir_src, 'tamper_receipt_request_body', receipt_request_body, checks, cases, 'does not match the plan')

        def stopped(r, p):
            fp = os.path.join(cd(r), 'phase2-run-001', 'STOPPED.json')
            d = json.load(open(fp))
            d['reads'] += 1
            open(fp, 'w').write(json.dumps(d, sort_keys=True) + '\n')
            rewrite_record(r, ['phase2-run-001/STOPPED.json'])
        tamper(w, work, pdir_src, 'tamper_stopped_reads', stopped, checks, cases, 'STOPPED reads')
        tamper(w, work, pdir_src, 'tamper_extra_file', lambda r, p: open(os.path.join(cd(r), 'notes.txt'), 'w').write('x'),
               checks, cases, 'listed files differ')
        tamper(w, work, pdir_src, 'tamper_inputs_manifest', lambda r, p: open(os.path.join(p, INPUTS_NAME), 'a').write(' '),
               checks, cases, 'frozen list: %s does not match' % INPUTS_NAME)
        tamper(w, work, pdir_src, 'wrong_record_pin', lambda r, p: None, checks, cases, 'record sha256 differs from the pin',
               pins=lambda r, p, rb: ('f' * 64, None))
        tamper(w, work, pdir_src, 'wrong_list_pin', lambda r, p: None, checks, cases, 'list sha256 differs from the pin',
               pins=lambda r, p, rb: (None, 'f' * 64))
        def phase2_removed(r, p):
            shutil.rmtree(os.path.join(cd(r), 'phase2-run-001'))
            rp = os.path.join(cd(r), 'capture-record-009.json')
            R = json.load(open(rp))
            R['files_sha256'] = {k: v for k, v in R['files_sha256'].items() if not k.startswith('phase2-run-001/')}
            open(rp, 'w').write(json.dumps(R, indent=1, sort_keys=True) + '\n')
        w5 = dict(w, name='tamper_phase2_removed')
        r5, p5 = build_root(w5, work, pdir_src)
        run_capture(w5, r5, p5)
        phase2_removed(r5, p5)
        res5, _, _ = run_analyze(r5, p5, w5)
        checks['tamper_phase2_removed: US venue unresolved (phase-2 run directory absent)'] = \
            res5['decision'].startswith('INCOMPLETE (US venue unverified') and 'phase-2 run directory absent' in res5['us']['gate']['problems']
        cases['tamper_phase2_removed'] = {'decision': res5['decision']}
        def stopped_reason(r, p):
            fp = os.path.join(cd(r), 'phase2-run-001', 'STOPPED.json')
            d = json.load(open(fp))
            d['reason'] = 'TIME_CAP'
            open(fp, 'w').write(json.dumps(d, sort_keys=True) + '\n')
            rewrite_record(r, ['phase2-run-001/STOPPED.json'])

        def receipts_dropped(r, p):
            run = os.path.join(cd(r), 'phase2-run-001')
            lines = [x for x in open(os.path.join(run, 'receipts.ndjson')).read().split('\n') if x]
            open(os.path.join(run, 'receipts.ndjson'), 'w').write('\n'.join(lines[:-1]) + '\n')
            d = json.load(open(os.path.join(run, 'STOPPED.json')))
            d['reads'] = len(lines) - 1
            open(os.path.join(run, 'STOPPED.json'), 'w').write(json.dumps(d, sort_keys=True) + '\n')
            rewrite_record(r, ['phase2-run-001/STOPPED.json', 'phase2-run-001/receipts.ndjson'])
        for nm, edit, frag in (('tamper_stopped_reason', stopped_reason, 'Phase 2 did not complete'),
                               ('tamper_phase2_receipts_dropped', receipts_dropped, 'receipts for')):
            w6 = dict(w, name=nm)
            r6, p6 = build_root(w6, work, pdir_src)
            run_capture(w6, r6, p6)
            edit(r6, p6)
            res6, _, _ = run_analyze(r6, p6, w6)
            probs = res6.get('us', {}).get('gate', {}).get('problems', [])
            checks['%s: US venue unresolved (%s), nothing else' % (nm, frag)] = res6['decision'].startswith('INCOMPLETE (US venue unverified') and \
                len(probs) == 1 and frag in probs[0] and res6['gates']['A']['pass'] is True
            cases[nm] = {'decision': res6['decision']}
        w7 = dict(w, name='tamper_inputs_alt_manifest')
        r7, p7 = build_root(w7, work, pdir_src)
        run_capture(w7, r7, p7)
        alt = os.path.join(p7, 'protocol-009-v1.6-inputs-alt.json')
        shutil.copyfile(os.path.join(p7, INPUTS_NAME), alt)
        res7, _, _ = run_analyze(r7, p7, w7, inputs=alt)
        checks['tamper_inputs_alt_manifest: a second manifest (even byte-identical) gates A'] = \
            res7['decision'] == 'INCOMPLETE (data gate: A provenance/custody)' and \
            res7['gates']['A']['problems'] == ['the inputs manifest is not the frozen %s named in the frozen list' % INPUTS_NAME]
        cases['tamper_inputs_alt_manifest'] = {'decision': res7['decision']}

        w8 = dict(w, name='tamper_list_without_manifest')
        r8, p8 = build_root(w8, work, pdir_src)
        run_capture(w8, r8, p8)
        lp8 = os.path.join(p8, LIST_NAME)
        open(lp8, 'w').write(''.join(ln + '\n' for ln in open(lp8).read().split('\n') if ln and not ln.endswith(INPUTS_NAME)))
        res8, _, _ = run_analyze(r8, p8, w8, list_pin=sha_f(lp8))
        checks['tamper_list_without_manifest: a pinned list that does not cover the manifest gates A'] = \
            res8['decision'] == 'INCOMPLETE (data gate: A provenance/custody)' and \
            'the inputs manifest is not the frozen %s named in the frozen list' % INPUTS_NAME in res8['gates']['A']['problems']
        cases['tamper_list_without_manifest'] = {'decision': res8['decision']}

        tamper(w, work, pdir_src, 'tamper_manifest_malformed', lambda r, p: open(os.path.join(p, INPUTS_NAME), 'w').write('{"sol": '),
               checks, cases, 'not a readable JSON object')

        def manifest_array(r, p):
            open(os.path.join(p, INPUTS_NAME), 'w').write('[1]\n')
            write_list(p)
        tamper(w, work, pdir_src, 'tamper_manifest_array', manifest_array, checks, cases, 'not a readable JSON object',
               pins=lambda r, p, rb: (None, sha_f(os.path.join(p, LIST_NAME))))

        def files_number(r, p):
            rp = os.path.join(cd(r), 'capture-record-009.json')
            R = json.load(open(rp))
            R['files_sha256'] = 5
            open(rp, 'w').write(json.dumps(R, indent=1, sort_keys=True) + '\n')
        tamper(w, work, pdir_src, 'tamper_files_sha256_number', files_number, checks, cases, 'files_sha256 is not an object')
        tamper(w, work, pdir_src, 'tamper_list_stray_line', lambda r, p: open(os.path.join(p, LIST_NAME), 'a').write('not a hash line\n'),
               checks, cases, 'unreadable line')

        def tools_list(r, p):
            rp = os.path.join(cd(r), 'capture-record-009.json')
            R = json.load(open(rp))
            R['tools_sha256'] = [R['tools_sha256']['capture_009.py']]
            open(rp, 'w').write(json.dumps(R, indent=1, sort_keys=True) + '\n')
        tamper(w, work, pdir_src, 'tamper_record_tools_list', tools_list, checks, cases, 'tool hashes')

        def plan2_no_requests(r, p):
            fp = os.path.join(cd(r), 'plan2-001', 'phase2-request-plan-009.json')
            d = json.load(open(fp))
            del d['requests']
            open(fp, 'w').write(json.dumps(d, indent=1, sort_keys=True) + '\n')
            rewrite_record(r, ['plan2-001/phase2-request-plan-009.json'])
        tamper(w, work, pdir_src, 'tamper_plan2_no_requests', plan2_no_requests, checks, cases, 'readable request list')
        w4 = dict(w, name='ds_store')
        r4, p4 = build_root(w4, work, pdir_src)
        run_capture(w4, r4, p4)
        open(os.path.join(cd(r4), '.DS_Store'), 'wb').write(b'\x00\x00\x00\x01Bud1')
        open(os.path.join(cd(r4), 'phase1-run-001', '._receipts.ndjson'), 'wb').write(b'x')
        res4, _, _ = run_analyze(r4, p4, w4)
        checks['ds_store: Finder files are ignored'] = res4['decision'] == res['decision'] and res4['primary']['S1'] == res['primary']['S1']
        cases['ds_store'] = {'decision': res4['decision']}
    for nm in ('neg_funding', 'liquidation', 'liquidation_mid', 'fill_spike', 'us_negative', 'us_low_funding', 'no_funding_drift', 'thin_carry', 'calm_drift',
               'fred_blocked', 'fred_html', 'early_instrument', 'us_bad_few', 'binance_out_of_window_bad', 'kobe_prelaunch_null',
               'first_late_august', 'us_offhour_few', 'us_gap_12h', 'us_9_months', 'us_noisy', 'us_zero_mean_ok', 'fred_blocked_flip',
               'fred_blocked_us_negative', 'us_missing_decides', 'us_dates_utc', 'us_dates_shifted', 'us_nontrading_400', 'us_neg_tail',
               'fred_blocked_fill_corner', 'us_nontrading_null', 'us_nontrading_204', 'us_low_noisy', 'us_no_marks', 'fred_blocked_no_marks',
               'cash_varying', 'interval_480', 'us_no_marks_negative', 'fred_blocked_no_marks_negative', 'us_nontrading_500',
               'us_nontrading_400_late_503'):
        if nm in roots:
            w, root, pdir, res, out, net = roots[nm]
            replay_checks(w, res, out, checks, us_first={'early_instrument': '2025-06-02', 'first_late_august': '2025-08-31',
                                                         'us_9_months': '2026-01-20'}.get(nm, '2025-08-18'))
    for nm in ('liquidation', 'liquidation_mid', 'fill_spike'):
        if nm in roots:
            checks['%s: at least one liquidation, C5 false' % nm] = roots[nm][3]['primary']['S1']['liquidations'] >= 1 and \
                roots[nm][3]['criteria']['C5_no_liquidation'] is False
    if 'us_low_funding' in roots:
        C = roots['us_low_funding'][3]['criteria']
        checks['us_low_funding: only C8 false'] = C['C8_us_venue_hurdle_and_funding'] is False and \
            all(v is True for k, v in C.items() if k != 'C8_us_venue_hurdle_and_funding')
    if 'us_negative' in roots:
        C = roots['us_negative'][3]['criteria']
        checks['us_negative: C8 false (negative US funding)'] = C['C8_us_venue_hurdle_and_funding'] is False and \
            roots['us_negative'][3]['us']['stats']['S1']['components_over_capital']['funding'] < 0
    if 'precedence' in roots:
        res = roots['precedence'][3]
        checks['precedence: a failed primary outranks an unresolved US venue'] = res['decision'] == 'NOT SUPPORTED' and \
            res['criteria']['C8_us_venue_hurdle_and_funding'] is None
    for nm, frag in (('us_sign_flip', 'sign or unit check failed'), ('us_percent', 'sign or unit check failed'),
                     ('us_bad_many', 'bad US entries'), ('last_session_early', 'covers'),
                     ('us_coverage', 'covers'), ('us_short', 'full months'), ('us_8_months', 'has 8 full months'),
                     ('us_tail_truncated', 'Phase 2 did not complete'), ('us_gap_96h', 'UTC days have fewer than 12 hours'),
                     ('us_day_thin', '1 UTC days have fewer than 12 hours with funding (first 2026-02-10)'), ('us_tail_empty', '1 UTC days have fewer than 12 hours with funding (first 2026-10-31)'),
                     ('us_head_empty', 'fewer than 12 hours with funding (first 2025-09-01)'),
                     ('us_first_day_thin', '1 UTC days have fewer than 12 hours with funding (first 2025-09-01)'),
                     ('us_last_day_thin', '1 UTC days have fewer than 12 hours with funding (first 2026-10-31)'), ('us_dates_failed', 'UTC days have fewer than 12 hours'),
                     ('us_object_body', '1 UTC days have fewer than 12 hours with funding (first 2026-03-04)'),
                     ('us_trading_date_null', '1 UTC days have fewer than 12 hours with funding (first 2026-03-04)'),
                     ('us_trading_date_503', '1 UTC days have fewer than 12 hours with funding (first 2026-03-04)'),
                     ('instrument_nan', 'US_SKIPPED_NO_UNIQUE_INSTRUMENT'), ('us_low_biased', 'sign or unit check failed'),
                     ('us_nontrading_500_late_503', '1 UTC days have fewer than 12 hours with funding (first 2026-09-16)'),
                     ('us_month_thin', 'less than 0.80 of the hours in 2026-01'), ('us_x12_noisy', 'sign or unit check failed'),
                     ('us_x12_zero_mean', 'sign or unit check failed'), ('instrument_unreadable', 'US_SKIPPED_NO_UNIQUE_INSTRUMENT'),
                     ('us_trading_date_400', '1 UTC days have fewer than 12 hours with funding (first 2026-03-04)')):
        if nm in roots:
            checks['%s: US gate names the cause' % nm] = any(frag in p for p in roots[nm][3]['us']['gate']['problems'])
    if 'us_coverage_overall' in roots:
        u = roots['us_coverage_overall'][3]['us']
        checks['us_coverage_overall: only the 0.90 overall rule binds (coverage in (0.80, 0.90), every month >= 0.80)'] = \
            u['gate']['problems'] == ['US funding covers %.4f of hours (min 0.90)' % u['coverage']] and 0.80 < u['coverage'] < 0.90 and \
            min(u['monthly_coverage'].values()) >= 0.80 and not u['days_below_min_hours']
    if 'us_bad_few' in roots:
        checks['us_bad_few: 3 bad entries absorbed'] = roots['us_bad_few'][3]['us']['bad_entries'] == 3
    if 'early_instrument' in roots:
        checks['early_instrument: window from 2025-09 with full coverage'] = roots['early_instrument'][3]['us'].get('window', [None])[0] == '2025-09-01T00:00:00Z' \
            and roots['early_instrument'][3]['us'].get('hours_with_funding') == roots['early_instrument'][3]['us'].get('hours', 0) - 61
    if 'first_late_august' in roots:
        r_ = roots['first_late_august'][3]['us']
        checks['first_late_august: the 2-day buffer moves the window to 2025-10 (13 months)'] = r_['window'][0] == '2025-10-01T00:00:00Z' and r_['months'] == 13
    if 'us_offhour_few' in roots:
        checks['us_offhour_few: 3 off-hour entries absorbed'] = roots['us_offhour_few'][3]['us']['bad_entries'] == 3
    for nm, frag in (('us_dup_conflict', 'conflicting duplicate'),):
        if nm in roots:
            checks['%s: US gate names the cause' % nm] = any(frag in p for p in roots[nm][3]['us']['gate']['problems'])
    for nm, frag in (('binance_offhour_in_window', 'within 60 s'), ('ratio_out_of_range', 'outside [1.0, 2.0]'), ('kobe_window_failed', 'not retrieved'),
                     ('sol_missing', 'missing from both'), ('kline_checksum_bad', 'CHECKSUM'), ('binance_gap', 'funding gap'),
                     ('ratio_stale', 'stale'), ('ratio_drop', 'falls'), ('cash_stale', 'stale'), ('fred_bad_rows', 'fred line')):
        if nm in roots:
            checks['%s: gate B names the cause' % nm] = any(frag in p for p in roots[nm][3]['gates']['B']['problems'])
    if 'thin_carry' in roots:
        C = roots['thin_carry'][3]['criteria']
        checks['thin_carry: C1 true, C2 false'] = C['C1_excess_ci_above_zero'] is True and C['C2_economic_hurdle_2pct'] is False
    for nm in ('fred_blocked', 'fred_html'):
        if nm in roots:
            checks['%s: cash falls back to 6.00%%' % nm] = roots[nm][3]['gates']['B']['cash_source'].startswith('fallback constant 6.00%')
    if 'formats' in roots and 'pass' in roots:
        a, b = roots['formats'][3], roots['pass'][3]
        checks['formats: same numbers as pass (format variants, decoy SOL contract)'] = (
            a['primary']['S1'] == b['primary']['S1'] and a['us'].get('stats', {}).get('S1') == b['us']['stats']['S1'] and \
            (a['us'].get('selected') or {}).get('symbol') == 'SLPZ30')
    for nm in ('binance_out_of_window_bad', 'kobe_prelaunch_null', 'us_bad_few'):
        if nm in roots and 'pass' in roots:
            checks['%s: out-of-window or absorbed defects leave the primary unchanged' % nm] = roots[nm][3]['primary']['S1'] == roots['pass'][3]['primary']['S1']
    if 'us_tail_truncated' in roots:
        u = roots['us_tail_truncated'][3]['us']
        checks['us_tail_truncated: TIME_CAP tail would clear the 0.90 coverage rule'] = u['phase2_stopped'] == 'TIME_CAP' and u['coverage'] >= 0.90 and \
            u['receipts'] < u['requests']
    if 'us_month_thin' in roots:
        u = roots['us_month_thin'][3]['us']
        checks['us_month_thin: only the monthly rule binds'] = u['coverage'] >= 0.90 and u['longest_missing_hours'] <= 72 and u['monthly_coverage']['2026-01'] < 0.80
    if 'us_gap_12h' in roots:
        u = roots['us_gap_12h'][3]['us']
        checks['us_gap_12h: a 12-hour hole in one day is allowed and bounded'] = u['longest_missing_hours'] == 12 and not u['days_below_min_hours'] and \
            u['missing_hours_bounds']['hours'] == 12 + 61 and roots['us_gap_12h'][3]['decision'].startswith('PROVISIONALLY SUPPORTED')
    if 'us_missing_decides' in roots:
        r_ = roots['us_missing_decides'][3]
        mb = r_['us']['missing_hours_bounds']
        checks['us_missing_decides: C8 false with missing hours unpaid, true at +A, unresolved'] = \
            mb['criteria_low']['C8_us_venue_hurdle_and_funding'] is False and mb['criteria_high']['C8_us_venue_hurdle_and_funding'] is True and \
            r_['criteria']['C8_us_venue_hurdle_and_funding'] is None and r_['us']['gate']['pass'] is True and \
            r_['decision'].startswith('INCOMPLETE (US venue unverified: hours without a US funding event decide C8')
    if 'us_bad_few' in roots:
        checks['us_bad_few: 3 missing hours (plus 61 closures) filled at both bounds, criteria unchanged'] = roots['us_bad_few'][3]['us']['missing_hours_bounds']['hours'] == 3 + 61 \
            and all(v is True for v in roots['us_bad_few'][3]['criteria'].values())
    if 'us_9_months' in roots:
        checks['us_9_months: 9 full months from 2026-02'] = roots['us_9_months'][3]['us']['months'] == 9 and \
            roots['us_9_months'][3]['us']['window'][0] == '2026-02-01T00:00:00Z'
    for nm, rp_, lp_ in (('us_noisy', None, True), ('us_x12_noisy', None, False), ('us_zero_mean_ok', True, None), ('us_x12_zero_mean', False, None)):
        if nm in roots:
            pc = roots[nm][3]['us']['premium_checks']
            checks['%s: regression %s, level %s' % (nm, rp_, lp_)] = pc['regression_pass'] is rp_ and pc['level_pass'] is lp_
    if 'us_zero_mean_ok' in roots:
        r_ = roots['us_zero_mean_ok'][3]
        checks['us_zero_mean_ok: US gate passes, C8 false'] = r_['us']['gate']['pass'] is True and r_['criteria']['C8_us_venue_hurdle_and_funding'] is False
    if 'fred_blocked_flip' in roots:
        r_ = roots['fred_blocked_flip'][3]
        cl = r_['cash_lower_bound']
        checks['fred_blocked_flip: C8 false at 6.00%, true at 0%, unresolved'] = cl['criteria_at_fallback']['C8_us_venue_hurdle_and_funding'] is False and \
            cl['criteria_at_lower_bound']['C8_us_venue_hurdle_and_funding'] is True and r_['criteria']['C8_us_venue_hurdle_and_funding'] is None and \
            r_['us']['gate']['pass'] is True
    if 'fred_blocked_us_negative' in roots:
        r_ = roots['fred_blocked_us_negative'][3]
        checks['fred_blocked_us_negative: C8 false at both cash bounds'] = r_['criteria']['C8_us_venue_hurdle_and_funding'] is False and \
            r_['cash_lower_bound']['criteria_at_lower_bound']['C8_us_venue_hurdle_and_funding'] is False
    if 'fred_blocked' in roots:
        checks['fred_blocked: every criterion true at both cash bounds'] = all(v is True for v in roots['fred_blocked'][3]['criteria'].values()) and \
            all(v is True for v in roots['fred_blocked'][3]['cash_lower_bound']['criteria_at_lower_bound'].values())
    if 'pass' in roots:
        checks['pass: no cash lower-bound evaluation when FRED is retrieved'] = 'cash_lower_bound' not in roots['pass'][3]
    # v1.4: trading dates, no-session answers, the joint corner and the two-tailed fill bound
    nontrading = [d for d in (iday(kt(2025, 8, 18) + i * DAY) for i in range(444)) if not trading_day(kt(*(int(x) for x in d.split('-'))))]
    kinds = {'us_dates_utc': None, 'us_dates_shifted': None, 'us_nontrading_400': 'status 400', 'us_nontrading_404': 'status 404',
             'us_nontrading_null': '200 body not a JSON array', 'us_nontrading_empty': '200 body not a JSON array', 'us_nontrading_204': 'status 204',
             'us_nontrading_errobj': '200 body not a JSON array', 'us_nontrading_422': 'status 422', 'interval_480': None,
             'us_nontrading_500': 'status 500', 'us_nontrading_429': 'status 429', 'us_nontrading_400_late_503': 'status 400'}
    for nm, kind in kinds.items():
        if nm in roots and 'pass' in roots:
            a, b = roots[nm][3], roots['pass'][3]
            ns = len(nontrading) if kind else 0
            checks['%s: same US numbers as pass (%d dates without events)' % (nm, ns)] = a['us']['gate']['pass'] is True and \
                a['us']['stats'] == b['us']['stats'] and a['criteria'] == b['criteria'] and \
                a['us']['dates_without_events'] == ({kind: ns} if kind else {}) and \
                a['us']['non_200'] == (ns if kind and kind.startswith('status') else 0) and len(nontrading) == 137 and a['us']['bad_entries'] == 0 and \
                a['us']['funding_interval_minutes'] == (480 if nm == 'interval_480' else 60)
    for nm, kind in (('us_trading_date_400', 'status 400'), ('us_trading_date_null', '200 body not a JSON array'), ('us_trading_date_503', 'status 503'),
                     ('us_object_body', '200 body not a JSON array')):
        if nm in roots:
            u = roots[nm][3]['us']
            checks['%s: a trading date answered %s is a date without events, gated by the day rule' % (nm, kind)] = \
                u['dates_without_events'] == {kind: 1} and u['dates_without_events_first'] == {kind: ['2026-03-04']} and \
                u['days_below_min_hours'] == ['2026-03-04'] and u['bad_entries'] == 0
    if 'us_low_noisy' in roots:
        r_ = roots['us_low_noisy'][3]
        pc, rd = r_['us']['premium_checks'], r_['us'].get('readings') or {}
        checks['us_low_noisy: unverifiable (2 <= |level t| < 5, no informative regression); C8 and C9 false under every reading -> NOT SUPPORTED'] = \
            pc['verdict'] == 'unverifiable' and 2 <= abs(pc['level_t'] or 0) < 5 and pc['regression_pass'] is None and \
            r_['us']['gate']['pass'] is True and len(rd.get('criteria', {})) == 12 and \
            all(v['C8_us_venue_hurdle_and_funding'] is False for v in rd['criteria'].values()) and \
            r_['criteria']['C8_us_venue_hurdle_and_funding'] is False and r_['unresolved_by'] == {}
    for nm, n_ in (('us_no_marks', 12), ('fred_blocked_no_marks', 24)):
        if nm in roots:
            r_ = roots[nm][3]
            rd = r_['us'].get('readings') or {}
            k8 = 'C8_us_venue_hurdle_and_funding'
            checks['%s: no marks -> unverifiable; C8 true as published, false sign-flipped -> unresolved by the reading' % nm] = \
                r_['us']['premium_checks']['verdict'] == 'unverifiable' and r_['us']['gate']['pass'] is True and \
                len(rd.get('criteria', {})) == n_ and rd['criteria']['x-1'][k8] is False and r_['criteria'][k8] is None and \
                k8 in r_['unresolved_by'].get('reading', []) and 'the reading of the rate (x1, x-1, /100, /12, /24) decides C8' in r_['decision']
    if 'us_low_biased' in roots:
        u = roots['us_low_biased'][3]['us']
        pc = u['premium_checks']
        checks['us_low_biased: a +0.14 bp snapshot bias at a 0.12 bp premium fails the level check (kept, disclosed): no readings'] = \
            pc['verdict'] == 'failed' and pc['level_pass'] is False and 0.4 < (pc['level_ratio'] or 0) < 0.5 and abs(pc['level_t'] or 0) >= 5 and \
            'readings' not in u and u['gate']['pass'] is False and roots['us_low_biased'][3]['criteria']['C8_us_venue_hurdle_and_funding'] is None
    for nm, tag in (('us_no_marks_negative', 'x-1'), ('fred_blocked_no_marks_negative', 'x-1_at_lower_cash')):
        if nm in roots:
            r_ = roots[nm][3]
            rd, k8 = r_['us'].get('readings') or {}, 'C8_us_venue_hurdle_and_funding'
            cr = rd.get('criteria', {})
            checks['%s: C8 false as published, true only at %s (with its fills) -> unresolved by the reading, not NOT SUPPORTED' % (nm, tag)] = \
                r_['us']['premium_checks']['verdict'] == 'unverifiable' and cr.get(tag, {}).get(k8) is True and \
                set(t_ for t_, v_ in cr.items() if v_[k8] is True) == {tag, tag.replace('x-1', 'x-1_fill_low'), tag.replace('x-1', 'x-1_fill_high')} and \
                r_['criteria'][k8] is None and \
                k8 in r_['unresolved_by'].get('reading', []) and (nm != 'fred_blocked_no_marks_negative' or
                                                                 r_['cash_lower_bound']['criteria_at_lower_bound'][k8] is False)
    if 'us_nontrading_500_late_503' in roots:
        u = roots['us_nontrading_500_late_503'][3]['us']
        checks['us_nontrading_500_late_503: 500s on non-trading dates use up the retry budget; a transient 503 later loses its date'] = \
            u['dates_without_events'] == {'status 500': 137, 'status 503': 1} and u['dates_without_events_first']['status 503'] == ['2026-09-16'] and \
            u['days_below_min_hours'] == ['2026-09-16']
    if 'instrument_nan' in roots:
        r_ = roots['instrument_nan'][3]
        checks['instrument_nan: a NaN in the instrument body leaves no instrument, without a crash'] = r_['gates']['A']['pass'] is True and \
            r_['us']['gate']['pass'] is False
    if 'fred_blocked_fill_corner' in roots:
        r_ = roots['fred_blocked_fill_corner'][3]
        mb, cl, k8 = r_['us']['missing_hours_bounds'], r_['cash_lower_bound'], 'C8_us_venue_hurdle_and_funding'
        checks['fred_blocked_fill_corner: C8 false at 6.00% (all fills) and at 0% unfilled, true only at 0% with +A, named jointly'] = \
            cl['criteria_at_fallback'][k8] is False and cl['criteria_at_lower_bound'][k8] is False and mb['criteria_low'][k8] is False and \
            mb['criteria_high'][k8] is False and mb['criteria_low_at_lower_cash'][k8] is False and mb['criteria_high_at_lower_cash'][k8] is True and \
            r_['criteria'][k8] is None and r_['unresolved_by'] == {'cash': ['C9_us_10k_contracts'], 'cash_fill': [k8, 'C9_us_10k_contracts']} and \
            'together decide C8 (0.00% cash' in r_['decision']
    if 'us_neg_tail' in roots:
        r_ = roots['us_neg_tail'][3]
        mb, k8 = r_['us']['missing_hours_bounds'], 'C8_us_venue_hurdle_and_funding'
        checks['us_neg_tail: A is the lower tail (|1st pct| > 99th), C8 true unfilled, false at -A'] = close(mb['rate_bound'], NEG_TAIL) and \
            r_['us']['stats']['S1']['annualized_mean_x'] >= 0.03 and mb['criteria_low'][k8] is False and mb['criteria_high'][k8] is True and \
            r_['criteria'][k8] is None and r_['unresolved_by'] == {'fill': [k8, 'C9_us_10k_contracts']}
    if 'no_funding_drift' in roots:
        checks['no_funding_drift: hedge-drift rebalances occur'] = roots['no_funding_drift'][3]['primary']['S1']['rebalances'] > 0
    if 'calm_drift' in roots:
        ev = open(os.path.join(roots['calm_drift'][4], 'events-primary-S1.csv')).read().splitlines()[1:]
        rs = [e.split(',')[2] for e in ev if e.split(',')[1] == 'rebalance']
        checks['calm_drift: S1 rebalances are mostly hedge drift (>= 3, >= half)'] = rs.count('hedge_drift') >= 3 and 2 * rs.count('hedge_drift') >= len(rs)
    return checks, cases


# ---------------- unit tests of the pure functions ----------------
def unit_tests(pdir_src, checks):
    pm = load(os.path.join(pdir_src, 'p009.py'), 'p009_units')
    checks['unit: parse_iso variants'] = (pm.parse_iso('2025-08-15T22:55:06Z') == kt(2025, 8, 15, 22, 55) + 6 and
                                          pm.parse_iso('2025-08-15T22:55:06.999Z') == kt(2025, 8, 15, 22, 55) + 6 and
                                          pm.parse_iso('2025-08-15T22:55:06+00:00') == kt(2025, 8, 15, 22, 55) + 6 and
                                          pm.parse_iso('2025-08-15T22:55:06') is None and pm.parse_iso('2025-08-15T22:55:06-05:00') is None)
    checks['unit: day_key with a time part'] = pm.day_key('2025-08-18T00:00:00Z') == kt(2025, 8, 18) and pm.day_key('2025-8-18') is None
    checks['unit: num'] = pm.num('0.000100') == 0.0001 and pm.num(True) is None and pm.num('1e-5') == 1e-5 and pm.num('nan') is None and pm.num('') is None
    pr = []
    sel, c = pm.select_instrument(json.dumps([dict(SOL_PERP, contract_unit='SOL', is_perp='TRUE', symbol='SLP-PERP'), BTC_PERP]).encode(), pr)
    checks['unit: instrument rule (string true, dashed symbol)'] = sel is not None and sel['symbol'] == 'SLP-PERP' and not pr
    checks['unit: block bootstrap of a constant'] = pm.block_boot([0.01] * 47) == {'lo95': 0.01, 'hi95': 0.01}
    checks['unit: month starts and US start rule'] = len(pm.month_starts(pm.T0, pm.T1)) == 48 and \
        pm.first_month_start_at_or_after(kt(2025, 8, 20)) == kt(2025, 9, 1) and pm.first_month_start_at_or_after(kt(2025, 9, 1)) == kt(2025, 9, 1)
    cp = []
    cash = pm.cash_path({kt(2024, 1, 2): 5.0, kt(2024, 1, 3): 4.0}, kt(2024, 1, 3), kt(2024, 1, 5), cp, 'c')
    checks['unit: cash publication lag'] = cash[kt(2024, 1, 3)] == 5.0 / 100 / 365 and cash[kt(2024, 1, 4)] == 4.0 / 100 / 365 and not cp
    # klines: ms and microsecond timestamps, header row, checksum
    for micro in (False, True):
        lines = 'open_time,open,high,low,close,volume\n%d,10,11,9,10.5,1\n' % ((kt(2025, 10, 1) * (1000000 if micro else 1000)))
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, 'w', zipfile.ZIP_STORED) as z:
            z.writestr('SOLUSDT-1h-2025-10.csv', lines)
        zb = buf.getvalue()
        kp = []
        rows = pm.parse_klines(zb, (sha_b(zb) + '  x.zip\n').encode(), '2025-10', kp)
        checks['unit: klines %s' % ('microseconds' if micro else 'milliseconds')] = rows == {kt(2025, 10, 1): (10.0, 11.0, 9.0, 10.5)} and not kp
    # premium checks (daily means; regression with the noise correction; level ratio)
    def series(n_days, rate_fn, mark_fn):
        ev, mk = {}, {}
        for i in range(n_days * 24):
            t = kt(2025, 9, 1) + i * HOUR
            r, x = rate_fn(t), mark_fn(t)
            ev[t], mk[t] = r, (100.0 * (1 + 24 * x), 100.0)
        return ev, mk
    vary = lambda t: 1e-5 + 6e-6 * ((((t // DAY) % 7) - 3) / 3.0)
    zero = lambda t: 6e-6 * ((((t // DAY) % 7) - 3) / 3.0)
    flat = lambda t: 1.25e-5
    nz = lambda t: 2.5e-5 * (2.0 * mul32(t // HOUR + 7919)() - 1.0)
    ev, mk = series(200, vary, vary)
    out, pp = pm.premium_checks(ev, mk)
    checks['unit: premium checks pass exact marks (both informative, slope and ratio 1)'] = not pp and out['verdict'] == 'verified' and out['beta'] is not None and \
        abs(out['beta'] - 1) < 1e-6 and out['level_ratio'] is not None and abs(out['level_ratio'] - 1) < 1e-6 and out['days_used'] == 200 and \
        out['regression_pass'] is True and out['level_pass'] is True
    out, pp = pm.premium_checks({t: -v for t, v in ev.items()}, mk)
    checks['unit: premium checks reject a flipped sign'] = any('sign or unit check failed' in p for p in pp) and out['verdict'] == 'failed' and out['regression_pass'] is False \
        and out['level_pass'] is False
    out, pp = pm.premium_checks({t: 100 * v for t, v in ev.items()}, mk)
    checks['unit: premium checks reject percent units'] = any('sign or unit check failed' in p for p in pp)
    out, pp = pm.premium_checks({t: 12 * v for t, v in ev.items()}, mk)
    checks['unit: premium checks reject a 12x (12-hour) rate'] = any('sign or unit check failed' in p for p in pp) and abs(out['beta'] - 12) < 1e-3
    ev2, mk2 = series(200, zero, lambda t: zero(t) + nz(t))
    out, pp = pm.premium_checks({t: 12 * v for t, v in ev2.items()}, mk2)
    checks['unit: 12x caught by the regression alone (mean premium near 0)'] = out['level_pass'] is None and out['regression_pass'] is False and \
        any('sign or unit check failed' in p for p in pp)
    out, pp = pm.premium_checks(ev2, mk2)
    checks['unit: correct unit passes on the regression alone under noise'] = not pp and out['level_pass'] is None and out['regression_pass'] is True \
        and 0.8 < out['beta'] < 1.25
    ev3, mk3 = series(200, flat, lambda t: flat(t) + nz(t))
    out, pp = pm.premium_checks(ev3, mk3)
    checks['unit: correct unit passes on the level alone under noise'] = not pp and out['regression_pass'] is None and out['level_pass'] is True
    out, pp = pm.premium_checks({t: 12 * v for t, v in ev3.items()}, mk3)
    checks['unit: 12x caught by the level alone (no daily variation)'] = out['regression_pass'] is None and out['level_pass'] is False and \
        any('sign or unit check failed' in p for p in pp)
    ev5, mk5 = series(200, lambda t: 1.5e-6, lambda t: 1.5e-6 + nz(t))
    out5, pp5 = pm.premium_checks(ev5, mk5)
    checks['unit: the level check is informative at |t| >= 5 (here between 5 and 50)'] = not pp5 and out5['level_pass'] is True and \
        5 <= abs(out5['level_t'] or 0) < 50
    ev4, mk4 = series(200, lambda t: 0.0, nz)
    out, pp = pm.premium_checks({t: 1e-9 for t in ev4}, mk4)
    checks['unit: no informative check -> unverifiable (a verdict, not a gate problem)'] = not pp and out['verdict'] == 'unverifiable' and \
        out['unverifiable_reason'].startswith('daily |corr| below 0.5') and out['regression_pass'] is None and out['level_pass'] is None
    out, pp = pm.premium_checks(*series(119, vary, vary))
    checks['unit: premium checks need 120 days'] = not pp and out['verdict'] == 'unverifiable' and out['unverifiable_reason'].startswith('119 days')
    ev6, mk6 = series(200, lambda t: 7e-7, lambda t: 7e-7 + nz(t))
    out6, pp6 = pm.premium_checks(ev6, mk6)
    checks['unit: the level check is not informative at 2 <= |t| < 5'] = not pp6 and 2 <= abs(out6['level_t'] or 0) < 5 and \
        out6['level_pass'] is None and out6['regression_pass'] is None and out6['verdict'] == 'unverifiable'
    checks['unit: quantile index floor(q(n-1) + 0.5)'] = pm.quantile(list(range(11)), 0.25) == 3 and pm.quantile(list(range(11)), 0.99) == 10 and \
        pm.quantile(list(range(11)), 0.01) == 0 and pm.quantile(list(range(101)), 0.01) == 1
    evh, mkh = series(200, lambda t: 1.2e-4 + vary(t), lambda t: 1.2e-4 + vary(t))
    out, pp = pm.premium_checks(evh, mkh)
    checks['unit: |mean rate| x 8760 above 1 fails alone'] = len(pp) == 1 and 'annualizes' in pp[0] and out['regression_pass'] is True
    evd = {t: v for t, v in ev.items() if (t // HOUR) % 24 >= 13}
    out, pp = pm.premium_checks(evd, mk)
    checks['unit: days with fewer than 12 marked events are not used'] = out['days_used'] == 0 and not pp and \
        out['verdict'] == 'unverifiable' and out['unverifiable_reason'].startswith('0 days')
    # parsers: the US, Jito and Binance rules
    u0, u1 = kt(2025, 9, 1), kt(2025, 9, 2)
    ent = lambda t, **k: dict({'symbol': 'SLPZ30', 'funding_rate': '0.00001', 'event_time': iso(t)}, **k)
    body = json.dumps([ent(u0 + HOUR), ent(u0 + 2 * HOUR, symbol='BIPZ30'), ent(u0 + 3 * HOUR, funding_rate='0.02'),
                       ent(u0 + 4 * HOUR, event_time='yesterday'), ent(u0 - 5 * HOUR, symbol='BIPZ30'), ent(u0 + 5 * HOUR, funding_rate='x')]).encode()
    cp = []
    ev_, mk_, bad_ = pm.parse_cde([('r', json.loads(body))], 'SLPZ30', u0, u1, cp)
    checks['unit: US entries of another symbol, |rate| > 1%, or an unreadable rate or time are bad'] = \
        sorted(ev_) == [u0 + HOUR] and bad_ == 4 and not cp
    checks['unit: a Phase-2 answer is an array only when it parses as a JSON list'] = \
        [pm.cde_array(b_) for b_ in (b'[]', b'[1]', b'null', b'', b'{"message":"x"}', b'<html>', None, b'"[]"')] == \
        [[], [1], None, None, None, None, None, None]
    cp = []
    pm.parse_cde([('r', [ent(u0 + HOUR), ent(u0 + HOUR, funding_rate='0.00002')])], 'SLPZ30', u0, u1, cp)
    checks['unit: conflicting US duplicates are a problem'] = any('conflicting duplicate' in p for p in cp)
    kp = []
    pm.parse_kobe([('k', json.dumps({'ratios': [{'data': 1.1, 'date': iso(kt(2024, 1, 1, 22, 55))}, {'data': 1.2, 'date': iso(kt(2024, 1, 1, 22, 55))}]}))], kp)
    checks['unit: conflicting Jito duplicates are a problem'] = any('conflicting duplicate' in p for p in kp)
    kp = []
    got = pm.parse_kobe([('k', json.dumps({'ratios': [{'data': 1.1, 'date': 'Jan 1'}, {'data': 9.9, 'date': iso(kt(2021, 1, 1))}]}))], kp)
    checks['unit: an unreadable Jito date is a problem; out-of-range dates are ignored'] = got == [] and len(kp) == 1 and 'no readable date' in kp[0]
    tmp = tempfile.mkdtemp(prefix='p009-units-')
    try:
        rows = ['calc_time,funding_interval_hours,last_funding_rate']
        for t in range(kt(2024, 1, 1), kt(2024, 1, 3), 8 * HOUR):
            rows.append('%d,8,0.0001' % (t * 1000))
        rows.append('%d,8,0.0002' % (kt(2024, 1, 1, 8) * 1000))            # conflicting duplicate in the window
        rows.append('%d,8,0.0150' % (kt(2024, 1, 2, 16) * 1000 + 5))       # |rate| above 1% in the window
        rows.append('%d,8,0.0150' % (kt(2022, 11, 1) * 1000))              # outside the window: ignored
        open(os.path.join(tmp, 'b.csv'), 'w').write('\n'.join(rows) + '\n')
        bp = []
        evb = pm.parse_binance(tmp, ['b.csv'], bp)
        checks['unit: Binance in-window duplicates and |rate| > 1% are problems; out-of-window rows ignored'] = \
            any('conflicting duplicate' in p for p in bp) and any('rate or interval' in p for p in bp) and len(bp) == 2 and len(evb) == 6
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    ts_, gap_ = pm.fund_gaps({pm.T0 + 9 * HOUR: 1e-4, pm.T0 + 17 * HOUR: 1e-4}, pm.T0, pm.T0 + 25 * HOUR)
    checks['unit: the Binance gap rule includes the window edges'] = gap_ == 9 * HOUR
    rp = []
    T4 = [(kt(2024, 1, 1) + k * DAY, 1.0, 1.0) for k in range(8)]
    pm.ratio_path([(kt(2024, 1, 1) - HOUR + k * DAY, 1.5 * (1 - 0.0005) ** k) for k in range(8)], T4, rp, 'r')
    rq = []
    pm.ratio_path([(kt(2024, 1, 1) - HOUR + k * DAY, 1.5 * (1 - 0.0005 * (k == 3))) for k in range(8)], T4, rq, 'r')
    checks['unit: a creeping ratio fall below the running maximum is a problem; a 0.05% dip is not'] = len(rp) == 1 and 'running maximum' in rp[0] and not rq
    pr = []
    sel, c = pm.select_instrument(json.dumps([dict(SOL_PERP, symbol='SLLZ30', first_trading_session_date='soon'), SOL_PERP]).encode(), pr)
    checks['unit: an unreadable SOL perp candidate means no instrument'] = sel is None and any('no instrument' in p for p in pr)
    t0 = kt(2025, 1, 1)
    T = [(t0 + k * HOUR, 100.0, 100.0) for k in range(4)]
    a = pm.simulate(T, [1.0] * 4, {}, (0.0, 0.0))
    b = pm.simulate(T, [1.0] * 4, {t0: 0.5, t0 + 3 * HOUR: 0.5}, (0.0, 0.0))
    checks['unit: funding at the window edges is ignored'] = a['E_final'] == b['E_final'] and b['components']['funding'] == 0.0
    c = pm.simulate(T, [1.0] * 4, {t0 + HOUR: -0.9}, (0.0, 0.0))
    lq = [e for e in c['events'] if e['kind'] == 'liquidation']
    checks['unit: a margin already below maintenance at the open liquidates at the open'] = c['liquidations'] == 1 and len(lq) == 1 and lq[0]['price'] == 100.0
    # criteria and decision: each criterion alone, and the precedence
    good = {'mean_x': 0.005, 'ci_x': {'lo95': 0.001, 'hi95': 0.009}, 'annualized_mean_x': 0.06, 'mean_x_half1': 0.004, 'mean_x_half2': 0.006,
            'liquidations': 0, 'max_drawdown_daily': -0.02, 'mean_x_without_top3': 0.004, 'components_over_capital': {'funding': 0.1}}
    us_good = {'S1': dict(good), 'integer_contracts_usd_10000': dict(good)}
    prim = {'S1': dict(good), 'S3': dict(good)}
    C = pm.criteria(prim, us_good)
    checks['unit: all criteria true -> PROVISIONALLY SUPPORTED'] = all(v is True for v in C.values()) and pm.decide(C, []) == pm.SUPPORTED
    variants = [('C1_excess_ci_above_zero', 'S1', {'ci_x': {'lo95': -0.0001, 'hi95': 0.01}}), ('C1_excess_ci_above_zero', 'S1', {'mean_x': -0.0001}),
                ('C2_economic_hurdle_2pct', 'S1', {'annualized_mean_x': 0.0199}), ('C3_both_halves', 'S1', {'mean_x_half1': -0.0001}),
                ('C3_both_halves', 'S1', {'mean_x_half2': 0.0}), ('C4_stress_costs_S3', 'S3', {'mean_x': 0.0}),
                ('C5_no_liquidation', 'S1', {'liquidations': 1}), ('C6_drawdown_within_10pct', 'S1', {'max_drawdown_daily': -0.1001}),
                ('C7_not_top3_driven', 'S1', {'mean_x_without_top3': 0.0}), ('C7_not_top3_driven', 'S1', {'mean_x_without_top3': None})]
    for key, leg, mod in variants:
        p2 = {'S1': dict(good), 'S3': dict(good)}
        p2[leg] = dict(p2[leg], **mod)
        C = pm.criteria(p2, us_good)
        checks['unit: only %s false (%s)' % (key, json.dumps(mod, sort_keys=True))] = C[key] is False and \
            all(v is True for k, v in C.items() if k != key) and pm.decide(C, []) == 'NOT SUPPORTED'
    checks['unit: C6 boundary -0.10 passes'] = pm.criteria({'S1': dict(good, max_drawdown_daily=-0.10), 'S3': dict(good)}, us_good)['C6_drawdown_within_10pct'] is True
    for key, sub, mod in (('C8_us_venue_hurdle_and_funding', 'S1', {'annualized_mean_x': 0.0199}),
                          ('C8_us_venue_hurdle_and_funding', 'S1', {'components_over_capital': {'funding': -1e-9}}),
                          ('C9_us_10k_contracts', 'integer_contracts_usd_10000', {'annualized_mean_x': -1e-9}),
                          ('C9_us_10k_contracts', 'integer_contracts_usd_10000', {'liquidations': 1})):
        u2 = {'S1': dict(good), 'integer_contracts_usd_10000': dict(good)}
        u2[sub] = dict(u2[sub], **mod)
        C = pm.criteria(prim, u2)
        checks['unit: only %s false (%s)' % (key, json.dumps(mod, sort_keys=True))] = C[key] is False and \
            all(v is True for k, v in C.items() if k != key)
    C = pm.criteria(prim, None)
    checks['unit: US unresolved -> INCOMPLETE'] = C['C8_us_venue_hurdle_and_funding'] is None and pm.decide(C, ['x']).startswith('INCOMPLETE (US venue unverified')
    C = pm.criteria({'S1': dict(good, liquidations=2), 'S3': dict(good)}, None)
    checks['unit: precedence (a false criterion outranks an unresolved one)'] = pm.decide(C, ['x']) == 'NOT SUPPORTED'
    hi = pm.criteria({'S1': dict(good, annualized_mean_x=0.01), 'S3': dict(good)}, us_good)
    lo = pm.criteria(prim, us_good)
    M, und = pm.merge_bounds(hi, {'cash': [lo]})
    checks['unit: a criterion that differs between the cash bounds is unresolved -> INCOMPLETE (cash)'] = und == {'cash': ['C2_economic_hurdle_2pct']} and \
        M['C2_economic_hurdle_2pct'] is None and pm.decide(M, [], und.get('cash', [])).startswith('INCOMPLETE (cash series not retrieved: C2 differ between 6.00% and 0.00%')
    M2, und2 = pm.merge_bounds(pm.criteria({'S1': dict(good, annualized_mean_x=0.01), 'S3': dict(good)}, None), {'cash': [pm.criteria(prim, None)]})
    d2 = pm.decide(M2, ['y'], und2.get('cash', []))
    checks['unit: US and cash both unresolved are both named'] = d2.startswith('INCOMPLETE (US venue unverified: y | cash series not retrieved')
    M3, und3 = pm.merge_bounds(pm.criteria({'S1': dict(good, liquidations=1, annualized_mean_x=0.01), 'S3': dict(good)}, us_good),
                               {'cash': [pm.criteria({'S1': dict(good, liquidations=1), 'S3': dict(good)}, us_good)]})
    checks['unit: a criterion false at both cash bounds outranks a cash-unresolved one'] = pm.decide(M3, [], und3.get('cash', [])) == 'NOT SUPPORTED'
    M4, und4 = pm.merge_bounds(lo, {'cash': [lo], 'fill': [lo, lo]})
    checks['unit: equal bounds leave the criteria unchanged'] = M4 == lo and und4 == {} and pm.decide(M4, []) == pm.SUPPORTED
    u_lo = {'S1': dict(good, annualized_mean_x=0.01), 'integer_contracts_usd_10000': dict(good)}
    M5, und5 = pm.merge_bounds(lo, {'fill': [pm.criteria(prim, u_lo), lo]})
    d5 = pm.decide(M5, [], (), und5.get('fill', []))
    checks['unit: a US criterion that differs between the missing-hour fills is unresolved'] = und5 == {'fill': ['C8_us_venue_hurdle_and_funding']} and \
        d5 == 'INCOMPLETE (US venue unverified: hours without a US funding event decide C8)'
    M6, und6 = pm.merge_bounds(hi, {'cash': [lo], 'fill': [pm.criteria({'S1': dict(good, annualized_mean_x=0.01), 'S3': dict(good)}, u_lo)]})
    d6 = pm.decide(M6, [], und6.get('cash', []), und6.get('fill', []))
    checks['unit: fill and cash causes are both named'] = d6.startswith('INCOMPLETE (US venue unverified: hours without a US funding event decide C8 | cash series')
    b7, t7 = pm.criteria(prim, u_lo), pm.criteria(prim, us_good)
    M7, und7 = pm.merge_bounds(b7, {'cash': [b7], 'fill': [b7, b7], 'cash_fill': [b7, t7]})
    d7 = pm.decide(M7, [], und7.get('cash', []), und7.get('fill', []), und7.get('cash_fill', []))
    checks['unit: a criterion that differs only at 0% cash with the fill is unresolved and named as the joint cause'] = \
        und7 == {'cash_fill': ['C8_us_venue_hurdle_and_funding']} and M7['C8_us_venue_hurdle_and_funding'] is None and \
        d7 == 'INCOMPLETE (cash series not retrieved and hours without a US funding event together decide C8 (0.00% cash with the missing hours at -A or +A))'
    M8, und8 = pm.merge_bounds(b7, {'cash': [t7], 'cash_fill': [t7, t7]})
    d8 = pm.decide(M8, [], und8.get('cash', []), und8.get('fill', []), und8.get('cash_fill', []))
    checks['unit: a criterion already cash-unresolved is not named twice'] = d8 == 'INCOMPLETE (cash series not retrieved: C8 differ between 6.00% and 0.00% cash)'
    checks['unit: venue margin read as integer basis points in [1, 10000], else unknown'] = \
        [pm.venue_margin(v) for v in (5000, '5000', 4000, 1, 10000, 10001, 0.4, '40.5', 0, -5, None, True, 'x')] == \
        [0.5, 0.5, 0.4, 0.0001, 1.0, None, None, None, None, None, None, None, None]
    for tag_, raw_ in (('NaN', b'NaN'), ('Infinity', b'Infinity'), ('1e999', b'1e999')):
        pr_ = []
        body_ = json.dumps([SOL_PERP]).encode().replace(b'"short_initial_margin": 4000', b'"short_initial_margin": ' + raw_)
        sel_, c_ = pm.select_instrument(body_, pr_)
        checks['unit: an instrument body holding %s is not read (no instrument, a problem, no crash)' % tag_] = \
            raw_ in body_ and sel_ is None and any('non-finite' in p for p in pr_)
    # readings of an unverifiable rate: a value is kept only when every reading agrees
    M9, und9 = pm.merge_bounds(t7, {'reading': [b7, t7]})
    d9 = pm.decide(M9, [], (), (), (), und9.get('reading', []), '0 days with >= 12 marked events (min 120)')
    checks['unit: a criterion that differs between readings is unresolved and named'] = und9 == {'reading': ['C8_us_venue_hurdle_and_funding']} and \
        d9 == 'INCOMPLETE (US funding sign and unit unverifiable (0 days with >= 12 marked events (min 120)): the reading of the rate ' \
              '(x1, x-1, /100, /12, /24) decides C8)'
    M10, und10 = pm.merge_bounds(b7, {'reading': [b7, b7, b7, b7]})
    checks['unit: readings that agree on a false C8 give NOT SUPPORTED'] = und10 == {} and M10['C8_us_venue_hurdle_and_funding'] is False and \
        pm.decide(M10, [], (), (), (), und10.get('reading', []), 'r') == 'NOT SUPPORTED'
    M11, und11 = pm.merge_bounds(t7, {'fill': [b7, t7], 'reading': [b7]})
    d11 = pm.decide(M11, [], (), und11.get('fill', []), (), und11.get('reading', []), 'r')
    checks['unit: reading and fill causes are both named'] = und11 == {'fill': ['C8_us_venue_hurdle_and_funding'], 'reading': ['C8_us_venue_hurdle_and_funding']} and \
        'the reading of the rate (x1, x-1, /100, /12, /24) decides C8' in d11 and 'hours without a US funding event decide C8' in d11 and \
        d11.startswith('INCOMPLETE (US funding sign and unit unverifiable (r): ') and pm.US_READINGS == ((1.0, 'x1'), (-1.0, 'x-1'), (0.01, '/100'), (1.0 / 12.0, '/12'), (1.0 / 24.0, '/24'))
    checks['unit: FRED header DATE,DGS3MO accepted; a blank value is a missing day'] = pm.fred_header_ok('DATE,DGS3MO') and \
        pm.fred_header_ok('"observation_date","DGS3MO"') and not pm.fred_header_ok('DATE,DTB3')
    fp = []
    fv = pm.parse_fred(b'observation_date,DGS3MO\n2024-01-01,\n2024-01-02,5.25\n2024-01-03,.\n', fp)
    checks['unit: FRED blank and "." values are skipped, not problems'] = fv == {kt(2024, 1, 2): 5.25} and not fp

class _Lenient(dict):
    """A capture record read by the tests: a missing key reads as None, so a mutated tool fails a named check, not the harness."""

    def __missing__(self, k):
        return None


# ---------------- capture-tool tests ----------------
def capture_tests(pdir_src, work, checks, files_override=None):
    sfx = '' if not files_override else '-m'

    def mk(name, **kw):
        w = base_world(name + sfx, **kw)
        root, pdir = build_root(w, work, pdir_src, files_override)
        return w, root, pdir
    cdir = lambda root: os.path.join(root, STUDY, CAPTURE_NAME)
    N1 = len(json.load(open(os.path.join(pdir_src, 'capture-plan-009.json')))['phase1']['requests'])
    rec = lambda root: _Lenient(json.load(open(os.path.join(cdir(root), 'capture-record-009.json')))) \
        if os.path.isfile(os.path.join(cdir(root), 'capture-record-009.json')) else _Lenient()
    receipts = lambda run: [json.loads(x) for x in open(os.path.join(run, 'receipts.ndjson')) if x.strip()]
    state = {'n': 0}

    def once(m, u, b, n):
        if 'jitosol_sol_ratio' in u and state['n'] == 0:
            state['n'] = 1
            return 500, b'oops'
        return None
    w, root, pdir = mk('cap_retry', faults=once)
    code, exc, net, _ = run_capture(w, root, pdir)
    r0 = [r for r in receipts(os.path.join(cdir(root), 'phase1-run-001')) if r['id'].startswith('kobe-')][0]
    st = json.load(open(os.path.join(cdir(root), 'phase1-run-001', 'STOPPED.json')))
    jc = [c for c in net.calls if 'jitosol_sol_ratio' in c[1]]
    checks['capture: one retry after a 500, then 200'] = code == 0 and r0['status'] == 200 and len(r0['attempts']) == 2 and st['retries'] == 1 \
        and jc[1][3] - jc[0][3] >= 5.0 and jc[0][2] == jc[1][2]
    st2 = {'n': 0}

    def ra(m, u, b, n):
        if 'jitosol_sol_ratio' in u and st2['n'] == 0:
            st2['n'] = 1
            return 429, b'slow down', {'retry-after': '20'}
        return None
    w, root, pdir = mk('cap_retry_after', faults=ra)
    code, exc, net, _ = run_capture(w, root, pdir)
    jc = [c for c in net.calls if 'jitosol_sol_ratio' in c[1]]
    checks['capture: Retry-After 20 s is honoured'] = code == 0 and jc[1][3] - jc[0][3] >= 20.0 and jc[0][2] == jc[1][2]
    w, root, pdir = mk('cap_primary_fail', faults=lambda m, u, b, n: (503, b'down') if 'jitosol' in u and '"start":"2022-12-16' in (b or b'').decode() else None)
    code, exc, net, _ = run_capture(w, root, pdir)
    R = rec(root)
    fr = [r for r in receipts(os.path.join(cdir(root), 'phase1-run-001')) if r['status'] == 503][0]
    checks['capture: persistent Jito failure -> exit 1, record at phase1, no plan2'] = code == 1 and R['stopped_at'] == 'phase1' and \
        R['phase1_status'] == 'PRIMARY_INCOMPLETE' and not os.path.exists(os.path.join(cdir(root), 'plan2-001')) and len(fr['attempts']) == 2
    w, root, pdir = mk('cap_kline_fail', faults=lambda m, u, b, n: (404, b'no') if 'data.binance.vision' in u and '2025-10' in u else None)
    code, exc, net, _ = run_capture(w, root, pdir)
    checks['capture: a missing kline file -> exit 1'] = code == 1 and rec(root)['phase1_status'] == 'PRIMARY_INCOMPLETE'
    w, root, pdir = mk('cap_fred_fail', faults=lambda m, u, b, n: (503, b'down') if 'fred.stlouisfed.org' in u else None)
    code, exc, net, _ = run_capture(w, root, pdir)
    R = rec(root)
    checks['capture: a FRED failure does not stop the capture (exit 3)'] = code == 3 and R['phase1_status'] == 'PRIMARY_COMPLETE' and R['stopped_at'] == 'phase2'
    w, root, pdir = mk('cap_redirect', faults=lambda m, u, b, n: (301, b'') if 'kobe' in u and n == 31 else None)
    code, exc, net, _ = run_capture(w, root, pdir)
    rr = [r for r in receipts(os.path.join(cdir(root), 'phase1-run-001')) if r['status'] == 301]
    checks['capture: a 3xx is recorded, not retried, and fails the primary'] = code == 1 and len(rr) == 1 and len(rr[0]['attempts']) == 1
    w, root, pdir = mk('cap_nontrading_400', cde_nontrading=400)
    code, exc, net, _ = run_capture(w, root, pdir)
    r2 = receipts(os.path.join(cdir(root), 'phase2-run-001'))
    checks['capture: Phase-2 dates answered 400 (no session) still exit 0'] = code == 0 and exc is None and \
        sum(1 for r in r2 if r['status'] == 400) == 137 and all(len(r['attempts']) == 1 for r in r2 if r['status'] == 400)
    for tag_, nt_ in (('204', (204, b'')), ('422', (422, b'{"message":"x"}')), ('null', (200, b'null'))):
        w, root, pdir = mk('cap_nontrading_' + tag_, cde_nontrading=nt_)
        code, exc, net, _ = run_capture(w, root, pdir)
        r2 = receipts(os.path.join(cdir(root), 'phase2-run-001'))
        checks['capture: Phase-2 dates answered %s (below 500, no network error) still exit 0' % tag_] = code == 0 and exc is None and \
            sum(1 for r in r2 if r['status'] == nt_[0] and r['bytes'] == len(nt_[1])) == 137 and all(len(r['attempts']) == 1 for r in r2)
    w, root, pdir = mk('cap_nontrading_429', cde_nontrading=(429, b'{"message":"too many requests"}'))
    code, exc, net, _ = run_capture(w, root, pdir)
    r2 = receipts(os.path.join(cdir(root), 'phase2-run-001'))
    checks['capture: Phase-2 dates still answered 429 after their retry exit 3 (a 429 is retried within the budget)'] = code == 3 and \
        exc is None and sum(1 for r in r2 if r['status'] == 429) == 137 and sum(1 for r in r2 if len(r['attempts']) == 2) == 40
    w, root, pdir = mk('cap_p2_date_timeout', timeouts=lambda m, u, b, n: u.endswith('=2026-03-04'))
    code, exc, net, _ = run_capture(w, root, pdir)
    r2 = [r for r in receipts(os.path.join(cdir(root), 'phase2-run-001')) if r['error']]
    checks['capture: a Phase-2 date lost to a network error (after one retry) exits 3'] = code == 3 and exc is None and len(r2) == 1 and \
        len(r2[0]['attempts']) == 2
    w, root, pdir = mk('cap_p2_date_500', faults=lambda m, u, b, n: (500, b'down') if u.endswith('=2026-03-04') else None)
    code, exc, net, _ = run_capture(w, root, pdir)
    r2 = [r for r in receipts(os.path.join(cdir(root), 'phase2-run-001')) if r['status'] == 500]
    checks['capture: a Phase-2 date failing with 500 (after one retry) exits 3'] = code == 3 and exc is None and len(r2) == 1 and len(r2[0]['attempts']) == 2
    w, root, pdir = mk('cap_interrupt')

    def boom(m, u, b, n):
        if n == N1 + 6:
            raise KeyboardInterrupt()
        return None
    w['faults'] = boom
    code, exc, net, _ = run_capture(w, root, pdir)
    st = json.load(open(os.path.join(cdir(root), 'phase2-run-001', 'STOPPED.json')))
    R = rec(root)
    checks['capture: Ctrl-C -> record written, STOPPED INTERRUPTED'] = isinstance(exc, KeyboardInterrupt) and st['reason'] == 'INTERRUPTED' and \
        st['reads'] == 5 and R['stopped_at'] == 'plan2' and len(R['files_sha256']) > 0
    w, root, pdir = mk('cap_exists')
    os.makedirs(cdir(root))
    code, exc, net, _ = run_capture(w, root, pdir)
    checks['capture: refuses an existing capture directory'] = code == 2 and len(net.calls) == 0
    w, root, pdir = mk('cap_list')
    open(os.path.join(pdir, 'capture-plan-009.json'), 'a').write(' ')
    code, exc, net, _ = run_capture(w, root, pdir)
    checks['capture: refuses a frozen-list mismatch'] = code == 2 and len(net.calls) == 0
    w, root, pdir = mk('cap_preflight')
    code, exc, net, _ = run_capture(w, root, pdir, preflight=lambda h: 'SSLError: fixture' if h == 'data.binance.vision' else None)
    checks['capture: refuses on a failed TLS preflight, creating nothing'] = code == 2 and len(net.calls) == 0 and not os.path.exists(cdir(root))
    w, root, pdir = mk('cap_selfhash')
    other = os.path.join(root, 'elsewhere')
    os.makedirs(other)
    open(os.path.join(other, 'capture_009.py'), 'w').write(open(os.path.join(pdir, 'capture_009.py')).read() + '\n# edited copy\n')
    code, exc, net, _ = run_capture(w, root, pdir, cap_path=os.path.join(other, 'capture_009.py'))
    checks['capture: refuses to run a copy that is not the frozen one'] = code == 2 and len(net.calls) == 0 and not os.path.exists(cdir(root))
    w, root, pdir = mk('cap_consec', faults=lambda m, u, b, n: (403, b'no') if '/rest/funding-rate' in u else None)
    code, exc, net, _ = run_capture(w, root, pdir)
    st = json.load(open(os.path.join(cdir(root), 'phase2-run-001', 'STOPPED.json')))
    checks['capture: 20 consecutive phase-2 failures stop phase 2 (exit 3)'] = code == 3 and st['reason'] == 'CONSECUTIVE_FAILURES' and st['reads'] == 20 \
        and st['retries'] == 0
    w, root, pdir = mk('cap_budget', faults=fault_every('/rest/funding-rate', 7))
    code, exc, net, _ = run_capture(w, root, pdir)
    st = json.load(open(os.path.join(cdir(root), 'phase2-run-001', 'STOPPED.json')))
    checks['capture: phase-2 retry budget capped at 40 (failed dates -> exit 3)'] = st['retries'] == 40 and st['reason'] == 'COMPLETED' and code == 3
    w, root, pdir = mk('cap_spacing')
    code, exc, net, _ = run_capture(w, root, pdir)
    sp = [b[3] - a[3] for a, b in zip(net.calls[N1:-1], net.calls[N1 + 1:])]
    checks['capture: phase-2 spacing >= 0.6 s'] = code == 0 and min(sp) >= 0.6 - 1e-9
    w, root, pdir = mk('cap_timecap', plan_mod=lambda p: p['phase1']['limits'].update({'seconds': 3}))
    code, exc, net, _ = run_capture(w, root, pdir)
    st = json.load(open(os.path.join(cdir(root), 'phase1-run-001', 'STOPPED.json')))
    checks['capture: time cap stops phase 1'] = code == 1 and st['reason'] == 'TIME_CAP' and st['reads'] < N1
    w, root, pdir = mk('cap_toolarge', plan_mod=lambda p: p['phase1']['limits'].update({'body_bytes': 50}))
    code, exc, net, _ = run_capture(w, root, pdir)
    r0 = receipts(os.path.join(cdir(root), 'phase1-run-001'))[0]
    checks['capture: oversized body -> BODY_TOO_LARGE, no retry'] = code == 1 and r0['error'] == 'BODY_TOO_LARGE' and len(r0['attempts']) == 1
    w, root, pdir = mk('cap_bytecap', plan_mod=lambda p: p['phase1']['limits'].update({'total_bytes': 3000}))
    code, exc, net, _ = run_capture(w, root, pdir)
    st = json.load(open(os.path.join(cdir(root), 'phase1-run-001', 'STOPPED.json')))
    checks['capture: byte cap stops phase 1'] = code == 1 and st['reason'] == 'BYTE_CAP'
    w, root, pdir = mk('cap_record')
    code, exc, net, _ = run_capture(w, root, pdir)
    R = rec(root)
    n_files = sum(len(fs) for _, _, fs in os.walk(cdir(root))) - 1
    checks['capture: every request carries the plan timeout'] = all(c[4] in (60, 30) for c in net.calls)
    checks['capture: a complete capture exits 0 and leaves no temporary file'] = code == 0 and \
        not any(fn.endswith('.partial') for _, _, fs in os.walk(cdir(root)) for fn in fs)
    checks['capture: FRED and the instrument list are the first two requests'] = 'fred.stlouisfed.org' in net.calls[0][1] and \
        net.calls[1][1].endswith('/rest/instruments')
    w, root, pdir = mk('cap_instr_fail', faults=lambda m, u, b, n: (403, b'no') if u.endswith('/rest/instruments') else None)
    code, exc, net, _ = run_capture(w, root, pdir)
    checks['capture: no instrument list -> plan2 not ready, exit 3'] = code == 3 and rec(root)['plan2_status'] == 'US_SKIPPED_INSTRUMENTS_NOT_RETRIEVED' \
        and not os.path.exists(os.path.join(cdir(root), 'phase2-run-001'))
    w, root, pdir = mk('cap_p1_consec', faults=lambda m, u, b, n: (503, b'down') if 'jitosol' in u else None)
    code, exc, net, _ = run_capture(w, root, pdir)
    st = json.load(open(os.path.join(cdir(root), 'phase1-run-001', 'STOPPED.json')))
    checks['capture: 10 consecutive phase-1 failures stop phase 1 (exit 1)'] = code == 1 and st['reason'] == 'CONSECUTIVE_FAILURES' and \
        st['reads'] == 12 and st['retries'] == 10
    st3 = {'seen': set()}

    def first_fail(m, u, b, n):
        if 'jitosol' in u and b not in st3['seen'] and len(st3['seen']) < 35:
            st3['seen'].add(b)
            return 500, b'once'
        return None
    w, root, pdir = mk('cap_p1_budget', faults=first_fail)
    code, exc, net, _ = run_capture(w, root, pdir)
    st = json.load(open(os.path.join(cdir(root), 'phase1-run-001', 'STOPPED.json')))
    failed = [r for r in receipts(os.path.join(cdir(root), 'phase1-run-001')) if r['status'] != 200]
    checks['capture: phase-1 retry budget capped at 30'] = code == 1 and st['retries'] == 30 and len(failed) == 5 and st['reason'] == 'COMPLETED'
    st4 = {'k': 0}

    def twelve(m, u, b, n):
        if 'jitosol' in u and st4['k'] < 12 and n % 2 == 1:
            st4['k'] += 1
            return True
        return False
    w, root, pdir = mk('cap_p1_timeouts', timeouts=twelve)
    code, exc, net, _ = run_capture(w, root, pdir)
    st = json.load(open(os.path.join(cdir(root), 'phase1-run-001', 'STOPPED.json')))
    checks['capture: 12 recovered 60 s timeouts fit the phase-1 time cap'] = code == 0 and st['reason'] == 'COMPLETED' and st['retries'] == 12 and \
        st['elapsed_s'] > 12 * 60
    cap = load(os.path.join(pdir_src, 'capture_009.py') if not files_override else files_override['capture_009.py'], 'cap_units%s' % sfx)

    class Dead:
        def write(self, *a):
            raise OSError(5, 'Input/output error')

        def flush(self):
            raise OSError(5, 'Input/output error')
    keep, sys.stdout = sys.stdout, Dead()
    try:
        cap.say({'x': 1})
        said = True
    except Exception:
        said = False
    finally:
        sys.stdout = keep
    checks['capture: printing to a closed terminal does not raise'] = said
    lim = {'retry_wait_s': 5, 'retry_after_max_s': 60}
    checks['capture: Retry-After is clamped to [5, 60] s'] = [cap.retry_wait(h, lim) for h in
                                                            ({'retry-after': '120'}, {'retry-after': '1'}, {'retry-after': '20'},
                                                             {'retry-after': 'soon'}, {}, None)] == [60, 5, 20.0, 5, 5, 5]
    saved = {k: os.environ.pop(k) for k in list(os.environ) if k.lower() in ('http_proxy', 'https_proxy', 'all_proxy', 'no_proxy')}
    try:
        os.environ['HTTPS_PROXY'] = 'proxy.example:3128'
        u = cap._proxy_for('data.binance.vision')
        os.environ['NO_PROXY'] = 'kobe.mainnet.jito.network'
        v = cap._proxy_for('kobe.mainnet.jito.network')
        os.environ.pop('HTTPS_PROXY')
        os.environ.pop('NO_PROXY')
        z = cap._proxy_for('data.binance.vision') if sys.platform != 'darwin' else None
        os.environ['HTTPS_PROXY'] = 'http://proxy.example'
        seen_addr = []
        real_cc = cap.socket.create_connection

        def fake_cc(addr, timeout=None):
            seen_addr.append(addr)
            raise OSError('fixture: no connection')
        cap.socket.create_connection = fake_cc
        try:
            perr = cap._preflight('data.binance.vision')
        finally:
            cap.socket.create_connection = real_cc
        os.environ.pop('HTTPS_PROXY')
        checks['capture: a proxy without a port is reached on 443, as urllib does'] = seen_addr == [('proxy.example', 443)] and perr is not None
        checks['capture: the preflight uses the proxy urllib would use (schemeless, no_proxy)'] = u is not None and u.hostname == 'proxy.example' and \
            u.port == 3128 and v is None and z is None
        sent = []

        class FakeSock:
            def sendall(self, b):
                sent.append(b)

            def recv(self, n):
                return b'HTTP/1.1 407 Proxy Authentication Required\r\n\r\n'

            def close(self):
                pass
        cap.socket.create_connection = lambda addr, timeout=None: FakeSock()
        try:
            got = {}
            for px in ('http://user@proxy.example:3128', 'http://user:@proxy.example:3128', 'http://user:pw@proxy.example:3128'):
                os.environ['HTTPS_PROXY'] = px
                del sent[:]
                e = cap._preflight('data.binance.vision')
                got[px] = (b'Proxy-Authorization' in b''.join(sent), e is not None and '407' in e)
        finally:
            cap.socket.create_connection = real_cc
            os.environ.pop('HTTPS_PROXY', None)
        checks['capture: proxy credentials only with a user and a password (as urllib); a 407 fails the preflight'] = got == {
            'http://user@proxy.example:3128': (False, True), 'http://user:@proxy.example:3128': (False, True),
            'http://user:pw@proxy.example:3128': (True, True)}
    finally:
        for k in ('HTTPS_PROXY', 'NO_PROXY'):
            os.environ.pop(k, None)
        os.environ.update(saved)
    checks['capture: record lists every file, tools, list and preflight'] = R['stopped_at'] == 'phase2' and len(R['files_sha256']) == n_files and \
        R['tools_sha256']['capture_009.py'] == sha_f(os.path.join(pdir, 'capture_009.py')) and \
        R['sha256_list'] == sha_f(os.path.join(pdir, LIST_NAME)) and R['phase2_status'] == 'COMPLETED' and \
        R['protocol'] == '009 v1.6' and set(R['preflight']) == {'kobe.mainnet.jito.network', 'data.binance.vision', 'fred.stlouisfed.org', 'api.exchange.fairx.net'}


RUNNER = r'''
import importlib.util, json, sys, time
sys.dont_write_bytecode = True
cap_path, root, flag, after = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4])
spec = importlib.util.spec_from_file_location('cap', cap_path); cap = importlib.util.module_from_spec(spec); spec.loader.exec_module(cap)
n = [0]
def http(method, url, body, timeout, max_bytes):
    n[0] += 1
    if n[0] == after:
        open(flag, 'w').write('started')
    time.sleep(0.01 if n[0] < after else 0.2)
    return 200, {}, b'{"ratios": []}', None
cap.HTTP = http
cap.SLEEP = lambda s: None
cap.PREFLIGHT = lambda h: None
again = sys.argv[5] if len(sys.argv) > 5 else ''
if again.startswith('setup-'):
    import os, signal
    where, sig = again.split(':')
    mk = os.makedirs
    def makedirs(path, *a, **k):
        mk(path, *a, **k)
        if (where == 'setup-cap' and path.endswith(cap.CAPTURE_NAME)) or (where == 'setup-phase' and path.endswith(os.path.join('phase1-run-001', 'raw'))):
            os.kill(os.getpid(), getattr(signal, sig))      # a signal right after the folder is created, before the try
    os.makedirs = makedirs
    again = ''
if again:
    import os, signal
    orig = cap.write_atomic
    def write_atomic(path, text):
        os.kill(os.getpid(), getattr(signal, again))     # a second signal in the middle of every write after the first one
        orig(path, text)
    cap.write_atomic = write_atomic
sys.exit(cap.main(['capture_009.py', '--data-root', root]))
'''


def signal_tests(pdir_src, work, checks, files_override=None):
    # The real capture tool in a child process, about 80 requests into phase 1, receives one signal or two signals a few
    # milliseconds apart: STOPPED.json and the record must be written and readable.
    cases_ = [('SIGTERM', None, 0.0), ('SIGHUP', None, 0.0), ('SIGINT', None, 0.0), ('SIGHUP', 'SIGHUP', 0.002),
              ('SIGTERM', 'SIGHUP', 0.001), ('SIGHUP', 'SIGHUP', 'self'), ('SIGTERM', 'SIGHUP', 'self'), ('SIGINT', 'SIGINT', 'self'),
              (None, 'setup-cap:SIGTERM', 'setup'), (None, 'setup-phase:SIGHUP', 'setup')]
    for k, (a, b, gap) in enumerate(cases_):
        w = base_world('sig_%d%s' % (k, '-m' if files_override else ''))
        root, pdir = build_root(w, work, pdir_src, files_override)
        rp = os.path.join(work, 'runner_%d.py' % k)
        open(rp, 'w').write(RUNNER)
        flag = os.path.join(work, 'flag_%d' % k)
        env = {kk: v for kk, v in os.environ.items() if not kk.lower().endswith('_proxy')}
        p = subprocess.Popen([sys.executable, '-B', '-I', rp, os.path.join(pdir, 'capture_009.py'), root, flag, '80'] + ([b] if gap in ('self', 'setup') else []),
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=env)
        t_end = time.time() + 30
        while not os.path.exists(flag) and time.time() < t_end and p.poll() is None:
            time.sleep(0.02)
        time.sleep(0.05)
        if a:
            p.send_signal(getattr(signal, a))
        if b and gap not in ('self', 'setup'):
            time.sleep(gap)
            try:
                p.send_signal(getattr(signal, b))
            except ProcessLookupError:
                pass
        try:
            p.wait(timeout=30)
        except subprocess.TimeoutExpired:
            p.kill()
        cd = os.path.join(root, STUDY, CAPTURE_NAME)
        ok = False
        try:
            R = json.load(open(os.path.join(cd, 'capture-record-009.json')))
            st = json.load(open(os.path.join(cd, 'phase1-run-001', 'STOPPED.json')))
            ok = st['reason'] == 'INTERRUPTED' and st['reads'] >= 79 and 'phase1-run-001/STOPPED.json' in R['files_sha256'] and \
                not any(fn.endswith('.partial') for _, _, fs in os.walk(cd) for fn in fs)
        except (OSError, ValueError, KeyError):
            ok = False
        if gap == 'setup':
            try:
                R = json.load(open(os.path.join(cd, 'capture-record-009.json')))
                if b.startswith('setup-cap'):
                    ok = R['stopped_at'] == 'phase1' and R['files_sha256'] == {} and not os.path.exists(os.path.join(cd, 'phase1-run-001'))
                else:
                    st = json.load(open(os.path.join(cd, 'phase1-run-001', 'STOPPED.json')))
                    ok = st['reason'] == 'INTERRUPTED' and st['reads'] == 0 and 'phase1-run-001/STOPPED.json' in R['files_sha256']
            except (OSError, ValueError, KeyError):
                ok = False
        if gap == 'setup':
            checks['capture: %s right after the %s folder is created -> record written' % (b.split(':')[1], 'capture' if 'cap' in b.split(':')[0][6:] else 'phase')] = ok
            continue
        label = '' if not b else (' then %s during every file write' % b if gap == 'self' else ' then %s %g ms later' % (b, gap * 1000))
        checks['capture: %s%s -> STOPPED and record written' % (a, label)] = ok


def http_tests(pdir_src, checks, cap_path=None):
    cap = load(cap_path or os.path.join(pdir_src, 'capture_009.py'), 'cap_http_test')
    seen = {}

    class H(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            seen[self.path] = dict(self.headers)
            if self.path == '/redir':
                self.send_response(301)
                self.send_header('Location', '/target')
                self.end_headers()
            elif self.path == '/target':
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b'target')
            elif self.path == '/big':
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b'x' * 5000)
            else:
                self.send_response(500)
                self.end_headers()
                self.wfile.write(b'err')
    saved = {k: os.environ.pop(k) for k in list(os.environ) if k.lower() in ('http_proxy', 'https_proxy', 'all_proxy', 'no_proxy')}
    srv = http.server.HTTPServer(('127.0.0.1', 0), H)
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    base = 'http://127.0.0.1:%d' % srv.server_address[1]
    try:
        a = cap._http('GET', base + '/redir', None, 10, 1000)
        b = cap._http('GET', base + '/target', None, 10, 1000)
        c = cap._http('GET', base + '/big', None, 10, 1000)
        d = cap._http('GET', base + '/other', None, 10, 1000)
        checks['http: a 301 is returned, not followed'] = a[0] == 301 and a[2] != b'target'
        checks['http: 200 body returned'] = b[0] == 200 and b[2] == b'target' and b[3] is None
        checks['http: body cap -> BODY_TOO_LARGE'] = c[0] == 200 and len(c[2]) == 1000 and c[3] == 'BODY_TOO_LARGE'
        checks['http: 500 with body'] = d[0] == 500 and d[2] == b'err'
        ua = seen.get('/target', {}).get('User-Agent', '')
        checks['http: fixed User-Agent with no personal data, no cookie'] = ua == cap.UA and '@' not in ua and \
            not any(k.lower() in ('cookie', 'authorization') for k in seen.get('/target', {}))
    finally:
        srv.shutdown()
        os.environ.update(saved)


def main(argv):
    a = dict(zip(argv[1::2], argv[2::2]))
    if not {'--protocol-dir', '--work', '--out'} <= set(a):
        sys.stderr.write(__doc__)
        return 2
    pdir, work = a['--protocol-dir'], a['--work']
    os.makedirs(work)
    only = set(a['--only'].split(',')) if a.get('--only') else None
    t0 = datetime.datetime.now(UTC)
    checks, cases = suite(pdir, work, only)
    if not only:
        unit_tests(pdir, checks)
        capture_tests(pdir, os.path.join(work, 'cap'), checks)
        signal_tests(pdir, os.path.join(work, 'sig'), checks) if os.makedirs(os.path.join(work, 'sig')) is None else None
        http_tests(pdir, checks)
    failed = sorted(k for k, v in checks.items() if v is not True)
    res = {'all_pass': not failed, 'checks': len(checks), 'failed': failed, 'cases': cases,
           'cases_canonical_sha256': sha_b(json.dumps(cases, sort_keys=True, separators=(',', ':')).encode()),
           'runtime': {'python': sys.version.split()[0], 'implementation': sys.implementation.name,
                       'platform': sys.platform, 'started_utc': t0.isoformat(),
                       'seconds': (datetime.datetime.now(UTC) - t0).total_seconds()},
           'p009_sha256': sha_f(os.path.join(pdir, 'p009.py')), 'capture_sha256': sha_f(os.path.join(pdir, 'capture_009.py'))}
    with open(a['--out'], 'x') as f:
        f.write(json.dumps(res, indent=1, sort_keys=True) + '\n')
    print(json.dumps({'all_pass': res['all_pass'], 'checks': res['checks'], 'failed': failed}))
    return 0 if not failed else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv))
