#!/usr/bin/env python3
"""F1 residuals in 008-M v1.4: does the body-agreement gate (section 3c) close every coverage path the review named?

Worlds use the shipped fixture builders (test_p008m.py) and run the frozen p008m.py (plan2, then metadata) as subprocesses.
CIKs a < c (and d < a < b for W4). "A" is the early capture: every row in every recent response. Later worlds differ from A
only in how far back CIK c's (or a's) recent response reaches, as after many later filings by that CIK.

  W1  (S2 extended)  P [c] 3.02 2025-03-03; X [a, c] 3.02 2025-06-02, acceptance 12:00:00 in a's body, 12:00:05 in c's.
        A   : c's recent covers P and X                      -> X source conflict (exempt), stage accepted
        B   : c's recent starts 2025-04-01 (after P)          -> the reviewer's world B: gate expected
        B2  : c's recent starts 2025-07-01 (after P and X)    -> ? (X's disagreeing row is now in c's older page)
  W2  (S3 extended)  P1 [a] 3.02 2025-02-03; P [c] 2025-03-03; Cx [a, c] non-3.02 2025-06-03, conflicting in c's body.
        A / B / B2 as in W1.
  W3  (S4 variant)   P [c] 3.02 2025-03-03; Q [a, c] 3.02 2025-06-02 that a's body cannot hold (a's recent starts
        2025-07-01, Q in a's older page), c's body holds Q. Pe [e] 3.02 2025-02-04, Ce [e] non-3.02 2025-06-04 (in Q's window).
        A   : c's recent covers P and Q
        B   : c's recent starts 2025-04-01 (after P, before Q)
  W4  (A_CONFLICT exemption) P0 [d, a] 3.02 2025-03-03 (smallest d); Pb [b] 3.02 2025-04-01; X [a, b] 3.02 2025-06-02 accepted
        2025-06-02 12:00 in a's body but 2025-06-06 12:00 in b's body (same filing date); R [a] non-3.02 2025-06-04.
        with_X / without_X / with_X_swapped (a's body says 06-06, b's says 06-02)
  W5  (coverage boundary) Pa [a] 3.02 2025-03-03; Pc [c] 3.02 2025-08-04; Y [a, c] non-3.02 2025-06-25 in c's older page and
        a's recent. c's recent starts 2025-07-01. plain / with one 13(b)-style row in c's recent (filing date 2025-06-20,
        accepted 2025-07-01).

usage: python3 -B -I adv_f1_residual_worlds.py CODE_DIR WORK_DIR OUT.json
"""
import datetime
import importlib.util
import json
import os
import sys

code_dir, work, outp = sys.argv[1], sys.argv[2], sys.argv[3]
os.makedirs(work)
spec_ = importlib.util.spec_from_file_location('tp_adv', os.path.join(code_dir, 'test_p008m.py'))
tp = importlib.util.module_from_spec(spec_)
spec_.loader.exec_module(tp)
code = os.path.join(code_dir, 'p008m.py')
frozen_cfg = json.load(open(os.path.join(code_dir, tp.INPUTS)))
plan_bytes = open(os.path.join(code_dir, tp.PLAN), 'rb').read()
S = tp.spec
PI, CI = tp.P_ITEMS, tp.C_ITEMS
a, c, z, e = tp.cik(610), tp.cik(611), tp.cik(612), tp.cik(613)
d4, a4, b4 = tp.cik(620), tp.cik(621), tp.cik(622)
assert a < c and d4 < a4 < b4
FLD = ('role', 'availability', 'asof_comparator', 'submissions', 'fetch_cik', 'decision_utc', 'earlier_resolved_primaries')
real_calibration = tp.calibration
INJECT = {}


def calibration(ciks, per, times, start=None):          # optional extra rows in one CIK's recent response (W5)
    out = real_calibration(ciks, per, times, start)
    for cc, rows in INJECT.items():
        if cc in out:
            out[cc] = out[cc] + rows
    return out


tp.calibration = calibration


def run_world(tag, specs, calib_start=None, inject=None):
    INJECT.clear()
    INJECT.update(inject or {})
    w = {'name': tag, 'encoding': 'ET', 'specs': specs, 'extra': [], 'calib_per': 40, 'times': tp.TIMES}
    if calib_start:
        w['calib_start'] = calib_start
    w = tp.assign_adsh(w)
    res = tp.case_world(code, work, frozen_cfg, plan_bytes, tag, w, {})
    rows = {r['adsh']: r for r in (res['table'] or [])}
    m = res['meta']
    return {'metadata': m['status'], 'problems': m.get('problems'),
            'coverage': {k: {kk: v[kk] for kk in ('complete_per_api', 'recent_min_filing_date')} for k, v in (m.get('coverage_by_cik') or {}).items()},
            'rows': {x['key']: {f: rows.get(x['adsh'], {}).get(f) for f in FLD} for x in w['specs']}}


def zrow():
    return S('Z', [z], '2025-02-10', PI, '2025-02-10 12:00:00')


out = {'code_sha256': __import__('hashlib').sha256(open(code, 'rb').read()).hexdigest()}

# W1 and W2: the reviewer's S2 / S3, plus a world where the disputed accession also left c's recent response
for wn in ('W1', 'W2'):
    out[wn] = {}
    for variant, start, in_files in (('A', None, ()), ('B', datetime.date(2025, 4, 1), ('P',)), ('B2', datetime.date(2025, 7, 1), ('P', 'X', 'Cx'))):
        sp = [zrow(), S('P', [c], '2025-03-03', PI, '2025-03-03 12:00:00')]
        if wn == 'W1':
            sp.append(S('X', [a, c], '2025-06-02', PI, '2025-06-02 12:00:00', sub={'conflict_cik': c, 'conflict_acc': '2025-06-02 12:00:05'}))
        else:
            sp.insert(1, S('P1', [a], '2025-02-03', PI, '2025-02-03 12:00:00'))
            sp.append(S('Cx', [a, c], '2025-06-03', CI, '2025-06-03 12:00:00', sub={'conflict_cik': c, 'conflict_acc': '2025-06-03 12:00:05'}))
        for x in sp:
            if x['key'] in in_files:
                x['sub'] = dict(x['sub'], where_by_cik={c: 'files'})
        out[wn][variant] = run_world('%s-%s' % (wn, variant), sp, {c: start} if start else None)

# W3: a co-registrant primary outside its own smallest-CIK coverage, timed from c only while P is known
out['W3'] = {}
for variant, cstart, p_files in (('A', None, False), ('B', datetime.date(2025, 4, 1), True)):
    sp = [zrow(), S('Pe', [e], '2025-02-04', PI, '2025-02-04 12:00:00'),
          S('P', [c], '2025-03-03', PI, '2025-03-03 12:00:00', sub={'where_by_cik': {c: 'files'}} if p_files else None),
          S('Q', [a, c], '2025-06-02', PI, '2025-06-02 12:00:00', sub={'where_by_cik': {a: 'files'}}),
          S('Ce', [e], '2025-06-04', CI, '2025-06-04 12:00:00')]
    st = {a: datetime.date(2025, 7, 1)}
    if cstart:
        st[c] = cstart
    out['W3'][variant] = run_world('W3-' + variant, sp, st)

# W4: the A_CONFLICT exemption keeps a conflicted primary's own-body known date
out['W4'] = {}
for variant in ('with_X', 'without_X', 'with_X_swapped'):
    sp = [zrow(), S('P0', [d4, a4], '2025-03-03', PI, '2025-03-03 12:00:00'), S('Pb', [b4], '2025-04-01', PI, '2025-04-01 12:00:00'),
          S('R', [a4], '2025-06-04', CI, '2025-06-04 12:00:00')]
    if variant == 'with_X':
        sp.append(S('X', [a4, b4], '2025-06-02', PI, '2025-06-02 12:00:00', sub={'conflict_cik': b4, 'conflict_acc': '2025-06-06 12:00:00'}))
    elif variant == 'with_X_swapped':
        sp.append(S('X', [a4, b4], '2025-06-02', PI, '2025-06-06 12:00:00', sub={'conflict_cik': b4, 'conflict_acc': '2025-06-02 12:00:00'}))
    out['W4'][variant] = run_world('W4-' + variant, sp)

# W5: a 13(b)-style row inside c's recent response lowers c's coverage boundary below its true start
out['W5'] = {}
for variant in ('plain', 'backdated_row_in_c_recent'):
    sp = [zrow(), S('Pa', [a], '2025-03-03', PI, '2025-03-03 12:00:00'), S('Pc', [c], '2025-08-04', PI, '2025-08-04 12:00:00'),
          S('Y', [a, c], '2025-06-25', CI, '2025-06-25 12:00:00', sub={'where_by_cik': {c: 'files'}})]
    inj = {c: [{'an': '0009999999-25-999999', 'fd': '2025-06-20', 'acc': '2025-07-01 12:00:00', 'form': '8-K', 'items': '8.01'}]} \
        if variant != 'plain' else None
    out['W5'][variant] = run_world('W5-' + variant, sp, {c: datetime.date(2025, 7, 1)}, inj)

open(outp, 'w').write(json.dumps(out, indent=1, sort_keys=True) + '\n')
brief = {}
for wn in ('W1', 'W2', 'W3', 'W4', 'W5'):
    brief[wn] = {v: {'metadata': r['metadata'], 'rows': {k: (x['role'], x['availability'], x['asof_comparator']) for k, x in r['rows'].items() if k != 'Z'}}
                 for v, r in out[wn].items()}
print(json.dumps(brief, indent=1, sort_keys=True))
