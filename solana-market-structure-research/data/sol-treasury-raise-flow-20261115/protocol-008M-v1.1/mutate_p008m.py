#!/usr/bin/env python3
"""Protocol 008-M v1.1 fixture-sensitivity check (no network, no real data). Applies eleven seeded one-line mutations to a copy of
p008m.py, reruns test_p008m.py against each mutant in a fresh process and records which checks fail. A decisive fixture set
fails at least one check for every mutant; the unmutated code must pass every check.

usage: python -B -I mutate_p008m.py --protocol-dir DIR --work NEW_DIR --out RESULT.json
"""
import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys

MUTANTS = [
    ('asof_uses_any_primary_of_issuer', "earlier = [p for p in prim if set(p['ciks'].split(';')) & mine and p['_dec'] < r['_dec']]",
     "earlier = [p for p in prim if set(p['ciks'].split(';')) & mine]"),
    ('timed_out_ignored', "        if to is not False:\n", "        if False:\n"),
    ('shard_health_ignored', "        sp = shards_problem(data.get('_shards'))\n", "        sp = None\n"),
    ('cutoff_treated_as_22h', "CUTOFF = datetime.time(17, 30, 0)", "CUTOFF = datetime.time(22, 0, 59)"),
    ('filing_date_consistency_ignored', "        return ('REG', decision_for(u)) if fd == wall.date() else (A_ADJ, None)",
     "        return ('REG', decision_for(u))"),
    ('single_reading_et_wall_only', "READINGS = (R_ET, R_EST, R_UTC)", "READINGS = (R_ET,)"),
    ('coverage_boundary_ignored', "            if within:\n", "            if True:\n"),
    ('semantics_gate_disabled', "    elif best * 100 < DIAG['inside_min_pct'] * n:", "    elif False:"),
    ('assumed_lag_shortened_to_60_min', "ASSUMED_LAG_S = 5400 ", "ASSUMED_LAG_S = 3600 "),
    ('phase2_fetches_every_issuer', "    fetch = sorted(set(a['ciks'][0] for a in acc.values() if a['primary']))",
     "    fetch = sorted(set(a['ciks'][0] for a in acc.values()))"),
    ('ua_attestation_ignored', "    if rec.get('user_agent_declared') is not True:", "    if False:"),
]


def main():
    args = dict(zip(sys.argv[1::2], sys.argv[2::2]))
    pdir, work, out = args['--protocol-dir'], args['--work'], args['--out']
    os.makedirs(work)
    src = open(os.path.join(pdir, 'p008m.py')).read()
    results = {}
    for name, old, new in [('unmutated', None, None)] + MUTANTS:
        mdir = os.path.join(work, name, 'protocol')
        os.makedirs(mdir)
        for f in ('test_p008m.py', 'protocol-008M-v1.1-inputs.json', 'edgar-metadata-plan-008M-v1.1.json'):
            shutil.copy(os.path.join(pdir, f), os.path.join(mdir, f))
        code = src
        if old is not None:
            if src.count(old) != 1:
                raise SystemExit('mutation anchor not unique: ' + name)
            code = src.replace(old, new)
        open(os.path.join(mdir, 'p008m.py'), 'w').write(code)
        p = subprocess.run([sys.executable, '-B', '-I', os.path.join(mdir, 'test_p008m.py'), '--protocol-dir', mdir, '--work',
                            os.path.join(work, name, 'work'), '--out', os.path.join(work, name, 'res.json')],
                           capture_output=True, text=True, timeout=900)
        if p.returncode == 0:
            r = json.load(open(os.path.join(work, name, 'res.json')))
            failed = sorted(k for k, v in r['checks'].items() if not v)
        else:
            failed = ['TEST_HARNESS_ERROR: ' + p.stderr.strip().splitlines()[-1][:200]]
        results[name] = {'mutation': None if old is None else {'old': old, 'new': new},
                         'code_sha256': hashlib.sha256(code.encode()).hexdigest(), 'failed_checks': failed}
    ok = results['unmutated']['failed_checks'] == [] and all(results[n]['failed_checks'] for n, _, _ in MUTANTS)
    res = {'what': 'Protocol 008-M v1.1 fixture sensitivity: seeded mutants of p008m.py against test_p008m.py',
           'runtime': {'python': platform.python_version(), 'system': platform.system(), 'machine': platform.machine()},
           'protocol_code_sha256': hashlib.sha256(src.encode()).hexdigest(), 'results': results, 'every_mutant_caught': ok}
    open(out, 'w').write(json.dumps(res, indent=2, sort_keys=True) + '\n')
    print(json.dumps({'every_mutant_caught': ok, 'caught': {n: len(results[n]['failed_checks']) for n in results}}))


if __name__ == '__main__':
    main()
