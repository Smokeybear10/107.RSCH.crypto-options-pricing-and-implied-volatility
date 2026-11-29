#!/usr/bin/env python3
"""S3 of adv_r1_coverage_knockon.py end to end in 008-O v1.1 (shipped Fx builders; frozen p008o.py and p008m.py copies).
The null world (seed 801) plus three filings:
  P1 [a] 3.02 2025-05-01 REG; P [c] 3.02 2025-05-15 REG; Cx [a, c] non-3.02 2025-07-01 (decision 2025-07-02, a flat day with no
  resolved primary in the 14 days before it), whose acceptance in c's body differs by 5 s from a's body.
World A: P lies in c's recent response. World B: c's recent response starts 2025-06-01 (as after many later filings by c), so P
lies in an older page. EFTS, prices and every other filing are identical. Is Cx traded?
usage: python3 -B -I adv_r1_coverage_knockon_008o.py O_DIR M_DIR P8_DIR WORK_DIR OUT.json
"""
import datetime
import importlib.util
import json
import os
import sys

odir, mdir, p8dir, work, outp = sys.argv[1:6]
os.makedirs(work)
spec = importlib.util.spec_from_file_location('to11', os.path.join(odir, 'test_p008o.py'))
to = importlib.util.module_from_spec(spec)
spec.loader.exec_module(to)
fx = to.Fx(odir, mdir, p8dir, work)
t8, tp = fx.t8, fx.tp
a, c = tp.cik(610), tp.cik(611)
out = {}
for world in ('A_P_in_recent', 'B_P_in_older_page'):
    name = 'knockon-' + world
    sp = [dict(x) for x in fx.clustered('base', 801)['specs']]
    sp.append(tp.spec('P1', [a], '2025-05-01', ['1.01', '3.02', '9.01'], '2025-05-01 12:00:00', docs=1))
    sp.append(tp.spec('P', [c], '2025-05-15', ['1.01', '3.02', '9.01'], '2025-05-15 12:00:00', docs=1,
                      sub={'where_by_cik': {c: 'files'}} if world.startswith('B') else None))
    sp.append(tp.spec('Cx', [a, c], '2025-07-01', ['8.01', '9.01'], '2025-07-01 12:00:00', docs=1,
                      sub={'conflict_cik': c, 'conflict_acc': '2025-07-01 12:00:05'}))
    for x in sp:
        x.pop('adsh', None)
    w = fx.world(name, sp)
    if world.startswith('B'):
        w['calib_start'] = {c: datetime.date(2025, 6, 1)}
    ad = {x['key']: x['adsh'] for x in w['specs']}
    sim = t8.simulate(801, fx.filings(w))
    root, cpath, stored, table = fx.case(name, w, sim)
    res = fx.run(root, cpath, os.path.join(work, name, 'out'))
    rows = {x['adsh']: x for x in table}
    o = os.path.join(work, name, 'out')
    tr = to.read_csv(os.path.join(o, 'trades.csv')) if os.path.exists(os.path.join(o, 'trades.csv')) else []
    ev = to.read_csv(os.path.join(o, 'events.csv')) if os.path.exists(os.path.join(o, 'events.csv')) else []
    dec = {x['day']: x for x in to.read_csv(os.path.join(o, 'decisions.csv'))} if os.path.exists(os.path.join(o, 'decisions.csv')) else {}
    out[world] = {'metadata_status': stored['status'], 'decision': res['decision'],
                  'rows': {k: {f: rows[ad[k]][f] for f in ('role', 'availability', 'asof_comparator', 'decision_utc')} for k in ('P1', 'P', 'Cx')},
                  'Cx_in_events': any(e['adsh'] == ad['Cx'] for e in ev),
                  'sig_comparator_2025-07-02': dec.get('2025-07-02', {}).get('sig_comparator'),
                  'comparator_trade_on_2025-07-02': [t['trigger_adsh'] for t in tr if t['strategy'] == 'comparator' and t['decision_day'] == '2025-07-02'],
                  'comparator_n_scheduled': (res.get('stats') or {}).get('comparator', {}).get('n_scheduled'),
                  'C5': (res.get('criteria') or {}).get('C5_beats_asof_same_issuer_comparator')}
open(outp, 'w').write(json.dumps(out, indent=1, sort_keys=True) + '\n')
print(json.dumps(out, indent=1, sort_keys=True))
