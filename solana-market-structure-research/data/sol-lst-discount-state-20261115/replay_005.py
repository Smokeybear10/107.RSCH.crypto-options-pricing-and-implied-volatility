#!/usr/bin/env python3
"""Independent replay of protocol 005 decision quantities (stdlib only).

Written separately from analysis_005.py: different decoding (fixed offsets plus an index walk),
different pairing and an OLS by normal equations with Gauss-Jordan elimination.
usage: python3 -I replay_005.py <study_dir> <instance_id>
"""
import base64, bisect, gzip, json, math, os, sys, datetime

TOKEN = 'TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA'
STAKE = 'Stake11111111111111111111111111111111111111'
ALPHABET = '123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz'


def enc58(bs):
    x = int.from_bytes(bs, 'big'); out = []
    while x > 0:
        x, m = divmod(x, 58); out.append(ALPHABET[m])
    lead = len(bs) - len(bs.lstrip(b'\0'))
    return '1' * lead + ''.join(reversed(out))


def u64(b, o): return int.from_bytes(b[o:o + 8], 'little')


def pool_fields(b):
    f = {'reserve': enc58(b[130:162]), 'mint': enc58(b[162:194]), 'tprog': enc58(b[226:258]),
         'lam': u64(b, 258), 'sup': u64(b, 266), 'lue': u64(b, 274)}
    i = 282 + 48 + 16                      # after lockup and epoch_fee
    i += 1 + (16 if b[i] else 0)           # next_epoch_fee
    i += 1 + (32 if b[i] else 0)           # preferred deposit validator
    i += 1 + (32 if b[i] else 0)           # preferred withdraw validator
    i += 32                                # stake deposit + withdrawal fees
    i += 1 + (16 if b[i] else 0)           # next stake withdrawal fee
    i += 1                                 # stake referral fee
    i += 1 + (32 if b[i] else 0)           # sol deposit authority
    i += 16 + 1                            # sol deposit fee, sol referral fee
    f['swa_public'] = b[i] == 0
    i += 1 + (32 if b[i] else 0)           # sol withdraw authority
    f['swfee'] = (u64(b, i + 8), u64(b, i)); i += 16
    i += 1 + (16 if b[i] else 0)           # next sol withdrawal fee
    f['le_sup'] = u64(b, i); f['le_lam'] = u64(b, i + 8)
    return f


def read(study, inst):
    d = os.path.join(study, 'raw', inst); out = []
    for name in sorted(os.listdir(d)):
        if name.endswith('.ndjson.gz'):
            out.extend(json.loads(l) for l in gzip.open(os.path.join(d, name), 'rt') if l.strip())
    out.sort(key=lambda r: r['seq'])
    return out


def ok_json(r):
    if r['status'] != 200 or r['err']: return None
    try: return json.loads(r['text'])
    except ValueError: return None


def quantile(v, q):
    v = sorted(v); n = len(v)
    if n == 0: return None
    pos = q * (n - 1); lo = int(math.floor(pos)); hi = min(lo + 1, n - 1)
    return v[lo] + (v[hi] - v[lo]) * (pos - lo)


def rng(seed):
    s = [seed & 0xFFFFFFFF]
    def f():
        s[0] = (s[0] + 0x6D2B79F5) & 0xFFFFFFFF; a = s[0]
        t = ((a ^ (a >> 15)) * (1 | a)) & 0xFFFFFFFF
        t = ((t + (((t ^ (t >> 7)) * (61 | t)) & 0xFFFFFFFF)) & 0xFFFFFFFF) ^ t
        return ((t ^ (t >> 14)) & 0xFFFFFFFF) / 4294967296
    return f


def lstsq(X, y):
    p = len(X[0]); A = [[0.0] * (p + 1) for _ in range(p)]
    for row, t in zip(X, y):
        for a in range(p):
            ra = row[a]
            if ra == 0.0: continue
            Aa = A[a]
            for c in range(p): Aa[c] += ra * row[c]
            Aa[p] += ra * t
    diag = [A[j][j] for j in range(p)]
    piv = []; free = set(range(p))
    for col in range(p):
        if diag[col] <= 0 or abs(A[col][col]) < 1e-10 * max(diag[col], 1e-300):
            continue
        piv.append(col)
        pv = A[col][col]
        for r in range(p):
            if r != col and A[r][col] != 0.0:
                m = A[r][col] / pv
                for c in range(p + 1): A[r][c] -= m * A[col][c]
    beta = [0.0] * p
    for col in piv: beta[col] = A[col][p] / A[col][col]
    return beta


def main():
    study, inst = sys.argv[1], sys.argv[2]
    R = read(study, inst)
    conf = json.loads(next(r for r in R if r['label'] == 'config')['text']); cfg, sz = conf['cfg'], conf['sizes']
    U = cfg['universe']; syms = [u['sym'] for u in U]; nU = len(U)
    S10 = sz['S10'] / 1e9; S1 = sz['S1'] / 1e9
    # STATE
    epochs = [(r['seq'], r['send_ms'], ok_json(r)) for r in R if r['label'] == 'state_epoch']
    states = []; prev_slot = -1
    for r in R:
        if r['label'] != 'state_gma': continue
        j = ok_json(r)
        if not j or 'result' not in j: continue
        vals = j['result']['value']; slot = j['result']['context']['slot']
        if len(vals) != 3 * nU or None in vals: continue
        P = [pool_fields(base64.b64decode(vals[i]['data'][0])) for i in range(nU)]
        M = [u64(base64.b64decode(vals[nU + i]['data'][0]), 36) for i in range(nU)]
        good = all(vals[i]['owner'] == U[i]['owner'] and vals[nU + i]['owner'] == TOKEN and vals[2 * nU + i]['owner'] == STAKE
                   and P[i]['mint'] == U[i]['mint'] and P[i]['tprog'] == TOKEN and P[i]['reserve'] == U[i]['reserve'] and M[i] == P[i]['sup']
                   for i in range(nU))
        if not good or slot <= prev_slot: continue
        prev_slot = slot
        e = next((x for x in epochs if x[0] > r['seq']), None)
        ej = e[2] if e and e[1] - r['recv_ms'] < 30000 else None
        ep = ej['result'] if ej and 'result' in ej else None
        rec = {'t': r['recv_ms'], 'phi': ep['slotIndex'] / ep['slotsInEpoch'] if ep else None, 'L': {}}
        for i, s in enumerate(syms):
            f = P[i]
            rec['L'][s] = {'ok': ep is not None and f['lue'] == ep['epoch'], 'R': f['lam'] / f['sup'], 'Rp': f['le_lam'] / f['le_sup'],
                           'sup': f['sup'], 'tvl': f['lam'] / 1e9, 'res': vals[2 * nU + i]['lamports'] / 1e9}
        states.append(rec)
    T = [s['t'] for s in states]
    # QUOTES
    q = {}
    for r in R:
        if r['stream'] != 'jup': continue
        j = ok_json(r); m = r['meta']
        try: good = j is not None and int(j['outAmount']) > 0 and j['inAmount'] == str(m['amount']) and j.get('contextSlot') is not None
        except (KeyError, TypeError, ValueError): good = False
        if good: q[(m['cyc'], m['lst'], m['sz'], m['dir'])] = (r['send_ms'], int(j['inAmount']), int(j['outAmount']))
    obs = {}
    for (c, s, k, d), (ts, ain, aout) in q.items():
        if d != 'sell': continue
        b = q.get((c, s, k, 'buy'))
        if b is None or abs(b[0] - ts) > 60000: continue
        first = min(b[0], ts); i = bisect.bisect_right(T, first) - 1
        if i < 0 or first - T[i] > 120000: continue
        L = states[i]['L'][s]
        if not L['ok'] or states[i]['phi'] is None: continue
        bid = (aout / (ain * L['R']) - 1) * 1e4; ask = (b[1] / (b[2] * L['R']) - 1) * 1e4
        y = L['R'] / L['Rp'] - 1
        obs[(c, s, k)] = {'rt': ask - bid, 'ms': (bid + ask) / 2 - 1e4 * y * states[i]['phi']}
    off = cfg['quote_offset_ms']; per = cfg['quote_period_ms']
    first_c = math.floor((cfg['start_ms'] - off) / per) + 1
    sched = [c for c in range(first_c, first_c + 400) if c * per + off < cfg['end_ms']]
    def near(t):
        i = bisect.bisect_left(T, t); cands = [k for k in (i - 1, i) if 0 <= k < len(T) and abs(T[k] - t) <= 90000]
        return min(cands, key=lambda k: (abs(T[k] - t), T[k])) if cands else None
    # completeness
    k0 = math.floor((cfg['start_ms'] - cfg['state_offset_ms']) / cfg['state_period_ms']) + 1
    n_state_sched = sum(1 for k in range(k0, k0 + 2000) if k * cfg['state_period_ms'] + cfg['state_offset_ms'] < cfg['end_ms'])
    comp = []
    for s in syms:
        valid = [c for c in sched if (c, s, 1) in obs]
        marks = [sched[0] - 1] + valid + [sched[-1] + 1]
        gap = max((b - a - 1) * 5 for a, b in zip(marks, marks[1:]))
        stv = sum(1 for x in states if x['L'][s]['ok'])
        if len(valid) / len(sched) >= 0.9 and gap <= 30 and stv / n_state_sched >= 0.95: comp.append(s)
    # STOP-ECON
    econ = {}
    for s in syms:
        for k in (1, 10):
            mv = [abs(obs[(c + 12, s, k)]['ms'] - obs[(c, s, k)]['ms']) for c in sched if (c, s, k) in obs and (c + 12, s, k) in obs]
            rts = [v['rt'] for kk, v in obs.items() if kk[1] == s and kk[2] == k]
            econ[(s, k)] = (quantile(mv, 0.9), quantile(rts, 0.5))
    stop_econ = bool(comp) and all(econ[(s, k)][0] is None or econ[(s, k)][1] is None or econ[(s, k)][0] < econ[(s, k)][1] for s in comp for k in (1, 10))
    # DEX
    pools = {}; trades = {}
    for p in cfg['dex_pools']: pools.setdefault(p['lst'], []).append(p['id'])
    cov = {}
    mints = {u['sym']: u['mint'] for u in U}
    seen_polls = {}
    for r in R:
        if r['stream'] != 'gt': continue
        j = ok_json(r)
        if not j or 'data' not in j: continue
        m = r['meta']; times = []
        for x in j['data']:
            a = x['attributes']; t = int(datetime.datetime.fromisoformat(a['block_timestamp'].replace('Z', '+00:00')).timestamp() * 1000); times.append(t)
            sign = float(a['from_token_amount']) if a['from_token_address'] == mints[m['lst']] else (-float(a['to_token_amount']) if a['to_token_address'] == mints[m['lst']] else None)
            if sign is not None: trades[x['id']] = (m['lst'], t, sign)
        lo = (min(times) if len(times) >= 300 else r['recv_ms'] - 86400000)
        hi = max(times) if times else r['recv_ms']
        cov.setdefault(m['pool'], []).append([lo, hi])
    for pid in cov:
        iv = sorted(cov[pid]); mer = [iv[0]]
        for a, b in iv[1:]:
            if a <= mer[-1][1]: mer[-1][1] = max(mer[-1][1], b)
            else: mer.append([a, b])
        cov[pid] = mer
    dex_on = any(r['stream'] == 'gt' for r in R)
    # rows
    rows = {}
    for c in sorted({kk[0] for kk in obs}):
        tc = c * per + off
        for s in comp:
            i0, i1 = near(tc), near(tc - 3600000)
            row = {'o1': obs.get((c, s, 1)), 'o10': obs.get((c, s, 10))}
            if i0 is not None and states[i0]['L'][s]['ok']:
                L0 = states[i0]['L'][s]
                row.update(R=L0['R'], tvl=L0['tvl'], res=L0['res'], sup=L0['sup'], rc=math.log(1 + L0['res'] / S10), t=tc)
                if i1 is not None and states[i1]['L'][s]['ok']:
                    row['F'] = (L0['sup'] - states[i1]['L'][s]['sup']) * L0['R'] / 1e9; row['f'] = 1e4 * row['F'] / L0['tvl']
                if dex_on and all(any(a <= tc - 3600000 and tc <= b for a, b in cov.get(pid, [])) for pid in pools.get(s, [])):
                    row['D'] = sum(sg for (ls, t, sg) in trades.values() if ls == s and tc - 3600000 < t <= tc) * L0['R']; row['d'] = 1e4 * row['D'] / L0['tvl']
                if 'F' in row and ('D' in row or not dex_on):
                    row['SP'] = max(-row['F'], row['D']) if dex_on else -row['F']; row['rs'] = row['SP'] / (L0['res'] + S10)
            rows[(c, s)] = row
    # episodes
    starts = []
    for s in comp:
        last = -10 ** 18
        for c in sorted(c for (c, ss) in rows if ss == s):
            r = rows[(c, s)]
            if 'SP' in r and r['SP'] >= max(S10, r['res']) and r['t'] - last >= 10800000:
                starts.append((r['t'], s)); last = r['t']
    starts.sort(); indep = 0; lc = None
    for t, s in starts:
        if lc is None or t - lc >= 3600000: indep += 1; lc = t
    # primary evaluation
    def dataset(key, h, target):
        D = []
        for (c, s), r in rows.items():
            o, o_prev, o_next = r.get(key), rows.get((c - 12, s), {}).get(key), rows.get((c + h, s), {}).get(key)
            if target == 'disc':
                if not (o and o_next): continue
                yv = o_next['ms'] - o['ms']
            else:
                rn = rows.get((c + h, s))
                if 'sup' not in r or not rn or 'sup' not in rn: continue
                yv = 1e4 * (rn['sup'] - r['sup']) * r['R'] / 1e9 / r['tvl']
            if not o or (target == 'disc' and not o_prev) or 'f' not in r or 'rs' not in r or (dex_on and 'd' not in r): continue
            dmv = o['ms'] - o_prev['ms'] if o_prev else None
            fe = [1.0 if s == x else 0.0 for x in comp]
            extra = [r['d']] if dex_on else []
            if target == 'disc': base = fe + [o['ms'], dmv, r['f']] + extra
            else: base = fe + [r['f']] + extra + [o['ms']]
            D.append((c, s, base, base + [r['rc'], r['rs']], yv))
        return D
    out = {'complete': comp, 'stop_econ': stop_econ, 'econ': {'%s_%dk' % kk: v for kk, v in econ.items()},
           'episodes_independent': indep, 'episode_lsts': sorted({s for _, s in starts})}
    for name, key, h, tgt in (('disc_1k_60m', 'o1', 12, 'disc'), ('flow_60m', 'o1', 12, 'flow')):
        D = dataset(key, h, tgt)
        if not D: out[name] = None; continue
        c0 = min(c for (c, s) in rows)
        ev = []
        for t in sorted({d[0] for d in D if d[0] >= c0 + 48}):
            tr = [d for d in D if d[0] + h <= t]; te = [d for d in D if d[0] == t]
            if len(tr) < len(D[0][3]) + 10 or not te: continue
            bB = lstsq([d[2] for d in tr], [d[4] for d in tr]); bA = lstsq([d[3] for d in tr], [d[4] for d in tr])
            for d in te:
                eb = (d[4] - sum(a * b for a, b in zip(bB, d[2]))) ** 2; ea = (d[4] - sum(a * b for a, b in zip(bA, d[3]))) ** 2
                ev.append((t, d[1], eb, ea))
        if not ev: out[name] = None; continue
        f0 = min(e[0] for e in ev); blk = {}
        for e in ev: blk.setdefault((e[0] - f0) // 12, []).append(e)
        keys = sorted(blk); g = rng(20261120); bs = []
        for _ in range(10000):
            num = den = 0
            for _k in keys:
                for e in blk[keys[int(g() * len(keys))]]: num += e[2] - e[3]; den += 1
            bs.append(num / den)
        IR = 1 - sum(e[3] for e in ev) / sum(e[2] for e in ev)
        full = sum(1 for k in keys if sum(1 for s in comp if sum(1 for e in blk[k] if e[1] == s) >= 10) >= 2)
        out[name] = {'n': len(ev), 'IR': IR, 'ci95': [quantile(bs, 0.025), quantile(bs, 0.975)], 'blocks': len(keys), 'complete_blocks': full}
    print(json.dumps(out, indent=1, sort_keys=True, default=str))


if __name__ == '__main__':
    main()
