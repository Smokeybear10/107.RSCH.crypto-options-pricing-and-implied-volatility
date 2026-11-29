"""F5 residual: a second signal that arrives after CPython has started the Python-level handler for the first one but before
_raise_interrupt() has blocked the signals runs the handler a second time (CPython re-checks pending signals at the next
function entry) and raises a second KeyboardInterrupt inside run_phase()'s except/finally, before _Deferred is entered.
STOPPED.json of the running phase is then never written. In Phase 2 that fails gate A (check_run adds the problem to gate A),
so a world whose primary is NOT SUPPORTED becomes INCOMPLETE (data gate: A) instead of NOT SUPPORTED with the US venue
unresolved, as section 9 promises for a closed Terminal.

Part A is deterministic: the handler is wrapped so that, on its first call only, it sends the same signal to its own process
before calling the frozen _raise_interrupt (a second signal landing in that window). Part B is empirical: the parent sends
two real signals d microseconds apart while the child is blocked inside a Phase-2 request.
The real capture_009.py runs in a child process on the frozen fake network (test_p009.FakeNet); no network. Synthetic only.
usage: python3 -B -I signal_race.py WORK OUT.json [trials_per_delay]"""
import contextlib, io, json, os, shutil, signal, subprocess, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import harness as H
T = H.T
work, outp = sys.argv[1], sys.argv[2]
trials = int(sys.argv[3]) if len(sys.argv) > 3 else 12
os.makedirs(work)
KW = "{'bin_rate': (lambda t: -0.00005)}"                    # the frozen 'neg_funding' world: primary NOT SUPPORTED
w = T.base_world('sigrace', bin_rate=lambda t: -0.00005)
root, pdir = T.build_root(w, work, H.COPY)
cd = os.path.join(root, T.STUDY, T.CAPTURE_NAME)
RUNNER = r'''
import importlib.util, json, os, signal, sys, time
sys.dont_write_bytecode = True
copy, root, flag, mode, k = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4], int(sys.argv[5])
spec = importlib.util.spec_from_file_location('tp', os.path.join(copy, 'test_p009.py')); T = importlib.util.module_from_spec(spec); spec.loader.exec_module(T)
w = T.base_world('sigrace', **%s)
clock = [1000.0]
net = T.FakeNet(w, clock)
n = [0]
def http(method, url, body, timeout, max_bytes):
    if '/rest/funding-rate' in url:
        n[0] += 1
        if n[0] == k:
            open(flag, 'w').write('blocked')
            time.sleep(20)                       # a slow gateway: the signal arrives while the request is in flight
    return net(method, url, body, timeout, max_bytes)
pdir = os.path.join(root, T.STUDY, T.PROTO_NAME)
spec = importlib.util.spec_from_file_location('cap', os.path.join(pdir, 'capture_009.py')); cap = importlib.util.module_from_spec(spec); spec.loader.exec_module(cap)
cap.HTTP, cap.CLOCK, cap.PREFLIGHT = http, (lambda: clock[0]), (lambda h: None)
cap.SLEEP = lambda s: clock.__setitem__(0, clock[0] + s)
if mode == 'self':
    orig, first = cap._raise_interrupt, [True]
    def wrapped(signum, frame):
        if first[0]:
            first[0] = False
            os.kill(os.getpid(), signum)         # a second signal lands before the frozen handler blocks the signals
        return orig(signum, frame)
    cap._raise_interrupt = wrapped
sys.exit(cap.main(['capture_009.py', '--data-root', root]))
''' % KW
rp = os.path.join(work, 'runner.py')
open(rp, 'w').write(RUNNER)
env = {k: v for k, v in os.environ.items() if not k.lower().endswith('_proxy')}
pm = T.load(os.path.join(pdir, 'p009.py'), 'p009_sigrace')


def state():
    st2 = os.path.join(cd, 'phase2-run-001', 'STOPPED.json')
    rec = os.path.join(cd, 'capture-record-009.json')
    ok_rec = False
    if os.path.isfile(rec):
        try:
            json.load(open(rec)); ok_rec = True
        except ValueError:
            pass
    partial = [fn for _, _, fs in os.walk(cd) for fn in fs if fn.endswith('.partial')]
    return {'phase2_STOPPED': os.path.isfile(st2), 'record_readable': ok_rec, 'partial_files': partial}


def decision():
    o = os.path.join(work, 'out-%d' % time.time_ns())
    with contextlib.redirect_stdout(io.StringIO()):
        res = pm.analyze(root, os.path.join(pdir, T.INPUTS_NAME), o, T.record_sha(root), T.sha_f(os.path.join(pdir, T.LIST_NAME)))
    shutil.rmtree(o, ignore_errors=True)
    return {'decision': res['decision'], 'gate_A_problems': res['gates']['A']['problems'][:3],
            'us_problems': (res.get('us', {}).get('gate', {}).get('problems') or [])[:2]}


def trial(mode, sig, gap_us, k=200):
    shutil.rmtree(cd, ignore_errors=True)
    flag = os.path.join(work, 'flag')
    if os.path.exists(flag):
        os.remove(flag)
    p = subprocess.Popen([sys.executable, '-B', '-I', rp, H.COPY, root, flag, mode, str(k)], stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, env=env)
    t_end = time.time() + 120
    while not os.path.exists(flag) and time.time() < t_end and p.poll() is None:
        time.sleep(0.01)
    time.sleep(0.1)
    p.send_signal(sig)
    if gap_us is not None:
        t0 = time.perf_counter_ns()
        while time.perf_counter_ns() - t0 < gap_us * 1000:
            pass
        try:
            p.send_signal(sig)
        except ProcessLookupError:
            pass
    try:
        rc = p.wait(timeout=60)
    except subprocess.TimeoutExpired:
        p.kill(); rc = 'killed'
    return dict(state(), exit=rc)


out = {'A_deterministic': {}, 'B_empirical': {}}
for tag, mode, sig in (('single SIGHUP (control)', 'plain', signal.SIGHUP), ('SIGHUP, second inside the handler window', 'self', signal.SIGHUP),
                       ('SIGINT, second inside the handler window', 'self', signal.SIGINT)):
    r = trial(mode, sig, None)
    r.update(decision())
    out['A_deterministic'][tag] = r
    print(tag, json.dumps(r), flush=True)
cases = {}
for gap in (0, 5, 10, 20, 40, 80, 160):
    agg = {'trials': 0, 'phase2_STOPPED_missing': 0, 'record_missing': 0, 'partial_left': 0}
    for _ in range(trials):
        r = trial('plain', signal.SIGHUP, gap)
        agg['trials'] += 1
        agg['phase2_STOPPED_missing'] += not r['phase2_STOPPED']
        agg['record_missing'] += not r['record_readable']
        agg['partial_left'] += bool(r['partial_files'])
        if not r['phase2_STOPPED'] and 'stopped_missing' not in cases:
            cases['stopped_missing'] = dict(r, gap_us=gap, **decision())
    out['B_empirical']['two SIGHUP %d us apart' % gap] = agg
    print(gap, json.dumps(agg), flush=True)
out['B_example_of_a_lost_STOPPED'] = cases.get('stopped_missing')
json.dump(out, open(outp, 'x'), indent=1, sort_keys=True)
shutil.rmtree(work, ignore_errors=True)
