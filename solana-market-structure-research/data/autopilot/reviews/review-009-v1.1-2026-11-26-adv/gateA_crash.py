"""Malformed custody files that crash p009.py analyze instead of gating (all also break the record pin, so fail closed).
usage: python3 -B -I gateA_crash.py SRC_ROOT WORK OUT.json"""
import importlib.util, io, contextlib, json, os, shutil, sys, traceback
src, work, outp = sys.argv[1], sys.argv[2], sys.argv[3]
os.makedirs(work)
STUDY, PROTO, CAP = 'sol-staked-carry-20261126', 'protocol-009-v1.1', 'capture-009-v1.1'
def sha(p):
    import hashlib; return hashlib.sha256(open(p, 'rb').read()).hexdigest()
def case(name, edit):
    root = os.path.join(work, name)
    shutil.copytree(src, root, ignore=shutil.ignore_patterns('out-*'))
    pdir = os.path.join(root, STUDY, PROTO)
    rec = os.path.join(root, STUDY, CAP, 'capture-record-009.json')
    pins = (sha(rec), sha(os.path.join(pdir, 'protocol-009-v1.1.sha256')))
    edit(root, pdir)
    spec = importlib.util.spec_from_file_location('p009_' + name, os.path.join(pdir, 'p009.py'))
    pm = importlib.util.module_from_spec(spec); spec.loader.exec_module(pm)
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            r = pm.analyze(root, os.path.join(pdir, 'protocol-009-v1.1-inputs.json'), os.path.join(root, 'out'), *pins)
        out = {'case': name, 'decision': r['decision'], 'gate_A_problems': r['gates']['A']['problems'][:4]}
    except Exception as e:
        out = {'case': name, 'crash': '%s: %s' % (type(e).__name__, str(e)[:120]), 'at': traceback.format_exc().splitlines()[-3].strip()}
    shutil.rmtree(root)
    print(json.dumps(out)); return out
def list_line(root, pdir):
    open(os.path.join(pdir, 'protocol-009-v1.1.sha256'), 'a').write('stray-line-without-a-hash\n')
def tools_list(root, pdir):
    p = os.path.join(root, STUDY, CAP, 'capture-record-009.json'); R = json.load(open(p)); R['tools_sha256'] = ['x']
    open(p, 'w').write(json.dumps(R))
def plan2_stub(root, pdir):
    open(os.path.join(root, STUDY, CAP, 'plan2-001', 'phase2-request-plan-009.json'), 'w').write('{"status": "PHASE2_PLAN_READY"}')
res = [case('list_malformed_line', list_line), case('record_tools_not_object', tools_list), case('plan2_ready_without_requests', plan2_stub)]
json.dump(res, open(outp, 'x'), indent=1)
shutil.rmtree(work)
