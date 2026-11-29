"""How far is the engine's float OLS forecast from the shipped exact (fractions) replay? The md says 'about 1e-14'.
usage: python3 -B -I adv_forecast_precision.py O_DIR OUT.json OUT_DIR [OUT_DIR ...]"""
import importlib.util, json, os, sys, statistics
odir, outp, dirs = sys.argv[1], sys.argv[2], sys.argv[3:]
spec = importlib.util.spec_from_file_location('to12p', os.path.join(odir, 'test_p008o.py')); to = importlib.util.module_from_spec(spec); spec.loader.exec_module(to)
rels = []
for d in dirs:
    dec = to.read_csv(os.path.join(d, 'decisions.csv'))
    yh = to.replay_forecast(dec)
    for r in dec:
        if r['phase'] == 'eval' and yh[r['day']][0] == 'defined':
            y = yh[r['day']][1]
            rels.append(abs(float(r['yhat']) - y) / max(abs(y), 1e-3))
rels.sort()
out = {'days': len(rels), 'max_rel': rels[-1], 'median_rel': statistics.median(rels), 'p90_rel': rels[int(0.9 * len(rels))],
       'share_above_1e-13': sum(x > 1e-13 for x in rels) / len(rels)}
json.dump(out, open(outp, 'w'), indent=1); print(out)
