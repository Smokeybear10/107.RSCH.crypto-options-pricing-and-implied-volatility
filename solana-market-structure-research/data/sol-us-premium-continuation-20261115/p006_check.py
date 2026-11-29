#!/usr/bin/env python3
"""p006_check.py - independent Python implementation of protocol 006 (written from protocol-006.md, not ported line by line).

Two modes (standard library + numpy; reads only local files):
  python3 -B -I p006_check.py hourly <hourly.csv> [--out result.json]
      Full analysis from an aligned hourly table with columns i,C,B,U,X (used on synthetic data to cross-check p006.js).
  python3 -B -I p006_check.py trades <p006 result.json> [--out recheck.json]
      Recompute everything downstream of trade selection from the exported trade table and trade prices
      (outcomes, control-adjusted excess, bootstrap intervals, criteria and cash simulations) for the real run.
"""
import json, math, sys
import numpy as np

T0, N, HOUR = 1748736000, 12432, 3600
TRAIN0, EVAL0, HALF2 = 168, 3672, 8016
S1, S3, KRAKEN_BOOK = 0.0010, 0.0062, 0.00021
KRAKEN = [(0, 0.0080), (2500, 0.0060), (10000, 0.0038), (25000, 0.0035), (50000, 0.0030), (100000, 0.0025), (250000, 0.0022), (500000, 0.0020), (1000000, 0.0018)]
REPS, SEED = 10000, 6006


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


def nr_quantile(values, q):
    v = sorted(values)
    return v[max(0, math.ceil(q * len(v)) - 1)] if v else float('nan')


def med(values):
    v = sorted(values); n = len(v)
    if n == 0: return float('nan')
    return v[(n - 1) // 2] if n % 2 else (v[n // 2 - 1] + v[n // 2]) / 2


def month_of(i):
    t = T0 + i * HOUR
    import datetime as dt
    d = dt.datetime.fromtimestamp(t, dt.timezone.utc)
    return (d.year - 2025) * 12 + d.month - 11


def boot_ci(trades, key):
    rnd = mulberry32(SEED)
    draws = [int(rnd() * 12) for _ in range(REPS * 12)]
    s, n = [0.0] * 12, [0] * 12
    for t in trades:
        v = t[key]
        if v is not None and math.isfinite(v): s[t['month']] += v; n[t['month']] += 1
    reps, dropped = [], 0
    for r in range(REPS):
        ss = sum(s[m] for m in draws[r * 12:(r + 1) * 12]); cc = sum(n[m] for m in draws[r * 12:(r + 1) * 12])
        if cc == 0: dropped += 1
        else: reps.append(ss / cc)
    reps.sort()
    q = lambda p: reps[int(math.floor(p * (len(reps) - 1) + 0.5))] if reps else float('nan')
    return q(0.025), q(0.975), dropped


def mean(xs):
    xs = [x for x in xs if x is not None and math.isfinite(x)]
    return sum(xs) / len(xs) if xs else float('nan')


def cash_sim(trades, E0, mode):
    E, peak, mdd, notional, cost_sum, fills, hist = E0, E0, 0.0, 0.0, 0.0, 0, []

    def cost(t):
        if mode == 'S0': return 0.0
        if mode == 'S1': return S1
        if mode == 'S3': return S3
        vol = sum(nn for tf, nn in hist if t - 30 * 86400 < tf < t)
        fee = KRAKEN[0][1]
        for th, f in KRAKEN:
            if vol >= th: fee = f
        return fee + KRAKEN_BOOK
    for t in trades:
        t_in, t_out = T0 + (t['e'] + 1) * HOUR, T0 + (t['x'] + 1) * HOUR
        c_in = cost(t_in); E_in = E; hist.append((t_in, E_in)); notional += E_in; cost_sum += c_in; fills += 1
        V = E_in * (1 - c_in) * math.exp(t['rk'])
        c_out = cost(t_out); hist.append((t_out, V)); notional += V; cost_sum += c_out; fills += 1
        E = V * (1 - c_out); peak = max(peak, E); mdd = min(mdd, E / peak - 1)
    return {'final': E, 'total_return': E / E0 - 1, 'max_drawdown': mdd, 'trades': len(trades), 'notional': notional,
            'mean_cost_per_side_bps': cost_sum / fills * 1e4 if fills else float('nan')}


def downstream(trades, beta, delay_rk, b1_rc, b2_rc, hod_mean):
    """trades: dicts with i,e,x,month,rc,rk and controls m1,m24,b1,b24 (log units)."""
    c1, c3 = math.log(1 - S1), math.log(1 - S3)
    for t in trades:
        blk = (t['i'] % 24) // 6
        row = [1.0, t['m1'], t['m24'], t['b1'], t['b24'], float(blk == 1), float(blk == 2), float(blk == 3)]
        t['e_x'] = t['rc'] - sum(a * b for a, b in zip(row, beta)) if all(math.isfinite(v) for v in row) else float('nan')
        t['netS1'] = t['rk'] + 2 * c1; t['netS3'] = t['rk'] + 2 * c3; t['b3'] = hod_mean[t['i'] % 24]
    ev = [t['e_x'] for t in trades if math.isfinite(t['e_x'])]
    ce, cs1, crc, crk = boot_ci(trades, 'e_x'), boot_ci(trades, 'netS1'), boot_ci(trades, 'rc'), boot_ci(trades, 'rk')
    h1 = [t['e_x'] for t in trades if t['i'] < HALF2 and math.isfinite(t['e_x'])]
    h2 = [t['e_x'] for t in trades if t['i'] >= HALF2 and math.isfinite(t['e_x'])]
    S = {'n_trades': len(trades), 'n_e': len(ev), 'mean_rc_bps': mean([t['rc'] for t in trades]) * 1e4, 'mean_rk_bps': mean([t['rk'] for t in trades]) * 1e4,
         'mean_e_bps': mean(ev) * 1e4, 'mean_netS1_bps': mean([t['netS1'] for t in trades]) * 1e4, 'mean_netS3_bps': mean([t['netS3'] for t in trades]) * 1e4,
         'ci_e_bps': [ce[0] * 1e4, ce[1] * 1e4], 'ci_netS1_bps': [cs1[0] * 1e4, cs1[1] * 1e4], 'ci_rc_bps': [crc[0] * 1e4, crc[1] * 1e4], 'ci_rk_bps': [crk[0] * 1e4, crk[1] * 1e4],
         'boot_dropped': ce[2], 'mean_e_half1_bps': mean(h1) * 1e4, 'mean_e_half2_bps': mean(h2) * 1e4, 'n_half1': len(h1), 'n_half2': len(h2),
         'mean_e_without_top5_bps': mean(sorted(ev, reverse=True)[5:]) * 1e4, 'mean_b3_bps': mean([t['b3'] for t in trades]) * 1e4,
         'delay_mean_netS1_bps': mean([r + 2 * c1 for r in delay_rk]) * 1e4, 'delay_n': len(delay_rk),
         'B1_mean_rc_bps': mean(b1_rc) * 1e4, 'B1_n': len(b1_rc), 'B2_mean_rc_bps': mean(b2_rc) * 1e4, 'B2_n': len(b2_rc),
         'trades_per_month': len(trades) / 12, 'breakeven_cost_per_side_bps': mean([t['rk'] for t in trades]) * 1e4 / 2}
    gt = lambda a, b: bool(math.isfinite(a) and math.isfinite(b) and a > b)
    C = {'C1_sample': S['n_trades'] >= 30, 'C2_incremental': gt(S['mean_e_bps'], 0) and gt(S['ci_e_bps'][0], 0),
         'C3_economic_S1': gt(S['mean_netS1_bps'], 0) and gt(S['ci_netS1_bps'][0], 0),
         'C4_beats_naive': gt(S['mean_rc_bps'], S['B1_mean_rc_bps']) and gt(S['mean_rc_bps'], S['B2_mean_rc_bps']),
         'C5_both_halves': gt(S['mean_e_half1_bps'], 0) and gt(S['mean_e_half2_bps'], 0), 'C6_delay': gt(S['delay_mean_netS1_bps'], 0),
         'C7_not_outlier': gt(S['mean_e_without_top5_bps'], 0)}
    decision = 'INCOMPLETE' if not C['C1_sample'] else ('SUPPORTED-PROVISIONAL' if all(C.values()) else 'NOT SUPPORTED')
    cash = {('usd_%d' % E0): {m: cash_sim(trades, E0, m) for m in ('S0', 'S1', 'S2_kraken', 'S3')} for E0 in (1000, 10000)}
    return S, C, decision, cash


def full_from_hourly(path):
    raw = np.genfromtxt(path, delimiter=',', names=True)
    C, B, U, X = (np.asarray(raw[k], dtype=float) for k in ('C', 'B', 'U', 'X'))
    assert len(C) == N
    u_in = (U >= 0.97) & (U <= 1.03)
    with np.errstate(invalid='ignore', divide='ignore'):
        cbu = (C > 0) & (B > 0) & u_in
        p_all = np.where(cbu, np.log(C) - np.log(B * U), np.nan)
        usable = cbu & (np.abs(p_all) <= 0.03)
        P = np.where(usable, p_all, np.nan)
        L = np.where(usable, 0.5 * (np.log(C) + np.log(B * U)), np.nan)
        K = np.where(C > 0, np.log(C), np.nan)
        Z = np.where((X > 0) & u_in, np.log(X * U), np.nan)
    u_present = int(np.sum(U > 0)); u_out = int(np.sum((U > 0) & ~u_in))
    A = np.full(N, np.nan)
    for i in range(168, N):
        if np.isnan(P[i]): continue
        w = P[i - 168:i]; w = w[~np.isnan(w)]
        if len(w) >= 120: A[i] = P[i] - med(list(w))
    sh = lambda arr, k: np.concatenate([np.full(k, np.nan), arr[k:] - arr[:-k]])
    m1, m24, b1, b24 = sh(L, 1), sh(L, 24), sh(Z, 1), sh(Z, 24)
    ev_rng = range(EVAL0, N - 25); tr_rng = range(TRAIN0, EVAL0)
    gates = {'G3': sum(1 for i in ev_rng if not np.isnan(P[i])) / len(ev_rng) >= 0.95 and sum(1 for i in tr_rng if not np.isnan(P[i])) / len(tr_rng) >= 0.90,
             'G4': u_present > 0 and (u_present - u_out) / u_present >= 0.99,
             'G5': int(cbu.sum()) > 0 and int((cbu & ~usable).sum()) / int(cbu.sum()) <= 0.005}
    out = {'gates': gates, 'counts': {'u_present': u_present, 'u_out': u_out, 'cbu': int(cbu.sum()), 'big_p': int((cbu & ~usable).sum()), 'usable': int(usable.sum())}}
    if not all(gates.values()):
        out['decision'] = 'DATA GATE (G3-G5)'; return out
    trA = [A[i] for i in tr_rng if not np.isnan(A[i])]; trM = [m24[i] for i in tr_rng if not np.isnan(m24[i])]; trB = [b24[i] for i in tr_rng if not np.isnan(b24[i])]
    tau, qm, qb = nr_quantile(trA, 0.95), nr_quantile(trM, 0.95), nr_quantile(trB, 0.95)
    mA = med(trA); scale = 1.4826 * med([abs(v - mA) for v in trA])

    def rule(cond, lag):
        trades, nxt, skipped, fired = [], EVAL0, 0, 0
        for i in range(EVAL0, N - (lag + 24)):
            if i < nxt or not cond(i): continue
            fired += 1
            e, x = i + lag, i + lag + 24
            if any(np.isnan(v) for v in (L[e], L[x], K[e], K[x])): skipped += 1; continue
            trades.append({'i': i, 'e': e, 'x': x, 'month': month_of(i), 'rc': float(L[x] - L[e]), 'rk': float(K[x] - K[e]),
                           'm1': float(m1[i]), 'm24': float(m24[i]), 'b1': float(b1[i]), 'b24': float(b24[i])})
            nxt = x
        return trades, skipped, fired
    prim, skipped, fired = rule(lambda i: (not np.isnan(A[i])) and P[i] > 0 and A[i] >= tau, 1)
    delay, _, _ = rule(lambda i: (not np.isnan(A[i])) and P[i] > 0 and A[i] >= tau, 2)
    bm, _, _ = rule(lambda i: (not np.isnan(m24[i])) and m24[i] >= qm, 1)
    bb, _, _ = rule(lambda i: (not np.isnan(b24[i])) and b24[i] >= qb, 1)
    rows, ys, hod_s, hod_n = [], [], [0.0] * 24, [0] * 24
    for i in range(EVAL0, N - 25):
        y = L[i + 25] - L[i + 1]
        if np.isnan(y): continue
        hod_s[i % 24] += y; hod_n[i % 24] += 1
        blk = (i % 24) // 6
        r = [1.0, m1[i], m24[i], b1[i], b24[i], float(blk == 1), float(blk == 2), float(blk == 3)]
        if any(np.isnan(v) for v in r): continue
        rows.append(r); ys.append(y)
    beta = np.linalg.lstsq(np.array(rows), np.array(ys), rcond=None)[0]
    hod_mean = [hod_s[h] / hod_n[h] if hod_n[h] else float('nan') for h in range(24)]
    S, Cr, decision, cash = downstream(prim, list(beta), [t['rk'] for t in delay], [t['rc'] for t in bm], [t['rc'] for t in bb], hod_mean)
    S.update({'signals_fired': fired, 'signals_skipped_missing_data': skipped})
    out.update({'training': {'n_a': len(trA), 'tau_bps': tau * 1e4, 'a_median_bps': mA * 1e4, 'a_robust_scale_bps': scale * 1e4, 'q95_m24_bps': qm * 1e4, 'q95_b24_bps': qb * 1e4},
                'benchmark': {'n_hours': len(rows), 'beta': list(beta)}, 'stats': S, 'criteria': Cr, 'decision': decision, 'cash': cash,
                'trade_i': [t['i'] for t in prim]})
    return out


def from_trades(path):
    R = json.load(open(path))
    price = {row[0]: row for row in R['trade_prices']}   # [i, C_i,B_i,U_i, C_e,B_e,U_e, C_x,B_x,U_x]
    trades, probs = [], []
    for t in R['trades']:
        pr = price[t['i']]
        Ci, Bi, Ui, Ce, Be, Ue, Cx, Bx, Ux = pr[1:]
        p = math.log(Ci) - math.log(Bi * Ui)
        rc = 0.5 * (math.log(Cx) + math.log(Bx * Ux)) - 0.5 * (math.log(Ce) + math.log(Be * Ue)); rk = math.log(Cx) - math.log(Ce)
        for name, a, b in (('p', p * 1e4, t['p_bps']), ('rc', rc * 1e4, t['rc_bps']), ('rk', rk * 1e4, t['rk_bps'])):
            if abs(a - b) > 1e-6: probs.append('%s mismatch at i=%d: %.6f vs %.6f' % (name, t['i'], a, b))
        if t['e'] != t['i'] + 1 or t['x'] != t['i'] + 25: probs.append('timing mismatch at i=%d' % t['i'])
        if not (p > 0 and t['a_bps'] >= R['training']['tau_bps'] - 1e-9): probs.append('signal condition fails at i=%d' % t['i'])
        if month_of(t['i']) != t['month']: probs.append('month mismatch at i=%d' % t['i'])
        trades.append({'i': t['i'], 'e': t['e'], 'x': t['x'], 'month': month_of(t['i']), 'rc': rc, 'rk': rk,
                       'm1': t['m1_bps'] / 1e4, 'm24': t['m24_bps'] / 1e4, 'b1': t['b1_bps'] / 1e4, 'b24': t['b24_bps'] / 1e4})
    for a, b in zip(trades, trades[1:]):
        if b['i'] < a['x']: probs.append('overlap between i=%d and i=%d' % (a['i'], b['i']))
    bt = R['baseline_trades']
    S, Cr, decision, cash = downstream(trades, R['benchmark']['beta'], [r / 1e4 for _, r in bt['delay']], [r / 1e4 for _, r in bt['B1']], [r / 1e4 for _, r in bt['B2']],
                                       [v / 1e4 if v is not None else float('nan') for v in R['benchmark']['hod_mean_rc_bps']])
    return {'problems': probs, 'stats': S, 'criteria': Cr, 'decision': decision, 'cash': cash}


def main():
    mode, path = sys.argv[1], sys.argv[2]
    out = full_from_hourly(path) if mode == 'hourly' else from_trades(path)
    txt = json.dumps(out, indent=1, sort_keys=True, default=float)
    if '--out' in sys.argv: open(sys.argv[sys.argv.index('--out') + 1], 'w').write(txt + '\n')
    print(txt[:3000])


if __name__ == '__main__':
    main()
