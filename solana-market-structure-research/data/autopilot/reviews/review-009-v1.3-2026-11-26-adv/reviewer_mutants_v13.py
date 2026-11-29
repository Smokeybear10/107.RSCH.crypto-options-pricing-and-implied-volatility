"""Reviewer mutants for 009 v1.3, scored by the frozen mutate_p009.score() (unit tests, then every fixture group until a check
fails). Each mutant removes or weakens one rule that v1.3 added. usage: python3 -B -I reviewer_mutants_v13.py WORK OUT.json"""
import concurrent.futures, importlib.util, json, os, sys
COPY = '/home/claude/work/review009v13/copy'
spec = importlib.util.spec_from_file_location('mutate_frozen', os.path.join(COPY, 'mutate_p009.py'))
M = importlib.util.module_from_spec(spec); spec.loader.exec_module(M)
MUTANTS = [
    # the missing-hour fill re-runs only the divisible S1 replay; the $10k integer replay (C9) is left with missing hours unpaid
    ('fill_skips_integer_replay_C9',
     "                    si = simulate(TU, RU, ff, COSTS['S1'], contract=CONTRACT_SOL, capital=10000.0)",
     "                    si = simulate(TU, RU, fund_c, COSTS['S1'], contract=CONTRACT_SOL, capital=10000.0)"),
    # the fill bound A from the upper tail only (a negative tail is ignored)
    ('fill_bound_upper_tail_only',
     "                A = max(abs(quantile(obs, US_FILL_QUANTILE)), abs(quantile(obs, 1.0 - US_FILL_QUANTILE)))",
     "                A = abs(quantile(obs, 1.0 - US_FILL_QUANTILE))"),
    # session dates must be arrays only from the window start (the 2-day pre-window buffer dropped)
    ('failed_dates_buffer_zero', "US_DATES_BEFORE_WINDOW = 2 ", "US_DATES_BEFORE_WINDOW = 0 "),
    # the fill bound at the 25th/75th percentile instead of the 1st/99th
    ('fill_quantile_25pct', "US_FILL_QUANTILE = 0.01 ", "US_FILL_QUANTILE = 0.25 "),
]


def job(m):
    name, old, new = m
    work = sys.argv[1]
    return M.score((COPY, work, 'p009', name, old, new, 'p009.py'))


if __name__ == '__main__':
    os.makedirs(sys.argv[1])
    out = []
    with concurrent.futures.ProcessPoolExecutor(2) as ex:
        for e in ex.map(job, MUTANTS):
            print(json.dumps(e), flush=True)
            out.append(e)
    json.dump(out, open(sys.argv[2], 'x'), indent=1)
