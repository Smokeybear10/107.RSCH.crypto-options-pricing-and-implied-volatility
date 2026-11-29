#!/usr/bin/env python3
"""One-command runner for the 008-M v1.4 metadata stage.

Steps: frozen-list check -> Phase-1 capture -> p008m plan2 -> Phase-2 capture (only if PHASE2_PLAN_READY) -> p008m metadata ->
capture record. It stops at the first DATA GATE, refusal or failure, never retries and never reuses a run directory.

  - Before anything runs, every file in protocol-008M-v1.4.sha256 must match, and the list must pin the three tools, the inputs
    and the plan (F6). On a mismatch nothing is run or written.
  - The capture record (protocol-008M-v1.4/capture-record-008M.json) is written once, never overwritten, after the last step
    that ran, whenever Phase 1 has started: also after a Phase-2 refusal, a gate or a validator failure (F5). It holds the
    UTC time, the step the run stopped at, the sha256 of the frozen list and of p008m.py, capture_008m.py and this runner,
    the sha256 of every captured receipt, body and STOPPED file, of the plan2 outputs and of the metadata outputs that
    exist, and the metadata status and results_canonical_sha256 if the metadata step ran. Protocol 008-O checks all of it.
  - The runner prints the record's sha256. Pin it outside the operator's folder (for example, send it in the chat) so that a
    later rewrite of the record can be detected.
  - A run that refused before Phase 1 wrote anything leaves no record. A gated or failed stage is not re-pulled without a
    new freeze.
  - Exit codes: 0 only when the metadata stage is accepted; 1 for a gate, a failed step or a runner error; 2 or 3 when a capture
    refused to start (3: the TLS preflight failed) or the runner refused to start (2).

usage:
  SEC_UA='<one line: requester name, then a bare e-mail address>' python -B -I run_008m_v14.py --data-root DATA_ROOT
DATA_ROOT is the folder that holds sol-treasury-raise-flow-20261115/ (on the Mac: $HOME/sol-research-staging-20261115/data).
"""
import datetime
import hashlib
import json
import os
import subprocess
import sys

S8 = 'sol-treasury-raise-flow-20261115'
VDIR = 'protocol-008M-v1.4'
RECORD = 'capture-record-008M.json'
LIST = 'protocol-008M-v1.4.sha256'
TOOLS = ('p008m.py', 'capture_008m.py', 'run_008m_v14.py')
INPUTS = 'protocol-008M-v1.4-inputs.json'
PLAN = 'edgar-metadata-plan-008M-v1.4.json'
REQUIRED = TOOLS + (INPUTS, PLAN)                  # the list must pin at least these
ACCEPTED = 'METADATA_ACCEPTED_ASSUMED_LAG_SCREEN_ONLY'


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


def check_list(m):
    """Every file in the frozen sha256 list must exist and match, and the list must pin the three tools, the inputs and the plan."""
    lp = os.path.join(m, LIST)
    if not os.path.isfile(lp):
        return ['%s missing' % LIST]
    bad, names = [], set()
    for ln in open(lp).read().splitlines():
        parts = ln.split('  ', 1)
        if len(parts) != 2:
            bad.append('malformed list line')
            continue
        h, nm = parts
        names.add(nm)
        fp = os.path.join(m, nm)
        if not os.path.isfile(fp) or sha_file(fp) != h:
            bad.append('%s missing or differs from the frozen list' % nm)
    missing = [t for t in REQUIRED if t not in names]
    if missing:
        bad.append('the list does not pin %s' % ', '.join(missing))
    return bad


def write_record(root, m, cfg, meta_dir, plan2_dir, stopped_at):
    path = os.path.join(m, RECORD)
    mp = os.path.join(meta_dir, 'metadata-008M.json')
    meta = json.load(open(mp)) if os.path.isfile(mp) else None
    files = {}
    for rel in (cfg['phase1_run_dir'], cfg['phase2_run_dir'], os.path.relpath(plan2_dir, root), os.path.relpath(meta_dir, root)):
        if os.path.isdir(os.path.join(root, rel)):
            files.update(files_under(root, rel))
    rec = {'protocol': '008M v1.4', 'what': 'capture record written once by run_008m_v14.py after the last step that ran',
           'utc': datetime.datetime.now(datetime.timezone.utc).isoformat(), 'stopped_at': stopped_at,
           'metadata_status': meta['status'] if meta else None,
           'metadata_results_canonical_sha256': meta['results_canonical_sha256'] if meta else None,
           'sha256_list': sha_file(os.path.join(m, LIST)), 'tools_sha256': {t: sha_file(os.path.join(m, t)) for t in TOOLS},
           'files_sha256': dict(sorted(files.items())), 'user_agent_declared': True}
    with open(path, 'x') as f:                       # never overwritten
        f.write(json.dumps(rec, indent=2, sort_keys=True) + '\n')
    return path


def pipeline(root, run=subprocess.run):
    """Returns (exit code, summary). `run` is subprocess.run; the fixtures pass a stand-in."""
    m = os.path.join(root, S8, VDIR)
    if os.path.exists(os.path.join(m, RECORD)):
        return 2, {'result': 'NOT_RUN', 'why': 'capture record already exists: the stage has been captured'}
    bad = check_list(m)
    if bad:
        return 2, {'result': 'NOT_RUN', 'why': 'frozen list check failed: ' + '; '.join(bad[:5])}
    inputs = os.path.join(m, INPUTS)
    cfg = json.load(open(inputs))
    p1, p2 = os.path.join(root, cfg['phase1_run_dir']), os.path.join(root, cfg['phase2_run_dir'])
    out2, out3 = os.path.join(m, 'plan2-out-001'), os.path.join(m, 'metadata-out-001')
    if any(os.path.exists(x) for x in (p1, p2, out2, out3)):
        return 2, {'result': 'NOT_RUN', 'why': 'a run or output directory already exists: an earlier run happened'}
    py = [sys.executable, '-B', '-I']
    cap, val = os.path.join(m, 'capture_008m.py'), os.path.join(m, 'p008m.py')
    r = run(py + [cap, 'phase1', '--plan', os.path.join(root, cfg['plan']['path']), '--run-dir', p1])
    if r.returncode in (2, 3) and not os.path.exists(p1):
        return r.returncode, {'stage': 'phase1', 'result': 'NOT_RUN', 'exit': r.returncode}   # nothing sent, nothing written

    def steps():
        q = run(py + [val, 'plan2', '--data-root', root, '--inputs', inputs, '--out', out2])
        if q.returncode != 0:
            return 'plan2 failed (exit %d)' % q.returncode, 1
        plan2 = json.load(open(os.path.join(out2, 'phase2-request-plan-008M.json')))
        if plan2['status'] == 'PHASE2_PLAN_READY':
            q = run(py + [cap, 'phase2', '--plan2', os.path.join(out2, 'phase2-request-plan-008M.json'), '--phase1-run-dir', p1,
                          '--run-dir', p2])
            if q.returncode in (2, 3):
                return 'phase2 refused (exit %d)' % q.returncode, q.returncode
        q = run(py + [val, 'metadata', '--data-root', root, '--inputs', inputs, '--out', out3])
        if q.returncode != 0:
            return 'metadata failed (exit %d)' % q.returncode, 1
        return 'metadata', 0
    try:
        stopped, code = steps()
    except Exception as err:                          # a crash still leaves a record of what was captured
        stopped, code = 'runner error: %s' % type(err).__name__, 1
    rec = write_record(root, m, cfg, out3, out2, stopped)
    summary = {'stopped_at': stopped, 'capture_record': os.path.relpath(rec, root), 'capture_record_sha256': sha_file(rec),
               'pin': 'send this capture_record_sha256 in the chat so that it is pinned outside the operator folder'}
    mp = os.path.join(out3, 'metadata-008M.json')
    if os.path.isfile(mp):
        meta = json.load(open(mp))
        summary.update({'metadata_status': meta['status'], 'counts': meta.get('counts'), 'problems': meta.get('problems')})
    if code == 0 and summary.get('metadata_status') != ACCEPTED:
        code = 1                                      # exit 0 only when the metadata stage is accepted
    return code, summary


def main(argv):
    opts = dict(zip(argv[1::2], argv[2::2]))
    if set(opts) != {'--data-root'}:
        sys.stderr.write(__doc__)
        return 2
    code, summary = pipeline(opts['--data-root'])
    print(json.dumps(summary, indent=1, sort_keys=True))
    return code


if __name__ == '__main__':
    sys.exit(main(sys.argv))
