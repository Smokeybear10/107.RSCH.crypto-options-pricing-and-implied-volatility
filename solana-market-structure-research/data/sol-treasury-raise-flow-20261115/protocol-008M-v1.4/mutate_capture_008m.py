#!/usr/bin/env python3
"""Protocol 008-M v1.4 sensitivity check for the capture tool and the runner (no network beyond 127.0.0.1, no real data).
Applies seeded mutations to copies of capture_008m.py or run_008m_v14.py, reruns the frozen test_capture_008m.py against each
mutant in a fresh process and records which checks fail. Every mutant must fail at least one check, and each mutant names the
checks written to catch it (`intended`); the result says whether one of those failed. The unmutated tools must pass every check.
A mutant that crashes the test process is reported as TEST_HARNESS_ERROR, not as a failed check.

usage: python -B -I mutate_capture_008m.py --protocol-dir DIR --work NEW_DIR --out RESULT.json [--jobs N]
"""
import concurrent.futures
import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys

CAP, RUN = 'capture_008m.py', 'run_008m_v14.py'
MUTANTS = [
    # capture_008m.py: the v1.4 repairs (review F2, F7) reverted or weakened one at a time
    ('ua_bracketed_address_accepted', CAP, ['refuses_reused_run_dir_and_invalid_user_agents'],
     [("    return toks[0] if len(toks) == 1 and EMAIL_RE.fullmatch(toks[0]) else None",
       "    return toks[0] if len(toks) == 1 else None")]),
    ('ua_two_addresses_accepted', CAP, ['refuses_reused_run_dir_and_invalid_user_agents'],
     [("    return toks[0] if len(toks) == 1 and EMAIL_RE.fullmatch(toks[0]) else None",
       "    return toks[0] if len(toks) >= 1 and EMAIL_RE.fullmatch(toks[0]) else None")]),
    ('ua_name_not_required', CAP, ['refuses_reused_run_dir_and_invalid_user_agents'],
     [("            and any('@' not in t for t in ua.split()))", "            )")]),
    ('scrub_case_sensitive', CAP, ['scrub_is_case_insensitive'],
     [("    text = re.sub(re.escape(ua), '<declared-user-agent>', text, flags=re.IGNORECASE)",
       "    text = text.replace(ua, '<declared-user-agent>')"),
      ("        text = re.sub(r'(?<![A-Za-z0-9])' + re.escape(tok) + r'(?![A-Za-z0-9])', '<ua>', text, flags=re.IGNORECASE)",
       "        text = re.sub(r'(?<![A-Za-z0-9])' + re.escape(tok) + r'(?![A-Za-z0-9])', '<ua>', text)")]),
    ('echoes_case_sensitive', CAP, ['echoes_uses_the_bare_address_any_case_and_error_text', 'real_upper_case_echoes_stopped'],
     [("    needles = [n for n in (ua.lower(), (ua_address(ua) or '').lower()) if n]",
       "    needles = [n for n in (ua, ua_address(ua) or '') if n]"),
      ("    hay = ([body.decode('latin-1').lower()] + ['%s: %s' % (str(k).lower(), str(v).lower()) for k, v in headers.items()]\n"
       "           + ([str(err).lower()] if err else []))",
       "    hay = ([body.decode('latin-1')] + ['%s: %s' % (str(k), str(v)) for k, v in headers.items()]\n"
       "           + ([str(err)] if err else []))")]),
    ('echoes_full_user_agent_only', CAP, ['echoes_uses_the_bare_address_any_case_and_error_text', 'real_upper_case_echoes_stopped'],
     [("    needles = [n for n in (ua.lower(), (ua_address(ua) or '').lower()) if n]", "    needles = [ua.lower()]")]),
    ('echoes_ignores_error_text', CAP, ['echoes_uses_the_bare_address_any_case_and_error_text', 'real_upper_case_echoes_stopped'],
     [("\n           + ([str(err).lower()] if err else []))", ")")]),
    ('capture_does_not_check_error_text', CAP, ['real_upper_case_echoes_stopped', 'worker_failure_is_a_result_never_a_crash'],
     [("        if echoes(ua, headers, body, raw_err):", "        if echoes(ua, headers, body):")]),
    ('error_text_shortened_before_scrub', CAP, ['error_text_scrubbed_before_it_is_shortened'],
     [("        err = None if raw_err is None else scrub(raw_err, ua)[:300]", "        err = None if raw_err is None else scrub(raw_err[:300], ua)")]),
    ('privacy_stop_disabled', CAP, ['real_echoed_user_agent_never_written', 'user_agent_never_written'],
     [("        if echoes(ua, headers, body, raw_err):            # privacy stop: neither body nor headers are written",
       "        if False:")]),
    ('failed_bodies_saved', CAP, ['real_failed_body_never_saved', 'real_echo_across_byte_cap_not_saved'],
     [("            body = b''                                   # the body of a failed response is never saved (F2)\n", "            pass\n")]),
    ('content_length_isdigit', CAP, ['real_malformed_content_length_fails_cleanly'],
     [("    if cl is not None and re.fullmatch(r'[0-9]+', cl.strip()) is None:", "    if cl is not None and not cl.strip().isdigit():")]),
    ('send_check_reads_watchdog_flag_only', CAP, ['real_clock_check_never_sends_after_deadline'],
     [("        if hold.get('killed') or time.monotonic() >= deadline:     # never send late, whether or not the watchdog woke yet",
       "        if hold.get('killed'):")]),
    ('send_check_removed', CAP, ['real_watchdog_never_sends_after_deadline', 'real_clock_check_never_sends_after_deadline'],
     [("        if hold.get('killed') or time.monotonic() >= deadline:     # never send late, whether or not the watchdog woke yet\n"
       "            raise TimeoutError('request deadline reached while connecting; nothing sent')\n", "")]),
    ('worker_guard_removed', CAP, ['worker_failure_is_a_result_never_a_crash'],
     [("        try:\n            box['r'] = _fetch_once(url, ua, cap, deadline, hold)\n"
       "        except Exception as e:                       # outside _fetch_once's own handler: report, never crash\n"
       "            box['r'] = (None, url, b'', '%s: %s' % (type(e).__name__, str(e)), False, {})\n",
       "        box['r'] = _fetch_once(url, ua, cap, deadline, hold)\n")]),
    ('no_result_fallback_removed', CAP, ['worker_failure_is_a_result_never_a_crash'],
     [("    return box.get('r') or (None, url, b'', 'request worker ended without a result', False, {})", "    return box['r']")]),
    # capture_008m.py: earlier rules (spacing, no retry, stop rule, time cap)
    ('spacing_1_0_s', CAP, ['e2e_baseline_two_pages_twelve_ciks_accepted'],
     [("            wait = last_send_mono + SPACING_S - time.monotonic()", "            wait = last_send_mono + 1.0 - time.monotonic()")]),
    ('retry_once_after_server_error', CAP, ['server_error_no_retry_gates', 'phase2_failure_no_retry_gates'],
     [("        raw_err = err\n",
       "        if err is not None and status is not None and status >= 500:\n"
       "            status, rurl, body, err, eof, headers = fetch(rq['url'], ua, cap, min(send_mono + REQUEST_DEADLINE_S, phase_end))\n"
       "        raw_err = err\n")]),
    ('stop_rule_ignores_page0_total', CAP, ['oversized_total_stops_after_page0'],
     [("            if not isinstance(tot, int) or tot > PHASE1_STOP_TOTAL:", "            if not isinstance(tot, int):")]),
    ('time_cap_check_removed', CAP, ['plan2_feasibility_matches_capture_rule'],
     [("            if (time.monotonic() - first_send) + REQUEST_DEADLINE_S > limits['seconds']:", "            if False:")]),
    ('phase1_preflight_efts_only', CAP, ['phase1_preflight_checks_both_hosts'],
     [("        hosts, limits, stop, nb = ('efts.sec.gov', 'data.sec.gov'), PHASE1_LIMITS, phase1_stop({}), None   # Phase 2's host too",
       "        hosts, limits, stop, nb = ('efts.sec.gov',), PHASE1_LIMITS, phase1_stop({}), None")]),
    # run_008m_v14.py: the v1.4 repairs (review F5, F6) reverted or weakened one at a time
    ('runner_list_check_skipped', RUN, ['runner_list_check_refuses_before_any_step'], [("    bad = check_list(m)\n", "    bad = []\n")]),
    ('runner_required_files_not_enforced', RUN, ['runner_list_check_refuses_before_any_step'],
     [("    missing = [t for t in REQUIRED if t not in names]\n", "    missing = []\n")]),
    ('runner_requires_tools_only', RUN, ['runner_list_check_refuses_before_any_step'],
     [("REQUIRED = TOOLS + (INPUTS, PLAN)", "REQUIRED = TOOLS")]),
    ('runner_no_record_after_phase2_refusal', RUN, ['runner_phase2_refusal_writes_the_record'],
     [("                return 'phase2 refused (exit %d)' % q.returncode, q.returncode\n", "                raise SystemExit(q.returncode)\n")]),
    ('runner_crash_leaves_no_record', RUN, ['runner_crash_in_a_step_still_writes_the_record'],
     [("    except Exception as err:                          # a crash still leaves a record of what was captured",
       "    except ZeroDivisionError as err:")]),
    ('runner_record_without_tool_hashes', RUN, ['runner_full_path_writes_one_complete_record'],
     [("'tools_sha256': {t: sha_file(os.path.join(m, t)) for t in TOOLS},", "'tools_sha256': {},")]),
    ('runner_record_without_list_hash', RUN, ['runner_full_path_writes_one_complete_record'],
     [("'sha256_list': sha_file(os.path.join(m, LIST)),", "'sha256_list': None,")]),
    ('runner_record_lists_metadata_only', RUN, ['runner_full_path_writes_one_complete_record', 'runner_phase2_refusal_writes_the_record'],
     [("    for rel in (cfg['phase1_run_dir'], cfg['phase2_run_dir'], os.path.relpath(plan2_dir, root), os.path.relpath(meta_dir, root)):",
       "    for rel in (os.path.relpath(meta_dir, root),):")]),
    ('runner_record_overwritten', RUN, ['runner_refuses_a_second_run_and_never_overwrites_the_record'],
     [("    with open(path, 'x') as f:                       # never overwritten", "    with open(path, 'w') as f:")]),
    ('runner_reuses_existing_dirs', RUN, ['runner_refuses_existing_run_or_output_dirs'],
     [("    if any(os.path.exists(x) for x in (p1, p2, out2, out3)):", "    if False:")]),
    ('runner_record_after_a_phase1_refusal', RUN, ['runner_phase1_refusal_leaves_no_record'],
     [("    if r.returncode in (2, 3) and not os.path.exists(p1):", "    if False:")]),
    ('runner_gated_stage_exits_0', RUN, ['runner_gated_stage_writes_record_and_exits_1'],
     [("        code = 1                                      # exit 0 only when the metadata stage is accepted", "        code = 0")]),
]


def run_one(pdir, work, name, target, intended, edits):
    mdir = os.path.join(work, name, 'tools')
    os.makedirs(mdir)
    srcs = {f: open(os.path.join(pdir, f)).read() for f in (CAP, RUN)}
    for old, new in edits:
        if srcs[target].count(old) != 1:
            raise SystemExit('mutation anchor not unique: ' + name)
        srcs[target] = srcs[target].replace(old, new)
    for f, s in srcs.items():
        open(os.path.join(mdir, f), 'w').write(s)
    res_path = os.path.join(work, name, 'res.json')
    p = subprocess.run([sys.executable, '-B', '-I', os.path.join(pdir, 'test_capture_008m.py'), '--capture-dir', mdir, '--protocol-dir', pdir,
                        '--work', os.path.join(work, name, 'work'), '--out', res_path], capture_output=True, text=True, timeout=1800)
    if p.returncode == 0:
        r = json.load(open(res_path))
        failed = sorted(k for k, v in r['checks'].items() if not v)
    else:
        failed = ['TEST_HARNESS_ERROR: ' + (p.stderr.strip().splitlines() or ['(no stderr)'])[-1][:200]]
    return name, {'target': target, 'mutation': [{'old': o, 'new': n} for o, n in edits] or None, 'intended': intended,
                  'mutated_sha256': hashlib.sha256(srcs[target].encode()).hexdigest() if target else None, 'failed_checks': failed,
                  'caught_by': None if not edits else ('harness_error' if failed and failed[0].startswith('TEST_HARNESS_ERROR') else
                                                       'failed_checks' if failed else None),
                  'caught_by_intended_check': bool(set(intended) & set(failed)) if edits else None}


def main():
    args = dict(zip(sys.argv[1::2], sys.argv[2::2]))
    pdir, work, out = args['--protocol-dir'], args['--work'], args['--out']
    jobs = int(args.get('--jobs', '2'))
    os.makedirs(work)
    results = dict([run_one(pdir, work, 'unmutated', None, [], [])])         # alone first, so its timing checks run unloaded
    with concurrent.futures.ThreadPoolExecutor(max_workers=jobs) as ex:
        for name, r in ex.map(lambda m: run_one(pdir, work, *m), MUTANTS):
            results[name] = r
    names = [m[0] for m in MUTANTS]
    ok = results['unmutated']['failed_checks'] == [] and all(results[n]['failed_checks'] for n in names)
    res = {'what': 'Protocol 008-M v1.4 sensitivity of test_capture_008m.py: seeded mutants of capture_008m.py and run_008m_v14.py',
           'runtime': {'python': platform.python_version(), 'system': platform.system(), 'machine': platform.machine()},
           'capture_sha256': hashlib.sha256(open(os.path.join(pdir, CAP), 'rb').read()).hexdigest(),
           'runner_sha256': hashlib.sha256(open(os.path.join(pdir, RUN), 'rb').read()).hexdigest(),
           'results': results, 'every_mutant_caught': ok,
           'caught_by_failed_checks': sum(1 for n in names if results[n]['caught_by'] == 'failed_checks'),
           'caught_by_harness_error': sum(1 for n in names if results[n]['caught_by'] == 'harness_error'),
           'caught_by_an_intended_check': sum(1 for n in names if results[n]['caught_by_intended_check'])}
    open(out, 'w').write(json.dumps(res, indent=2, sort_keys=True) + '\n')
    print(json.dumps({'every_mutant_caught': ok, 'unmutated_failed': results['unmutated']['failed_checks'],
                      'not_caught_by_intended': [n for n in names if not results[n]['caught_by_intended_check']],
                      'harness_errors': [n for n in names if results[n]['caught_by'] == 'harness_error'],
                      'caught': {n: len(results[n]['failed_checks']) for n in names}}))


if __name__ == '__main__':
    main()
