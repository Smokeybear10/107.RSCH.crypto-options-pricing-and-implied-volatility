"""Reviewer mutants for 009 v1.2, scored by the frozen mutate_p009.score() (unit tests, then every fixture group until a check
fails; capture mutants run the capture, loopback HTTP and signal tests). Each changes one documented rule.
usage: python3 -B -I reviewer_mutants_v12.py WORK OUT.json [jobs] [2]   (2 = the second batch)"""
import concurrent.futures, importlib.util, json, multiprocessing, os, sys
COPY = '/home/claude/work/review009v12/copy'
_MU = []


def run_one(job):
    if not _MU:
        spec = importlib.util.spec_from_file_location('mutate_frozen', os.path.join(COPY, 'mutate_p009.py'))
        m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
        _MU.append(m)
    return _MU[0].score(job)


MUTANTS_2 = [
    ('p009', 'fred_blank_not_missing', 'p009.py', "        if f[1] in ('.', ''):\n            continue", "        if f[1] == '.':\n            continue"),
]
MUTANTS = [
    ('p009', 'us_trailing_gap_ignored', 'p009.py',                 # a missing tail of the US window with Phase 2 COMPLETED
     "        for t in hours:\n            run_ = 0 if t in fund_c else run_ + 1\n            gap_max = max(gap_max, run_)\n",
     "        for t in hours:\n            if t in fund_c:\n                gap_max = max(gap_max, run_)\n            run_ = 0 if t in fund_c else run_ + 1\n"),
    ('p009', 'us_leading_gap_ignored', 'p009.py',                  # a missing head of the US window
     "        for t in hours:\n            run_ = 0 if t in fund_c else run_ + 1\n",
     "        for t in hours[next((i for i, x in enumerate(hours) if x in fund_c), 0):]:\n            run_ = 0 if t in fund_c else run_ + 1\n"),
    ('p009', 'premium_level_t_50', 'p009.py', "PREM_LEVEL_T_MIN, PREM_RATIO_BAND = 5.0,", "PREM_LEVEL_T_MIN, PREM_RATIO_BAND = 50.0,"),
    ('p009', 'cde_object_body_not_bad', 'p009.py', "        if not isinstance(arr, list):\n            bad += 1\n            continue",
     "        if not isinstance(arr, list):\n            continue"),
    ('p009', 'fred_DATE_header_rejected', 'p009.py', "    return cells in (['DATE', FRED_SERIES], ['observation_date', FRED_SERIES])",
     "    return cells == ['observation_date', FRED_SERIES]"),
    ('capture', 'preflight_proxy_port_443', 'capture_009.py', "(u.hostname, u.port or 80)", "(u.hostname, u.port or 443)"),
]
if __name__ == '__main__':
    work, outp = sys.argv[1], sys.argv[2]
    jobs_n = int(sys.argv[3]) if len(sys.argv) > 3 else 2
    os.makedirs(work)
    batch = MUTANTS_2 if len(sys.argv) > 4 and sys.argv[4] == '2' else MUTANTS
    jobs = [(COPY, work, kind, name, old, new, fname) for kind, name, fname, old, new in batch]
    with concurrent.futures.ProcessPoolExecutor(jobs_n, mp_context=multiprocessing.get_context('spawn')) as ex:
        res = list(ex.map(run_one, jobs))
    for r in res:
        print(json.dumps({k: r.get(k) for k in ('kind', 'mutant', 'caught', 'how', 'where', 'failed')}))
    json.dump({'mutants': len(res), 'survivors': [r['kind'] + ':' + r['mutant'] for r in res if not r['caught']], 'results': res},
              open(outp, 'x'), indent=1, sort_keys=True)
