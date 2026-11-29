#!/usr/bin/env python3
"""Independent replay (no NumPy, written from the protocol text) of what the v1.1 suite takes as given: the 7-day SOL and BTC
momentum features, the 14-day labels and the prior-matured expanding OLS forecast yhat on [1, m, b] (rows j <= T-15, >= 300
rows), hence every trade's excess e = r - yhat. Inputs: aligned_daily_table.csv, decisions.csv and trades.csv of each p008o.py
output directory. Exact normal equations are solved with fractions.Fraction, so the reference is independent of float order.
usage: python3 -B -I adv_replay_ols_008o.py OUT.json OUT_DIR [OUT_DIR ...]
"""
import csv
import json
import os
import sys
from fractions import Fraction

outp, dirs = sys.argv[1], sys.argv[2:]


def rows(p):
    with open(p, newline='') as f:
        return list(csv.DictReader(f))


def fl(x):
    return None if x == '' else float(x)


def solve3(A, b):
    A = [r[:] + [v] for r, v in zip(A, b)]
    for c in range(3):
        p = max(range(c, 3), key=lambda r: abs(A[r][c]))
        if A[p][c] == 0:
            return None
        A[c], A[p] = A[p], A[c]
        for r in range(3):
            if r != c:
                f = A[r][c] / A[c][c]
                A[r] = [x - f * y for x, y in zip(A[r], A[c])]
    return [A[r][3] / A[r][r] for r in range(3)]


summary, worst = {}, 0.0
for od in dirs:
    tab = rows(os.path.join(od, 'aligned_daily_table.csv'))
    dec = rows(os.path.join(od, 'decisions.csv'))
    tr = rows(os.path.join(od, 'trades.csv'))
    ix = {r['day']: n for n, r in enumerate(tab)}
    E = [fl(r['sol_E_close_0000']) for r in tab]
    F = [fl(r['sol_F_close_2300']) for r in tab]
    B = [fl(r['btc_close_day']) for r in tab]
    bad, n_feat, n_yhat = [], 0, 0
    feats = {}
    for r in dec:
        i = ix[r['day']]
        m = F[i - 1] / F[i - 8] - 1.0 if F[i - 1] is not None and F[i - 8] is not None else None
        b = B[i - 1] / B[i - 8] - 1.0 if B[i - 1] is not None and B[i - 8] is not None else None
        y = E[i + 14] / E[i] - 1.0 if i + 14 < len(E) and E[i] is not None and E[i + 14] is not None else None
        n_feat += 1
        if (fl(r['sol_mom7']), fl(r['btc_mom7']), fl(r['r14'])) != (m, b, y) or r['feature_valid'] != str(int(m is not None and b is not None)):
            bad.append(('feature/label', r['day']))
        feats[i] = (m, b, y)
    order = sorted(feats)
    S = {k: Fraction(0) for k in ('n', 'm', 'b', 'mm', 'mb', 'bb', 'y', 'my', 'by')}
    nxt = 0
    for r in dec:
        if r['phase'] != 'eval':
            continue
        i = ix[r['day']]
        while nxt < len(order) and order[nxt] <= i - 15:          # expanding window of prior-matured rows, added once each
            m0, b0, y0 = feats[order[nxt]]
            if m0 is not None and b0 is not None and y0 is not None:
                m, b, y = Fraction(m0), Fraction(b0), Fraction(y0)
                for k, v in (('n', 1), ('m', m), ('b', b), ('mm', m * m), ('mb', m * b), ('bb', b * b), ('y', y), ('my', m * y), ('by', b * y)):
                    S[k] += v
            nxt += 1
        if r['ols_rows'] != str(int(S['n'])):
            bad.append(('ols_rows', r['day']))
        want = None
        if feats[i][0] is not None and feats[i][1] is not None and S['n'] >= 300:
            A = [[S['n'], S['m'], S['b']], [S['m'], S['mm'], S['mb']], [S['b'], S['mb'], S['bb']]]
            rhs = [S['y'], S['my'], S['by']]
            beta = solve3(A, rhs)
            want = float(beta[0] + beta[1] * Fraction(feats[i][0]) + beta[2] * Fraction(feats[i][1])) if beta else None
        got = fl(r['yhat'])
        if (got is None) != (want is None):
            bad.append(('yhat defined', r['day'], got, want))
        elif got is not None:
            n_yhat += 1
            d = abs(got - want) / max(1e-12, abs(want))
            worst = max(worst, d)
            if d > 1e-9:
                bad.append(('yhat', r['day'], got, want))
    for t in tr:
        y, rr, e = fl(t['yhat']), fl(t['r14']), fl(t['e'])
        if y is not None and rr is not None and e != rr - y:
            bad.append(('trade e', t['strategy'], t['decision_day']))
        dy = fl(dec[[r['day'] for r in dec].index(t['decision_day'])]['yhat'])
        if dy != y:
            bad.append(('trade yhat != decisions yhat', t['decision_day']))
    summary[os.path.basename(os.path.dirname(od.rstrip('/')))] = {'feature_rows': n_feat, 'yhat_days': n_yhat, 'trades': len(tr), 'mismatches': bad[:5], 'n_bad': len(bad)}
res = {'outputs': len(summary), 'feature_rows': sum(v['feature_rows'] for v in summary.values()), 'yhat_days': sum(v['yhat_days'] for v in summary.values()),
       'trades': sum(v['trades'] for v in summary.values()), 'mismatches': sum(v['n_bad'] for v in summary.values()), 'max_rel_diff_yhat': worst,
       'per_output': summary}
open(outp, 'w').write(json.dumps(res, indent=1, sort_keys=True) + '\n')
print(json.dumps({k: v for k, v in res.items() if k != 'per_output'}, sort_keys=True))
