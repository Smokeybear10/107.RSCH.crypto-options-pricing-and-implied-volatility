"""Compare reproduced capture-test results with the stored results and the Mac Linux-VM replay."""
import json
I = '/home/claude/review13/inputs'
S = '/tmp/claude-0/review13-scratch'
stored = json.load(open(I + '/protocol-008M-v1.3/capture-tests-008M-v1.3-001.json'))
vm = json.load(open(I + '/handoff-008M-v1.3-001/capture-tests-008M-v1.3-vm-py310.json'))
out = {'stored': {'n': len(stored['checks']), 'all_pass': stored['all_pass'], 'runtime': stored['runtime'], 'capture': stored['capture_sha256'], 'p008m': stored['p008m_sha256']},
       'vm': {'n': len(vm['checks']), 'all_pass': vm['all_pass'], 'runtime': vm['runtime'], 'checks_equal_stored': vm['checks'] == stored['checks'],
              'capture_equal': vm['capture_sha256'] == stored['capture_sha256'], 'p008m_equal': vm['p008m_sha256'] == stored['p008m_sha256']}, 'runs': {}}
for v in ('313', '312', '311'):
    r = json.load(open('%s/runs/cap/capture-tests-008M-v1.3-py%s.json' % (S, v)))
    out['runs'][v] = {'n': len(r['checks']), 'all_pass': r['all_pass'], 'checks_equal_stored': r['checks'] == stored['checks'],
                      'capture_equal': r['capture_sha256'] == stored['capture_sha256'], 'p008m_equal': r['p008m_sha256'] == stored['p008m_sha256'],
                      'python': r['runtime']['python']}
out['check_names'] = sorted(stored['checks'])
json.dump(out, open(S + '/adv/scripts/cmp_capture_tests.out.json', 'w'), indent=1, sort_keys=True)
print(json.dumps(out, indent=1, sort_keys=True))
