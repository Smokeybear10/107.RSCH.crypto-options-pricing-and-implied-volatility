#!/usr/bin/env python3
"""F1 residuals of 008-M v1.4 end to end in 008-O v1.2 (shipped Fx builders; frozen p008o.py and p008m.py copies). Base: the
null world, seed 801 (as in the previous review's adv_r1_coverage_knockon_008o.py), where 2025-07-02 is a flat comparator day.

  S3x  P1 [a] 3.02 2025-05-01; P [c] 3.02 2025-05-15; Cx [a, c] non-3.02 2025-07-01 whose acceptance in c's body differs by 5 s.
       A : c's recent response covers P and Cx.   B : it starts 2025-06-01 (P in an older page; the review's world B).
       B2: it starts 2025-07-15 (P and Cx in an older page), as after still more later filings by c.
  S4x  P [c] 3.02 2025-05-15; Q [a, c] 3.02 2025-06-25 that a's body cannot hold (a's recent response starts 2025-07-15);
       c's body holds Q. Pe [e] 3.02 2025-05-01; Ce [e] non-3.02 2025-07-01. No body disagrees about anything.
       A : c's recent response covers P.   B : it starts 2025-06-01 (P in an older page).
  EX   P0 [d, a] 3.02 2025-05-01 (smallest d); Pb [b] 3.02 2025-05-15; X [a, b] 3.02 2025-06-30, accepted 2025-06-30 12:00 in a's
       body but 2025-07-03 12:00 in b's body; R [a] non-3.02 2025-07-01.
       with_X: as stated.   with_X_swapped: a's body says 2025-07-03 and b's says 2025-06-30.
usage: python3 -B -I adv_f1_residual_008o.py O_DIR M_DIR P8_DIR WORK_DIR OUT.json
"""
import datetime
import importlib.util
import json
import os
import sys

odir, mdir, p8dir, work, outp = sys.argv[1:6]
os.makedirs(work)
spec = importlib.util.spec_from_file_location('to12', os.path.join(odir, 'test_p008o.py'))
to = importlib.util.module_from_spec(spec)
spec.loader.exec_module(to)
fx = to.Fx(odir, mdir, p8dir, work)
t8, tp = fx.t8, fx.tp
a, c, e = tp.cik(610), tp.cik(611), tp.cik(613)
d4, a4, b4 = tp.cik(620), tp.cik(621), tp.cik(622)
PI, CI = ['1.01', '3.02', '9.01'], ['8.01', '9.01']
S = tp.spec


def scenario(name, variant):
    sp, start = [], {}
    if name == 'S3x':
        files = {'A': (), 'B': ('P',), 'B2': ('P', 'Cx')}[variant]
        sp = [S('P1', [a], '2025-05-01', PI, '2025-05-01 12:00:00', docs=1),
              S('P', [c], '2025-05-15', PI, '2025-05-15 12:00:00', docs=1),
              S('Cx', [a, c], '2025-07-01', CI, '2025-07-01 12:00:00', docs=1, sub={'conflict_cik': c, 'conflict_acc': '2025-07-01 12:00:05'})]
        for x in sp:
            if x['key'] in files:
                x['sub'] = dict(x['sub'], where_by_cik={c: 'files'})
        if variant != 'A':
            start[c] = datetime.date(2025, 6, 1) if variant == 'B' else datetime.date(2025, 7, 15)
        keys = ('P1', 'P', 'Cx')
    elif name == 'S4x':
        sp = [S('Pe', [e], '2025-05-01', PI, '2025-05-01 12:00:00', docs=1),
              S('P', [c], '2025-05-15', PI, '2025-05-15 12:00:00', docs=1, sub={'where_by_cik': {c: 'files'}} if variant == 'B' else None),
              S('Q', [a, c], '2025-06-25', PI, '2025-06-25 12:00:00', docs=1, sub={'where_by_cik': {a: 'files'}}),
              S('Ce', [e], '2025-07-01', CI, '2025-07-01 12:00:00', docs=1)]
        start[a] = datetime.date(2025, 7, 15)
        if variant == 'B':
            start[c] = datetime.date(2025, 6, 1)
        keys = ('Pe', 'P', 'Q', 'Ce')
    else:
        own, other = (('2025-06-30 12:00:00', '2025-07-03 12:00:00') if variant == 'with_X' else ('2025-07-03 12:00:00', '2025-06-30 12:00:00'))
        sp = [S('P0', [d4, a4], '2025-05-01', PI, '2025-05-01 12:00:00', docs=1),
              S('Pb', [b4], '2025-05-15', PI, '2025-05-15 12:00:00', docs=1),
              S('X', [a4, b4], '2025-06-30', PI, own, docs=1, sub={'conflict_cik': b4, 'conflict_acc': other}),
              S('R', [a4], '2025-07-01', CI, '2025-07-01 12:00:00', docs=1)]
        keys = ('P0', 'Pb', 'X', 'R')
    return sp, start, keys


out = {}
for name, variants in (('S3x', ('A', 'B', 'B2')), ('S4x', ('A', 'B')), ('EX', ('with_X', 'with_X_swapped'))):
    out[name] = {}
    for variant in variants:
        tag = '%s-%s' % (name, variant)
        extra, start, keys = scenario(name, variant)
        sp = [dict(x) for x in fx.clustered('base', 801)['specs']] + extra
        for x in sp:
            x.pop('adsh', None)
        w = fx.world(tag, sp)
        if start:
            w['calib_start'] = start
        ad = {x['key']: x['adsh'] for x in w['specs']}
        sim = t8.simulate(801, fx.filings(w))
        root, cpath, stored, table = fx.case(tag, w, sim)
        o = os.path.join(work, tag, 'out')
        res = fx.run(root, cpath, o)
        rows = {x['adsh']: x for x in (table or [])}
        tr = to.read_csv(os.path.join(o, 'trades.csv')) if os.path.exists(os.path.join(o, 'trades.csv')) else []
        dec = {x['day']: x for x in to.read_csv(os.path.join(o, 'decisions.csv'))} if os.path.exists(os.path.join(o, 'decisions.csv')) else {}
        st = res.get('stats') or {}
        out[name][variant] = {
            'metadata_status': stored['status'] if stored else None, 'decision': res.get('decision'),
            'gates_B0': (res.get('gates', {}).get('B', {}).get('B0_metadata_reproduced_and_accepted') or {}).get('pass'),
            'rows': {k: {f: rows.get(ad[k], {}).get(f) for f in ('role', 'availability', 'asof_comparator', 'decision_utc')} for k in keys},
            'primary_trades_by_key': {k: [t['decision_day'] for t in tr if t['strategy'] == 'primary' and ad[k] in t['trigger_adsh'].split('|')] for k in keys},
            'comparator_trades_by_key': {k: [t['decision_day'] for t in tr if t['strategy'] == 'comparator' and ad[k] in t['trigger_adsh'].split('|')] for k in keys},
            'sig_comparator_2025-07-02': dec.get('2025-07-02', {}).get('sig_comparator'),
            'primary_n_scheduled': st.get('n_scheduled'), 'comparator_n_scheduled': (st.get('comparator') or {}).get('n_scheduled'),
            'C5': (res.get('criteria') or {}).get('C5_beats_asof_same_issuer_comparator')}
open(outp, 'w').write(json.dumps(out, indent=1, sort_keys=True) + '\n')
for name in out:
    for v, r in out[name].items():
        print(name, v, r['metadata_status'], r['decision'], 'primary trades', {k: x for k, x in r['primary_trades_by_key'].items() if x},
              'comparator trades', {k: x for k, x in r['comparator_trades_by_key'].items() if x}, 'n_cmp', r['comparator_n_scheduled'],
              'sig_cmp_0702', r['sig_comparator_2025-07-02'])
