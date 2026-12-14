#!/usr/bin/env python3
"""Fixtures for protocol 011 v1.2 (no network). usage:
  python3 -B -I test_p011.py --protocol-dir DIR --work NEW_DIR --out NEW.json [--only NAME,...] [--fail-fast 1]
Each synthetic world is served by a fake HTTP layer (Jito Kobe ratio POSTs, the stake-pool account and GeckoTerminal hourly
candle pages with the real paging rule), captured by the real capture_011.py with a fake clock and preflight, and analyzed by the real p011.py with the
record and list pins. An independent reference engine in this file recomputes every leg from the world's own series (not from
the captured bodies) and must agree to 1e-9 relative. Tamper and gate worlds must give INCOMPLETE. Unit tests cover the pure
functions. The cases digest covers every decision and statistic (floats at 10 significant digits). Worlds whose fair value is
wrong must stop at the capture's pre-check (exit 4) without any DEX request."""
import base64
import contextlib
import datetime
import hashlib
import importlib.util
import io
import json
import math
import os
import shutil
import struct
import sys
import urllib.parse

HOUR, DAY = 3600, 86400
T0, T1 = 1782864000, 1794614400
T_HALF = T0 + (T1 - T0) // 2
J = 'J1toso1uCk3RLmjorhTtrVwY9HJ7X8V9yYac6Y7kGCPn'
W = 'So11111111111111111111111111111111111111112'
GEN0, GEN1 = T0 - 60 * DAY, T1 + 12 * DAY
CAP_T = 1797336000                  # 2026-12-15T12:00:00Z: when the fixtures' captures start
CAPTURE_BY = 1797552000             # 2026-12-18T00:00:00Z
POOL_ACCOUNT = 'Jito4APyf642JPZPx3hGc6WWJ8zPKtRbRs4P815Awbb'
POOL_PROGRAM = 'SPoo1Ku8WFXoNDMHPsrGSTSG1Y47rzgn41SLUNakuHy'
FILES = ('p011.py', 'capture_011.py', 'protocol-011-v1.2-inputs.json', 'capture-plan-011.json')
N_REQ = 25                          # 12 Kobe windows, the stake-pool read, 12 candle pages
I_CHAIN = 12
CHECKS, FAILED, FAIL_FAST = [0], [], [False]


def check(cond, what):
    CHECKS[0] += 1
    if not cond:
        FAILED.append(what)
        if FAIL_FAST[0]:
            print('FAIL (fail-fast):', what)
            raise SystemExit(1)
    return cond


def sha(b):
    return hashlib.sha256(b).hexdigest()


def shaf(p):
    return sha(open(p, 'rb').read())


def iso(t, plus=False, frac=False):
    s = datetime.datetime.fromtimestamp(t, datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%S')
    return s + ('.250' if frac else '') + ('+00:00' if plus else 'Z')


def close_rel(a, b, tol=1e-9):
    if a is None or b is None:
        return a is None and b is None
    return abs(a - b) <= tol * max(1.0, abs(a), abs(b))


def unb58(s):
    n = 0
    for c in s:
        n = n * 58 + '123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz'.index(c)
    return n.to_bytes(32, 'big')


def chain_answer(rate, owner=POOL_PROGRAM, mint=J, kind=1, size=611, supply=10 ** 16, enc='base64', null=False, rpc_error=False):
    """A getAccountInfo answer with the SPL stake-pool layout; every other byte is 7."""
    if rpc_error:
        return b'{"jsonrpc":"2.0","error":{"code":-32005,"message":"Node is behind"},"id":1}'
    raw = bytearray([7]) * 611
    raw[0] = kind
    raw[162:194] = unb58(mint)
    struct.pack_into('<QQ', raw, 258, int(round(rate * 10 ** 16)), supply)
    val = {'data': [base64.b64encode(bytes(raw[:size])).decode(), enc], 'owner': owner, 'lamports': 5143440, 'executable': False,
           'rentEpoch': 18446744073709551615, 'space': size}
    return json.dumps({'jsonrpc': '2.0', 'id': 1, 'result': {'context': {'slot': 476648739}, 'value': None if null else val}}).encode()


# ---------------- deterministic generator (independent PRNG) ----------------
class Rng:
    def __init__(self, seed):
        self.s = (seed * 2654435761 + 12345) & 0xFFFFFFFFFFFFFFFF or 1

    def u(self):                       # xorshift64*
        x = self.s
        x ^= (x >> 12) & 0xFFFFFFFFFFFFFFFF
        x ^= (x << 25) & 0xFFFFFFFFFFFFFFFF
        x ^= (x >> 27) & 0xFFFFFFFFFFFFFFFF
        self.s = x & 0xFFFFFFFFFFFFFFFF
        return ((x * 0x2545F4914F6CDD1D) & 0xFFFFFFFFFFFFFFFF) / 18446744073709551616.0

    def n(self):
        u1, u2 = max(self.u(), 1e-12), self.u()
        return math.sqrt(-2.0 * math.log(u1)) * math.cos(2.0 * math.pi * u2)


class World:
    """Ratio path with epoch steps, daily Kobe snapshots near 23:00Z, and three pools whose hourly closes follow the ratio times
    (1 + d(t)), d an AR(1) discount with injected episodes."""

    def __init__(self, name, pools, seed=1, mu=-0.0005, sigma=0.0002, phi=0.9, episodes=(), miss=0.0, joint_miss=(),
                 pool_noise=0.00005, pool_bias=(0.0, 0.0, 0.0), invert=False, fmt=None, kobe_gap=None, kobe_drop=None,
                 kobe_bad=None, close_bad=None, zero_vol=0.0, faults=None, dup_conflict=False, meta_bad=False, not_json=None,
                 expect=None, kobe_overlap=False, present=None, bias_fn=None, invert_pool=None, fees=None,
                 kobe_fn=None, chain=None):
        self.name, self.pools, self.expect = name, pools, expect or {}
        self.chain = chain or {}
        self.fees = fees  # None: the fees in the protocol inputs
        self.fmt, self.faults, self.invert = fmt or {}, faults, invert
        self.meta_bad, self.not_json, self.dup_conflict, self.kobe_overlap = meta_bad, not_json, dup_conflict, kobe_overlap
        r = Rng(seed)
        # ratio path: an epoch every 2.2 days (+-5%), +3 bp (+-20%) per epoch, as in Kobe's history before the window
        self.bounds, t, R = [], GEN0 - 10 * DAY, 1.2800
        while t < CAP_T + 10 * DAY:
            t += int(2.2 * DAY * (0.95 + 0.1 * r.u()))
            R *= 1.0 + 0.0003 * (0.8 + 0.4 * r.u())
            self.bounds.append((t, R))
        self.R0 = 1.2800
        # Kobe snapshots
        self.snaps = []
        d = (GEN0 // DAY) * DAY
        while d + DAY <= CAP_T:
            ts = d + 22 * HOUR + int(r.u() * 7200)
            self.snaps.append([ts, self.ratio(ts)])
            d += DAY
        if kobe_gap:
            self.snaps = [s for s in self.snaps if not kobe_gap[0] <= s[0] <= kobe_gap[1]]
        if kobe_drop:
            for s in self.snaps:
                if s[0] >= kobe_drop:
                    s[1] *= 1.0 - 0.0005
                    break
        if kobe_bad == 'last':
            [s for s in self.snaps if s[0] <= T1 + 8 * DAY][-1][1] = 2.5
        elif kobe_bad:
            for s in self.snaps:
                if s[0] >= kobe_bad:
                    s[1] = 2.5
                    break
        if kobe_fn:
            self.snaps = [[t_, kobe_fn(t_, v_)] for t_, v_ in self.snaps]
        # discount path
        ep = {}
        for (h0, length, level) in episodes:
            for k in range(length):
                ep[h0 + k * HOUR] = level
        self.d, x = {}, mu
        for h in range(GEN0, GEN1, HOUR):
            x = mu + phi * (x - mu) + sigma * r.n()
            self.d[h] = ep.get(h, x)
        jm = set()
        for (a, b) in joint_miss:
            jm.update(range(a, b, HOUR))
        self.candles = []
        for k, p in enumerate(pools):
            c = {}
            for h in range(GEN0, GEN1, HOUR):
                u0 = r.u()
                if h in jm or u0 < miss or (present is not None and not present(k, h, u0)):
                    continue
                mid = self.ratio(h + HOUR) * (1.0 + self.d[h])
                cl = mid * (1.0 + pool_bias[k] + (bias_fn(k, h) if bias_fn else 0.0) + pool_noise * r.n())
                if invert or invert_pool == k:
                    cl = 1.0 / cl
                v = 0.0 if r.u() < zero_vol else 500.0 + 5000.0 * r.u()
                c[h] = [h, cl * (1 + 0.0001 * r.u()), cl * 1.0003, cl * 0.9997, cl, v]
            self.candles.append(c)
        if close_bad:
            k, h = close_bad
            self.candles[k][h][4] = 5.0

    def ratio(self, t):
        R = self.R0
        for b, v in self.bounds:
            if b > t:
                break
            R = v
        return R

    def chain_rate(self):
        if 'vs_last' in self.chain:
            return self.snaps[-1][1] * (1.0 + self.chain['vs_last'])
        return self.ratio(CAP_T)

    # ---- the fake HTTP layer ----
    def http(self, method, url, body, n):
        if self.faults:
            f = self.faults(method, url, n)
            if f is not None:
                return f
        u = urllib.parse.urlsplit(url)
        if u.netloc == 'kobe.mainnet.jito.network' and method == 'POST':
            q = json.loads(body.decode())['range_filter']
            pa = lambda s: int(datetime.datetime.strptime(s, '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=datetime.timezone.utc).timestamp())
            a, b = pa(q['start']), pa(q['end'])
            lo = a - (DAY if self.kobe_overlap else 0)
            sel = [{'data': v, 'date': iso(t, self.fmt.get('kobe_plus'), self.fmt.get('kobe_frac'))} for t, v in self.snaps if lo <= t <= b]
            return 200, json.dumps({'ratios': sel}).encode()
        if u.netloc == 'api.mainnet-beta.solana.com' and method == 'POST':
            q = json.loads(body.decode())
            if q['method'] != 'getAccountInfo' or q['params'] != [POOL_ACCOUNT, {'encoding': 'base64', 'commitment': 'finalized'}]:
                return 400, b''
            return 200, chain_answer(self.chain_rate(), **{k: v for k, v in self.chain.items() if k != 'vs_last'})
        if u.netloc == 'api.geckoterminal.com' and method == 'GET':
            parts = u.path.split('/')
            pool = parts[parts.index('pools') + 1]
            qs = dict(urllib.parse.parse_qsl(u.query))
            if qs.get('currency') != 'token' or qs.get('token') != J or qs.get('aggregate') != '1':
                return 400, b'{"errors":[{"status":"400"}]}'
            if self.not_json and self.not_json in url:
                return 200, b'<html>busy</html>'
            k = self.pools.index(pool)
            bt, lim = int(qs['before_timestamp']), int(qs['limit'])
            rows = sorted((r for t, r in self.candles[k].items() if t <= bt), key=lambda r: -r[0])[:lim]
            rows = [list(r) for r in rows]
            if self.dup_conflict and bt == T0 + 1000 * HOUR - 1 and rows:
                rows[0][4] *= 1.001
            if self.fmt.get('strings'):
                rows = [[r[0]] + ['%.12f' % x for x in r[1:]] for r in rows]
            meta = {'base': {'address': J, 'symbol': 'JitoSOL'}, 'quote': {'address': W, 'symbol': 'SOL'}}
            if self.fmt.get('meta_swapped'):
                meta = {'base': meta['quote'], 'quote': meta['base']}
            if self.meta_bad:
                meta['quote'] = {'address': 'EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v'}
            return 200, json.dumps({'data': {'id': 'x', 'type': 'ohlcv_request_response', 'attributes': {'ohlcv_list': rows}},
                                    'meta': meta}).encode()
        return 404, b''

    # ---- what the analysis should see ----
    def served(self):
        """{pool index: {hour: (close, volume)}} for window hours, as the real paging serves them."""
        out = []
        for k in range(len(self.pools)):
            f = (lambda x: float('%.12f' % x)) if self.fmt.get('strings') else (lambda x: x)
            out.append({t: (f(r[4]), f(r[5])) for t, r in self.candles[k].items() if T0 <= t < T1})
        return out


# ---------------- independent reference engine ----------------
def ref_median(v):
    s = sorted(v)
    if not s:
        return None
    m = len(s) // 2
    return s[m] if len(s) % 2 == 1 else 0.5 * (s[m - 1] + s[m])


def ref_fair(snaps, stale=48 * HOUR):
    ts = [t for t, _ in sorted(snaps)]
    vs = [v for _, v in sorted(snaps)]

    def lo(T):
        best = None
        for i, t in enumerate(ts):
            if t <= T:
                best = i
            else:
                break
        return vs[best] if best is not None and T - ts[best] <= stale else None

    def hi(T):
        for i, t in enumerate(ts):
            if t >= T:
                return vs[i] if t - T <= 48 * HOUR else None
        return None
    return lo, hi


def ref_used(served):
    return [k for k, pc in enumerate(served) if sum(1 for t, (c, v) in pc.items() if v > 0) >= 0.5 * (T1 - T0) / HOUR]


def ref_price(leg, cs, price):
    if price == 'raw':
        return ref_median(cs)
    if price is not None:
        return price(cs)
    if len(cs) >= 3:
        return ref_median(cs)
    return max(cs) if leg == 'D' else min(cs)


def ref_legs(served, snaps, fees, theta=0.0025, cost=0.001, cost_stress=0.0025, cool_p=24 * HOUR, delay=True, price=None,
             wait_from=1, lock=72 * HOUR):
    lo_f, hi_f = ref_fair(snaps)
    lo_c, hi_c = {}, {}
    hours = list(range(T0, T1, HOUR))
    for T in hours:
        lo_c[T + HOUR], hi_c[T + HOUR] = lo_f(T + HOUR), hi_f(T + HOUR)
    used = ref_used(served)
    MM = {}
    for leg in ('D', 'P'):
        M = {}
        for t in hours:
            if price == 'raw':
                cs = [served[k][t][0] for k in used if t in served[k] and served[k][t][1] > 0]
            else:
                sgn = 1.0 if leg == 'D' else -1.0
                cs = [served[k][t][0] * (1.0 + sgn * 2.0 * fees[k]) for k in used if t in served[k] and served[k][t][1] > 0]
            if len(cs) >= 2:               # one pool trading alone gives no price
                M[t] = ref_price(leg, cs, price)
        MM[leg] = M
    res = {}
    for leg in ('D', 'P'):
        M = MM[leg]
        trades, i, missed = [], 0, 0
        blocked_until = T0
        while i < len(hours):
            t = hours[i]
            i += 1
            if t < blocked_until or t not in M:
                continue
            if leg == 'D':
                r = lo_c[t + HOUR]
                if r is None or not M[t] <= r * (1 - theta):
                    continue
            else:
                r = hi_c[t + HOUR]
                if r is None or not M[t] >= r * (1 + theta):
                    continue
            if delay:
                cand = [t + k * HOUR for k in range(wait_from, wait_from + 6) if t + k * HOUR < T1 and (t + k * HOUR) in M]
                e = cand[0] if cand else None
            else:
                e = t
            if e is None:
                missed += 1
                continue
            rr = lo_c[e + HOUR] if leg == 'D' else hi_c[e + HOUR]
            trades.append((t, e, M[e], rr))
            blocked_until = e + lock + HOUR if leg == 'D' else e + cool_p
        res[leg] = {'trades': trades, 'missed': missed}
    return res, MM, lo_c, hi_c


def ref_g(leg, m, r, c):
    return (r * 0.999 / (m * (1 + c)) - 1) if leg == 'D' else (m * (1 - c) / r - 1)


def ref_boot(g, reps=10000, seed=20261201):
    s = [seed & 0xFFFFFFFF]

    def rnd():
        s[0] = (s[0] + 0x6D2B79F5) & 0xFFFFFFFF
        t = s[0]
        t = ((t ^ (t >> 15)) * (t | 1)) & 0xFFFFFFFF
        t ^= (t + (((t ^ (t >> 7)) * (t | 61)) & 0xFFFFFFFF)) & 0xFFFFFFFF
        return ((t ^ (t >> 14)) & 0xFFFFFFFF) / 4294967296.0
    n = len(g)
    if n < 2:
        return None, None
    ms = sorted(math.fsum(g[int(rnd() * n)] for _ in range(n)) / n for _ in range(reps))
    return ms[int(math.floor(0.025 * (reps - 1) + 0.5))], ms[int(math.floor(0.975 * (reps - 1) + 0.5))]


def ref_block(pairs, reps=10000, seed=20261201):
    """Whole calendar weeks from T0 resampled; pairs of (entry, gain)."""
    s = [seed & 0xFFFFFFFF]

    def rnd():
        s[0] = (s[0] + 0x6D2B79F5) & 0xFFFFFFFF
        t = s[0]
        t = ((t ^ (t >> 15)) * (t | 1)) & 0xFFFFFFFF
        t ^= (t + (((t ^ (t >> 7)) * (t | 61)) & 0xFFFFFFFF)) & 0xFFFFFFFF
        return ((t ^ (t >> 14)) & 0xFFFFFFFF) / 4294967296.0
    by = {}
    for e, g in pairs:
        by.setdefault(int((e - T0) / (7 * DAY)), []).append(g)
    bl = [by[k] for k in sorted(by)]
    if len(bl) < 2:
        return [None, None]
    ms = []
    for _ in range(reps):
        pick = [bl[int(rnd() * len(bl))] for _ in bl]
        ms.append(sum(math.fsum(b) for b in pick) / sum(len(b) for b in pick))
    ms.sort()
    return [ms[int(math.floor(0.025 * (reps - 1) + 0.5))], ms[int(math.floor(0.975 * (reps - 1) + 0.5))]]


def ref_level(world):
    """Chain rate over the last snapshot, and the smallest and largest rise over 7 days, up to the capture."""
    lo, _ = ref_fair(world.snaps, stale=49 * HOUR)
    rises = [lo(t + 7 * DAY) / v - 1 for t, v in world.snaps if T0 - 7 * DAY <= t and t + 7 * DAY <= CAP_T]
    return world.chain_rate() / world.snaps[-1][1] - 1, [min(rises), max(rises)], len(rises)


def ref_eval(world, fees):
    served = world.served()
    snaps = [(t, v) for t, v in world.snaps]
    legs, M, lo_c, hi_c = ref_legs(served, snaps, fees)
    days = (T1 - T0) / DAY
    lo_f, hi_f = ref_fair(snaps)
    bench = hi_f(T1) / lo_f(T0)
    out = {}
    for leg in ('D', 'P'):
        tr = legs[leg]['trades']
        g = [ref_g(leg, m, r, 0.001) for (_, _, m, r) in tr]
        gs = [ref_g(leg, m, r, 0.0025) for (_, _, m, r) in tr]

        def ann(gl):
            mult = 1.0
            for x in gl:
                mult *= 1 + x
            if leg == 'D':
                mult /= bench
            return mult ** (365.0 / days) - 1
        n = len(g)
        lo, hi = ref_boot(g)
        h1 = [x for x, t in zip(g, tr) if t[1] < T_HALF]
        h2 = [x for x, t in zip(g, tr) if t[1] >= T_HALF]
        top = sorted(g, reverse=True)[3:]
        mean = (sum(g) / n) if n else None
        C = {'C1': n >= 15, 'C2': n >= 2 and mean > 0 and lo > 0, 'C3': bool(h1 and h2 and sum(h1) > 0 and sum(h2) > 0),
             'C4': ann(g) >= 0.01, 'C5': ann(gs) >= 0, 'C6': bool(top) and sum(top) / len(top) > 0}
        if not C['C1']:
            dec = 'INCOMPLETE' if all(C[k] for k in ('C2', 'C3', 'C4', 'C5', 'C6')) else 'NOT SUPPORTED'
        else:
            dec = 'SUPPORTED' if all(C.values()) else 'NOT SUPPORTED'
        out[leg] = {'decision': dec, 'C': C, 'n': n, 'mean_g': mean, 'ci95': [lo, hi], 'excess_annual': ann(g),
                    'excess_annual_stress': ann(gs), 'mean_g_without_top3': (sum(top) / len(top)) if top else None,
                    'sum_g_halves': [math.fsum(h1), math.fsum(h2)], 'missed': legs[leg]['missed'],
                    'trades': [(t, e) for (t, e, _, _) in tr],
                    'mean_g_cost_0': sum(ref_g(leg, m, r, 0.0) for (_, _, m, r) in tr) / n if n else None,
                    'pairs': [(e, x) for (_, e, _, _), x in zip(tr, g)]}
    # descriptive checks: theta variants and best-pool price
    desc = {}
    for th in (0.0010, 0.0015, 0.0050):
        lg, *_ = ref_legs(served, snaps, fees, theta=th)
        for leg in ('D', 'P'):
            desc['%s_theta_%g_bp' % (leg, th * 1e4)] = len(lg[leg]['trades'])
    for nm, kw in (('no_entry_delay', {'delay': False}), ('entry_delay_3h', {'wait_from': 3}), ('raw_median_close', {'price': 'raw'})):
        lg, *_ = ref_legs(served, snaps, fees, **kw)
        for leg in ('D', 'P'):
            desc['%s_%s' % (leg, nm)] = len(lg[leg]['trades'])
    lg, *_ = ref_legs(served, snaps, fees, cool_p=HOUR)
    desc['P_cooldown_1h'] = len(lg['P']['trades'])
    lg, *_ = ref_legs(served, snaps, fees, lock=168 * HOUR)
    desc['D_lock_168h'] = len(lg['D']['trades'])
    lg, *_ = ref_legs(served, snaps, fees, price=min)
    desc['D_best_pool_price'] = len(lg['D']['trades'])
    lg, *_ = ref_legs(served, snaps, fees, price=max)
    desc['P_best_pool_price'] = len(lg['P']['trades'])
    return out, bench, desc


# ---------------- harness ----------------
def load(path, name):
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def build_root(work, name, src, pools=None, fees=None):
    root = os.path.join(work, name, 'data')
    pdir = os.path.join(root, 'sol-jitosol-dex-gap-20261201', 'protocol-011-v1.2')
    os.makedirs(pdir)
    for f in ('p011.py', 'capture_011.py'):
        shutil.copyfile(os.path.join(src, f), os.path.join(pdir, f))
    pm = load(os.path.join(pdir, 'p011.py'), 'p011_plan_%s' % name)
    inputs = json.load(open(os.path.join(src, 'protocol-011-v1.2-inputs.json')))
    if pools is not None:
        inputs = dict(inputs, pools=pools)
    if fees is not None:
        inputs = dict(inputs, fees=fees)
    with open(os.path.join(pdir, 'protocol-011-v1.2-inputs.json'), 'w') as f:
        f.write(json.dumps(inputs, indent=1, sort_keys=True) + '\n')
    with open(os.path.join(pdir, 'capture-plan-011.json'), 'w') as f:
        f.write(json.dumps(pm.make_plan(inputs['pools']), indent=1, sort_keys=True) + '\n')
    with open(os.path.join(pdir, 'protocol-011-v1.2.sha256'), 'w') as f:
        for fn in FILES:
            f.write('%s  %s\n' % (shaf(os.path.join(pdir, fn)), fn))
    return root, pdir, inputs['pools']


def capture(world, root, pdir, preflight=None, wall0=CAP_T, tool=None):
    cap = load(tool or os.path.join(pdir, 'capture_011.py'), 'cap_%s' % world.name)
    clock = {'t': 1000.0, 'sleeps': 0.0, 'calls': 0}
    log = []

    def http(method, url, body, timeout, max_bytes):
        clock['calls'] += 1
        clock.setdefault('times', []).append((urllib.parse.urlsplit(url).netloc, clock['t']))
        clock['t'] += 0.2
        log.append((method, url, body))
        if world.name in ('sigterm', 'sighup') and clock['calls'] == 8:
            import signal as _s
            os.kill(os.getpid(), _s.SIGTERM if world.name == 'sigterm' else _s.SIGHUP)
        st, b = world.http(method, url, body, clock['calls'])
        return st, {'content-type': 'application/json'}, b, None if st is not None else 'URLError: fake'

    def sleep(s):
        clock['t'] += s
        clock['sleeps'] += s
    cap.HTTP, cap.SLEEP, cap.CLOCK = http, sleep, (lambda: clock['t'])
    cap.WALL = lambda: datetime.datetime.fromtimestamp(wall0 + clock['t'] - 1000.0, datetime.timezone.utc)
    cap.PREFLIGHT = preflight or (lambda h: None)
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        try:
            code = cap.main(['capture_011.py', '--data-root', root])
        except KeyboardInterrupt:
            code = 'interrupted'
    out = buf.getvalue()
    import re
    m = re.findall(r'"capture_record_sha256": "([0-9a-f]{64})"', out)
    pin = m[0] if m else None
    return code, pin, log, clock, out


def analyze(root, pdir, out, pin, list_pin, tag):
    pm = load(os.path.join(pdir, 'p011.py'), 'p011_an_%s' % tag)
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        pm.analyze(root, out, pin, list_pin)
    return json.load(open(os.path.join(out, 'results.json'))), pm


def summary(res):
    s = {'decision': res['decision'], 'gates': {k: v['pass'] for k, v in res['gates'].items()}}
    if res.get('legs'):
        for leg, L in res['legs'].items():
            s[leg] = {'C': L['criteria'], 'stats': L['stats']}
        s['descriptive'] = res.get('descriptive')
        s['bench'] = res.get('benchmark_jitosol_multiple')
        s['gateB_stats'] = res['gates']['B']['stats']
    else:
        s['problems_A'] = res['gates']['A']['problems'][:3]
        if 'B' in res['gates']:
            s['problems_B'] = res['gates']['B']['problems'][:3]
    return s


def compare(world, res, tag, fees):
    exp, bench, desc = ref_eval(world, fees)
    check(close_rel(res['benchmark_jitosol_multiple'], bench), '%s: benchmark' % tag)
    served = world.served()
    used = ref_used(served)
    check(res['gates']['B']['stats']['used_pools'] == [k + 1 for k in used], '%s: used pools' % tag)
    hrs = set(t for k in used for t, (c, v) in served[k].items() if v > 0)
    gbs = res['gates']['B']['stats']
    two = set(t for t in hrs if sum(1 for k in used if served[k].get(t, (0, 0))[1] > 0) >= 2)
    check(gbs['hours_with_a_trade'] == len(hrs), '%s: hours with a trade %s vs %s' % (tag, gbs['hours_with_a_trade'], len(hrs)))
    check(gbs['hours_with_price'] == len(two), '%s: hours with a price %s vs %s' % (tag, gbs['hours_with_price'], len(two)))
    n_wk = -(-(T1 - T0) // (7 * DAY))
    wk = [0] * n_wk
    for t in two:
        wk[(t - T0) // (7 * DAY)] += 1
    last_h = (T1 - T0) // HOUR - 168 * (n_wk - 1)
    check(close_rel(gbs['lowest_weekly_priced_share'], min(n / (168.0 if i < n_wk - 1 else float(last_h)) for i, n in enumerate(wk))), '%s: lowest week' % tag)
    dev, rises, spans = ref_level(world)
    lv = gbs['fair_value_level']
    check(close_rel(lv['chain_over_last_kobe_minus_1'], dev) and all(close_rel(a, b) for a, b in zip(lv['kobe_rise_7d'], rises)) and
          lv['kobe_rise_spans'] == spans, '%s: fair value level %s vs %s %s %s' % (tag, lv, dev, rises, spans))
    check(gbs['candles_per_pool'] == [sum(1 for t, (c, v) in pc.items() if v > 0) for pc in served], '%s: candles per pool' % tag)
    check(gbs['kobe_snapshots'] == len(set(t for t, _ in world.snaps if T0 - 7 * DAY <= t <= CAPTURE_BY)), '%s: kobe snapshots' % tag)
    for leg in ('D', 'P'):
        L, E = res['legs'][leg], exp[leg]
        dec = res['decision'][leg]
        want = {'SUPPORTED': 'SUPPORTED (provisional)', 'NOT SUPPORTED': 'NOT SUPPORTED'}.get(E['decision'], 'INCOMPLETE (fewer')
        check(dec.startswith(want), '%s %s: decision %s vs reference %s' % (tag, leg, dec, E['decision']))
        check(L['criteria'] == E['C'], '%s %s: criteria %s vs %s' % (tag, leg, L['criteria'], E['C']))
        st = L['stats']
        check(st['n'] == E['n'], '%s %s: n %s vs %s' % (tag, leg, st['n'], E['n']))
        check(st['missed_signals'] == E['missed'], '%s %s: missed' % (tag, leg))
        for k in ('mean_g', 'excess_annual', 'excess_annual_stress', 'mean_g_without_top3'):
            check(close_rel(st[k], E[k]), '%s %s: %s %r vs %r' % (tag, leg, k, st[k], E[k]))
        check(all(close_rel(a, b) for a, b in zip(st['ci95'], E['ci95'])), '%s %s: ci95' % (tag, leg))
        check(all(close_rel(a, b) for a, b in zip(st['sum_g_halves'], E['sum_g_halves'])), '%s %s: halves' % (tag, leg))
    d = res['descriptive']
    for leg in ('D', 'P'):
        for th in (0.0010, 0.0015, 0.0050):
            k = 'theta_%g_bp' % (th * 1e4)
            check(d[leg][k]['n'] == desc['%s_%s' % (leg, k)], '%s %s: descriptive %s' % (tag, leg, k))
        check(d[leg]['no_entry_delay']['n'] == desc['%s_no_entry_delay' % leg], '%s %s: no delay' % (tag, leg))
        check(d[leg]['best_pool_price']['n'] == desc['%s_best_pool_price' % leg], '%s %s: best pool' % (tag, leg))
        check(d[leg]['entry_delay_3h']['n'] == desc['%s_entry_delay_3h' % leg], '%s %s: entry delay 3 h' % (tag, leg))
        check(d[leg]['raw_median_close']['n'] == desc['%s_raw_median_close' % leg], '%s %s: raw median close' % (tag, leg))
    for leg in ('D', 'P'):
        check(close_rel(d[leg]['cost_0']['mean_g'], exp[leg]['mean_g_cost_0']), '%s %s: descriptive cost 0' % (tag, leg))
        if tag in ('base_d_supported', 'premium_p_supported', 'mixed_both'):
            check(all(close_rel(a, b) for a, b in zip(d[leg]['weekly_block_ci95'], ref_block(exp[leg]['pairs']))), '%s %s: weekly block interval' % (tag, leg))
    check(d['P']['cooldown_1h']['n'] == desc['P_cooldown_1h'], '%s: P cooldown 1h' % tag)
    check(d['D']['lock_168h']['n'] == desc['D_lock_168h'], '%s: D lock 168 h' % tag)
    for leg in ('D', 'P'):
        want = world.expect.get(leg)
        if want:
            check(res['decision'][leg].startswith(want), '%s %s: expected %s, got %s' % (tag, leg, want, res['decision'][leg]))
    return exp


def episodes(n, level, length=8, first=T0 + 3 * DAY, step=None, last=T1 - 4 * DAY):
    step = step or (last - first) // max(n, 1)
    return tuple((first + k * step - (first + k * step) % HOUR + 5 * HOUR, length, level) for k in range(n))


_W43 = [None]


def worlds(pools):
    W_ = []
    _W43[0] = World(name='server43', pools=pools, seed=43)
    add = lambda **kw: W_.append(World(pools=pools, **kw))
    add(name='base_d_supported', seed=11, episodes=episodes(26, -0.0060), expect={'D': 'SUPPORTED', 'P': 'NOT SUPPORTED'})
    add(name='null', seed=12, expect={'D': 'NOT SUPPORTED', 'P': 'NOT SUPPORTED'})
    add(name='premium_p_supported', seed=13, mu=0.0, episodes=episodes(30, 0.0050, length=5), expect={'P': 'SUPPORTED'})
    add(name='few_big', seed=14, episodes=episodes(8, -0.0300), expect={'D': 'INCOMPLETE (fewer'})
    add(name='few_small', seed=15, episodes=episodes(6, -0.0040), expect={'D': 'NOT SUPPORTED'})
    add(name='first_half_only', seed=16, episodes=episodes(20, -0.0060, last=T_HALF - 4 * DAY), expect={'D': 'NOT SUPPORTED'})
    add(name='marginal_costs', seed=17, episodes=episodes(26, -0.0030), expect={})
    add(name='twelve_trades', seed=23, episodes=episodes(12, -0.0060), expect={'D': 'INCOMPLETE (fewer'})
    nz = episodes(24, -0.0080)
    add(name='noisy_d', seed=24, episodes=tuple((h0, 8 if k % 12 < 3 else 1, lv) for k, (h0, _, lv) in enumerate(nz)), expect={})
    add(name='mixed_both', seed=18, mu=-0.0002, sigma=0.0012, phi=0.97, expect={})
    add(name='missing_hours', seed=19, miss=0.04, episodes=episodes(22, -0.0060), expect={})
    ep = episodes(20, -0.0060)
    gaps = tuple((h0 + HOUR, h0 + 3 * HOUR) for (h0, _, _) in ep[:5]) + tuple((h0 + HOUR, h0 + 7 * HOUR) for (h0, _, _) in ep[5:7])
    add(name='entry_gaps', seed=20, episodes=tuple((h0, 1, lv) for (h0, _, lv) in ep), joint_miss=gaps, expect={})
    add(name='formats', seed=21, episodes=episodes(18, -0.0060), fmt={'strings': True, 'kobe_plus': True, 'kobe_frac': True,
                                                                      'meta_swapped': True}, zero_vol=0.02, kobe_overlap=True)
    add(name='retry_429', seed=22, episodes=episodes(26, -0.0060),
        faults=lambda m, u, n: (429, b'{"status":"429"}') if n in (1, 3, 4, 13, 14, 15, 20) else None)
    flaky_seen = set()

    def flaky(m, u, n):              # one unusable HTTP 200 answer from each host, then the right one (review of v1.1, N3)
        h = urllib.parse.urlsplit(u).netloc
        if h in flaky_seen:
            return None
        flaky_seen.add(h)
        return 200, {'kobe.mainnet.jito.network': b'', 'api.mainnet-beta.solana.com': chain_answer(1.28, null=True)}.get(h, b'<html>busy</html>')
    add(name='retry_unusable_200', seed=29, episodes=episodes(26, -0.0060), faults=flaky)
    # F1: a thin, bursty pool printing 3% low must not create trades (it is not a used pool)
    bursts = set()
    for (h0, ln, _) in episodes(26, 0.0, length=6):
        bursts.update(range(h0, h0 + 6 * HOUR, HOUR))
    add(name='thin_burst_pool', seed=25, mu=0.0, sigma=0.0002,
        present=lambda k, h, u: k == 0 or (k == 1 and u < 0.85) or (k == 2 and h in bursts),
        bias_fn=lambda k, h: -0.03 if k == 2 else 0.0, expect={'D': 'NOT SUPPORTED', 'P': 'NOT SUPPORTED'})
    add(name='two_pool_hours', seed=26, episodes=episodes(22, -0.0060),
        present=lambda k, h, u: (k < 2 and u < 0.93) or (k == 2 and u < 0.3), expect={})
    # F2: in pools at the fee cap (5 bp), prints 30 bp off on the trader's far side trigger nothing once moved by 2 x fee. The
    # fees are fixed here, whatever the frozen pools charge: in a 1 bp pool a one-sided print is at most about 2 bp off, so a
    # sustained 30 bp gap there would be a real gap.
    add(name='print_side_only_d', seed=27, mu=0.0, sigma=0.00005, episodes=episodes(30, -0.0030, length=10),
        fees=[0.0005] * 3, expect={'D': 'NOT SUPPORTED'})
    add(name='print_side_only_p', seed=28, mu=0.0, sigma=0.00005, episodes=episodes(30, 0.0030, length=10),
        fees=[0.0005] * 3, expect={'P': 'NOT SUPPORTED'})
    # a pool that is wrong only while the other two are silent sets no price (review of v1.0, F2)
    alone = set(h0 + j * HOUR for (h0, _, _) in episodes(26, 0.0) for j in range(2))
    for nm, sd, bad in (('lone_pool_low', 48, -0.03), ('lone_pool_high', 49, 0.03)):
        add(name=nm, seed=sd, mu=0.0, present=lambda k, h, u, a=alone: not (k < 2 and h in a),
            bias_fn=lambda k, h, a=alone, b=bad: b if k == 2 and h in a else 0.0, expect={'D': 'NOT SUPPORTED', 'P': 'NOT SUPPORTED'})
    # gate worlds: each must give INCOMPLETE (data gate: B data)
    B = {'D': 'INCOMPLETE (data gate: B', 'P': 'INCOMPLETE (data gate: B'}
    add(name='gate_coverage', seed=30, joint_miss=tuple((T0 + k * 10 * HOUR, T0 + k * 10 * HOUR + 2 * HOUR) for k in range(365)), expect=B)
    add(name='gate_orientation', seed=31, invert=True, expect=B)
    add(name='gate_close_range', seed=32, close_bad=(1, T0 + 500 * HOUR), expect=B)
    add(name='gate_kobe_gap', seed=33, kobe_gap=(T0 + 50 * DAY, T0 + 53 * DAY), expect=B)
    add(name='gate_kobe_drop', seed=34, kobe_drop=T0 + 70 * DAY, expect=B)
    add(name='gate_kobe_bad', seed=35, kobe_bad=T0 + 30 * DAY, expect=B)
    add(name='gate_kobe_bad_unused', seed=44, kobe_bad='last', expect=B)
    add(name='gate_disagree', seed=36, pool_bias=(0.0, 0.0, 0.0080), expect=B)
    add(name='gate_dup_conflict', seed=37, dup_conflict=True, expect=B)
    add(name='gate_meta', seed=38, meta_bad=True, expect=B)
    bts = ['before_timestamp=%d&' % e for e in (T1 - 1, T1 - 1 - 1000 * HOUR, T1 - 1 - 2000 * HOUR, T0 + 1000 * HOUR - 1)]
    add(name='gate_not_json', seed=39, not_json=bts[2], expect=B)
    add(name='gate_500', seed=40, faults=lambda m, u, n: (500, b'') if bts[1] in u and pools[1] in u else None, expect=B)
    add(name='gate_non200_valid_body', seed=43, faults=lambda m, u, n: (203, World.http(_W43[0], m, u, None, 0)[1]) if bts[0] in u and pools[2] in u else None, expect=B)
    add(name='gate_inverted_active_pool', seed=45, invert_pool=2, expect=B)
    add(name='gate_little_overlap', seed=47, present=lambda k, h, u: (k == 0 and (h // HOUR) % 2 == 0) or
        (k == 1 and ((h // HOUR) % 2 == 1 or T0 <= h < T0 + 100 * HOUR)), expect=B)
    add(name='gate_one_used_pool', seed=46, present=lambda k, h, u: k == 0 or u < 0.3, expect=B)
    add(name='gate_kobe_404', seed=41, faults=lambda m, u, n: (404, b'') if m == 'POST' and n == 5 else None, expect=B)
    # the level of the fair value (review of v1.0, F1): closes follow the true rate, only the Kobe answer or the account is off
    add(name='gate_kobe_low', seed=50, mu=0.0, kobe_fn=lambda t, v: v * (1 - 0.0020), expect=B)
    add(name='gate_kobe_high', seed=51, mu=0.0, kobe_fn=lambda t, v: v * (1 + 0.0040), expect=B)
    add(name='gate_kobe_stuck', seed=52, mu=0.0, kobe_fn=lambda t, v: 1.2850, chain={'vs_last': 0.0}, expect=B)
    add(name='gate_kobe_low_then_right', seed=53, mu=0.0, kobe_fn=lambda t, v: v * (1 - 0.0030) if t < T_HALF else v, expect=B)
    add(name='gate_kobe_gap_after_window', seed=61, kobe_gap=(T1 + 6 * DAY, T1 + 9 * DAY), expect=B)
    add(name='gate_chain_off', seed=54, chain={'vs_last': 0.0012}, expect=B)
    add(name='gate_chain_other_pool', seed=55, chain={'mint': W}, expect=B)
    add(name='gate_chain_null', seed=56, chain={'null': True}, expect=B)
    add(name='gate_chain_rpc_error', seed=57, chain={'rpc_error': True}, expect=B)
    # hours with a price (F2, F3)
    add(name='gate_few_priced_hours', seed=58, present=lambda k, h, u: k == 0 or (h // HOUR) % 4 != 0, expect=B)
    add(name='gate_first_week_missing', seed=59, joint_miss=((T0, T0 + 170 * HOUR),), expect=B)
    w_ = World(name='gate_no_benchmark', pools=pools, seed=60, expect=B)
    w_.snaps = sorted([s for s in w_.snaps if not T0 - 2 * DAY <= s[0] < T0] + [[T0 + 1800, w_.ratio(T0 + 1800)]])
    W_.append(w_)
    add(name='gate_network', seed=42, faults=lambda m, u, n: (None, b'') if bts[3] in u and pools[0] in u else None, expect=B)
    return W_


PRECHECK_WORLDS = ('gate_kobe_gap', 'gate_kobe_drop', 'gate_kobe_bad', 'gate_kobe_bad_unused', 'gate_kobe_404', 'gate_kobe_low',
                   'gate_kobe_high', 'gate_kobe_stuck', 'gate_kobe_low_then_right', 'gate_kobe_gap_after_window', 'gate_chain_off',
                   'gate_chain_other_pool', 'gate_chain_null', 'gate_chain_rpc_error', 'gate_no_benchmark')
TAMPER = ('tamper_body', 'tamper_receipt_rehash', 'tamper_record', 'wrong_pin', 'wrong_list_pin', 'extra_file', 'missing_file',
          'ds_store', 'plan_edited', 'inputs_pools_swapped', 'stopped_edited', 'p011_edited', 'tamper_request_body_sha',
          'tamper_body_rehash_record', 'plan_limits_edited', 'foreign_tools_sha', 'inputs_fee_too_high', 'late_receipt', 'late_record',
          'receipt_time_unreadable', 'receipt_index', 'record_list_sha', 'body_and_receipt_edited', 'list_omits_inputs',
          'listed_capture_swapped')


def tamper(kind, root, pdir, pin, list_pin):
    cap = os.path.join(root, 'sol-jitosol-dex-gap-20261201', 'capture-011-v1.2')
    rec_p = os.path.join(cap, 'capture-record-011.json')

    def rehash_record():
        rec = json.load(open(rec_p))
        for rel in list(rec['files_sha256']):
            rec['files_sha256'][rel] = shaf(os.path.join(cap, rel))
        os.chmod(rec_p, 0o644)
        open(rec_p, 'w').write(json.dumps(rec, indent=1, sort_keys=True) + '\n')
    if kind == 'tamper_body':
        p = os.path.join(cap, 'raw', '015.body')
        b = bytearray(open(p, 'rb').read())
        b[-50] = ord('7') if b[-50] != ord('7') else ord('8')
        open(p, 'wb').write(bytes(b))
    elif kind == 'tamper_receipt_rehash':
        lines = open(os.path.join(cap, 'receipts.ndjson')).read().split('\n')
        r = json.loads(lines[14])
        r['url'] = r['url'].replace('limit=1000', 'limit=999')
        lines[14] = json.dumps(r, sort_keys=True)
        open(os.path.join(cap, 'receipts.ndjson'), 'w').write('\n'.join(lines))
        rehash_record()
        pin = shaf(rec_p)
    elif kind == 'tamper_record':
        rec = json.load(open(rec_p))
        rec['reason'] = 'COMPLETED'
        rec['utc'] = 'x'
        open(rec_p, 'w').write(json.dumps(rec, indent=1, sort_keys=True) + '\n')
    elif kind == 'wrong_pin':
        pin = '0' * 64
    elif kind == 'wrong_list_pin':
        list_pin = '1' * 64
    elif kind == 'extra_file':
        open(os.path.join(cap, 'raw', 'extra.body'), 'w').write('{}')
    elif kind == 'missing_file':
        os.remove(os.path.join(cap, 'raw', '003.body'))
    elif kind == 'ds_store':
        open(os.path.join(cap, 'raw', '.DS_Store'), 'w').write('x')
        open(os.path.join(cap, '._receipts.ndjson'), 'w').write('x')
    elif kind == 'plan_edited':
        p = os.path.join(pdir, 'capture-plan-011.json')
        pl = json.load(open(p))
        pl['requests'][14]['url'] = pl['requests'][14]['url'].replace('limit=1000', 'limit=10')
        open(p, 'w').write(json.dumps(pl, indent=1, sort_keys=True) + '\n')
        lines = [ln for ln in open(os.path.join(pdir, 'protocol-011-v1.2.sha256')).read().split('\n') if ln]
        lines = ['%s  %s' % (shaf(os.path.join(pdir, ln.split(None, 1)[1])), ln.split(None, 1)[1]) for ln in lines]
        open(os.path.join(pdir, 'protocol-011-v1.2.sha256'), 'w').write('\n'.join(lines) + '\n')
        list_pin = shaf(os.path.join(pdir, 'protocol-011-v1.2.sha256'))
    elif kind == 'inputs_pools_swapped':
        p = os.path.join(pdir, 'protocol-011-v1.2-inputs.json')
        inp = json.load(open(p))
        inp['pools'] = [inp['pools'][1], inp['pools'][0]] + inp['pools'][2:]
        open(p, 'w').write(json.dumps(inp, indent=1, sort_keys=True) + '\n')
        lines = [ln for ln in open(os.path.join(pdir, 'protocol-011-v1.2.sha256')).read().split('\n') if ln]
        lines = ['%s  %s' % (shaf(os.path.join(pdir, ln.split(None, 1)[1])), ln.split(None, 1)[1]) for ln in lines]
        open(os.path.join(pdir, 'protocol-011-v1.2.sha256'), 'w').write('\n'.join(lines) + '\n')
        list_pin = shaf(os.path.join(pdir, 'protocol-011-v1.2.sha256'))
    elif kind == 'stopped_edited':
        p = os.path.join(cap, 'STOPPED.json')
        s = json.load(open(p))
        s['reads'] = s['reads'] + 1
        os.chmod(p, 0o644)
        open(p, 'w').write(json.dumps(s, sort_keys=True) + '\n')
        rehash_record()
        pin = shaf(rec_p)
    elif kind == 'tamper_request_body_sha':
        lines = open(os.path.join(cap, 'receipts.ndjson')).read().split('\n')
        r = json.loads(lines[0])
        r['request_body_sha256'] = sha(b'x')
        lines[0] = json.dumps(r, sort_keys=True)
        open(os.path.join(cap, 'receipts.ndjson'), 'w').write('\n'.join(lines))
        rehash_record()
        pin = shaf(rec_p)
    elif kind == 'tamper_body_rehash_record':
        p = os.path.join(cap, 'raw', '015.body')
        d = json.loads(open(p).read())
        d['data']['attributes']['ohlcv_list'][5][4] *= 0.99
        open(p, 'w').write(json.dumps(d))
        rehash_record()
        pin = shaf(rec_p)
    elif kind == 'plan_limits_edited':
        p = os.path.join(pdir, 'capture-plan-011.json')
        pl = json.load(open(p))
        pl['limits']['retries_total'] = 99
        open(p, 'w').write(json.dumps(pl, indent=1, sort_keys=True) + '\n')
        lines = [ln for ln in open(os.path.join(pdir, 'protocol-011-v1.2.sha256')).read().split('\n') if ln]
        lines = ['%s  %s' % (shaf(os.path.join(pdir, ln.split(None, 1)[1])), ln.split(None, 1)[1]) for ln in lines]
        open(os.path.join(pdir, 'protocol-011-v1.2.sha256'), 'w').write('\n'.join(lines) + '\n')
        list_pin = shaf(os.path.join(pdir, 'protocol-011-v1.2.sha256'))
        rec = json.load(open(rec_p))
        rec['sha256_list'] = list_pin
        open(rec_p, 'w').write(json.dumps(rec, indent=1, sort_keys=True) + '\n')
        pin = shaf(rec_p)
    elif kind == 'inputs_fee_too_high':
        p = os.path.join(pdir, 'protocol-011-v1.2-inputs.json')
        inp = json.load(open(p))
        inp['fees'] = inp['fees'][:-1] + [0.0030]
        open(p, 'w').write(json.dumps(inp, indent=1, sort_keys=True) + '\n')
        lines = [ln for ln in open(os.path.join(pdir, 'protocol-011-v1.2.sha256')).read().split('\n') if ln]
        lines = ['%s  %s' % (shaf(os.path.join(pdir, ln.split(None, 1)[1])), ln.split(None, 1)[1]) for ln in lines]
        open(os.path.join(pdir, 'protocol-011-v1.2.sha256'), 'w').write('\n'.join(lines) + '\n')
        list_pin = shaf(os.path.join(pdir, 'protocol-011-v1.2.sha256'))
        rec = json.load(open(rec_p))
        rec['sha256_list'] = list_pin
        open(rec_p, 'w').write(json.dumps(rec, indent=1, sort_keys=True) + '\n')
        pin = shaf(rec_p)
    elif kind == 'foreign_tools_sha':
        rec = json.load(open(rec_p))
        rec['tools_sha256']['capture_011.py'] = '0' * 64
        open(rec_p, 'w').write(json.dumps(rec, indent=1, sort_keys=True) + '\n')
        pin = shaf(rec_p)
    elif kind in ('late_receipt', 'receipt_time_unreadable', 'receipt_index'):
        lines = open(os.path.join(cap, 'receipts.ndjson')).read().split('\n')
        r = json.loads(lines[N_REQ - 1])
        r.update({'late_receipt': {'finished_utc': '2026-12-18T00:00:00+00:00'}, 'receipt_time_unreadable': {'finished_utc': 'yesterday'},
                  'receipt_index': {'index': N_REQ - 2}}[kind])
        lines[N_REQ - 1] = json.dumps(r, sort_keys=True)
        open(os.path.join(cap, 'receipts.ndjson'), 'w').write('\n'.join(lines))
        rehash_record()
        pin = shaf(rec_p)
    elif kind in ('late_record', 'record_list_sha'):
        rec = json.load(open(rec_p))
        rec.update({'late_record': {'utc': '2026-12-18T00:00:00+00:00'}, 'record_list_sha': {'sha256_list': '0' * 64}}[kind])
        open(rec_p, 'w').write(json.dumps(rec, indent=1, sort_keys=True) + '\n')
        pin = shaf(rec_p)
    elif kind == 'body_and_receipt_edited':          # consistent with each other, not with the record
        p = os.path.join(cap, 'raw', '015.body')
        d = json.loads(open(p).read())
        d['data']['attributes']['ohlcv_list'][5][4] *= 0.99
        open(p, 'w').write(json.dumps(d))
        lines = open(os.path.join(cap, 'receipts.ndjson')).read().split('\n')
        lines[15] = json.dumps(dict(json.loads(lines[15]), sha256=shaf(p)), sort_keys=True)
        open(os.path.join(cap, 'receipts.ndjson'), 'w').write('\n'.join(lines))
    elif kind in ('list_omits_inputs', 'listed_capture_swapped'):
        lp = os.path.join(pdir, 'protocol-011-v1.2.sha256')
        if kind == 'listed_capture_swapped':
            open(os.path.join(pdir, 'capture_011.py'), 'a').write('\n# another tool\n')
        names = [ln.split(None, 1)[1] for ln in open(lp).read().split('\n') if ln]
        names = [n for n in names if kind != 'list_omits_inputs' or n != 'protocol-011-v1.2-inputs.json']
        open(lp, 'w').write(''.join('%s  %s\n' % (shaf(os.path.join(pdir, n)), n) for n in names))
        list_pin = shaf(lp)
        rec = json.load(open(rec_p))
        rec['sha256_list'] = list_pin
        open(rec_p, 'w').write(json.dumps(rec, indent=1, sort_keys=True) + '\n')
        pin = shaf(rec_p)
    elif kind == 'p011_edited':
        p = os.path.join(pdir, 'p011.py')
        open(p, 'a').write('\n# edited\n')
    return pin, list_pin


def unit_tests(pm):
    U = 'unit: '
    check(pm.parse_iso('2026-06-15T23:15:37Z') == 1781565337, U + 'parse_iso Z')
    check(pm.parse_iso('2026-06-15T23:15:37.999+00:00') == 1781565337, U + 'parse_iso +00:00 fraction')
    check(pm.parse_iso('2026-06-15T23:15:37+01:00') is None and pm.parse_iso('2026-06-15') is None and pm.parse_iso(5) is None, U + 'parse_iso rejects')
    check(pm.num('1.25') == 1.25 and pm.num(True) is None and pm.num('nan') is None and pm.num(float('inf')) is None and pm.num('1e3') == 1000.0, U + 'num')
    check(pm.median([3.0, 1.0, 2.0]) == 2.0 and pm.median([1.0, 4.0]) == 2.5 and pm.median([]) is None, U + 'median')
    f = pm.Fair([(1000, 1.1), (1000 + 48 * HOUR, 1.2), (1000 + 100 * HOUR, 1.3)])
    check(f.lo(1000) == 1.1 and f.lo(999) is None and f.lo(1000 + 48 * HOUR - 1) == 1.1 and f.lo(1000 + 48 * HOUR) == 1.2, U + 'Fair.lo')
    check(f.lo(1000 + 99 * HOUR) is None and f.hi(1000 + 52 * HOUR) == 1.3 and f.hi(1000 + 51 * HOUR) is None, U + 'Fair stale')
    check(f.hi(1000 + 48 * HOUR) == 1.2 and f.hi(1000 + 101 * HOUR) is None, U + 'Fair.hi')
    allT = {k: True for k in ('C1', 'C2', 'C3', 'C4', 'C5', 'C6')}
    check(pm.decide(allT, True) == 'SUPPORTED (provisional)', U + 'decide all true')
    check(pm.decide(allT, False) == 'INCOMPLETE (data gate)', U + 'decide gate')
    for k in allT:
        c = dict(allT, **{k: False})
        want = ('INCOMPLETE (fewer' if k == 'C1' else 'NOT SUPPORTED')
        check(pm.decide(c, True).startswith(want), U + 'decide %s false' % k)
    check(pm.decide(dict(allT, C1=False, C4=False), True) == 'NOT SUPPORTED', U + 'decide few without C4')
    check(pm.decide(dict(allT, C1=False, C2=False), True) == 'NOT SUPPORTED', U + 'decide few with C2 false')
    check(pm.decide(dict(allT, C1=False, C6=False), True) == 'NOT SUPPORTED', U + 'decide few with C6 false')
    r1, r2 = pm.mulberry32(7), pm.mulberry32(7)
    check([r1() for _ in range(5)] == [r2() for _ in range(5)], U + 'prng deterministic')
    check(abs(pm.mulberry32(1)() - 0.6270739405881613) < 1e-15, U + 'mulberry32 first value')
    check(abs(pm.annualize(1.0)) < 1e-15 and pm.annualize(0.0) == -1.0, U + 'annualize')
    check(close_rel(pm.annualize(1.01), 1.01 ** (365 / 136.0) - 1) and pm.WINDOW_DAYS == 136.0, U + 'annualize value')
    # criteria on crafted trades
    mk = lambda e, g: {'signal': e - HOUR, 'entry': e, 'm': 1.0, 'r': 1.0, 'g': g}
    tr = [mk(T0 + k * 9 * DAY, 0.004) for k in range(16)]
    C, st = pm.criteria(tr, [dict(x, g=0.0025) for x in tr], 'P', 1.03)
    check(all(C.values()) and st['n'] == 16, U + 'criteria all true P')
    C, st = pm.criteria(tr, [dict(x, g=0.0025) for x in tr], 'D', 1.10)
    check(not C['C4'] and C['C2'], U + 'criteria D benchmark beats strategy')
    for leg, bench in (('P', 1.03), ('D', 1.03)):  # C4 is true from 1.0% a year, not below
        for annual, want in ((0.0099, False), (0.0101, True)):
            g_ = ((1.0 + annual) ** (136 / 365.0) * (bench if leg == 'D' else 1.0)) ** (1.0 / len(tr)) - 1.0
            eq = [dict(x, g=g_) for x in tr]
            C, st = pm.criteria(eq, eq, leg, bench)
            check(C['C4'] is want and all(v for k, v in C.items() if k != 'C4'), U + 'criteria %s hurdle at %s' % (leg, annual))
    tr2 = [mk(T0 + k * 9 * DAY, 0.004 if k < 8 else -0.001) for k in range(16)]
    C, st = pm.criteria(tr2, tr2, 'P', 1.0)
    check(not C['C3'], U + 'criteria second half negative')
    tr3 = [mk(T0 + k * 9 * DAY, 0.05 if k < 3 else -0.0001) for k in range(16)]
    C, st = pm.criteria(tr3, tr3, 'P', 1.0)
    check(C['C6'] is False, U + 'criteria top-3 drop')
    C, st = pm.criteria([], [], 'P', 1.0)
    check(C == {'C1': False, 'C2': False, 'C3': False, 'C4': False, 'C5': True, 'C6': False}, U + 'criteria empty %s' % C)
    # simulate on a crafted series
    snaps = [(T0 - DAY + k * DAY, 1.25) for k in range(160)]
    fair = pm.Fair(snaps)
    M = {t: 1.25 for t in range(T0, T1, HOUR)}
    M[T0 + 10 * HOUR] = 1.25 * 0.99
    M[T0 + 11 * HOUR] = 1.25 * 0.995
    M[T0 + 12 * HOUR] = 1.25 * 0.99
    tr, missed = pm.simulate('D', M, fair, 0.0025, 0.001)
    check(len(tr) == 1 and tr[0]['signal'] == T0 + 10 * HOUR and tr[0]['entry'] == T0 + 11 * HOUR, U + 'simulate D entry next hour')
    check(close_rel(tr[0]['g'], 1.25 * 0.999 / (1.25 * 0.995 * 1.001) - 1), U + 'simulate D gain')
    M2 = dict(M)
    for k in range(11, 17):
        M2.pop(T0 + k * HOUR, None)
    tr, missed = pm.simulate('D', M2, fair, 0.0025, 0.001)
    check(len(tr) == 0 and missed == 1, U + 'simulate D missed when the 6 hours after the signal have no price')
    M2.pop(T0 + 17 * HOUR)
    M2[T0 + 16 * HOUR] = 1.25
    tr, missed = pm.simulate('D', M2, fair, 0.0025, 0.001)
    check(len(tr) == 1 and tr[0]['entry'] == T0 + 16 * HOUR, U + 'simulate D entry at the 6th hour')
    M3 = dict(M)
    M3[T0 + 82 * HOUR] = 1.25 * 0.99
    M3[T0 + 84 * HOUR] = 1.25 * 0.99
    tr, missed = pm.simulate('D', M3, fair, 0.0025, 0.001)
    check([x['signal'] for x in tr] == [T0 + 10 * HOUR, T0 + 84 * HOUR], U + 'simulate D lock 73 h %s' % [x['signal'] for x in tr])
    M4 = {t: 1.25 for t in range(T0, T1, HOUR)}
    for k in (10, 20, 33, 34, 35):
        M4[T0 + k * HOUR] = 1.25 * 1.004
    tr, missed = pm.simulate('P', M4, fair, 0.0025, 0.001)
    check([x['signal'] for x in tr] == [T0 + 10 * HOUR, T0 + 35 * HOUR], U + 'simulate P cooldown (entry 11 h + 24 h) %s' % [x['signal'] for x in tr])
    tr, missed = pm.simulate('P', M4, fair, 0.0025, 0.001, delay=False)
    check(tr and close_rel(tr[0]['g'], 1.004 * 0.999 - 1), U + 'simulate P no delay gain')
    M5 = {t: 1.25 for t in range(T0, T1 + 3 * HOUR, HOUR)}
    M5[T1 - HOUR] = 1.2
    tr, missed = pm.simulate('D', M5, fair, 0.0025, 0.001)
    check(not tr and missed == 1, U + 'simulate no entry after the window')
    # threshold edge: exactly at theta signals
    M6 = {t: 1.25 for t in range(T0, T1, HOUR)}
    M6[T0 + 10 * HOUR] = 1.25 * (1 - 0.0025)
    tr, _ = pm.simulate('D', M6, fair, 0.0025, 0.001)
    check(len(tr) == 1, U + 'simulate threshold inclusive')
    M7 = {t: 1.25 for t in range(T0, T1, HOUR)}
    M7[T0 + 10 * HOUR] = 1.25 * (1 + 0.0025)
    tr, _ = pm.simulate('P', M7, fair, 0.0025, 0.001)
    check(len(tr) == 1, U + 'simulate P threshold inclusive')
    M7[T0 + 10 * HOUR] = 1.25 * (1 + 0.0024)
    tr, _ = pm.simulate('P', M7, fair, 0.0025, 0.001)
    check(len(tr) == 0, U + 'simulate P below threshold')
    # parse_gt
    pr = []
    good = json.dumps({'data': {'attributes': {'ohlcv_list': [[T0, 1, 1, 1, 1.26, 5], [T0 + 1, 1, 1, 1, 1.26, 5]]}},
                       'meta': {'base': {'address': J}, 'quote': {'address': W}}}).encode()
    out = pm.parse_gt('pool', [('x', good)], pr)
    check(out == {T0: (1.26, 5.0)} and len(pr) == 1 and 'row 1 unreadable' in pr[0], U + 'parse_gt off-hour row')
    pr = []
    b2 = json.dumps({'data': {'attributes': {'ohlcv_list': [[T0, 1, 1, 1, 1.26, 0], [T0 - HOUR, 1, 1, 1, 9.0, 5],
                                                             [T0 + HOUR, '1', '1', '1', '1.27', '3']]}},
                     'meta': {'base': {'address': W}, 'quote': {'address': J}}}).encode()
    out = pm.parse_gt('pool', [('x', b2)], pr)
    check(not pr and out == {T0 + HOUR: (1.27, 3.0)}, U + 'parse_gt zero volume, outside window, strings %r %r' % (out, pr))
    pr = []
    pm.parse_gt('pool', [('x', b'{"data": {"attributes": {"ohlcv_list": [[1782864000, 1, 1, 1, NaN, 5]]}}}')], pr)
    check(pr and 'not JSON' in pr[0], U + 'parse_gt NaN')
    pr = []
    pm.parse_kobe([('k', json.dumps({'ratios': [{'data': 1.1, 'date': iso(T0)}, {'data': 1.2, 'date': iso(T0)}]}).encode())], pr)
    check(pr and 'conflicting' in pr[0], U + 'parse_kobe conflict')
    pr = []
    got = pm.parse_kobe([('k', json.dumps({'ratios': [{'data': 1.1, 'date': 'Jan 1'}, {'data': 9.9, 'date': iso(T0 - 30 * DAY)}]}).encode())], pr)
    check(len(pr) == 1 and got == [], U + 'parse_kobe unreadable date, outside window ignored')
    pr = []
    got = pm.parse_kobe([('k', json.dumps({'ratios': [{'data': '1.30', 'date': iso(T0)}]}).encode())], pr)
    check(got == [(T0, 1.3)] and not pr, U + 'parse_kobe numeric string')
    for v, ok in ((0.999, False), (1.0, True), (2.0, True), (2.001, False)):
        pr = []
        got = pm.parse_kobe([('k', json.dumps({'ratios': [{'data': v, 'date': iso(T0)}]}).encode())], pr)
        check((got == [(T0, v)] and not pr) if ok else (got == [] and len(pr) == 1 and 'outside' in pr[0]), U + 'parse_kobe range %s' % v)
    pr = []
    b3 = json.dumps({'data': {'attributes': {'ohlcv_list': [[T0, 1, 1, 1, 0.3, 5]]}}, 'meta': {'base': {'address': J}, 'quote': {'address': W}}}).encode()
    pm.parse_gt('pool', [('x', b3)], pr)
    check(pr and 'outside' in pr[0], U + 'parse_gt close below 0.5')
    pr = []
    b4 = json.dumps({'data': {'attributes': {'ohlcv_list': [[T0, 1, 1, 1, 1.27, 123.4]]}}, 'meta': {'base': {'address': J}, 'quote': {'address': W}}}).encode()
    b5 = json.dumps({'data': {'attributes': {'ohlcv_list': [[T0, 1, 1, 1, 1.27, 123.41]]}}, 'meta': {'base': {'address': J}, 'quote': {'address': W}}}).encode()
    out = pm.parse_gt('pool', [('x', b4), ('y', b5)], pr)
    check(not pr and out == {T0: (1.27, 123.4)}, U + 'parse_gt duplicate differing only in volume')
    pr = []
    b6 = ('{"data": {"attributes": {"ohlcv_list": [[%d, 1, 1, 1, %s, 5]]}}, "meta": {"base": {"address": "%s"}, "quote": {"address": "%s"}}}'
          % (T0, '9' * 400, J, W)).encode()
    out = pm.parse_gt('pool', [('x', b6)], pr)
    check(out == {} and pr and 'unreadable' in pr[0] and pm.num(10 ** 400) is None, U + 'huge integer is a problem, not a crash')
    tr = [mk(T_HALF - 2 * HOUR, 0.01), {'signal': T_HALF - HOUR, 'entry': T_HALF, 'm': 1.0, 'r': 1.0, 'g': -0.02}]
    C, st = pm.criteria(tr, tr, 'P', 1.0)
    check(st['n_halves'] == [1, 1] and not C['C3'], U + 'halves split by entry hour')
    # executable prices
    cd = [{T0: (1.0, 1.0), T0 + HOUR: (1.0, 1.0)}, {T0: (1.01, 1.0), T0 + HOUR: (1.02, 1.0)}, {T0: (0.99, 1.0)}]
    pd = pm.leg_prices(cd, [0, 1, 2], [0.0005, 0.0, 0.0001], 'D')
    pp = pm.leg_prices(cd, [0, 1, 2], [0.0005, 0.0, 0.0001], 'P')
    check(close_rel(pd[T0], 1.001) and close_rel(pd[T0 + HOUR], 1.02), U + 'leg_prices D median of 3 / max of 2 %r' % pd)
    check(close_rel(pp[T0], 0.999) and close_rel(pp[T0 + HOUR], 0.999), U + 'leg_prices P median of 3 / min of 2 %r' % pp)
    check(pm.leg_prices(cd, [1], [0.0005, 0.0, 0.0001], 'D') == {} and pm.leg_prices(cd, [1], [0.0] * 3, 'D', combine=min) == {} and
          pm.raw_median(cd, [1]) == {}, U + 'one pool alone gives no price')
    # plan
    pl = pm.make_plan(['A' * 32, 'B' * 32, 'C' * 32])
    ids = [q['id'] for q in pl['requests']]
    check(len(ids) == N_REQ and len(set(ids)) == N_REQ and ids[0] == 'kobe-00' and ids[I_CHAIN] == 'chain-stake-pool' and ids[-1] == 'gt-pool3-page3', U + 'plan ids')
    kb = [q['body']['range_filter'] for q in pl['requests'] if q['host'] == 'kobe']
    check(kb[0]['start'] == '2026-06-24T00:00:00Z' and kb[-1]['start'] == '2026-12-06T00:00:00Z' and kb[-1]['end'] == '2026-12-18T00:00:00Z' and
          all(kb[i]['end'] == kb[i + 1]['start'] for i in range(len(kb) - 1)), U + 'plan kobe windows contiguous')
    ends = sorted(int(urllib.parse.parse_qs(urllib.parse.urlsplit(q['url']).query)['before_timestamp'][0]) for q in pl['requests'] if q['host'] == 'gt')[::3]
    check(ends[0] == T0 + 1000 * HOUR - 1 and ends[-1] == T1 - 1, U + 'plan pages %s' % ends)
    check(pl['start_by'] == '2026-12-17T23:00:00Z' and pl['finish_by'] == '2026-12-18T00:00:00Z', U + 'plan deadline')
    # the stake-pool account
    pr = []
    check(close_rel(pm.parse_chain(chain_answer(1.2834567), pr), 1.2834567) and not pr, U + 'parse_chain')
    check(pm.b58(unb58(J)) == J and pm.b58(unb58(W)) == W and pm.b58(b'\0' * 32) == '1' * 32, U + 'b58')
    for what, kw in (('owner', {'owner': W}), ('mint', {'mint': W}), ('account type', {'kind': 2}), ('short', {'size': 273}), ('encoding', {'enc': 'base58'}),
                     ('no supply', {'supply': 0}), ('null', {'null': True}), ('rpc error', {'rpc_error': True}), ('range', {'rate': 2.01})):
        pr = []
        check(pm.parse_chain(chain_answer(**dict({'rate': 1.28}, **kw)), pr) is None and len(pr) == 1, U + 'parse_chain refuses: %s' % what)
    for b in (b'<html>', b'[]', b'{"result": {"value": {"owner": "x", "data": "abcd"}}}', b'{"result": {"value": {"owner": "x", "data": ["*", "base64"]}}}',
              b'{"result": {"value": {"owner": "x", "data": [5, "base64"]}}}'):
        pr = []
        check(pm.parse_chain(b, pr) is None and len(pr) == 1, U + 'parse_chain refuses %r' % b)
    # canonical rounding
    check(pm.round_floats({'a': [1.00000000001, 2.5e-12]}) == {'a': [1.0, 2.5e-12]}, U + 'round_floats')


def boundary_tests(pm, pools, fees):
    """Every gate B threshold just inside and just outside, on flat series with one thing off at a time."""
    plan = pm.make_plan(pools)
    n_h = (T1 - T0) // HOUR
    k0 = T0 - 7 * DAY + 23 * HOUR

    def gate(rise=10e-4, chain=3e-4, bias=lambda k, i: 0.0, present=lambda k, i: True, age=None, no_snap=(), shift=None, drop=None,
             close=None):
        snaps = [(t + (shift or {}).get(j, 0), 1.28 * (1.0 + rise) ** (j / 7.0)) for j, t in enumerate(range(k0, CAP_T, DAY))]
        if drop is not None:            # snapshot 50 is below snapshot 49 by the fraction drop; the series keeps rising after it
            gd = (1.0 + rise) ** (1 / 7.0)
            snaps = [(t, v * (1.0 - drop) / gd if j >= 50 else v) for j, (t, v) in enumerate(snaps)]
        bodies = {q['id']: b'{"ratios": []}' for q in plan['requests'] if q['host'] == 'kobe'}
        bodies['kobe-00'] = json.dumps({'ratios': [{'date': iso(t), 'data': v} for j, (t, v) in enumerate(snaps) if j not in no_snap]}).encode()
        bodies['chain-stake-pool'] = chain_answer(snaps[-1][1] * (1.0 + chain))
        for q in plan['requests']:
            if q['host'] == 'gt':
                k = int(q['id'][7]) - 1
                rows = [[T0 + i * HOUR, 1, 1, 1, snaps[(T0 + (i + 1) * HOUR - k0) // DAY][1] * (1.0 + bias(k, i)), 5.0]
                        for i in range(n_h) if present(k, i)] if q['id'].endswith('page0') else []
                if close is not None and q['id'] == 'gt-pool2-page0':
                    rows[500][4] = close
                bodies[q['id']] = json.dumps({'data': {'attributes': {'ohlcv_list': rows}}, 'meta': {'base': {'address': J}, 'quote': {'address': W}}}).encode()
        return pm.gate_b(bodies, pools, fees, plan, {'chain-stake-pool': CAP_T if age is None else snaps[-1][0] + age})[0]
    spread = lambda n: frozenset(int(j * n_h / float(n)) for j in range(n))
    np_, nc_ = int(0.2 * n_h), int(0.05 * n_h)          # most hours without a price, and without any trade, that still pass
    check((np_, nc_) == (652, 163) and 0.2 * n_h - np_ > 0.1 and 0.05 * n_h - nc_ > 0.1, 'edge: limits of the hour counts')
    lw_ = n_h - 168 * ((n_h - 1) // 168)                 # hours in the last block (3 days)
    m_ = (T1 + 3 * DAY - k0) // DAY                      # a snapshot after the window
    check(lw_ == 72 and k0 + m_ * DAY > T1 + DAY and k0 + (m_ + 1) * DAY < CAP_T - 2 * DAY, 'edge: last block and the late snapshot')
    g = gate()
    check(g['pass'] and g['stats']['used_pools'] == [1, 2, 3], 'edge: the flat base passes %s' % g['problems'][:2])
    quiet = lambda miss, ks: (lambda k, i: not (k in ks and i in miss))
    for what, inside, outside, needle in (
            ('chain above', {'chain': 6.9e-4}, {'chain': 7.1e-4}, 'the stake pool rate differs'),
            ('chain below', {'chain': -0.9e-4}, {'chain': -1.1e-4}, 'the stake pool rate differs'),
            ('age of the last snapshot', {'age': 48 * HOUR}, {'age': 48 * HOUR + 1}, 'kobe: no snapshot in the 48 h before'),
            ('gap between snapshots', {'no_snap': (60,)}, {'no_snap': (60, 61)}, 'fair value missing for'),
            # review of v1.1, F1: one snapshot missing (after the window), the next one and the one 7 days before it minutes late; the
            # snapshot 7 days on may be up to 49 h old
            ('age of the snapshot 7 days on', {'no_snap': (m_,), 'shift': {m_ + 1: 3000, m_ - 6: 2000}},
             {'no_snap': (m_,), 'shift': {m_ + 1: 3700, m_ - 6: 3601}}, 'kobe: the rise over'),
            ('kobe drop', {'drop': 0.9e-4}, {'drop': 1.1e-4}, 'kobe: ratio falls by more than 1 bp'),
            ('close below', {'close': 0.5}, {'close': 0.4999}, 'outside [0.5, 3.0]'),
            ('close above', {'close': 3.0}, {'close': 3.0001}, 'outside [0.5, 3.0]'),
            ('slow rise', {'rise': 2.1e-4}, {'rise': 1.9e-4}, 'kobe: the rise over'),
            ('fast rise', {'rise': 19.9e-4}, {'rise': 20.1e-4}, 'kobe: the rise over'),
            ('priced hours', {'present': quiet(spread(np_), (1, 2))}, {'present': quiet(spread(np_ + 1), (1, 2))}, 'at least 2 used pools traded in'),
            ('hours with a trade', {'present': quiet(spread(nc_), (0, 1, 2))}, {'present': quiet(spread(nc_ + 1), (0, 1, 2))}, 'a used pool traded in'),
            ('first week', {'present': quiet(frozenset(range(84)), (1, 2))}, {'present': quiet(frozenset(range(85)), (1, 2))}, 'the week from 2026-07-01'),
            ('last week', {'present': quiet(frozenset(range(n_h - lw_ // 2, n_h)), (1, 2))}, {'present': quiet(frozenset(range(n_h - lw_ // 2 - 1, n_h)), (1, 2))},
             'the week from 2026-11-11'),
            ('agreement', {'bias': lambda k, i: 19e-4 if k == 2 else 0.0}, {'bias': lambda k, i: 21e-4 if k == 2 else 0.0}, 'pool 3 disagrees'),
            ('orientation', {'bias': lambda k, i: -0.0199}, {'bias': lambda k, i: -0.0201}, 'orientation')):
        a, b = gate(**inside), gate(**outside)
        check(a['pass'], 'edge: %s inside passes %s' % (what, a['problems'][:2]))
        check(not b['pass'] and all(needle in x for x in b['problems']), 'edge: %s outside fails for that reason only %s' % (what, b['problems'][:2]))
    for n, want in ((n_h // 2, [1, 2, 3]), (n_h // 2 - 1, [1, 2])):
        g = gate(present=lambda k, i, n=n: k != 2 or i < n)
        check(g['pass'] and g['stats']['used_pools'] == want, 'edge: a pool with %d hours, used %s' % (n, g['stats']['used_pools']))
    # the shared-hours minimum: such a split also fails the coverage rules, so only its own message is checked
    for n, want in ((100, False), (99, True)):
        g = gate(present=lambda k, i, n=n: k != 2 and (i < n or i % 2 == k))
        check(not g['pass'] and any('only %d hours shared' % n in x for x in g['problems']) is want,
              'edge: %d shared hours %s' % (n, g['problems'][:3]))
    # an unused pool (49% of hours, 2% off) has no say in the agreement of the used ones
    off = spread(np_ - 10)
    on = frozenset([i for i in range(n_h) if i not in off][:int(0.49 * n_h)])
    g = gate(present=lambda k, i: k == 0 or (k == 1 and i not in off) or (k == 2 and i in on), bias=lambda k, i: 0.02 if k == 2 else 0.0)
    check(g['pass'] and g['stats']['used_pools'] == [1, 2], 'edge: an unused pool does not count in the agreement %s' % g['problems'][:2])


class _Env:
    """Temporarily set environment variables (restored on exit)."""

    def __init__(self, **kv):
        self.kv = kv

    def __enter__(self):
        self.old = {k: os.environ.get(k) for k in self.kv}
        for k, v in self.kv.items():
            os.environ[k] = v
        return self

    def __exit__(self, *e):
        for k, v in self.old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        return False


def capture_path_tests(src, work, pools):
    """The real _http, _preflight and run() caps, on loopback only."""
    import http.server
    import socket
    import threading
    root, pdir, _ = build_root(work, 'paths', src)
    cap = load(os.path.join(pdir, 'capture_011.py'), 'cap_paths')
    pm = load(os.path.join(pdir, 'p011.py'), 'p011_paths')
    hits, seen = {'target': 0}, []

    class H(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            seen.append((self.path, dict(self.headers)))
            if self.path == '/redirect':
                self.send_response(302)
                self.send_header('Location', 'http://127.0.0.1:%d/target' % self.server.server_port)
                self.end_headers()
            elif self.path == '/target':
                hits['target'] += 1
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b'{}')
            elif self.path == '/429':
                self.send_response(429)
                self.send_header('Retry-After', '45')
                self.end_headers()
            elif self.path == '/500':
                self.send_response(500)
                self.end_headers()
            elif self.path in ('/short', '/exact'):
                self.send_response(200)
                self.send_header('Content-Length', '5000' if self.path == '/short' else '3000')
                self.end_headers()
                self.wfile.write(b'x' * 3000)
            elif self.path == '/big':
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b'x' * 6000000)

        def do_POST(self):
            n = int(self.headers.get('Content-Length', 0))
            body = self.rfile.read(n)
            seen.append((self.path, dict(self.headers), body))
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b'{"ratios": []}')
    class Quiet(http.server.HTTPServer):
        def handle_error(self, request, client_address):
            pass                       # the client closes the oversize body early by design
    srv = Quiet(('127.0.0.1', 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = 'http://127.0.0.1:%d' % srv.server_port
    lim = pm.make_plan(pools)['limits']
    with _Env(no_proxy='127.0.0.1,localhost', NO_PROXY='127.0.0.1,localhost'):
        st, hd, data, err = cap._http('GET', base + '/redirect', None, 10, 5000000)
        check(st == 302 and 'location' in hd and hits['target'] == 0, 'paths: a redirect is recorded and not followed')
        st, hd, data, err = cap._http('GET', base + '/429', None, 10, 5000000)
        check(st == 429 and hd.get('retry-after') == '45' and cap.retry_wait(hd, lim) == 45, 'paths: 429 keeps Retry-After')
        check(cap.retry_wait({}, lim) == 20 and cap.retry_wait({'retry-after': '500'}, lim) == 90 and
              cap.retry_wait({'retry-after': '5'}, lim) == 20, 'paths: retry wait bounds')
        st, hd, data, err = cap._http('GET', base + '/500', None, 10, 5000000)
        check(st == 500 and err is None, 'paths: 500 recorded')
        st, hd, data, err = cap._http('GET', base + '/big', None, 10, 5000000)
        check(err == 'BODY_TOO_LARGE' and len(data) == 5000000, 'paths: oversize body cut')
        st, hd, data, err = cap._http('GET', base + '/short', None, 10, 5000000)
        check(st is None and err.startswith('INCOMPLETE_BODY: 3000 of 5000') and data == b'', 'paths: a body shorter than its Content-Length is a network error')
        st, hd, data, err = cap._http('GET', base + '/exact', None, 10, 5000000)
        check(st == 200 and err is None and len(data) == 3000, 'paths: a complete body with a Content-Length')
        bb = pm.body_bytes({'body': {'range_filter': {'start': 'a', 'end': 'b'}}})
        st, hd, data, err = cap._http('POST', base + '/kobe', bb, 10, 5000000)
        post = [x for x in seen if x[0] == '/kobe'][-1]
        hdrs = {k.lower(): v for k, v in post[1].items()}
        check(st == 200 and post[2] == bb and hdrs.get('content-type') == 'application/json' and hdrs.get('user-agent') == cap.UA
              and 'cookie' not in hdrs and '@' not in hdrs.get('user-agent', ''), 'paths: POST body, headers, no cookie or e-mail')
    srv.shutdown()

    def fake_proxy(reply):
        ls = socket.socket()
        ls.bind(('127.0.0.1', 0))
        ls.listen(1)

        def serve():
            c, _ = ls.accept()
            buf = b''
            while b'\r\n\r\n' not in buf:
                d = c.recv(4096)
                if not d:
                    break
                buf += d
            c.sendall(reply)
            c.close()
            ls.close()
        threading.Thread(target=serve, daemon=True).start()
        return ls.getsockname()[1]
    for reply, want in ((b'HTTP/1.1 403 Forbidden\r\n\r\n', 'proxy refused'), (b'HTTP/1.1 200 Connection established\r\n\r\nnot tls at all', None)):
        port = fake_proxy(reply)
        px = 'http://127.0.0.1:%d' % port
        with _Env(https_proxy=px, HTTPS_PROXY=px, no_proxy='nothing.invalid', NO_PROXY='nothing.invalid'):
            r = cap._preflight('api.geckoterminal.com', timeout=5)
        check(r is not None and (want is None or want in r), 'paths: preflight refuses (%r)' % r)
    # caps and the retry budget, through the real run() with a fake transport
    reqs = pm.make_plan(pools)
    ok200 = lambda u: chain_answer(1.28) if 'solana.com' in u else b'{}'

    def run_with(name, limits, http, precheck=None):
        plan = dict(reqs, limits=dict(reqs['limits'], **limits))
        d = os.path.join(work, 'paths', name)
        clock = {'t': 0.0}
        cap.HTTP = lambda m, u, b, t, mb: http(clock, m, u, b, mb)
        cap.SLEEP = lambda x: clock.__setitem__('t', clock['t'] + x)
        cap.CLOCK = lambda: clock['t']
        with contextlib.redirect_stdout(io.StringIO()):
            st = cap.run(d, plan, pm.body_bytes, precheck)
        recs = [json.loads(x) for x in open(os.path.join(d, 'receipts.ndjson')) if x.strip()]
        return st, recs

    def slow(clock, m, u, b, mb):
        clock['t'] += 60
        return 200, {}, ok200(u), None
    st, recs = run_with('time_cap', {'seconds': 100}, slow)
    check(st['reason'] == 'TIME_CAP' and len(recs) < N_REQ, 'paths: time cap stops the run (%s, %d)' % (st['reason'], len(recs)))
    st, recs = run_with('byte_cap', {'total_bytes': 1000}, lambda c, m, u, b, mb: (200, {}, b'"' + b'x' * 598 + b'"', None))
    check(st['reason'] == 'BYTE_CAP' and len(recs) == 2, 'paths: byte cap stops the run')
    st, recs = run_with('consecutive', {}, lambda c, m, u, b, mb: (404, {}, b'', None))
    check(st['reason'] == 'CONSECUTIVE_FAILURES' and len(recs) == 6 and all(len(r['attempts']) == 1 for r in recs), 'paths: 6 failures stop, 404 not retried')
    st, recs = run_with('budget', {'retries_total': 2}, lambda c, m, u, b, mb: (429, {}, b'', None))
    check(st['retries'] == 2 and [len(r['attempts']) for r in recs[:2]] == [3, 1], 'paths: retry budget %s' % [len(r['attempts']) for r in recs[:3]])
    n = {'k': 0}

    def first_429(c, m, u, b, mb):
        n['k'] += 1
        return (429, {}, b'', None) if n['k'] <= 10 else (200, {}, ok200(u), None)
    st, recs = run_with('per_request', {}, first_429)
    check([len(r['attempts']) for r in recs[:3]] == [4, 4, 3] and st['retries'] == 8, 'paths: at most 3 retries a request %s' % [len(r['attempts']) for r in recs[:3]])
    st, recs = run_with('too_large', {}, lambda c, m, u, b, mb: (500, {}, b'x' * 10, 'BODY_TOO_LARGE'))
    check(len(recs[0]['attempts']) == 1, 'paths: an oversize body is not retried, even with a 5xx status')
    st, recs = run_with('spacing', {}, lambda c, m, u, b, mb: (200, {}, ok200(u), None))
    ts = {}
    for r in recs:
        ts.setdefault(urllib.parse.urlsplit(r['url']).netloc, []).append(r)
    check(st['reason'] == 'COMPLETED' and len(recs) == N_REQ and st['precheck'] == 'NOT_RUN', 'paths: a clean run completes')
    for bad, tries, ok in ((2, 3, True), (99, 4, False)):
        k_ = {'n': 0}

        def rpc_flaky(c, m, u, b, mb):
            if 'solana.com' not in u:
                return 200, {}, b'{"error": "not an RPC answer"}', None
            k_['n'] += 1
            return 200, {}, chain_answer(1.28, rpc_error=k_['n'] <= bad), None
        st, recs = run_with('rpc_%d' % bad, {}, rpc_flaky)
        r_ = recs[I_CHAIN]
        check(len(r_['attempts']) == tries and (r_['error'] is None) is ok and st['ok'] == (N_REQ if ok else N_REQ - 1) and all(len(x['attempts']) == 1 for x in recs if x is not r_),
              'paths: an RPC error answer is retried, %d tries' % tries)
    # review of v1.1, N3: an HTTP 200 answer that cannot be used is retried
    for name, host, bad, want in (('html_once', 'geckoterminal', b'<html>busy</html>', 'NOT_JSON'), ('empty_once', 'jito', b'', 'NOT_JSON'),
                                  ('rpc_null_once', 'solana.com', chain_answer(1.28, null=True), 'RPC_ERROR'),
                                  ('rpc_no_result_once', 'solana.com', b'{"jsonrpc": "2.0", "id": 1}', 'RPC_ERROR')):
        k_ = {'n': 0}

        def once(c, m, u, b, mb, host=host, bad=bad):
            if host in u:
                k_['n'] += 1
                if k_['n'] == 1:
                    return 200, {}, bad, None
            return 200, {}, ok200(u), None
        st, recs = run_with(name, {}, once)
        bad_r = [r for r in recs if len(r['attempts']) > 1]
        check(st['ok'] == N_REQ and st['retries'] == 1 and len(bad_r) == 1 and host in bad_r[0]['url'] and len(bad_r[0]['attempts']) == 2 and
              bad_r[0]['attempts'][0]['error'] == want and bad_r[0]['error'] is None, 'paths: %s is retried' % name)
    st, recs = run_with('html_always', {}, lambda c, m, u, b, mb: (200, {}, b'<html>' if 'geckoterminal' in u else ok200(u), None))
    g_ = [r for r in recs if 'geckoterminal' in r['url']]
    check(st['reason'] == 'CONSECUTIVE_FAILURES' and len(g_) == 6 and all(len(r['attempts']) == 4 and r['error'] == 'NOT_JSON' for r in g_),
          'paths: an answer that is never JSON fails after 3 retries')
    # the pre-check: run before the first DEX request, on the answers so far that came with HTTP 200
    seen_pre = {}

    def pre_fail(got, when):
        seen_pre['got'], seen_pre['when'] = dict(got), dict(when)
        return ['a problem']
    k404 = {'n': 0}

    def first_kobe_404(c, m, u, b, mb):
        if 'jito' in u:
            k404['n'] += 1
            if k404['n'] == 1:
                return 404, {}, b'', None
        return 200, {}, ok200(u), None
    st, recs = run_with('precheck_fail', {}, first_kobe_404, precheck=pre_fail)
    stp = json.load(open(os.path.join(work, 'paths', 'precheck_fail', 'STOPPED.json')))
    check(st['reason'] == 'PRECHECK_FAILED' and st['precheck'] == 'FAILED' and len(recs) == I_CHAIN + 1 and
          not any('geckoterminal' in r['url'] for r in recs) and stp['precheck'] == 'FAILED' and stp['precheck_problems'] == ['a problem'],
          'paths: a failed pre-check stops the run before the first DEX request')
    check(sorted(seen_pre['got']) == sorted(r['id'] for r in recs[1:]) and seen_pre['got']['chain-stake-pool'] == chain_answer(1.28) and
          all(seen_pre['when'][r['id']] == r['finished_utc'] for r in recs[1:]), 'paths: the pre-check gets the answers with HTTP 200 and their times')
    st, recs = run_with('precheck_pass', {}, lambda c, m, u, b, mb: (200, {}, ok200(u), None), precheck=lambda got, when: [])
    check(st['reason'] == 'COMPLETED' and st['precheck'] == 'PASSED' and len(recs) == N_REQ, 'paths: a passed pre-check lets the run complete')
    cap.HTTP, cap.SLEEP, cap.CLOCK = cap._http, __import__('time').sleep, __import__('time').monotonic


def main(argv):
    a = argv[1:]
    opts = dict(zip(a[0::2], a[1::2]))
    src, work, outp = opts['--protocol-dir'], opts['--work'], opts['--out']
    only = set(opts['--only'].split(',')) if '--only' in opts else None
    FAIL_FAST[0] = opts.get('--fail-fast') == '1'
    os.makedirs(work, exist_ok=False)
    pm0 = load(os.path.join(src, 'p011.py'), 'p011_unit')
    unit_tests(pm0)
    boundary_tests(pm0, json.load(open(os.path.join(src, 'protocol-011-v1.2-inputs.json')))['pools'], [0.0001] * 3)
    cases = {}
    inputs = json.load(open(os.path.join(src, 'protocol-011-v1.2-inputs.json')))
    pools = inputs['pools']
    base_ctx = None
    for w in worlds(pools):
        if only and w.name not in only and not (w.name == 'base_d_supported' and any(t in only for t in TAMPER)):
            continue
        root, pdir, _ = build_root(work, w.name, src, fees=w.fees)
        code, pin, log, clock, out = capture(w, root, pdir)
        list_pin = shaf(os.path.join(pdir, 'protocol-011-v1.2.sha256'))
        tag = w.name
        check(pin is not None, '%s: a pin was printed' % tag)
        res, pm = analyze(root, pdir, os.path.join(work, w.name, 'out'), pin, list_pin, tag)
        cases[w.name] = summary(res)
        cases[w.name]['capture_exit'] = code
        ua_ok = all(b is None or b'@' not in b for _, _, b in log)
        check(ua_ok, '%s: no e-mail in request bodies' % tag)
        capd = os.path.join(root, 'sol-jitosol-dex-gap-20261201', 'capture-011-v1.2')
        gt_sent = any('geckoterminal' in u for _, u, _ in log)
        if w.name in PRECHECK_WORLDS:
            stp = json.load(open(os.path.join(capd, 'STOPPED.json')))
            check(code == 4 and not gt_sent and stp['reason'] == 'PRECHECK_FAILED' and stp['reads'] == I_CHAIN + 1 and stp['precheck_problems'] and
                  '"precheck": "FAILED"' in out, '%s: the pre-check stops the capture before any DEX request (exit %s)' % (tag, code))
        else:
            check(gt_sent and 0 <= out.find('"precheck": "PASSED"') < out.find('"request": "gt-'), '%s: the pre-check passes before the first DEX request' % tag)
        if w.name == 'retry_unusable_200':
            recs = [json.loads(x) for x in open(os.path.join(capd, 'receipts.ndjson')) if x.strip()]
            tries = [len(r['attempts']) for r in recs]
            check(tries[0] == tries[I_CHAIN] == tries[I_CHAIN + 1] == 2 and sum(tries) == N_REQ + 3 and
                  [r['attempts'][0]['error'] for r in (recs[0], recs[I_CHAIN], recs[I_CHAIN + 1])] == ['NOT_JSON', 'RPC_ERROR', 'NOT_JSON'],
                  'retry_unusable_200: each unusable answer is retried once %s' % tries)
        if w.name.startswith('gate_'):
            check(res['decision']['D'].startswith('INCOMPLETE (data gate: B') and res['decision']['P'].startswith('INCOMPLETE (data gate: B'),
                  '%s: expected gate B, got %s %s' % (tag, res['decision'], res['gates'].get('B', {}).get('problems', [])[:2]))
            check(res['gates']['A']['pass'], '%s: gate A passes (%s)' % (tag, res['gates']['A']['problems'][:2]))
        else:
            ok = check(res['gates']['A']['pass'] and res['gates']['B']['pass'],
                       '%s: gates pass (%s %s)' % (tag, res['gates']['A']['problems'][:2], res['gates'].get('B', {}).get('problems', [])[:2]))
            check(code == 0, '%s: capture exit 0 (got %s)' % (tag, code))
            if ok:
                compare(w, res, tag, w.fees or inputs['fees'])
                if w.name.startswith('print_side_only_'):
                    check(res['legs'][w.name[-1].upper()]['stats']['n'] == 0, '%s: no trade' % tag)
        if w.name == 'retry_429':
            check(clock['sleeps'] >= 7 * 20, 'retry_429: waited after each 429')
        if w.name in ('gate_500', 'gate_network', 'gate_non200_valid_body', 'gate_not_json'):
            check(code == 3, '%s: capture exit 3' % tag)
        if w.name == 'base_d_supported':
            base_ctx = (w, root, pdir, pin, list_pin, res)
            hosts = [urllib.parse.urlsplit(u).netloc for _, u, _ in log]
            check(set(hosts) == {'kobe.mainnet.jito.network', 'api.mainnet-beta.solana.com', 'api.geckoterminal.com'} and len(log) == N_REQ, 'base: 25 requests to 3 hosts')
            for host, gap in (('api.geckoterminal.com', 15.0), ('kobe.mainnet.jito.network', 2.0)):
                ts = [t for h, t in clock['times'] if h == host]
                check(len(ts) >= 2 and min(b - a for a, b in zip(ts, ts[1:])) >= gap - 1e-9, 'base: %s spacing >= %s s' % (host, gap))
            again = os.path.join(work, w.name, 'out2')
            res2, _ = analyze(root, pdir, again, pin, list_pin, tag + '2')
            check(res2['results_canonical_sha256'] == res['results_canonical_sha256'], 'base: two runs give the same canonical digest')
            r_ = dict(res)
            dg = r_.pop('results_canonical_sha256')
            check(dg == sha(json.dumps(r_, sort_keys=True, separators=(',', ':'), ensure_ascii=True, allow_nan=False).encode()),
                  'base: the canonical digest is the sha256 of the rounded results')
            o1 = sorted(os.listdir(os.path.join(work, w.name, 'out')))
            check(o1 == ['results.json', 'run-info.json', 'trades-D.csv', 'trades-P.csv'], 'base: output files %s' % o1)
            check(all(shaf(os.path.join(work, w.name, 'out', f)) == shaf(os.path.join(again, f)) for f in o1 if f != 'run-info.json'),
                  'base: two runs byte-identical except run-info.json')
            buf = io.StringIO()
            cap = load(os.path.join(pdir, 'capture_011.py'), 'cap_again')
            with contextlib.redirect_stdout(buf):
                code2 = cap.main(['capture_011.py', '--data-root', root])
            check(code2 == 2 and 'already exists' in buf.getvalue(), 'base: a second capture is refused')
    # refusals before any request
    w = worlds(pools)[1]
    root, pdir, _ = build_root(work, 'refuse_preflight', src)
    code, pin, log, clock, out = capture(w, root, pdir, preflight=lambda h: 'proxy refused: 403')
    check(code == 2 and not log and not os.path.exists(os.path.join(root, 'sol-jitosol-dex-gap-20261201', 'capture-011-v1.2')),
          'refuse: preflight failure sends nothing and creates nothing')
    # one second earlier it starts; the fixture's Kobe answers end on 2026-12-15, so the pre-check then stops it (exit 4)
    for wall0, want in ((CAPTURE_BY - HOUR, 2), (CAPTURE_BY - HOUR - 1, 4)):
        root, pdir, _ = build_root(work, 'refuse_late_%d' % want, src)
        code, pin, log, clock, out = capture(w, root, pdir, wall0=wall0)
        check(code == want and (not log and 'too late' in out if want == 2 else len(log) == I_CHAIN + 1 and 'too late' not in out),
              'refuse: start at %s gives %s' % (iso(wall0), code))
    root, pdir, _ = build_root(work, 'refuse_foreign_tool', src)
    other = os.path.join(work, 'refuse_foreign_tool', 'capture_011.py')
    open(other, 'w').write(open(os.path.join(pdir, 'capture_011.py')).read() + '\n')
    code, pin, log, clock, out = capture(w, root, pdir, tool=other)
    check(code == 2 and not log and 'not the frozen one' in out, 'refuse: another copy of the tool')
    root, pdir, _ = build_root(work, 'refuse_list', src)
    open(os.path.join(pdir, 'p011.py'), 'a').write('\n')
    code, pin, log, clock, out = capture(w, root, pdir)
    check(code == 2 and not log and 'does not match' in out, 'refuse: frozen list mismatch')
    root, pdir, _ = build_root(work, 'refuse_plan', src)
    p = os.path.join(pdir, 'capture-plan-011.json')
    pl = json.load(open(p))
    pl['requests'] = pl['requests'][:5]
    open(p, 'w').write(json.dumps(pl, indent=1, sort_keys=True) + '\n')
    with open(os.path.join(pdir, 'protocol-011-v1.2.sha256'), 'w') as f:
        for fn in FILES:
            f.write('%s  %s\n' % (shaf(os.path.join(pdir, fn)), fn))
    code, pin, log, clock, out = capture(w, root, pdir)
    check(code == 2 and not log and 'make_plan' in out, 'refuse: plan not built by make_plan')
    if not only:
        capture_path_tests(src, work, pools)
        # an interrupt during the capture: files and the record are written, the pin is printed, analysis gives gate B
        root, pdir, _ = build_root(work, 'sighup', src)
        code, pin, log, clock, out = capture(World(name='sighup', pools=pools, seed=50), root, pdir)
        check(code == 'interrupted' and pin is not None and len(log) == 8, 'sighup: stop recorded')
        w = World(name='sigterm', pools=pools, seed=50)
        root, pdir, _ = build_root(work, 'sigterm', src)
        code, pin, log, clock, out = capture(w, root, pdir)
        capd = os.path.join(root, 'sol-jitosol-dex-gap-20261201', 'capture-011-v1.2')
        stp = json.load(open(os.path.join(capd, 'STOPPED.json'))) if os.path.isfile(os.path.join(capd, 'STOPPED.json')) else {}
        check(code == 'interrupted' and stp.get('reason') == 'INTERRUPTED' and stp.get('reads') == 7 and pin is not None,
              'sigterm: stop recorded (%s %s %s)' % (code, stp, pin))
        if pin:
            res, _ = analyze(root, pdir, os.path.join(work, 'sigterm', 'out'), pin, shaf(os.path.join(pdir, 'protocol-011-v1.2.sha256')), 'sigterm')
            cases['sigterm'] = summary(res)
            check(res['gates']['A']['pass'] and res['decision']['D'].startswith('INCOMPLETE (data gate: B'), 'sigterm: analysis gives gate B')
        src_txt = open(os.path.join(src, 'capture_011.py')).read()
        check("except KeyboardInterrupt:" in src_txt.split("if __name__ == '__main__':")[1] and 'sys.exit(3)' in src_txt.split("if __name__ == '__main__':")[1],
              'capture exits 3 after a signal')
    # tamper worlds on copies of the base capture
    if base_ctx:
        bw, broot, bpdir, bpin, blist, bres = base_ctx
        for kind in TAMPER:
            if only and kind not in only and 'base_d_supported' not in only:
                continue
            troot = os.path.join(work, kind, 'data')
            shutil.copytree(broot, troot)
            tpdir = os.path.join(troot, 'sol-jitosol-dex-gap-20261201', 'protocol-011-v1.2')
            pin, list_pin = tamper(kind, troot, tpdir, bpin, blist)
            res, _ = analyze(troot, tpdir, os.path.join(work, kind, 'out'), pin, list_pin, kind)
            cases[kind] = summary(res)
            if kind == 'ds_store':
                check(res['decision'] == bres['decision'] and res['legs'] == bres['legs'], 'ds_store: Finder files change nothing')
            else:
                check(res['decision']['D'].startswith('INCOMPLETE (data gate: A') and res['decision']['P'].startswith('INCOMPLETE (data gate: A'),
                      '%s: expected gate A, got %s' % (kind, res['decision']))
    canon = json.dumps(pm0.round_floats(cases), sort_keys=True, separators=(',', ':'))
    result = {'checks': CHECKS[0], 'failed': FAILED, 'all_pass': not FAILED, 'worlds': sorted(cases),
              'cases_canonical_sha256': sha(canon.encode()), 'cases': cases,
              'p011_sha256': shaf(os.path.join(src, 'p011.py')), 'capture_sha256': shaf(os.path.join(src, 'capture_011.py')),
              'runtime': {'python': sys.version.split()[0], 'platform': sys.platform}}
    with open(outp, 'x') as f:
        f.write(json.dumps(result, indent=1, sort_keys=True) + '\n')
    print(json.dumps({'checks': CHECKS[0], 'failed': len(FAILED), 'all_pass': not FAILED,
                      'cases_canonical_sha256': result['cases_canonical_sha256']}))
    for x in FAILED[:30]:
        print('FAIL:', x)
    return 0 if not FAILED else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv))
