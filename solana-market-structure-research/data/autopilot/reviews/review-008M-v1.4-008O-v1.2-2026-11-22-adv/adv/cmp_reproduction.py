"""Compare every reproduced frozen result of this review with the stored results files and the frozen records:
008-M fixtures (3 interpreters), capture/runner tests (3), capture mutation harness (3.13), 008-O fixtures (3), and, when present,
the 008-M validator mutants and the 008-O mutants. usage: python3 -B -I cmp_reproduction.py OUT.json"""
import hashlib
import json
import os
import sys

I = '/home/claude/review14/inputs'
R = '/tmp/claude-0/review14-scratch/runs'


def canon(o):
    return json.dumps(o, sort_keys=True, separators=(',', ':'), allow_nan=False, ensure_ascii=True)


def h(o):
    return hashlib.sha256(canon(o).encode()).hexdigest()


def load(p):
    return json.load(open(p)) if os.path.isfile(p) else None


out = {}
fm = load(I + '/protocol-008M-v1.4/protocol-008M-v1.4.frozen.json')
fo = load(I + '/protocol-008O-v1.2/protocol-008O-v1.2.frozen.json')
# 008-M fixtures
st = load(I + '/protocol-008M-v1.4/synthetic-tests-008M-v1.4-001.json')
out['m_fixtures'] = {'frozen_cases_sha256': fm['fixtures']['cases_canonical_sha256'], 'stored_cases_sha256': h(st['cases'])}
for v in ('3.13', '3.12', '3.11'):
    r = load('%s/m-fix-%s.json' % (R, v))
    if r:
        out['m_fixtures'][v] = {'all_pass': r['all_pass'], 'checks': len(r['checks']), 'cases': len(r['cases']), 'cases_sha256': h(r['cases']),
                                'checks_equal_stored': r['checks'] == st['checks'], 'cases_equal_stored': r['cases'] == st['cases'],
                                'diagnostics_equal_stored': r['diagnostics'] == st['diagnostics'],
                                'calendar_equal_stored': r['calendar_check_sha256'] == st['calendar_check_sha256'],
                                'code_plan_inputs_equal_stored': [r[k] == st[k] for k in ('code_sha256', 'plan_sha256', 'inputs_sha256')]}
# capture tests
sc = load(I + '/protocol-008M-v1.4/capture-tests-008M-v1.4-001.json')
out['capture_tests'] = {'stored': {'checks': len(sc['checks']), 'all_pass': sc['all_pass']}}
for v in ('3.13', '3.12', '3.11'):
    r = load('%s/cap-tests-%s.json' % (R, v))
    if r:
        out['capture_tests'][v] = {'all_pass': r['all_pass'], 'checks': len(r['checks']), 'checks_equal_stored': r['checks'] == sc['checks'],
                                   'notes_equal_stored': r['notes'] == sc['notes'],
                                   'tool_hashes_equal_stored': [r[k] == sc[k] for k in ('capture_sha256', 'runner_sha256', 'p008m_sha256')]}
# capture mutants
smc = load(I + '/protocol-008M-v1.4/capture-mutation-sensitivity-008M-v1.4-001.json')
for v in ('3.13',):
    r = load('%s/mut-cap-%s.json' % (R, v))
    if r:
        out['capture_mutants_' + v] = {'every_mutant_caught': r['every_mutant_caught'], 'by_intended': r['caught_by_an_intended_check'],
                                       'harness_errors': r['caught_by_harness_error'], 'mutants': len(r['results']) - 1,
                                       'differences_from_stored': sorted(k for k in smc['results'] if smc['results'][k]['failed_checks'] != r['results'][k]['failed_checks']
                                                                         or smc['results'][k]['mutated_sha256'] != r['results'][k]['mutated_sha256']),
                                       'frozen_counts_equal': all(fm['capture_mutation_sensitivity']['failed_checks_per_mutant'][k] == len(r['results'][k]['failed_checks'])
                                                                  for k in fm['capture_mutation_sensitivity']['failed_checks_per_mutant'])}
# 008-M validator mutants
smm = load(I + '/protocol-008M-v1.4/mutation-sensitivity-008M-v1.4-001.json')
for v in ('3.13', '3.12', '3.11'):
    r = load('%s/mut-m-%s.json' % (R, v))
    if r:
        out['validator_mutants_' + v] = {'every_mutant_caught': r['every_mutant_caught'], 'by_checks': r['caught_by_failed_checks'],
                                         'by_harness_error': r['caught_by_harness_error'], 'mutants': len(r['results']) - 1,
                                         'differences_from_stored': sorted(k for k in smm['results'] if smm['results'][k]['failed_checks'] != r['results'][k]['failed_checks']
                                                                           or smm['results'][k]['code_sha256'] != r['results'][k]['code_sha256']),
                                         'frozen_counts_equal': all(fm['mutation_sensitivity']['failed_checks_per_mutant'][k] == len(r['results'][k]['failed_checks'])
                                                                    for k in fm['mutation_sensitivity']['failed_checks_per_mutant'])}
# 008-O fixtures
so = load(I + '/protocol-008O-v1.2/synthetic-tests-008O-v1.2-001.json')
out['o_fixtures'] = {'frozen_cases_sha256': fo['fixtures']['cases_canonical_sha256'], 'stored_cases_sha256': h(so['cases']),
                     'stored_checks_counted': so.get('checks_counted'), 'stored_replay': {k: so['checks']['independent_replay_every_case'].get(k) for k in ('cases', 'full_replays', 'values_compared')}}
for v in ('3.13', '3.12', '3.11'):
    r = load('%s/o-fix-%s.json' % (R, v))
    if r:
        diffs = sorted(k for k in set(r['checks']) | set(so['checks']) if r['checks'].get(k) != so['checks'].get(k))
        out['o_fixtures'][v] = {'all_pass': r['all_pass'], 'checks_counted': r.get('checks_counted'), 'n_checks': len(r['checks']), 'cases': len(r['cases']),
                                'cases_sha256': h(r['cases']), 'cases_equal_stored': r['cases'] == so['cases'], 'check_entries_differing_from_stored': diffs,
                                'replay': {k: r['checks']['independent_replay_every_case'].get(k) for k in ('cases', 'full_replays', 'values_compared')},
                                'ols_numpy': r['checks']['ols_numpy_crosscheck'],
                                'tally': {k: (x['supported'], x['incomplete'], x['not_supported']) for k, x in r['power_size_tally'].items()},
                                'design_equal_stored': r.get('design') == so.get('design'), 'diagnostics_equal_stored': r.get('diagnostics') == so.get('diagnostics')}
# 008-O mutants
smo = load(I + '/protocol-008O-v1.2/mutation-sensitivity-008O-v1.2-001.json')
for v in ('3.13', '3.12', '3.11'):
    r = load('%s/mut-o-%s.json' % (R, v))
    if r:
        sm = {m['name']: m for m in smo['mutants']}
        rm = {m['name']: m for m in r['mutants']}
        out['o_mutants_' + v] = {'all_killed': r['all_killed'], 'killed': r['killed'], 'applied': r['applied'], 'control_passes': r['control_passes'],
                                 'subset': r.get('subset'), 'intended': r.get('v1_2_mutants_caught_by_an_intended_check'),
                                 'differences_from_stored': sorted(n for n in rm if n in sm and (rm[n].get('failed_checks') != sm[n].get('failed_checks')
                                                                                                 or rm[n].get('mutant_sha256') != sm[n].get('mutant_sha256')
                                                                                                 or rm[n].get('killed') != sm[n].get('killed'))),
                                 'wall_seconds': r['runtime']['wall_seconds']}
json.dump(out, open(sys.argv[1], 'w'), indent=1, sort_keys=True)
print(json.dumps(out, indent=1, sort_keys=True))
