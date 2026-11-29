#!/usr/bin/env python3
"""Independent, read-only replay of protocol 005b decision gates plus the amendment 005c dependence sensitivity.

usage:
  python3 -I replay_005b.py <study_dir> <instance> [--timestamps-only] [--out <path>] [--fixture-tb <ISO>]
- Reads raw/<instance>/seg-*.ndjson.gz and writes nothing except the optional --out file (refused inside raw/).
- For the real study it takes T_b from protocol-005b.frozen and first verifies every hash in protocol-005b.frozen,
  protocol-005b-analysis.frozen and protocol-005-analysis.frozen; --fixture-tb is refused for rec24-20261115T0518Z.
- --timestamps-only parses no quote amount: it reports receipt-level completeness, admissible-input structure,
  lagged-window availability and age, and label cutoffs, without any discount, move or target.
Written separately from analysis_005b.py: own decoding, own pairing and coverage logic, OLS by normal equations.
"""
import base64, bisect, datetime, gzip, hashlib, json, math, os, sys

REAL_INSTANCE = 'rec24-20261115T0518Z'
TOKEN = 'TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA'
STAKE = 'Stake11111111111111111111111111111111111111'
B58 = '123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz'
HOUR = 3600000; FIVE_MIN = 300000; CYCLE = 300000


def utc_ms(s):
    return int(datetime.datetime.fromisoformat(s.replace('Z', '+00:00')).timestamp() * 1000)


def utc_iso(ms):
    return datetime.datetime.fromtimestamp(ms / 1000, datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def sha_file(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''): h.update(chunk)
    return h.hexdigest()


def verify_freezes(study):
    """Return (T_b_ms, report) after checking every hash listed in the freeze files; raise on any mismatch."""
    rep = {}
    fb = os.path.join(study, 'protocol-005b.frozen')
    tb = None
    for line in open(fb):
        parts = line.split()
        if len(parts) == 3 and parts[1] == 'sha256':
            ok = sha_file(os.path.join(study, parts[0])) == parts[2]; rep[parts[0]] = ok
            if not ok: raise SystemExit('hash mismatch: ' + parts[0])
        if parts and parts[0] == 'T_b': tb = parts[1]
    for fz in ('protocol-005b-analysis.frozen', 'protocol-005-analysis.frozen'):
        for line in open(os.path.join(study, fz)):
            parts = line.split()
            if len(parts) == 2 and len(parts[0]) == 64:
                ok = sha_file(os.path.join(study, parts[1])) == parts[0]; rep[fz + ':' + parts[1]] = ok
                if not ok: raise SystemExit('hash mismatch: ' + parts[1])
    if tb is None: raise SystemExit('T_b missing from protocol-005b.frozen')
    return utc_ms(tb), tb, rep


def to58(b):
    x = int.from_bytes(b, 'big'); s = []
    while x: x, r = divmod(x, 58); s.append(B58[r])
    return '1' * (len(b) - len(b.lstrip(b'\0'))) + ''.join(reversed(s))


def le64(b, o): return int.from_bytes(b[o:o + 8], 'little')


def pool_view(b):
    v = {'reserve': to58(b[130:162]), 'mint': to58(b[162:194]), 'tprog': to58(b[226:258]),
         'lam': le64(b, 258), 'sup': le64(b, 266), 'lue': le64(b, 274)}
    i = 346
    i += 1 + (16 if b[i] else 0); i += 1 + (32 if b[i] else 0); i += 1 + (32 if b[i] else 0)
    i += 32; i += 1 + (16 if b[i] else 0); i += 1; i += 1 + (32 if b[i] else 0); i += 17
    v['swa_none'] = b[i] == 0; i += 1 + (32 if b[i] else 0)
    v['swfee'] = (le64(b, i + 8), le64(b, i)); i += 16; i += 1 + (16 if b[i] else 0)
    v['le_sup'] = le64(b, i); v['le_lam'] = le64(b, i + 8)
    return v


def read_records(study, inst):
    d = os.path.join(study, 'raw', inst); recs = []
    for name in sorted(os.listdir(d)):
        if name.startswith('seg-') and name.endswith('.ndjson.gz'):
            with gzip.open(os.path.join(d, name), 'rt', encoding='utf-8') as f:
                recs.extend(json.loads(x) for x in f if x.strip())
    recs.sort(key=lambda r: r['seq'])
    if len({r['seq'] for r in recs}) != len(recs): raise SystemExit('duplicate seq')
    return recs


def body(r):
    if r['status'] != 200 or r['err']: return None
    try: return json.loads(r['text'])
    except ValueError: return None


def quantile(v, q):
    v = sorted(v)
    if not v: return None
    pos = q * (len(v) - 1); lo = int(math.floor(pos)); hi = min(lo + 1, len(v) - 1)
    return v[lo] + (v[hi] - v[lo]) * (pos - lo)


def rng(seed):
    st = [seed & 0xFFFFFFFF]
    def nxt():
        st[0] = (st[0] + 0x6D2B79F5) & 0xFFFFFFFF; a = st[0]
        t = ((a ^ (a >> 15)) * (1 | a)) & 0xFFFFFFFF
        t = ((t + (((t ^ (t >> 7)) * (61 | t)) & 0xFFFFFFFF)) & 0xFFFFFFFF) ^ t
        return ((t ^ (t >> 14)) & 0xFFFFFFFF) / 4294967296
    return nxt


def solve(X, y):
    p = len(X[0]); M = [[0.0] * (p + 1) for _ in range(p)]
    for row, t in zip(X, y):
        for a in range(p):
            ra = row[a]
            if ra:
                Ma = M[a]
                for c in range(p): Ma[c] += ra * row[c]
                Ma[p] += ra * t
    d0 = [M[j][j] for j in range(p)]; piv = []
    for c in range(p):
        if d0[c] <= 0 or abs(M[c][c]) < 1e-10 * d0[c]: continue
        piv.append(c); pv = M[c][c]
        for r in range(p):
            if r != c and M[r][c]:
                f = M[r][c] / pv
                for k in range(p + 1): M[r][k] -= f * M[c][k]
    beta = [0.0] * p
    for c in piv: beta[c] = M[c][p] / M[c][c]
    return beta


def main():
    a = sys.argv
    study, inst = a[1], a[2]
    ts_only = '--timestamps-only' in a
    out_path = a[a.index('--out') + 1] if '--out' in a else None
    if out_path and os.path.abspath(out_path).startswith(os.path.abspath(os.path.join(study, 'raw'))):
        raise SystemExit('refusing to write inside raw/')
    report = {'replay': 'replay_005b.py', 'instance': inst, 'mode': 'timestamps-only' if ts_only else 'full'}
    if '--fixture-tb' in a:
        if inst == REAL_INSTANCE: raise SystemExit('--fixture-tb is not allowed for the real instance')
        tb_iso = a[a.index('--fixture-tb') + 1]; tb = utc_ms(tb_iso); report['T_b_source'] = 'fixture argument'
    else:
        tb, tb_iso, hashes = verify_freezes(study)
        report['T_b_source'] = 'protocol-005b.frozen'; report['hash_checks'] = {'files': len(hashes), 'all_ok': all(hashes.values())}
    report['T_b_utc'] = tb_iso
    recs = read_records(study, inst)
    conf = json.loads(next(r for r in recs if r['stream'] == 'cfg' and r['label'] == 'config')['text'])
    cfg, sizes = conf['cfg'], conf['sizes']
    U = cfg['universe']; syms = [u['sym'] for u in U]; n = len(U); S10 = sizes['S10'] / 1e9
    qoff, qper = cfg['quote_offset_ms'], cfg['quote_period_ms']
    # ---- STATE (availability = later receipt of account and epoch responses)
    eps = [r for r in recs if r['label'] == 'state_epoch']; eseq = [r['seq'] for r in eps]
    states = []; last_slot = -1
    for r in recs:
        if r['label'] != 'state_gma': continue
        j = body(r)
        k = bisect.bisect_left(eseq, r['seq'])
        e = eps[k] if k < len(eps) and eps[k]['send_ms'] - r['recv_ms'] < 30000 else None
        ej = body(e) if e else None
        if not j or 'result' not in j or not ej or 'result' not in ej: continue
        vals = j['result']['value']; slot = j['result']['context']['slot']
        if len(vals) != 3 * n or any(v is None for v in vals): continue
        try:
            P = [pool_view(base64.b64decode(vals[i]['data'][0])) for i in range(n)]
            M = [le64(base64.b64decode(vals[n + i]['data'][0]), 36) for i in range(n)]
        except (IndexError, ValueError, KeyError, TypeError):
            continue
        if not all(vals[i]['owner'] == U[i]['owner'] and vals[n + i]['owner'] == TOKEN and vals[2 * n + i]['owner'] == STAKE
                   and P[i]['mint'] == U[i]['mint'] and P[i]['tprog'] == TOKEN and P[i]['reserve'] == U[i]['reserve'] and M[i] == P[i]['sup']
                   for i in range(n)):
            continue
        if slot <= last_slot: continue
        last_slot = slot
        epoch, phi = ej['result']['epoch'], ej['result']['slotIndex'] / ej['result']['slotsInEpoch']
        rec = {'avail': max(r['recv_ms'], e['recv_ms']), 'phi': phi, 'L': {}}
        for i, s in enumerate(syms):
            f = P[i]; R = f['lam'] / f['sup']
            rec['L'][s] = {'ok': f['lue'] == epoch and f['le_sup'] > 0, 'R': R, 'y': (R / (f['le_lam'] / f['le_sup']) - 1) if f['le_sup'] else None,
                           'sup': f['sup'], 'tvl': f['lam'] / 1e9, 'res': vals[2 * n + i]['lamports'] / 1e9}
        states.append(rec)
    states.sort(key=lambda s: s['avail']); SA = [s['avail'] for s in states]
    def state_at(t, s):
        i = bisect.bisect_right(SA, t) - 1
        if i < 0 or t - SA[i] > 120000: return None
        L = states[i]['L'][s]
        return (states[i], L) if L['ok'] else None
    # ---- QUOTES
    q = {}
    for r in recs:
        if r['stream'] != 'jup': continue
        j = body(r); m = r['meta']
        if j is None: continue
        if ts_only:
            good = all(k in j for k in ('outAmount', 'inAmount', 'contextSlot')); amounts = None
        else:
            try: good = int(j['outAmount']) > 0 and j['inAmount'] == str(m['amount']) and j.get('contextSlot') is not None
            except (KeyError, TypeError, ValueError): good = False
            amounts = (int(j['inAmount']), int(j['outAmount'])) if good else None
        if good: q[(m['cyc'], m['lst'], m['sz'], m['dir'])] = (r['send_ms'], r['recv_ms'], amounts)
    # ---- DEX polls, first-seen and coverage
    mint_of = {u['sym']: u['mint'] for u in U}
    polls = {}; first = {}
    for r in recs:
        if r['stream'] != 'gt': continue
        j = body(r)
        if not j or 'data' not in j: continue
        m = r['meta']; tlist = []
        for x in j['data']:
            at = x['attributes']; t = utc_ms(at['block_timestamp']); tlist.append(t)
            if x['id'] not in first:
                if ts_only: sg = 0.0
                elif at['from_token_address'] == mint_of[m['lst']]: sg = float(at['from_token_amount'])
                elif at['to_token_address'] == mint_of[m['lst']]: sg = -float(at['to_token_amount'])
                else: sg = None
                first[x['id']] = (m['pool'], t, r['recv_ms'], sg)
        lo = min(tlist) if len(tlist) >= 300 else r['recv_ms'] - 24 * HOUR
        polls.setdefault(m['pool'], []).append((r['recv_ms'], lo, r['recv_ms'] - FIVE_MIN))
    for v in polls.values(): v.sort()
    pools_of = {}
    for p in cfg['dex_pools']: pools_of.setdefault(p['lst'], []).append(p['id'])
    trades_of = {}
    for (pid, t, fs, sg) in first.values():
        if sg is not None: trades_of.setdefault(pid, []).append((t, fs, sg))
    def lagged(s, tau):
        ends = []; used = []
        for pid in pools_of.get(s, []):
            ps = [p for p in polls.get(pid, []) if tb < p[0] <= tau]
            if not ps or tau - ps[-1][0] > 125 * 60000: return None
            ends.append(ps[-1][2]); used.append((pid, ps))
        E = min(ends); W0 = E - HOUR; tot = 0.0
        for pid, ps in used:
            iv = sorted((p[1], p[2]) for p in ps); cov = []
            for lo_, hi_ in iv:
                if cov and lo_ <= cov[-1][1]: cov[-1][1] = max(cov[-1][1], hi_)
                else: cov.append([lo_, hi_])
            if not any(c0 <= W0 and E <= c1 for c0, c1 in cov): return None
            for (t, fs, sg) in trades_of.get(pid, []):
                if W0 < t <= E and tb < fs <= tau: tot += sg
        return tot, (tau - E) / 60000.0, max(p[0] for _, ps in used for p in ps)
    # ---- observations
    obs = {}
    for c in sorted({k[0] for k in q}):
        for s in syms:
            o = {}
            for sz in (1, 10):
                b, sl = q.get((c, s, sz, 'buy')), q.get((c, s, sz, 'sell'))
                if not b or not sl or abs(b[0] - sl[0]) > 60000: continue
                tau = max(b[1], sl[1]); g = state_at(tau, s)
                if g is None: continue
                S, L = g
                item = {'tau': tau, 'after_tb': min(b[0], sl[0], S['avail']) > tb, 'max_in': max(b[1], sl[1], S['avail'])}
                if not ts_only:
                    R = L['R']; bid = 1e4 * (sl[2][1] / (sl[2][0] * R) - 1); ask = 1e4 * (b[2][0] / (b[2][1] * R) - 1)
                    item.update(rt=ask - bid, ms=(bid + ask) / 2 - 1e4 * L['y'] * S['phi'])
                o[sz] = item
            if 1 in o:
                tau = o[1]['tau']; S, L = state_at(tau, s)
                o.update(R=L['R'], tvl=L['tvl'], res=L['res'], sup=L['sup'], rc=math.log(1 + L['res'] / S10))
                g1 = state_at(tau - HOUR, s)
                if g1:
                    o['F'] = (L['sup'] - g1[1]['sup']) * L['R'] / 1e9; o['f'] = 1e4 * o['F'] / L['tvl']; o['s1'] = g1[0]['avail']
                lg = lagged(s, tau)
                if lg:
                    o['D'] = lg[0] * L['R']; o['d'] = 1e4 * o['D'] / L['tvl']; o['age'] = lg[1]; o['pmax'] = lg[2]
                if 'F' in o and 'D' in o:
                    o['SP'] = max(-o['F'], o['D']); o['rs'] = o['SP'] / (L['res'] + S10)
                ins = [o[1]['max_in'], S['avail']] + ([o['s1']] if 's1' in o else []) + ([o['pmax']] if 'pmax' in o else [])
                if max(ins) > tau: raise SystemExit('input after prediction time')
                o['adm'] = o[1]['after_tb'] and o.get('s1', -1) > tb and 'pmax' in o
            obs[(c, s)] = o
    for (c, s), o in obs.items():
        if 1 not in o: continue
        p = obs.get((c - 12, s), {})
        if 1 in p and p[1]['after_tb'] and not ts_only: o['dm'] = o[1]['ms'] - p[1]['ms']
        nx = obs.get((c + 12, s), {})
        for sz in (1, 10):
            if sz in o and sz in nx and abs(nx[sz]['tau'] - o[sz]['tau'] - HOUR) <= 150000:
                o.setdefault('lam', {})[sz] = nx[sz]['tau']
                if not ts_only: o.setdefault('Y', {})[sz] = nx[sz]['ms'] - o[sz]['ms']
        if 1 in nx and 'sup' in nx and abs(nx[1]['tau'] - o[1]['tau'] - HOUR) <= 150000:
            o['lam_f'] = nx[1]['tau']
            if not ts_only: o['Yf'] = 1e4 * (nx['sup'] - o['sup']) * o['R'] / 1e9 / o['tvl']
    # ---- completeness after T_b
    k0 = math.floor((cfg['start_ms'] - qoff) / qper) + 1
    sched = [k for k in range(k0, k0 + 400) if k * qper + qoff < cfg['end_ms'] and k * qper + qoff > tb]
    j0 = math.floor((cfg['start_ms'] - cfg['state_offset_ms']) / cfg['state_period_ms']) + 1
    n_state = sum(1 for k in range(j0, j0 + 2000) if tb < k * cfg['state_period_ms'] + cfg['state_offset_ms'] < cfg['end_ms'])
    comp = {}
    for s in syms:
        valid = [c for c in sched if 1 in obs.get((c, s), {}) and obs[(c, s)][1]['after_tb']]
        marks = ([sched[0] - 1] if sched else []) + valid + ([sched[-1] + 1] if sched else [])
        gap = max(((y - x - 1) * 5 for x, y in zip(marks, marks[1:])), default=None)
        stv = sum(1 for st in states if st['avail'] > tb and st['L'][s]['ok'])
        comp[s] = {'quote_cycles': len(valid), 'scheduled': len(sched), 'max_gap_min': gap, 'state_valid': stv, 'state_scheduled': n_state,
                   'complete': bool(sched) and len(valid) / len(sched) >= 0.9 and (gap or 0) <= 30 and n_state > 0 and stv / n_state >= 0.95}
    complete = [s for s in syms if comp[s]['complete']]
    report['completeness'] = comp; report['complete_lsts'] = complete
    adm = {k: o for k, o in obs.items() if k[1] in complete and o.get('adm')}
    ages = [o['age'] for o in adm.values() if 'age' in o]
    late = [1 for pid, ps in polls.items() for (t, fs, sg) in trades_of.get(pid, [])
            if any(p[0] < fs and p[1] <= t <= p[2] for p in ps)]
    report['availability'] = {'observations_with_1k_pair': sum(1 for o in obs.values() if 1 in o),
                              'admissible_inputs': len(adm), 'd_lag_available': sum(1 for o in obs.values() if 'D' in o),
                              'd_lag_age_min': {'n': len(ages), 'min': min(ages) if ages else None, 'median': quantile(ages, 0.5), 'max': max(ages) if ages else None},
                              'late_indexed_trades': len(late), 'trades_seen': len(first), 'dex_polls': sum(len(v) for v in polls.values())}
    # label cutoff structure (strict: label known before prediction)
    lab = sorted(o['lam'][1] for o in adm.values() if 'lam' in o and 1 in o['lam'])
    report['label_cutoffs'] = {'labels_defined': len(lab)}
    if ts_only:
        report['note'] = 'timestamps-only: no quote amount parsed; no discount, move or target computed'
        return finish(report, out_path)
    # ---- STOP-ECON
    econ = {}
    for s in complete:
        e = {}
        for sz in (1, 10):
            mv = [abs(o['Y'][sz]) for (c, ss), o in adm.items() if ss == s and sz in o.get('Y', {})]
            rts = [o[sz]['rt'] for (c, ss), o in adm.items() if ss == s and sz in o]
            p90, med = quantile(mv, 0.9), quantile(rts, 0.5)
            e['%dk' % sz] = {'p90_abs_move_bps': p90, 'median_rt_bps': med, 'exceeds': p90 is not None and med is not None and p90 >= med}
        econ[s] = e
    stop_econ = bool(complete) and all(not econ[s]['1k']['exceeds'] and not econ[s]['10k']['exceeds'] for s in complete)
    report['economic_relevance'] = econ; report['stop_econ'] = stop_econ
    # ---- episodes
    starts = []; per = {}
    for s in complete:
        last = None
        for c in sorted(c for (c, ss) in adm if ss == s):
            o = adm[(c, s)]
            if 'SP' in o and o['SP'] >= max(S10, o['res']) and (last is None or o[1]['tau'] - last >= 3 * HOUR):
                starts.append(o[1]['tau']); last = o[1]['tau']; per[s] = per.get(s, 0) + 1
    starts.sort(); indep = 0; lc = None
    for t in starts:
        if lc is None or t - lc >= HOUR: indep += 1; lc = t
    report['episodes'] = {'independent': indep, 'per_lst': per}
    # ---- evaluation
    def evaluate(target):
        rows = []
        for (c, s), o in adm.items():
            need = ['dm', 'f', 'd', 'rc', 'rs'] if target == 'disc' else ['f', 'd', 'rc', 'rs']
            if any(o.get(k) is None for k in need): continue
            if target == 'disc':
                if 1 not in o.get('Y', {}): continue
                y, lam = o['Y'][1], o['lam'][1]
                base = [o[1]['ms'], o['dm'], o['f'], o['d']]
            else:
                if 'Yf' not in o: continue
                y, lam = o['Yf'], o['lam_f']
                base = [o['f'], o['d'], o[1]['ms']]
            fe = [1.0 if s == x else 0.0 for x in complete]
            rows.append((o[1]['tau'], c, s, lam, fe + base, fe + base + [o['rc'], o['rs']], y))
        if not rows: return None
        rows.sort(key=lambda r: r[0]); t0 = rows[0][0]; ev = []
        for r in rows:
            if r[0] < t0 + 4 * HOUR: continue
            tr = [x for x in rows if x[3] < r[0]]
            if len(tr) < len(r[5]) + 10: continue
            bb = solve([x[4] for x in tr], [x[6] for x in tr]); ba = solve([x[5] for x in tr], [x[6] for x in tr])
            pb = sum(u * v for u, v in zip(bb, r[4])); pa = sum(u * v for u, v in zip(ba, r[5]))
            ev.append({'c': r[1], 's': r[2], 'eb': (r[6] - pb) ** 2, 'ea': (r[6] - pa) ** 2, 'pa': pa})
        if not ev: return {'n_eval': 0}
        f0 = min(e['c'] for e in ev); blk = {}
        for e in ev: blk.setdefault((e['c'] - f0) // 12, []).append(e)
        keys = sorted(blk); h = len(keys) // 2
        IR = lambda es: (1 - sum(e['ea'] for e in es) / sum(e['eb'] for e in es)) if es and sum(e['eb'] for e in es) else None
        g = rng(20261120); boot = []
        for _ in range(10000):
            num = den = 0
            for _k in keys:
                for e in blk[keys[int(g() * len(keys))]]: num += e['eb'] - e['ea']; den += 1
            boot.append(num / den)
        complete_blocks = sum(1 for k in keys if sum(1 for s in complete if sum(1 for e in blk[k] if e['s'] == s) >= 10) >= 2)
        outv = {'n_eval': len(ev), 'IR': IR(ev), 'IR_halves': [IR([e for k in keys[:h] for e in blk[k]]), IR([e for k in keys[h:] for e in blk[k]])] if h else [None, None],
                'IR_per_lst': {s: IR([e for e in ev if e['s'] == s]) for s in complete if any(e['s'] == s for e in ev)},
                'ci95_mean_d_descriptive': [quantile(boot, 0.025), quantile(boot, 0.975)], 'blocks': len(keys), 'complete_blocks': complete_blocks}
        # amendment 005c: thinned non-overlapping targets, hourly series, circular block bootstrap (block 3 h)
        thin = [e for e in ev if (e['c'] - f0) % 12 == 0]
        hours = {}
        for e in thin: hours.setdefault(e['c'], []).append(e)
        hk = sorted(k for k, v in hours.items() if len(v) >= 2)
        dh = [sum(e['eb'] - e['ea'] for e in hours[k]) / len(hours[k]) for k in hk]
        tl = [e for k in hk for e in hours[k]]
        sens = {'hours': len(dh), 'IR_thin': IR(tl)}
        if len(dh) >= 3:
            g2 = rng(20261121); bs = []; nh = len(dh)
            for _ in range(10000):
                vals = []
                while len(vals) < nh:
                    st = int(g2() * nh); vals.extend(dh[(st + j) % nh] for j in range(3))
                bs.append(sum(vals[:nh]) / nh)
            hh = len(hk) // 2
            sens.update({'mean_dh': sum(dh) / nh, 'ci95_mean_dh': [quantile(bs, 0.025), quantile(bs, 0.975)],
                         'IR_thin_halves': [IR([e for k in hk[:hh] for e in hours[k]]), IR([e for k in hk[hh:] for e in hours[k]])]})
            sens['dependence_robust'] = (sens['IR_thin'] is not None and sens['IR_thin'] >= 0.10 and sens['ci95_mean_dh'][0] > 0
                                         and all(x is not None and x > 0 for x in sens['IR_thin_halves']))
        else:
            sens['dependence_robust'] = False
        outv['sensitivity_005c'] = sens
        outv['_ev'] = ev
        return outv
    disc, flow = evaluate('disc'), evaluate('flow')
    econ_pred = None
    if disc and disc.get('n_eval'):
        med = {s: econ[s]['1k']['median_rt_bps'] for s in complete}
        top = sorted(disc['_ev'], key=lambda e: -abs(e['pa']))[:max(1, len(disc['_ev']) // 10)]
        econ_pred = sum(abs(e['pa']) - med[e['s']] for e in top) / len(top)
    for v in (disc, flow):
        if v: v.pop('_ev', None)
    if len(complete) < 2: dec = 'STOP-DATA'
    elif stop_econ: dec = 'STOP-ECON'
    elif indep < 20 or len(per) < 2 or not disc or disc.get('complete_blocks', 0) < 16: dec = 'INCOMPLETE'
    else:
        ok = (disc['IR'] is not None and disc['IR'] >= 0.10 and disc['ci95_mean_d_descriptive'][0] > 0 and all(x is not None and x > 0 for x in disc['IR_halves'])
              and sum(1 for v in disc['IR_per_lst'].values() if v is not None and v > 0) >= 2 and econ_pred is not None and econ_pred > 0)
        dec = 'SUPPORTED' if ok else 'NOT SUPPORTED'
    qual = None
    if dec == 'SUPPORTED' and not (disc['sensitivity_005c'].get('dependence_robust')):
        qual = 'NOT DEPENDENCE-ROBUST (amendment 005c)'
    report.update({'evaluation_disc_1k_60m': disc, 'evaluation_flow_60m': flow, 'econ_top_decile_pred_minus_cost_bps': econ_pred,
                   'decision_005b': dec, 'qualifier_005c': qual})
    return finish(report, out_path)


def finish(report, out_path):
    s = json.dumps(report, indent=1, sort_keys=True, default=str)
    if out_path:
        with open(out_path, 'w') as f: f.write(s + '\n')
    print(s)


if __name__ == '__main__':
    main()
