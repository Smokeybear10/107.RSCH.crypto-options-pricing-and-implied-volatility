#!/usr/bin/env python3
"""Protocol 008-M v1.4 fixture-sensitivity check (no network, no real data). Applies seeded mutations to a copy of p008m.py, reruns
test_p008m.py against each mutant in a fresh process and records which checks fail. A decisive fixture set fails at least one check
for every mutant; the unmutated code must pass every check. A mutant that crashes the harness is reported as TEST_HARNESS_ERROR,
not as a failed check.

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
    # the eleven v1.1 mutants (same anchors)
    ('asof_uses_any_primary_of_issuer', [("earlier = [p for p in prim if set(p['ciks'].split(';')) & mine and p['_dec'] < r['_dec']]",
                                          "earlier = [p for p in prim if set(p['ciks'].split(';')) & mine]")]),
    ('timed_out_ignored', [("        if to is not False:\n", "        if False:\n")]),
    ('shard_health_ignored', [("        sp = shards_problem(data.get('_shards'))\n", "        sp = None\n")]),
    ('cutoff_treated_as_22h', [("CUTOFF = datetime.time(17, 30, 0)", "CUTOFF = datetime.time(22, 0, 59)")]),
    ('filing_date_consistency_ignored', [("        return ('REG', decision_for(u)) if fd == wall.date() else (A_ADJ, None)",
                                          "        return ('REG', decision_for(u))")]),
    ('single_reading_et_wall_only', [("READINGS = (R_ET, R_EST, R_UTC)", "READINGS = (R_ET,)")]),
    ('coverage_boundary_ignored', [("            if within:\n", "            if True:\n")]),
    ('semantics_gate_disabled', [("    elif best * 100 < DIAG['inside_min_pct'] * n:", "    elif False:")]),
    ('assumed_lag_shortened_to_60_min', [("ASSUMED_LAG_S = 5400 ", "ASSUMED_LAG_S = 3600 ")]),
    ('phase2_fetches_every_issuer', [("    fetch = sorted(set(a['ciks'][0] for a in acc.values() if a['primary']))",
                                      "    fetch = sorted(set(a['ciks'][0] for a in acc.values()))")]),
    ('ua_attestation_ignored', [("    if rec.get('user_agent_declared') is not True:", "    if False:")]),
    # v1.2 repairs reverted one at a time
    ('timing_from_any_fetched_cik', [("        cands = [c for c in a['ciks'] if c in fetched and (watch_from.get(c, NEVER) < fd or (a['primary'] and c == a['ciks'][0]))]",
                                      "        cands = [c for c in a['ciks'] if c in fetched]")]),
    ('role_from_whole_window', [("ROLE_CS if any(cik_from.get(c, NEVER) < fd for c in a['ciks']) else ROLE_CO",
                                 "ROLE_CS if any(c in cik_from for c in a['ciks']) else ROLE_CO")]),
    ('item_tokens_unchecked', [("        if not nitems or any(ITEM_TOKEN_RE.fullmatch(x) is None for x in nitems):\n", "        if False:\n")]),
    ('files_key_optional', [("    if 'files' not in fil or not isinstance(fil['files'], list):", "    if not isinstance(fil.get('files', []), list):"),
                            ("    files = fil['files']\n", "    files = fil.get('files', [])\n")]),
    ('impossible_acceptance_crashes', [("    except (ValueError, OverflowError):                 # e.g. 2025-02-30 or 24:00:00: a schema problem, never a crash (F4)",
                                        "    except OverflowError:")]),
    ('file_type_unsanitised', [("""        doc = {'id': h['_id'], 'file_type': ' '.join(re.sub(r'[^\\x20-\\x7e]|[,;"]', ' ', ft).split())}""",
                                """        doc = {'id': h['_id'], 'file_type': ft.replace(',', ' ').replace(';', ' ').strip()}""")]),
    ('shards_v1_1_sum_rule', [("    if sh['successful'] != sh['total'] or not 0 <= sk <= sh['successful']:",
                               "    if sh['successful'] + sk != sh['total']:")]),
    ('receipt_method_optional', [("    if rec.get('method') != 'GET':", "    if rec.get('method', 'GET') != 'GET':")]),
    ('feasibility_v1_1_spacing_only', [("    need = CAPTURE_RULE['spacing_s'] * (n2 - 1) + CAPTURE_RULE['request_deadline_s']",
                                        "    need = BUDGET['spacing_s'] * (n2 - 1) + 1e-9")]),
    ('validator_sha_not_recorded', [("'code_sha256': sha_file(os.path.abspath(__file__)),", "")]),
    # v1.3 repairs reverted one at a time
    ('watch_list_by_file_date', [("            if own is not None and own['acceptance_raw'] != '':\n"
                                  "                latest = max(reading(parse_acceptance(own['acceptance_raw']), r)[1] for r in READINGS)\n"
                                  "                known[a['adsh']] = max(a['file_date'], utc_to_et(latest).date().isoformat())",
                                  "            known[a['adsh']] = a['file_date']")]),
    ('item_token_regex_v1_2', [("ITEM_TOKEN_RE = re.compile(r'^[1-9]\\.\\d{2}$', re.ASCII)", "ITEM_TOKEN_RE = re.compile(r'^\\d{1,2}\\.\\d{2}$')")]),
    ('acceptance_year_unbounded', [("    if not m or not ACCEPTANCE_YEARS[0] <= int(m.group(1)) <= ACCEPTANCE_YEARS[1]:", "    if not m:"),
                                   ("    except (ValueError, OverflowError):                 # e.g. 2025-02-30", "    except ValueError:                 # e.g. 2025-02-30")]),
    # v1.4: the review's F3 mutant, and the v1.4 repairs reverted one at a time
    ('known_date_falls_back_to_file_date', [("            own = rows_by_cik.get(a['ciks'][0], {}).get(a['adsh'])\n"
                                             "            if own is not None and own['acceptance_raw'] != '':\n"
                                             "                latest = max(reading(parse_acceptance(own['acceptance_raw']), r)[1] for r in READINGS)\n"
                                             "                known[a['adsh']] = max(a['file_date'], utc_to_et(latest).date().isoformat())",
                                             "            own = rows_by_cik.get(a['ciks'][0], {}).get(a['adsh'])\n"
                                             "            if own is not None and own['acceptance_raw'] != '':\n"
                                             "                latest = max(reading(parse_acceptance(own['acceptance_raw']), r)[1] for r in READINGS)\n"
                                             "                known[a['adsh']] = max(a['file_date'], utc_to_et(latest).date().isoformat())\n"
                                             "            else:\n"
                                             "                known[a['adsh']] = a['file_date']")]),
    ('body_agreement_gate_disabled', [("    if disagree:\n        return gate(st, 'DATA_GATE_SUBMISSIONS_DISAGREE'",
                                       "    if False:\n        return gate(st, 'DATA_GATE_SUBMISSIONS_DISAGREE'")]),
    ('body_agreement_rows_only', [("        elif lacking:\n", "        elif False:\n")]),
    ('body_cik_int_parse', [("        same = ((isinstance(c, int) and not isinstance(c, bool)) or (isinstance(c, str) and re.fullmatch(r'[0-9]{1,10}', c) is not None)) \\\n"
                             "            and int(c) == int(cik10)",
                             "        same = int(str(c)) == int(cik10) and not isinstance(c, bool)")]),
]


def main():
    args = dict(zip(sys.argv[1::2], sys.argv[2::2]))
    pdir, work, out = args['--protocol-dir'], args['--work'], args['--out']
    os.makedirs(work)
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
                            os.path.join(work, name, 'work'), '--out', os.path.join(work, name, 'res.json')],
                           capture_output=True, text=True, timeout=900)
        if p.returncode == 0:
            r = json.load(open(os.path.join(work, name, 'res.json')))
            failed = sorted(k for k, v in r['checks'].items() if not v)
        else:
            failed = ['TEST_HARNESS_ERROR: ' + p.stderr.strip().splitlines()[-1][:200]]
        results[name] = {'mutation': [{'old': o, 'new': n} for o, n in edits] or None,
                         'code_sha256': hashlib.sha256(code.encode()).hexdigest(), 'failed_checks': failed,
                         'caught_by': None if not edits else ('harness_error' if failed and failed[0].startswith('TEST_HARNESS_ERROR') else 'failed_checks')}
    ok = results['unmutated']['failed_checks'] == [] and all(results[n]['failed_checks'] for n, _ in MUTANTS)
    res = {'what': 'Protocol 008-M v1.4 fixture sensitivity: seeded mutants of p008m.py against test_p008m.py',
           'runtime': {'python': platform.python_version(), 'system': platform.system(), 'machine': platform.machine()},
           'protocol_code_sha256': hashlib.sha256(src.encode()).hexdigest(), 'results': results, 'every_mutant_caught': ok,
           'caught_by_failed_checks': sum(1 for n, _ in MUTANTS if results[n]['caught_by'] == 'failed_checks'),
           'caught_by_harness_error': sum(1 for n, _ in MUTANTS if results[n]['caught_by'] == 'harness_error')}
    open(out, 'w').write(json.dumps(res, indent=2, sort_keys=True) + '\n')
    print(json.dumps({'every_mutant_caught': ok, 'caught': {n: len(results[n]['failed_checks']) for n in results},
                      'harness_errors': [n for n in results if results[n]['caught_by'] == 'harness_error']}))


if __name__ == '__main__':
    main()
