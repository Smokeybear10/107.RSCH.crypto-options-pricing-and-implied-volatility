"""v1.1 N1 re-check: malformed custody files must be gate-A problems, never a crash. One capture of the frozen 'pass' world,
then each malformed variant of the record / STOPPED / receipts is analyzed (with the original record pin, so every variant
must gate). Synthetic only.  usage: python3 -B -I gateA_crash_v12.py WORK OUT.json"""
import contextlib, io, json, os, shutil, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import harness as H
T = H.T
work, outp = sys.argv[1], sys.argv[2]
os.makedirs(work)
w = T.base_world('crash')
root, pdir = T.build_root(w, work, H.COPY)
H.capture(w, root, pdir)
cd = os.path.join(root, T.STUDY, T.CAPTURE_NAME)
pm = T.load(os.path.join(pdir, 'p009.py'), 'p009_crash')
pin, lpin = T.record_sha(root), T.sha_f(os.path.join(pdir, T.LIST_NAME))
rp = os.path.join(cd, 'capture-record-009.json')
orig_rec = open(rp).read()
st2 = os.path.join(cd, 'phase2-run-001', 'STOPPED.json')
orig_st2 = open(st2).read()
out = {}


def attempt(tag):
    o = os.path.join(work, 'out-' + tag)
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            res = pm.analyze(root, os.path.join(pdir, T.INPUTS_NAME), o, pin, lpin)
        out[tag] = {'result': res['decision'], 'gate_A_problems': res['gates']['A']['problems'][:3]}
    except Exception as e:
        out[tag] = {'result': 'CRASH %s: %s' % (type(e).__name__, str(e)[:120])}
    print(tag, json.dumps(out[tag]))


for tag, val in (('record files_sha256 = 5', 5), ('record files_sha256 = true', True), ('record files_sha256 = "x"', 'x'), ('record files_sha256 = []', [])):
    R = json.loads(orig_rec)
    R['files_sha256'] = val
    open(rp, 'w').write(json.dumps(R))
    attempt(tag)
open(rp, 'w').write(orig_rec)
for tag, val in (('phase-2 STOPPED.json is a list', []), ('phase-2 STOPPED.json reads is a string', None)):
    d = json.loads(orig_st2)
    if val is None:
        d['reads'] = 'all'
        open(st2, 'w').write(json.dumps(d))
    else:
        open(st2, 'w').write(json.dumps(val))
    attempt(tag)
open(st2, 'w').write(orig_st2)
json.dump(out, open(outp, 'x'), indent=1, sort_keys=True)
shutil.rmtree(work, ignore_errors=True)
