#!/usr/bin/env python3
"""Protocol 008 synthetic, adversarial, causality and replay checks (fixtures only; no network; no real data).

Builds complete synthetic native inputs in the frozen layout (EDGAR full-text-search pages + receipts + STOPPED.json, SOL
hourly CSV, six BTC daily bodies + receipts + STOPPED.json), runs the frozen p008.py in fresh processes, and checks:
  - worlds: null, planted raise flow (two strengths), attention-only (placebo filings move SOL equally), single-issuer
    flow, and reverse causality (filings follow SOL rallies with momentum, no flow effect);
  - fresh-process digest identity; frozen calendar; event timing (file date D -> decision D+1 00:00 UTC is after any
    acceptance dated D, across daylight-saving changes);
  - decision-time causality under perturbation of later prices and later filings; deleting a future exit fix cannot change
    the attempted schedule (the trade becomes UNRESOLVED);
  - EDGAR enumeration/consistency gates, exclusions (8-K/A, out-of-window), BTC pin and terminal-status gates;
  - independent cash/return, bootstrap and NumPy OLS replays.
Fixture generation uses only mulberry32 and + - * / so fixture bytes are identical on every platform.

usage: python -B -I test_p008.py --protocol-dir DIR --work NEW_DIR --out RESULT.json
"""
import copy
import datetime
import hashlib
import json
import math
import os
import platform
import subprocess
import sys
import time
import zoneinfo

DAY, HOUR = 86400, 3600
UTC = datetime.timezone.utc
S7, S8 = 'sol-usdc-share-capital-allocation-20261115', 'sol-treasury-raise-flow-20261115'
CODE, INPUTS, MANIFEST = 'p008.py', 'protocol-008-inputs.json', 'edgar-request-manifest-008.json'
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


def day(t):
    return datetime.datetime.fromtimestamp(t, UTC).strftime('%Y-%m-%d')


def iso(t):
    return datetime.datetime.fromtimestamp(t, UTC).isoformat()


D0, DEND = k_of(2021, 12, 1), k_of(2026, 11, 15)
F_MIN, F_MAX = k_of(2025, 1, 1), k_of(2026, 10, 29)
SH = 0.008165


def btc_requests():
    """The six frozen 007a Coinbase BTC-USD requests, rebuilt exactly (canonical sha256 checked by p008)."""
    U = UTC
    s, last, out, k = datetime.datetime(2022, 5, 1, tzinfo=U), datetime.datetime(2026, 11, 14, tzinfo=U), [], 0
    f = lambda x: x.strftime('%Y-%m-%dT%H:%M:%SZ')
    while s <= last:
        e = min(s + datetime.timedelta(days=299), last)
        out.append({'id': 'cb-BTC-USD-1d-w%d' % k, 'method': 'GET',
                    'url': 'https://api.exchange.coinbase.com/products/BTC-USD/candles?granularity=86400&start=%s&end=%s' % (f(s), f(e)),
                    'window_start_utc': f(s), 'window_end_utc': f(e), 'window_start_unix': int(s.timestamp()), 'window_end_unix': int(e.timestamp()),
                    'max_daily_buckets': (e - s).days + 1})
        s += datetime.timedelta(days=300)
        k += 1
    return out


def make_filings(seed, n_comp=8, n_primary_clusters=26, n_placebo=70):
    """Synthetic EDGAR filings: clustered Item 3.02 raises plus other SOL-treasury 8-Ks; a few excluded documents."""
    rnd = mulberry32(seed)
    span = (F_MAX - F_MIN) // DAY + 1
    comps = [('%010d' % (1900000 + 37 * c), 'SYNTHETIC SOL TREASURY CO %d' % c) for c in range(n_comp)]
    fil, seq = [], [0]

    def add(dkey, comp, items, docs=2, form='8-K'):
        seq[0] += 1
        fil.append({'adsh': '%s-25-%06d' % (comp[0], seq[0]), 'file_date': day(dkey), 'cik': comp[0], 'name': comp[1], 'items': items, 'docs': docs, 'form': form})
    for _ in range(n_primary_clusters):
        centre = F_MIN + int(rnd() * (span - 20)) * DAY
        comp = comps[int(rnd() * n_comp)]
        add(centre, comp, ['1.01', '3.02', '7.01', '9.01'])
        if rnd() < 0.4:
            add(centre + int(1 + rnd() * 5) * DAY, comps[int(rnd() * n_comp)], ['3.02', '9.01'], docs=1)
    for _ in range(n_placebo):
        add(F_MIN + int(rnd() * span) * DAY, comps[int(rnd() * n_comp)], ['7.01', '9.01'] if rnd() < 0.5 else ['8.01', '9.01'])
    add(F_MIN + 100 * DAY, comps[0], ['3.02'], form='8-K/A')                     # amendment: excluded
    add(F_MIN - DAY, comps[1], ['3.02', '9.01'])                                 # outside the file-date window: excluded
    add(F_MAX + DAY, comps[2], ['3.02', '9.01'])                                 # outside the file-date window: excluded
    return fil


def momentum_filings(sim, seed, n_comp=8):
    """Reverse causality: SOL-treasury raises filed right after strong SOL rallies (trailing 7-day feature-fix return > 12%)."""
    rnd = mulberry32(seed)
    comps = [('%010d' % (1900000 + 37 * c), 'SYNTHETIC SOL TREASURY CO %d' % c) for c in range(n_comp)]
    fil, seq = [], 0
    F = sim['F']
    for t in range(F_MIN, F_MAX + 1, DAY):
        a, b = F.get(t - DAY), F.get(t - 8 * DAY)
        if a and b and a / b - 1.0 > 0.12 and rnd() < 0.5:
            seq += 1
            c = comps[int(rnd() * n_comp)]
            fil.append({'adsh': '%s-25-%06d' % (c[0], seq), 'file_date': day(t), 'cik': c[0], 'name': c[1], 'items': ['3.02', '9.01'], 'docs': 1, 'form': '8-K'})
        if rnd() < 0.08:
            seq += 1
            c = comps[int(rnd() * n_comp)]
            fil.append({'adsh': '%s-25-%06d' % (c[0], seq), 'file_date': day(t), 'cik': c[0], 'name': c[1], 'items': ['7.01', '9.01'], 'docs': 1, 'form': '8-K'})
    return fil


def simulate(seed, filings=(), kappa=0.0, union=False, only_cik=None, rho=0.0):
    """SOL hourly path with drift kappa per day on the 14 days after each primary decision day (decision-time information only)."""
    rnd = mulberry32(seed)

    def nrm():
        return (rnd() + rnd() + rnd() + rnd() + rnd() + rnd() + rnd() + rnd() + rnd() + rnd() + rnd() + rnd()) - 6.0
    flow, flow_p = set(), set()
    for f in filings:
        if f['form'] != '8-K' or not (F_MIN <= k_of(*map(int, f['file_date'].split('-'))) <= F_MAX):
            continue
        T = k_of(*map(int, f['file_date'].split('-'))) + DAY
        prim = '3.02' in f['items']
        if prim and (only_cik is None or f['cik'] == only_cik):
            flow.update(T + j * DAY for j in range(14))
        if not prim:
            flow_p.update(T + j * DAY for j in range(14))
    nd = (DEND - D0) // DAY + 1
    P, B, sol_h, btc_d, F = 100.0, 30000.0, {}, {}, {}
    for t in range(nd):
        d = D0 + t * DAY
        mo = F[d - DAY] / F[d - 8 * DAY] - 1.0 if (d - 8 * DAY) in F else 0.0
        mu = kappa * ((d in flow) or (union and d in flow_p)) + rho * mo
        p0 = P
        for h in range(24):
            P = P * (1.0 + mu / 24.0 + SH * nrm())
            sol_h[d + h * HOUR] = P
        F[d] = P
        B = B * (1.0 + 0.5 * (P / p0 - 1.0) + 0.02 * nrm())
        btc_d[d] = B
    drop = set()
    while len(drop) < 12:
        drop.add(D0 + int(rnd() * (nd * 24 - 30)) * HOUR)
    return {'sol_h': sol_h, 'btc_d': btc_d, 'F': F, 'drop': drop}


def receipts(bodies, ids_urls, send0, spacing, mono0):
    out = []
    for n, (body, (rid, url)) in enumerate(zip(bodies, ids_urls)):
        s, sm = send0 + spacing * n, mono0 + spacing * n
        out.append({'body_file': 'raw/%02d.body' % n, 'bytes': len(body), 'eof': True, 'error': None, 'gap_start_s': None if n == 0 else spacing,
                    'headers': {}, 'id': rid, 'index': n, 'json_parse_success': True, 'method': 'GET', 'raw_response_sha256': sha(body),
                    'recv_mono': sm + 0.2, 'recv_utc': iso(s + 0.2), 'response_url': url, 'saved_bytes': len(body), 'send_mono': sm,
                    'send_utc': iso(s), 'status': 200, 'url': url})
    return out


def efts_pages(filings, seed, mods):
    rnd = mulberry32(seed + 99)
    docs = []
    for f in filings:
        for j in range(f['docs']):
            ft = '8-K' if j == 0 else 'EX-99.%d' % j
            items = list(f['items'])
            if mods.get('edgar_items_disagree') and j == 1 and '3.02' in items:
                items = [x for x in items if x != '3.02']
                mods = dict(mods, edgar_items_disagree=False)
            src = {'ciks': [f['cik']], 'period_ending': f['file_date'], 'file_num': ['001-%05d' % (int(f['cik']) % 99999)],
                   'display_names': ['%s  (SYN)  (CIK %s)' % (f['name'], f['cik'])], 'xsl': None, 'sequence': j + 1, 'root_forms': [f['form']],
                   'file_date': f['file_date'], 'biz_states': ['NY'], 'sics': ['7372'], 'form': f['form'], 'adsh': f['adsh'], 'film_num': ['25000000'],
                   'biz_locations': ['New York, NY'], 'file_type': ft, 'file_description': ft, 'inc_states': ['DE'], 'items': items}
            docs.append({'_index': 'edgar_file', '_id': '%s:doc%d.htm' % (f['adsh'], j), '_score': 1.0, '_source': src})
    order = sorted(range(len(docs)), key=lambda n: (rnd(), n))
    docs = [docs[n] for n in order]
    if mods.get('edgar_malformed_hit'):
        del docs[7]['_source']['items']
    total = len(docs)
    pages = [docs[i:i + 100] for i in range(0, max(total, 1), 100)] or [[]]
    if mods.get('edgar_duplicate_id') and len(pages) > 2:
        pages[2][0] = copy.deepcopy(pages[1][0])
    if mods.get('edgar_missing_hit') and len(pages) > 1:
        pages[1] = pages[1][1:]
    bodies = []
    for n, pg in enumerate(pages):
        tv = total + (1 if (mods.get('edgar_total_changes') and n == 1) else 0)
        if mods.get('edgar_over_budget'):
            tv = 2500
        body = {'took': 5, 'timed_out': False, '_shards': {'total': 1, 'successful': 1, 'skipped': 0, 'failed': 0},
                'hits': {'total': {'value': tv, 'relation': 'eq'}, 'max_score': 1.0, 'hits': pg},
                'aggregations': {'entity_filter': {'buckets': []}}, 'query': {'from': 100 * n, 'size': 100}}
        bodies.append(json.dumps(body, separators=(',', ':')).encode())
    return bodies


def write_case(work, name, sim, filings, frozen_cfg, edgar_manifest, mods=None):
    mods = mods or {}
    root = os.path.join(work, name, 'data')
    cfg = copy.deepcopy(frozen_cfg)
    for ev in cfg['evidence']:
        p = os.path.join(root, ev['path'])
        os.makedirs(os.path.dirname(p), exist_ok=True)
        if not os.path.exists(p):
            open(p, 'wb').write(('{"fixture_stand_in_for": "%s"}\n' % ev['path']).encode())
        ev['sha256'] = sha_file(p)
    # SOL hourly CSV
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
    # BTC manifest (same six requests) + capture
    reqs = btc_requests()
    bman = json.dumps({'status': 'FIXTURE copy: requests identical to the frozen 007a v1.1 manifest', 'limits': {'reads': 6}, 'requests': reqs}, indent=2).encode()
    bmp = os.path.join(root, cfg['btc']['manifest_path'])
    os.makedirs(os.path.dirname(bmp), exist_ok=True)
    open(bmp, 'wb').write(bman)
    cfg['btc']['manifest_sha256'] = sha(bman)
    brun = os.path.join(root, cfg['btc']['run_dir'])
    os.makedirs(os.path.join(brun, 'raw'))
    bbodies = []
    for rq in reqs:
        rows = []
        for d in range(rq['window_end_unix'], rq['window_start_unix'] - 1, -DAY):
            c = sim['btc_d'][d]
            o = sim['btc_d'].get(d - DAY, c)
            rows.append([d, round(min(o, c) * 0.99, 2), round(max(o, c) * 1.01, 2), round(o, 2), round(c, 2), round(1000.0 + (d // DAY) % 331, 8)])
        bbodies.append(json.dumps(rows, separators=(',', ':')).encode())
    brecs = receipts(bbodies, [(r['id'], r['url']) for r in reqs], k_of(2026, 11, 16) + 7700.5, 1.2, 311480.0)
    rtext = ''.join(json.dumps(r, sort_keys=True) + '\n' for r in brecs).encode()
    stb = (json.dumps({'bytes': sum(len(b) for b in bbodies), 'elapsed_s': 6.4, 'no_retry': True, 'reads': 6, 'reason': 'COMPLETED'}, sort_keys=True) + '\n').encode()
    for n, b in enumerate(bbodies):
        open(os.path.join(brun, 'raw', '%02d.body' % n), 'wb').write(b)
    open(os.path.join(brun, 'receipts.ndjson'), 'wb').write(rtext)
    open(os.path.join(brun, 'STOPPED.json'), 'wb').write(stb)
    cfg['btc']['pins'] = {'receipts.ndjson': sha(rtext), 'STOPPED.json': sha(stb)}
    cfg['btc']['pins'].update({'raw/%02d.body' % n: sha(b) for n, b in enumerate(bbodies)})
    if mods.get('btc_pin_mismatch'):
        open(os.path.join(brun, 'raw', '00.body'), 'ab').write(b' ')
    # EDGAR manifest + capture
    emp = os.path.join(root, cfg['edgar']['manifest_path'])
    os.makedirs(os.path.dirname(emp), exist_ok=True)
    open(emp, 'wb').write(edgar_manifest)
    eman = json.loads(edgar_manifest)
    if not mods.get('edgar_missing'):
        erun = os.path.join(root, cfg['edgar']['run_dir'])
        os.makedirs(os.path.join(erun, 'raw'))
        ebodies = efts_pages(filings, len(filings), mods)
        for n, b in enumerate(ebodies):
            open(os.path.join(erun, 'raw', '%02d.body' % n), 'wb').write(b)
        erecs = receipts(ebodies, [(r['id'], r['url']) for r in eman['requests'][:len(ebodies)]], k_of(2026, 11, 16) + 9000.25, 1.15, 312000.0)
        if mods.get('edgar_short_gap') and len(erecs) > 1:
            erecs[1]['gap_start_s'] = 0.5
            erecs[1]['send_mono'] = erecs[0]['send_mono'] + 0.5
        open(os.path.join(erun, 'receipts.ndjson'), 'wb').write(''.join(json.dumps(r, sort_keys=True) + '\n' for r in erecs).encode())
        if not mods.get('edgar_no_stopped'):
            open(os.path.join(erun, 'STOPPED.json'), 'w').write(json.dumps({'bytes': sum(len(b) for b in ebodies), 'elapsed_s': 3.0, 'no_retry': True,
                                                                             'reads': len(ebodies), 'reason': 'COMPLETED'}) + '\n')
    cpath = os.path.join(work, name, 'inputs-fixture.json')
    open(cpath, 'w').write(json.dumps(cfg, indent=2) + '\n')
    return root, cpath


def run(code, root, cpath, out):
    p = subprocess.run([sys.executable, '-B', '-I', code, '--data-root', root, '--inputs', cpath, '--out', out], capture_output=True, text=True, timeout=900)
    if p.returncode != 0:
        raise RuntimeError('p008 failed: ' + p.stderr[-3000:])
    return json.load(open(os.path.join(out, 'results.json')))


def read_csv(path):
    lines = open(path).read().rstrip('\n').split('\n')
    head = lines[0].split(',')
    return [dict(zip(head, ln.split(','))) for ln in lines[1:]]


def fl(x):
    return None if x == '' else float(x)


def summary(res):
    s = res.get('stats', {})
    b = lambda v: None if v is None else round(v * 1e4, 1)
    return {'decision': res['decision'], 'criteria': res.get('criteria'),
            'gates_failed': [k for part in res['gates'].values() for k, v in part.items() if isinstance(v, dict) and v.get('pass') is False],
            'n_scheduled': s.get('n_scheduled'), 'n_companies': s.get('n_companies'), 'n_entry_months': s.get('n_entry_months'),
            'mean_r_bps': b(s.get('mean_r')), 'mean_e_bps': b(s.get('mean_e')), 'placebo_mean_r_bps': b((s.get('placebo') or {}).get('mean_r')),
            'drift_mean_r_bps': b((s.get('drift') or {}).get('mean_r')),
            'results_canonical_sha256': res['results_canonical_sha256'], 'outputs_sha256': res['outputs_sha256']}


def no_outcomes(res, out):
    return (all(k not in res for k in ('stats', 'criteria', 'cash', 'benchmark'))
            and not any(os.path.exists(os.path.join(out, f)) for f in ('decisions.csv', 'trades.csv', 'equity_daily.csv')))


KRAKEN_TAKER_006 = [(0, 0.0080), (2500, 0.0060), (10000, 0.0038), (25000, 0.0035), (50000, 0.0030), (100000, 0.0025),
                    (250000, 0.0022), (500000, 0.0020), (1000000, 0.0018)]


def cash_replay(out, res, H=14):
    tab = read_csv(os.path.join(out, 'aligned_daily_table.csv'))
    days = [r['day'] for r in tab]
    di = {d: n for n, d in enumerate(days)}
    efix = [fl(r['sol_E_close_0000']) for r in tab]
    ekey = [int(r['key']) for r in tab]
    trades = [t for t in read_csv(os.path.join(out, 'trades.csv')) if t['strategy'] == 'primary']
    bad, legs, prev_exit = [], [], None
    for t in trades:
        a = di[t['decision_day']]
        z = a + H
        if t['status'] != 'resolved':
            bad.append(('unresolved trade in a run expected fully resolved', t['decision_day']))
            continue
        if efix[a] != fl(t['entry_price']) or efix[z] != fl(t['exit_price']) or efix[z] / efix[a] - 1.0 != fl(t['r14']):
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
    exp = len(legs) * H / (len(days) - 1 - e0)
    if res['cash']['primary']['S1']['usd_1000']['exposure_fraction'] != exp:
        bad.append(('exposure', exp))
    return {'pass': not bad and len(legs) > 0, 'trades_checked': len(legs), 'cash_series_equal': checks, 'mismatches': bad[:10]}


def boot_replay(out, res):
    tr = [t for t in read_csv(os.path.join(out, 'trades.csv')) if t['strategy'] == 'primary']
    months = res['bootstrap']['months']
    M = len(months)
    rnd = mulberry32(8008)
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
        for r in rows[:max(0, n - 14)]:
            if r['feature_valid'] == '1' and r['r14'] != '':
                X.append([1.0, float(r['sol_mom7']), float(r['btc_mom7'])])
                y.append(float(r['r14']))
        if len(X) != int(rows[n]['ols_rows']):
            return {'pass': False, 'row_count_mismatch_at': rows[n]['day']}
        beta = np.linalg.lstsq(np.array(X), np.array(y), rcond=None)[0]
        yh = float(beta[0] + beta[1] * float(rows[n]['sol_mom7']) + beta[2] * float(rows[n]['btc_mom7']))
        worst = max(worst, abs(yh - float(rows[n]['yhat'])) / max(1e-12, abs(yh)))
        checked += 1
    return {'pass': worst < 1e-8, 'checked_days': checked, 'max_rel_diff': worst, 'numpy': np.__version__}


def timing_check():
    """For every file date D in the window, the latest acceptance that can carry filing date D (17:30 ET on D) precedes the
    decision instant D+1 00:00 UTC, across daylight-saving changes."""
    ny = zoneinfo.ZoneInfo('America/New_York')
    worst = None
    for t in range(F_MIN, F_MAX + 1, DAY):
        d = datetime.datetime.fromtimestamp(t, UTC).date()
        cutoff = datetime.datetime(d.year, d.month, d.day, 17, 30, tzinfo=ny).astimezone(UTC)
        decision = datetime.datetime.fromtimestamp(t + DAY, UTC)
        margin = (decision - cutoff).total_seconds() / 3600.0
        worst = margin if worst is None else min(worst, margin)
    return {'pass': worst is not None and worst > 0, 'min_hours_after_latest_acceptance_dated_D': worst}


def main():
    t_start = time.time()
    a = sys.argv[1:]
    if len(a) != 6 or a[0] != '--protocol-dir' or a[2] != '--work' or a[4] != '--out':
        raise SystemExit(__doc__)
    pdir, work, outp = a[1], a[3], a[5]
    os.makedirs(work, exist_ok=False)
    code = os.path.join(pdir, CODE)
    frozen = json.load(open(os.path.join(pdir, INPUTS)))
    eman = open(os.path.join(pdir, MANIFEST), 'rb').read()
    rep = {'what': 'protocol-008 synthetic fixtures only (no network, no real data)',
           'runtime': {'python': sys.version.split()[0], 'implementation': platform.python_implementation(), 'platform': platform.platform(),
                       'machine': platform.machine(), 'executable_flags': '-B -I (fresh subprocess per run)'},
           'code_sha256': sha_file(code), 'inputs_config_sha256': sha_file(os.path.join(pdir, INPUTS)), 'manifest_sha256': sha(eman),
           'btc_requests_canonical_sha256': sha(json.dumps(btc_requests(), sort_keys=True, separators=(',', ':'), ensure_ascii=True).encode()),
           'cases': {}, 'checks': {}}
    rep['checks']['btc_requests_rebuilt_exactly'] = {'pass': rep['btc_requests_canonical_sha256'] == 'f15a83a6ab1a89a24078ca5b6a4b0878a14e7dc6fb6edfa6d4b7946693194697'}
    worlds = [('null', {}), ('planted_k0.004', {'kappa': 0.004}), ('planted_k0.010', {'kappa': 0.010}),
              ('attention_only', {'kappa': 0.010, 'union': True}), ('single_issuer', {'kappa': 0.020, 'only_cik': '%010d' % 1900000})]
    seeds = (401, 402, 403, 404)
    results, outs, sims, fils = {}, {}, {}, {}
    for label, kw in worlds:
        for sd in seeds:
            name = '%s-s%d' % (label, sd)
            fils[name] = make_filings(sd)
            sims[name] = simulate(sd, fils[name], **kw)
            root, cpath = write_case(work, name, sims[name], fils[name], frozen, eman)
            outs[name] = os.path.join(work, name, 'out')
            results[name] = run(code, root, cpath, outs[name])
            rep['cases'][name] = summary(results[name])
    for sd in seeds:                                                   # reverse causality: filings follow SOL rallies; SOL has momentum
        name = 'reverse_causality-s%d' % sd
        sims[name] = simulate(sd, (), rho=0.04)
        fils[name] = momentum_filings(sims[name], sd)
        root, cpath = write_case(work, name, sims[name], fils[name], frozen, eman)
        outs[name] = os.path.join(work, name, 'out')
        results[name] = run(code, root, cpath, outs[name])
        rep['cases'][name] = summary(results[name])
    rep['design'] = {'noise': 'SOL hourly multiplicative noise 0.8165% (about 4% per day); BTC daily = 0.5 x SOL daily + 2% noise',
                     'events': '26 clustered Item 3.02 raise filings (+40% follow-ons) and 70 other SOL-treasury 8-Ks over 2025-01-01..2026-10-29 from 8 synthetic issuers; one 8-K/A and two out-of-window filings',
                     'planted': 'SOL drift kappa per day on the 14 days after each primary decision day (decision-time information only)',
                     'attention_only': 'the same drift kappa = 1%/day on the 14 days after any SOL-treasury 8-K, raise or not (news attention, no capital-specific flow)',
                     'single_issuer': 'drift only after one issuer\'s raises',
                     'reverse_causality': 'filings follow SOL rallies; SOL drift = 0.04 x own trailing 7-day return; no event effect',
                     'scope_note': 'four fixed seeds per world illustrate engineering and rough power only; they do not calibrate a guaranteed detectable economic effect'}
    labels = [w[0] for w in worlds] + ['reverse_causality']
    tally = {}
    for label in labels:
        rs = [results['%s-s%d' % (label, sd)] for sd in seeds]
        tally[label] = {'supported': sum(r['decision'] == SUP for r in rs), 'incomplete': sum(r['decision'].startswith('INCOMPLETE') for r in rs),
                        'not_supported': sum(r['decision'] == 'NOT SUPPORTED' for r in rs), 'decisions': [r['decision'] for r in rs],
                        'failed_criteria': [[k for k, v in (r.get('criteria') or {}).items() if v is False] for r in rs],
                        'mean_e_bps_by_seed': [rep['cases']['%s-s%d' % (label, sd)]['mean_e_bps'] for sd in seeds]}
    rep['power_size_tally'] = tally
    rep['checks']['expected_outcomes'] = {
        'pass': tally['null']['supported'] == 0 and tally['planted_k0.010']['supported'] >= 3 and tally['attention_only']['supported'] == 0
                and tally['single_issuer']['supported'] == 0 and tally['reverse_causality']['supported'] == 0,
        'rule': 'null 0/4 supported; strong planted >= 3/4 supported; attention-only, single-issuer and reverse-causality 0/4 supported',
        'note': 'Seeds and the two planted strengths were fixed during one calibration pass on these same fixtures; engineering illustration only.'}
    P = 'planted_k0.010-s401'
    want_cal = {'table': ['2022-05-01', '2026-11-14'], 'first_feature_decision': '2022-05-09', 'eval_decisions': ['2025-01-02', '2026-10-30'],
                'edgar_file_dates': ['2025-01-01', '2026-10-29']}
    rep['checks']['calendar_as_frozen'] = {'pass': all(results[P]['calendar'][k] == v for k, v in want_cal.items())}
    rep['checks']['event_timing_after_acceptance'] = timing_check()
    ev = read_csv(os.path.join(outs[P], 'events.csv'))
    cnt = results[P]['gates']['B']['edgar_counts']
    rep['checks']['event_mapping_and_exclusions'] = {
        'pass': all(r['decision_day'] == day(k_of(*map(int, r['file_date'].split('-'))) + DAY) for r in ev)
                and cnt['other_form_documents'] == 2 and cnt['outside_window_documents'] == 4 and all(r['file_date'] >= '2025-01-01' and r['file_date'] <= '2026-10-29' for r in ev)
                and cnt['primary_filings'] == sum(1 for r in ev if r['class'] == 'primary'),
        'counts': {k: v for k, v in cnt.items() if k != 'item_tokens_seen'}}
    again = run(code, os.path.join(work, P, 'data'), os.path.join(work, P, 'inputs-fixture.json'), os.path.join(work, P, 'out-rerun'))
    rep['checks']['fresh_process_identical'] = {'pass': again['results_canonical_sha256'] == results[P]['results_canonical_sha256']
                                               and again['outputs_sha256'] == results[P]['outputs_sha256']}
    # decision-time causality: later prices and later filings change, earlier decisions must not
    X = k_of(2025, 12, 1)
    sim_c = copy.deepcopy(sims[P])
    for t in sim_c['sol_h']:
        if t >= X:
            sim_c['sol_h'][t] *= 0.7
    for d in sim_c['btc_d']:
        if d >= X:
            sim_c['btc_d'][d] *= 1.2
    fil_c = [f for f in fils[P] if k_of(*map(int, f['file_date'].split('-'))) + DAY < X]
    fil_c.append({'adsh': '0001999999-26-000001', 'file_date': day(X + 3 * DAY), 'cik': '0001999999', 'name': 'LATE ISSUER', 'items': ['3.02'], 'docs': 1, 'form': '8-K'})
    root_c, cpath_c = write_case(work, 'causality', sim_c, fil_c, frozen, eman)
    res_c = run(code, root_c, cpath_c, os.path.join(work, 'causality', 'out'))
    A = read_csv(os.path.join(outs[P], 'decisions.csv'))
    Bc = read_csv(os.path.join(work, 'causality', 'out', 'decisions.csv'))
    dcols = ['sol_mom7', 'btc_mom7', 'feature_valid', 'sig_primary', 'sig_placebo', 'sched_primary', 'sched_placebo', 'ols_rows', 'yhat_status', 'yhat']
    xday = day(X)
    early = [r1['day'] for r1, r2 in zip(A, Bc) if r1['day'] <= xday and any(r1[c] != r2[c] for c in dcols)]
    late = sum(1 for r1, r2 in zip(A, Bc) if r1['day'] > xday and any(r1[c] != r2[c] for c in dcols))
    rep['checks']['causality'] = {'pass': not early and late > 0, 'perturbed_from': xday, 'decision_rows_changed_on_or_before': len(early),
                                  'decision_rows_changed_after': late}
    mat = all(int(r['ols_rows']) == sum(1 for q in A[:max(0, n - 14)] if q['feature_valid'] == '1' and q['r14'] != '') for n, r in enumerate(A) if r['phase'] == 'eval')
    rep['checks']['ols_rows_strictly_prior_matured'] = {'pass': mat}
    # deleting a future exit fix cannot change the attempted schedule
    trades = [t for t in read_csv(os.path.join(outs[P], 'trades.csv')) if t['strategy'] == 'primary']
    idx = {r['day']: n for n, r in enumerate(A)}
    tk = next((t for t in trades if any(A[m]['sig_primary'] == '1' for m in range(idx[t['decision_day']] + 1, min(idx[t['decision_day']] + 14, len(A))))), trades[0])
    kk = k_of(*map(int, tk['decision_day'].split('-')))
    root_m, cpath_m = write_case(work, 'missing-future-exit', sims[P], fils[P], frozen, eman, {'drop_hours': (kk + 14 * DAY,)})
    om = os.path.join(work, 'missing-future-exit', 'out')
    res_m = run(code, root_m, cpath_m, om)
    Am = read_csv(os.path.join(om, 'decisions.csv'))
    tmr = {t['decision_day']: t for t in read_csv(os.path.join(om, 'trades.csv')) if t['strategy'] == 'primary'}
    same = [r['day'] for r in A if r['sched_primary'] == '1'] == [r['day'] for r in Am if r['sched_primary'] == '1']
    rep['checks']['missing_future_exit_cannot_change_schedule'] = {
        'pass': same and tmr[tk['decision_day']]['status'] == 'unresolved:missing_exit' and res_m['decision'].startswith('INCOMPLETE (unresolved')
                and 'unresolved' in res_m['cash']['primary'],
        'deleted_fix': day(kk + 14 * DAY) + 'T00:00Z (primary exit of %s)' % tk['decision_day'], 'schedule_identical': same, 'decision': res_m['decision']}
    # gates
    N0 = 'null-s401'
    gate_cases = {'edgar_missing': ('DATA GATE', {'edgar_missing': True}), 'edgar_no_stopped': ('DATA GATE', {'edgar_no_stopped': True}),
                  'edgar_short_gap': ('DATA GATE', {'edgar_short_gap': True}), 'edgar_missing_hit': ('DATA GATE', {'edgar_missing_hit': True}),
                  'edgar_total_changes': ('DATA GATE', {'edgar_total_changes': True}), 'edgar_duplicate_id': ('DATA GATE', {'edgar_duplicate_id': True}),
                  'edgar_over_budget': ('DATA GATE', {'edgar_over_budget': True}), 'edgar_malformed_hit': ('MEASUREMENT GATE', {'edgar_malformed_hit': True}),
                  'edgar_items_disagree': ('MEASUREMENT GATE', {'edgar_items_disagree': True}), 'btc_pin_mismatch': ('DATA GATE', {'btc_pin_mismatch': True})}
    for name, (want, mods) in gate_cases.items():
        root_g, cpath_g = write_case(work, 'gate-' + name, sims[N0], fils[N0], frozen, eman, mods)
        og = os.path.join(work, 'gate-' + name, 'out')
        rg = run(code, root_g, cpath_g, og)
        rep['checks']['gate_' + name] = {'pass': rg['decision'] == want and no_outcomes(rg, og), 'decision': rg['decision'], 'failed': summary(rg)['gates_failed']}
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
