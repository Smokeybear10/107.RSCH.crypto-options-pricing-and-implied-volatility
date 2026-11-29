"""Reviewer mutants for 009 v1.4, scored by the frozen mutate_p009.score() (unit tests, then every fixture group until a check
fails), run against the byte-identical copy of the frozen folder. usage: python3 -B -I reviewer_mutants_v14.py WORK OUT.json"""
import concurrent.futures, importlib.util, json, os, sys
COPY = '/home/claude/work/review009v14/copy'
spec = importlib.util.spec_from_file_location('mutate_frozen_v14', os.path.join(COPY, 'mutate_p009.py'))
M = importlib.util.module_from_spec(spec); spec.loader.exec_module(M)
MUTANTS = [
    # the v1.2 noise-corrected slope replaced by the plain OLS slope (attenuated by snapshot noise)
    ('beta_plain_ols', "                beta = syy / sxy", "                beta = sxy / sxx"),
    # the level check made informative at |t| >= 2 instead of 5
    ('level_t_min_2', "PREM_LEVEL_T_MIN, PREM_RATIO_BAND = 5.0, (0.5, 2.0)", "PREM_LEVEL_T_MIN, PREM_RATIO_BAND = 2.0, (0.5, 2.0)"),
    # the fill-bound percentile index truncated instead of rounded
    ('quantile_index_truncated', "    return sorted_vals[int(math.floor(q * (len(sorted_vals) - 1) + 0.5))]",
     "    return sorted_vals[int(math.floor(q * (len(sorted_vals) - 1)))]"),
    # the funding_interval_minutes = 60 rule removed
    ('interval_rule_removed', "        if num(sel.get('funding_interval_minutes')) != 60.0:", "        if False:"),
]


def job(m):
    name, old, new = m
    return M.score((COPY, sys.argv[1], 'p009', name, old, new, 'p009.py'))


if __name__ == '__main__':
    os.makedirs(sys.argv[1])
    out = []
    with concurrent.futures.ProcessPoolExecutor(2) as ex:
        for e in ex.map(job, MUTANTS):
            print(json.dumps(e), flush=True)
            out.append(e)
    json.dump(out, open(sys.argv[2], 'x'), indent=1)
