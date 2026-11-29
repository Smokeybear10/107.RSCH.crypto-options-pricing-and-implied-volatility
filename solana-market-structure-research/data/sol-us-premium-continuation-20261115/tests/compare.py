import json, math, sys
js, py = json.load(open(sys.argv[1])), json.load(open(sys.argv[2]))
bad = []
def cmp(name, a, b, tol=1e-6):
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        if (a is None) != (b is None) or (math.isfinite(a) != math.isfinite(b)) or (math.isfinite(a) and abs(a - b) > tol * max(1, abs(a))): bad.append((name, a, b))
    elif a != b: bad.append((name, a, b))
if js.get('decision') == 'DATA GATE' or str(py.get('decision', '')).startswith('DATA GATE'):
    print('gate decisions', js.get('decision'), py.get('decision'), {k: v['pass'] for k, v in js['gates'].items() if isinstance(v, dict)}, py.get('gates')); sys.exit(0)
for k in ('tau_bps', 'a_median_bps', 'a_robust_scale_bps', 'q95_m24_bps', 'q95_b24_bps', 'n_a'): cmp('training.' + k, js['training'][k], py['training'][k])
cmp('benchmark.n_hours', js['benchmark']['n_hours'], py['benchmark']['n_hours'])
for j, (a, b) in enumerate(zip(js['benchmark']['beta'], py['benchmark']['beta'])): cmp('beta%d' % j, a, b, 1e-7)
cmp('trade_i', [t['i'] for t in js['trades']], py['trade_i'])
for k, v in py['stats'].items():
    jk = {'delay_mean_netS1_bps': ('delay', 'mean_netS1_bps'), 'delay_n': ('delay', 'n_trades'), 'B1_mean_rc_bps': ('B1_momentum', 'mean_rc_bps'), 'B1_n': ('B1_momentum', 'n_trades'),
          'B2_mean_rc_bps': ('B2_btc', 'mean_rc_bps'), 'B2_n': ('B2_btc', 'n_trades')}.get(k)
    a = js['stats'][jk[0]][jk[1]] if jk else js['stats'].get(k)
    if isinstance(v, list): [cmp('stats.%s[%d]' % (k, n), x, y) for n, (x, y) in enumerate(zip(a, v))]
    else: cmp('stats.' + k, a, v)
cmp('criteria', js['criteria'], py['criteria']); cmp('decision', js['decision'], py['decision'])
for acct in ('usd_1000', 'usd_10000'):
    for m in ('S0', 'S1', 'S2_kraken', 'S3'):
        for k in ('final', 'max_drawdown', 'notional', 'mean_cost_per_side_bps'): cmp('cash.%s.%s.%s' % (acct, m, k), js['cash'][acct][m][k], py['cash'][acct][m][k])
print('mismatches:', len(bad)); [print(' ', x) for x in bad[:20]]
print('decision', js['decision'], 'n_trades', js['stats']['n_trades'], 'mean_e', round(js['stats']['mean_e_bps'], 2), 'ci_e', [round(x, 2) for x in js['stats']['ci_e_bps']], 'tau', round(js['training']['tau_bps'], 3))
