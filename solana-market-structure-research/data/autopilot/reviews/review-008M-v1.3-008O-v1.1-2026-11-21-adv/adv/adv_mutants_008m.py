#!/usr/bin/env python3
"""Extra mutants of p008m.py v1.3 aimed at the new known-date rule, each run against the frozen test_p008m.py (fresh process, same
harness as mutate_p008m.py) and, where relevant, against adv_r1_known_date_random.py.
  known_date_earliest_candidate     the known date from the EARLIEST candidate reading instead of the latest
  known_date_ignores_file_date      the known date from the acceptance alone (no max with the EFTS file date)
  known_date_from_any_body          the known date from the first fetched body that holds the primary, not its own smallest-CIK body
  known_date_falls_back_to_file_date a primary absent from its own body is known on its file date instead of never
usage: python3 -B -I adv_mutants_008m.py PROTOCOL_DIR WORK_DIR OUT.json [RANDOM_WORLDS]
"""
import hashlib
import json
import os
import shutil
import subprocess
import sys

pdir, work, outp = sys.argv[1:4]
nrand = int(sys.argv[4]) if len(sys.argv) > 4 else 0
here = os.path.dirname(os.path.abspath(__file__))
os.makedirs(work)
OWN = ("            own = rows_by_cik.get(a['ciks'][0], {}).get(a['adsh'])\n"
       "            if own is not None and own['acceptance_raw'] != '':\n"
       "                latest = max(reading(parse_acceptance(own['acceptance_raw']), r)[1] for r in READINGS)\n"
       "                known[a['adsh']] = max(a['file_date'], utc_to_et(latest).date().isoformat())")
MUTANTS = [
    ('known_date_earliest_candidate', [("                latest = max(reading(parse_acceptance(own['acceptance_raw']), r)[1] for r in READINGS)",
                                        "                latest = min(reading(parse_acceptance(own['acceptance_raw']), r)[1] for r in READINGS)")]),
    ('known_date_ignores_file_date', [("                known[a['adsh']] = max(a['file_date'], utc_to_et(latest).date().isoformat())",
                                       "                known[a['adsh']] = utc_to_et(latest).date().isoformat()")]),
    ('known_date_from_any_body', [("            own = rows_by_cik.get(a['ciks'][0], {}).get(a['adsh'])\n",
                                   "            own = next((rows_by_cik[c][a['adsh']] for c in a['ciks'] if a['adsh'] in rows_by_cik.get(c, {})), None)\n")]),
    ('known_date_falls_back_to_file_date', [(OWN, OWN + "\n            else:\n                known[a['adsh']] = a['file_date']")]),
]
src = open(os.path.join(pdir, 'p008m.py')).read()
results = {}
for name, edits in MUTANTS:
    mdir = os.path.join(work, name, 'protocol')
    os.makedirs(mdir)
    for f in ('test_p008m.py', 'protocol-008M-v1.3-inputs.json', 'edgar-metadata-plan-008M-v1.3.json'):
        shutil.copy(os.path.join(pdir, f), os.path.join(mdir, f))
    code = src
    for old, new in edits:
        assert code.count(old) == 1, name
        code = code.replace(old, new)
    open(os.path.join(mdir, 'p008m.py'), 'w').write(code)
    p = subprocess.run([sys.executable, '-B', '-I', os.path.join(mdir, 'test_p008m.py'), '--protocol-dir', mdir, '--work',
                        os.path.join(work, name, 'work'), '--out', os.path.join(work, name, 'res.json')], capture_output=True, text=True, timeout=900)
    if p.returncode == 0:
        r = json.load(open(os.path.join(work, name, 'res.json')))
        failed = sorted(k for k, v in r['checks'].items() if not v)
    else:
        failed = ['TEST_HARNESS_ERROR: ' + p.stderr.strip().splitlines()[-1][:200]]
    entry = {'mutant_sha256': hashlib.sha256(code.encode()).hexdigest(), 'failed_checks': failed, 'survives_frozen_suite': not failed}
    if nrand:
        ro = os.path.join(work, name, 'random.json')
        q = subprocess.run([sys.executable, '-B', '-I', os.path.join(here, 'adv_r1_known_date_random.py'), mdir, os.path.join(work, name, 'rand'),
                            ro, str(nrand), '1301'], capture_output=True, text=True, timeout=3600)
        rr = json.load(open(ro)) if os.path.exists(ro) else {}
        entry['random_search'] = {'worlds': rr.get('worlds'), 'row_comparisons': rr.get('row_comparisons'), 'violations': len(rr.get('violations', [])),
                                  'error': None if q.returncode == 0 else q.stderr[-300:]}
    results[name] = entry
open(outp, 'w').write(json.dumps(results, indent=1, sort_keys=True) + '\n')
print(json.dumps(results, indent=1, sort_keys=True))
