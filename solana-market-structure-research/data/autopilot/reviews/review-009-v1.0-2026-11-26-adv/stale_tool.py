"""capture_009.py checks the frozen list of DATA_ROOT/<study>/protocol-009, but hashes and runs ITSELF (__file__). A
different copy run from elsewhere (one comment line changed) passes the refusal checks, sends every request, and the study
is then permanently INCOMPLETE at gate A. Usage: python3.13 -B -I stale_tool.py OUT.json"""
import contextlib
import io
import json
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import harness as H  # noqa: E402

T = H.T


def main(argv):
    work = H.fresh(os.path.join(H.REVIEW, 'stale-work'))
    try:
        w = H.world('pass')
        root, pdir = T.build_root(w, work, H.COPY)
        other = os.path.join(work, 'Downloads')
        os.makedirs(other)
        src = open(os.path.join(H.COPY, 'capture_009.py')).read()
        stale = os.path.join(other, 'capture_009.py')
        open(stale, 'w').write(src.replace("VERSION = 'capture-009-1.0'", "VERSION = 'capture-009-1.0'  # an older or edited copy"))
        cap = H.load(stale, 'cap_stale')
        clock = [1000.0]
        net = T.FakeNet(w, clock)
        cap.HTTP, cap.CLOCK = net, (lambda: clock[0])
        cap.SLEEP = lambda s: clock.__setitem__(0, clock[0] + s)
        with contextlib.redirect_stdout(io.StringIO()):
            code = cap.main(['capture_009.py', '--data-root', root])
        res = H.analyze(root, pdir, 'stale')
        r = {'stale_tool_exit': code, 'requests_sent': len(net.calls), 'analysis_decision': res['decision'],
             'gate_A_problems': res['gates']['A']['problems'][:3]}
        print(json.dumps(r, indent=1))
        open(argv[1], 'w').write(json.dumps(r, indent=1, sort_keys=True) + '\n')
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == '__main__':
    main(sys.argv)
