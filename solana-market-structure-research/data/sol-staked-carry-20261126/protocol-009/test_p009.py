#!/usr/bin/env python3
"""Synthetic fixtures for protocol 009 (p009.py and capture_009.py). No network: the capture tool runs against a fake
HTTP layer and a fake clock; one loopback-only test exercises the real _http() (redirects are not followed).

usage: python -B -I test_p009.py --protocol-dir PDIR --work NEW_WORK_DIR --out RESULTS.json [--only NAME,NAME]
Every world is built over the real frozen windows (2021-12 .. 2026-11), copied with the frozen p009.py, capture_009.py and
capture-plan-009.json into its own data root with its own pins, captured, analyzed, and compared with an independent
reference engine written separately in this file. The generator uses + - * / only, so the cases digest is the same on every
platform. Standard library only.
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
import sys
import threading
import urllib.parse

sys.dont_write_bytecode = True
UTC = datetime.timezone.utc
DAY, HOUR = 86400, 3600
STUDY = 'sol-staked-carry-20261126'
SOL_REL = 'shared-coinbase-SOL-USD-1h/coinbase-SOL-USD-1h-2021-12-01_2026-11-15.csv'
BIN_REL = 'sol-funding-settlement-rebound-20261115'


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


# ---------------- world generation ----------------
def gen_prices(seed, spikes=(), remove=()):
    """Hourly candles: multiplicative random walk with linear pull to 60; spikes = {hour_start: high multiplier}."""
    rnd = mul32(seed)
    p, rows, sp, rm = 40.0, [], dict(spikes), set(remove)
    for h in range(SOL_H0, SOL_H1, HOUR):
        u = (rnd() - 0.5) * 0.024 + (60.0 - p) / 60.0 * 0.0005
        o, c = p, p * (1.0 + u)
        hi = (o if o > c else c) * (1.0 + rnd() * 0.003)
        lo = (o if o < c else c) * (1.0 - rnd() * 0.003)
        if h in sp:
            hi = (o if o > c else c) * sp[h]
        o, hi, lo, c = (float('%.6f' % v) for v in (o, hi, lo, c))
        if h not in rm:
            rows.append((h, o, hi, lo, c))
        p = c
    return rows


def gen_binance(rate_fn, drop=()):
    """Settlements every 8 h at 00/08/16 UTC from 2021-11-01 to 2026-10-31 16:00, calc_time +3 ms."""
    by_month, dr = {}, set(drop)
    for t in range(kt(2021, 11, 1), kt(2026, 11, 1), 8 * HOUR):
        if t in dr:
            continue
        r = float('%.8f' % rate_fn(t))
        by_month.setdefault(datetime.datetime.fromtimestamp(t, UTC).strftime('%Y-%m'), []).append((t * 1000 + 3, 8, r))
    return by_month


def gen_ratio(growth=1.000371, drop_at=None, gap=None):
    """Daily observations at 22:55 UTC from 2022-10-31; the ratio steps up every second day (an epoch)."""
    obs, r, k = [], 1.0, 0
    t = kt(2022, 10, 31, 22, 55)
    while t < kt(2026, 11, 3):
        if k % 2 == 0 and k > 0:
            r = r * growth
        v = float('%.10f' % r)
        if drop_at is not None and drop_at <= t < drop_at + DAY:
            v = float('%.10f' % (r * 0.98))
        if gap is None or not (gap[0] <= t < gap[1]):
            obs.append((t, v))
        t += DAY
        k += 1
    return obs


def gen_fred(level='4.00', blank=()):
    rows, bl = [], set(blank)
    for t in range(kt(2022, 9, 1), kt(2026, 11, 2), DAY):
        d = datetime.datetime.fromtimestamp(t, UTC)
        if d.weekday() >= 5:
            continue
        v = '.' if (d.month, d.day) in ((1, 1), (7, 4), (12, 25)) or iday(t) in bl else level
        rows.append((iday(t), v))
    return rows


SOL_PERP = {'symbol': 'SLPZ30', 'product_code': 'SLP', 'is_perp': True, 'contract_unit': 'Solana', 'contract_size': '5',
            'first_trading_session_date': '2025-08-18', 'last_trading_session_date': '2030-12-20', 'funding_interval_minutes': 60,
            'instrument_id': 7001, 'trading_state': 'OPEN'}
BTC_PERP = {'symbol': 'BIPZ30', 'product_code': 'BIP', 'is_perp': True, 'contract_unit': 'Bitcoin', 'contract_size': '0.01',
            'first_trading_session_date': '2025-07-21', 'last_trading_session_date': '2030-12-20', 'funding_interval_minutes': 60,
            'instrument_id': 7000, 'trading_state': 'OPEN'}
SOL_DATED = {'symbol': 'SLCZ26', 'product_code': 'SLC', 'is_perp': False, 'contract_unit': 'Solana', 'contract_size': '5',
             'first_trading_session_date': '2025-02-18', 'last_trading_session_date': '2026-12-18', 'instrument_id': 6001}


def session_events(date, rate_fn, symbol, fmt='str', frac=False):
    d0 = kt(*(int(x) for x in date.split('-')))
    out = []
    for t in range(d0 - 2 * HOUR, d0 + 22 * HOUR, HOUR):
        r = float('%.10f' % rate_fn(t))
        out.append({'symbol': symbol, 'funding_rate': ('%.10f' % r) if fmt == 'str' else r,
                    'event_time': (iso(t)[:-1] + '.000Z') if frac else iso(t), 'future_mark_price': '0', 'spot_mark_price': '0'})
    return out


def base_world(name, **kw):
    w = {'name': name, 'seed': kw.get('seed', 11),
         'bin_rate': kw.get('bin_rate', lambda t: 0.0001 + 0.00002 * (((t // (8 * HOUR)) % 7) - 3) / 3.0),
         'cde_rate': kw.get('cde_rate', lambda t: 0.0000125 + 0.000002 * (((t // HOUR) % 5) - 2) / 2.0),
         'spikes': kw.get('spikes', ()), 'remove': kw.get('remove', ()), 'drop': kw.get('drop', ()),
         'ratio_kw': kw.get('ratio_kw', {}), 'fred_kw': kw.get('fred_kw', {}),
         'instruments': kw.get('instruments', [BTC_PERP, SOL_DATED, SOL_PERP]), 'faults': kw.get('faults'),
         'fmt': kw.get('fmt', {}), 'plan_mod': kw.get('plan_mod'), 'expect': kw.get('expect'), 'cash_fallback': kw.get('cash_fallback', False)}
    w['rows'] = gen_prices(w['seed'], w['spikes'], w['remove'])
    w['bin'] = gen_binance(w['bin_rate'], w['drop'])
    w['ratio'] = gen_ratio(**w['ratio_kw'])
    w['fred'] = gen_fred(**w['fred_kw'])
    return w


# ---------------- data root, fake network, capture ----------------
def build_root(w, work, pdir_src, files_override=None):
    root = os.path.join(work, w['name'])
    os.makedirs(os.path.join(root, os.path.dirname(SOL_REL)))
    with open(os.path.join(root, SOL_REL), 'w', newline='') as f:
        f.write('hour_start_unix,open,high,low,close,volume\n')
        for h, o, hi, lo, c in w['rows']:
            f.write('%d,%s,%s,%s,%s,1000\n' % (h, repr(o), repr(hi), repr(lo), repr(c)))
    dd = os.path.join(root, BIN_REL, 'raw', 'decoded')
    os.makedirs(dd)
    files = {}
    for m in sorted(w['bin']):
        name = 'SOLUSDT-fundingRate-%s.csv' % m
        text = 'calc_time,funding_interval_hours,last_funding_rate\n' + ''.join('%d,%d,%s\n' % (ms, iv, repr(r)) for ms, iv, r in w['bin'][m])
        open(os.path.join(dd, name), 'w', newline='').write(text)
        files[name] = sha_f(os.path.join(dd, name))
    nul = sha_b(b'\x00'.join(open(os.path.join(dd, n), 'rb').read() for n in sorted(files)))
    open(os.path.join(root, BIN_REL, 'provenance-002.json'), 'w').write('{"fixture": true}\n')
    open(os.path.join(root, BIN_REL, 'raw', 'binance-SOLUSDT-fundingRate-2021-11_2026-10.encoded.txt'), 'w').write('fixture\n')
    pdir = os.path.join(root, STUDY, 'protocol-009')
    os.makedirs(pdir)
    for fn in ('p009.py', 'capture_009.py', 'capture-plan-009.json'):
        src = (files_override or {}).get(fn) or os.path.join(pdir_src, fn)
        shutil.copyfile(src, os.path.join(pdir, fn))
    if w.get('plan_mod'):
        plan = json.load(open(os.path.join(pdir, 'capture-plan-009.json')))
        w['plan_mod'](plan)
        open(os.path.join(pdir, 'capture-plan-009.json'), 'w').write(json.dumps(plan, indent=1, sort_keys=True) + '\n')
    inputs = {'protocol': '009', 'what': 'fixture manifest',
              'sol': {'path': SOL_REL, 'sha256': sha_f(os.path.join(root, SOL_REL))},
              'binance': {'dir': BIN_REL + '/raw/decoded', 'files': files, 'nul_joined_sha256': nul,
                          'provenance': {'path': BIN_REL + '/provenance-002.json', 'sha256': sha_f(os.path.join(root, BIN_REL, 'provenance-002.json'))},
                          'encoded': {'path': BIN_REL + '/raw/binance-SOLUSDT-fundingRate-2021-11_2026-10.encoded.txt',
                                      'sha256': sha_f(os.path.join(root, BIN_REL, 'raw', 'binance-SOLUSDT-fundingRate-2021-11_2026-10.encoded.txt'))}},
              'capture': {'dir': STUDY + '/capture-009', 'plan': 'capture-plan-009.json',
                          'plan_sha256': sha_f(os.path.join(pdir, 'capture-plan-009.json'))}}
    open(os.path.join(pdir, 'protocol-009-inputs.json'), 'w').write(json.dumps(inputs, indent=1, sort_keys=True) + '\n')
    write_list(pdir)
    return root, pdir


def write_list(pdir):
    names = ['capture-plan-009.json', 'capture_009.py', 'p009.py', 'protocol-009-inputs.json']
    open(os.path.join(pdir, 'protocol-009.sha256'), 'w').write(''.join('%s  %s\n' % (sha_f(os.path.join(pdir, n)), n) for n in names))


class FakeNet:
    """Routes requests to synthetic bodies; fault(req) may return (status, body), raise, or None; time advances 0.05 s per call."""

    def __init__(self, w, clock):
        self.w, self.clock, self.calls = w, clock, []

    def __call__(self, method, url, body, timeout, max_bytes):
        self.clock[0] += 0.05
        self.calls.append((method, url, body, self.clock[0]))
        f = self.w.get('faults')
        if f:
            got = f(method, url, body, len(self.calls))
            if got is not None:
                st, b = got
                return (st, {}, b[:max_bytes], 'BODY_TOO_LARGE') if len(b) > max_bytes else (st, {}, b, None)
        u = urllib.parse.urlparse(url)
        fmt = self.w['fmt']
        if u.netloc == 'kobe.mainnet.jito.network':
            q = json.loads(body)['range_filter']
            a = int(datetime.datetime.strptime(q['start'], '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=UTC).timestamp())
            b = int(datetime.datetime.strptime(q['end'], '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=UTC).timestamp())
            lo = a - (DAY if fmt.get('kobe_overlap') else 0)
            sel = [{'data': v, 'date': (iso(t)[:-1] + '+00:00') if fmt.get('kobe_plus') else iso(t)} for t, v in self.w['ratio'] if lo <= t < b]
            out = json.dumps({'ratios': sel}).encode()
        elif u.netloc == 'fred.stlouisfed.org':
            head = 'DATE,DTB3' if fmt.get('fred_DATE') else 'observation_date,DTB3'
            out = (head + '\n' + ('2024-01-02,abc\n' if fmt.get('fred_garbage') else '') + ''.join('%s,%s\n' % r for r in self.w['fred'])).encode()
            if fmt.get('fred_html'):
                out = b'<!DOCTYPE html><html><body>Please verify you are a human</body></html>'
        elif u.path == '/rest/instruments':
            out = json.dumps(self.w['instruments']).encode()
        elif u.path == '/rest/funding-rate':
            qs = urllib.parse.parse_qs(u.query)
            out = json.dumps(session_events(qs['trading_session_date'][0], self.w['cde_rate'], qs['symbol'][0],
                                            fmt=fmt.get('cde_num', 'str'), frac=fmt.get('cde_frac', False))).encode()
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


def run_capture(w, root, pdir, net=None, plan2_override=None):
    clock = [1000.0]
    cap = load(os.path.join(pdir, 'capture_009.py'), 'cap_%s' % w['name'])
    net = net or FakeNet(w, clock)
    cap.HTTP, cap.CLOCK = net, (lambda: clock[0])

    def sleep(s):
        clock[0] += s
    cap.SLEEP = sleep
    if plan2_override:
        real = cap.importlib.util.module_from_spec

        def patched(spec):
            m = real(spec)
            orig_exec = spec.loader.exec_module

            def ex(mod):
                orig_exec(mod)
                mod.plan2 = plan2_override(mod.plan2)
            spec.loader.exec_module = ex
            return m
        cap.importlib.util.module_from_spec = patched
    buf = io.StringIO()
    exc = None
    with contextlib.redirect_stdout(buf):
        try:
            code = cap.main(['capture_009.py', '--data-root', root])
        except BaseException as e:      # KeyboardInterrupt tests
            code, exc = None, e
    if plan2_override:
        cap.importlib.util.module_from_spec = real
    return code, exc, net, buf.getvalue()


def run_analyze(root, pdir, w):
    pm = load(os.path.join(pdir, 'p009.py'), 'p009_%s' % w['name'])
    out = os.path.join(root, 'out-%s' % w['name'])
    with contextlib.redirect_stdout(io.StringIO()):
        res = pm.analyze(root, os.path.join(pdir, 'protocol-009-inputs.json'), out)
    return res, out, pm


# ---------------- independent reference ----------------
def ref_inputs(w, t_start, t_end):
    rows = {h: (o, hi, lo, c) for h, o, hi, lo, c in w['rows']}
    Ts, Ps, Hs = [], [], []
    prev = None
    for k in range(7):
        if t_start - HOUR - k * HOUR in rows:
            prev = rows[t_start - HOUR - k * HOUR][3]
            break
    for t in range(t_start, t_end + 1, HOUR):
        if t == t_start:
            Ts.append(t); Ps.append(prev); Hs.append(prev)
            continue
        c = rows.get(t - HOUR)
        if c is None:
            Ts.append(t); Ps.append(prev); Hs.append(prev)
        else:
            Ts.append(t); Ps.append(c[3]); Hs.append(c[1]); prev = c[3]
    obs = w['ratio']
    Rs, j = [], -1
    for t in Ts:
        while j + 1 < len(obs) and obs[j + 1][0] <= t:
            j += 1
        Rs.append(obs[j][1])
    fb = {}
    for m in w['bin']:
        for ms, iv, r in w['bin'][m]:
            s = int(round(ms / 1000.0))
            fb[(s + 1800) // HOUR * HOUR] = r
    if w.get('cash_fallback'):
        return Ts, Ps, Hs, Rs, fb, {d: 5.30 / 100.0 / 365.0 for d in range(T0, T1, DAY)}
    fv = {}
    for d, v in w['fred']:
        if v != '.':
            fv[kt(*(int(x) for x in d.split('-')))] = float(v)
    days = sorted(fv)
    cash, j = {}, -1
    for d in range(T0, T1, DAY):
        while j + 1 < len(days) and days[j + 1] <= d:
            j += 1
        cash[d] = fv[days[j]] / 100.0 / 365.0
    return Ts, Ps, Hs, Rs, fb, cash


def ref_engine(Ts, Ps, Hs, Rs, fund, cs, cp, contract=None, capital=1.0, fixed_ratio=False):
    if fixed_ratio:
        Rs = [1.0] * len(Rs)

    def tgt(E, r, p):
        L = E / 1.5
        q = L / p if contract is None else contract * max(1, int(math.floor(L / p / contract + 0.5)))
        return L / (r * p), q, L
    J, Q, L = tgt(capital, Rs[0], Ps[0])
    M = capital - L - (cs * L + cp * Q * Ps[0])
    marks, liqs, rebs = {Ts[0]: capital}, 0, 0
    last = Ts[-1]
    for i in range(1, len(Ts)):
        t, p, hi, r, p0 = Ts[i], Ps[i], Hs[i], Rs[i], Ps[i - 1]
        if Q > 0:
            top = hi if hi > p0 else p0
            b_open = M < 0.15 * Q * p0
            b_top = (M - Q * (top - p0)) < 0.15 * Q * top
            if b_open or b_top:
                pl = p0 if b_open else (M + Q * p0) / (Q * 1.15)
                M = M - Q * (pl - p0) - 0.01 * Q * pl - cp * Q * pl
                Q, liqs = 0.0, liqs + 1
            else:
                M = M - Q * (p - p0)
        if Q > 0 and t != last and t in fund:
            M = M + fund[t] * Q * p
        if t % DAY == 0:
            E = J * r * p + M
            marks[t] = E
            if t != last:
                if contract is None:
                    dr = abs(Q - J * r) / (J * r) > 0.02 if Q > 0 else True
                else:
                    dr = contract * max(1, int(math.floor(J * r / contract + 0.5))) != Q
                if Q <= 0 or M / (Q * p) < 0.30 or M / (Q * p) > 0.80 or dr:
                    J2, Q2, L2 = tgt(E, r, p)
                    c = cs * abs(L2 - J * r * p) + cp * abs(Q2 - Q) * p
                    J, Q, M, rebs = J2, Q2, E - L2 - c, rebs + 1
    E_final = J * Rs[-1] * Ps[-1] + M - (cs * J * Rs[-1] * Ps[-1] + cp * Q * Ps[-1])
    return {'marks': marks, 'E_final': E_final, 'liq': liqs, 'reb': rebs, 'capital': capital}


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
        Es = sim['marks'][s]
        Ee = sim['E_final'] if e == b else sim['marks'][e]
        cm = 1.0
        for dd in range(s, e, DAY):
            cm *= 1.0 + cash[dd]
        xs.append(Ee / Es - cm)
    return xs


def ref_boot(x, reps=10000, seed=9009, block=3):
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


def replay_checks(w, res, out, checks, us_first='2025-08-18'):
    """Recompute the primary and US numbers with the reference engine and compare with p009's outputs."""
    Ts, Ps, Hs, Rs, fb, cash = ref_inputs(w, T0, T1)
    s1 = ref_engine(Ts, Ps, Hs, Rs, fb, 0.001, 0.001)
    x = ref_months(s1, cash, T0, T1)
    got = [float(ln.split(',')[3]) for ln in open(os.path.join(out, 'monthly-primary-S1.csv')).read().split('\n')[1:] if ln]
    P = res['primary']['S1']
    checks['%s: primary S1 monthly excess replay' % w['name']] = len(got) == len(x) == 47 and all(close(a, b) for a, b in zip(got, x))
    lo, hi = ref_boot(x)
    h = len(x) // 2
    rest = sorted(x)[:-3]
    checks['%s: primary S1 statistics replay' % w['name']] = (
        close(P['mean_x'], math.fsum(x) / len(x)) and close(P['ci_x']['lo95'], lo) and close(P['ci_x']['hi95'], hi)
        and close(P['mean_x_half1'], math.fsum(x[:h]) / h) and close(P['mean_x_half2'], math.fsum(x[h:]) / (len(x) - h))
        and close(P['mean_x_without_top3'], math.fsum(rest) / len(rest)) and close(P['max_drawdown_daily'], ref_dd(s1, T0, T1))
        and P['liquidations'] == s1['liq'] and P['rebalances'] == s1['reb'])
    s3 = ref_engine(Ts, Ps, Hs, Rs, fb, 0.0062, 0.0062)
    x3 = ref_months(s3, cash, T0, T1)
    checks['%s: primary S3 replay' % w['name']] = close(res['primary']['S3']['mean_x'], math.fsum(x3) / len(x3))
    so = ref_engine(Ts, Ps, Hs, Rs, fb, 0.001, 0.001, fixed_ratio=True)
    xo = ref_months(so, cash, T0, T1)
    checks['%s: funding-only replay' % w['name']] = close(res['primary']['funding_only_S1']['mean_x'], math.fsum(xo) / len(xo))
    if res['us']['gate']['pass']:
        f0 = kt(*(int(v) for v in us_first.split('-'))) + 2 * DAY
        d = datetime.datetime.fromtimestamp(f0, UTC)
        u0 = f0 if (d.day == 1 and f0 % DAY == 0) else kt(d.year + (d.month == 12), d.month % 12 + 1, 1)
        k0 = (u0 - T0) // HOUR
        fc = {}
        for t in range(kt(2025, 8, 1) - 2 * HOUR, kt(2026, 11, 1) + 22 * HOUR, HOUR):
            fc[t] = float('%.10f' % w['cde_rate'](t))
        su = ref_engine(Ts[k0:], Ps[k0:], Hs[k0:], Rs[k0:], fc, 0.001, 0.001)
        xu = ref_months(su, cash, u0, T1)
        gu = [float(ln.split(',')[3]) for ln in open(os.path.join(out, 'monthly-us-S1.csv')).read().split('\n')[1:] if ln]
        checks['%s: US S1 replay' % w['name']] = len(gu) == len(xu) and all(close(a, b) for a, b in zip(gu, xu)) and \
            close(res['us']['stats']['S1']['mean_x'], math.fsum(xu) / len(xu))
        ok = True
        for acct in (1000.0, 10000.0):
            si = ref_engine(Ts[k0:], Ps[k0:], Hs[k0:], Rs[k0:], fc, 0.001, 0.001, contract=5.0, capital=acct)
            g = res['us']['stats']['integer_contracts_usd_%d' % int(acct)]
            ok = ok and close(g['total_return'], si['E_final'] / acct - 1.0) and g['liquidations'] == si['liq']
        checks['%s: US integer-contract replay' % w['name']] = ok
        sb = ref_engine(Ts[k0:], Ps[k0:], Hs[k0:], Rs[k0:], fb, 0.001, 0.001)
        xb = ref_months(sb, cash, u0, T1)
        checks['%s: US-window Binance comparison replay' % w['name']] = close(res['us']['stats']['binance_funding_same_window_S1']['mean_x'],
                                                                                 math.fsum(xb) / len(xb))


# ---------------- worlds ----------------
def fault_every(path_part, every, status=500):
    def f(method, url, body, n):
        if path_part in url:
            k = int(urllib.parse.parse_qs(urllib.parse.urlparse(url).query).get('trading_session_date', ['2000-01-01'])[0].replace('-', ''))
            if k % every == 0:
                return status, b'{"message":"fixture fault"}'
        return None
    return f


def worlds():
    W = []
    W.append(base_world('pass', expect='PROVISIONALLY SUPPORTED'))
    W.append(base_world('neg_funding', bin_rate=lambda t: -0.00005, expect='NOT SUPPORTED'))
    W.append(base_world('liquidation', spikes=((kt(2024, 3, 15, 13), 1.7),), expect='NOT SUPPORTED'))
    W.append(base_world('liquidation_mid', spikes=((kt(2023, 5, 10, 13), 1.30), (kt(2024, 2, 7, 9), 1.40), (kt(2025, 1, 15, 17), 1.33),
                                                (kt(2026, 3, 3, 5), 1.45)), expect='NOT SUPPORTED'))
    W.append(base_world('us_negative', cde_rate=lambda t: -0.00001, expect='NOT SUPPORTED'))
    W.append(base_world('us_instruments_403', faults=lambda m, u, b, n: (403, b'{"message":"forbidden"}') if u.endswith('/rest/instruments') else None,
                        expect='INCOMPLETE (US venue unverified'))
    W.append(base_world('us_coverage', faults=fault_every('/rest/funding-rate', 8), expect='INCOMPLETE (US venue unverified'))
    W.append(base_world('binance_gap', drop=(kt(2024, 6, 10, 8),), expect='INCOMPLETE (data gate: B'))
    W.append(base_world('ratio_stale', ratio_kw={'gap': (kt(2024, 1, 10), kt(2024, 1, 20))}, expect='INCOMPLETE (data gate: B'))
    W.append(base_world('ratio_drop', ratio_kw={'drop_at': kt(2025, 2, 3, 22, 55)}, expect='INCOMPLETE (data gate: B'))
    W.append(base_world('cash_stale', fred_kw={'blank': [iday(t) for t in range(kt(2023, 3, 1), kt(2023, 3, 13), DAY)]},
                        expect='INCOMPLETE (data gate: B'))
    W.append(base_world('sol_missing', remove=tuple(range(kt(2024, 1, 1), kt(2024, 1, 1) + 400 * HOUR, HOUR)),
                        expect='INCOMPLETE (data gate: B'))
    decoy = dict(SOL_PERP, symbol='SLLZ30', product_code='SLL', contract_size='100', first_trading_session_date='2025-06-02')
    W.append(base_world('formats', fmt={'fred_DATE': True, 'cde_num': 'num', 'cde_frac': True, 'kobe_overlap': True, 'kobe_plus': True},
                        instruments=[decoy, BTC_PERP, SOL_DATED, SOL_PERP], expect='PROVISIONALLY SUPPORTED'))
    W.append(base_world('instrument_ambiguous', instruments=[SOL_PERP, dict(SOL_PERP, symbol='SLPZ35')], expect='INCOMPLETE (US venue unverified'))
    W.append(base_world('instrument_none', instruments=[BTC_PERP, SOL_DATED], expect='INCOMPLETE (US venue unverified'))
    W.append(base_world('us_short', instruments=[dict(SOL_PERP, first_trading_session_date='2026-03-10')], expect='INCOMPLETE (US venue unverified'))
    W.append(base_world('no_funding_drift', bin_rate=lambda t: 0.0, cde_rate=lambda t: 0.0, expect='NOT SUPPORTED'))
    W.append(base_world('thin_carry', bin_rate=lambda t: 0.00002, expect='NOT SUPPORTED'))
    W.append(base_world('fred_blocked', faults=lambda m, u, b, n: (403, b'blocked') if 'fred.stlouisfed.org' in u else None,
                        cash_fallback=True, expect='PROVISIONALLY SUPPORTED'))
    W.append(base_world('fred_html', fmt={'fred_html': True}, cash_fallback=True, expect='PROVISIONALLY SUPPORTED'))
    W.append(base_world('fred_bad_rows', fmt={'fred_garbage': True}, expect='INCOMPLETE (data gate: B'))
    return W


# ---------------- main suite ----------------
def run_world(w, work, pdir_src, checks, cases):
    root, pdir = build_root(w, work, pdir_src)
    code, exc, net, txt = run_capture(w, root, pdir)
    checks['%s: capture exit code' % w['name']] = code == 0 and exc is None
    res, out, pm = run_analyze(root, pdir, w)
    dec = res['decision']
    checks['%s: decision %s' % (w['name'], w['expect'])] = dec.startswith(w['expect'])
    cases[w['name']] = {'decision': dec, 'criteria': res.get('criteria'),
                        'primary_S1': {k: res['primary']['S1'][k] for k in ('mean_x', 'liquidations', 'rebalances', 'max_drawdown_daily')} if 'primary' in res else None,
                        'us_gate': res.get('us', {}).get('gate', {}).get('pass'),
                        'us_mean_x': res['us']['stats']['S1']['mean_x'] if res.get('us', {}).get('gate', {}).get('pass') else None,
                        'numbers_sha256': sha_b(json.dumps({k: v for k, v in res.items() if k not in ('capture', 'results_canonical_sha256')},
                                                           sort_keys=True, separators=(',', ':')).encode())}
    return root, pdir, res, out, net


def suite(pdir_src, work, only=None):
    checks, cases = {}, {}
    sel = [w for w in worlds() if not only or w['name'] in only]
    roots = {}
    for w in sel:
        roots[w['name']] = (w,) + run_world(w, work, pdir_src, checks, cases)
    if 'pass' in roots:
        w, root, pdir, res, out, net = roots['pass']
        replay_checks(w, res, out, checks)
        C = res['criteria']
        checks['pass: every criterion true'] = all(v is True for v in C.values())
        comp = res['primary']['S1']['components_over_capital']
        checks['pass: components sum to the equity change'] = close(
            comp['staking'] + comp['funding'] - comp['costs'] - comp['liquidation_penalties'] + comp['hedge_and_price_residual'],
            res['primary']['S1']['total_return'])
        N1 = len(json.load(open(os.path.join(pdir, 'capture-plan-009.json')))['phase1']['requests'])
        checks['pass: capture made phase-1 + plan2 requests, all 200, no retry'] = (
            len(net.calls) == N1 + res['us']['requests'] and res['us']['non_200'] == 0 and res['us']['coverage'] == 1.0)
        spac = [b[3] - a[3] for a, b in zip(net.calls[:N1 - 1], net.calls[1:N1])]
        checks['pass: phase-1 spacing >= 1.1 s'] = min(spac) >= 1.1 - 1e-9
        checks['pass: US window starts 2025-09-01, 14 months'] = res['us']['window'][0] == '2025-09-01T00:00:00Z' and res['us']['months'] == 14
        checks['pass: inputs pinned in results'] = len(res['inputs_sha256']) == 1 + 60 + N1 + res['us']['requests']
        # tamper after capture: a phase-2 body
        w2 = dict(w, name='tamper_body')
        r2, p2 = build_root(w2, work, pdir_src)
        run_capture(w2, r2, p2)
        b = os.path.join(r2, STUDY, 'capture-009', 'phase2-run-001', 'raw', '010.body')
        open(b, 'ab').write(b' ')
        res2, _, _ = run_analyze(r2, p2, w2)
        checks['tamper_body: A gate'] = res2['decision'] == 'INCOMPLETE (data gate: A provenance/custody)'
        cases['tamper_body'] = {'decision': res2['decision']}
        # a plan2 written by a different rule than the frozen one
        w3 = dict(w, name='tamper_plan2')
        r3, p3 = build_root(w3, work, pdir_src)

        def wrap(orig):
            def p2(phase1_dir, plan):
                pl = orig(phase1_dir, plan)
                pl['requests'] = pl['requests'][:-1]
                return pl
            return p2
        run_capture(w3, r3, p3, plan2_override=wrap)
        res3, _, _ = run_analyze(r3, p3, w3)
        checks['tamper_plan2: A gate (plan2 not reproduced)'] = res3['decision'] == 'INCOMPLETE (data gate: A provenance/custody)' and \
            any('plan2 is not reproduced' in p for p in res3['gates']['A']['problems'])
        cases['tamper_plan2'] = {'decision': res3['decision']}
        # the record's tool hash altered (record files untouched)
        w4 = dict(w, name='tamper_record_tools')
        r4, p4 = build_root(w4, work, pdir_src)
        run_capture(w4, r4, p4)
        rp = os.path.join(r4, STUDY, 'capture-009', 'capture-record-009.json')
        R = json.load(open(rp))
        R['tools_sha256']['capture_009.py'] = '0' * 64
        open(rp, 'w').write(json.dumps(R, indent=1, sort_keys=True) + '\n')
        res4, _, _ = run_analyze(r4, p4, w4)
        checks['tamper_record_tools: A gate (tool hash)'] = res4['decision'] == 'INCOMPLETE (data gate: A provenance/custody)' and \
            any('tool hashes' in p for p in res4['gates']['A']['problems'])
        cases['tamper_record_tools'] = {'decision': res4['decision']}
        # a body altered and the record rewritten to match: only the receipt check can see it
        w5 = dict(w, name='tamper_body_and_record')
        r5, p5 = build_root(w5, work, pdir_src)
        run_capture(w5, r5, p5)
        cd = os.path.join(r5, STUDY, 'capture-009')
        bp = os.path.join(cd, 'phase1-run-001', 'raw', '005.body')
        open(bp, 'ab').write(b' ')
        rp = os.path.join(cd, 'capture-record-009.json')
        R = json.load(open(rp))
        R['files_sha256']['phase1-run-001/raw/005.body'] = sha_f(bp)
        open(rp, 'w').write(json.dumps(R, indent=1, sort_keys=True) + '\n')
        res5, _, _ = run_analyze(r5, p5, w5)
        checks['tamper_body_and_record: A gate (receipt)'] = res5['decision'] == 'INCOMPLETE (data gate: A provenance/custody)' and \
            any('does not match its receipt' in p for p in res5['gates']['A']['problems'])
        cases['tamper_body_and_record'] = {'decision': res5['decision']}
        # the inputs manifest edited after the capture: only the frozen list can see it
        w6 = dict(w, name='tamper_inputs_manifest')
        r6, p6 = build_root(w6, work, pdir_src)
        run_capture(w6, r6, p6)
        open(os.path.join(p6, 'protocol-009-inputs.json'), 'a').write(' ')
        res6, _, _ = run_analyze(r6, p6, w6)
        checks['tamper_inputs_manifest: A gate (frozen list)'] = res6['decision'] == 'INCOMPLETE (data gate: A provenance/custody)' and \
            any('frozen list' in p for p in res6['gates']['A']['problems'])
        cases['tamper_inputs_manifest'] = {'decision': res6['decision']}
    for nm in ('neg_funding', 'liquidation', 'liquidation_mid', 'us_negative', 'no_funding_drift', 'thin_carry', 'fred_blocked', 'fred_html'):
        if nm in roots:
            w, root, pdir, res, out, net = roots[nm]
            replay_checks(w, res, out, checks)
    if 'liquidation' in roots:
        res = roots['liquidation'][3]
        checks['liquidation: one liquidation, C5 false'] = res['primary']['S1']['liquidations'] == 1 and res['criteria']['C5_no_liquidation'] is False
    if 'formats' in roots and 'pass' in roots:
        a, b = roots['formats'][3], roots['pass'][3]
        checks['formats: same numbers as pass (format variants, decoy SOL contract)'] = (
            a['primary']['S1'] == b['primary']['S1'] and a['us']['stats']['S1'] == b['us']['stats']['S1'] and
            a['us']['selected']['symbol'] == 'SLPZ30')
    for nm in ('fred_blocked', 'fred_html'):
        if nm in roots:
            checks['%s: cash falls back to 5.30%%' % nm] = roots[nm][3]['gates']['B']['cash_source'].startswith('fallback constant 5.30%')
    if 'pass' in roots:
        checks['pass: cash source is FRED'] = roots['pass'][3]['gates']['B']['cash_source'] == 'FRED DTB3'
    if 'liquidation_mid' in roots:
        checks['liquidation_mid: at least one liquidation'] = roots['liquidation_mid'][3]['primary']['S1']['liquidations'] >= 1
    if 'thin_carry' in roots:
        C = roots['thin_carry'][3]['criteria']
        checks['thin_carry: C1 true, C2 false (below the 2%/yr hurdle)'] = C['C1_excess_ci_above_zero'] is True and C['C2_economic_hurdle_2pct'] is False
    if 'us_coverage' in roots:
        res = roots['us_coverage'][3]
        checks['us_coverage: coverage below 0.95 with retries spent'] = res['us']['coverage'] < 0.95 and res['us']['non_200'] > 0
    if 'us_short' in roots:
        res = roots['us_short'][3]
        checks['us_short: 7 months < 9'] = res['us']['months'] == 7
    if 'no_funding_drift' in roots:
        res = roots['no_funding_drift'][3]
        checks['no_funding_drift: hedge-drift rebalances occur'] = res['primary']['S1']['rebalances'] > 0
    return checks, cases


# ---------------- capture-tool tests ----------------
def capture_tests(pdir_src, work, checks, files_override=None):
    sfx = '' if not files_override else '-m'

    def mk(name, **kw):
        w = base_world(name + sfx, **kw)
        root, pdir = build_root(w, work, pdir_src, files_override)
        return w, root, pdir
    cdir = lambda root: os.path.join(root, STUDY, 'capture-009')
    N1 = len(json.load(open(os.path.join(pdir_src, 'capture-plan-009.json')))['phase1']['requests'])
    rec = lambda root: json.load(open(os.path.join(cdir(root), 'capture-record-009.json')))
    receipts = lambda run: [json.loads(x) for x in open(os.path.join(run, 'receipts.ndjson')) if x.strip()]
    # retry once on a 500, then 200
    state = {'n': 0}

    def once(m, u, b, n):
        if 'jitosol_sol_ratio' in u and state['n'] == 0:
            state['n'] = 1
            return 500, b'oops'
        return None
    w, root, pdir = mk('cap_retry', faults=once)
    code, exc, net, _ = run_capture(w, root, pdir)
    r0 = receipts(os.path.join(cdir(root), 'phase1-run-001'))[0]
    st = json.load(open(os.path.join(cdir(root), 'phase1-run-001', 'STOPPED.json')))
    checks['capture: one retry after a 500, then 200'] = code == 0 and r0['status'] == 200 and len(r0['attempts']) == 2 and st['retries'] == 1 \
        and net.calls[1][3] - net.calls[0][3] >= 5.0
    # persistent primary failure
    w, root, pdir = mk('cap_primary_fail', faults=lambda m, u, b, n: (503, b'down') if 'jitosol' in u and '"start":"2022-12-16' in (b or b'').decode() else None)
    code, exc, net, _ = run_capture(w, root, pdir)
    R = rec(root)
    fr = [r for r in receipts(os.path.join(cdir(root), 'phase1-run-001')) if r['status'] == 503][0]
    checks['capture: persistent primary failure -> exit 1, record at phase1, no plan2'] = code == 1 and R['stopped_at'] == 'phase1' and \
        R['phase1_status'] == 'PRIMARY_INCOMPLETE' and not os.path.exists(os.path.join(cdir(root), 'plan2-001')) and len(fr['attempts']) == 2
    # a FRED failure does not stop the capture (the cash fallback applies later)
    w, root, pdir = mk('cap_fred_fail', faults=lambda m, u, b, n: (503, b'down') if 'fred.stlouisfed.org' in u else None)
    code, exc, net, _ = run_capture(w, root, pdir)
    R = rec(root)
    checks['capture: a FRED failure does not stop the capture'] = code == 0 and R['phase1_status'] == 'PRIMARY_COMPLETE' and R['stopped_at'] == 'phase2'
    # redirect status is a failure (fake layer); not retried
    w, root, pdir = mk('cap_redirect', faults=lambda m, u, b, n: (301, b'') if 'kobe' in u and n == 31 else None)
    code, exc, net, _ = run_capture(w, root, pdir)
    rr = [r for r in receipts(os.path.join(cdir(root), 'phase1-run-001')) if r['status'] == 301]
    checks['capture: a 3xx is recorded, not retried, and fails the primary'] = code == 1 and len(rr) == 1 and len(rr[0]['attempts']) == 1
    # Ctrl-C during phase 2: record still written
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
    # refuse: capture dir exists
    w, root, pdir = mk('cap_exists')
    os.makedirs(cdir(root))
    code, exc, net, _ = run_capture(w, root, pdir)
    checks['capture: refuses an existing capture-009'] = code == 2 and len(net.calls) == 0
    # refuse: frozen list mismatch
    w, root, pdir = mk('cap_list')
    open(os.path.join(pdir, 'capture-plan-009.json'), 'a').write(' ')
    code, exc, net, _ = run_capture(w, root, pdir)
    checks['capture: refuses a frozen-list mismatch'] = code == 2 and len(net.calls) == 0
    # phase 2: consecutive failures stop
    w, root, pdir = mk('cap_consec', faults=lambda m, u, b, n: (403, b'no') if '/rest/funding-rate' in u else None)
    code, exc, net, _ = run_capture(w, root, pdir)
    st = json.load(open(os.path.join(cdir(root), 'phase2-run-001', 'STOPPED.json')))
    checks['capture: 20 consecutive phase-2 failures stop phase 2'] = code == 0 and st['reason'] == 'CONSECUTIVE_FAILURES' and st['reads'] == 20 \
        and st['retries'] == 0
    # retry budget: 60 scattered 500s, at most 40 retries
    w, root, pdir = mk('cap_budget', faults=fault_every('/rest/funding-rate', 7))
    code, exc, net, _ = run_capture(w, root, pdir)
    st = json.load(open(os.path.join(cdir(root), 'phase2-run-001', 'STOPPED.json')))
    checks['capture: phase-2 retry budget capped at 40'] = st['retries'] == 40 and st['reason'] == 'COMPLETED'
    # phase-2 spacing >= 0.6 s
    w, root, pdir = mk('cap_spacing')
    code, exc, net, _ = run_capture(w, root, pdir)
    sp = [b[3] - a[3] for a, b in zip(net.calls[N1:-1], net.calls[N1 + 1:])]
    checks['capture: phase-2 spacing >= 0.6 s'] = code == 0 and min(sp) >= 0.6 - 1e-9
    # time cap (fixture plan with a 3-second phase-1 budget)
    w, root, pdir = mk('cap_timecap', plan_mod=lambda p: p['phase1']['limits'].update({'seconds': 3}))
    code, exc, net, _ = run_capture(w, root, pdir)
    st = json.load(open(os.path.join(cdir(root), 'phase1-run-001', 'STOPPED.json')))
    checks['capture: time cap stops phase 1'] = code == 1 and st['reason'] == 'TIME_CAP' and st['reads'] < N1
    # body too large is recorded, not retried
    w, root, pdir = mk('cap_toolarge', plan_mod=lambda p: p['phase1']['limits'].update({'body_bytes': 50}))
    code, exc, net, _ = run_capture(w, root, pdir)
    r0 = receipts(os.path.join(cdir(root), 'phase1-run-001'))[0]
    checks['capture: oversized body -> BODY_TOO_LARGE, no retry'] = code == 1 and r0['error'] == 'BODY_TOO_LARGE' and len(r0['attempts']) == 1
    # byte cap
    w, root, pdir = mk('cap_bytecap', plan_mod=lambda p: p['phase1']['limits'].update({'total_bytes': 3000}))
    code, exc, net, _ = run_capture(w, root, pdir)
    st = json.load(open(os.path.join(cdir(root), 'phase1-run-001', 'STOPPED.json')))
    checks['capture: byte cap stops phase 1'] = code == 1 and st['reason'] == 'BYTE_CAP'
    # the record lists every file and the tools
    w, root, pdir = mk('cap_record')
    code, exc, net, _ = run_capture(w, root, pdir)
    R = rec(root)
    n_files = sum(len(fs) for _, _, fs in os.walk(cdir(root))) - 1
    checks['capture: record lists every file, tools and list'] = R['stopped_at'] == 'phase2' and len(R['files_sha256']) == n_files and \
        R['tools_sha256']['capture_009.py'] == sha_f(os.path.join(pdir, 'capture_009.py')) and \
        R['sha256_list'] == sha_f(os.path.join(pdir, 'protocol-009.sha256')) and R['phase2_status'] == 'COMPLETED'


def http_tests(pdir_src, checks, cap_path=None):
    """Loopback-only: the real _http() must not follow redirects, must report 4xx/5xx with bodies and cap the body."""
    cap = load(cap_path or os.path.join(pdir_src, 'capture_009.py'), 'cap_http_test')

    class H(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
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
    finally:
        srv.shutdown()
        os.environ.update(saved)


def unit_tests(pdir_src, checks):
    pm = load(os.path.join(pdir_src, 'p009.py'), 'p009_units')
    checks['unit: parse_iso variants'] = (pm.parse_iso('2025-08-15T22:55:06Z') == kt(2025, 8, 15, 22, 55) + 6 and
                                          pm.parse_iso('2025-08-15T22:55:06.999Z') == kt(2025, 8, 15, 22, 55) + 6 and
                                          pm.parse_iso('2025-08-15T22:55:06+00:00') == kt(2025, 8, 15, 22, 55) + 6 and
                                          pm.parse_iso('2025-08-15T22:55:06') is None and pm.parse_iso('2025-08-15T22:55:06-05:00') is None)
    checks['unit: num'] = pm.num('0.000100') == 0.0001 and pm.num(True) is None and pm.num('1e-5') == 1e-5 and pm.num('nan') is None and pm.num('') is None
    pr = []
    sel, c = pm.select_instrument(json.dumps([dict(SOL_PERP, contract_unit='SOL'), BTC_PERP]).encode(), pr)
    checks['unit: instrument rule'] = sel is not None and sel['symbol'] == 'SLPZ30' and not pr
    checks['unit: block bootstrap of a constant'] = pm.block_boot([0.01] * 47) == {'lo95': 0.01, 'hi95': 0.01}
    checks['unit: month starts'] = len(pm.month_starts(pm.T0, pm.T1)) == 48 and pm.first_month_start_at_or_after(kt(2025, 8, 20)) == kt(2025, 9, 1)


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
