"""Does capture_009.py write its record on SIGTERM / SIGHUP (closing the Terminal window)? Runs the real capture tool in a
child process against the frozen fake network (each fake request takes 20 ms of real time), signals it after 1 s, then
checks the capture folder, re-runs the capture (must refuse) and analyzes. Usage: python3.13 -B -I signal_capture.py OUT.json"""
import json
import os
import shutil
import signal
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import harness as H  # noqa: E402

CHILD = r'''
import sys, time
sys.path.insert(0, %r)
import harness as H
root = sys.argv[1]
pdir = root + '/sol-staked-carry-20261126/protocol-009'
w = H.world('pass')
cap = H.load(pdir + '/capture_009.py', 'cap_child')
clock = [1000.0]
net = H.T.FakeNet(w, clock)
def http(*a):
    time.sleep(0.02)
    return net(*a)
cap.HTTP = http
cap.CLOCK = lambda: clock[0]
cap.SLEEP = lambda s: clock.__setitem__(0, clock[0] + s)
sys.exit(cap.main(['capture_009.py', '--data-root', root]))
''' % HERE


def one(sig, tag):
    work = H.fresh(os.path.join(H.REVIEW, 'sig-work', tag))
    try:
        w = H.world('pass')
        root, pdir = H.T.build_root(w, work, H.COPY)
        child = os.path.join(work, 'child.py')
        open(child, 'w').write(CHILD)
        p = subprocess.Popen([sys.executable, '-B', '-I', child, root], stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd='/tmp')
        time.sleep(1.0)
        p.send_signal(sig)
        out, err = p.communicate(timeout=30)
        cap = os.path.join(root, H.T.STUDY, 'capture-009')
        p1 = os.path.join(cap, 'phase1-run-001')
        n_rec = sum(1 for ln in open(os.path.join(p1, 'receipts.ndjson')) if ln.strip()) if os.path.isfile(os.path.join(p1, 'receipts.ndjson')) else None
        r = {'signal': sig.name, 'child_returncode': p.returncode, 'capture_dir_exists': os.path.isdir(cap),
             'receipts_written': n_rec, 'STOPPED.json': os.path.isfile(os.path.join(p1, 'STOPPED.json')),
             'capture-record-009.json': os.path.isfile(os.path.join(cap, 'capture-record-009.json'))}
        # a second capture attempt must refuse (the capture is never repeated)
        code, exc, net, txt = H.T.run_capture(w, root, pdir)
        r['second_capture_exit'] = code
        r['second_capture_requests'] = len(net.calls)
        res = H.analyze(root, pdir, tag)
        r['analysis_decision'] = res['decision']
        r['gate_A_problems'] = res['gates']['A']['problems'][:3]
        return r
    finally:
        shutil.rmtree(work, ignore_errors=True)


def main(argv):
    res = {'SIGTERM': one(signal.SIGTERM, 'term'), 'SIGHUP': one(signal.SIGHUP, 'hup'), 'SIGINT_control': one(signal.SIGINT, 'int')}
    print(json.dumps(res, indent=1))
    open(argv[1], 'w').write(json.dumps(res, indent=1, sort_keys=True) + '\n')
    shutil.rmtree(os.path.join(H.REVIEW, 'sig-work'), ignore_errors=True)


if __name__ == '__main__':
    main(sys.argv)
