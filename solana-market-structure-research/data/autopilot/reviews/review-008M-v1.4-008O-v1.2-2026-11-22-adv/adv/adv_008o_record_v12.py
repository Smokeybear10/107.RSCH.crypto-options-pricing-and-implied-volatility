#!/usr/bin/env python3
"""What the 008-O v1.2 capture-record (adapted from the v1.3 review: v1.4 inputs name, write_record stopped_at) and self-digest checks do and do not protect against (shipped Fx builders; null world 801).
  R0 control: forged Phase-2 runs with regenerated outputs (the shipped gate case) -> MEASUREMENT GATE
  R1 the same forgery, and the record is deleted and rewritten with run_008m_v14.write_record -> accepted?
  R2 a genuine capture whose record is replaced by a minimal one that lists only the two metadata outputs -> accepted?
  R3 a genuine capture plus an unlisted extra file in the Phase-2 run directory -> accepted?
The forged run makes the first reading-robust primary reading-dependent, so the traded set changes.
usage: python3 -B -I adv_008o_record.py O_DIR M_DIR P8_DIR WORK_DIR OUT.json
"""
import hashlib
import importlib.util
import json
import os
import sys

odir, mdir, p8dir, work, outp = sys.argv[1:6]
os.makedirs(work)
spec = importlib.util.spec_from_file_location('to11', os.path.join(odir, 'test_p008o.py'))
to = importlib.util.module_from_spec(spec)
spec.loader.exec_module(to)
fx = to.Fx(odir, mdir, p8dir, work)
VD = to.VDIR
out = {}


def sha(p):
    return hashlib.sha256(open(p, 'rb').read()).hexdigest()


for case in ('R0_forged_record_kept', 'R1_forged_record_rewritten', 'R2_minimal_record', 'R3_unlisted_extra_file'):
    w = fx.world(case, [dict(s) for s in fx.clustered('base', 801)['specs']])
    for s in w['specs']:
        s.pop('adsh', None)
    w = fx.world(case, w['specs'])
    sim = fx.t8.simulate(801, fx.filings(w))
    mods = {'runs_forged': True} if case.startswith(('R0', 'R1')) else {}
    root, cpath, stored, table = fx.case(case, w, sim, mods)
    vd = os.path.join(root, VD)
    rec_p = os.path.join(vd, 'capture-record-008M.json')
    cfg_m = json.load(open(os.path.join(vd, 'protocol-008M-v1.4-inputs.json')))
    if case.startswith('R1'):
        os.remove(rec_p)                                   # whoever forged the runs also rewrites the record
        fx.runner.write_record(root, vd, cfg_m, os.path.join(vd, 'metadata-out-001'), os.path.join(vd, 'plan2-out-001'), 'metadata')
    if case.startswith('R2'):
        rec = json.load(open(rec_p))
        keep = {k: v for k, v in rec['files_sha256'].items() if k.endswith(('metadata-008M.json', 'accessions-008M.csv'))}
        rec['files_sha256'] = keep
        os.remove(rec_p)
        open(rec_p, 'w').write(json.dumps(rec, indent=2, sort_keys=True) + '\n')
    if case.startswith('R3'):
        open(os.path.join(root, cfg_m['phase2_run_dir'], 'raw', '99.body'), 'wb').write(b'{"unlisted": true}')
    res = fx.run(root, cpath, os.path.join(work, case, 'out'))
    b0 = res['gates'].get('B', {}).get('B0_metadata_reproduced_and_accepted', {})
    ec = res['gates'].get('B', {}).get('event_counts') or {}
    out[case] = {'decision': res['decision'], 'B0_pass': b0.get('pass'), 'B0_problems': b0.get('problems'),
                 'primary_candidates': ec.get('primary_candidates'), 'record_files_listed': (ec.get('capture_record') or {}).get('files'),
                 'stored_metadata_status': stored['status']}
open(outp, 'w').write(json.dumps(out, indent=1, sort_keys=True) + '\n')
print(json.dumps(out, indent=1, sort_keys=True))
