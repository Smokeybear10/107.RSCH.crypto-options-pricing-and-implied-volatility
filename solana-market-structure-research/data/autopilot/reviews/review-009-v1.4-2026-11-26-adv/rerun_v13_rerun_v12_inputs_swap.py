"""Custody hole: p009.py analyze never checks that the --inputs manifest is the frozen protocol-009-v1.2-inputs.json.
The frozen list pins that file by name, but stage_a() reads its pins from whatever path --inputs names and only checks the
files *listed* in the list. A second manifest placed next to the frozen one (or in a byte-identical copy of the frozen
folder) can re-pin the on-disk SOL candles or Binance funding to doctored files, and gate A still passes with the real
record pin and list pin. Synthetic data only.  usage: python3 -B -I inputs_swap.py WORK OUT.json"""
import contextlib, io, json, os, shutil, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import harness as H
T = H.T
work, outp = sys.argv[1], sys.argv[2]
os.makedirs(work)
out = {}
w = T.base_world('liq', spikes=((T.kt(2024, 3, 15, 13), 1.7),))       # the frozen 'liquidation' world: NOT SUPPORTED (C5 false)
root, pdir = T.build_root(w, work, H.COPY)
code, exc = H.capture(w, root, pdir)
pm = T.load(os.path.join(pdir, 'p009.py'), 'p009_swap')
rec_pin = T.record_sha(root)
list_pin = T.sha_f(os.path.join(pdir, T.LIST_NAME))


def run(tag, inputs):
    o = os.path.join(root, 'out-' + tag)
    with contextlib.redirect_stdout(io.StringIO()):
        res = pm.analyze(root, inputs, o, rec_pin, list_pin)
    out[tag] = {'inputs': os.path.relpath(inputs, root), 'inputs_config_sha256': res['inputs_config_sha256'],
                'gate_A': res['gates']['A']['pass'], 'gate_A_problems': res['gates']['A']['problems'][:3],
                'primary_S1_liquidations': res.get('primary', {}).get('S1', {}).get('liquidations'),
                'decision': res['decision']}
    print(tag, json.dumps(out[tag]))


run('1_frozen_manifest', os.path.join(pdir, T.INPUTS_NAME))
# a doctored SOL file: the 1.7x wick of 2024-03-15 13:00 is flattened; saved under a new name
src = os.path.join(root, T.SOL_REL)
lines = open(src).read().split('\n')
h0 = str(T.kt(2024, 3, 15, 13))
for i, ln in enumerate(lines):
    if ln.startswith(h0 + ','):
        f = ln.split(',')
        f[2] = repr(max(float(f[1]), float(f[4])))
        lines[i] = ','.join(f)
alt_sol = T.SOL_REL.replace('.csv', '.v2.csv')
open(os.path.join(root, alt_sol), 'w').write('\n'.join(lines))
cfg = json.load(open(os.path.join(pdir, T.INPUTS_NAME)))
cfg['sol'] = dict(cfg['sol'], path=alt_sol, sha256=T.sha_f(os.path.join(root, alt_sol)))
# (control) editing the frozen manifest in place is caught by the list
bak = open(os.path.join(pdir, T.INPUTS_NAME)).read()
open(os.path.join(pdir, T.INPUTS_NAME), 'w').write(json.dumps(cfg, indent=1, sort_keys=True) + '\n')
run('2_frozen_manifest_edited_in_place', os.path.join(pdir, T.INPUTS_NAME))
open(os.path.join(pdir, T.INPUTS_NAME), 'w').write(bak)
# the hole: a second manifest next to the frozen one
alt = os.path.join(pdir, 'protocol-009-v1.4-inputs-alt.json')
open(alt, 'w').write(json.dumps(cfg, indent=1, sort_keys=True) + '\n')
run('3_second_manifest_in_frozen_folder', alt)
os.remove(alt)
# the same from a byte-identical copy of the frozen folder elsewhere (the list check only looks at listed files)
cp = os.path.join(root, 'elsewhere', T.PROTO_NAME)
shutil.copytree(pdir, cp)
alt2 = os.path.join(cp, 'my-inputs.json')
open(alt2, 'w').write(json.dumps(cfg, indent=1, sort_keys=True) + '\n')
run('4_second_manifest_in_a_copy', alt2)
out['frozen_folder_listing_after'] = sorted(os.listdir(pdir))
json.dump(out, open(outp, 'x'), indent=1, sort_keys=True)
shutil.rmtree(work, ignore_errors=True)
