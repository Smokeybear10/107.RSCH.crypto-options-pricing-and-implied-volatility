"""Control for demo C: the same true US funding (about 0.9 %/yr) with exact marks gives NOT SUPPORTED (C8 false)."""
import json, os, shutil, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import harness as H
work = sys.argv[1]; os.makedirs(work)
w = lambda t: 0.000001 + 0.000002 * (((t // H.HOUR) % 5) - 2) / 2.0
s, root = H.world('C0_exact_marks_true_units', work, cde_rate=w)
print(json.dumps({k: s[k] for k in ('world', 'us_gate', 'us_slope', 'us_S1_annualized_excess', 'us_S1_funding_component', 'decision')}))
print(json.dumps({k: v for k, v in s['criteria'].items() if v is not True}))
json.dump(s, open(sys.argv[2], 'x'), indent=1, default=str)
shutil.rmtree(work)
