"""Compare reproduced 008-O v1.1 fixture results with the stored results, the frozen record and the Mac Linux-VM replay."""
import hashlib, json
I = '/home/claude/review13/inputs'
S = '/tmp/claude-0/review13-scratch'
def canon(o):
    return json.dumps(o, sort_keys=True, separators=(',', ':'), allow_nan=False, ensure_ascii=True)
def h(o):
    return hashlib.sha256(canon(o).encode()).hexdigest()
stored = json.load(open(I + '/protocol-008O-v1.1/synthetic-tests-008O-v1.1-001.json'))
frozen = json.load(open(I + '/protocol-008O-v1.1/protocol-008O-v1.1.frozen.json'))
vm = json.load(open(I + '/handoff-008O-v1.1-001/synthetic-tests-008O-v1.1-vm-py310.json'))
def strip_checks(c):
    return {k: v for k, v in c.items()}
def summ(r):
    return {'python': r['runtime']['python'], 'all_pass': r['all_pass'], 'checks_counted': r['checks_counted'], 'n_checks': len(r['checks']),
            'cases': len(r['cases']), 'cases_sha256': h(r['cases']), 'code': r['code_sha256'], 'p008m': r['p008m_sha256'],
            'ols': r['checks']['ols_numpy_crosscheck'], 'replay': {k: r['checks']['independent_replay_every_case'][k] for k in ('values_compared', 'full_replays', 'cases')},
            'blocked': r['checks']['signals_exact_with_comparator_clear_window']['comparator_days_blocked_by_recent_primary'],
            'tally': {k: (v['supported'], v['incomplete'], v['not_supported']) for k, v in r['power_size_tally'].items()},
            'issuer_key': {k: r['checks']['issuer_key_cik_components'][k] for k in ('cases_checked', 'cases_where_smallest_cik_rule_differs', 'cases_where_every_cik_rule_differs')},
            'wall': r['runtime'].get('suite_wall_seconds')}
out = {'frozen_cases_sha256': frozen['fixtures']['cases_canonical_sha256'], 'stored': summ(stored), 'vm': summ(vm), 'runs': {}}
def ck_noise(c):
    # remove wall-clock fields only
    c = json.loads(json.dumps(c))
    return c
for v in ('313', '312', '311'):
    r = json.load(open('%s/runs/o/synthetic-tests-008O-v1.1-py%s.json' % (S, v)))
    s = summ(r)
    s['cases_equal_stored'] = r['cases'] == stored['cases']
    diffs = sorted(k for k in set(r['checks']) | set(stored['checks']) if r['checks'].get(k) != stored['checks'].get(k))
    s['check_entries_differing_from_stored'] = diffs
    s['diagnostics_equal_stored'] = r['diagnostics'] == stored['diagnostics']
    s['design_equal_stored'] = r['design'] == stored['design']
    out['runs'][v] = s
vd = sorted(k for k in set(vm['checks']) | set(stored['checks']) if vm['checks'].get(k) != stored['checks'].get(k))
out['vm']['check_entries_differing_from_stored'] = vd
out['vm']['cases_equal_stored'] = vm['cases'] == stored['cases']
json.dump(out, open(S + '/adv/scripts/cmp_008o_fixtures.out.json', 'w'), indent=1, sort_keys=True)
print(json.dumps(out, indent=1, sort_keys=True))
