#!/usr/bin/env python3
"""(Adapted for 008-O v1.1 by the v1.3 reviewer: T1 records the B0 gate instead of assuming it passes.)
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

# ---- T1 ----
w = fx.clustered('T1', 801)
sim = t8.simulate(801, fx.filings(w))
root, cpath, stored, table = fx.case('T1', w, sim)
mp = os.path.join(root, to.VDIR, 'metadata-out-001', 'metadata-008M.json')
j = json.load(open(mp))
true_den = copy.deepcopy(j['denominators'])
j['denominators']['PRIMARY_PROXY_3_02']['accessions'] += 1000
j['denominators']['PRIMARY_PROXY_3_02']['availability']['UNRESOLVED_TIMEZONE_READING_DEPENDENT'] = 0
j['counts']['resolved_primary_accessions'] = 999
open(mp, 'w').write(json.dumps(j, indent=2, sort_keys=True) + '\n')
r = fx.run(root, cpath, os.path.join(work, 'T1', 'out'))
ec = r['gates']['B'].get('event_counts')
out['T1_tampered_denominators'] = {'B0_pass': r['gates']['B']['B0_metadata_reproduced_and_accepted']['pass'], 'decision': r['decision'],
                                   'B0_problems': r['gates']['B']['B0_metadata_reproduced_and_accepted']['problems'],
                                   'event_counts_reported': ec is not None, 'outcome_keys': [k for k in ('stats', 'criteria', 'cash') if k in r]}
if ec is not None:
  out['T1_tampered_denominators'].update({
    'B0_pass': r['gates']['B']['B0_metadata_reproduced_and_accepted']['pass'], 'decision': r['decision'],
    'reported_primary_accessions': ec['metadata_denominators']['PRIMARY_PROXY_3_02']['accessions'],
    'true_primary_accessions': true_den['PRIMARY_PROXY_3_02']['accessions'],
    'reported_reading_dependent': ec['metadata_denominators']['PRIMARY_PROXY_3_02']['availability'].get('UNRESOLVED_TIMEZONE_READING_DEPENDENT'),
    'true_reading_dependent': true_den['PRIMARY_PROXY_3_02']['availability'].get('UNRESOLVED_TIMEZONE_READING_DEPENDENT'),
    'reported_resolved_primary_accessions': ec['metadata_counts']['resolved_primary_accessions'],
    'actual_primary_candidates': ec['primary_candidates']})

# ---- T2 ----
X, W = fx.iss[0], tp.cik(299)
assert W < X
out['T2_issuer_split'] = {'X': X, 'W': W, 'seeds': {}}
for sd in (801, 802, 803, 804):
    for variant in ('as_shipped', 'split'):
        name = 'T2-%s-s%d' % (variant, sd)
        wv = fx.clustered(name, sd)
        flow_ciks = {}
        k = 0
        for s in wv['specs']:
            flow_ciks[s['key']] = s['ciks'][0]
            if variant == 'split' and s['ciks'] == [X] and '3.02' in s['items']:
                k += 1
                if k % 2 == 0:
                    s['ciks'] = sorted([W, X])
        for s in wv['specs']:
            s.pop('adsh', None)
        wv = fx.world(name, wv['specs'])
        fil = [{'form': '8-K', 'file_date': s['fd'], 'items': s['items'], 'cik': flow_ciks[s['key']], 'adsh': s['adsh']} for s in wv['specs']]
        simv = t8.simulate(sd, fil, kappa=0.020, only_cik=X)
        rv, cv, sv, tv = fx.case(name, wv, simv)
        res = fx.run(rv, cv, os.path.join(work, name, 'out'))
        st = res.get('stats', {})
        out['T2_issuer_split']['seeds'].setdefault(str(sd), {})[variant] = {
            'decision': res['decision'], 'C1': (res.get('criteria') or {}).get('C1_minimum_events'),
            'C9': (res.get('criteria') or {}).get('C9_not_one_issuer'), 'n_companies': st.get('n_companies'),
            'top_issuer_cik': st.get('top_issuer_cik'), 'top_issuer_trades': st.get('top_issuer_trades'), 'n_scheduled': st.get('n_scheduled'),
            'failed': [c for c, v in (res.get('criteria') or {}).items() if v is False]}

# ---- T3 ----
A, B = tp.cik(70), tp.cik(71)
for variant in ('without_P', 'with_P'):
    name = 'T3-' + variant
    sp = [dict(x) for x in fx.clustered('base', 801)['specs']]
    sp.append(tp.spec('P0', [A, B], '2025-05-01', ['1.01', '3.02', '9.01'], '2025-05-01 12:00:00', docs=1))
    sp.append(tp.spec('CB', [B], '2025-06-03', ['8.01', '9.01'], '2025-06-03 12:00:00', docs=1))
    if variant == 'with_P':
        sp.append(tp.spec('PB', [B], '2025-06-02', ['3.02', '9.01'], '2025-06-10 12:00:00', docs=1))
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
    drow = [x for x in dec if x['day'] == '2025-06-04'][0]
    out.setdefault('T3_adjusted_primary_end_to_end', {})[variant] = {
        'CB_row': {k: rows[ad['CB']][k] for k in ('role', 'availability', 'asof_comparator', 'decision_utc')},
        'CB_in_events': any(e['adsh'] == ad['CB'] for e in ev),
        'comparator_trades_on_2025-06-04': [t['trigger_adsh'] for t in tr if t['strategy'] == 'comparator' and t['decision_day'] == '2025-06-04'],
        'sig_comparator_2025-06-04': drow['sig_comparator'], 'comparator_n_scheduled': res['stats']['comparator']['n_scheduled'],
        'decision': res['decision']}
open(outp, 'w').write(json.dumps(out, indent=1, sort_keys=True) + '\n')
print(json.dumps(out, indent=1, sort_keys=True))
