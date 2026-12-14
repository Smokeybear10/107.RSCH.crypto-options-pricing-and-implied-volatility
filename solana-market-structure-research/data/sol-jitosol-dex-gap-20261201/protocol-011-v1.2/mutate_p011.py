#!/usr/bin/env python3
"""Mutation sensitivity for protocol 011 v1.2. usage:
  python3 -B -I mutate_p011.py --protocol-dir DIR --work NEW_DIR --out NEW.json [--jobs 2]
Each mutant changes one anchored text (which must occur exactly once) in p011.py or capture_011.py of a copy of DIR; a capture
mutant also re-pins the capture sha256 inside the copy's p011.py, so custody alone cannot catch it. The mutant is caught when
test_p011.py (run with --fail-fast 1) exits non-zero or reports a failed check. The record names the sha256 of every input and confirms they did not
change during the run."""
import concurrent.futures
import hashlib
import json
import os
import shutil
import subprocess
import sys

FILES = ('p011.py', 'capture_011.py', 'test_p011.py', 'mutate_p011.py', 'protocol-011-v1.2-inputs.json', 'capture-plan-011.json')
P, C = 'p011.py', 'capture_011.py'
MUTANTS = [
    ('theta_sign', P, "sig = r is not None and M[t] <= r * (1.0 - theta)", "sig = r is not None and M[t] <= r * (1.0 + theta)"),
    ('theta_strict', P, "sig = r is not None and M[t] <= r * (1.0 - theta)", "sig = r is not None and M[t] < r * (1.0 - theta)"),
    ('p_threshold_strict', P, "sig = r is not None and M[t] >= r * (1.0 + theta)", "sig = r is not None and M[t] > r * (1.0 + theta)"),
    ('p_signal_uses_lo', P, "            r = fair.hi(T)\n            sig", "            r = fair.lo(T)\n            sig"),
    ('d_signal_uses_hi', P, "            r = fair.lo(T)\n            sig", "            r = fair.hi(T)\n            sig"),
    ('entry_same_hour', P, "for k in range(wait_from, wait_from + ENTRY_WAIT_MAX):", "for k in range(wait_from - 1, wait_from + ENTRY_WAIT_MAX):"),
    ('entry_wait_7', P, "ENTRY_WAIT_MAX = 6 ", "ENTRY_WAIT_MAX = 7 "),
    ('entry_after_window', P, "if u < T1 and u in M:", "if u in M:"),
    ('lock_short', P, "free = e + lock + HOUR", "free = e + lock"),
    ('cool_p_12h', P, "COOL_P = 24 * HOUR", "COOL_P = 12 * HOUR"),
    ('withdraw_fee_ignored', P, "g = re_ * (1.0 - WITHDRAW_FEE) / (M[e] * (1.0 + cost)) - 1.0", "g = re_ / (M[e] * (1.0 + cost)) - 1.0"),
    ('cost_ignored_d', P, "g = re_ * (1.0 - WITHDRAW_FEE) / (M[e] * (1.0 + cost)) - 1.0", "g = re_ * (1.0 - WITHDRAW_FEE) / M[e] - 1.0"),
    ('cost_ignored_p', P, "g = M[e] * (1.0 - cost) * (1.0 - DEPOSIT_FEE) / re_ - 1.0", "g = M[e] * (1.0 - DEPOSIT_FEE) / re_ - 1.0"),
    ('d_value_uses_hi', P, "            re_ = fair.lo(Te)", "            re_ = fair.hi(Te)"),
    ('p_value_uses_lo', P, "            re_ = fair.hi(Te)", "            re_ = fair.lo(Te)"),
    ('fair_lookahead', P, "        T = t + HOUR\n        if leg == 'D':", "        T = t + 2 * HOUR\n        if leg == 'D':"),
    ('median_to_mean', P, "elif len(cs) >= 3:\n            out[t] = median(cs)", "elif len(cs) >= 3:\n            out[t] = mean(cs)"),
    ('fair_stale_96h', P, "FAIR_STALE = 48 * HOUR", "FAIR_STALE = 96 * HOUR"),
    ('fair_lo_bisect', P, "i = bisect_right(self.t, T) - 1", "i = bisect_left(self.t, T) - 1"),
    ('fair_hi_bisect', P, "i = bisect_left(self.t, T)\n", "i = bisect_right(self.t, T)\n"),
    ('bench_flipped', P, "bench = fair.hi(T1) / fair.lo(T0)", "bench = fair.lo(T0) / fair.hi(T1)"),
    ('bench_ignored', P, "return annualize(mult / bench if leg == 'D' else mult)", "return annualize(mult)"),
    ('annualize_days', P, "math.log(mult) * 365.0 / WINDOW_DAYS", "math.log(mult) * 365.0 / 150.0"),
    ('hurdle_half', P, "HURDLE = 0.01 ", "HURDLE = 0.005 "),
    ('n_min_10', P, "N_MIN = 15", "N_MIN = 10"),
    ('c3_or', P, "math.fsum(h1) > 0 and math.fsum(h2) > 0", "math.fsum(h1) > 0 or math.fsum(h2) > 0"),
    ('half_third', P, "T_HALF = T0 + (T1 - T0) // 2", "T_HALF = T0 + (T1 - T0) // 3"),
    ('top_drop_2', P, "TOP_DROP = 3", "TOP_DROP = 2"),
    ('boot_seed', P, "BOOT_SEED = 20261201", "BOOT_SEED = 20261202"),
    ('boot_quantile', P, "    return ms[int(math.floor(0.025 * (BOOT_REPS - 1) + 0.5))]", "    return ms[int(math.floor(0.05 * (BOOT_REPS - 1) + 0.5))]"),
    ('decide_few_swapped', P, "if rest else 'NOT SUPPORTED'", "if not rest else 'NOT SUPPORTED'"),
    ('decide_c2_only', P, "    if all(C.values()):\n        return 'SUPPORTED", "    if C['C2']:\n        return 'SUPPORTED"),
    ('c5_base_costs', P, "'C5': ex_s >= 0", "'C5': ex >= 0"),
    ('stress_equals_base', P, "COST_STRESS = 0.0025", "COST_STRESS = 0.0010"),
    ('c2_mean_only', P, "'C2': bool(n >= 2 and mean(g) > 0 and lo is not None and lo > 0)", "'C2': bool(n >= 2 and mean(g) > 0)"),
    ('c6_keeps_top', P, "top = sorted(g, reverse=True)[TOP_DROP:]", "top = sorted(g)[TOP_DROP:]"),
    ('coverage_gate', P, "COVERAGE_MIN = 0.95", "COVERAGE_MIN = 0.75"),
    ('orientation_gate', P, "POOL_ORIENT_MAX = 0.02 ", "POOL_ORIENT_MAX = 0.5 "),
    ('agreement_gate', P, "POOL_AGREE_MAX = 0.0020", "POOL_AGREE_MAX = 0.0100"),
    ('pool_orient_ignored', P, "if orient is None or orient > POOL_ORIENT_MAX:", "if False:"),
    ('pool_agree_ignored', P, "elif agree > POOL_AGREE_MAX:", "elif False:"),
    ('agree_min_hours_1', P, "AGREE_MIN_HOURS = 100", "AGREE_MIN_HOURS = 1"),
    ('close_min_0_2', P, "CLOSE_MIN, CLOSE_MAX = 0.5, 3.0", "CLOSE_MIN, CLOSE_MAX = 0.2, 3.0"),
    ('record_tool_hash_unchecked', P, "tools.get(CAPTURE_TOOL) != CAPTURE_SHA256 or ", ""),
    ('fee_adjust_ignored_d', P, "c * (1.0 + 2.0 * f) if leg == 'D'", "c if leg == 'D'"),
    ('fee_adjust_ignored_p', P, "else c * (1.0 - 2.0 * f))", "else c)"),
    ('two_pool_median', P, "out[t] = max(cs) if leg == 'D' else min(cs)", "out[t] = median(cs)"),
    ('two_pool_favourable', P, "out[t] = max(cs) if leg == 'D' else min(cs)", "out[t] = min(cs) if leg == 'D' else max(cs)"),
    ('active_min_0', P, "ACTIVE_MIN = 0.50", "ACTIVE_MIN = 0.0"),
    ('used_pools_all', P, "    used = [k for k in range(len(pools)) if len(candles[k]) >= ACTIVE_MIN * WINDOW_HOURS]", "    used = list(range(len(pools)))"),
    ('coverage_all_pools', P, "hours = set(t for k in used for t in candles[k])", "hours = set(t for k in range(len(pools)) for t in candles[k])"),
    ('dup_volume_compared', P, "if out[t][0] != c:", "if out[t] != (c, v):"),
    ('decide_few_rule_old', P, "rest = all(v for k, v in C.items() if k != 'C1')", "rest = C['C4']"),
    ('lock_param_ignored', P, "free = e + lock + HOUR", "free = e + LOCK + HOUR"),
    ('halves_by_signal', P, "h1 = [x['g'] for x in trades if x['entry'] < T_HALF]\n    h2 = [x['g'] for x in trades if x['entry'] >= T_HALF]",
     "h1 = [x['g'] for x in trades if x['signal'] < T_HALF]\n    h2 = [x['g'] for x in trades if x['signal'] >= T_HALF]"),
    ('fees_unchecked', P, "all(num(f) is not None and 0.0 <= num(f) <= FEE_MAX for f in fees)", "True"),
    ('kobe_drop_gate', P, "if y < x * (1.0 - RATIO_DROP_MAX):", "if False:"),
    ('kobe_range_unchecked', P, "if v is None or not RATIO_MIN <= v <= RATIO_MAX:", "if v is None:"),
    ('kobe_dup_ignored', P, "if t in obs and obs[t] != v:", "if False:"),
    ('kobe_unreadable_date_ignored', P, "problems.append('%s: entry %d has no readable date' % (rid, j))", "pass"),
    ('gt_dup_ignored', P, "if out[t][0] != c:", "if False:"),
    ('gt_meta_ignored', P, "if toks != {JITOSOL, WSOL}:", "if False:"),
    ('gt_close_range_ignored', P, "if not CLOSE_MIN <= c <= CLOSE_MAX:", "if False:"),
    ('gt_zero_volume_kept', P, "            if v == 0:\n                continue", "            if v < 0:\n                continue"),
    ('gt_window_early', P, "if not T0 <= t < T1:", "if not T0 - HOUR <= t < T1:"),
    ('gt_offhour_accepted', P, "t != int(t) or int(t) % HOUR or v < 0", "t != int(t) or v < 0"),
    ('gt_not_json_ignored', P, "            problems.append('%s: body is not JSON' % rid)\n            continue\n        try:\n            rows", "            continue\n        try:\n            rows"),
    ('not_retrieved_ignored', P, "if q['host'] == 'gt' and q['id'] not in bodies:", "if False:"),
    ('not_retrieved_fair_ignored', P, "if q['host'] != 'gt' and q['id'] not in bodies:", "if False:"),
    ('non200_accepted', P, "if r.get('status') == 200 and not r.get('error'):", "if not r.get('error'):"),
    ('fair_missing_ignored', P, "    if no_fair:\n        problems.append", "    if False:\n        problems.append"),
    ('record_pin_ignored', P, "if rsha != record_pin:", "if False:"),
    ('list_pin_ignored', P, "if list_sha != list_pin:", "if False:"),
    ('files_on_disk_ignored', P, "if set(listed) != on_disk:", "if False:"),
    ('receipt_plan_ignored', P, "r.get('request_body_sha256') != (sha_bytes(bb) if bb is not None else None):\n            problems.append('receipt %d does not match the plan' % i)",
     "False:\n            problems.append('receipt %d does not match the plan' % i)"),
    ('body_sha_ignored', P, "if not os.path.isfile(p) or sha_file(p) != r.get('sha256'):", "if not os.path.isfile(p):"),
    ('stopped_ignored', P, "if not isinstance(stopped, dict) or stopped.get('reads') != len(recs):", "if False:"),
    ('plan_not_reproduced_ignored', P, "canonical(plan) != canonical(make_plan(pools))", "False"),
    ('page_ends', P, "T0 + 1000 * HOUR - 1)", "T0 + 900 * HOUR - 1)"),
    ('kobe_windows_11', P, "for k in range(12))", "for k in range(11))"),
    # v1.1: the level of the fair value
    ('chain_level_ignored', P, "if not -CHAIN_BELOW_MAX <= dev <= CHAIN_ABOVE_MAX:", "if False:"),
    ('chain_above_8bp', P, "CHAIN_ABOVE_MAX = 7e-4 ", "CHAIN_ABOVE_MAX = 8e-4 "),
    ('chain_below_2bp', P, "CHAIN_BELOW_MAX = 1e-4 ", "CHAIN_BELOW_MAX = 2e-4 "),
    ('chain_unreadable_ignored', P, "chain = parse_chain(bodies[CHAIN_ID], problems)", "chain = parse_chain(bodies[CHAIN_ID], [])"),
    ('chain_rate_inverted', P, "r = lamports / supply if supply else None", "r = supply / lamports if supply else None"),
    ('chain_wrong_offset', P, "struct.unpack_from('<QQ', raw, 258)", "struct.unpack_from('<QQ', raw, 250)"),
    ('chain_owner_ignored', P, "if owner != STAKE_POOL_PROGRAM or enc", "if enc"),
    ('chain_type_ignored', P, "or raw[0] != 1 or", "or"),
    ('chain_mint_ignored', P, " or b58(raw[162:194]) != JITOSOL:", ":"),
    ('chain_range_ignored', P, "if r is None or not RATIO_MIN <= r <= RATIO_MAX:", "if r is None:"),
    ('chain_no_snapshot_ignored', P, "problems.append('kobe: no snapshot in the 48 h before the chain read')", "pass"),
    ('rise_ignored', P, "if g is None or not RISE_MIN <= g <= RISE_MAX:", "if False:"),
    ('rise_gap_ignored', P, "if g is None or not RISE_MIN <= g <= RISE_MAX:", "if g is not None and not RISE_MIN <= g <= RISE_MAX:"),
    ('rise_min_0', P, "RISE_MIN, RISE_MAX = 2e-4, 20e-4", "RISE_MIN, RISE_MAX = 0.0, 20e-4"),
    ('rise_max_25', P, "RISE_MIN, RISE_MAX = 2e-4, 20e-4", "RISE_MIN, RISE_MAX = 2e-4, 25e-4"),
    ('rise_window_only', P, "if at is None or t + WEEK > at:", "if at is None or t + WEEK > T1:"),
    # v1.1: hours with a price
    ('lone_pool_price', P, "POOLS_HOUR_MIN = 2 ", "POOLS_HOUR_MIN = 1 "),
    ('lone_pool_price_legs', P, "        if len(cs) < POOLS_HOUR_MIN:\n            continue\n", ""),
    ('lone_pool_raw_median', P, " if len(cs) >= POOLS_HOUR_MIN}", "}"),
    ('priced_min_78', P, "PRICED_MIN = 0.80", "PRICED_MIN = 0.78"),
    ('priced_ignored', P, "if pcov < PRICED_MIN:", "if False:"),
    ('week_priced_min_45', P, "WEEK_PRICED_MIN = 0.50", "WEEK_PRICED_MIN = 0.45"),
    ('week_priced_ignored', P, "if weeks[-1] < WEEK_PRICED_MIN:", "if False:"),
    ('last_week_7_days', P, "/ float(len(block))", "/ 168.0"),
    # v1.1: the deadline
    ('late_record_accepted', P, "if rec_t is None or rec_t >= CAPTURE_BY:", "if False:"),
    ('late_receipt_accepted', P, "if done is None or done >= CAPTURE_BY:", "if done is None:"),
    ('receipt_time_unreadable_accepted', P, "if done is None or done >= CAPTURE_BY:", "if done is not None and done >= CAPTURE_BY:"),
    ('deadline_moved', P, "CAPTURE_BY = 1797552000 ", "CAPTURE_BY = 1797638400 "),
    # v1.1: survivors of the review of v1.0
    ('active_min_49', P, "ACTIVE_MIN = 0.50", "ACTIVE_MIN = 0.49"),
    ('agree_max_23bp', P, "POOL_AGREE_MAX = 0.0020", "POOL_AGREE_MAX = 0.0023"),
    ('orient_max_2_1pct', P, "POOL_ORIENT_MAX = 0.02 ", "POOL_ORIENT_MAX = 0.021 "),
    ('coverage_min_94', P, "COVERAGE_MIN = 0.95", "COVERAGE_MIN = 0.94"),
    ('agree_with_unused_pools', P, "for j in used if j != k and t in candles[j]", "for j in range(len(pools)) if j != k and t in candles[j]"),
    ('inputs_list_unchecked', P, "if not os.path.isfile(p) or entries.get(nm) != sha_file(p):", "if not os.path.isfile(p):"),
    ('listed_capture_unchecked', P, "if entries.get(CAPTURE_TOOL) != CAPTURE_SHA256:", "if False:"),
    ('record_list_sha_unchecked', P, "if rec.get('sha256_list') != list_sha:", "if False:"),
    ('record_file_hash_unchecked', P, "if not isinstance(h, str) or not os.path.isfile(q) or sha_file(q) != h:", "if not isinstance(h, str) or not os.path.isfile(q):"),
    ('receipt_index_unchecked', P, "if r.get('index') != i or i >= len(reqs):", "if i >= len(reqs):"),
    ('bench_missing_ignored', P, "if fair.lo(T0) is None or fair.hi(T1) is None:", "if False:"),
    ('desc_week_3d', P, "weeks.setdefault((x['entry'] - T0) // WEEK, [])", "weeks.setdefault((x['entry'] - T0) // (3 * DAY), [])"),
    ('desc_cost_0_is_base', P, "simulate(leg, M, fair, THETA, 0.0)[0]", "simulate(leg, M, fair, THETA, COST)[0]"),
    ('cap_self_hash_ignored', C, "if listed.get('capture_011.py') != sha_file(os.path.abspath(__file__)):", "if False:"),
    ('cap_sighup_unhandled', C, "('SIGINT', 'SIGTERM', 'SIGHUP')", "('SIGINT', 'SIGTERM')"),
    # v1.1: the capture tool
    ('cap_short_body_accepted', C, "if st == 200 and want.isdigit() and int(want) != len(data)", "if False"),
    ('cap_rpc_error_accepted', C, "if host == 'rpc' and not (", "if False and not ("),
    ('cap_rpc_error_not_retried', C, " or err in ('RPC_ERROR', 'NOT_JSON')) and", " or err == 'NOT_JSON') and"),
    ('cap_rpc_check_every_host', C, "if host == 'rpc' and not (", "if not ("),
    # v1.2: unusable HTTP 200 answers (review of v1.1, N3)
    ('cap_not_json_accepted', C, "        return 'NOT_JSON'", "        return None"),
    ('cap_not_json_not_retried', C, " or err in ('RPC_ERROR', 'NOT_JSON')) and", " or err == 'RPC_ERROR') and"),
    ('cap_rpc_null_accepted', C, "\n                              and d['result'].get('value') is not None)", ")"),
    ('cap_answer_not_checked', C, "                if st == 200 and err is None:\n                    err = bad_answer(h, data)\n", ""),
    # v1.2: the pre-check before the first DEX request
    ('cap_precheck_not_run', C, "st = run(cap, plan, pm.body_bytes, pre)", "st = run(cap, plan, pm.body_bytes)"),
    ('cap_precheck_ignored', C, "                if pre_problems:\n                    reason = 'PRECHECK_FAILED'", "                if False:\n                    reason = 'PRECHECK_FAILED'"),
    ('cap_precheck_after_dex', C, "and pre == 'NOT_RUN' and rq['host'] == 'gt':", "and pre == 'NOT_RUN' and rq['id'] == 'gt-pool1-page1':"),
    ('cap_precheck_exit_3', C, "            return 4\n", "            return 3\n"),
    ('cap_precheck_all_answers', C, "            if ok:\n                got[rq['id']], when[rq['id']] = data, rec['finished_utc']", "            if True:\n                got[rq['id']], when[rq['id']] = data, rec['finished_utc']"),
    ('cap_precheck_times_dropped', C, "return pm.precheck(got, plan, {k: pm.parse_iso(v) for k, v in when.items()})", "return pm.precheck(got, plan, {})"),
    ('precheck_empty', P, "    problems = []\n    gate_fair(bodies, plan, times, problems)\n    return problems", "    return []"),
    # v1.2: one missing Kobe snapshot in the rise check (review of v1.1, F1)
    ('rise_stale_48h', P, "RISE_STALE = 49 * HOUR ", "RISE_STALE = 48 * HOUR "),
    ('rise_stale_50h', P, "RISE_STALE = 49 * HOUR ", "RISE_STALE = 50 * HOUR "),
    ('rise_stale_unused', P, "w = fair.lo(t + WEEK, RISE_STALE)", "w = fair.lo(t + WEEK)"),
    ('fair_lo_stale_param_ignored', P, "if i < 0 or T - self.t[i] > stale:", "if i < 0 or T - self.t[i] > FAIR_STALE:"),
    ('window_start_moved', P, "T0 = 1782864000 ", "T0 = 1782950400 "),
    ('cap_late_start_allowed', C, "if WALL().timestamp() >= pm.parse_iso(plan['start_by']):", "if False:"),
    ('canonical_unrounded', P, "res['results_canonical_sha256'] = sha_bytes(canonical(round_floats(res)).encode())", "res['results_canonical_sha256'] = sha_bytes(canonical(res).encode())"),
    ('cap_no_spacing', C, "w = spacing[h] - (CLOCK() - last[h])", "w = 0"),
    ('cap_no_retry', C, "if retryable and len(attempts) <= lim['retries_per_request']", "if False and len(attempts) <= lim['retries_per_request']"),
    ('cap_record_omits_raw', C, "if rel != RECORD and not ignored(fn):\n                files[rel]", "if rel != RECORD and not ignored(fn) and 'raw' not in rel:\n                files[rel]"),
    ('cap_preflight_ignored', C, "if any(v is not None for v in pf.values()):", "if False:"),
    ('cap_list_ignored', C, "    if bad:\n", "    if False:\n"),
    ('cap_plan_check_ignored', C, "if pm.canonical(plan) != pm.canonical(pm.make_plan(inputs['pools'])):", "if False:"),
    ('cap_exists_ignored', C, "    if os.path.exists(cap):\n", "    if False:\n"),
    ('cap_exit_always_0', C, "return 0 if st['reason'] == 'COMPLETED' and st['ok'] == len(plan['requests']) else 3", "return 0"),
    ('cap_body_not_saved', C, "                f.write(data)", "                f.write(b'')"),
    ('cap_receipt_url', C, "'url': rq['url'],", "'url': rq['url'] + ' ',"),
    ('cap_stopped_reads', C, "n = sum(1 for ln in open(rpath, encoding='utf-8') if ln.strip())", "n = 0"),
    ('cap_redirects_followed', C, "opener = urllib.request.build_opener(_NoRedirect)", "opener = urllib.request.build_opener()"),
    ('cap_preflight_refusal_ignored', C, "if b' 200' not in resp.split(b'\\r\\n')[0]:", "if False:"),
    ('cap_retry_budget_ignored', C, " and retries < lim['retries_total']:", ":"),
    ('cap_retries_per_request_10', C, "len(attempts) <= lim['retries_per_request'] and", "len(attempts) <= 10 and"),
    ('cap_spacing_half', C, "w = spacing[h] - (CLOCK() - last[h])", "w = spacing[h] / 2 - (CLOCK() - last[h])"),
    ('cap_body_too_large_retried', C, " and err != 'BODY_TOO_LARGE'", ""),
    ('cap_time_cap_ignored', C, "if CLOCK() - t0 > lim['seconds']:", "if False:"),
    ('cap_byte_cap_ignored', C, "if total > lim['total_bytes']:", "if False:"),
    ('cap_consecutive_stop_ignored', C, "if consec >= lim['consecutive_failures_stop']:", "if False:"),
    ('cap_interrupt_recorded_as_completed', C, "        reason = 'INTERRUPTED'\n        raise", "        reason = 'COMPLETED'\n        raise"),
    ('cap_exit_3_on_interrupt_removed', C, "    except KeyboardInterrupt:          # SIGINT", "    except ZeroDivisionError:          # SIGINT"),
    ('cap_retry_wait_floor', C, "return min(max(v, lim['retry_wait_s']), lim['retry_after_max_s'])", "return min(v, lim['retry_after_max_s'])"),
]


EXCLUDED = {
    'pools_used_min_1': "the 'at least 2 used pools' check is redundant with the per-pool shared-hours check (a single used pool "
                        "shares no hours), so relaxing it alone changes no outcome (kept as defence in depth)",
    'cap_body_not_fsynced_dir': "folder fsync after the rename has no observable effect without a power loss, which no fixture can "
                                "simulate (kept; reviewed by reading)",
    'own_sha_ignored': "p011.py's own-hash check against the list is redundant with the capture record's tools check: both compare the "
                       "running file, so removing either one alone changes no outcome (kept as defence in depth, not a mutant)",
}


def sha(p):
    return hashlib.sha256(open(p, 'rb').read()).hexdigest()


def run_one(m, src, work):
    name, fn, old, new = m
    d = os.path.join(work, name)
    os.makedirs(d)
    for f in FILES:
        if os.path.exists(os.path.join(src, f)):
            shutil.copyfile(os.path.join(src, f), os.path.join(d, f))
    t = open(os.path.join(d, fn)).read()
    if t.count(old) != 1:
        return {'name': name, 'file': fn, 'kind': 'capture' if fn == C else 'p011', 'status': 'ANCHOR_NOT_UNIQUE (%d)' % t.count(old), 'caught': False}
    open(os.path.join(d, fn), 'w').write(t.replace(old, new))
    if fn == C:
        old_sha, new_sha = sha(os.path.join(src, C)), sha(os.path.join(d, C))
        pt = open(os.path.join(d, P)).read()
        assert pt.count(old_sha) == 1
        open(os.path.join(d, P), 'w').write(pt.replace(old_sha, new_sha))
    out = os.path.join(work, name + '.json')
    try:
        r = subprocess.run([sys.executable, '-B', '-I', os.path.join(d, 'test_p011.py'), '--protocol-dir', d, '--work',
                            os.path.join(work, name + '-w'), '--out', out, '--fail-fast', '1'], capture_output=True, text=True, timeout=900)
        code = r.returncode
        tail = (r.stdout + r.stderr)[-300:]
    except subprocess.TimeoutExpired:
        code, tail = 'TIMEOUT', ''
    rep = json.load(open(out)) if os.path.isfile(out) else None
    caught = code != 0 or (rep is not None and not rep['all_pass'])
    first = (rep['failed'][:2] if rep else tail[-200:])
    shutil.rmtree(os.path.join(work, name + '-w'), ignore_errors=True)
    shutil.rmtree(d, ignore_errors=True)
    return {'name': name, 'file': fn, 'kind': 'capture' if fn == C else 'p011', 'status': 'ran', 'exit': code, 'caught': caught,
            'first_failures': first}


def main(argv):
    a = argv[1:]
    opts = dict(zip(a[0::2], a[1::2]))
    src, work, outp = opts['--protocol-dir'], opts['--work'], opts['--out']
    jobs = int(opts.get('--jobs', '2'))
    os.makedirs(work, exist_ok=False)
    before = {f: sha(os.path.join(src, f)) for f in FILES if os.path.exists(os.path.join(src, f))}
    names = [m[0] for m in MUTANTS]
    assert len(set(names)) == len(names)
    with concurrent.futures.ThreadPoolExecutor(jobs) as ex:
        results = list(ex.map(lambda m: run_one(m, src, work), MUTANTS))
    after = {f: sha(os.path.join(src, f)) for f in FILES if os.path.exists(os.path.join(src, f))}
    surv = [r['name'] for r in results if not r['caught']]
    rec = {'mutants': len(results), 'caught': len(results) - len(surv), 'survivors': surv, 'results': results, 'excluded': EXCLUDED,
           'inputs_sha256': before, 'inputs_unchanged_during_run': before == after,
           'runtime': {'python': sys.version.split()[0], 'platform': sys.platform}}
    with open(outp, 'x') as f:
        f.write(json.dumps(rec, indent=1, sort_keys=True) + '\n')
    print(json.dumps({'mutants': rec['mutants'], 'caught': rec['caught'], 'survivors': surv}))
    return 0 if not surv else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv))
