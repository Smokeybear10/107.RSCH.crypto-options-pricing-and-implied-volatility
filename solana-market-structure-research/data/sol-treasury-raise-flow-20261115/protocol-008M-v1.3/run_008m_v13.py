#!/usr/bin/env python3
"""One-command runner for the 008-M v1.3 metadata stage: Phase-1 capture -> p008m plan2 -> Phase-2 capture (only if
PHASE2_PLAN_READY) -> p008m metadata -> capture record. Stops at the first DATA GATE or failure; never retries; never reuses a run
directory; never overwrites the capture record.

The capture record (protocol-008M-v1.3/capture-record-008M.json) is written once, right after the metadata step: the UTC time and
the sha256 of every captured receipt, body and STOPPED file, of the plan2 outputs, and of metadata-008M.json and accessions-008M.csv,
with the metadata results_canonical_sha256. Protocol 008-O checks the current files against it.

usage:
  SEC_UA='Name contact@example.org' python -B -I run_008m_v13.py --data-root DATA_ROOT
DATA_ROOT is the folder that holds sol-treasury-raise-flow-20261115/ (on the Mac: $HOME/sol-research-staging-20261115/data).
"""
import datetime
import hashlib
import json
import os
import subprocess
import sys

S8 = 'sol-treasury-raise-flow-20261115'
RECORD = 'capture-record-008M.json'


def sha_file(p):
    return hashlib.sha256(open(p, 'rb').read()).hexdigest()


def files_under(root, rel):
    out = {}
    base = os.path.join(root, rel)
    for d, _, fs in os.walk(base):
        for f in sorted(fs):
            p = os.path.join(d, f)
            out[os.path.relpath(p, root)] = sha_file(p)
    return dict(sorted(out.items()))


def write_record(root, m, cfg, meta_dir, plan2_dir):
    path = os.path.join(m, RECORD)
    meta = json.load(open(os.path.join(meta_dir, 'metadata-008M.json')))
    files = {}
    for rel in (cfg['phase1_run_dir'], cfg['phase2_run_dir'], os.path.relpath(plan2_dir, root), os.path.relpath(meta_dir, root)):
        if os.path.isdir(os.path.join(root, rel)):
            files.update(files_under(root, rel))
    rec = {'protocol': '008M v1.3', 'what': 'capture record written once by run_008m_v13.py right after the metadata step',
           'utc': datetime.datetime.now(datetime.timezone.utc).isoformat(), 'metadata_status': meta['status'],
           'metadata_results_canonical_sha256': meta['results_canonical_sha256'], 'files_sha256': files,
           'user_agent_declared': True}
    with open(path, 'x') as f:                       # never overwritten
        f.write(json.dumps(rec, indent=2, sort_keys=True) + '\n')
    return path


def main(argv):
    opts = dict(zip(argv[1::2], argv[2::2]))
    root = opts['--data-root']
    m = os.path.join(root, S8, 'protocol-008M-v1.3')
    if os.path.exists(os.path.join(m, RECORD)):
        sys.stderr.write('capture record already exists: the stage has been captured; nothing run\n')
        return 2
    inputs = os.path.join(m, 'protocol-008M-v1.3-inputs.json')
    cfg = json.load(open(inputs))
    py = [sys.executable, '-B', '-I']
    cap, val = os.path.join(m, 'capture_008m.py'), os.path.join(m, 'p008m.py')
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
    rec = write_record(root, m, cfg, out3, out2)
    print(json.dumps({'plan2_status': plan2['status'], 'metadata_status': meta['status'], 'counts': meta.get('counts'),
                      'problems': meta.get('problems'), 'capture_record': os.path.relpath(rec, root)}, indent=1, sort_keys=True))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
