#!/usr/bin/env python3
"""008-O probe T3b (T3 with CB on 2025-07-01, decision 2025-07-02, a flat and clear comparator day; PB file date 2025-06-30, accepted 2025-07-08 12:00 ET).
Original docstring follows.
008-O probes on synthetic fixtures only (the shipped Fx builders; frozen p008o.py and p008m.py copies).
  T1 stored metadata-008M.json: denominators and counts edited, status and results_canonical_sha256 kept -> does B0 pass, and
     what does results.json report as 008-M's denominators?
  T2 issuer split: in the single-issuer world, every second Item 3.02 filing of the flow issuer X is co-filed with a co-registrant
     W whose CIK is smaller than X's (the planted flow still follows X's filings). Same seeds 801-804.
  T3 F1 residual end to end: comparator C [B] is ELIGIBLE_ASOF only because primary P [B] carries a backward-adjusted file date;
     P is accepted six days after C's decision. Is C traded?
usage: python3 -B -I adv_008o.py O_DIR M_DIR P8_DIR WORK_DIR OUT.json
"""
import copy
import importlib.util
import json
import os
import sys

odir, mdir, p8dir, work, outp = sys.argv[1:6]
os.makedirs(work)
spec = importlib.util.spec_from_file_location('to', os.path.join(odir, 'test_p008o.py'))
to = importlib.util.module_from_spec(spec)
spec.loader.exec_module(to)
fx = to.Fx(odir, mdir, p8dir, work)
t8, tp = fx.t8, fx.tp
out = {}

# ---- T3 ----
A, B = tp.cik(70), tp.cik(71)
for variant in ('without_P', 'with_P'):
    name = 'T3-' + variant
    sp = [dict(x) for x in fx.clustered('base', 801)['specs']]
    sp.append(tp.spec('P0', [A, B], '2025-05-01', ['1.01', '3.02', '9.01'], '2025-05-01 12:00:00', docs=1))
    sp.append(tp.spec('CB', [B], '2025-07-01', ['8.01', '9.01'], '2025-07-01 12:00:00', docs=1))
    if variant == 'with_P':
        sp.append(tp.spec('PB', [B], '2025-06-30', ['3.02', '9.01'], '2025-07-08 12:00:00', docs=1))
    for x in sp:
        x.pop('adsh', None)
    wz = fx.world(name, sp)
    ad = {x['key']: x['adsh'] for x in wz['specs']}
    simz = t8.simulate(801, fx.filings(wz))
    rz, cz, sz, tz = fx.case(name, wz, simz)
    res = fx.run(rz, cz, os.path.join(work, name, 'out'))
    rows = {x['adsh']: x for x in tz}
    tr = to.read_csv(os.path.join(work, name, 'out', 'trades.csv')) if os.path.exists(os.path.join(work, name, 'out', 'trades.csv')) else []
    ev = to.read_csv(os.path.join(work, name, 'out', 'events.csv')) if os.path.exists(os.path.join(work, name, 'out', 'events.csv')) else []
    dec = to.read_csv(os.path.join(work, name, 'out', 'decisions.csv'))
    drow = [x for x in dec if x['day'] == '2025-07-02'][0]
    out.setdefault('T3_adjusted_primary_end_to_end', {})[variant] = {
        'CB_row': {k: rows[ad['CB']][k] for k in ('role', 'availability', 'asof_comparator', 'decision_utc')},
        'CB_in_events': any(e['adsh'] == ad['CB'] for e in ev),
        'comparator_trades_on_2025-07-02': [t['trigger_adsh'] for t in tr if t['strategy'] == 'comparator' and t['decision_day'] == '2025-07-02'],
        'sig_comparator_2025-07-02': drow['sig_comparator'], 'comparator_n_scheduled': res['stats']['comparator']['n_scheduled'],
        'decision': res['decision']}
open(outp, 'w').write(json.dumps(out, indent=1, sort_keys=True) + '\n')
print(json.dumps(out, indent=1, sort_keys=True))
