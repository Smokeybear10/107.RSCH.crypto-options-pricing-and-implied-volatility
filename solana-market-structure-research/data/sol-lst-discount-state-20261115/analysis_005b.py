#!/usr/bin/env python3
"""Protocol 005b analysis under amendment 005a availability rules (stdlib only, portable).

usage: python3 -I analysis_005b.py <study_dir> <instance_id> --tb <ISO T_b> [--out <json>]
Every feature is built from data received at or before its prediction time tau; training uses only labels
received strictly before tau. Assertions stop the run if any input receipt exceeds tau.
Helpers that do not involve timing (decoding, OLS, quantiles, RNG, file loading) come from the frozen analysis_005.py.
"""
import base64, bisect, datetime, importlib.util, json, math, os, struct, sys

here = os.path.dirname(os.path.abspath(__file__))
_spec = importlib.util.spec_from_file_location('a005', os.path.join(here, 'analysis_005.py'))
A = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(A)
H = 3600000; CYC = 300000; L_MS = 300000; POLL_MAX_AGE = 125 * 60000; STATE_MAX_AGE = 120000; ALIGN = 150000


def parse_iso_ms(s):
    return int(datetime.datetime.fromisoformat(s.replace('Z', '+00:00')).timestamp() * 1000)


def states_asof(recs, cfg):
    """Validated STATE samples; 'avail' = receipt of the later of the account and epoch responses (A2)."""
    U = cfg['universe']; n = len(U)
    ep = [r for r in recs if r['label'] == 'state_epoch']; epi = 0; out = []; last = None
    for g in (r for r in recs if r['label'] == 'state_gma'):
        while epi < len(ep) and ep[epi]['seq'] < g['seq']: epi += 1
        e = ep[epi] if epi < len(ep) and ep[epi]['send_ms'] - g['recv_ms'] < 30000 else None
        j = A.jparse(g); ej = A.jparse(e) if e else None
        if not j or 'result' not in j or not ej or 'result' not in ej: continue
        v = j['result']['value']; slot = j['result']['context']['slot']
        if len(v) != 3 * n or any(x is None for x in v): continue
        try:
            pools = [A.parse_pool(base64.b64decode(v[i]['data'][0])) for i in range(n)]
            sup = [struct.unpack('<Q', base64.b64decode(v[n + i]['data'][0])[36:44])[0] for i in range(n)]
        except Exception:
            continue
        ok = all(v[i]['owner'] == U[i]['owner'] and v[n + i]['owner'] == A.TOKENKEG and v[2 * n + i]['owner'] == A.STAKE
                 and pools[i]['pool_mint'] == U[i]['mint'] and pools[i]['token_program'] == A.TOKENKEG
                 and pools[i]['reserve_stake'] == U[i]['reserve'] and sup[i] == pools[i]['pool_token_supply'] for i in range(n))
        if not ok or (last is not None and slot <= last): continue
        last = slot
        epoch = ej['result']['epoch']; phi = ej['result']['slotIndex'] / ej['result']['slotsInEpoch']
        s = {'avail': max(g['recv_ms'], e['recv_ms']), 'slot': slot, 'phi': phi, 'lst': {}}
        for i, u in enumerate(U):
            p = pools[i]; R = p['total_lamports'] / p['pool_token_supply']
            s['lst'][u['sym']] = {'stale': p['last_update_epoch'] != epoch, 'R': R,
                                  'y': R / (p['le_lamports'] / p['le_supply']) - 1 if p['le_supply'] else None,
                                  'supply': p['pool_token_supply'], 'tvl': p['total_lamports'] / 1e9, 'res': v[2 * n + i]['lamports'] / 1e9,
                                  'solwd_fee_bps': 1e4 * p['sol_withdrawal_fee'][0] / p['sol_withdrawal_fee'][1] if p['sol_withdrawal_fee'][1] else None,
                                  'sol_wd_public': p['sol_withdraw_authority'] is None}
        out.append(s)
    out.sort(key=lambda s: s['avail'])
    return out


class Asof:
    def __init__(self, st): self.st = st; self.t = [s['avail'] for s in st]
    def get(self, t, lst):
        i = bisect.bisect_right(self.t, t) - 1
        if i < 0 or t - self.t[i] > STATE_MAX_AGE: return None
        s = self.st[i]; L = s['lst'][lst]
        if L['stale'] or L['y'] is None: return None
        assert s['avail'] <= t
        return s, L


def quotes(recs):
    by = {}
    for r in recs:
        if r['stream'] != 'jup': continue
        m = r['meta']; j = A.jparse(r)
        try: ok = j is not None and int(j['outAmount']) > 0 and str(j['inAmount']) == str(m['amount']) and j.get('contextSlot') is not None
        except Exception: ok = False
        if ok: by[(m['cyc'], m['lst'], m['sz'], m['dir'])] = (r['send_ms'], r['recv_ms'], int(j['inAmount']), int(j['outAmount']))
    return by


def dex_polls(recs, cfg):
    """Per pool: polls in receipt order with coverage interval [lo, recv - L] and trades first seen in each poll (A3)."""
    mint = {u['sym']: u['mint'] for u in cfg['universe']}
    polls = {}; seen = {}
    for r in recs:
        if r['stream'] != 'gt' or r['status'] != 200 or r['err']: continue
        j = A.jparse(r)
        if not j or 'data' not in j: continue
        m = r['meta']; ts = []; new = []
        for x in j['data']:
            a = x['attributes']; t = parse_iso_ms(a['block_timestamp']); ts.append(t)
            if x['id'] in seen: continue
            if a['from_token_address'] == mint[m['lst']]: sg = float(a['from_token_amount'])
            elif a['to_token_address'] == mint[m['lst']]: sg = -float(a['to_token_amount'])
            else: sg = None
            seen[x['id']] = r['recv_ms']
            if sg is not None: new.append((t, sg))
        lo = min(ts) if len(ts) >= 300 else r['recv_ms'] - 24 * H
        polls.setdefault(m['pool'], []).append({'recv': r['recv_ms'], 'lo': lo, 'hi': r['recv_ms'] - L_MS, 'new': new, 'n': len(ts)})
    for ps in polls.values(): ps.sort(key=lambda p: p['recv'])
    return polls


def d_lag(polls, pids, tau, tb):
    """Lagged DEX net LST sold (LST units) in W = (E - 60 min, E], E = min over pools of (latest poll receipt <= tau) - L."""
    lasts = []
    for pid in pids:
        ps = [p for p in polls.get(pid, []) if tb < p['recv'] <= tau]
        if not ps or tau - ps[-1]['recv'] > POLL_MAX_AGE: return None
        lasts.append(ps)
    E = min(ps[-1]['hi'] for ps in lasts); lo = E - H
    tot = 0.0; max_recv = 0
    for ps in lasts:
        iv = A.merge([(p['lo'], p['hi']) for p in ps])
        if not any(a <= lo and E <= b for a, b in iv): return None
        for p in ps:
            for (t, sg) in p['new']:
                if lo < t <= E: tot += sg
            max_recv = max(max_recv, p['recv'])
    assert max_recv <= tau
    return tot, tau - E, max_recv


def build(recs, cfg, sizes, st, tb):
    U = [u['sym'] for u in cfg['universe']]; asof = Asof(st); q = quotes(recs); polls = dex_polls(recs, cfg)
    pools_of = {}
    for p in cfg['dex_pools']: pools_of.setdefault(p['lst'], []).append(p['id'])
    S10 = sizes['S10'] / 1e9
    obs = {}
    cycles = sorted({k[0] for k in q})
    for c in cycles:
        for lst in U:
            o = {'cyc': c, 'lst': lst}
            for sz in (1, 10):
                b, s_ = q.get((c, lst, sz, 'buy')), q.get((c, lst, sz, 'sell'))
                if not b or not s_ or abs(b[0] - s_[0]) > 60000: continue
                tau = max(b[1], s_[1]); g = asof.get(tau, lst)
                if not g: continue
                S, L = g; R = L['R']
                bid = 1e4 * (s_[3] / (s_[2] * R) - 1); ask = 1e4 * (b[2] / (b[3] * R) - 1); mid = (bid + ask) / 2
                o[sz] = {'tau': tau, 'bid': bid, 'ask': ask, 'rt': ask - bid, 'mstar': mid - 1e4 * L['y'] * S['phi'],
                         'inputs_after_tb': min(b[0], s_[0], S['avail']) > tb, 'max_input': max(b[1], s_[1], S['avail'])}
            if 1 not in o: obs[(c, lst)] = o; continue
            tau = o[1]['tau']; o['tau'] = tau
            S, L = asof.get(tau, lst)
            o.update(R=L['R'], tvl=L['tvl'], res=L['res'], supply=L['supply'], solwd_fee_bps=L['solwd_fee_bps'], sol_wd_public=L['sol_wd_public'],
                     state_avail=S['avail'])
            o['rc'] = math.log(1 + L['res'] / S10)
            g1 = asof.get(tau - H, lst)
            if g1:
                S1, L1 = g1
                o['F60'] = (L['supply'] - L1['supply']) * L['R'] / 1e9; o['f60'] = 1e4 * o['F60'] / L['tvl']; o['state1_avail'] = S1['avail']
            dl = d_lag(polls, pools_of.get(lst, []), tau, tb)
            if dl:
                o['D_lag'] = dl[0] * L['R']; o['d_lag'] = 1e4 * o['D_lag'] / L['tvl']; o['d_lag_age_min'] = dl[1] / 60000; o['poll_max_recv'] = dl[2]
            if 'F60' in o and 'D_lag' in o:
                o['SP'] = max(-o['F60'], o['D_lag']); o['rs'] = o['SP'] / (L['res'] + S10)
            inputs = [o[1]['max_input'], S['avail']] + ([o['state1_avail']] if 'state1_avail' in o else []) + ([o['poll_max_recv']] if 'poll_max_recv' in o else [])
            assert max(inputs) <= tau, 'input received after prediction time'
            o['admissible_inputs'] = o[1]['inputs_after_tb'] and (('state1_avail' in o and o['state1_avail'] > tb)) and ('poll_max_recv' in o)
            obs[(c, lst)] = o
    # recent change, targets and label times (A4, A6)
    for (c, lst), o in obs.items():
        if 1 not in o: continue
        p = obs.get((c - 12, lst))
        if p and 1 in p and p[1]['inputs_after_tb']:
            o['dmstar'] = o[1]['mstar'] - p[1]['mstar']
        nx = obs.get((c + 12, lst))
        for sz in (1, 10):
            if sz in o and nx and sz in nx and abs(nx[sz]['tau'] - o[sz]['tau'] - H) <= ALIGN:
                o.setdefault('Y', {})[sz] = nx[sz]['mstar'] - o[sz]['mstar']; o.setdefault('lam', {})[sz] = nx[sz]['tau']
        if nx and 1 in nx and 'supply' in nx and abs(nx[1]['tau'] - o[1]['tau'] - H) <= ALIGN:
            o['Yflow'] = 1e4 * (nx['supply'] - o['supply']) * o['R'] / 1e9 / o['tvl']; o['lam_flow'] = nx[1]['tau']
    return obs, cycles, polls


def admissible(o, feats):
    return 1 in o and o.get('admissible_inputs') and o['tau'] > 0 and all(o.get(f) is not None for f in feats)


def value(o, f, sz):
    if f == 'mstar': return o[sz]['mstar']
    return o.get(f)


def evaluate(obs, U, feats_b, feats_a, target, sz, seed):
    rows = []
    for (c, lst), o in obs.items():
        if not admissible(o, [f for f in feats_a if f != 'mstar']) or sz not in o: continue
        if target == 'disc':
            if sz not in o.get('Y', {}): continue
            y, lam = o['Y'][sz], o['lam'][sz]
        else:
            if 'Yflow' not in o: continue
            y, lam = o['Yflow'], o['lam_flow']
        if 'dmstar' in feats_a and sz != 1: continue
        fe = [1.0 if lst == u else 0.0 for u in U]
        xb = fe + [value(o, f, sz) for f in feats_b]; xa = fe + [value(o, f, sz) for f in feats_a]
        rows.append({'cyc': c, 'lst': lst, 'tau': o[sz]['tau'], 'lam': lam, 'xb': xb, 'xa': xa, 'y': y})
    if not rows: return {'n_eval': 0}
    rows.sort(key=lambda r: r['tau'])
    t0 = rows[0]['tau']; res = []; drops = {}
    for r in rows:
        if r['tau'] < t0 + 4 * H: continue
        train = [x for x in rows if x['lam'] < r['tau']]
        assert all(x['lam'] < r['tau'] for x in train)
        if len(train) < len(r['xa']) + 10: continue
        bB, kB = A.ols([x['xb'] for x in train], [x['y'] for x in train]); bA, kA = A.ols([x['xa'] for x in train], [x['y'] for x in train])
        key = (tuple(j for j in range(len(r['xb'])) if j not in kB), tuple(j for j in range(len(r['xa'])) if j not in kA))
        drops[str(key)] = drops.get(str(key), 0) + 1
        pb = sum(a * b for a, b in zip(bB, r['xb'])); pa = sum(a * b for a, b in zip(bA, r['xa']))
        res.append({'cyc': r['cyc'], 'lst': r['lst'], 'y': r['y'], 'pa': pa, 'eb': (r['y'] - pb) ** 2, 'ea': (r['y'] - pa) ** 2})
    if not res: return {'n_eval': 0, 'n_rows': len(rows)}
    f0 = min(r['cyc'] for r in res)
    for r in res: r['blk'] = (r['cyc'] - f0) // 12
    def ir(rs):
        sb = sum(r['eb'] for r in rs); return None if sb == 0 else 1 - sum(r['ea'] for r in rs) / sb
    blocks = sorted({r['blk'] for r in res}); byb = {b: [r for r in res if r['blk'] == b] for b in blocks}; h = len(blocks) // 2
    rnd = A.mulberry32(seed); boots = []
    for _ in range(10000):
        sd = 0.0; sn = 0
        for _b in blocks:
            for r in byb[blocks[int(rnd() * len(blocks))]]: sd += r['eb'] - r['ea']; sn += 1
        boots.append(sd / sn if sn else 0.0)
    comp = 0
    for b in blocks:
        cnt = {}
        for r in byb[b]: cnt[r['lst']] = cnt.get(r['lst'], 0) + 1
        comp += sum(1 for v in cnt.values() if v >= 10) >= 2
    return {'n_rows': len(rows), 'n_eval': len(res), 'n_blocks': len(blocks), 'complete_blocks': comp, 'IR': ir(res),
            'IR_halves': [ir([r for b in blocks[:h] for r in byb[b]]), ir([r for b in blocks[h:] for r in byb[b]])] if h else [None, None],
            'IR_per_lst': {u: ir([r for r in res if r['lst'] == u]) for u in U if any(r['lst'] == u for r in res)},
            'mean_d': sum(r['eb'] - r['ea'] for r in res) / len(res), 'ci95_mean_d': [A.pct(boots, 0.025), A.pct(boots, 0.975)],
            'drops': drops, '_res': res}


def main():
    study, inst = sys.argv[1], sys.argv[2]
    tb = A.parse_iso(sys.argv[sys.argv.index('--tb') + 1])
    outp = sys.argv[sys.argv.index('--out') + 1] if '--out' in sys.argv else None
    recs, cfg, sizes = A.load(study, inst)
    U = [u['sym'] for u in cfg['universe']]; S10 = sizes['S10'] / 1e9
    st = states_asof(recs, cfg)
    obs, cycles, polls = build(recs, cfg, sizes, st, tb)
    # completeness after T_b (scheduled marks strictly after T_b)
    sq = [t for t in A.scheduled_marks(cfg['start_ms'], cfg['end_ms'], cfg['quote_period_ms'], cfg['quote_offset_ms']) if t > tb]
    ss = [t for t in A.scheduled_marks(cfg['start_ms'], cfg['end_ms'], cfg['state_period_ms'], cfg['state_offset_ms']) if t > tb]
    sc = [round((t - cfg['quote_offset_ms']) / CYC) for t in sq]
    comp = {}
    for lst in U:
        v = [c for c in sc if (c, lst) in obs and 1 in obs[(c, lst)] and obs[(c, lst)][1]['inputs_after_tb']]
        marks = ([sc[0] - 1] if sc else []) + v + ([sc[-1] + 1] if sc else [])
        gap = max(((b - a - 1) * 5 for a, b in zip(marks, marks[1:])), default=None)
        sv = sum(1 for s in st if s['avail'] > tb and not s['lst'][lst]['stale'])
        comp[lst] = {'quote_frac': len(v) / len(sc) if sc else 0, 'max_gap_min': gap, 'state_frac': sv / len(ss) if ss else 0}
        comp[lst]['complete'] = comp[lst]['quote_frac'] >= 0.9 and (gap or 0) <= 30 and comp[lst]['state_frac'] >= 0.95
    complete = [u for u in U if comp[u]['complete']]
    adm = {k: o for k, o in obs.items() if o['lst'] in complete and o.get('admissible_inputs')}
    econ = {}
    for lst in complete:
        e = {}
        for sz in (1, 10):
            mv = [abs(o['Y'][sz]) for o in adm.values() if o['lst'] == lst and sz in o.get('Y', {})]
            rts = [o[sz]['rt'] for o in adm.values() if o['lst'] == lst and sz in o]
            p90, mrt = A.pct(mv, 0.9), A.median(rts)
            e[str(sz) + 'k'] = {'n_targets': len(mv), 'p90_abs_move_bps': p90, 'median_rt_bps': mrt, 'moves_exceed_cost': p90 is not None and mrt is not None and p90 >= mrt}
        econ[lst] = e
    stop_econ = bool(complete) and all(not econ[l]['1k']['moves_exceed_cost'] and not econ[l]['10k']['moves_exceed_cost'] for l in complete)
    fb_d = ['mstar', 'dmstar', 'f60', 'd_lag']; fa_d = fb_d + ['rc', 'rs']
    fb_f = ['f60', 'd_lag', 'mstar']; fa_f = fb_f + ['rc', 'rs']
    ev = {'disc_1k_60m': evaluate(adm, complete, fb_d, fa_d, 'disc', 1, 20261120) if complete else {'n_eval': 0},
          'flow_60m': evaluate(adm, complete, fb_f, fa_f, 'flow', 1, 20261120) if complete else {'n_eval': 0}}
    # episodes on admissible rows
    starts = []; per = {}
    for lst in complete:
        last = None
        for c in sorted(c for (c, l) in adm if l == lst):
            o = adm[(c, lst)]
            if o.get('SP') is None: continue
            if o['SP'] >= max(S10, o['res']) and (last is None or o['tau'] - last >= 3 * H):
                starts.append((o['tau'], lst)); last = o['tau']; per[lst] = per.get(lst, 0) + 1
    starts.sort(); n_ep = 0; lc = None
    for t, l in starts:
        if lc is None or t - lc >= H: n_ep += 1; lc = t
    prim = ev['disc_1k_60m']; econ_pred = None
    if prim.get('n_eval'):
        mrt = {l: econ[l]['1k']['median_rt_bps'] for l in complete}
        top = sorted(prim['_res'], key=lambda r: -abs(r['pa']))[:max(1, len(prim['_res']) // 10)]
        econ_pred = sum(abs(r['pa']) - mrt[r['lst']] for r in top) / len(top)
    if len(complete) < 2: decision = 'STOP-DATA'
    elif stop_econ: decision = 'STOP-ECON'
    elif n_ep < 20 or len(per) < 2 or prim.get('complete_blocks', 0) < 16: decision = 'INCOMPLETE'
    else:
        ok = (prim['IR'] is not None and prim['IR'] >= 0.10 and prim['ci95_mean_d'][0] > 0 and all(x is not None and x > 0 for x in prim['IR_halves'])
              and sum(1 for v in prim['IR_per_lst'].values() if v is not None and v > 0) >= 2 and econ_pred is not None and econ_pred > 0)
        decision = 'SUPPORTED' if ok else 'NOT SUPPORTED'
    # descriptive
    ages = [o['d_lag_age_min'] for o in adm.values() if 'd_lag_age_min' in o]
    late = 0; inside = 0
    for pid, ps in polls.items():
        for k in range(1, len(ps)):
            for (t, sg) in ps[k]['new']:
                inside += 1
                if ps[k - 1]['lo'] <= t <= ps[k - 1]['hi']: late += 1
    desc = {'d_lag_age_min': {'n': len(ages), 'min': min(ages) if ages else None, 'median': A.median(ages) if ages else None, 'max': max(ages) if ages else None},
            'late_indexed_trades': {'first_seen_after_first_poll': inside, 'inside_previous_poll_coverage': late},
            'tau_minus_nominal_s': {lst: A.median([(o['tau'] - (o['cyc'] * CYC + cfg['quote_offset_ms'])) / 1000 for o in adm.values() if o['lst'] == lst]) for lst in complete}}
    for lst in complete:
        d = {}
        for sz in (1, 10):
            ps = [o[sz] for o in adm.values() if o['lst'] == lst and sz in o]; rts = [p['rt'] for p in ps]
            d[str(sz) + 'k'] = {'n': len(ps), 'rt_pct': {k: A.pct(rts, k / 100) for k in (5, 25, 50, 75, 95)} if rts else None,
                                'neg_rt': sum(1 for x in rts if x < 0), 'dislocation_frac': (sum(1 for p in ps if p['mstar'] < -p['rt']) / len(ps)) if ps else None}
        desc[lst] = d
    for v in ev.values(): v.pop('_res', None)
    out = {'protocol': 'protocol-005b-lagged-flow.md', 'instance': inst, 'T_b_utc': A.iso(tb), 'completeness': comp, 'complete_lsts': complete,
           'admissible_observations': len(adm), 'economic_relevance': econ, 'stop_econ': stop_econ,
           'episodes': {'independent': n_ep, 'per_lst': per, 'raw_starts': len(starts)}, 'evaluation': ev,
           'econ_top_decile_pred_minus_cost_bps': econ_pred, 'decision': decision,
           'protocol_005_original': 'DATA/IMPLEMENTATION GATE (amendment 005a): exact d60 not available at prediction time',
           'time_to_epoch_component': 'INCOMPLETE (no epoch boundary in window)', 'descriptive': desc}
    s = json.dumps(out, indent=1, sort_keys=True, default=str)
    if outp: open(outp, 'w').write(s + '\n')
    print(s)


if __name__ == '__main__':
    main()
