#!/usr/bin/env python3
"""Extra mutants of p008m.py v1.4 aimed at the body-agreement gate (section 3c), run against the frozen test_p008m.py with the
shipped mutate_p008m.py procedure (fresh process per mutant, same copied files). Which details of the gate do the fixtures pin?
  gate_lacking_ignores_coverage   a fetched body that lacks the accession gates even when the accession lies outside that body's
                                  coverage (a stricter gate: it would fire on old co-registrant filings in an older page)
  gate_compares_acceptance_only   bodies are compared on acceptanceDateTime only (form, items, filing date, primary document ignored)
  gate_exempts_any_unresolved     every non-REGULAR row is exempt, not only UNRESOLVED_SOURCE_CONFLICT
  gate_skips_comparators          only primary accessions are compared
  gate_no_exemption               the UNRESOLVED_SOURCE_CONFLICT exemption removed (control for the exemption's own fixture)
  conflicted_primary_never_known  a primary whose own row is a source conflict is never known (the review's repair for W4;
                                  expected to pass the suite: a stricter, fail-closed rule)
usage: python3 -B -I adv_mutants_008m_v14.py PROTOCOL_DIR WORK_DIR OUT.json
"""
import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys

pdir, work, outp = sys.argv[1:4]
os.makedirs(work)
LACK = ("        lacking = [c for c in fetched if c not in held and (cov_by_cik[c]['complete_per_api'] or (\n"
        "            cov_by_cik[c]['recent_min_filing_date'] is not None and a['file_date'] > cov_by_cik[c]['recent_min_filing_date']))]")
MUTANTS = [
    ('gate_lacking_ignores_coverage', [(LACK, "        lacking = [c for c in fetched if c not in held]")]),
    ('gate_compares_acceptance_only', [("        if len(set(canonical(x) for x in held.values())) > 1:\n            out.append('%s: the bodies of CIKs",
                                        "        if len(set(x['acceptance_raw'] for x in held.values())) > 1:\n            out.append('%s: the bodies of CIKs")]),
    ('gate_exempts_any_unresolved', [("        if len(fetched) < 2 or not held or table[adsh]['availability'] == A_CONFLICT:",
                                      "        if len(fetched) < 2 or not held or table[adsh]['availability'] != A_REG:")]),
    ('gate_skips_comparators', [("        if len(fetched) < 2 or not held or table[adsh]['availability'] == A_CONFLICT:",
                                 "        if len(fetched) < 2 or not held or table[adsh]['availability'] == A_CONFLICT or not a['primary']:")]),
    ('gate_no_exemption', [("        if len(fetched) < 2 or not held or table[adsh]['availability'] == A_CONFLICT:",
                            "        if len(fetched) < 2 or not held:")]),
    ('conflicted_primary_never_known', [("            own = rows_by_cik.get(a['ciks'][0], {}).get(a['adsh'])\n"
                                         "            if own is not None and own['acceptance_raw'] != '':",
                                         "            own = rows_by_cik.get(a['ciks'][0], {}).get(a['adsh'])\n"
                                         "            held_ = [rows_by_cik[c][a['adsh']] for c in a['ciks'] if a['adsh'] in rows_by_cik.get(c, {})]\n"
                                         "            if own is not None and own['acceptance_raw'] != '' and len(set(canonical(x) for x in held_)) == 1:")]),
]
src = open(os.path.join(pdir, 'p008m.py')).read()
results = {}
for name, edits in [('unmutated', [])] + MUTANTS:
    mdir = os.path.join(work, name, 'protocol')
    os.makedirs(mdir)
    for f in ('test_p008m.py', 'protocol-008M-v1.4-inputs.json', 'edgar-metadata-plan-008M-v1.4.json'):
        shutil.copy(os.path.join(pdir, f), os.path.join(mdir, f))
    code = src
    for old, new in edits:
        if code.count(old) != 1:
            raise SystemExit('mutation anchor not unique: ' + name)
        code = code.replace(old, new)
    open(os.path.join(mdir, 'p008m.py'), 'w').write(code)
    p = subprocess.run([sys.executable, '-B', '-I', os.path.join(mdir, 'test_p008m.py'), '--protocol-dir', mdir, '--work',
                        os.path.join(work, name, 'work'), '--out', os.path.join(work, name, 'res.json')], capture_output=True, text=True, timeout=900)
    if p.returncode == 0:
        r = json.load(open(os.path.join(work, name, 'res.json')))
        failed = sorted(k for k, v in r['checks'].items() if not v)
    else:
        failed = ['TEST_HARNESS_ERROR: ' + (p.stderr.strip().splitlines() or ['?'])[-1][:200]]
    results[name] = {'code_sha256': hashlib.sha256(code.encode()).hexdigest(), 'failed_checks': failed, 'survives': not failed and bool(edits)}
res = {'runtime': {'python': platform.python_version(), 'machine': platform.machine()},
       'protocol_code_sha256': hashlib.sha256(src.encode()).hexdigest(), 'results': results}
open(outp, 'w').write(json.dumps(res, indent=2, sort_keys=True) + '\n')
print(json.dumps({n: r['failed_checks'] for n, r in results.items()}, indent=1))
