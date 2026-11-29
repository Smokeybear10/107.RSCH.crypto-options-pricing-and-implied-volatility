#!/usr/bin/env python3
"""Independent replay of 008-O statistics, intervals, criteria, decision and every cash leg from the output CSVs (written from the
protocol text, not from p008o.py): C1-C9 inputs, ci_e, ci_net_S1, ci_r, C5's month-cluster difference interval, C9's interval
without the top issuer, drift, halves, top-3 removal, delayed legs; cash for primary, primary_delay, comparator and buy-and-hold
under S0, S1, S2 (Kraken dynamic taker + 2.1 bps) and S3 at $1k and $10k.
usage: python3 -B -I adv_replay_008o.py OUT_DIR [OUT_DIR ...]   (each OUT_DIR is a p008o.py output directory)
"""
import csv
import json
import math
import os
import sys

DAY, HOUR = 86400, 3600
KRAKEN = [[0, 0.0080], [2500, 0.0060], [10000, 0.0038], [25000, 0.0035], [50000, 0.0030], [100000, 0.0025], [250000, 0.0022],
          [500000, 0.0020], [1000000, 0.0018]]


def mulberry32(seed):
    st = [seed & 0xFFFFFFFF]

    def r():
        st[0] = (st[0] + 0x6D2B79F5) & 0xFFFFFFFF
        a = st[0]
        t = ((a ^ (a >> 15)) * (1 | a)) & 0xFFFFFFFF
        t = ((t + (((t ^ (t >> 7)) * (61 | t)) & 0xFFFFFFFF)) & 0xFFFFFFFF) ^ t
        return ((t ^ (t >> 14)) & 0xFFFFFFFF) / 4294967296.0
    return r


def fl(x):
    return None if x == '' else float(x)


def mean(v):
    return math.fsum(v) / len(v) if v else None


def q(reps, p):
    return reps[int(math.floor(p * (len(reps) - 1) + 0.5))] if reps else None


def ci(months, mo_list, vals, draws):
    M = len(months)
    pos = {m: n for n, m in enumerate(months)}
    sums, cnts = [[] for _ in range(M)], [0] * M
    for mo, v in zip(mo_list, vals):
        sums[pos[mo]].append(v)
        cnts[pos[mo]] += 1
    s = [math.fsum(x) for x in sums]
    reps = []
    for r in range(10000):
        a = c = 0
        a = 0.0
        for k in range(M):
            a += s[draws[r * M + k]]
            c += cnts[draws[r * M + k]]
        if c:
            reps.append(a / c)
    reps.sort()
    return q(reps, 0.025), q(reps, 0.975)


def ci_diff(months, pm, pv, qm, qv, draws):
    M = len(months)
    pos = {m: n for n, m in enumerate(months)}
    sp, cp, sq, cq = [[] for _ in range(M)], [0] * M, [[] for _ in range(M)], [0] * M
    for mo, v in zip(pm, pv):
        sp[pos[mo]].append(v)
        cp[pos[mo]] += 1
    for mo, v in zip(qm, qv):
        sq[pos[mo]].append(v)
        cq[pos[mo]] += 1
    sp, sq = [math.fsum(x) for x in sp], [math.fsum(x) for x in sq]
    reps = []
    for r in range(10000):
        a = b = 0.0
        na = nb = 0
        for k in range(M):
            m = draws[r * M + k]
            a += sp[m]
            na += cp[m]
            b += sq[m]
            nb += cq[m]
        if na and nb:
            reps.append(a / na - b / nb)
    reps.sort()
    return q(reps, 0.025), q(reps, 0.975)


def net(r, c):
    return (1.0 - c) * (1.0 - c) * (1.0 + r) - 1.0


def replay(out):
    res = json.load(open(os.path.join(out, 'results.json')))
    if 'stats' not in res:
        return {'skipped': res['decision']}
    tab = list(csv.DictReader(open(os.path.join(out, 'aligned_daily_table.csv'))))
    day_ix = {r['day']: n for n, r in enumerate(tab)}
    E = [fl(r['sol_E_close_0000']) for r in tab]
    key = [int(r['key']) for r in tab]
    ev = {r['adsh']: r for r in csv.DictReader(open(os.path.join(out, 'events.csv')))}
    tr = list(csv.DictReader(open(os.path.join(out, 'trades.csv'))))
    dec = list(csv.DictReader(open(os.path.join(out, 'decisions.csv'))))
    months = res['bootstrap']['months']
    rnd = mulberry32(8008)
    draws = [int(rnd() * len(months)) for _ in range(10000 * len(months))]
    S, bad = res['stats'], []
    NCHK[0] = 0

    def chk(name, got, want, tol=1e-12):
        NCHK[0] += 1
        if got is None or want is None:
            if got != want:
                bad.append((name, got, want))
        elif abs(got - want) > tol * max(1.0, abs(want)):
            bad.append((name, got, want))
    P = [t for t in tr if t['strategy'] == 'primary']
    Q = [t for t in tr if t['strategy'] == 'comparator']
    if any(t['status'] != 'resolved' for t in P) or any(t['delay_status'] != 'resolved' for t in P) or any(t['e'] == '' for t in P):
        # protocol: an unresolved trade stops every claim that needs it; check only that the engine left them unresolved
        crit = res['criteria']
        return {'decision': res['decision'], 'checks_failed': [] if res['decision'].startswith('INCOMPLETE') or res['decision'] == 'NOT SUPPORTED' else [('unresolved but decided', res['decision'])],
                'unresolved_primary_or_delay': True, 'criteria_none': [k for k, v in crit.items() if v is None]}
    pr = [E[day_ix[t['decision_day']] + 14] / E[day_ix[t['decision_day']]] - 1.0 for t in P]
    pm = [t['month'] for t in P]
    e = [fl(t['e']) for t in P]
    chk('mean_r', S['mean_r'], mean(pr))
    n1 = [net(v, 0.0010) for v in pr]
    chk('mean_net_S1', S['mean_net_S1'], mean(n1))
    lo, hi = ci(months, pm, n1, draws)
    chk('ci_net_S1.lo95', S['ci_net_S1']['lo95'], lo)
    chk('ci_net_S1.hi95', S['ci_net_S1']['hi95'], hi)
    lo, hi = ci(months, pm, pr, draws)
    chk('ci_r.lo95', S['ci_r']['lo95'], lo)
    lo, hi = ci(months, pm, e, draws)
    chk('ci_e.lo95', S['ci_e']['lo95'], lo)
    chk('mean_e', S['mean_e'], mean(e))
    h = len(e) // 2
    chk('mean_e_half1', S['mean_e_half1'], mean(e[:h]))
    chk('mean_e_half2', S['mean_e_half2'], mean(e[h:]))
    ed = sorted(e, reverse=True)
    chk('mean_e_without_top3', S['mean_e_without_top3'], mean(ed[3:]) if len(ed) > 3 else None)
    # C9: issuer = smallest filer CIK of each primary filing deciding that day
    iss = [sorted({min(ev[a]['ciks'].split('|')) for a in t['trigger_adsh'].split('|')}) for t in P]
    contrib = {}
    for i_s, v in zip(iss, e):
        for c in i_s:
            contrib.setdefault(c, []).append(v)
    top = max(sorted(contrib), key=lambda c: math.fsum(contrib[c]))
    keep = [(mo, v) for i_s, mo, v in zip(iss, pm, e) if top not in i_s]
    if top != S['top_issuer_cik']:
        bad.append(('top_issuer_cik', S['top_issuer_cik'], top))
    rest = mean([v for _, v in keep]) if len(keep) >= 5 else None
    chk('mean_e_without_top_issuer', S['mean_e_without_top_issuer'], rest)
    lo9, hi9 = ci(months, [m for m, _ in keep], [v for _, v in keep], draws) if len(keep) >= 5 else (None, None)
    chk('ci_e_without_top_issuer.lo95', S['ci_e_without_top_issuer']['lo95'], lo9)
    n_comp = len({c for i_s in iss for c in i_s})
    if n_comp != S['n_companies']:
        bad.append(('n_companies', S['n_companies'], n_comp))
    # drift: labelled feature-valid evaluation days
    evd = [r for r in dec if r['phase'] == 'eval' and r['feature_valid'] == '1']
    lab = [fl(r['r14']) for r in evd if r['r14'] != '']
    drift = mean(lab) if len(lab) >= 0.99 * len(evd) else None
    chk('drift.mean_r', S['drift']['mean_r'], drift)
    # delayed legs
    rd = [E[day_ix[t['decision_day']] + 15] / E[day_ix[t['decision_day']] + 1] - 1.0 for t in P]
    chk('delay_mean_net_S1', S['delay_mean_net_S1'], mean([net(v, 0.0010) for v in rd]))
    # comparator and C5
    qr = [E[day_ix[t['decision_day']] + 14] / E[day_ix[t['decision_day']]] - 1.0 for t in Q]
    qm = [t['month'] for t in Q]
    okq = len(Q) >= 10 and all(t['status'] == 'resolved' for t in Q)
    if okq:
        chk('minus_comparator', S['minus_comparator'], mean(pr) - mean(qr))
        lo5, hi5 = ci_diff(months, pm, pr, qm, qr, draws)
        chk('ci_minus_comparator.lo95', S['ci_minus_comparator']['lo95'], lo5)
        chk('ci_minus_comparator.hi95', S['ci_minus_comparator']['hi95'], hi5)
    # criteria and decision from the replayed numbers
    C = {'C1_minimum_events': len(P) >= 15 and n_comp >= 5 and len(set(pm)) >= 6,
         'C2_incremental_excess': mean(e) > 0 and S['ci_e']['lo95'] > 0,
         'C3_economic_S1': mean(n1) > 0 and ci(months, pm, n1, draws)[0] > 0,
         'C4_beats_drift': mean(pr) > max(0.0, drift),
         'C5_beats_asof_same_issuer_comparator': (mean(pr) - mean(qr) > 0 and lo5 is not None and lo5 > 0) if okq else None,
         'C6_both_halves': h >= 5 and len(e) - h >= 5 and mean(e[:h]) > 0 and mean(e[h:]) > 0,
         'C7_delayed_entry_net_S1': mean([net(v, 0.0010) for v in rd]) > 0,
         'C8_not_top3_driven': len(ed) > 3 and mean(ed[3:]) > 0,
         'C9_not_one_issuer': rest is not None and rest > 0 and lo9 is not None and lo9 > 0}
    if C != res['criteria']:
        bad.append(('criteria', {k: (res['criteria'][k], C[k]) for k in C if res['criteria'][k] != C[k]}))
    # cash legs
    def cash(legs, acct, cfn):
        Eq, hist = float(acct), []
        for a, z in legs:
            t_in, t_out = key[a] + HOUR, key[z] + HOUR
            c = cfn(hist, t_in)
            hist.append((t_in, Eq))
            pos = Eq * (1.0 - c)
            V = pos * (E[z] / E[a])
            c2 = cfn(hist, t_out)
            hist.append((t_out, V))
            Eq = V * (1.0 - c2)
        return Eq

    def kr(hist, t):
        v = math.fsum(n for tt, n in hist if t - 30 * DAY < tt < t)
        f = KRAKEN[0][1]
        for th, x in KRAKEN:
            if v >= th:
                f = x
        return f + 0.00021
    e0, eL = day_ix[res['calendar']['eval_decisions'][0]], day_ix[res['calendar']['eval_decisions'][1]]
    legs = {'primary': [(day_ix[t['decision_day']], day_ix[t['decision_day']] + 14) for t in P],
            'primary_delay': [(day_ix[t['decision_day']] + 1, day_ix[t['decision_day']] + 15) for t in P],
            'comparator': [(day_ix[t['decision_day']], day_ix[t['decision_day']] + 14) for t in Q],
            'buyhold': [(e0, eL + 14)]}
    for strat, lg in legs.items():
        if 'unresolved' in res['cash'][strat]:
            continue
        for sc, fn in (('S0', lambda h_, t_: 0.0), ('S1', lambda h_, t_: 0.0010), ('S2_kraken_dynamic', kr), ('S3', lambda h_, t_: 0.0062)):
            for acct in (1000, 10000):
                chk('cash.%s.%s.%d' % (strat, sc, acct), res['cash'][strat][sc]['usd_%d' % acct]['final'], cash(lg, acct, fn), 1e-12)
    return {'decision': res['decision'], 'checks_failed': bad, 'trades': len(P), 'comparator_trades': len(Q), 'comparisons': NCHK[0] + 1}


NCHK = [0]
summary = {}
for o in sys.argv[1:]:
    summary[o] = replay(o)
nbad = sum(len(v.get('checks_failed', [])) for v in summary.values())
print(json.dumps({'full_replays': sum(1 for v in summary.values() if 'comparisons' in v), 'comparisons': sum(v.get('comparisons', 0) for v in summary.values()), 'unresolved_cases': [os.path.basename(os.path.dirname(k)) for k, v in summary.items() if v.get('unresolved_primary_or_delay')], 'outputs': len(summary), 'replayed': sum(1 for v in summary.values() if 'checks_failed' in v), 'mismatches': nbad,
                  'details': {os.path.basename(os.path.dirname(k)): v for k, v in summary.items() if v.get('checks_failed')}}, indent=1, default=str))
