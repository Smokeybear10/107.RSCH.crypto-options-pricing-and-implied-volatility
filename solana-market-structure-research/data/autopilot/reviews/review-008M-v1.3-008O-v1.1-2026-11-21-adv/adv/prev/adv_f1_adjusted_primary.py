#!/usr/bin/env python3
"""F1 residual, primary variant (the v1.1 review's case A2 with a backward-adjusted file date).
  X1  ciks [X, Y]  file 2025-04-01  accepted 2025-04-01 12:00 ET   3.02; in X's body it lies in an older filings.files page
                                                                  (X's recent response starts 2025-07-01) -> UNKNOWN from X
  PY  ciks [Y]     file 2025-03-31  accepted 2025-04-08 12:00 ET   3.02, filing date adjusted back to 2025-03-31 (ADJ)
Without PY, X1 is UNKNOWN_OUTSIDE_RECENT_COVERAGE. With PY (accepted six days after X1's decision 2025-04-02T00:00Z), Y joins
X1's watch list from 2025-03-31 and X1 is timed from Y's body.
usage: python3 -B -I adv_f1_adjusted_primary.py CODE_DIR WORK_DIR OUT.json
"""
import datetime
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
X, Y = tp.cik(60), tp.cik(61)
out = {}
for with_py in (False, True):
    s = [tp.spec('X1', [X, Y], '2025-04-01', tp.P_ITEMS, '2025-04-01 12:00:00', sub={'where_by_cik': {X: 'files'}})]
    if with_py:
        s.append(tp.spec('PY', [Y], '2025-03-31', tp.P_ITEMS, '2025-04-08 12:00:00'))
    w = tp.assign_adsh({'name': 'adjA2', 'encoding': 'ET', 'specs': s, 'extra': [], 'calib_per': 40, 'times': tp.TIMES,
                        'calib_start': {X: datetime.date(2025, 7, 1)}})
    name = 'with_PY' if with_py else 'without_PY'
    res = tp.case_world(code, work, frozen_cfg, plan_bytes, name, w, {})
    rows = {r['adsh']: r for r in (res['table'] or [])}
    out[name] = {'metadata': res['meta']['status'],
                 'rows': {x['key']: {k: rows[x['adsh']][k] for k in ('role', 'availability', 'submissions', 'fetch_cik', 'decision_utc')}
                          for x in w['specs']}}
open(outp, 'w').write(json.dumps(out, indent=1, sort_keys=True) + '\n')
print(json.dumps(out, indent=1, sort_keys=True))
