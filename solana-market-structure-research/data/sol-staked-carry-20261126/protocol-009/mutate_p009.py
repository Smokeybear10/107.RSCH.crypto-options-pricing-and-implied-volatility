#!/usr/bin/env python3
"""Mutation sensitivity for protocol 009: each mutant changes one rule of p009.py or capture_009.py; the frozen fixtures
(test_p009.py) must fail at least one check (or the harness must error) for every mutant.

usage: python -B -I mutate_p009.py --protocol-dir PDIR --work NEW_WORK_DIR --out RESULTS.json
p009 mutants run the fixture worlds in groups and stop at the first failed check; capture mutants run the capture-tool and
loopback HTTP tests. Standard library only.
"""
import contextlib
import importlib.util
import io
import json
import os
import shutil
import sys
import traceback

sys.dont_write_bytecode = True

P_MUTANTS = [
    ('funding_sign', "            M += f\n            comp['funding'] += f", "            M -= f\n            comp['funding'] += f"),
    ('staking_ignored_in_marks', "            E = J * Rk * P + M\n            marks[t] = E", "            E = J * R0 * P + M\n            marks[t] = E"),
    ('rebalance_cost_omitted', "                    M = E - L2 - cc", "                    M = E - L2"),
    ('liquidation_disabled', "            elif M - Q * (Hx - Pp) < mm * Q * Hx:", "            elif False:"),
    ('high_ignored', "            Hx = max(Hh, Pp)", "            Hx = max(P, Pp)"),
    ('maintenance_5pct', "            elif M - Q * (Hx - Pp) < mm * Q * Hx:", "            elif M - Q * (Hx - Pp) < 0.05 * Q * Hx:"),
    ('cash_ignored', "            cm *= 1.0 + cash[d]", "            cm *= 1.0"),
    ('bootstrap_block_1', "BOOT_REPS, BOOT_SEED, BOOT_BLOCK = 10000, 9009, 3", "BOOT_REPS, BOOT_SEED, BOOT_BLOCK = 10000, 9009, 1"),
    ('hurdle_zero', "HURDLE_ANNUAL = 0.02", "HURDLE_ANNUAL = 0.0"),
    ('drawdown_inverted', "S['max_drawdown_daily'] >= MAXDD_MIN", "S['max_drawdown_daily'] <= MAXDD_MIN"),
    ('us_coverage_080', "US_COVERAGE_MIN = 0.95", "US_COVERAGE_MIN = 0.80"),
    ('funding_at_t_end', "        if t < t_end and t in fund and Q > 0:", "        if t in fund and Q > 0:"),
    ('plan2_last_date_dropped', "    while t is not None and t <= day_key(d1):", "    while t is not None and t < day_key(d1):"),
    ('contract_size_unchecked', "        if num(ins.get('contract_size')) != CONTRACT_SOL:\n            continue\n", ""),
    ('ratio_staleness_unchecked', "    if worst > RATIO_STALE_MAX:", "    if False:"),
    ('binance_gap_unchecked', "    if gap_b > FUND_GAP_MAX:", "    if False:"),
    ('drift_never', "            return abs(Q - J * Rx) / (J * Rx) > dmax", "            return False"),
    ('halves_split', "    h = n // 2", "    h = n // 3"),
    ('top3_wrong_end', "    rest = sorted(x)[:-TOP_DROP] if n > TOP_DROP else []", "    rest = sorted(x)[TOP_DROP:] if n > TOP_DROP else []"),
    ('c8_forced_true', "    C['C8_us_venue_positive'] = (us['stats']['S1']['mean_x'] > 0) if us['gate']['pass'] else None",
     "    C['C8_us_venue_positive'] = True if us['gate']['pass'] else None"),
    ('margin_target_wrong', "        L = E / (1.0 + mt)", "        L = E / (1.0 + ml)"),
    ('cash_staleness_unchecked', "    if worst > CASH_STALE_MAX:", "    if False:"),
    ('sol_missing_unchecked', "    if missing > SOL_MISSING_MAX * n_hours:", "    if False:"),
    ('tool_hash_unchecked', "    if rec.get('protocol') != PROTOCOL or tools.get(CAPTURE_TOOL) != CAPTURE_SHA256 or tools.get('p009.py') != own:",
     "    if False:"),
    ('plan2_reproduction_unchecked', "        if canonical(again) != canonical(pl2):", "        if False:"),
    ('receipt_body_unchecked', "        if not os.path.isfile(p) or sha_file(p) != r.get('sha256'):", "        if False:"),
    ('fred_fallback_rate', "CASH_FALLBACK_PERCENT = 5.30", "CASH_FALLBACK_PERCENT = 4.00"),
    ('fred_html_not_fallback', "    if fred_body is None or not fred_is_csv(fred_body):", "    if fred_body is None:"),
    ('fred_rows_unchecked', "        if v is None or not 0.0 <= v <= 20.0:\n            problems.append('fred line %d: value' % i)\n            continue",
     "        if v is None or not 0.0 <= v <= 20.0:\n            continue"),
    ('frozen_list_unchecked', "    list_sha = check_list(pdir, problems)", "    list_sha = sha_file(os.path.join(pdir, LIST_NAME))"),
]
C_MUTANTS = [
    ('retry_twice', "                if retryable and len(attempts) == 1 and retries < lim['retries_total']:",
     "                if retryable and len(attempts) <= 2 and retries < lim['retries_total']:"),
    ('spacing_ignored', "                    if w > 0:\n                        SLEEP(w)", "                    if False:\n                        SLEEP(w)"),
    ('redirect_followed', "    opener = urllib.request.build_opener(_NoRedirect)", "    opener = urllib.request.build_opener()"),
    ('existing_dir_not_refused', "    if os.path.exists(cap):", "    if False:"),
    ('list_check_skipped', "    bad = check_list(pdir)", "    bad = []"),
    ('consecutive_stop_disabled', "            if consec >= lim['consecutive_failures_stop']:", "            if False:"),
    ('retry_budget_ignored', "if retryable and len(attempts) == 1 and retries < lim['retries_total']:", "if retryable and len(attempts) == 1 and True:"),
    ('primary_check_skipped', "        st['phase1_status'] = 'PRIMARY_COMPLETE' if prim <= okids else 'PRIMARY_INCOMPLETE'",
     "        st['phase1_status'] = 'PRIMARY_COMPLETE'"),
    ('body_cap_ignored', "    if len(data) > max_bytes:\n        return st, keep, data[:max_bytes], 'BODY_TOO_LARGE'",
     "    if False:\n        return st, keep, data[:max_bytes], 'BODY_TOO_LARGE'"),
    ('retry_on_4xx', "                retryable = (st is None or st == 429 or 500 <= st <= 599) and err != 'BODY_TOO_LARGE'",
     "                retryable = (st is None or st >= 400) and err != 'BODY_TOO_LARGE'"),
    ('fred_required', "        prim = set(q['id'] for q in plan['phase1']['requests'] if q['id'].startswith('kobe-'))",
     "        prim = set(q['id'] for q in plan['phase1']['requests'] if q['id'] != 'cde-instruments')"),
    ('time_cap_disabled', "            if CLOCK() - t0 > lim['seconds']:", "            if False:"),
    ('record_only_on_exception', "    finally:\n        files = {}", "    except BaseException:\n        files = {}"),
]
GROUPS = [['pass'], ['liquidation'], ['liquidation_mid'], ['us_negative'], ['thin_carry'], ['formats', 'pass'], ['us_coverage'], ['binance_gap'],
          ['ratio_stale'], ['ratio_drop'], ['cash_stale'], ['fred_blocked'], ['fred_html'], ['fred_bad_rows'], ['sol_missing'], ['no_funding_drift'], ['neg_funding'],
          ['us_instruments_403'], ['instrument_ambiguous'], ['instrument_none'], ['us_short']]


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def main(argv):
    a = dict(zip(argv[1::2], argv[2::2]))
    if not {'--protocol-dir', '--work', '--out'} <= set(a):
        sys.stderr.write(__doc__)
        return 2
    pdir, work = a['--protocol-dir'], a['--work']
    os.makedirs(work)
    T = load(os.path.join(pdir, 'test_p009.py'), 'test_p009_for_mutation')
    out = []
    for kind, mutants, fname in (('p009', P_MUTANTS, 'p009.py'), ('capture', C_MUTANTS, 'capture_009.py')):
        src = open(os.path.join(pdir, fname)).read()
        for name, old, new in mutants:
            entry = {'kind': kind, 'mutant': name}
            if src.count(old) != 1:
                entry.update(caught=False, how='ANCHOR NOT FOUND EXACTLY ONCE (%d)' % src.count(old))
                out.append(entry)
                continue
            mdir = os.path.join(work, '%s-%s' % (kind, name))
            proto = os.path.join(mdir, 'proto')
            os.makedirs(proto)
            for fn in ('p009.py', 'capture_009.py', 'capture-plan-009.json'):
                shutil.copyfile(os.path.join(pdir, fn), os.path.join(proto, fn))
            open(os.path.join(proto, fname), 'w').write(src.replace(old, new))
            try:
                with contextlib.redirect_stdout(io.StringIO()):
                    if kind == 'p009':
                        failed, where = [], None
                        for i, g in enumerate(GROUPS):
                            checks, _ = T.suite(proto, os.path.join(mdir, 'g%02d' % i), set(g))
                            failed = sorted(k for k, v in checks.items() if v is not True)
                            if failed:
                                where = g
                                break
                        if not failed:
                            checks = {}
                            T.unit_tests(proto, checks)
                            failed = sorted(k for k, v in checks.items() if v is not True)
                            where = 'unit' if failed else None
                    else:
                        checks = {}
                        T.capture_tests(pdir, os.path.join(mdir, 'cap'), checks, files_override={'capture_009.py': os.path.join(proto, fname)})
                        T.http_tests(pdir, checks, cap_path=os.path.join(proto, fname))
                        failed = sorted(k for k, v in checks.items() if v is not True)
                        where = 'capture tests'
                entry.update(caught=bool(failed), how='failed checks', where=where, failed=failed[:5])
            except Exception as e:
                entry.update(caught=True, how='harness error', error='%s: %s' % (type(e).__name__, str(e)[:200]),
                             trace=traceback.format_exc().splitlines()[-3:])
            out.append(entry)
            shutil.rmtree(mdir, ignore_errors=True)
            print(json.dumps({k: entry.get(k) for k in ('kind', 'mutant', 'caught', 'how', 'where')}), file=sys.stderr)
    res = {'mutants': len(out), 'caught': sum(1 for e in out if e['caught']),
           'caught_by_failed_checks': sum(1 for e in out if e['caught'] and e['how'] == 'failed checks'),
           'caught_by_harness_error': sum(1 for e in out if e['caught'] and e['how'] == 'harness error'),
           'survivors': [e['kind'] + ':' + e['mutant'] for e in out if not e['caught']], 'results': out}
    with open(a['--out'], 'x') as f:
        f.write(json.dumps(res, indent=1, sort_keys=True) + '\n')
    print(json.dumps({k: res[k] for k in ('mutants', 'caught', 'caught_by_failed_checks', 'caught_by_harness_error', 'survivors')}))
    return 0 if not res['survivors'] else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv))
