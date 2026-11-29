"""v1.3 RE-RUN (reviewer edit: the stop is now two real SIGHUPs sent from inside the open() of receipts.ndjson, because v1.3
blocks signals during the set-up; an exception raised directly from open() would not model a signal any more).
Original v1.2 text: A stop in the few statements of run_phase() before its try: (os.makedirs of raw/, then open(receipts.ndjson)) leaves the
phase without STOPPED.json; main() still writes the record. For Phase 2 that is a gate-A problem (check_run adds it to gate A),
so the whole protocol becomes INCOMPLETE (data gate: A) instead of leaving only the US venue unresolved (section 9: "a stop for
any reason leaves the US venue unresolved"). The stop is injected deterministically by making the capture tool's open() of
phase2-run-001/receipts.ndjson raise KeyboardInterrupt, the exception its signal handler raises. Compared with a Ctrl-C at the
first Phase-2 GET. World: the frozen 'neg_funding' (primary NOT SUPPORTED). Real capture_009.py on the frozen fake network and
real p009.py analyze; synthetic only.  usage: python3 -B -I phase2_setup_interrupt.py WORK OUT.json"""
import builtins, contextlib, io, json, os, shutil, signal, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import harness as H
T = H.T
work, outp = sys.argv[1], sys.argv[2]
os.makedirs(work)
signal.signal(signal.SIGHUP, lambda *a: None)     # the demo process itself survives the deferred second SIGHUP (the tool restores this handler)
out = {}
for tag in ('ctrl_c_at_first_phase2_get', 'stop_before_run_phase_try'):
    w = T.base_world(tag, bin_rate=lambda t: -0.00005)
    root, pdir = T.build_root(w, work, H.COPY)
    clock = [1000.0]
    net = T.FakeNet(w, clock)
    cap = T.load(os.path.join(pdir, 'capture_009.py'), 'cap_' + tag)

    def http(method, url, body, timeout, max_bytes, net=net, tag=tag):
        if tag == 'ctrl_c_at_first_phase2_get' and '/rest/funding-rate' in url:
            raise KeyboardInterrupt()
        return net(method, url, body, timeout, max_bytes)
    cap.HTTP, cap.CLOCK, cap.PREFLIGHT = http, (lambda: clock[0]), (lambda h: None)
    cap.SLEEP = lambda s: clock.__setitem__(0, clock[0] + s)
    if tag == 'stop_before_run_phase_try':
        def op(path, *a, **k):
            if str(path).endswith(os.path.join('phase2-run-001', 'receipts.ndjson')):
                os.kill(os.getpid(), signal.SIGHUP)        # v1.3 re-run: a real signal inside the set-up (blocked there)
                os.kill(os.getpid(), signal.SIGHUP)        # and a second one
            return builtins.open(path, *a, **k)
        cap.open = op
    exc = None
    with contextlib.redirect_stdout(io.StringIO()):
        try:
            cap.main(['capture_009.py', '--data-root', root])
        except BaseException as e:
            exc = type(e).__name__
    res, o, pm = T.run_analyze(root, pdir, w)
    cd = os.path.join(root, T.STUDY, T.CAPTURE_NAME)
    out[tag] = {'capture_exception': exc, 'record_written': os.path.isfile(os.path.join(cd, 'capture-record-009.json')),
                'phase2_STOPPED': os.path.isfile(os.path.join(cd, 'phase2-run-001', 'STOPPED.json')),
                'gate_A_problems': res['gates']['A']['problems'][:3], 'decision': res['decision']}
    print(tag, json.dumps(out[tag]), flush=True)
    shutil.rmtree(root, ignore_errors=True)
json.dump(out, open(outp, 'x'), indent=1, sort_keys=True)
shutil.rmtree(work, ignore_errors=True)
