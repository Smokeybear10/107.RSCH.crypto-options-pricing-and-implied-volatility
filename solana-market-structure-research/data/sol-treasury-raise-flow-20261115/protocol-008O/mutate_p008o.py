#!/usr/bin/env python3
"""Mutation sensitivity of the 008-O fixtures: each mutant is one deliberate defect in p008o.py. The full test_p008o.py suite
runs once per mutant, and a mutant counts as caught when the suite reports a failed check or stops with an error.

usage: python -B -I mutate_p008o.py --protocol-dir DIR --m-dir V12_DIR --p008-dir P008_DIR --work NEW_DIR --out RESULT.json [--jobs N]
"""
import concurrent.futures
import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
import time

MUTANTS = [
    ('unmutated', 'control: the frozen code, which must pass every check', []),
    ('trade_reading_dependent_primaries', 'reading-dependent / unresolved primaries traded at file date + 1', [
        ("""            if r['availability'] != A_REG:
                k = r['availability']
                excl['primary_not_traded_by_availability'][k] = excl['primary_not_traded_by_availability'].get(k, 0) + 1
                continue
            dst = prim""", """            dst = prim"""),
        ("""        dd = r['decision_utc']
        try:""", """        dd = iso_day(day_key(r['file_date']) + DAY) + 'T00:00:00Z'
        try:"""),
        ("""                      and r['entry_proxy_close_utc'] == dd[:10] + 'T01:00:00Z' and r['availability'] == A_REG
                      and r['public_availability'] == 'ASSUMED_LAG_UNVERIFIED')""", """                      )""")]),
    ('comparators_ignore_asof', 'every same-issuer comparator used, eligible as of its decision or not', [
        ("""            if r['asof_comparator'] != Q_ELIG:
                k = r['asof_comparator'] or r['availability']
                excl['comparator_same_issuer_not_eligible'][k] = excl['comparator_same_issuer_not_eligible'].get(k, 0) + 1
                continue
            dst = comp""", """            dst = comp"""),
        ("""        dd = r['decision_utc']
        try:""", """        dd = iso_day(day_key(r['file_date']) + DAY) + 'T00:00:00Z'
        try:"""),
        ("""                      and r['entry_proxy_close_utc'] == dd[:10] + 'T01:00:00Z' and r['availability'] == A_REG
                      and r['public_availability'] == 'ASSUMED_LAG_UNVERIFIED')""", """                      )""")]),
    ('skip_metadata_reproduction', 'stored 008-M outputs trusted without the frozen-validator re-run comparison', [
        ("""    if st.get('status') != stored['status'] or st.get('results_canonical_sha256') != stored.get('results_canonical_sha256') \\
            or csv_again != csv_stored:""", """    if False:""")]),
    ('no_hardcoded_validator_pin', 'p008m.py accepted when it matches the pinned list but not the frozen v1.2 sha256', [
        ("""                if not os.path.isfile(fp) or sha_file(fp) != listed.get(nm) or listed.get(nm) != fixed:""",
         """                if not os.path.isfile(fp) or sha_file(fp) != listed.get(nm):""")]),
    ('accept_any_metadata_status', 'a non-accepted 008-M status is not a DATA GATE', [
        ("""    if stored.get('status') != META_ACCEPTED:""", """    if False:""")]),
    ('inputs_pin_unchecked', 'the 008-M inputs pin is checked neither against the list nor against the stored metadata', [
        ("""            if os.path.dirname(md['inputs_path']) != vdir or listed.get(iname) != md['inputs_sha256']:""", """            if False:"""),
        ("""            for nm, fixed in (('p008m.py', P008M_SHA256), (md['plan_name'], PLAN_SHA256), (iname, md['inputs_sha256'])):""",
         """            for nm, fixed in (('p008m.py', P008M_SHA256), (md['plan_name'], PLAN_SHA256)):"""),
        ("""    if stored.get('inputs_sha256') != md['inputs_sha256']:""", """    if False:""")]),
    ('comparator_same_day_exclusion_only', 'comparator days exclude only a same-day primary (the protocol 008 rule)', [
        ("""            sig['comparator'][i] = int(bool(T['plac'][i]) and not any(T['prim'][j] for j in range(i - HOLD + 1, i + 1)))""",
         """            sig['comparator'][i] = int(bool(T['plac'][i]) and not T['prim'][i])""")]),
    ('issuer_key_all_ciks', 'every filer CIK counted as an issuer (co-registrants double counted)', [
        ("""    comp = {i: sorted({f['issuer'] for f in T['prim'][i]}) for i in P}""", """    comp = {i: sorted({c for f in T['prim'][i] for c in f['ciks']}) for i in P}""")]),
    ('decision_on_file_date', 'events decided on the file date instead of decision_utc (one day of look-ahead)', [
        ("""        i = (day_key(f['decision_day']) - J0) // DAY               # decision_utc from 008-M v1.2 (00:00 UTC)""",
         """        i = (day_key(f['file_date']) - J0) // DAY""")]),
    ('benchmark_immature_labels', 'OLS rows include labels that mature after the decision (j <= T-14)', [
        ("""        while nxt <= i - (HOLD + 1):
            j = nxt
            if not kday(j + HOLD) + HOUR < kday(i):
                raise RuntimeError('label maturity violated')""", """        while nxt <= i - HOLD:
            j = nxt""")]),
    ('s1_cost_dropped', 'scenario S1 charged at 0 bps instead of 10 bps per side', [
        ("""COST = {'S1': 0.0010,""", """COST = {'S1': 0.0000,""")]),
    ('comparator_from_reading_dependent_days', 'comparator days ignore the 14-day clear window and the same-day rule', [
        ("""            sig['comparator'][i] = int(bool(T['plac'][i]) and not any(T['prim'][j] for j in range(i - HOLD + 1, i + 1)))""",
         """            sig['comparator'][i] = int(bool(T['plac'][i]))""")]),
]


def sha_file(p):
    return hashlib.sha256(open(p, 'rb').read()).hexdigest()


def run_one(args, m):
    name, what, edits = m
    pd = os.path.join(args['--work'], name, 'protocol')
    os.makedirs(pd)
    src = open(os.path.join(args['--protocol-dir'], 'p008o.py')).read()
    for old, new in edits:
        if src.count(old) != 1:
            return {'name': name, 'what': what, 'applied': False, 'killed': None, 'error': 'anchor not found exactly once'}
        src = src.replace(old, new)
    open(os.path.join(pd, 'p008o.py'), 'w').write(src)
    for f in ('protocol-008O-inputs.json', 'test_p008o.py'):
        shutil.copyfile(os.path.join(args['--protocol-dir'], f), os.path.join(pd, f))
    res = os.path.join(args['--work'], name, 'tests.json')
    p = subprocess.run([sys.executable, '-B', '-I', os.path.join(pd, 'test_p008o.py'), '--protocol-dir', pd, '--m-dir', args['--m-dir'],
                        '--p008-dir', args['--p008-dir'], '--work', os.path.join(args['--work'], name, 'work'), '--out', res],
                       capture_output=True, text=True, timeout=1800)
    if p.returncode != 0 or not os.path.exists(res):
        return {'name': name, 'what': what, 'applied': True, 'killed': True, 'how': 'suite stopped with an error',
                'error_tail': p.stderr.strip().splitlines()[-1][:300] if p.stderr.strip() else None, 'mutant_sha256': sha_file(os.path.join(pd, 'p008o.py'))}
    r = json.load(open(res))
    failed = sorted(k for k, v in r['checks'].items() if v.get('pass') is False)
    return {'name': name, 'what': what, 'applied': True, 'killed': not r['all_pass'], 'how': 'failed checks', 'failed_checks': failed,
            'mutant_sha256': sha_file(os.path.join(pd, 'p008o.py'))}


def main():
    t0 = time.time()
    args = dict(zip(sys.argv[1::2], sys.argv[2::2]))
    os.makedirs(args['--work'])
    jobs = int(args.get('--jobs', '2'))
    with concurrent.futures.ThreadPoolExecutor(max_workers=jobs) as ex:
        out = list(ex.map(lambda m: run_one(args, m), MUTANTS))
    ctrl = [m for m in out if m['name'] == 'unmutated']
    real = [m for m in out if m['name'] != 'unmutated']
    rep = {'what': 'mutation sensitivity of test_p008o.py against deliberate defects in p008o.py (fixtures only)',
           'code_sha256': sha_file(os.path.join(args['--protocol-dir'], 'p008o.py')),
           'test_sha256': sha_file(os.path.join(args['--protocol-dir'], 'test_p008o.py')),
           'mutants': out, 'applied': sum(1 for m in real if m['applied']), 'killed': sum(1 for m in real if m['killed']),
           'control_passes': len(ctrl) == 1 and ctrl[0]['killed'] is False,
           'all_killed': all(m['applied'] and m['killed'] for m in real) and len(ctrl) == 1 and ctrl[0]['killed'] is False,
           'runtime': {'python': sys.version.split()[0], 'platform': platform.platform(), 'machine': platform.machine(),
                       'wall_seconds': round(time.time() - t0, 1)}}
    open(args['--out'], 'x').write(json.dumps(rep, indent=1, sort_keys=True) + '\n')
    print(json.dumps({'applied': rep['applied'], 'killed': rep['killed'], 'all_killed': rep['all_killed'], 'control_passes': rep['control_passes'],
                      'survivors': [m['name'] for m in real if not m['killed']], 'seconds': rep['runtime']['wall_seconds']}))


if __name__ == '__main__':
    main()
