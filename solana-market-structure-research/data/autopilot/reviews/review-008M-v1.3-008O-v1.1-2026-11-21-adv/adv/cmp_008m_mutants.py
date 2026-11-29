"""Compare the reproduced 008-M v1.3 mutation run with the stored report."""
import json
I = '/home/claude/review13/inputs'
S = '/tmp/claude-0/review13-scratch'
st = json.load(open(I + '/protocol-008M-v1.3/mutation-sensitivity-008M-v1.3-001.json'))
me = json.load(open(S + '/runs/mutm/mutation-sensitivity-008M-v1.3-py313.json'))
out = {'stored_every_caught': st['every_mutant_caught'], 'mine_every_caught': me['every_mutant_caught'],
       'stored_by_checks': st['caught_by_failed_checks'], 'mine_by_checks': me['caught_by_failed_checks'],
       'stored_by_harness': st['caught_by_harness_error'], 'mine_by_harness': me['caught_by_harness_error'], 'per_mutant': {}}
for n in sorted(st['results']):
    a, b = st['results'][n], me['results'].get(n, {})
    out['per_mutant'][n] = {'n_failed': len(b.get('failed_checks', [])), 'same_failed_set': a['failed_checks'] == b.get('failed_checks'),
                            'same_mutant_sha': a['code_sha256'] == b.get('code_sha256'), 'caught_by': b.get('caught_by'),
                            'failed': b.get('failed_checks')}
out['all_same'] = all(v['same_failed_set'] and v['same_mutant_sha'] for v in out['per_mutant'].values()) and set(st['results']) == set(me['results'])
json.dump(out, open(S + '/adv/scripts/cmp_008m_mutants.out.json', 'w'), indent=1, sort_keys=True)
print(json.dumps({k: v for k, v in out.items() if k != 'per_mutant'}, indent=1))
for n, v in out['per_mutant'].items():
    print('%-38s %2d same=%s sha=%s %s' % (n, v['n_failed'], v['same_failed_set'], v['same_mutant_sha'], v['caught_by']))
