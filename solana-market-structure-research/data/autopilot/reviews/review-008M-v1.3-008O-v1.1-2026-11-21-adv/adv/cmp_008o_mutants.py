"""Compare the reproduced 008-O v1.1 mutation run with the stored report."""
import json
I = '/home/claude/review13/inputs'
S = '/tmp/claude-0/review13-scratch'
st = json.load(open(I + '/protocol-008O-v1.1/mutation-sensitivity-008O-v1.1-001.json'))
me = json.load(open(S + '/runs/muto/mutation-sensitivity-008O-v1.1-py313.json'))
sm = {m['name']: m for m in st['mutants']}
mm = {m['name']: m for m in me['mutants']}
out = {'stored': {k: st[k] for k in ('applied', 'killed', 'all_killed', 'control_passes')}, 'mine': {k: me[k] for k in ('applied', 'killed', 'all_killed', 'control_passes')},
       'stored_wall_s': st['runtime']['wall_seconds'], 'mine_wall_s': me['runtime']['wall_seconds'], 'per_mutant': {}}
for n in sm:
    a, b = sm[n], mm.get(n, {})
    out['per_mutant'][n] = {'killed': b.get('killed'), 'how': b.get('how'), 'failed': b.get('failed_checks'),
                            'same_failed': a.get('failed_checks') == b.get('failed_checks'), 'same_sha': a.get('mutant_sha256') == b.get('mutant_sha256')}
out['all_same'] = set(sm) == set(mm) and all(v['same_failed'] and v['same_sha'] for v in out['per_mutant'].values())
json.dump(out, open(S + '/adv/scripts/cmp_008o_mutants.out.json', 'w'), indent=1, sort_keys=True)
print(json.dumps({k: v for k, v in out.items() if k != 'per_mutant'}, indent=1))
for n, v in out['per_mutant'].items():
    print('%-36s killed=%s same=%s sha=%s %s' % (n, v['killed'], v['same_failed'], v['same_sha'], v['failed']))
