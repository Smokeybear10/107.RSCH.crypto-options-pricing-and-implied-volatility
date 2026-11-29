"""Reviewer mutants scored with the frozen mutation harness (mutate_p009.score: p009 mutants run the unit tests and then
every fixture group until a check fails; capture mutants run the capture, HTTP and signal tests).
usage: python3 -B -I reviewer_mutants.py WORK OUT.json"""
import concurrent.futures, importlib.util, json, multiprocessing, os, sys
COPY = '/home/claude/work/review009v11/copy'
spec = importlib.util.spec_from_file_location('mutate_frozen', os.path.join(COPY, 'mutate_p009.py'))
MU = importlib.util.module_from_spec(spec); spec.loader.exec_module(MU)
P = [
    ('premium_band_accepts_x12', "SLOPE_BAND, ANNUAL_RATE_MAX = 1000, 5, 1e-6, (0.25, 4.0), 1.0", "SLOPE_BAND, ANNUAL_RATE_MAX = 1000, 5, 1e-6, (0.25, 13.0), 1.0"),
    ('premium_spread_unchecked', "        if spread < PREM_SPREAD_MIN:", "        if False:"),
    ('premium_annual_cap_removed', "    if abs(out['mean_rate_annualized']) > ANNUAL_RATE_MAX:", "    if False:"),
    ('cde_symbol_unchecked', "if e.get('symbol') != symbol or abs(t - hb) > 60", "if abs(t - hb) > 60"),
    ('cde_rate_cap_removed', "r is None or abs(r) > FUNDING_ABS_MAX:", "r is None:"),
    ('kobe_dup_ignored', "            if t in obs and obs[t] != v:", "            if False:"),
    ('kobe_unreadable_date_ignored', "                problems.append('%s: entry %d has no readable date' % (rid, j))", "                pass"),
    ('binance_dup_ignored', "            if hb in ev and ev[hb] != rate:", "            if False:"),
    ('binance_rate_cap_removed', "iv <= 0 or abs(rate) > FUNDING_ABS_MAX:", "iv <= 0:"),
    ('us_min_months_8', "US_MIN_MONTHS = 9", "US_MIN_MONTHS = 8"),
    ('fund_gap_edges_ignored', "    pts = [t_start] + ts + [t_end]", "    pts = ts if len(ts) > 1 else [t_start, t_end]"),
    ('phase2_dir_absent_ignored', "                us_problems.append('phase-2 run directory absent')", "                pass"),
]
C = [
    ('retry_after_cap_ignored', "    return min(max(v, lim['retry_wait_s']), lim['retry_after_max_s'])", "    return max(v, lim['retry_wait_s'])"),
    ('retry_after_floor_ignored', "    return min(max(v, lim['retry_wait_s']), lim['retry_after_max_s'])", "    return min(v, lim['retry_after_max_s'])"),
]


def run(job):
    return MU.score(job)


if __name__ == '__main__':
  work, outp = sys.argv[1], sys.argv[2]
  os.makedirs(work)
  jobs = [(COPY, work, 'p009', n, o, w, 'p009.py') for n, o, w in P] + [(COPY, work, 'capture', n, o, w, 'capture_009.py') for n, o, w in C]
  with concurrent.futures.ProcessPoolExecutor(max_workers=2, mp_context=multiprocessing.get_context('fork')) as ex:
    res = list(ex.map(run, jobs))
  for r in res:
    print(json.dumps({k: r.get(k) for k in ('kind', 'mutant', 'caught', 'how', 'where', 'failed')}))
  json.dump({'mutants': len(res), 'survivors': [r['mutant'] for r in res if not r['caught']], 'results': res}, open(outp, 'x'), indent=1)
