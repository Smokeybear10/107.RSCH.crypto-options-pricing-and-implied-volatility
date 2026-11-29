"""Section 9 claim: the 4,000 s Phase-1 cap fits 107 requests plus the whole retry budget of 30 recovered 60 s timeouts (the
frozen capture test only exercises 12). Also: Phase 2 with its whole retry budget of 40 recovered 30 s timeouts. Real
capture_009.py on the frozen fake network and real p009.py analyze, frozen 'pass' world. Synthetic only.
usage: python3 -B -I budget_30_timeouts.py WORK OUT.json"""
import json, os, shutil, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import harness as H
T = H.T
work, outp = sys.argv[1], sys.argv[2]
os.makedirs(work)


def timeouts(nth, path):
    def wrap(net, clock):
        seen = {'n': 0, 'hit': set()}
        def call(method, url, body, timeout, max_bytes):
            if path in url:
                seen['n'] += 1
                k = seen['n']
                if k in nth:                 # the first attempt of these requests times out after the full timeout
                    clock[0] += timeout
                    return None, {}, b'', 'TimeoutError: reviewer fixture'
            return net(method, url, body, timeout, max_bytes)
        return call
    return wrap


out = {}
cases = (('phase1_30_recovered_60s_timeouts', set(range(4, 4 + 3 * 30, 3)), 'kobe.mainnet'),
         ('phase2_40_recovered_30s_timeouts', set(range(20, 20 + 10 * 40, 10)), '/rest/funding-rate'))
for tag, nth, path in cases:
    s, root = H.world(tag, work, net_wrap=timeouts(nth, path))
    res = json.load(open(os.path.join(root, 'out-%s' % tag, 'results.json')))
    cd = os.path.join(root, T.STUDY, T.CAPTURE_NAME)
    st = {p: json.load(open(os.path.join(cd, p, 'STOPPED.json'))) for p in ('phase1-run-001', 'phase2-run-001') if os.path.isdir(os.path.join(cd, p))}
    out[tag] = {'timeouts_injected': len(nth), 'capture_exit': s['capture_exit'], 'stopped': st, 'decision': s['decision']}
    print(tag, json.dumps(out[tag]), flush=True)
    shutil.rmtree(root, ignore_errors=True)
json.dump(out, open(outp, 'x'), indent=1, sort_keys=True)
shutil.rmtree(work, ignore_errors=True)
