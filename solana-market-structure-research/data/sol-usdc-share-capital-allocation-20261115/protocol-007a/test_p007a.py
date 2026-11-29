#!/usr/bin/env python3
"""Protocol 007a synthetic, causality, gate and cash-replay checks (fixtures only; no network; no real data).

Builds complete synthetic native inputs in the exact frozen layout (provider chart bodies + receipts, SOL hourly CSV,
six BTC daily bodies + receipts), runs the frozen p007a.py in fresh processes, and checks:
  null / weak / planted / momentum-only outcomes; decision-time causality under perturbation of later data;
  DATA GATE and MEASUREMENT GATE stops before outcomes; independent cash, return, bootstrap and OLS replays;
  fresh-process digest identity.
Fixture generation uses only mulberry32 and + - * / so fixture bytes are identical on every platform.

usage: python -B -I test_p007a.py --protocol-dir DIR --work NEW_DIR --out RESULT.json
"""
import copy
import datetime
import hashlib
import json
import math
import os
import subprocess
import sys

DAY, HOUR = 86400, 3600
UTC = datetime.timezone.utc
S = 'sol-usdc-share-capital-allocation-20261115'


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


def receipt(index, rid, url, body, send):
    return {'accepted_schema': True, 'body_file': 'raw/%02d.body' % index, 'bytes': len(body), 'eof': True, 'error': None,
            'gap_start_s': None if index == 0 else 1.2, 'headers': {}, 'id': rid, 'index': index, 'json_parse_success': True,
            'method': 'GET', 'original_historical_receipt': False, 'raw_response_sha256': sha(body), 'recv_utc': iso(send + 0.2),
            'response_url': url, 'saved_bytes': len(body), 'send_utc': iso(send), 'status': 200, 'url': url}


def write_case(work, name, sim, frozen_cfg, manifest_bytes, mods=()):
    root = os.path.join(work, name, 'data')
    cfg = copy.deepcopy(frozen_cfg)
    # evidence stand-ins (fixture bytes; pins replaced in the fixture config only)
    for ev in cfg['evidence']:
        p = os.path.join(root, ev['path'])
        os.makedirs(os.path.dirname(p), exist_ok=True)
        b = ('{"fixture_stand_in_for": "%s"}\n' % ev['path']).encode()
        if not os.path.exists(p):
            open(p, 'wb').write(b)
        ev['sha256'] = sha_file(p)
    # provider bodies
    srows = []
    keys = sorted(k for k in sim['prov_s'] if J0 <= k <= DEND)
    vals = {k: sim['prov_s'][k] for k in keys}
    if 'stale_provider' in mods:
        for n, k in enumerate(keys):
            if n and n % 20 == 0:
                vals[k] = vals[keys[n - 1]]
    if 'negative_supply' in mods:
        vals[J0 + 500 * DAY] = -5.0
    if 'share_gt_1' in mods:
        vals[J0 + 600 * DAY] = round(sim['prov_a'][J0 + 600 * DAY] * 1.01, 2)
    for k in keys:
        v = vals[k]
        srows.append({'date': str(k), 'totalBridgedToUSD': {'peggedUSD': round(v * 0.01, 2)}, 'totalCirculating': {'peggedUSD': v},
                      'totalCirculatingUSD': {'peggedUSD': round(v * 1.0001, 2)}, 'totalMintedUSD': {'peggedUSD': round(v * 1.1, 2)},
                      'totalUnreleased': {'peggedUSD': 0}})
        if 'duplicate_key' in mods and k == J0 + 700 * DAY:
            srows.append(dict(srows[-1]))
    arows = [{'date': str(k), 'totalCirculating': {'peggedUSD': sim['prov_a'][k]}, 'totalCirculatingUSD': {'peggedUSD': sim['prov_a'][k]}}
             for k in sorted(sim['prov_a']) if G0 <= k <= DEND]
    prun = os.path.join(root, S, 'native-schema-probe-001', 'run-001')
    os.makedirs(os.path.join(prun, 'raw'))
    recs = []
    send0 = k_of(2026, 11, 16) + 13 * 60 + 43.269926
    for n, (s, rows) in enumerate(zip(cfg['provider']['series'], (srows, arows))):
        body = json.dumps(rows, separators=(',', ':')).encode()
        open(os.path.join(prun, 'raw', '%02d.body' % n), 'wb').write(body)
        recs.append(receipt(n, s['id'], s['url'], body, send0 + 1.103774 * n))
        s['sha256'], s['bytes'] = sha(body), len(body)
    if 'body_hash_mismatch' in mods:
        open(os.path.join(prun, 'raw', '00.body'), 'ab').write(b' ')
    rtext = ''.join(json.dumps(r, sort_keys=True) + '\n' for r in recs).encode()
    open(os.path.join(prun, 'receipts.ndjson'), 'wb').write(rtext)
    cfg['provider']['receipts']['sha256'] = sha(rtext)
    # SOL hourly CSV
    lines = ['hour_start_unix,open,high,low,close,volume']
    prev = None
    for t in sorted(sim['sol_h']):
        if t > DEND + HOUR:
            break
        c = sim['sol_h'][t]
        o = c if prev is None else prev
        prev = c
        if t in sim['drop']:
            continue
        lines.append('%d,%.4f,%.4f,%.4f,%.4f,%.6f' % (t, o, max(o, c) * 1.002, min(o, c) * 0.998, c, 1000.0 + (t // HOUR) % 977))
    sbytes = ('\n'.join(lines) + '\n').encode()
    spath = os.path.join(root, cfg['sol']['path'])
    os.makedirs(os.path.dirname(spath), exist_ok=True)
    open(spath, 'wb').write(sbytes)
    cfg['sol']['sha256'], cfg['sol']['rows'] = sha(sbytes), len(lines) - 1
    # BTC manifest + retrieval run
    mpath = os.path.join(root, cfg['btc']['manifest_path'])
    os.makedirs(os.path.dirname(mpath), exist_ok=True)
    open(mpath, 'wb').write(manifest_bytes)
    man = json.loads(manifest_bytes)
    if 'btc_missing' not in mods:
        brun = os.path.join(root, cfg['btc']['run_dir'])
        os.makedirs(os.path.join(brun, 'raw'))
        brecs, bsend = [], k_of(2026, 11, 17) + 0.5
        for n, rq in enumerate(man['requests']):
            rows = []
            for d in range(rq['window_end_unix'], rq['window_start_unix'] - 1, -DAY):
                c = sim['btc_d'][d]
                o = sim['btc_d'].get(d - DAY, c)
                rows.append([d, round(min(o, c) * 0.99, 2), round(max(o, c) * 1.01, 2), round(o, 2), round(c, 2), round(1000.0 + (d // DAY) % 331, 8)])
            body = json.dumps(rows, separators=(',', ':')).encode()
            open(os.path.join(brun, 'raw', '%02d.body' % n), 'wb').write(body)
            r = receipt(n, rq['id'], rq['url'], body, bsend + 1.2 * n)
            if 'btc_redirect' in mods and n == 2:
                r['response_url'] = rq['url'].replace('start=', 'start=0')
            brecs.append(r)
        open(os.path.join(brun, 'receipts.ndjson'), 'wb').write(''.join(json.dumps(r, sort_keys=True) + '\n' for r in brecs).encode())
        open(os.path.join(brun, 'STOPPED.json'), 'w').write(json.dumps({'bytes': 0, 'elapsed_s': 7.0, 'no_retry': True, 'reads': 6, 'reason': 'COMPLETED'}) + '\n')
    cpath = os.path.join(work, name, 'inputs-fixture.json')
    open(cpath, 'w').write(json.dumps(cfg, indent=2) + '\n')
    return root, cpath


def run(code, root, cpath, out):
    p = subprocess.run([sys.executable, '-B', '-I', code, '--data-root', root, '--inputs', cpath, '--out', out], capture_output=True, text=True, timeout=900)
    if p.returncode != 0:
        raise RuntimeError('p007a failed: ' + p.stderr[-2000:])
    return json.load(open(os.path.join(out, 'results.json')))


def read_csv(path):
    lines = open(path).read().rstrip('\n').split('\n')
    head = lines[0].split(',')
    return [dict(zip(head, ln.split(','))) for ln in lines[1:]]


def fl(x):
    return None if x == '' else float(x)


def summary(res):
    s = res.get('stats', {})
    return {'decision': res['decision'], 'criteria': res.get('criteria'),
            'gates_failed': [k for part in res['gates'].values() for k, v in part.items() if isinstance(v, dict) and v.get('pass') is False],
            'n_trades': s.get('n_trades'), 'n_entry_months': s.get('n_entry_months'), 'mean_r_bps': None if s.get('mean_r') is None else s['mean_r'] * 1e4,
            'mean_e_bps': None if s.get('mean_e') is None else s['mean_e'] * 1e4,
            'ci_e_bps': None if 'ci_e' not in s else [s['ci_e']['lo95'] * 1e4, s['ci_e']['hi95'] * 1e4],
            'buyhold_mean_r_bps': None if s.get('buyhold_mean_r_eligible_days') is None else s['buyhold_mean_r_eligible_days'] * 1e4,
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
        if t['e'] != '':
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
    ev = [n for n, r in enumerate(rows) if r['phase'] == 'eval' and r['yhat'] != '']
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


def main():
    a = sys.argv[1:]
    if len(a) != 6 or a[0] != '--protocol-dir' or a[2] != '--work' or a[4] != '--out':
        raise SystemExit(__doc__)
    pdir, work, outp = a[1], a[3], a[5]
    os.makedirs(work, exist_ok=False)
    code = os.path.join(pdir, 'p007a.py')
    frozen = json.load(open(os.path.join(pdir, 'protocol-007a-inputs.json')))
    manifest = open(os.path.join(pdir, 'btc-request-manifest-007a.json'), 'rb').read()
    rep = {'what': 'protocol-007a synthetic fixtures only (no network, no real data)', 'python': sys.version.split()[0],
           'code_sha256': sha_file(code), 'inputs_config_sha256': sha_file(os.path.join(pdir, 'protocol-007a-inputs.json')),
           'manifest_sha256': sha(manifest), 'cases': {}, 'checks': {}}
    # power/size grid: fixed seeds; the same seed gives the same provider share path at every effect size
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
                     'seed_note': 'seeds 301-305 and 311-315 fixed before these checks were run in this form; single-case checks use strong_k2.0-s302 / null-s302'}
    sup = 'PROVISIONALLY SUPPORTED (EXPLORATORY; not alpha)'
    tally = {}
    for label, kw, seeds in grid:
        rs = [results['%s-s%d' % (label, sd)] for sd in seeds]
        tally[label] = {'supported': sum(r['decision'] == sup for r in rs), 'incomplete': sum(r['decision'].startswith('INCOMPLETE') for r in rs),
                        'not_supported': sum(r['decision'] == 'NOT SUPPORTED' for r in rs), 'runs': len(rs),
                        'C2_false': sum(r['criteria']['C2_incremental_excess'] is False for r in rs),
                        'mean_e_bps_by_seed': [None if r['stats']['mean_e'] is None else round(r['stats']['mean_e'] * 1e4, 1) for r in rs]}
    rep['power_size_tally'] = tally
    rep['checks']['expected_outcomes'] = {'pass': tally['null']['supported'] <= 1 and tally['strong_k2.0']['supported'] >= 3
                                          and tally['momentum_only']['supported'] == 0 and tally['momentum_only']['C2_false'] >= 4,
                                          'rule': 'null <= 1/5 supported; strong >= 3/5 supported; momentum-only 0/5 supported with C2 false in >= 4/5'}
    P = 'strong_k2.0-s302'
    want_cal = {'J0_table_first_day': '2022-05-12', 'Z_table_last_day': '2026-11-14', 'first_decision': '2022-05-21',
                'train_decisions': ['2022-05-21', '2023-05-20'], 'purge': ['2023-05-21', '2023-05-28'],
                'eval_decisions': ['2023-05-29', '2026-11-06'], 'eval_half2_first_decision': '2025-02-16'}
    rep['checks']['calendar_as_frozen'] = {'pass': all(results[P]['calendar'][k] == v for k, v in want_cal.items())}
    # fresh-process rerun
    again = run(code, os.path.join(work, P, 'data'), os.path.join(work, P, 'inputs-fixture.json'), os.path.join(work, P, 'out-rerun'))
    rep['checks']['fresh_process_identical'] = {'pass': again['results_canonical_sha256'] == results[P]['results_canonical_sha256']
                                               and again['outputs_sha256'] == results[P]['outputs_sha256']}
    # causality: perturb every input observed at or after X (provider keys >= X-1d, SOL hours >= X, BTC days >= X)
    X = k_of(2025, 3, 1)
    root_c, cpath_c = write_case(work, 'causality', perturb(sims[P], X), frozen, manifest)
    res_c = run(code, root_c, cpath_c, os.path.join(work, 'causality', 'out'))
    A = read_csv(os.path.join(outs[P], 'decisions.csv'))
    Bc = read_csv(os.path.join(work, 'causality', 'out', 'decisions.csv'))
    dcols = ['provider_valid', 's', 'sol_mom7', 'btc_mom7', 'feature_valid', 'sig_primary', 'sig_solmom', 'sig_btcmom', 'ols_rows', 'yhat']
    xday = datetime.datetime.fromtimestamp(X, UTC).strftime('%Y-%m-%d')
    early_diff = [r1['day'] for r1, r2 in zip(A, Bc) if r1['day'] <= xday and any(r1[c] != r2[c] for c in dcols)]
    late_diff = sum(1 for r1, r2 in zip(A, Bc) if r1['day'] > xday and any(r1[c] != r2[c] for c in dcols))
    tA = [t['decision_day'] for t in read_csv(os.path.join(outs[P], 'trades.csv')) if t['strategy'] == 'primary' and t['decision_day'] <= xday]
    tB = [t['decision_day'] for t in read_csv(os.path.join(work, 'causality', 'out', 'trades.csv')) if t['strategy'] == 'primary' and t['decision_day'] <= xday]
    thr = all(results[P]['training'][k] == res_c['training'][k] for k in ('tau_s', 'tau_sol_mom7', 'tau_btc_mom7'))
    rep['checks']['causality'] = {'pass': not early_diff and tA == tB and thr and late_diff > 0, 'perturbed_from': xday,
                                  'decision_rows_changed_on_or_before': len(early_diff), 'decision_rows_changed_after': late_diff,
                                  'trade_days_on_or_before_identical': tA == tB, 'training_thresholds_identical': thr}
    mat = all(int(r['ols_rows']) == sum(1 for q in A[:max(0, n - 7)] if q['feature_valid'] == '1' and q['r7'] != '') for n, r in enumerate(A) if r['phase'] == 'eval')
    rep['checks']['ols_rows_strictly_prior_matured'] = {'pass': mat}
    # gates
    gate_cases = {'btc_missing': ('DATA GATE', ('btc_missing',)), 'body_hash_mismatch': ('DATA GATE', ('body_hash_mismatch',)),
                  'btc_redirect': ('DATA GATE', ('btc_redirect',)), 'negative_supply': ('MEASUREMENT GATE', ('negative_supply',)),
                  'share_gt_1': ('MEASUREMENT GATE', ('share_gt_1',)), 'duplicate_key': ('MEASUREMENT GATE', ('duplicate_key',)),
                  'stale_provider': ('MEASUREMENT GATE', ('stale_provider',))}
    for name, (want, mods) in gate_cases.items():
        root_g, cpath_g = write_case(work, 'gate-' + name, sims['null-s302'], frozen, manifest, mods)
        og = os.path.join(work, 'gate-' + name, 'out')
        rg = run(code, root_g, cpath_g, og)
        rep['checks']['gate_' + name] = {'pass': rg['decision'] == want and no_outcomes(rg, og), 'decision': rg['decision'],
                                         'failed': summary(rg)['gates_failed']}
    # replays on the strong run
    rep['checks']['cash_and_return_replay'] = cash_replay(outs[P], results[P])
    rep['checks']['bootstrap_replay'] = boot_replay(outs[P], results[P])
    rep['checks']['ols_numpy_crosscheck'] = ols_crosscheck(outs[P])
    rep['all_pass'] = all(v['pass'] for v in rep['checks'].values() if 'pass' in v)
    open(outp, 'x').write(json.dumps(rep, indent=1, sort_keys=True) + '\n')
    print(json.dumps({'all_pass': rep['all_pass'], 'tally': {k: (v['supported'], v['incomplete'], v['not_supported']) for k, v in tally.items()},
                      'checks': {k: v.get('pass', v) for k, v in rep['checks'].items()}}, sort_keys=True, default=str))


if __name__ == '__main__':
    main()
