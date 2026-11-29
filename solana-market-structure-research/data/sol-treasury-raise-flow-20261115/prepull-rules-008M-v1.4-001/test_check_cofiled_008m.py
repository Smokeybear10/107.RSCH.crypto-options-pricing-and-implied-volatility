#!/usr/bin/env python3
"""Fixtures for check_cofiled_008m.py (pre-pull rule R2; review N1). Synthetic only: no network, no real data, no prices.

Each world is built with the frozen 008-M v1.4 fixture builders and run through the frozen p008m.py (plan2, Phase 2, metadata),
then the check runs on its outputs. The worlds are the review's N1 and N5 worlds (W1 A and B2, W3 B, W4, W5) plus three of
our own: single-CIK filings with an unfetched co-registrant, a clean co-filing, and a co-filing that lies in both recent
responses but before the end of one CIK's older pages. Each world's 008-M status is checked first, so that every case reaches
the path it is meant to test. Then five mutants of the check are run on the same outputs; each must fail an expectation.

usage: python -B -I test_check_cofiled_008m.py --check CHECK_PY --m-dir V14_DIR --work NEW_DIR --out RESULT.json
"""
import datetime
import hashlib
import importlib.util
import json
import os
import platform
import subprocess
import sys

ACC = 'METADATA_ACCEPTED_ASSUMED_LAG_SCREEN_ONLY'
GATE = 'DATA_GATE_N1_COFILED_PRIMARY_ISSUERS'
MUTANTS = [
    ('conflict_rows_exempt', [("    listed = [r for r in rows if len(set(c for c in r['ciks'].split(';') if c) & fetched) >= 2]",
                               "    listed = [r for r in rows if len(set(c for c in r['ciks'].split(';') if c) & fetched) >= 2\n"
                               "              and r['availability'] != 'UNRESOLVED_SOURCE_CONFLICT']")]),
    ('coverage_unchecked', [("        clear = same and all(v['inside_coverage'] for v in per.values())", "        clear = same")]),
    ('older_page_end_ignored', [("                                                                and (last_to is None or r['file_date'] > last_to))",
                                 "                                                                )")]),
    ('one_fetched_cik_enough', [("    listed = [r for r in rows if len(set(c for c in r['ciks'].split(';') if c) & fetched) >= 2]",
                                 "    listed = [r for r in rows if len(set(c for c in r['ciks'].split(';') if c) & fetched) >= 1]")]),
    ('rows_unchecked', [("        same = all(v['held'] for v in per.values()) and len(set(v['row_sha256'] for v in per.values())) == 1",
                         "        same = all(v['held'] for v in per.values())")]),
]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main():
    a = dict(zip(sys.argv[1::2], sys.argv[2::2]))
    check_py, mdir, work, outp = a['--check'], a['--m-dir'], a['--work'], a['--out']
    os.makedirs(work)
    sys.dont_write_bytecode = True
    tp = load('tp_r2', os.path.join(mdir, 'test_p008m.py'))
    code = os.path.join(mdir, 'p008m.py')
    frozen_cfg = json.load(open(os.path.join(mdir, tp.INPUTS)))
    plan_bytes = open(os.path.join(mdir, tp.PLAN), 'rb').read()
    S, PI, CI = tp.spec, tp.P_ITEMS, tp.C_ITEMS
    a8, c8, z8, e8, w8 = tp.cik(610), tp.cik(611), tp.cik(612), tp.cik(613), tp.cik(650)
    d4, a4, b4 = tp.cik(620), tp.cik(621), tp.cik(622)
    real_calibration, inject = tp.calibration, {}

    def calibration(ciks, per, times, start=None):         # optional extra rows in one CIK's recent response (W5)
        out = real_calibration(ciks, per, times, start)
        for cc, rows in inject.items():
            if cc in out:
                out[cc] = out[cc] + rows
        return out
    tp.calibration = calibration

    def build(tag, specs, calib_start=None, inj=None):
        inject.clear()
        inject.update(inj or {})
        w = {'name': tag, 'encoding': 'ET', 'specs': specs, 'extra': [], 'calib_per': 40, 'times': tp.TIMES}
        if calib_start:
            w['calib_start'] = calib_start
        w = tp.assign_adsh(w)
        res = tp.case_world(code, work, frozen_cfg, plan_bytes, tag, w, {})
        rows = {r['adsh']: r for r in (res['table'] or [])}
        return {'meta': res['meta'], 'meta_out': res['meta_out'], 'plan2': os.path.join(work, tag, 'plan2-out', 'phase2-request-plan-008M.json'),
                'p2': os.path.join(res['root'], res['cfg']['phase2_run_dir']),
                'rows': {x['key']: rows.get(x['adsh'], {}) for x in w['specs']}}

    z = lambda: S('Z', [z8], '2025-02-10', PI, '2025-02-10 12:00:00')
    W = {}
    W['single_cik'] = build('single_cik', [z(), S('P', [c8], '2025-03-03', PI, '2025-03-03 12:00:00'),
                                           S('Cc', [c8], '2025-06-03', CI, '2025-06-03 12:00:00'),
                                           S('J', [c8, w8], '2025-06-10', CI, '2025-06-10 12:00:00')])
    W['cofiled_clean'] = build('cofiled_clean', [z(), S('Pa', [a8], '2025-02-03', PI, '2025-02-03 12:00:00'),
                                                 S('P', [c8], '2025-03-03', PI, '2025-03-03 12:00:00'),
                                                 S('X', [a8, c8], '2025-06-02', PI, '2025-06-02 12:00:00')])
    W['W1_A'] = build('W1_A', [z(), S('P', [c8], '2025-03-03', PI, '2025-03-03 12:00:00'),
                               S('X', [a8, c8], '2025-06-02', PI, '2025-06-02 12:00:00', sub={'conflict_cik': c8, 'conflict_acc': '2025-06-02 12:00:05'})])
    W['W1_B2'] = build('W1_B2', [z(), S('P', [c8], '2025-03-03', PI, '2025-03-03 12:00:00', sub={'where_by_cik': {c8: 'files'}}),
                                 S('X', [a8, c8], '2025-06-02', PI, '2025-06-02 12:00:00',
                                   sub={'conflict_cik': c8, 'conflict_acc': '2025-06-02 12:00:05', 'where_by_cik': {c8: 'files'}})],
                       {c8: datetime.date(2025, 7, 1)})
    W['W3_B'] = build('W3_B', [z(), S('Pe', [e8], '2025-02-04', PI, '2025-02-04 12:00:00'),
                               S('P', [c8], '2025-03-03', PI, '2025-03-03 12:00:00', sub={'where_by_cik': {c8: 'files'}}),
                               S('Q', [a8, c8], '2025-06-02', PI, '2025-06-02 12:00:00', sub={'where_by_cik': {a8: 'files'}}),
                               S('Ce', [e8], '2025-06-04', CI, '2025-06-04 12:00:00')],
                      {a8: datetime.date(2025, 7, 1), c8: datetime.date(2025, 4, 1)})
    W['W4_with_X'] = build('W4_with_X', [z(), S('P0', [d4, a4], '2025-03-03', PI, '2025-03-03 12:00:00'),
                                         S('Pb', [b4], '2025-04-01', PI, '2025-04-01 12:00:00'),
                                         S('R', [a4], '2025-06-04', CI, '2025-06-04 12:00:00'),
                                         S('X', [a4, b4], '2025-06-02', PI, '2025-06-02 12:00:00',
                                           sub={'conflict_cik': b4, 'conflict_acc': '2025-06-06 12:00:00'})])
    W['W5_backdated'] = build('W5_backdated', [z(), S('Pa', [a8], '2025-03-03', PI, '2025-03-03 12:00:00'),
                                               S('Pc', [c8], '2025-08-04', PI, '2025-08-04 12:00:00'),
                                               S('Y', [a8, c8], '2025-06-25', CI, '2025-06-25 12:00:00', sub={'where_by_cik': {c8: 'files'}})],
                              {c8: datetime.date(2025, 7, 1)},
                              {c8: [{'an': '0009999999-25-999999', 'fd': '2025-06-20', 'acc': '2025-07-01 12:00:00', 'form': '8-K', 'items': '8.01'}]})
    W['before_older_page_end'] = build('before_older_page_end', [z(), S('Pa', [a8], '2025-02-03', PI, '2025-02-03 12:00:00'),
                                                                 S('P', [c8], '2025-03-03', PI, '2025-03-03 12:00:00', sub={'where_by_cik': {c8: 'files'}}),
                                                                 S('Y', [a8, c8], '2025-06-25', CI, '2025-06-25 12:00:00')],
                                       {c8: datetime.date(2025, 6, 20)})
    # each world must reach the 008-M path it is meant to test
    st = {k: v['meta']['status'] for k, v in W.items()}
    av = lambda k, key: W[k]['rows'][key].get('availability')
    reach = {
        'single_cik': st['single_cik'] == ACC,
        'cofiled_clean': st['cofiled_clean'] == ACC and av('cofiled_clean', 'X') == 'REGULAR_WINDOW_READING_ROBUST_ASSUMED_LAG',
        'W1_A': st['W1_A'] == ACC and av('W1_A', 'X') == 'UNRESOLVED_SOURCE_CONFLICT',
        'W1_B2': st['W1_B2'] == ACC and av('W1_B2', 'X') == 'REGULAR_WINDOW_READING_ROBUST_ASSUMED_LAG',   # the review's fail-open path (a)
        'W3_B': st['W3_B'] == ACC,
        'W4_with_X': st['W4_with_X'] == ACC and av('W4_with_X', 'X') == 'UNRESOLVED_SOURCE_CONFLICT',
        'W5_backdated': st['W5_backdated'] == 'DATA_GATE_SUBMISSIONS_DISAGREE',
        'before_older_page_end': st['before_older_page_end'] == ACC,
    }
    want = {'single_cik': 'N1_NOT_APPLICABLE', 'cofiled_clean': 'N1_CLEAR', 'W1_A': GATE, 'W1_B2': GATE, 'W3_B': GATE, 'W4_with_X': GATE,
            'W5_backdated': 'STAGE_NOT_ACCEPTED', 'before_older_page_end': GATE}

    def run_check(path, tag, k):
        o = os.path.join(work, 'checks', tag, k + '.json')
        os.makedirs(os.path.dirname(o), exist_ok=True)
        p = subprocess.run([sys.executable, '-B', '-I', path, '--p008m', code, '--metadata-dir', W[k]['meta_out'], '--plan2', W[k]['plan2'],
                            '--phase2-run-dir', W[k]['p2'], '--out', o], capture_output=True, text=True, timeout=600)
        if p.returncode != 0:
            return 'ERROR: ' + (p.stderr.strip().splitlines() or ['?'])[-1][:200], None
        r = json.load(open(o))
        return r['status'], r
    got, details = {}, {}
    for k in W:
        got[k], details[k] = run_check(check_py, 'frozen', k)
    checks = {'every_world_reaches_its_path': all(reach.values()), 'statuses_as_expected': got == want,
              'clean_cofiling_listed_once_and_clear': bool(details['cofiled_clean']) and len(details['cofiled_clean']['listed']) == 1
              and details['cofiled_clean']['listed'][0]['clear'] is True,
              'unfetched_coregistrant_not_listed': bool(details['single_cik']) and details['single_cik']['listed'] == []}
    src = open(check_py).read()
    mres = {}
    for name, edits in MUTANTS:
        s = src
        for old, new in edits:
            assert s.count(old) == 1, 'mutation anchor not unique: ' + name
            s = s.replace(old, new)
        mp = os.path.join(work, 'mutants', name, 'check_cofiled_008m.py')
        os.makedirs(os.path.dirname(mp))
        open(mp, 'w').write(s)
        g = {k: run_check(mp, 'mutant-' + name, k)[0] for k in W}
        mres[name] = {'differs_from_expected': sorted(k for k in W if g[k] != want[k])}
    checks['every_mutant_caught'] = all(v['differs_from_expected'] for v in mres.values())
    res = {'what': 'fixtures for check_cofiled_008m.py (pre-pull rule R2); synthetic only', 'all_pass': all(checks.values()), 'checks': checks,
           'reach': reach, 'metadata_status': st, 'expected': want, 'got': got, 'mutants': mres,
           'check_sha256': hashlib.sha256(open(check_py, 'rb').read()).hexdigest(),
           'p008m_sha256': hashlib.sha256(open(code, 'rb').read()).hexdigest(),
           'runtime': {'python': platform.python_version(), 'system': platform.system(), 'machine': platform.machine()}}
    open(outp, 'x').write(json.dumps(res, indent=1, sort_keys=True) + '\n')
    print(json.dumps({'all_pass': res['all_pass'], 'checks': checks, 'got': got, 'mutants': {k: v['differs_from_expected'] for k, v in mres.items()}}, indent=1))


if __name__ == '__main__':
    main()
