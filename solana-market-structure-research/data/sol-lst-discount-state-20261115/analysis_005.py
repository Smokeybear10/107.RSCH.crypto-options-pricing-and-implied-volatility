#!/usr/bin/env python3
"""Protocol 005 analysis (stdlib only, portable).

usage: python3 -I analysis_005.py <study_dir> <instance_id> [--out <json>]
Reads raw/<instance_id>/seg-*.ndjson.gz, validates per protocol-005.md sections 7-11 and prints
the decision. Every number is computed from the raw public responses; nothing is filled in.
"""
import base64, gzip, glob, json, math, os, struct, sys

TOKENKEG = 'TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA'
STAKE = 'Stake11111111111111111111111111111111111111'
SOL_MINT = 'So11111111111111111111111111111111111111112'
B58 = '123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz'
H_MS = 3600000
CYC_MS = 300000


def b58(b):
    n = int.from_bytes(b, 'big'); s = ''
    while n:
        n, r = divmod(n, 58); s = B58[r] + s
    for c in b:
        if c == 0: s = '1' + s
        else: break
    return s


def parse_pool(raw):
    o = [0]
    def take(n):
        v = raw[o[0]:o[0] + n]; o[0] += n
        if len(v) != n: raise ValueError('short pool account')
        return v
    u8 = lambda: take(1)[0]
    u64 = lambda: struct.unpack('<Q', take(8))[0]
    pk = lambda: b58(take(32))
    fee = lambda: (lambda den, num: (num, den))(u64(), u64())
    def fut():
        t = u8(); return None if t == 0 else (t, fee())
    def opk():
        t = u8(); return None if t == 0 else pk()
    d = {'account_type': u8()}
    pk(); pk(); pk(); u8()
    d['validator_list'] = pk(); d['reserve_stake'] = pk(); d['pool_mint'] = pk(); pk(); d['token_program'] = pk()
    d['total_lamports'] = u64(); d['pool_token_supply'] = u64(); d['last_update_epoch'] = u64()
    take(8); u64(); pk()
    d['epoch_fee'] = fee(); fut(); opk(); opk()
    fee(); d['stake_withdrawal_fee'] = fee(); fut(); u8(); opk(); fee(); u8()
    d['sol_withdraw_authority'] = opk(); d['sol_withdrawal_fee'] = fee(); fut()
    d['le_supply'] = u64(); d['le_lamports'] = u64()
    return d


def load(study, inst):
    recs = []
    for fn in sorted(glob.glob(os.path.join(study, 'raw', inst, 'seg-*.ndjson.gz'))):
        with gzip.open(fn, 'rt', encoding='utf-8') as f:
            for line in f:
                if line.strip(): recs.append(json.loads(line))
    recs.sort(key=lambda r: r['seq'])
    seqs = [r['seq'] for r in recs]
    if len(set(seqs)) != len(seqs): raise ValueError('duplicate seq')
    cfgrec = [r for r in recs if r['stream'] == 'cfg' and r['label'] == 'config']
    if len(cfgrec) != 1: raise ValueError('config record missing')
    c = json.loads(cfgrec[0]['text'])
    return recs, c['cfg'], c['sizes']


def jparse(r):
    if r['status'] != 200 or r['err']: return None
    try: return json.loads(r['text'])
    except Exception: return None


def states(recs, cfg):
    """Validated STATE samples (section 7). Returns list of dicts (valid ones) and audit counts."""
    U = cfg['universe']; n = len(U)
    gma = [r for r in recs if r['label'] == 'state_gma']
    ep = [r for r in recs if r['label'] == 'state_epoch']
    epi = 0; out = []; audit = {'scheduled': None, 'records': len(gma), 'http_or_rpc_error': 0, 'null_account': 0,
                               'owner_mismatch': 0, 'mint_or_program_mismatch': 0, 'reserve_mismatch': 0,
                               'supply_mismatch': 0, 'slot_not_increasing': 0, 'decode_error': 0, 'valid': 0}
    last_slot = None
    for g in gma:
        while epi < len(ep) and ep[epi]['seq'] < g['seq']: epi += 1
        e = ep[epi] if epi < len(ep) and ep[epi]['send_ms'] - g['recv_ms'] < 30000 else None
        j = jparse(g)
        if not j or 'result' not in j: audit['http_or_rpc_error'] += 1; continue
        v = j['result']['value']; slot = j['result']['context']['slot']
        if len(v) != 3 * n or any(x is None for x in v): audit['null_account'] += 1; continue
        try:
            pools = [parse_pool(base64.b64decode(v[i]['data'][0])) for i in range(n)]
            supplies = [struct.unpack('<Q', base64.b64decode(v[n + i]['data'][0])[36:44])[0] for i in range(n)]
        except Exception:
            audit['decode_error'] += 1; continue
        if any(v[i]['owner'] != U[i]['owner'] for i in range(n)) or any(v[n + i]['owner'] != TOKENKEG for i in range(n)) \
                or any(v[2 * n + i]['owner'] != STAKE for i in range(n)):
            audit['owner_mismatch'] += 1; continue
        if any(pools[i]['pool_mint'] != U[i]['mint'] or pools[i]['token_program'] != TOKENKEG for i in range(n)):
            audit['mint_or_program_mismatch'] += 1; continue
        if any(pools[i]['reserve_stake'] != U[i]['reserve'] for i in range(n)):
            audit['reserve_mismatch'] += 1; continue
        if any(supplies[i] != pools[i]['pool_token_supply'] for i in range(n)):
            audit['supply_mismatch'] += 1; continue
        if last_slot is not None and slot <= last_slot:
            audit['slot_not_increasing'] += 1; continue
        last_slot = slot
        ej = jparse(e) if e else None
        epoch = phi = None
        if ej and 'result' in ej:
            epoch = ej['result']['epoch']; phi = ej['result']['slotIndex'] / ej['result']['slotsInEpoch']
        s = {'t': g['recv_ms'], 'send': g['send_ms'], 'slot': slot, 'epoch': epoch, 'phi': phi, 'lst': {}}
        for i, u in enumerate(U):
            p = pools[i]
            stale = epoch is None or p['last_update_epoch'] != epoch
            R = p['total_lamports'] / p['pool_token_supply']
            Rp = p['le_lamports'] / p['le_supply'] if p['le_supply'] else None
            s['lst'][u['sym']] = {'stale': stale, 'R': R, 'y': (R / Rp - 1) if Rp else None, 'supply': p['pool_token_supply'],
                                  'tvl': p['total_lamports'] / 1e9, 'res': v[2 * n + i]['lamports'] / 1e9,
                                  'solwd_fee_bps': 1e4 * p['sol_withdrawal_fee'][0] / p['sol_withdrawal_fee'][1] if p['sol_withdrawal_fee'][1] else None,
                                  'sol_wd_public': p['sol_withdraw_authority'] is None}
        out.append(s); audit['valid'] += 1
    return out, audit


def scheduled_marks(start, end, period, offset):
    k = math.floor((start - offset) / period) + 1; t = k * period + offset; out = []
    while t < end:
        out.append(t); t += period
    return out


def quotes(recs, cfg, sizes, st):
    """Valid (bid, ask) pairs per (cycle, lst, size) with redemption-relative values in bps."""
    by = {}; audit = {'records': 0, 'invalid': 0, 'http429': 0}
    routes = {}
    for r in recs:
        if r['stream'] != 'jup': continue
        audit['records'] += 1
        if r['status'] == 429: audit['http429'] += 1
        m = r['meta']; j = jparse(r); ok = False
        if j and isinstance(j, dict):
            try:
                ok = int(j['outAmount']) > 0 and str(j['inAmount']) == str(m['amount']) and j.get('contextSlot') is not None
            except Exception: ok = False
        if not ok: audit['invalid'] += 1; continue
        labels = '+'.join((h.get('swapInfo') or {}).get('label', '?') for h in j.get('routePlan') or [])
        routes[labels] = routes.get(labels, 0) + 1
        by[(m['cyc'], m['lst'], m['sz'], m['dir'])] = {'send': r['send_ms'], 'recv': r['recv_ms'], 'in': int(j['inAmount']),
                                                      'out': int(j['outAmount']), 'ctx': j['contextSlot'], 'lat': r['recv_ms'] - r['send_ms']}
    st_t = [s['t'] for s in st]
    import bisect
    pairs = {}
    for (cyc, lst, sz, d), b in list(by.items()):
        if d != 'buy': continue
        s_ = by.get((cyc, lst, sz, 'sell'))
        if not s_ or abs(s_['send'] - b['send']) > 60000: continue
        first = min(b['send'], s_['send'])
        i = bisect.bisect_right(st_t, first) - 1
        if i < 0 or first - st_t[i] > 120000: continue
        L = st[i]['lst'][lst]
        if L['stale'] or st[i]['phi'] is None or L['y'] is None: continue
        R = L['R']
        bid = 1e4 * (s_['out'] / (s_['in'] * R) - 1)
        ask = 1e4 * (b['in'] / (b['out'] * R) - 1)
        mid = (bid + ask) / 2
        pairs[(cyc, lst, sz)] = {'bid': bid, 'ask': ask, 'mid': mid, 'rt': ask - bid, 'mstar': mid - 1e4 * L['y'] * st[i]['phi'],
                                 'state_i': i, 'lat_buy': b['lat'], 'lat_sell': s_['lat']}
    return pairs, audit, routes


def nearest_state(st_t, t, tol=90000):
    import bisect
    i = bisect.bisect_left(st_t, t); best = None
    for k in (i - 1, i):
        if 0 <= k < len(st_t):
            d = abs(st_t[k] - t)
            if d <= tol and (best is None or d < best[0] or (d == best[0] and st_t[k] < st_t[best[1]])): best = (d, k)
    return None if best is None else best[1]


def dex(recs, cfg):
    """Deduplicated GeckoTerminal trades and per-pool coverage intervals."""
    U = {u['sym']: u for u in cfg['universe']}
    trades = {}; cover = {}; audit = {'polls': 0, 'bad': 0, 'gaps': 0}
    polls = {}
    for r in recs:
        if r['stream'] != 'gt': continue
        audit['polls'] += 1
        m = r['meta']; j = jparse(r)
        if not j or 'data' not in j: audit['bad'] += 1; continue
        mint = U[m['lst']]['mint']; ts = []
        for x in j['data']:
            a = x['attributes']
            t = parse_iso(a['block_timestamp']); ts.append(t)
            if a['from_token_address'] == mint: signed = float(a['from_token_amount'])
            elif a['to_token_address'] == mint: signed = -float(a['to_token_amount'])
            else: continue
            trades[x['id']] = (m['lst'], m['pool'], t, signed)
        if ts:
            lo = min(ts) if len(ts) >= 300 else r['recv_ms'] - 24 * H_MS
            polls.setdefault(m['pool'], []).append((r['recv_ms'], lo, max(ts)))
        else:
            polls.setdefault(m['pool'], []).append((r['recv_ms'], r['recv_ms'] - 24 * H_MS, r['recv_ms']))
    for pool, ps in polls.items():
        ps.sort(); iv = []
        for k, (rv, lo, hi) in enumerate(ps):
            if k and lo > ps[k - 1][2]: audit['gaps'] += 1
            iv.append((lo, hi))
        cover[pool] = merge(iv)
    return trades, cover, audit


def parse_iso(s):
    import datetime
    return int(datetime.datetime.fromisoformat(s.replace('Z', '+00:00')).timestamp() * 1000)


def merge(iv):
    iv = sorted(iv); out = []
    for lo, hi in iv:
        if out and lo <= out[-1][1]: out[-1] = (out[-1][0], max(out[-1][1], hi))
        else: out.append((lo, hi))
    return out


def covered(cover, lo, hi):
    return any(a <= lo and hi <= b for a, b in cover)


def mulberry32(seed):
    a = seed & 0xFFFFFFFF
    def nxt():
        nonlocal a
        a = (a + 0x6D2B79F5) & 0xFFFFFFFF
        t = ((a ^ (a >> 15)) * (1 | a)) & 0xFFFFFFFF
        t = ((t + (((t ^ (t >> 7)) * (61 | t)) & 0xFFFFFFFF)) & 0xFFFFFFFF) ^ t
        return ((t ^ (t >> 14)) & 0xFFFFFFFF) / 4294967296
    return nxt


def ols(X, y):
    """Least squares via modified Gram-Schmidt with dependent-column dropping. Returns (beta, kept)."""
    n = len(X); p = len(X[0]) if n else 0
    cols = [[X[i][j] for i in range(n)] for j in range(p)]
    Q = []; Rm = {}; kept = []
    for j in range(p):
        v = cols[j][:]; nrm0 = math.sqrt(sum(x * x for x in v))
        if nrm0 == 0: continue
        r = []
        for qi, q in enumerate(Q):
            c = sum(a * b for a, b in zip(q, v)); r.append(c)
            v = [a - c * b for a, b in zip(v, q)]
        nrm = math.sqrt(sum(x * x for x in v))
        if nrm < 1e-7 * nrm0: continue
        Q.append([x / nrm for x in v]); Rm[len(kept)] = r + [nrm]; kept.append(j)
    k = len(kept)
    qty = [sum(q[i] * y[i] for i in range(n)) for q in Q]
    b = [0.0] * k
    for i in range(k - 1, -1, -1):
        row = Rm[i]; s = qty[i]
        for jj in range(i + 1, k):
            s -= Rm[jj][i] * b[jj]
        b[i] = s / row[i]
    beta = [0.0] * p
    for idx, j in enumerate(kept): beta[j] = b[idx]
    return beta, kept


def pct(xs, q):
    xs = sorted(xs)
    if not xs: return None
    k = (len(xs) - 1) * q; f = math.floor(k); c = math.ceil(k)
    return xs[f] if f == c else xs[f] + (xs[c] - xs[f]) * (k - f)


def median(xs): return pct(xs, 0.5)


def build(recs, cfg, sizes, st, pairs, trades, cover, dex_ok):
    """Per (cycle, lst) feature rows following section 8."""
    U = [u['sym'] for u in cfg['universe']]
    st_t = [s['t'] for s in st]
    S10_SOL = sizes['S10'] / 1e9
    pools_of = {}
    for p in cfg['dex_pools']: pools_of.setdefault(p['lst'], []).append(p['id'])
    tr_by = {}
    for (lst, pool, t, sg) in trades.values(): tr_by.setdefault(lst, []).append((t, sg))
    for v in tr_by.values(): v.sort()
    cycles = sorted({k[0] for k in pairs})
    rows = {}
    for cyc in cycles:
        tc = cyc * CYC_MS + cfg['quote_offset_ms']
        for lst in U:
            p1 = pairs.get((cyc, lst, 1)); p10 = pairs.get((cyc, lst, 10))
            row = {'cyc': cyc, 't': tc, 'lst': lst, 'p1': p1, 'p10': p10}
            i0 = nearest_state(st_t, tc); i1 = nearest_state(st_t, tc - H_MS)
            L0 = st[i0]['lst'][lst] if i0 is not None else None
            L1 = st[i1]['lst'][lst] if i1 is not None else None
            if L0 and not L0['stale']:
                row['R'] = L0['R']; row['tvl'] = L0['tvl']; row['res'] = L0['res']; row['supply'] = L0['supply']
                row['solwd_fee_bps'] = L0['solwd_fee_bps']; row['sol_wd_public'] = L0['sol_wd_public']
                if L1 and not L1['stale']:
                    F60 = (L0['supply'] - L1['supply']) * L0['R'] / 1e9
                    row['F60'] = F60; row['f60'] = 1e4 * F60 / L0['tvl']
                if dex_ok:
                    lo, hi = tc - H_MS, tc
                    if all(covered(cover.get(pid, []), lo, hi) for pid in pools_of.get(lst, [])):
                        D = sum(sg for (t, sg) in tr_by.get(lst, []) if lo < t <= hi) * L0['R']
                        row['D60'] = D; row['d60'] = 1e4 * D / L0['tvl']
                if 'F60' in row and (('D60' in row) or not dex_ok):
                    SP = max(-row['F60'], row['D60']) if dex_ok else -row['F60']
                    row['SP'] = SP; row['rs'] = SP / (L0['res'] + S10_SOL)
                row['rc'] = math.log(1 + L0['res'] / S10_SOL)
            rows[(cyc, lst)] = row
    return rows, cycles


def targets(rows, h_cyc, size_key='p1'):
    out = {}
    for (cyc, lst), r in rows.items():
        r2 = rows.get((cyc + h_cyc, lst))
        if r[size_key] and r2 and r2[size_key]:
            out[(cyc, lst)] = r2[size_key]['mstar'] - r[size_key]['mstar']
    return out


def flow_targets(rows, h_cyc):
    out = {}
    for (cyc, lst), r in rows.items():
        r2 = rows.get((cyc + h_cyc, lst))
        if 'supply' in r and r2 and 'supply' in r2:
            out[(cyc, lst)] = 1e4 * (r2['supply'] - r['supply']) * r['R'] / 1e9 / r['tvl']
    return out


def evaluate(rows, cycles, U, tgt, h_cyc, base_feats, aug_feats, burn_cyc, seed, size_key='p1'):
    """Sequential OOS evaluation (section 9)."""
    def feat(r, name):
        if name == 'mstar': return r[size_key]['mstar'] if r[size_key] else None
        if name == 'dmstar':
            return None
        return r.get(name)
    keys = sorted(tgt.keys())
    # recent change of m* over (t-60, t]
    dm = {}
    for (cyc, lst), r in rows.items():
        r0 = rows.get((cyc - 12, lst))
        if r[size_key] and r0 and r0[size_key]: dm[(cyc, lst)] = r[size_key]['mstar'] - r0[size_key]['mstar']
    def xrow(k, feats):
        r = rows[k]; x = [1.0 if r['lst'] == u else 0.0 for u in U]
        for f in feats:
            v = dm.get(k) if f == 'dmstar' else feat(r, f)
            if v is None: return None
            x.append(v)
        return x
    obs = []
    for k in keys:
        xa = xrow(k, aug_feats)
        if xa is None: continue
        xb = xrow(k, base_feats)
        obs.append((k[0], k[1], xb, xa, tgt[k]))
    if not obs: return {'n_eval': 0}
    c0 = min(cycles)
    eval_cycles = sorted({o[0] for o in obs if o[0] >= c0 + burn_cyc})
    res = []; drops = {}
    for t in eval_cycles:
        train = [o for o in obs if o[0] + h_cyc <= t]
        test = [o for o in obs if o[0] == t]
        if len(train) < len(aug_feats) + len(U) + 10 or not test: continue
        bB, kB = ols([o[2] for o in train], [o[4] for o in train])
        bA, kA = ols([o[3] for o in train], [o[4] for o in train])
        dB = tuple(j for j in range(len(train[0][2])) if j not in kB); dA = tuple(j for j in range(len(train[0][3])) if j not in kA)
        drops[(dB, dA)] = drops.get((dB, dA), 0) + 1
        for o in test:
            pb = sum(a * b for a, b in zip(bB, o[2])); pa = sum(a * b for a, b in zip(bA, o[3]))
            res.append({'cyc': t, 'lst': o[1], 'y': o[4], 'pb': pb, 'pa': pa, 'eb': (o[4] - pb) ** 2, 'ea': (o[4] - pa) ** 2})
    if not res: return {'n_eval': 0}
    first_eval = min(r['cyc'] for r in res)
    for r in res: r['blk'] = (r['cyc'] - first_eval) // 12
    def ir(rs):
        sb = sum(r['eb'] for r in rs); sa = sum(r['ea'] for r in rs)
        return None if sb == 0 else 1 - sa / sb
    blocks = sorted({r['blk'] for r in res})
    by_blk = {b: [r for r in res if r['blk'] == b] for b in blocks}
    h = len(blocks) // 2
    halves = [ir([r for b in blocks[:h] for r in by_blk[b]]), ir([r for b in blocks[h:] for r in by_blk[b]])] if h else [None, None]
    rnd = mulberry32(seed); boots = []
    for _ in range(10000):
        sd = 0.0; sn = 0
        for _b in blocks:
            bb = blocks[int(rnd() * len(blocks))]
            for r in by_blk[bb]: sd += r['eb'] - r['ea']; sn += 1
        boots.append(sd / sn if sn else 0.0)
    mean_d = sum(r['eb'] - r['ea'] for r in res) / len(res)
    per_lst = {u: ir([r for r in res if r['lst'] == u]) for u in U if any(r['lst'] == u for r in res)}
    blk_complete = 0
    for b in blocks:
        cnt = {}
        for r in by_blk[b]: cnt[r['lst']] = cnt.get(r['lst'], 0) + 1
        if sum(1 for v in cnt.values() if v >= 10) >= 2: blk_complete += 1
    return {'n_eval': len(res), 'n_eval_cycles': len({r['cyc'] for r in res}), 'n_blocks': len(blocks), 'complete_blocks': blk_complete,
            'IR': ir(res), 'IR_halves': halves, 'IR_per_lst': per_lst, 'mean_d': mean_d,
            'ci95_mean_d': [pct(boots, 0.025), pct(boots, 0.975)], 'drops': {str(k): v for k, v in drops.items()},
            '_res': res}


def episodes(rows, cycles, U, S10_SOL):
    starts = []; per = {}
    for lst in U:
        last = None
        for cyc in cycles:
            r = rows.get((cyc, lst))
            if not r or 'SP' not in r or 'res' not in r: continue
            if r['SP'] >= max(S10_SOL, r['res']) and (last is None or r['t'] - last >= 3 * H_MS):
                starts.append((r['t'], lst)); last = r['t']; per[lst] = per.get(lst, 0) + 1
    starts.sort(); n = 0; lastc = None
    for t, lst in starts:
        if lastc is None or t - lastc >= H_MS: n += 1; lastc = t
    return {'independent': n, 'per_lst': per, 'raw_starts': len(starts)}


def main():
    study, inst = sys.argv[1], sys.argv[2]
    outp = sys.argv[sys.argv.index('--out') + 1] if '--out' in sys.argv else None
    recs, cfg, sizes = load(study, inst)
    U = [u['sym'] for u in cfg['universe']]
    st, st_audit = states(recs, cfg)
    sched_state = scheduled_marks(cfg['start_ms'], cfg['end_ms'], cfg['state_period_ms'], cfg['state_offset_ms'])
    sched_q = scheduled_marks(cfg['start_ms'], cfg['end_ms'], cfg['quote_period_ms'], cfg['quote_offset_ms'])
    st_audit['scheduled'] = len(sched_state)
    pairs, q_audit, routes = quotes(recs, cfg, sizes, st)
    trades, cover, d_audit = dex(recs, cfg)
    dex_ok = cfg.get('dex_enabled', True) and d_audit['polls'] > 0
    rows, cycles = build(recs, cfg, sizes, st, pairs, trades, cover, dex_ok)
    S10_SOL = sizes['S10'] / 1e9
    sched_cycles = [round((t - cfg['quote_offset_ms']) / CYC_MS) for t in sched_q]
    # completeness (10.1)
    comp = {}
    for lst in U:
        v = [c for c in sched_cycles if (c, lst, 1) in pairs]
        gaps = []
        prev = sched_cycles[0] - 1 if sched_cycles else None
        for c in v + ([sched_cycles[-1] + 1] if sched_cycles else []):
            gaps.append((c - prev - 1) * 5); prev = c
        st_ok = sum(1 for s in st if not s['lst'][lst]['stale'])
        comp[lst] = {'quote_cycles_valid': len(v), 'quote_cycles_sched': len(sched_cycles), 'quote_frac': len(v) / len(sched_cycles) if sched_cycles else 0,
                     'max_gap_min': max(gaps) if gaps else None, 'state_valid': st_ok, 'state_sched': len(sched_state),
                     'state_frac': st_ok / len(sched_state) if sched_state else 0}
        comp[lst]['complete'] = comp[lst]['quote_frac'] >= 0.90 and (comp[lst]['max_gap_min'] or 0) <= 30 and comp[lst]['state_frac'] >= 0.95
    complete = [u for u in U if comp[u]['complete']]
    # economic relevance (10.2)
    econ = {}
    for lst in U:
        e = {}
        for sz, key in ((1, 'p1'), (10, 'p10')):
            tg = targets({k: v for k, v in rows.items() if k[1] == lst}, 12, key)
            rts = [pairs[k]['rt'] for k in pairs if k[1] == lst and k[2] == sz]
            p90 = pct([abs(x) for x in tg.values()], 0.9); mrt = median(rts)
            e[str(sz) + 'k'] = {'n_targets': len(tg), 'p90_abs_move_bps': p90, 'median_rt_bps': mrt,
                               'moves_exceed_cost': (p90 is not None and mrt is not None and p90 >= mrt)}
        econ[lst] = e
    stop_econ = bool(complete) and all(not econ[l]['1k']['moves_exceed_cost'] and not econ[l]['10k']['moves_exceed_cost'] for l in complete)
    # models (section 9) on complete LSTs
    rows_c = {k: v for k, v in rows.items() if k[1] in complete}
    base_d = ['mstar', 'dmstar', 'f60'] + (['d60'] if dex_ok else [])
    aug_d = base_d + ['rc', 'rs']
    base_f = ['f60'] + (['d60'] if dex_ok else []) + ['mstar']
    aug_f = base_f + ['rc', 'rs']
    ev = {}
    for name, tg, bf, af, h, key in (
            ('disc_1k_60m', targets(rows_c, 12, 'p1'), base_d, aug_d, 12, 'p1'),
            ('flow_60m', flow_targets(rows_c, 12), base_f, aug_f, 12, 'p1'),
            ('disc_10k_60m', targets(rows_c, 12, 'p10'), base_d, aug_d, 12, 'p10'),
            ('disc_1k_30m', targets(rows_c, 6, 'p1'), base_d, aug_d, 6, 'p1'),
            ('disc_1k_180m', targets(rows_c, 36, 'p1'), base_d, aug_d, 36, 'p1')):
        ev[name] = evaluate(rows_c, cycles, complete, tg, h, bf, af, 48, 20261120, key) if complete else {'n_eval': 0}
    epi = episodes(rows_c, cycles, complete, S10_SOL)
    # economic check on A predictions (10.4)
    prim = ev['disc_1k_60m']; econ_pred = None
    if prim.get('n_eval'):
        res = prim['_res']; mrt = {l: econ[l]['1k']['median_rt_bps'] for l in complete}
        ranked = sorted(res, key=lambda r: -abs(r['pa'])); top = ranked[:max(1, len(ranked) // 10)]
        econ_pred = sum(abs(r['pa']) - mrt[r['lst']] for r in top) / len(top)
    # decision (section 10)
    n_blocks_ok = prim.get('complete_blocks', 0)
    if len(complete) < 2: decision = 'STOP-DATA'
    elif stop_econ: decision = 'STOP-ECON'
    elif epi['independent'] < 20 or len(epi['per_lst']) < 2 or n_blocks_ok < 16: decision = 'INCOMPLETE'
    else:
        ok = (prim['IR'] is not None and prim['IR'] >= 0.10 and prim['ci95_mean_d'][0] > 0 and all(h is not None and h > 0 for h in prim['IR_halves'])
              and sum(1 for v in prim['IR_per_lst'].values() if v is not None and v > 0) >= 2 and econ_pred is not None and econ_pred > 0)
        decision = 'SUPPORTED' if ok else 'NOT SUPPORTED'
    # descriptive (section 11)
    desc = {}
    for lst in U:
        d = {}
        for sz in (1, 10):
            ps = [v for k, v in pairs.items() if k[1] == lst and k[2] == sz]
            rts = [p['rt'] for p in ps]
            d[str(sz) + 'k'] = {'n_pairs': len(ps), 'rt_pct': {q: pct(rts, q / 100) for q in (5, 25, 50, 75, 95)} if rts else None,
                               'neg_rt': sum(1 for x in rts if x < 0), 'dislocation_frac': (sum(1 for p in ps if p['mstar'] < -p['rt']) / len(ps)) if ps else None,
                               'lat_ms_median': median([max(p['lat_buy'], p['lat_sell']) for p in ps]) if ps else None}
        rs_ = [r for k, r in rows.items() if k[1] == lst and 'res' in r]
        d['instant_exit_frac_1k'] = (sum(1 for r in rs_ if r['sol_wd_public'] and r['res'] >= sizes['S1'] / 1e9) / len(rs_)) if rs_ else None
        d['instant_exit_frac_10k'] = (sum(1 for r in rs_ if r['sol_wd_public'] and r['res'] >= S10_SOL) / len(rs_)) if rs_ else None
        ex = [r['p1']['bid'] + r['solwd_fee_bps'] for r in rs_ if r['p1'] and r['sol_wd_public'] and r['res'] >= sizes['S1'] / 1e9]
        d['dex_bid_minus_withdraw_sol_exit_bps_median_1k'] = median(ex) if ex else None
        d['reserve_sol'] = {'min': min(r['res'] for r in rs_), 'median': median([r['res'] for r in rs_]), 'max': max(r['res'] for r in rs_)} if rs_ else None
        desc[lst] = d
    # clock offsets
    st_by_slot = {s['slot']: s['t'] for s in st}
    offs = []
    for r in recs:
        if r['label'] != 'clock_blocktime': continue
        j = jparse(r)
        if not j or not j.get('result'): continue
        slot = r['meta']['slot']
        if slot in st_by_slot: offs.append(st_by_slot[slot] - 1000 * j['result'])
    clock = {'n': len(offs), 'median_abs_offset_ms': median([abs(x) for x in offs]) if offs else None, 'median_offset_ms': median(offs) if offs else None}
    dex_cov = {pid: sum(b - a for a, b in iv) / H_MS for pid, iv in cover.items()}
    for v in ev.values(): v.pop('_res', None)
    out = {'instance': inst, 'protocol_sha256': cfg.get('protocol_sha256'), 'n_records': len(recs), 'sizes': sizes,
           'start_utc': iso(cfg['start_ms']), 'end_utc': iso(cfg['end_ms']), 'state_audit': st_audit, 'quote_audit': q_audit,
           'dex_audit': d_audit, 'dex_enabled_in_analysis': dex_ok, 'completeness': comp, 'complete_lsts': complete,
           'economic_relevance': econ, 'stop_econ': stop_econ, 'episodes': epi, 'evaluation': ev,
           'econ_top_decile_pred_minus_cost_bps': econ_pred, 'decision': decision,
           'time_to_epoch_component': 'INCOMPLETE (no epoch boundary in window; collinear with clock time)',
           'descriptive': desc, 'routes_top': sorted(routes.items(), key=lambda kv: -kv[1])[:12], 'clock': clock,
           'dex_coverage_hours': dex_cov}
    s = json.dumps(out, indent=1, sort_keys=True, default=str)
    if outp: open(outp, 'w').write(s + '\n')
    print(s)


def iso(ms):
    import datetime
    return datetime.datetime.fromtimestamp(ms / 1000, datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


if __name__ == '__main__':
    main()
