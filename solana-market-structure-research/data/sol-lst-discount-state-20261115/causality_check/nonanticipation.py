# Future-perturbation invariance test: outputs at prediction times before X must not change when data received after X change.
import copy, gzip, importlib.util, json, os, random, shutil, sys
S = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
def mod(name, fn):
    sp = importlib.util.spec_from_file_location(name, os.path.join(S, fn)); m = importlib.util.module_from_spec(sp); sp.loader.exec_module(m); return m
B = mod('a005b', 'analysis_005b.py'); A = B.A
study, inst = sys.argv[1], sys.argv[2]
recs, cfg, sizes = A.load(study, inst)
X = cfg['start_ms'] + 12 * 3600000
rnd = random.Random(5)
pert = copy.deepcopy(recs); changed = 0
for r in pert:
    if r['recv_ms'] <= X: continue
    if r['stream'] == 'jup':
        j = json.loads(r['text']); j['outAmount'] = str(int(int(j['outAmount']) * (1 + rnd.uniform(-0.002, 0.002)))); r['text'] = json.dumps(j); changed += 1
    elif r['stream'] == 'gt':
        j = json.loads(r['text'])
        for x in j['data']: x['attributes']['from_token_amount'] = str(float(x['attributes']['from_token_amount']) * rnd.uniform(0.1, 10))
        r['text'] = json.dumps(j); changed += 1
    elif r['label'] == 'state_gma':
        j = json.loads(r['text'])
        for v in j['result']['value'][6:9]: v['lamports'] = int(v['lamports'] * rnd.uniform(0, 3))
        r['text'] = json.dumps(j); changed += 1
d = os.path.join(study, 'raw', inst + '-pert'); shutil.rmtree(d, ignore_errors=True); os.makedirs(d)
with gzip.open(os.path.join(d, 'seg-0000.ndjson.gz'), 'wt') as f:
    for r in pert: f.write(json.dumps(r) + '\n')
def run(name):
    rc, c, sz = A.load(study, name); st = B.states_asof(rc, c)
    obs, cyc, polls = B.build(rc, c, sz, st, 0)
    U = [u['sym'] for u in c['universe']]
    ev = B.evaluate(obs, U, ['mstar', 'dmstar', 'f60', 'd_lag'], ['mstar', 'dmstar', 'f60', 'd_lag', 'rc', 'rs'], 'disc', 1, 20261120)
    return obs, ev
o1, e1 = run(inst); o2, e2 = run(inst + '-pert')
feat = ['tau', 'R', 'tvl', 'res', 'supply', 'rc', 'F60', 'f60', 'D_lag', 'd_lag', 'SP', 'rs', 'dmstar']
before = [k for k, o in o1.items() if 'tau' in o and o['tau'] <= X]
diff_feat = sum(1 for k in before if any(o1[k].get(f) != o2[k].get(f) for f in feat) or o1[k][1]['mstar'] != o2[k][1]['mstar'])
p1 = {(r['cyc'], r['lst']): r['pa'] for r in e1['_res']}; p2 = {(r['cyc'], r['lst']): r['pa'] for r in e2['_res']}
tau = {k: o1[k]['tau'] for k in o1 if 'tau' in o1[k]}
pre = [k for k in p1 if tau[k] <= X]
diff_pred = sum(1 for k in pre if p1[k] != p2.get(k))
post = [k for k in p1 if tau[k] > X]
print(json.dumps({'records_perturbed_after_X': changed, 'observations_before_X': len(before), 'feature_differences_before_X': diff_feat,
                  'predictions_before_X': len(pre), 'prediction_differences_before_X': diff_pred,
                  'prediction_differences_after_X': sum(1 for k in post if p1[k] != p2.get(k)), 'predictions_after_X': len(post)}))
