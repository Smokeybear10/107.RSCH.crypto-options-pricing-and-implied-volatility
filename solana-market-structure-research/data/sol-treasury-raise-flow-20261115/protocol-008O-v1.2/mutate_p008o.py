#!/usr/bin/env python3
"""Mutation sensitivity of the 008-O v1.2 fixtures: each mutant is one deliberate defect in p008o.py. The full test_p008o.py suite
runs once per mutant, and a mutant counts as caught when the suite reports a failed check or stops with an error. v1.1 kept the
twelve v1.0 mutants (one renamed), added the six that survived the v1.0 suite in the independent review, and reverted each v1.1
repair (R2, note C twice, R7) once. v1.2 keeps all 22 and adds the six mutants of the review of v1.1 (review F4: schedule T+15
and T+13, components from primaries only, misreported comparator exclusions, the record's digest field unchecked, a forecast
without the BTC term) and reverts each v1.2 repair (F6) once. For the v1.2 additions, INTENDED names the checks written to catch
each one, and the result says whether one of them failed.

usage: python -B -I mutate_p008o.py --protocol-dir DIR --m-dir V14_DIR --p008-dir P008_DIR --work NEW_DIR --out RESULT.json [--jobs N] [--only NAME,NAME]
"""
import concurrent.futures
import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
import time

MUTANTS = [
    ('unmutated', 'control: the frozen code, which must pass every check', []),
    # the v1.0 mutants (anchors re-checked against v1.2)
    ('trade_reading_dependent_primaries', 'reading-dependent / unresolved primaries traded at file date + 1', [
        ("""            if r['availability'] != A_REG:
                k = r['availability']
                excl['primary_not_traded_by_availability'][k] = excl['primary_not_traded_by_availability'].get(k, 0) + 1
                continue
            dst = prim""", """            dst = prim"""),
        ("""        dd = r['decision_utc']
        try:""", """        dd = iso_day(day_key(r['file_date']) + DAY) + 'T00:00:00Z'
        try:"""),
        ("""                      and r['entry_proxy_close_utc'] == dd[:10] + 'T01:00:00Z' and r['availability'] == A_REG
                      and r['public_availability'] == 'ASSUMED_LAG_UNVERIFIED')""", """                      )""")]),
    ('comparators_ignore_asof', 'every same-issuer comparator used, eligible as of its decision or not', [
        ("""            if r['asof_comparator'] != Q_ELIG:
                k = r['asof_comparator'] or r['availability']
                excl['comparator_same_issuer_not_eligible'][k] = excl['comparator_same_issuer_not_eligible'].get(k, 0) + 1
                continue
            dst = comp""", """            dst = comp"""),
        ("""        dd = r['decision_utc']
        try:""", """        dd = iso_day(day_key(r['file_date']) + DAY) + 'T00:00:00Z'
        try:"""),
        ("""                      and r['entry_proxy_close_utc'] == dd[:10] + 'T01:00:00Z' and r['availability'] == A_REG
                      and r['public_availability'] == 'ASSUMED_LAG_UNVERIFIED')""", """                      )""")]),
    ('skip_metadata_reproduction', 'stored 008-M outputs trusted without the frozen-validator re-run comparison', [
        ("""    if st.get('status') != stored['status'] or st.get('results_canonical_sha256') != stored.get('results_canonical_sha256') \\
            or csv_again != csv_stored:""", """    if False:""")]),
    ('no_hardcoded_validator_pin', 'p008m.py accepted when it matches the pinned list but not the frozen v1.4 sha256', [
        ("""                if not os.path.isfile(fp) or sha_file(fp) != listed.get(nm) or listed.get(nm) != fixed:""",
         """                if not os.path.isfile(fp) or sha_file(fp) != listed.get(nm):""")]),
    ('accept_any_metadata_status', 'a non-accepted 008-M status is not a DATA GATE', [
        ("""    if stored.get('status') != META_ACCEPTED:""", """    if False:""")]),
    ('inputs_pin_unchecked', 'the 008-M inputs pin is checked neither against the list nor against the stored metadata', [
        ("""            if os.path.dirname(md['inputs_path']) != vdir or listed.get(iname) != md['inputs_sha256']:""", """            if False:"""),
        ("""            for nm, fixed in (('p008m.py', P008M_SHA256), (md['plan_name'], PLAN_SHA256), (iname, md['inputs_sha256']),
                              ('capture_008m.py', CAPTURE_SHA256), (RUNNER_NAME, RUNNER_SHA256)):""",
         """            for nm, fixed in (('p008m.py', P008M_SHA256), (md['plan_name'], PLAN_SHA256),
                              ('capture_008m.py', CAPTURE_SHA256), (RUNNER_NAME, RUNNER_SHA256)):"""),
        ("""    if stored.get('inputs_sha256') != md['inputs_sha256']:""", """    if False:""")]),
    ('comparator_same_day_exclusion_only', 'comparator days exclude only a same-day primary (the protocol 008 rule)', [
        ("""            sig['comparator'][i] = int(bool(T['plac'][i]) and not any(T['prim'][j] for j in range(i - HOLD + 1, i + 1)))""",
         """            sig['comparator'][i] = int(bool(T['plac'][i]) and not T['prim'][i])""")]),
    ('issuer_key_all_ciks', 'every filer CIK counted as an issuer (co-registrants double counted)', [
        ("""    comp = {i: sorted({f['issuer'] for f in T['prim'][i]}) for i in P}""", """    comp = {i: sorted({c for f in T['prim'][i] for c in f['ciks']}) for i in P}""")]),
    ('decision_on_file_date', 'events decided on the file date instead of decision_utc (one day of look-ahead)', [
        ("""        i = (day_key(f['decision_day']) - J0) // DAY               # decision_utc from 008-M v1.4 (00:00 UTC)""",
         """        i = (day_key(f['file_date']) - J0) // DAY""")]),
    ('benchmark_immature_labels', 'OLS rows include labels that mature after the decision (j <= T-14)', [
        ("""        while nxt <= i - (HOLD + 1):
            j = nxt
            if not kday(j + HOLD) + HOUR < kday(i):
                raise RuntimeError('label maturity violated')""", """        while nxt <= i - HOLD:
            j = nxt""")]),
    ('s1_cost_dropped', 'scenario S1 charged at 0 bps instead of 10 bps per side', [
        ("""COST = {'S1': 0.0010,""", """COST = {'S1': 0.0000,""")]),
    ('comparator_window_dropped', 'comparator days ignore the 14-day clear window and the same-day rule (v1.0 name: comparator_from_reading_dependent_days)', [
        ("""            sig['comparator'][i] = int(bool(T['plac'][i]) and not any(T['prim'][j] for j in range(i - HOLD + 1, i + 1)))""",
         """            sig['comparator'][i] = int(bool(T['plac'][i]))""")]),
    # the six mutants of the v1.0 review that survived the v1.0 suite (R3)
    ('c9_always_passes', "C9 'not one issuer' always true", [
        ("""         'C9_not_one_issuer': tri(ok['benchmark'], lambda: S['mean_e_without_top_issuer'] is not None and S['mean_e_without_top_issuer'] > 0
                                  and S['ci_e_without_top_issuer']['lo95'] is not None and S['ci_e_without_top_issuer']['lo95'] > 0)}""",
         """         'C9_not_one_issuer': tri(ok['benchmark'], lambda: True)}""")]),
    ('c9_interval_on_all_trades', "C9's interval computed on all trades, not those without the top issuer", [
        ("""'ci_e_without_top_issuer': boot_ci([mo for mo, _ in keep], [v for _, v in keep], months, draws)""",
         """'ci_e_without_top_issuer': boot_ci(pm, e, months, draws)""")]),
    ('c3_interval_on_gross_returns', "C3's bootstrap interval computed on gross r instead of net S1", [
        ("""'ci_net_S1': boot_ci(pm, n1, months, draws)""", """'ci_net_S1': boot_ci(pm, r, months, draws)""")]),
    ('c5_comparator_side_not_resampled', 'C5 interval: comparator mean held at its sample value in every replicate', [
        ("""            reps.append(a / na - b / nb)""", """            reps.append(a / na - math.fsum(sq) / max(1, sum(cq)))""")]),
    ('comparator_minimum_5', 'C5 needs 5 resolved comparator trades instead of 10', [("COMPARATOR_MIN = 10", "COMPARATOR_MIN = 5")]),
    ('comparator_cash_legs_one_day_long', 'comparator cash replay holds 15 days instead of 14', [
        ("""            'comparator': ([(i, i + HOLD) for i in Q], not un_q),""", """            'comparator': ([(i, i + HOLD + 1) for i in Q], not un_q),""")]),
    # the v1.1 repairs reverted one at a time
    ('denominators_from_stored_unverified', 'R2 reverted: no self-digest check, and denominators and counts copied from the stored file', [
        ("""    if sha_text(canonical(body)) != stored.get('results_canonical_sha256'):""", """    if False:"""),
        ("""'denominators': st.get('denominators'),
            'counts': st.get('counts'),""", """'denominators': stored.get('denominators'),
            'counts': stored.get('counts'),""")]),
    ('capture_record_not_required', 'note C reverted at stage A: a missing capture record is not a DATA GATE', [
        ("""        if not os.path.isfile(cr):
            p.append('008-M v1.4 capture record missing: the stage was not captured by run_008m_v14.py')
        else:
            digests[md['capture_record_path']] = sha_file(cr)""", """        if os.path.isfile(cr):
            digests[md['capture_record_path']] = sha_file(cr)""")]),
    ('capture_record_contents_unchecked', 'note C reverted at stage B: the capture record is read but its hashes are not compared', [
        ("""        if bad or any(n not in listed for n in need) or rec.get('metadata_results_canonical_sha256') != stored.get('results_canonical_sha256'):""",
         """        if False:""")]),
    ('issuer_min_cik', 'R7 reverted: the issuer is the smallest filer CIK of each filing (008-O v1.0)', [
        ("""'issuer': find(ciks[0]),""", """'issuer': ciks[0],""")]),
    # v1.2: the review's six mutants (F4)
    ('schedule_next_decision_T15', 'one-position schedule: next decision T+15 instead of T+14', [
        ("                nxt = i + HOLD\n", "                nxt = i + HOLD + 1\n")]),
    ('schedule_overlap_one_day', 'next decision T+13 (overlapping legs)', [("                nxt = i + HOLD\n", "                nxt = i + HOLD - 1\n")]),
    ('issuer_components_primaries_only', 'CIK components built from primary rows only, not the whole accession table', [
        ("""        if len(parts) == len(META_CSV_COLS):
            cs = [c for c in dict(zip(META_CSV_COLS, parts))['ciks'].split(';') if c]""",
         """        if len(parts) == len(META_CSV_COLS) and dict(zip(META_CSV_COLS, parts))['role'] == ROLE_P:
            cs = [c for c in dict(zip(META_CSV_COLS, parts))['ciks'].split(';') if c]""")]),
    ('comparator_exclusions_misreported', 'untimed comparators counted twice in the reported exclusions', [
        ("""            excl['comparator_other_issuer_untimed'] += 1""", """            excl['comparator_other_issuer_untimed'] += 2""")]),
    ('capture_record_digest_field_unchecked', "the record's metadata digest field is not compared (the file hashes still are)", [
        ("""        if bad or any(n not in listed for n in need) or rec.get('metadata_results_canonical_sha256') != stored.get('results_canonical_sha256'):""",
         """        if bad or any(n not in listed for n in need):""")]),
    ('yhat_without_btc_term', 'the OLS forecast drops the BTC momentum term', [
        ("""        yhat[i] = beta[0] + beta[1] * D['m'][i] + beta[2] * D['b'][i]""", """        yhat[i] = beta[0] + beta[1] * D['m'][i]""")]),
    # v1.2 repairs (F6) reverted one at a time
    ('record_tool_hashes_unchecked', "F6 reverted: the record's tool hashes are not compared with the frozen tools", [
        ("""        if rec.get('protocol') != META_RECORD or rec.get('stopped_at') != 'metadata' or rec.get('tools_sha256') != tools \\""",
         """        if rec.get('protocol') != META_RECORD or rec.get('stopped_at') != 'metadata' \\""")]),
    ('record_list_hash_unchecked', "F6 reverted: the record's list hash is not compared with the pinned list", [
        ("""                or rec.get('sha256_list') != md['sha256_list_sha256']:""", """                or False:""")]),
    ('record_stop_step_unchecked', 'F6 reverted: a record that stopped before the metadata step is accepted', [
        ("""        if rec.get('protocol') != META_RECORD or rec.get('stopped_at') != 'metadata' or rec.get('tools_sha256') != tools \\""",
         """        if rec.get('protocol') != META_RECORD or rec.get('tools_sha256') != tools \\""")]),
    ('capture_tool_pin_unchecked', 'F6 reverted at stage A: the list need not pin the frozen capture tool and runner', [
        ("""            for nm, fixed in (('p008m.py', P008M_SHA256), (md['plan_name'], PLAN_SHA256), (iname, md['inputs_sha256']),
                              ('capture_008m.py', CAPTURE_SHA256), (RUNNER_NAME, RUNNER_SHA256)):""",
         """            for nm, fixed in (('p008m.py', P008M_SHA256), (md['plan_name'], PLAN_SHA256), (iname, md['inputs_sha256'])):""")]),
]
INTENDED = {
    'schedule_next_decision_T15': ['independent_replay_every_case'],
    'schedule_overlap_one_day': ['independent_replay_every_case'],
    'issuer_components_primaries_only': ['cofiled_comparator_joins_two_issuers'],
    'comparator_exclusions_misreported': ['event_mapping_and_exclusions'],
    'capture_record_digest_field_unchecked': ['gate_record_digest_field_edited'],
    'yhat_without_btc_term': ['independent_replay_every_case'],
    'record_tool_hashes_unchecked': ['gate_record_names_another_capture_tool'],
    'record_list_hash_unchecked': ['gate_record_names_another_list'],
    'record_stop_step_unchecked': ['gate_record_stopped_before_metadata'],
    'capture_tool_pin_unchecked': ['gate_capture_tool_swapped'],
}


def sha_file(p):
    return hashlib.sha256(open(p, 'rb').read()).hexdigest()


def run_one(args, m):
    name, what, edits = m
    pd = os.path.join(args['--work'], name, 'protocol')
    os.makedirs(pd)
    src = open(os.path.join(args['--protocol-dir'], 'p008o.py')).read()
    for old, new in edits:
        if src.count(old) != 1:
            return {'name': name, 'what': what, 'applied': False, 'killed': None, 'error': 'anchor not found exactly once'}
        src = src.replace(old, new)
    open(os.path.join(pd, 'p008o.py'), 'w').write(src)
    for f in ('protocol-008O-v1.2-inputs.json', 'test_p008o.py'):
        shutil.copyfile(os.path.join(args['--protocol-dir'], f), os.path.join(pd, f))
    res = os.path.join(args['--work'], name, 'tests.json')
    p = subprocess.run([sys.executable, '-B', '-I', os.path.join(pd, 'test_p008o.py'), '--protocol-dir', pd, '--m-dir', args['--m-dir'],
                        '--p008-dir', args['--p008-dir'], '--work', os.path.join(args['--work'], name, 'work'), '--out', res],
                       capture_output=True, text=True, timeout=1800)
    if p.returncode != 0 or not os.path.exists(res):
        return {'name': name, 'what': what, 'applied': True, 'killed': True, 'how': 'suite stopped with an error',
                'error_tail': p.stderr.strip().splitlines()[-1][:300] if p.stderr.strip() else None, 'mutant_sha256': sha_file(os.path.join(pd, 'p008o.py'))}
    r = json.load(open(res))
    failed = sorted(k for k, v in r['checks'].items() if v.get('pass') is False)
    out = {'name': name, 'what': what, 'applied': True, 'killed': not r['all_pass'], 'how': 'failed checks', 'failed_checks': failed,
           'mutant_sha256': sha_file(os.path.join(pd, 'p008o.py'))}
    if name in INTENDED:
        out.update({'intended': INTENDED[name], 'caught_by_intended_check': bool(set(INTENDED[name]) & set(failed))})
    return out


def main():
    t0 = time.time()
    args = dict(zip(sys.argv[1::2], sys.argv[2::2]))
    os.makedirs(args['--work'])
    jobs = int(args.get('--jobs', '2'))
    only = (set(args['--only'].split(',')) | {'unmutated'}) if '--only' in args else None     # v1.2: a subset, with the control
    chosen = [m for m in MUTANTS if only is None or m[0] in only]
    with concurrent.futures.ThreadPoolExecutor(max_workers=jobs) as ex:
        out = list(ex.map(lambda m: run_one(args, m), chosen))
    ctrl = [m for m in out if m['name'] == 'unmutated']
    real = [m for m in out if m['name'] != 'unmutated']
    rep = {'what': 'mutation sensitivity of test_p008o.py v1.2 against deliberate defects in p008o.py v1.2 (fixtures only)',
           'code_sha256': sha_file(os.path.join(args['--protocol-dir'], 'p008o.py')),
           'test_sha256': sha_file(os.path.join(args['--protocol-dir'], 'test_p008o.py')),
           'mutants': out, 'applied': sum(1 for m in real if m['applied']), 'killed': sum(1 for m in real if m['killed']),
           'control_passes': len(ctrl) == 1 and ctrl[0]['killed'] is False,
           'all_killed': all(m['applied'] and m['killed'] for m in real) and len(ctrl) == 1 and ctrl[0]['killed'] is False,
           'v1_2_mutants_caught_by_an_intended_check': sum(1 for m in real if m.get('caught_by_intended_check')),
           'v1_2_mutants': sum(1 for m in chosen if m[0] in INTENDED), 'subset': sorted(only) if only else None,
           'runtime': {'python': sys.version.split()[0], 'platform': platform.platform(), 'machine': platform.machine(),
                       'wall_seconds': round(time.time() - t0, 1)}}
    open(args['--out'], 'x').write(json.dumps(rep, indent=1, sort_keys=True) + '\n')
    print(json.dumps({'applied': rep['applied'], 'killed': rep['killed'], 'all_killed': rep['all_killed'], 'control_passes': rep['control_passes'],
                      'survivors': [m['name'] for m in real if not m['killed']], 'seconds': rep['runtime']['wall_seconds']}))


if __name__ == '__main__':
    main()
