"""Compare reproduced 008-M v1.3 fixture results with the stored results file and the frozen record."""
import hashlib, json, sys
I = '/home/claude/review13/inputs'
S = '/tmp/claude-0/review13-scratch'
def canon(o):
    return json.dumps(o, sort_keys=True, separators=(',', ':'), allow_nan=False, ensure_ascii=True)
def h(o):
    return hashlib.sha256(canon(o).encode()).hexdigest()
stored = json.load(open(I + '/protocol-008M-v1.3/synthetic-tests-008M-v1.3-001.json'))
frozen = json.load(open(I + '/protocol-008M-v1.3/protocol-008M-v1.3.frozen.json'))
vm = json.load(open(I + '/handoff-008M-v1.3-001/synthetic-tests-008M-v1.3-vm-py310.json'))
out = {'frozen_cases_sha256': frozen['fixtures']['cases_canonical_sha256'], 'stored': {}, 'vm': {}, 'runs': {}}
for name, r in [('stored', stored), ('vm', vm)]:
    out[name] = {'runtime': r['runtime'], 'checks': len(r['checks']), 'all_pass': r['all_pass'], 'cases': len(r['cases']),
                 'cases_sha256': h(r['cases']), 'code': r['code_sha256'], 'plan': r['plan_sha256'], 'inputs': r['inputs_sha256'],
                 'calendar': r['calendar_check_sha256']}
for v in ('313', '312', '311'):
    r = json.load(open('%s/runs/m/synthetic-tests-008M-v1.3-py%s.json' % (S, v)))
    out['runs'][v] = {'runtime': r['runtime']['python'], 'checks': len(r['checks']), 'all_pass': r['all_pass'], 'cases': len(r['cases']),
                      'cases_sha256': h(r['cases']), 'cases_equal_stored': r['cases'] == stored['cases'],
                      'checks_equal_stored': r['checks'] == stored['checks'],
                      'shas_equal_stored': all(r[k] == stored[k] for k in ('code_sha256', 'plan_sha256', 'inputs_sha256', 'calendar_check_sha256')),
                      'diagnostics_equal_stored': r['diagnostics'] == stored['diagnostics'], 'tz_points': r['tz_crosscheck_points']}
out['vm_cases_equal_stored'] = vm['cases'] == stored['cases']
out['vm_checks_equal_stored'] = vm['checks'] == stored['checks']
json.dump(out, open(S + '/adv/scripts/cmp_008m_fixtures.out.json', 'w'), indent=1, sort_keys=True)
print(json.dumps(out, indent=1, sort_keys=True))
