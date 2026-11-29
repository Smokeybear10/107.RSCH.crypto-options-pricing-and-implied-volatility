"""Reviewer mutants for protocol 009. Each mutant changes one rule of a COPY of p009.py or capture_009.py; the complete
frozen fixture suite (test_p009.suite over all worlds + unit + capture-tool + loopback HTTP tests) is run against it. A
mutant 'survives' when all 149 checks still pass. For some mutants a reviewer 'killer' world shows the decision it changes.
Usage: python3.13 -B -I mutants.py OUT.json [NAME,...]   (run from /tmp)."""
import contextlib
import io
import json
import os
import shutil
import sys
import traceback

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import harness as H  # noqa: E402

T = H.T
WORK = os.path.join(H.REVIEW, 'mutant-work')

P = 'p009.py'
C = 'capture_009.py'
MUTANTS = [
    ('precedence_us_first', P,
     "    if any(v is False for v in C.values()):\n        decision = 'NOT SUPPORTED'\n    elif C['C8_us_venue_positive'] is None:\n"
     "        decision = 'INCOMPLETE (US venue unverified: %s)' % '; '.join(us['gate']['problems'][:3])\n",
     "    if C['C8_us_venue_positive'] is None:\n        decision = 'INCOMPLETE (US venue unverified: %s)' % '; '.join(us['gate']['problems'][:3])\n"
     "    elif any(v is False for v in C.values()):\n        decision = 'NOT SUPPORTED'\n"),
    ('c1_upper_bound', P, "S['mean_x'] > 0 and S['ci_x']['lo95'] > 0", "S['mean_x'] > 0 and S['ci_x']['hi95'] > 0"),
    ('c3_or', P, "S['mean_x_half1'] > 0 and S['mean_x_half2'] > 0", "S['mean_x_half1'] > 0 or S['mean_x_half2'] > 0"),
    ('c4_always_true', P, "'C4_stress_costs_S3': prim['S3']['mean_x'] > 0,", "'C4_stress_costs_S3': True,"),
    ('c6_threshold_minus_50pct', P, "MAXDD_MIN = -0.10", "MAXDD_MIN = -0.50"),
    ('c7_always_true', P, "'C7_not_top3_driven': S['mean_x_without_top3'] is not None and S['mean_x_without_top3'] > 0}",
     "'C7_not_top3_driven': True}"),
    ('funding_interval_unchecked', P, "        if num(sel.get('funding_interval_minutes')) != 60.0:", "        if False:"),
    ('us_buffer_zero', P, "US_START_BUFFER_DAYS = 2 ", "US_START_BUFFER_DAYS = 0 "),
    ('plan2_no_floor', P, "    d0 = max(sel['first'], plan['phase2']['session_date_first_min'])", "    d0 = sel['first']"),
    ('plan2_last_ignored', P, "    d1 = min(sel['last'] or plan['phase2']['session_date_last'], plan['phase2']['session_date_last'])",
     "    d1 = plan['phase2']['session_date_last']"),
    ('liq_case1_removed', P, "            if M < mm * Q * Pp:\n                Pl = Pp", "            if False:\n                Pl = Pp"),
    ('cde_parse_lenient', P,
     "            if r is None or t is None or abs(r) > FUNDING_ABS_MAX:\n                problems.append('%s: unreadable funding entry' % rid)\n"
     "                continue\n            hb = (t + HOUR // 2) // HOUR * HOUR\n            if abs(t - hb) > 60:",
     "            if r is None or t is None:\n                problems.append('%s: unreadable funding entry' % rid)\n"
     "                continue\n            hb = (t + HOUR // 2) // HOUR * HOUR\n            if False:"),
    ('cde_dup_ignored', P, "            if hb in ev and ev[hb] != r:\n                problems.append('cde: conflicting duplicate at %s' % iso_t(hb))",
     "            if False:\n                problems.append('cde: conflicting duplicate at %s' % iso_t(hb))"),
    ('binance_60s_and_dup_unchecked', P,
     "            if abs(s - hb) > 60:\n                problems.append('binance %s line %d: settlement %s is not within 60 s of an hour' % (name, i, iso_t(s)))\n"
     "                continue\n            if hb in ev and ev[hb] != rate:",
     "            if False:\n                problems.append('binance %s line %d: settlement %s is not within 60 s of an hour' % (name, i, iso_t(s)))\n"
     "                continue\n            if False:"),
    ('kobe_range_and_dup_unchecked', P,
     "            if not RATIO_MIN <= v <= RATIO_MAX:", "            if False:"),
    ('gateA_receipt_plan_match_unchecked', P,
     "        if (r.get('id'), r.get('method'), r.get('url')) != (rq['id'], rq['method'], rq['url']) or \\\n"
     "                r.get('request_body_sha256') != (sha_bytes(bb) if bb is not None else None):",
     "        if False:"),
    ('gateA_listing_unchecked', P, "    if set(listed) != on_disk:", "    if False:"),
    ('gateA_stopped_unchecked', P, "    elif stopped.get('reads') != len(recs):", "    elif False:"),
    ('kobe_non200_ignored', P,
     "            if r.get('status') != 200 or r.get('error'):\n                pb.append('%s: status %r' % (r.get('id'), r.get('status')))\n                ok1 = False\n                continue",
     "            if r.get('status') != 200 or r.get('error'):\n                continue"),
    ('capture_ua_with_email', C, "UA = 'sol-research-capture-009/1.0 (public market data; no account)'",
     "UA = 'sol-research-capture-009/1.0 (contact: operator@example.com)'"),
    ('capture_no_timeout', C, "                st, hd, data, err = HTTP(rq['method'], rq['url'], b, lim['timeout_s'], lim['body_bytes'])",
     "                st, hd, data, err = HTTP(rq['method'], rq['url'], b, None, lim['body_bytes'])"),
]


def killer_worlds():
    return {
        'precedence_us_first': [H.world('k_prec', bin_rate=lambda t: -0.00005, instruments=[T.BTC_PERP, T.SOL_DATED])],
        'funding_interval_unchecked': [H.world('k_fim', instruments=[T.BTC_PERP, T.SOL_DATED, dict(T.SOL_PERP, funding_interval_minutes=480)])],
        'us_buffer_zero': [H.world('k_buf', instruments=[T.BTC_PERP, T.SOL_DATED, dict(T.SOL_PERP, first_trading_session_date='2025-08-31')])],
        'plan2_no_floor': [H.world('k_floor', instruments=[T.BTC_PERP, T.SOL_DATED, dict(T.SOL_PERP, first_trading_session_date='2025-07-02')])],
        'plan2_last_ignored': [H.world('k_last', instruments=[T.BTC_PERP, T.SOL_DATED, dict(T.SOL_PERP, last_trading_session_date='2026-06-30')])],
    }


def full_suite(proto, work, kind, fname, mpath):
    checks = {}
    with contextlib.redirect_stdout(io.StringIO()):
        if kind == P:
            c, _ = T.suite(proto, os.path.join(work, 'suite'))
            checks.update(c)
            T.unit_tests(proto, checks)
            T.capture_tests(proto, os.path.join(work, 'cap'), checks)
            T.http_tests(proto, checks)
        else:
            c, _ = T.suite(H.COPY, os.path.join(work, 'suite')) if False else ({}, None)
            T.capture_tests(H.COPY, os.path.join(work, 'cap'), checks, files_override={C: mpath})
            T.http_tests(H.COPY, checks, cap_path=mpath)
    return checks


def main(argv):
    out_path = argv[1]
    only = set(argv[2].split(',')) if len(argv) > 2 else None
    kills = killer_worlds()
    results = []
    for name, fname, old, new in MUTANTS:
        if only and name not in only:
            continue
        src = open(os.path.join(H.COPY, fname)).read()
        e = {'mutant': name, 'file': fname}
        if src.count(old) != 1:
            e['error'] = 'anchor found %d times' % src.count(old)
            results.append(e)
            print(json.dumps(e), flush=True)
            continue
        mdir = H.fresh(os.path.join(WORK, name))
        proto = os.path.join(mdir, 'proto')
        os.makedirs(proto)
        for fn in (P, C, 'capture-plan-009.json'):
            shutil.copyfile(os.path.join(H.COPY, fn), os.path.join(proto, fn))
        open(os.path.join(proto, fname), 'w').write(src.replace(old, new))
        try:
            checks = full_suite(proto, mdir, fname, fname, os.path.join(proto, fname))
            failed = sorted(k for k, v in checks.items() if v is not True)
            e.update(checks=len(checks), failed=failed[:5], survives=not failed)
        except Exception as ex:
            e.update(survives=False, harness_error='%s: %s' % (type(ex).__name__, str(ex)[:200]), trace=traceback.format_exc().splitlines()[-3:])
        # killer worlds: frozen vs mutant decision
        for w in kills.get(name, []):
            kd = {}
            for lab, src_dir in (('frozen', H.COPY), ('mutant', proto)):
                wk = H.fresh(os.path.join(mdir, 'kill-%s-%s' % (w['name'], lab)))
                w2 = dict(w, name=w['name'] + '_' + lab)
                root, pdir, code, exc, net = H.build_capture(w2, wk, pdir_src=src_dir)
                b = H.brief(H.analyze(root, pdir, w2['name']))
                kd[lab] = {k: b[k] for k in ('decision', 'us_gate', 'us_problems', 'us_window', 'us_months', 'us_coverage', 'us_S1_annualized_x')}
                shutil.rmtree(wk, ignore_errors=True)
            e.setdefault('killer', {})[w['name']] = kd
        shutil.rmtree(mdir, ignore_errors=True)
        results.append(e)
        print(json.dumps(e, default=str)[:1500], flush=True)
    with open(out_path, 'w') as f:
        f.write(json.dumps({'mutants': len(results), 'survivors': [r['mutant'] for r in results if r.get('survives')],
                            'results': results}, indent=1, sort_keys=True, default=str) + '\n')
    shutil.rmtree(WORK, ignore_errors=True)


if __name__ == '__main__':
    main(sys.argv)
