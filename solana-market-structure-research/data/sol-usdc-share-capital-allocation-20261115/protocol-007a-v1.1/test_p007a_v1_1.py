#!/usr/bin/env python3
"""Protocol 007a v1.1 synthetic, adversarial, causality, gate and replay checks (fixtures only; no network; no real data).

Builds complete synthetic native inputs in the frozen layout (provider chart bodies + receipts, SOL hourly CSV, six
BTC daily bodies + receipts + STOPPED.json), runs the frozen p007a_v1_1.py in fresh processes, and checks:
  - size/power grid (null, planted, momentum-only) on fixed seeds; fresh-process digest identity; frozen calendar;
  - decision-time causality under perturbation of later data;
  - v1.1 repairs: Coinbase pre-start extras / unordered bodies leave every output table unchanged; future-side,
    duplicate and malformed rows stop the run; absent buckets stay missing; missing terminal status or inconsistent
    receipt times stop the run; deleting future primary/delayed exit fixes cannot change the attempted schedule or free
    capital (the trades become UNRESOLVED and the claim stops); singular and insufficient-history benchmarks leave the
    incremental criteria unresolved; tri-state criteria logic;
  - independent cash/return, bootstrap and NumPy OLS replays.
Fixture generation uses only mulberry32 and + - * / so fixture bytes are identical on every platform.

usage: python -B -I test_p007a_v1_1.py --protocol-dir DIR --work NEW_DIR --out RESULT.json
"""
import copy
import datetime
import hashlib
import importlib.util
import json
import math
import os
import platform
import subprocess
import sys
import time

DAY, HOUR = 86400, 3600
UTC = datetime.timezone.utc
S = 'sol-usdc-share-capital-allocation-20261115'
CODE, INPUTS, MANIFEST = 'p007a_v1_1.py', 'protocol-007a-v1.1-inputs.json', 'btc-request-manifest-007a-v1.1.json'
SUP = 'PROVISIONALLY SUPPORTED (EXPLORATORY; not alpha)'


def k_of(y, m, d):
    return int(datetime.datetime(y, m, d, tzinfo=UTC).timestamp())


def mulberry32(seed):
    state = [seed & 0xFFFFFFFF]
    M = 0xFFFFFFFF

    def rnd():
        state[0] = (state[0] + 0x6D2B79F5) & M
        a = state[0]
        t = ((a ^ (a >> 15)) * (1 | a)) & M
        t = ((t + (((t ^ (t >> 7)) * (61 | t)) & M)) & M) ^ t
        return ((t ^ (t >> 14)) & M) / 4294967296.0
    return rnd


def sha(b):
    return hashlib.sha256(b).hexdigest()


def sha_file(p):
    return sha(open(p, 'rb').read())


D0, DEND, J0, G0 = k_of(2021, 12, 1), k_of(2026, 11, 15), k_of(2022, 5, 12), k_of(2021, 12, 1)
SH = 0.008165                      # hourly SOL noise (about 4% per day)


def simulate(seed, kappa=0.0, rho=0.0, lam=0.0, phi=0.5):
    rnd = mulberry32(seed)

    def nrm():
        return (rnd() + rnd() + rnd() + rnd() + rnd() + rnd() + rnd() + rnd() + rnd() + rnd() + rnd() + rnd()) - 6.0
    nd = (DEND - D0) // DAY + 1
    q, g, glob, P, B = 0.05, 0.0, 4.0e10, 100.0, 30000.0
    qh, Fh, sol_h, btc_d, prov_s, prov_a = [], [], {}, {}, {}, {}
    solret = 0.0
    for t in range(nd):
        d = D0 + t * DAY
        g = phi * g + lam * solret + 0.0012 * nrm()
        g = max(-0.15, min(0.15, g))
        q = max(0.005, min(0.6, q * (1.0 + g)))
        glob = glob * (1.0 + 0.0004 + 0.003 * nrm())
        qh.append(q)
        prov_a[d] = round(glob, 2)
        prov_s[d] = round(q * glob, 2)
        st = qh[t - 2] / qh[t - 9] - 1.0 if t >= 9 else 0.0
        mo = Fh[t - 1] / Fh[t - 8] - 1.0 if t >= 8 else 0.0
        mu = kappa * st + rho * mo
        p0 = P
        for h in range(24):
            P = P * (1.0 + mu / 24.0 + SH * nrm())
            sol_h[d + h * HOUR] = P
        Fh.append(P)
        solret = P / p0 - 1.0
        B = B * (1.0 + 0.5 * solret + 0.02 * nrm())
        btc_d[d] = B
    drop = set()
    while len(drop) < 12:
        drop.add(D0 + int(rnd() * (nd * 24 - 30)) * HOUR)
    return {'prov_s': prov_s, 'prov_a': prov_a, 'sol_h': sol_h, 'btc_d': btc_d, 'drop': drop}


def perturb(sim, X):
    sim = copy.deepcopy(sim)
    for k in sim['prov_s']:
        if k >= X - DAY:
            sim['prov_s'][k] = round(sim['prov_s'][k] * 1.3, 2)
    for t in sim['sol_h']:
        if t >= X:
            sim['sol_h'][t] = sim['sol_h'][t] * 0.7
    for d in sim['btc_d']:
        if d >= X:
            sim['btc_d'][d] = sim['btc_d'][d] * 1.2
    return sim


def iso(t):
    return datetime.datetime.fromtimestamp(t, UTC).isoformat()


def day(t):
    return datetime.datetime.fromtimestamp(t, UTC).strftime('%Y-%m-%d')


def receipts(bodies, ids_urls, send0, spacing, mono0):
    out, sm = [], mono0
    for n, (body, (rid, url)) in enumerate(zip(bodies, ids_urls)):
        s = send0 + spacing * n
        sm = mono0 + spacing * n
        out.append({'accepted_schema': True, 'body_file': 'raw/%02d.body' % n, 'bytes': len(body), 'eof': True, 'error': None,
                    'gap_start_s': None if n == 0 else spacing, 'headers': {}, 'id': rid, 'index': n, 'json_parse_success': True,
                    'method': 'GET', 'original_historical_receipt': False, 'raw_response_sha256': sha(body), 'recv_mono': sm + 0.2,
                    'recv_utc': iso(s + 0.2), 'response_url': url, 'saved_bytes': len(body), 'send_mono': sm, 'send_utc': iso(s),
                    'send_wall': s, 'status': 200, 'url': url})
    return out


def btc_rows(sim, rq, mods, n):
    """One Coinbase-style body (newest first by default); mods inject documented and undocumented boundary behaviour."""
    ws, we = rq['window_start_unix'], rq['window_end_unix']
    bd, fix = sim['btc_d'], mods.get('btc_equals_sol')

    def row(d, c=None):
        if fix is not None:                        # close exactly equal to the SOL feature-fix close (singular benchmark)
            c = fix[d]
            return [d, round(c * 0.99, 2), round(c * 1.01, 2), c, c, 1000.0]
        c = bd[d] if c is None else c
        o = bd.get(d - DAY, c)
        return [d, round(min(o, c) * 0.99, 2), round(max(o, c) * 1.01, 2), round(o, 2), round(c, 2), round(1000.0 + (d // DAY) % 331, 8)]
    days = [d for d in range(we, ws - 1, -DAY) if d not in mods.get('btc_absent', ()) and (fix is None or d in fix)]
    rows = [row(d) for d in days]
    if mods.get('btc_prestart'):
        extra = [ws - k * DAY for k in range(1, 6)]
        if n == 2:
            rows += [[d, 1.0, 2.0, 1.5, 1.5, 7.0] for d in extra]            # pre-start extras that DIFFER from window 1's rows
        else:
            rows += [row(d) for d in extra]                                  # equal to the previous window's rows (window 0: outside all)
    if mods.get('btc_unordered'):
        rows = sorted(rows) if n % 2 == 0 else [rows[(7 * j) % len(rows)] for j in range(len(rows))]   # ascending, or a fixed shuffle
    if mods.get('btc_future_row') and n == 3:
        rows.insert(0, row(we + DAY))
    if mods.get('btc_duplicate_bucket') and n == 1:
        rows.insert(5, list(rows[5]))
    if mods.get('btc_malformed') and n == 4:
        rows[10] = rows[10][:5]
    if mods.get('btc_offday_time') and n == 4:
        rows[11] = [rows[11][0] + 3600] + rows[11][1:]
    return rows


def write_case(work, name, sim, frozen_cfg, manifest_bytes, mods=None):
    mods = mods or {}
    root = os.path.join(work, name, 'data')
    cfg = copy.deepcopy(frozen_cfg)
    for ev in cfg['evidence']:
        p = os.path.join(root, ev['path'])
        os.makedirs(os.path.dirname(p), exist_ok=True)
        if not os.path.exists(p):
            open(p, 'wb').write(('{"fixture_stand_in_for": "%s"}\n' % ev['path']).encode())
        ev['sha256'] = sha_file(p)
    keys = sorted(k for k in sim['prov_s'] if J0 <= k <= DEND)
    vals = {k: sim['prov_s'][k] for k in keys}
    if mods.get('stale_provider'):
        for n, k in enumerate(keys):
            if n and n % 20 == 0:
                vals[k] = vals[keys[n - 1]]
    if mods.get('negative_supply'):
        vals[J0 + 500 * DAY] = -5.0
    if mods.get('share_gt_1'):
        vals[J0 + 600 * DAY] = round(sim['prov_a'][J0 + 600 * DAY] * 1.01, 2)
    srows = []
    for k in keys:
        v = vals[k]
        srows.append({'date': str(k), 'totalBridgedToUSD': {'peggedUSD': round(v * 0.01, 2)}, 'totalCirculating': {'peggedUSD': v},
                      'totalCirculatingUSD': {'peggedUSD': round(v * 1.0001, 2)}, 'totalMintedUSD': {'peggedUSD': round(v * 1.1, 2)},
                      'totalUnreleased': {'peggedUSD': 0}})
        if mods.get('duplicate_key') and k == J0 + 700 * DAY:
            srows.append(dict(srows[-1]))
    arows = [{'date': str(k), 'totalCirculating': {'peggedUSD': sim['prov_a'][k]}, 'totalCirculatingUSD': {'peggedUSD': sim['prov_a'][k]}}
             for k in sorted(sim['prov_a']) if G0 <= k <= DEND]
    prun = os.path.join(root, S, 'native-schema-probe-001', 'run-001')
    os.makedirs(os.path.join(prun, 'raw'))
    bodies = [json.dumps(rows, separators=(',', ':')).encode() for rows in (srows, arows)]
    for n, (s, body) in enumerate(zip(cfg['provider']['series'], bodies)):
        open(os.path.join(prun, 'raw', '%02d.body' % n), 'wb').write(body)
        s['sha256'], s['bytes'] = sha(body), len(body)
    recs = receipts(bodies, [(s['id'], s['url']) for s in cfg['provider']['series']], k_of(2026, 11, 16) + 823.269926, 1.103774, 304978.1)
    if mods.get('body_hash_mismatch'):
        open(os.path.join(prun, 'raw', '00.body'), 'ab').write(b' ')
    rtext = ''.join(json.dumps(r, sort_keys=True) + '\n' for r in recs).encode()
    open(os.path.join(prun, 'receipts.ndjson'), 'wb').write(rtext)
    cfg['provider']['receipts']['sha256'] = sha(rtext)
    lines = ['hour_start_unix,open,high,low,close,volume']
    prev = None
    drop = set(sim['drop']) | set(mods.get('drop_hours', ()))
    for t in sorted(sim['sol_h']):
        if t > DEND + HOUR:
            break
        c = sim['sol_h'][t]
        o = c if prev is None else prev
        prev = c
        if t in drop:
            continue
        lines.append('%d,%.4f,%.4f,%.4f,%.4f,%.6f' % (t, o, max(o, c) * 1.002, min(o, c) * 0.998, c, 1000.0 + (t // HOUR) % 977))
    sbytes = ('\n'.join(lines) + '\n').encode()
    spath = os.path.join(root, cfg['sol']['path'])
    os.makedirs(os.path.dirname(spath), exist_ok=True)
    open(spath, 'wb').write(sbytes)
    cfg['sol']['sha256'], cfg['sol']['rows'] = sha(sbytes), len(lines) - 1
    if mods.get('btc_equals_sol_flag'):
        fcl = {}
        for ln in lines[1:]:
            t, close = ln.split(',')[0], ln.split(',')[4]
            if (int(t) - 23 * HOUR) % DAY == 0:
                fcl[int(t) - 23 * HOUR] = float(close)
        mods = dict(mods, btc_equals_sol=fcl)
    mpath = os.path.join(root, cfg['btc']['manifest_path'])
    os.makedirs(os.path.dirname(mpath), exist_ok=True)
    open(mpath, 'wb').write(manifest_bytes)
    man = json.loads(manifest_bytes)
    if not mods.get('btc_missing'):
        brun = os.path.join(root, cfg['btc']['run_dir'])
        os.makedirs(os.path.join(brun, 'raw'))
        bbodies = [json.dumps(btc_rows(sim, rq, mods, n), separators=(',', ':')).encode() for n, rq in enumerate(man['requests'])]
        for n, body in enumerate(bbodies):
            open(os.path.join(brun, 'raw', '%02d.body' % n), 'wb').write(body)
        brecs = receipts(bbodies, [(rq['id'], rq['url']) for rq in man['requests']], k_of(2026, 11, 17) + 0.5, 1.2, 400000.0)
        if mods.get('btc_redirect'):
            brecs[2]['response_url'] = brecs[2]['url'].replace('start=', 'start=0')
        if mods.get('btc_short_gap'):
            brecs[3]['gap_start_s'] = 0.9
            brecs[3]['send_mono'] = brecs[2]['send_mono'] + 0.9
        if mods.get('btc_overlap'):
            brecs[4]['recv_mono'] = brecs[5]['send_mono'] + 0.5
        open(os.path.join(brun, 'receipts.ndjson'), 'wb').write(''.join(json.dumps(r, sort_keys=True) + '\n' for r in brecs).encode())
        if not mods.get('btc_no_stopped'):
            st = {'bytes': sum(len(b) for b in bbodies), 'elapsed_s': 6.4, 'no_retry': True, 'reads': 6,
                  'reason': 'FIRST_RESPONSE_FAILURE' if mods.get('btc_stopped_failure') else 'COMPLETED', 'utc': iso(k_of(2026, 11, 17) + 7.0)}
            open(os.path.join(brun, 'STOPPED.json'), 'w').write(json.dumps(st, indent=2, sort_keys=True) + '\n')
    cpath = os.path.join(work, name, 'inputs-fixture.json')
    open(cpath, 'w').write(json.dumps(cfg, indent=2) + '\n')
    return root, cpath


def run(code, root, cpath, out):
    p = subprocess.run([sys.executable, '-B', '-I', code, '--data-root', root, '--inputs', cpath, '--out', out], capture_output=True, text=True, timeout=900)
    if p.returncode != 0:
        raise RuntimeError('p007a_v1_1 failed: ' + p.stderr[-3000:])
    return json.load(open(os.path.join(out, 'results.json')))


def read_csv(path):
    lines = open(path).read().rstrip('\n').split('\n')
    head = lines[0].split(',')
    return [dict(zip(head, ln.split(','))) for ln in lines[1:]]


def fl(x):
    return None if x == '' else float(x)


def summary(res):
    s = res.get('stats', {})
    b = lambda v: None if v is None else v * 1e4
    return {'decision': res['decision'], 'criteria': res.get('criteria'),
            'gates_failed': [k for part in res['gates'].values() for k, v in part.items() if isinstance(v, dict) and v.get('pass') is False],
            'n_scheduled': s.get('n_scheduled'), 'n_entry_months': s.get('n_entry_months'), 'mean_r_bps': b(s.get('mean_r')),
            'mean_e_bps': b(s.get('mean_e')), 'ci_e_bps': None if 'ci_e' not in s else [s['ci_e']['lo95'] * 1e4, s['ci_e']['hi95'] * 1e4],
            'attrition': None if 'attrition' not in s else {k: v for k, v in s['attrition'].items() if not k.endswith('_list')},
            'results_canonical_sha256': res['results_canonical_sha256'], 'outputs_sha256': res['outputs_sha256']}


def no_outcomes(res, out):
    forbidden = ('stats', 'criteria', 'cash', 'training', 'benchmark')
    return all(k not in res for k in forbidden) and not any(os.path.exists(os.path.join(out, f)) for f in ('decisions.csv', 'trades.csv', 'equity_daily.csv'))


KRAKEN_TAKER_006 = [(0, 0.0080), (2500, 0.0060), (10000, 0.0038), (25000, 0.0035), (50000, 0.0030), (100000, 0.0025),
                    (250000, 0.0022), (500000, 0.0020), (1000000, 0.0018)]     # kraken.com/pro/fees as read for protocol 006


def cash_replay(out, res):
    """Independent replay of primary-trade prices, returns, overlap, exposure and cash/drawdown from the saved table."""
    tab = read_csv(os.path.join(out, 'aligned_daily_table.csv'))
    days = [r['day'] for r in tab]
    di = {d: n for n, d in enumerate(days)}
    efix = [fl(r['sol_E_close_0000']) for r in tab]
    ekey = [int(r['key']) for r in tab]
    trades = [t for t in read_csv(os.path.join(out, 'trades.csv')) if t['strategy'] == 'primary']
    bad, legs, prev_exit = [], [], None
    for t in trades:
        a = di[t['decision_day']]
        z = a + 7
        if t['status'] != 'resolved':
            bad.append(('unresolved trade in a run expected fully resolved', t['decision_day']))
            continue
        if efix[a] != fl(t['entry_price']) or efix[z] != fl(t['exit_price']) or efix[z] / efix[a] - 1.0 != fl(t['r7']):
            bad.append(('trade price/return mismatch', t['decision_day']))
        if prev_exit is not None and a < prev_exit:
            bad.append(('overlap', t['decision_day']))
        prev_exit = z
        legs.append((a, z))

    def kraken(hist, t):
        vol = math.fsum(nv for tt, nv in hist if t - 30 * DAY < tt < t)
        fee = KRAKEN_TAKER_006[0][1]
        for th, f in KRAKEN_TAKER_006:
            if vol >= th:
                fee = f
        return fee + 0.00021
    e0 = di[res['calendar']['eval_decisions'][0]]
    checks = {}
    for acct in (1000, 10000):
        for scen, cfn in (('S0', lambda h, t: 0.0), ('S1', lambda h, t: 0.0010), ('S3', lambda h, t: 0.0062), ('S2_kraken_dynamic', kraken)):
            E, hist = float(acct), []
            marks = [None] * len(days)
            for d in range(e0, len(days)):
                marks[d] = E
            for a, z in legs:
                t_in, t_out = ekey[a] + HOUR, ekey[z] + HOUR
                c_in = cfn(hist, t_in)
                hist.append((t_in, E))
                pos = E * (1.0 - c_in)
                for d in range(a, z):
                    marks[d] = None if efix[d] is None else pos * (efix[d] / efix[a])
                V = pos * (efix[z] / efix[a])
                c_out = cfn(hist, t_out)
                hist.append((t_out, V))
                E = V * (1.0 - c_out)
                for d in range(z, len(days)):
                    marks[d] = E
            peak, mdd = float(acct), 0.0
            for d in range(e0, len(days)):
                if marks[d] is not None:
                    peak = max(peak, marks[d])
                    mdd = min(mdd, marks[d] / peak - 1.0)
            got = res['cash']['primary'][scen]['usd_%d' % acct]
            ok = got['final'] == E and got['max_drawdown_daily_marks'] == mdd
            checks['%s.%d' % (scen, acct)] = ok
            if not ok:
                bad.append(('cash mismatch', scen, acct, got['final'], E, got['max_drawdown_daily_marks'], mdd))
    exp = len(legs) * 7 / (len(days) - 1 - e0)
    if res['cash']['primary']['S1']['usd_1000']['exposure_fraction'] != exp:
        bad.append(('exposure', exp))
    return {'pass': not bad and len(legs) > 0, 'trades_checked': len(legs), 'cash_series_equal': checks, 'mismatches': bad[:10]}


def boot_replay(out, res):
    tr = [t for t in read_csv(os.path.join(out, 'trades.csv')) if t['strategy'] == 'primary']
    months = res['bootstrap']['months']
    M = len(months)
    rnd = mulberry32(7007)
    draws = [int(rnd() * M) for _ in range(10000 * M)]
    pos = {m: n for n, m in enumerate(months)}
    sums, cnts = [[] for _ in range(M)], [0] * M
    for t in tr:
        sums[pos[t['month']]].append(float(t['e']))
        cnts[pos[t['month']]] += 1
    ms = [math.fsum(x) for x in sums]
    reps = []
    for r in range(10000):
        s, c = 0.0, 0
        for k in range(M):
            s += ms[draws[r * M + k]]
            c += cnts[draws[r * M + k]]
        if c:
            reps.append(s / c)
    reps.sort()
    lo, hi = reps[int(math.floor(0.025 * (len(reps) - 1) + 0.5))], reps[int(math.floor(0.975 * (len(reps) - 1) + 0.5))]
    got = res['stats']['ci_e']
    return {'pass': lo == got['lo95'] and hi == got['hi95'], 'lo': lo, 'hi': hi}


def ols_crosscheck(out):
    try:
        import numpy as np
    except ImportError:
        return {'skipped': 'numpy unavailable in this interpreter'}
    rows = read_csv(os.path.join(out, 'decisions.csv'))
    ev = [n for n, r in enumerate(rows) if r['phase'] == 'eval' and r['yhat_status'] == 'defined']
    worst, checked = 0.0, 0
    for n in ev[::max(1, len(ev) // 25)]:
        X, y = [], []
        for r in rows[:max(0, n - 7)]:
            if r['feature_valid'] == '1' and r['r7'] != '':
                X.append([1.0, float(r['sol_mom7']), float(r['btc_mom7'])])
                y.append(float(r['r7']))
        if len(X) != int(rows[n]['ols_rows']):
            return {'pass': False, 'row_count_mismatch_at': rows[n]['day']}
        beta = np.linalg.lstsq(np.array(X), np.array(y), rcond=None)[0]
        yh = float(beta[0] + beta[1] * float(rows[n]['sol_mom7']) + beta[2] * float(rows[n]['btc_mom7']))
        worst = max(worst, abs(yh - float(rows[n]['yhat'])) / max(1e-12, abs(yh)))
        checked += 1
    return {'pass': worst < 1e-8, 'checked_days': checked, 'max_rel_diff': worst, 'numpy': np.__version__}


def v1_style_schedule(rows):
    """The v1 selection (skip a signal unless primary AND delayed labels exist, then reallocate), recomputed from decisions.csv."""
    out, nxt = [], None
    for n, r in enumerate(rows):
        if r['phase'] != 'eval':
            continue
        if nxt is not None and n < nxt:
            continue
        if r['sig_primary'] == '1' and r['r7'] != '' and r['r7_delay'] != '':
            out.append(r['day'])
            nxt = n + 7
    return out


def load_module(path):
    spec = importlib.util.spec_from_file_location('p007a_v1_1_under_test', path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def unit_checks(mod):
    out = {}
    n = mod.NZ + 1
    # insufficient history: only 250 matured rows before the first evaluation decision
    D = {k: [None] * n for k in ('s', 'm', 'b', 'r', 'rd')}
    for k in ('pv', 'vf', 'vl', 'vd'):
        D[k] = [0] * n
    rnd = mulberry32(5)
    for j in range(mod.I_F0, mod.I_L + 1):
        D['vf'][j], D['m'][j], D['b'][j] = 1, rnd() - 0.5, rnd() - 0.5
        if j < mod.I_F0 + 250 or j > mod.I_E0 + 60:
            D['vl'][j], D['r'][j] = 1, rnd() - 0.5
    yhat, nrows, beta, why = mod.benchmark(D)
    first_def = min(yhat) if yhat else None
    out['insufficient_history'] = {'pass': why.get(mod.I_E0) == 'insufficient_history' and nrows[mod.I_E0] == 250 and first_def is not None
                                   and nrows[first_def] >= mod.MIN_OLS_ROWS and all(why.get(i) == 'insufficient_history' for i in range(mod.I_E0, first_def)),
                                   'rows_at_first_eval': nrows[mod.I_E0], 'first_defined_day_index': first_def}
    # singular: btc momentum identical to sol momentum
    D2 = copy.deepcopy(D)
    for j in range(mod.I_F0, mod.I_L + 1):
        D2['b'][j] = D2['m'][j]
        D2['vl'][j], D2['r'][j] = 1, rnd() - 0.5
    y2, n2, b2, w2 = mod.benchmark(D2)
    out['singular'] = {'pass': not y2 and all(w2[i] == 'singular' for i in range(mod.I_E0, mod.I_L + 1)), 'defined': len(y2)}
    # tri-state criteria
    S = {'n_scheduled': 40, 'n_entry_months': 20, 'mean_e': 0.05, 'ci_e': {'lo95': 0.01}, 'mean_net_S1': 0.04, 'ci_net_S1': {'lo95': 0.01},
         'mean_r': 0.05, 'drift': {'mean_r': 0.0}, 'baseline_solmom': {'n_scheduled': 3, 'mean_r': 0.01}, 'baseline_btcmom': {'n_scheduled': 0, 'mean_r': None},
         'n_half1': 20, 'n_half2': 20, 'mean_e_half1': 0.04, 'mean_e_half2': 0.06, 'mean_e_without_top3': 0.03, 'delay_mean_net_S1': 0.02}
    allok = {'primary': True, 'delay': True, 'benchmark': True, 'drift': True, 'baselines': True}
    c_all, d_all = mod.evaluate(S, allok)
    c_del, d_del = mod.evaluate(S, dict(allok, delay=False))
    c_ben, d_ben = mod.evaluate(S, dict(allok, benchmark=False))
    c_few, d_few = mod.evaluate(dict(S, n_scheduled=29), dict(allok, delay=False))
    c_neg, d_neg = mod.evaluate(dict(S, mean_e=-0.01), allok)
    c_mix, d_mix = mod.evaluate(dict(S, mean_net_S1=-0.01), dict(allok, delay=False))
    out['tri_state_criteria'] = {'pass': d_all == SUP and d_del == 'INCOMPLETE (unresolved: C6_delayed_entry_net_S1)' and c_del['C6_delayed_entry_net_S1'] is None
                                 and d_ben == 'INCOMPLETE (unresolved: C2_incremental_excess, C5_both_halves, C7_not_top3_driven)'
                                 and d_few == 'INCOMPLETE (minimum event count not met)' and d_neg == 'NOT SUPPORTED'
                                 and d_mix == 'NOT SUPPORTED' and c_mix['C6_delayed_entry_net_S1'] is None,
                                 'decisions': [d_all, d_del, d_ben, d_few, d_neg, d_mix]}
    return out


def main():
    t_start = time.time()
    a = sys.argv[1:]
    if len(a) != 6 or a[0] != '--protocol-dir' or a[2] != '--work' or a[4] != '--out':
        raise SystemExit(__doc__)
    pdir, work, outp = a[1], a[3], a[5]
    os.makedirs(work, exist_ok=False)
    code = os.path.join(pdir, CODE)
    frozen = json.load(open(os.path.join(pdir, INPUTS)))
    manifest = open(os.path.join(pdir, MANIFEST), 'rb').read()
    rep = {'what': 'protocol-007a v1.1 synthetic fixtures only (no network, no real data)',
           'runtime': {'python': sys.version.split()[0], 'implementation': platform.python_implementation(), 'platform': platform.platform(),
                       'machine': platform.machine(), 'executable_flags': '-B -I (fresh subprocess per run)'},
           'code_sha256': sha_file(code), 'inputs_config_sha256': sha_file(os.path.join(pdir, INPUTS)), 'manifest_sha256': sha(manifest),
           'cases': {}, 'checks': {}}
    grid = [('null', {}, (301, 302, 303, 304, 305)), ('weak_k0.3', {'kappa': 0.3}, (301, 302, 303, 304, 305)),
            ('planted_k1.0', {'kappa': 1.0}, (301, 302, 303, 304, 305)), ('strong_k2.0', {'kappa': 2.0}, (301, 302, 303, 304, 305)),
            ('momentum_only', {'rho': 0.04, 'lam': 0.03}, (311, 312, 313, 314, 315))]
    results, outs, sims = {}, {}, {}
    for label, kw, seeds in grid:
        for seed in seeds:
            name = '%s-s%d' % (label, seed)
            sims[name] = simulate(seed, **kw)
            root, cpath = write_case(work, name, sims[name], frozen, manifest)
            outs[name] = os.path.join(work, name, 'out')
            results[name] = run(code, root, cpath, outs[name])
            rep['cases'][name] = summary(results[name])
    rep['design'] = {'noise': 'SOL hourly multiplicative noise 0.8165% (about 4% per day), BTC daily = 0.5 x SOL daily + 2% noise',
                     'provider': 'share growth g = phi*g + lam*SOL(prior day) + 0.12% noise, phi = 0.5; global supply drifts +4 bp/day with 0.3% noise',
                     'planted': 'SOL drift on day d = kappa x (q[d-2]/q[d-9] - 1), i.e. decision-time provider information only',
                     'momentum_only': 'SOL drift = 0.04 x own trailing 7-day return (feature-fix closes); share responds 0.03 x prior-day SOL return; kappa = 0',
                     'scope_note': 'five fixed seeds per level illustrate engineering and rough power only; they do not calibrate a guaranteed detectable economic effect'}
    tally = {}
    for label, kw, seeds in grid:
        rs = [results['%s-s%d' % (label, sd)] for sd in seeds]
        tally[label] = {'supported': sum(r['decision'] == SUP for r in rs), 'incomplete': sum(r['decision'].startswith('INCOMPLETE') for r in rs),
                        'not_supported': sum(r['decision'] == 'NOT SUPPORTED' for r in rs), 'runs': len(rs),
                        'C2_false': sum(r['criteria']['C2_incremental_excess'] is False for r in rs),
                        'C2_resolved': sum(r['criteria']['C2_incremental_excess'] is not None for r in rs),
                        'runs_with_unresolved_leg_or_forecast': sum(1 for r in rs if any(r['stats']['attrition'][k] for k in ('primary_unresolved', 'delayed_unresolved', 'forecast_undefined'))
                                                                    or any(r['stats']['baseline_' + b]['unresolved'] for b in ('solmom', 'btcmom'))),
                        'fully_resolved_C1_runs': sum(1 for r in rs if r['criteria']['C1_minimum_events'] and all(v is not None for v in r['criteria'].values())),
                        'decisions': [r['decision'] for r in rs],
                        'mean_e_bps_by_seed': [None if r['stats'].get('mean_e') is None else round(r['stats']['mean_e'] * 1e4, 1) for r in rs]}
    rep['power_size_tally'] = tally
    strong_ok = [r['decision'] == SUP for sd in (301, 302, 303, 304, 305) for r in [results['strong_k2.0-s%d' % sd]]
                 if r['criteria']['C1_minimum_events'] and all(v is not None for v in r['criteria'].values())]
    rep['checks']['expected_outcomes'] = {'pass': tally['null']['supported'] == 0 and len(strong_ok) >= 2 and all(strong_ok)
                                          and tally['strong_k2.0']['not_supported'] == 0 and tally['momentum_only']['supported'] == 0
                                          and tally['momentum_only']['C2_false'] == tally['momentum_only']['C2_resolved'],
                                          'rule': ('null 0/5 supported; strong: every fully resolved run meeting C1 is supported (at least 2 such runs) and none NOT SUPPORTED; '
                                                   'momentum-only 0/5 supported and C2 false wherever resolved'),
                                          'note': ('Replaces the v1 expectation strong >= 3/5 supported: under v1.1 strong-s302 is INCOMPLETE because one scheduled SOL-momentum '
                                                   'baseline entry fix is missing (C4 unresolved), where v1 silently skipped that trade.')}
    P = 'strong_k2.0-s302'
    N0 = 'null-s302'
    want_cal = {'J0_table_first_day': '2022-05-12', 'Z_table_last_day': '2026-11-14', 'first_decision': '2022-05-21',
                'train_decisions': ['2022-05-21', '2023-05-20'], 'purge': ['2023-05-21', '2023-05-28'],
                'eval_decisions': ['2023-05-29', '2026-11-06'], 'eval_half2_first_decision': '2025-02-16'}
    rep['checks']['calendar_as_frozen'] = {'pass': all(results[P]['calendar'][k] == v for k, v in want_cal.items())}
    again = run(code, os.path.join(work, P, 'data'), os.path.join(work, P, 'inputs-fixture.json'), os.path.join(work, P, 'out-rerun'))
    rep['checks']['fresh_process_identical'] = {'pass': again['results_canonical_sha256'] == results[P]['results_canonical_sha256']
                                               and again['outputs_sha256'] == results[P]['outputs_sha256']}
    # decision-time causality: perturb every input observed at or after X
    X = k_of(2025, 3, 1)
    root_c, cpath_c = write_case(work, 'causality', perturb(sims[P], X), frozen, manifest)
    res_c = run(code, root_c, cpath_c, os.path.join(work, 'causality', 'out'))
    A = read_csv(os.path.join(outs[P], 'decisions.csv'))
    Bc = read_csv(os.path.join(work, 'causality', 'out', 'decisions.csv'))
    dcols = ['provider_valid', 's', 'sol_mom7', 'btc_mom7', 'feature_valid', 'sig_primary', 'sig_solmom', 'sig_btcmom',
             'sched_primary', 'sched_solmom', 'sched_btcmom', 'ols_rows', 'yhat_status', 'yhat']
    xday = day(X)
    early_diff = [r1['day'] for r1, r2 in zip(A, Bc) if r1['day'] <= xday and any(r1[c] != r2[c] for c in dcols)]
    late_diff = sum(1 for r1, r2 in zip(A, Bc) if r1['day'] > xday and any(r1[c] != r2[c] for c in dcols))
    thr = all(results[P]['training'][k] == res_c['training'][k] for k in ('tau_s', 'tau_sol_mom7', 'tau_btc_mom7'))
    rep['checks']['causality'] = {'pass': not early_diff and thr and late_diff > 0, 'perturbed_from': xday,
                                  'decision_rows_changed_on_or_before': len(early_diff), 'decision_rows_changed_after': late_diff,
                                  'training_thresholds_identical': thr}
    mat = all(int(r['ols_rows']) == sum(1 for q in A[:max(0, n - 7)] if q['feature_valid'] == '1' and q['r7'] != '') for n, r in enumerate(A) if r['phase'] == 'eval')
    rep['checks']['ols_rows_strictly_prior_matured'] = {'pass': mat}
    # repair 2: deleting future primary/delayed exit fixes cannot change the attempted schedule or free capital
    trades = [t for t in read_csv(os.path.join(outs[P], 'trades.csv')) if t['strategy'] == 'primary']
    dayidx = {r['day']: n for n, r in enumerate(A)}

    def signal_inside(td):
        n = dayidx[td]
        return any(A[m]['sig_primary'] == '1' for m in range(n + 1, min(n + 7, len(A))))
    tk = next((t for t in trades if signal_inside(t['decision_day'])), None)
    if tk is None:
        raise RuntimeError('fixture has no scheduled trade with a signal inside its holding window')
    kk = k_of(*map(int, tk['decision_day'].split('-')))
    tm = next((t for t in trades if t['decision_day'] > day(kk + 14 * DAY) and signal_inside(t['decision_day'])), None)
    if tm is None:
        raise RuntimeError('fixture has no second scheduled trade with a signal inside its holding window')
    km = k_of(*map(int, tm['decision_day'].split('-')))
    root_m, cpath_m = write_case(work, 'missing-future-exits', sims[P], frozen, manifest, {'drop_hours': (kk + 7 * DAY, km + 8 * DAY)})
    om = os.path.join(work, 'missing-future-exits', 'out')
    res_m = run(code, root_m, cpath_m, om)
    Am = read_csv(os.path.join(om, 'decisions.csv'))
    tm_rows = {t['decision_day']: t for t in read_csv(os.path.join(om, 'trades.csv')) if t['strategy'] == 'primary'}
    sched_same = [r['day'] for r in A if r['sched_primary'] == '1'] == [r['day'] for r in Am if r['sched_primary'] == '1']
    dt_cols = ['provider_valid', 's', 'sol_mom7', 'btc_mom7', 'feature_valid', 'sig_primary', 'sig_solmom', 'sig_btcmom', 'sched_primary', 'sched_solmom', 'sched_btcmom']
    dt_same = all(r1[c] == r2[c] for r1, r2 in zip(A, Am) for c in dt_cols)
    v1_base, v1_pert = v1_style_schedule(A), v1_style_schedule(Am)
    rep['checks']['missing_future_exits_cannot_change_schedule'] = {
        'pass': sched_same and dt_same and tm_rows[tk['decision_day']]['status'] == 'unresolved:missing_exit'
                and tm_rows[tm['decision_day']]['delay_status'] == 'unresolved:missing_exit' and res_m['decision'].startswith('INCOMPLETE (unresolved')
                and 'unresolved' in res_m['cash']['primary'] and 'unresolved' in res_m['cash']['primary_delay'] and v1_base != v1_pert,
        'deleted_fixes': [day(kk + 7 * DAY) + 'T00:00Z (primary exit of %s)' % tk['decision_day'], day(km + 8 * DAY) + 'T00:00Z (delayed exit of %s)' % tm['decision_day']],
        'schedule_identical': sched_same, 'decision_time_columns_identical': dt_same, 'decision': res_m['decision'],
        'attrition': {k: v for k, v in res_m['stats']['attrition'].items() if not k.endswith('_list')},
        'v1_style_rule_would_change_schedule': v1_base != v1_pert}
    # repair 3: singular benchmark end to end (BTC closes identical to the SOL feature-fix closes)
    root_s, cpath_s = write_case(work, 'singular-benchmark', sims[P], frozen, manifest, {'btc_equals_sol_flag': True})
    res_s = run(code, root_s, cpath_s, os.path.join(work, 'singular-benchmark', 'out'))
    und = res_s['benchmark']['eval_days_undefined_by_reason']
    cs = res_s['criteria']
    rep['checks']['singular_benchmark_unresolved'] = {'pass': res_s['decision'].startswith('INCOMPLETE (unresolved: ') and cs['C2_incremental_excess'] is None
                                                      and cs['C5_both_halves'] is None and cs['C7_not_top3_driven'] is None and cs['C1_minimum_events'] is True
                                                      and res_s['benchmark']['eval_days_with_yhat'] == 0 and und['singular'] > 0,
                                                      'decision': res_s['decision'], 'undefined_by_reason': und}
    # repair 1: Coinbase boundary contract
    base_outs = results[N0]['outputs_sha256']
    for name, mods in (('btc-prestart-extras', {'btc_prestart': True}), ('btc-unordered', {'btc_unordered': True})):
        root_b, cpath_b = write_case(work, name, sims[N0], frozen, manifest, mods)
        rb = run(code, root_b, cpath_b, os.path.join(work, name, 'out'))
        rpt = rb['gates']['B']['btc_boundary_report']
        same = rb['outputs_sha256'] == base_outs
        if name == 'btc-prestart-extras':
            ok = (same and [r['pre_start_extra_rows'] for r in rpt] == [5, 5, 5, 5, 5, 5] and rpt[0]['pre_start_extras_outside_every_window'] == 5
                  and [r['pre_start_extras_equal_to_included_row'] for r in rpt] == [0, 5, 0, 5, 5, 5]
                  and rpt[2]['pre_start_extras_differing_from_included_row'] == 5 and all(r['pre_start_extra_range'] for r in rpt[1:]))
            detail = [{k: r[k] for k in ('id', 'pre_start_extra_rows', 'pre_start_extra_range', 'pre_start_extras_equal_to_included_row',
                                         'pre_start_extras_differing_from_included_row', 'pre_start_extra_sha256')} for r in rpt]
        else:
            ok = same and [r['raw_order'] for r in rpt] != ['descending'] * 6
            detail = [r['raw_order'] for r in rpt]
        rep['checks'][name.replace('-', '_') + '_outputs_unchanged'] = {'pass': ok, 'all_output_files_identical_to_base': same, 'detail': detail}
    absent = (k_of(2023, 6, 10), k_of(2024, 1, 3), k_of(2025, 9, 1), k_of(2025, 9, 2), k_of(2026, 7, 4))
    root_a, cpath_a = write_case(work, 'btc-absent-buckets', sims[N0], frozen, manifest, {'btc_absent': set(absent)})
    oa = os.path.join(work, 'btc-absent-buckets', 'out')
    ra = run(code, root_a, cpath_a, oa)
    tab = {r['day']: r for r in read_csv(os.path.join(oa, 'aligned_daily_table.csv'))}
    dec = {r['day']: r for r in read_csv(os.path.join(oa, 'decisions.csv'))}
    miss_kept = all(tab[day(t)]['btc_close_day'] == '' for t in absent)
    vf_off = all(dec[day(t + DAY)]['btc_mom7'] == '' and dec[day(t + DAY)]['feature_valid'] == '0' for t in absent if day(t + DAY) in dec)
    rep['checks']['btc_absent_buckets_stay_missing'] = {'pass': miss_kept and vf_off and sum(r['absent_requested_buckets'] for r in ra['gates']['B']['btc_boundary_report']) == 5
                                                        and not ra['decision'].startswith(('DATA', 'MEASUREMENT')),
                                                        'absent_recorded': [r['absent_days'] for r in ra['gates']['B']['btc_boundary_report']], 'decision': ra['decision']}
    gate_cases = {'btc_missing': ('DATA GATE', {'btc_missing': True}), 'body_hash_mismatch': ('DATA GATE', {'body_hash_mismatch': True}),
                  'btc_redirect': ('DATA GATE', {'btc_redirect': True}), 'btc_no_stopped': ('DATA GATE', {'btc_no_stopped': True}),
                  'btc_stopped_failure': ('DATA GATE', {'btc_stopped_failure': True}), 'btc_short_gap': ('DATA GATE', {'btc_short_gap': True}),
                  'btc_overlapping_requests': ('DATA GATE', {'btc_overlap': True}),
                  'btc_future_side_row': ('MEASUREMENT GATE', {'btc_future_row': True}), 'btc_duplicate_bucket': ('MEASUREMENT GATE', {'btc_duplicate_bucket': True}),
                  'btc_malformed_row': ('MEASUREMENT GATE', {'btc_malformed': True}), 'btc_offday_time': ('MEASUREMENT GATE', {'btc_offday_time': True}),
                  'negative_supply': ('MEASUREMENT GATE', {'negative_supply': True}), 'share_gt_1': ('MEASUREMENT GATE', {'share_gt_1': True}),
                  'duplicate_key': ('MEASUREMENT GATE', {'duplicate_key': True}), 'stale_provider': ('MEASUREMENT GATE', {'stale_provider': True})}
    for name, (want, mods) in gate_cases.items():
        root_g, cpath_g = write_case(work, 'gate-' + name, sims[N0], frozen, manifest, mods)
        og = os.path.join(work, 'gate-' + name, 'out')
        rg = run(code, root_g, cpath_g, og)
        rep['checks']['gate_' + name] = {'pass': rg['decision'] == want and no_outcomes(rg, og), 'decision': rg['decision'],
                                         'failed': summary(rg)['gates_failed']}
    rep['checks'].update(unit_checks(load_module(code)))
    rep['checks']['cash_and_return_replay'] = cash_replay(outs[P], results[P])
    rep['checks']['bootstrap_replay'] = boot_replay(outs[P], results[P])
    rep['checks']['ols_numpy_crosscheck'] = ols_crosscheck(outs[P])
    rep['all_pass'] = all(v['pass'] for v in rep['checks'].values() if 'pass' in v)
    rep['runtime']['suite_wall_seconds'] = round(time.time() - t_start, 1)
    open(outp, 'x').write(json.dumps(rep, indent=1, sort_keys=True) + '\n')
    print(json.dumps({'all_pass': rep['all_pass'], 'tally': {k: (v['supported'], v['incomplete'], v['not_supported']) for k, v in tally.items()},
                      'checks': {k: v.get('pass', v) for k, v in rep['checks'].items()}, 'seconds': rep['runtime']['suite_wall_seconds']}, sort_keys=True, default=str))


if __name__ == '__main__':
    main()
