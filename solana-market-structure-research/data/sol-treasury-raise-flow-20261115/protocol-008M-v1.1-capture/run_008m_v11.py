#!/usr/bin/env python3
"""One-command runner for the 008-M v1.1 metadata stage: Phase-1 capture -> p008m plan2 -> Phase-2 capture (only if
PHASE2_PLAN_READY) -> p008m metadata. Stops at the first DATA GATE or failure; never retries; never reuses a run directory.

usage:
  SEC_UA='Name contact@example.org' python -B -I run_008m_v11.py --data-root DATA_ROOT
DATA_ROOT is the folder that holds sol-treasury-raise-flow-20261115/ (on the Mac: /Users/thomasou/sol-research-staging-20261115/data).
"""
import json
import os
import subprocess
import sys

S8 = 'sol-treasury-raise-flow-20261115'


def main(argv):
    opts = dict(zip(argv[1::2], argv[2::2]))
    root = opts['--data-root']
    here = os.path.dirname(os.path.abspath(__file__))
    m = os.path.join(root, S8, 'protocol-008M-v1.1')
    inputs = os.path.join(m, 'protocol-008M-v1.1-inputs.json')
    cfg = json.load(open(inputs))
    py = [sys.executable, '-B', '-I']
    cap, val = os.path.join(here, 'capture_008m.py'), os.path.join(m, 'p008m.py')
    p1 = os.path.join(root, cfg['phase1_run_dir'])
    r = subprocess.run(py + [cap, 'phase1', '--plan', os.path.join(root, cfg['plan']['path']), '--run-dir', p1])
    if r.returncode in (2, 3):
        print(json.dumps({'stage': 'phase1', 'result': 'NOT_RUN', 'exit': r.returncode}))
        return r.returncode
    out2 = os.path.join(m, 'plan2-out-001')
    subprocess.run(py + [val, 'plan2', '--data-root', root, '--inputs', inputs, '--out', out2], check=True)
    plan2 = json.load(open(os.path.join(out2, 'phase2-request-plan-008M.json')))
    if plan2['status'] == 'PHASE2_PLAN_READY':
        r = subprocess.run(py + [cap, 'phase2', '--plan2', os.path.join(out2, 'phase2-request-plan-008M.json'),
                                 '--phase1-run-dir', p1, '--run-dir', os.path.join(root, cfg['phase2_run_dir'])])
        if r.returncode in (2, 3):
            print(json.dumps({'stage': 'phase2', 'result': 'NOT_RUN', 'exit': r.returncode}))
            return r.returncode
    out3 = os.path.join(m, 'metadata-out-001')
    subprocess.run(py + [val, 'metadata', '--data-root', root, '--inputs', inputs, '--out', out3], check=True)
    meta = json.load(open(os.path.join(out3, 'metadata-008M.json')))
    print(json.dumps({'plan2_status': plan2['status'], 'metadata_status': meta['status'], 'counts': meta.get('counts'),
                      'problems': meta.get('problems')}, indent=1, sort_keys=True))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
