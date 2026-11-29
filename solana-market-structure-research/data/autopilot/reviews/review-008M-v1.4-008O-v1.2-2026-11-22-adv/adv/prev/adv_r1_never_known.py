#!/usr/bin/env python3
"""The 'never known' half of the R1 repair. The reviewer's world 2 (P0 [A, B] REG 2025-05-01; comparator C [B] 2025-06-03;
backdated primary P [B] filed 2025-06-02, accepted 2025-06-10), but P cannot be read from its own smallest-CIK body:
  v_missing  P's acceptanceDateTime is empty in B's body
  v_none     B's body does not hold P (not found)
v1.3 must leave C exactly as without P. The same worlds are run against a copy of p008m.py whose only change is that a primary
absent from its own body is known on its EFTS file date (the mutant known_date_falls_back_to_file_date, which the frozen suite
does not catch).
usage: python3 -B -I adv_r1_never_known.py CODE_DIR MUTANT_DIR WORK_DIR OUT.json
"""
import importlib.util
import json
import os
import sys

code_dir, mut_dir, work, outp = sys.argv[1:5]
os.makedirs(work)
spec = importlib.util.spec_from_file_location('tp13', os.path.join(code_dir, 'test_p008m.py'))
tp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tp)
frozen_cfg = json.load(open(os.path.join(code_dir, tp.INPUTS)))
plan_bytes = open(os.path.join(code_dir, tp.PLAN), 'rb').read()
A, B = tp.cik(70), tp.cik(71)


def specs(variant):
    s = [tp.spec('P0', [A, B], '2025-05-01', tp.P_ITEMS, '2025-05-01 12:00:00'),
         tp.spec('C', [B], '2025-06-03', tp.C_ITEMS, '2025-06-03 12:00:00')]
    if variant == 'v_missing':
        s.append(tp.spec('P', [B], '2025-06-02', tp.P_ITEMS, ''))
    elif variant == 'v_none':
        s.append(tp.spec('P', [B], '2025-06-02', tp.P_ITEMS, '2025-06-10 12:00:00', sub={'where_by_cik': {B: 'none'}}))
    return s


out = {}
for label, cdir in (('v1.3', code_dir), ('mutant_fallback_to_file_date', mut_dir)):
    code = os.path.join(cdir, 'p008m.py')
    out[label] = {}
    for variant in ('without_P', 'v_missing', 'v_none'):
        w = tp.assign_adsh({'name': variant, 'encoding': 'ET', 'specs': specs(variant), 'extra': [], 'calib_per': 40, 'times': tp.TIMES})
        res = tp.case_world(code, work, frozen_cfg, plan_bytes, '%s-%s' % (label, variant), w, {})
        rows = {r['adsh']: r for r in (res['table'] or [])}
        out[label][variant] = {x['key']: {f: rows[x['adsh']][f] for f in ('role', 'availability', 'asof_comparator', 'decision_utc')}
                               for x in w['specs']}
    base = out[label]['without_P']['C']
    out[label]['C_unchanged_by_P'] = {v: out[label][v]['C'] == base for v in ('v_missing', 'v_none')}
open(outp, 'w').write(json.dumps(out, indent=1, sort_keys=True) + '\n')
print(json.dumps({k: (v['C_unchanged_by_P'], {x: v[x]['C'] for x in ('without_P', 'v_missing', 'v_none')}) for k, v in out.items()}, indent=1, sort_keys=True))
