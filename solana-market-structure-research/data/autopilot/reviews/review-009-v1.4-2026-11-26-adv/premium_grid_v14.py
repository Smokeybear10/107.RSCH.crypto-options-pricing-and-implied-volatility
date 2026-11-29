"""The frozen v1.4 sign/unit check (p009.premium_checks, unchanged since v1.2) on series built with the venue's published
mechanism (hourly TWAP of 20 three-minute samples of (F - S)/S/24, EMA 0.75/0.25, one snapshot per event), published with 6
decimals as in the API example ('0.000100'), marks tick-rounded to 0.01. New here: heavier snapshot noise (8-16 bp, e.g. a
spot index sampled seconds apart from the futures mark), stable near-zero premia, and a closed hour a week. For each case the
script also reports whether C8's funding leg could clear the hurdle under ANY of the sign/unit readings the check is meant to
separate (x1, x-1, x1/100, x1/12): when the premium is that small, C8 is false under every reading, yet an 'unverifiable'
check makes it unresolved (INCOMPLETE) instead of false. Generator reused verbatim from the v1.2 reviewer's script.
Synthetic only.  usage: python3 -B -I premium_grid_v14.py OUT.json"""
import json, math, sys, importlib.util
spec = importlib.util.spec_from_file_location('p009_v14', '/home/claude/work/review009v14/copy/p009.py')
pm = importlib.util.module_from_spec(spec); spec.loader.exec_module(pm)
src = open('/home/claude/work/review009v12/demos/premium_venue_v12.py').read()
ns = {'pm': pm, 'math': math, 'json': json}
exec(src[src.index('def mul32'):src.index('def run(')], ns)
build, verdict = ns['build'], ns['verdict']
MULTS = (1, -1, 2, 0.5, 3, 8, 12, 24, 100)


def run(tag, **kw):
    ev, mk = build(**kw)
    ev = {t: math.floor(v * 1e6 + 0.5) / 1e6 for t, v in ev.items()}
    row = {'case': tag}
    for mlt in MULTS:
        row['x%s' % mlt] = verdict(ev, mk, mlt)
    true_ann = pm.mean(list(ev.values())) * 8760.0           # funding per unit notional per year, as published (x1)
    row['true_funding_annualized_on_notional'] = round(true_ann, 5)
    # funding on capital at the 60% target is 0.625 x notional; the largest reading among x1, x-1, x0.01, x1/12
    row['max_funding_on_capital_any_reading'] = round(0.625 * max(abs(true_ann), abs(true_ann) / 100.0, abs(true_ann) / 12.0), 5)
    print(json.dumps({'case': tag, 'ann': row['true_funding_annualized_on_notional'],
                      **{k: v['verdict'] + (' c=%s b=%s t=%s r=%s' % (v['corr'], v['beta'], v['level_t'], v['level_ratio']))
                         for k, v in row.items() if k in ('x1', 'x-1', 'x2', 'x0.5', 'x3', 'x12', 'x100')}}), flush=True)
    return row


weekly_closed = lambda h: (h % 168) == 100
rows, k = [], 700
for mean_bp in (0.0, 0.1, 0.2, 0.3, 0.5, 1.0, 3.0):
    for sd_m, sd_e in ((0.2, 8.0), (0.3, 12.0), (0.5, 16.0), (1.0, 16.0)):
        k += 1
        rows.append(run('mean %.1f bp, hourly sd %.1f bp, rho 0.99, snapshot noise %g bp' % (mean_bp, sd_m, sd_e), seed=k,
                        mean_fn=(lambda m: (lambda h: m * 1e-4))(mean_bp), sd_m=sd_m, rho=0.99, sd_e=sd_e, tick=0.01,
                        closed=weekly_closed))
summ = {'cases': len(rows)}
for mlt in MULTS:
    vs = [r['x%s' % mlt]['verdict'] for r in rows]
    summ['x%s' % mlt] = {v: vs.count(v) for v in ('PASS', 'fail', 'unverifiable')}
unv = [r for r in rows if r['x1']['verdict'] == 'unverifiable']
summ['x1_unverifiable_cases'] = [(r['case'], r['true_funding_annualized_on_notional'], r['max_funding_on_capital_any_reading']) for r in unv]
summ['x1_unverifiable_with_funding_on_capital_below_2pct_under_every_reading'] = sum(1 for r in unv if r['max_funding_on_capital_any_reading'] < 0.02)
print(json.dumps(summ, indent=1))
json.dump({'summary': summ, 'rows': rows}, open(sys.argv[1], 'x'), indent=1)
