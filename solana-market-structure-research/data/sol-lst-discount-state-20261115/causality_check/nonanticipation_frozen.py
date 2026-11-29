import importlib.util, os, sys
S = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sp = importlib.util.spec_from_file_location('a005', os.path.join(S, 'analysis_005.py')); A = importlib.util.module_from_spec(sp); sp.loader.exec_module(A)
study, inst = sys.argv[1], sys.argv[2]
def rows(name):
    recs, cfg, sizes = A.load(study, name); st, _ = A.states(recs, cfg); pairs, _, _ = A.quotes(recs, cfg, sizes, st); tr, cov, _ = A.dex(recs, cfg)
    r, c = A.build(recs, cfg, sizes, st, pairs, tr, cov, True); return r, cfg
r1, cfg = rows(inst); r2, _ = rows(inst + '-pert')
X = cfg['start_ms'] + 12 * 3600000
# compare rows whose nominal time is at least one hour before X (all their own quotes and the +/-90 s state predate X)
keys = [k for k, v in r1.items() if v['t'] <= X - 3600000]
diff = sum(1 for k in keys if any(r1[k].get(f) != r2[k].get(f) for f in ('D60', 'd60', 'SP', 'rs')))
print({'rows_at_least_1h_before_X': len(keys), 'rows_with_changed_DEX_features': diff})
