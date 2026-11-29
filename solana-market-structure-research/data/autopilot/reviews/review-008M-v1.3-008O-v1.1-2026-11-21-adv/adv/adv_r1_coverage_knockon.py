#!/usr/bin/env python3
"""Does a primary's coverage in its OWN recent-submissions response (which depends on how many filings its issuer made later)
change OTHER rows through the v1.3 known-date rule? 008-M v1.3 makes a primary 'known' only if its own smallest-CIK body holds
it. One recent response covers >= 1 year or 1,000 filings, so enough later filings by that CIK (any form, after the other rows'
decisions) move the primary into an older filings.files page. Worlds A and B have the same EFTS index and the same filings;
only CIK c's recent response starts later in B (as it would after many later filings by c).

  S1  P [c] 3.02 2025-03-03 REG; Cc [c] non-3.02 2025-06-03.                         Expect A: Cc ELIGIBLE_ASOF; B: Cc untimed.
  S2  P [c] 3.02 2025-03-03 REG; X [a, c] 3.02 2025-06-02, acceptance 12:00:00 in a's body and 12:00:05 in c's body.
                                                                                     Expect A: X source conflict; B: X REGULAR.
  S3  P1 [a] 3.02 2025-02-03 REG; P [c] 3.02 2025-03-03 REG; Cx [a, c] non-3.02 2025-06-03, acceptance differs in c's body.
                                                                                     Expect A: Cx unresolved; B: Cx ELIGIBLE_ASOF.
  S4  P [c] 3.02 2025-03-03 REG; Q [a, c] 3.02 2025-06-02 that a's body does not hold (no conflict anywhere).
                                                                                     Expect A: Q REGULAR (timed from c, so it
                                                                                     blocks comparator days); B: Q unresolved.
usage: python3 -B -I adv_r1_coverage_knockon.py CODE_DIR WORK_DIR OUT.json
"""
import datetime
import importlib.util
import json
import os
import sys

code_dir, work, outp = sys.argv[1], sys.argv[2], sys.argv[3]
os.makedirs(work)
spec = importlib.util.spec_from_file_location('tp13', os.path.join(code_dir, 'test_p008m.py'))
tp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tp)
code = os.path.join(code_dir, 'p008m.py')
frozen_cfg = json.load(open(os.path.join(code_dir, tp.INPUTS)))
plan_bytes = open(os.path.join(code_dir, tp.PLAN), 'rb').read()
a, c, z = tp.cik(610), tp.cik(611), tp.cik(612)
assert a < c
FLD = ('role', 'availability', 'asof_comparator', 'submissions', 'fetch_cik', 'decision_utc', 'earlier_resolved_primaries')


def scen(name):
    s = [tp.spec('Z', [z], '2025-02-10', tp.P_ITEMS, '2025-02-10 12:00:00')]          # keeps the stage accepted in every world
    if name == 'S1':
        s += [tp.spec('P', [c], '2025-03-03', tp.P_ITEMS, '2025-03-03 12:00:00'),
              tp.spec('Cc', [c], '2025-06-03', tp.C_ITEMS, '2025-06-03 12:00:00')]
    elif name == 'S2':
        s += [tp.spec('P', [c], '2025-03-03', tp.P_ITEMS, '2025-03-03 12:00:00'),
              tp.spec('X', [a, c], '2025-06-02', tp.P_ITEMS, '2025-06-02 12:00:00', sub={'conflict_cik': c, 'conflict_acc': '2025-06-02 12:00:05'})]
    elif name == 'S4':
        s += [tp.spec('P', [c], '2025-03-03', tp.P_ITEMS, '2025-03-03 12:00:00'),
              tp.spec('Q', [a, c], '2025-06-02', tp.P_ITEMS, '2025-06-02 12:00:00', sub={'where_by_cik': {a: 'none'}})]
    else:
        s += [tp.spec('P1', [a], '2025-02-03', tp.P_ITEMS, '2025-02-03 12:00:00'),
              tp.spec('P', [c], '2025-03-03', tp.P_ITEMS, '2025-03-03 12:00:00'),
              tp.spec('Cx', [a, c], '2025-06-03', tp.C_ITEMS, '2025-06-03 12:00:00', sub={'conflict_cik': c, 'conflict_acc': '2025-06-03 12:00:05'})]
    return s


out = {}
for name in ('S1', 'S2', 'S3', 'S4'):
    out[name] = {}
    for world in ('A_P_in_recent', 'B_P_in_older_page'):
        specs = [dict(x) for x in scen(name)]
        w = {'name': name, 'encoding': 'ET', 'specs': specs, 'extra': [], 'calib_per': 40, 'times': tp.TIMES}
        if world.startswith('B'):
            for x in specs:
                if x['key'] == 'P':
                    x['sub'] = {'where_by_cik': {c: 'files'}}
            w['calib_start'] = {c: datetime.date(2025, 4, 1)}             # c's recent response now starts 2025-04-01
        w = tp.assign_adsh(w)
        res = tp.case_world(code, work, frozen_cfg, plan_bytes, '%s-%s' % (name, world), w, {})
        rows = {r['adsh']: r for r in (res['table'] or [])}
        out[name][world] = {'metadata': res['meta']['status'],
                            'coverage_c': res['meta'].get('coverage_by_cik', {}).get(c),
                            'rows': {x['key']: {f: rows.get(x['adsh'], {}).get(f) for f in FLD} for x in w['specs']}}
    A, B = out[name]['A_P_in_recent']['rows'], out[name]['B_P_in_older_page']['rows']
    out[name]['changed_rows_other_than_P'] = {k: {f: (A[k][f], B[k][f]) for f in FLD if A[k][f] != B[k][f]}
                                              for k in A if k != 'P' and A[k] != B[k]}
open(outp, 'w').write(json.dumps(out, indent=1, sort_keys=True) + '\n')
print(json.dumps({n: out[n]['changed_rows_other_than_P'] for n in out}, indent=1, sort_keys=True))
