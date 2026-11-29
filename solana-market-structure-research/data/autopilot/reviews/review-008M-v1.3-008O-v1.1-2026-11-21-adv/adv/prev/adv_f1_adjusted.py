#!/usr/bin/env python3
"""F1 residual probe (008-M v1.2). The prior-only rule orders filings by EFTS file date. A primary whose filing date was
adjusted backward (EFTS file_date earlier than its acceptance; the v1.2 fixture C1 is such a row) can be 'earlier' by file date
but accepted after a later row's decision. Does its presence change that earlier-decided row?

World W1 (with P) vs W0 (without P):
  P0  ciks [A, B]  file 2025-05-01  accepted 2025-05-01 12:00 ET   3.02 -> REG primary, smallest CIK A
  C   ciks [B]     file 2025-06-03  accepted 2025-06-03 12:00 ET   non-3.02 comparator, decision 2025-06-04T00:00Z
  P   ciks [B]     file 2025-06-02  accepted 2025-06-10 12:00 ET   3.02, filing date adjusted back 8 days (ADJ)
World W2/W3: the same without P0 (role change).
usage: python3 -B -I adv_f1_adjusted.py CODE_DIR WORK_DIR OUT.json
"""
import importlib.util
import json
import os
import sys

code_dir, work, outp = sys.argv[1], sys.argv[2], sys.argv[3]
os.makedirs(work)
spec = importlib.util.spec_from_file_location('tp12', os.path.join(code_dir, 'test_p008m.py'))
tp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tp)
code = os.path.join(code_dir, 'p008m.py')
frozen_cfg = json.load(open(os.path.join(code_dir, tp.INPUTS)))
plan_bytes = open(os.path.join(code_dir, tp.PLAN), 'rb').read()
A, B = tp.cik(70), tp.cik(71)


def wrl(name, with_p0, with_p):
    s = []
    if with_p0:
        s.append(tp.spec('P0', [A, B], '2025-05-01', tp.P_ITEMS, '2025-05-01 12:00:00'))
    s.append(tp.spec('C', [B], '2025-06-03', tp.C_ITEMS, '2025-06-03 12:00:00'))
    if with_p:
        s.append(tp.spec('P', [B], '2025-06-02', tp.P_ITEMS, '2025-06-10 12:00:00'))
    if not with_p0:      # keep the stage accepted: one unrelated REG primary
        s.append(tp.spec('Z', [tp.cik(72)], '2025-04-01', tp.P_ITEMS, '2025-04-01 12:00:00'))
    return tp.assign_adsh({'name': name, 'encoding': 'ET', 'specs': s, 'extra': [], 'calib_per': 40, 'times': tp.TIMES})


FLD = ('role', 'availability', 'asof_comparator', 'earlier_resolved_primaries', 'decision_utc', 'submissions', 'fetch_cik',
       'classes_by_reading')
out = {}
for name, p0, p in (('W0_without_P', True, False), ('W1_with_P', True, True), ('W2_noP0_without_P', False, False),
                    ('W3_noP0_with_P', False, True)):
    w = wrl(name, p0, p)
    res = tp.case_world(code, work, frozen_cfg, plan_bytes, name, w, {})
    rows = {r['adsh']: r for r in (res['table'] or [])}
    keyed = {s['key']: {f: rows.get(s['adsh'], {}).get(f) for f in FLD} for s in w['specs']}
    out[name] = {'plan2': res['plan2']['status'], 'phase2_requests': [r['url'][-15:-5] for r in res['plan2'].get('phase2_requests', [])],
                 'metadata': res['meta']['status'], 'rows': keyed}
c0, c1 = out['W0_without_P']['rows']['C'], out['W1_with_P']['rows']['C']
c2, c3 = out['W2_noP0_without_P']['rows']['C'], out['W3_noP0_with_P']['rows']['C']
out['verdict'] = {
    'C_changes_when_P_added_W0_to_W1': {f: (c0[f], c1[f]) for f in FLD if c0[f] != c1[f]},
    'C_changes_when_P_added_W2_to_W3': {f: (c2[f], c3[f]) for f in FLD if c2[f] != c3[f]},
    'P_row_in_W1': out['W1_with_P']['rows']['P'],
    'note': ("C decides 2025-06-04T00:00Z. P is accepted 2025-06-10 12:00 ET (assumed public 2025-06-10 17:30Z), six days after C's "
             "decision, yet P's backward-adjusted file date 2025-06-02 < 2025-06-03 puts B on C's watch list.")}
open(outp, 'w').write(json.dumps(out, indent=1, sort_keys=True) + '\n')
print(json.dumps(out['verdict'], indent=1, sort_keys=True))
