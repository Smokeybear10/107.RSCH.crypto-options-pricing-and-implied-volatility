#!/usr/bin/env python3
"""Mutation sensitivity for protocol 009 v1.6: each mutant changes one rule of p009.py or capture_009.py; the frozen fixtures
(test_p009.py) must fail at least one check (or the harness must error) for every mutant.

usage: python -B -I mutate_p009.py --protocol-dir PDIR --work NEW_WORK_DIR --out RESULTS.json [--jobs N]
p009 mutants run the unit tests, then the fixture worlds in groups, and stop at the first failed check; capture mutants run
the capture-tool, loopback HTTP and signal tests. --jobs N scores N mutants at a time in separate processes (default 1); the
results are the same and in the same order. The deterministic price generator is memoized per process (speed only).
Standard library only.
"""
import concurrent.futures
import contextlib
import hashlib
import importlib.util
import io
import json
import multiprocessing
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
    ('liq_open_breach_removed', "            if M < mm * Q * Pp:\n                Pl = Pp\n", "            if False:\n                Pl = Pp\n"),
    ('cash_ignored', "            cm *= 1.0 + cash[d]", "            cm *= 1.0"),
    ('cash_lag_removed', "CASH_PUBLICATION_LAG = DAY", "CASH_PUBLICATION_LAG = 0"),
    ('bootstrap_block_3', "BOOT_REPS, BOOT_SEED, BOOT_BLOCK = 10000, 9009, 6", "BOOT_REPS, BOOT_SEED, BOOT_BLOCK = 10000, 9009, 3"),
    ('hurdle_zero', "HURDLE_ANNUAL = 0.02", "HURDLE_ANNUAL = 0.0"),
    ('drawdown_inverted', "S['max_drawdown_daily'] >= MAXDD_MIN", "S['max_drawdown_daily'] <= MAXDD_MIN"),
    ('c6_threshold_minus_50pct', "MAXDD_MIN = -0.10", "MAXDD_MIN = -0.50"),
    ('c1_upper_bound', "S['mean_x'] > 0 and S['ci_x']['lo95'] > 0", "S['mean_x'] > 0 and S['ci_x']['hi95'] > 0"),
    ('c3_or', "S['mean_x_half1'] > 0 and S['mean_x_half2'] > 0", "S['mean_x_half1'] > 0 or S['mean_x_half2'] > 0"),
    ('c4_always_true', "         'C4_stress_costs_S3': S3['mean_x'] > 0,", "         'C4_stress_costs_S3': True,"),
    ('c7_always_true', "S['mean_x_without_top3'] is not None and S['mean_x_without_top3'] > 0}", "True}"),
    ('c8_forced_true', "U['annualized_mean_x'] >= HURDLE_ANNUAL and U['components_over_capital']['funding'] >= 0", "True"),
    ('c8_funding_part_dropped', " and U['components_over_capital']['funding'] >= 0", ""),
    ('c9_forced_true', "I['annualized_mean_x'] >= 0 and I['liquidations'] == 0", "True"),
    ('precedence_us_first', "    if any(v is False for v in C.values()):\n        return 'NOT SUPPORTED'\n    if any(v is None for v in C.values()):\n        parts = []",
     "    if any(v is False for v in C.values()) and not any(v is None for v in C.values()):\n        return 'NOT SUPPORTED'\n    if any(v is None for v in C.values()):\n        parts = []"),
    ('us_coverage_080', "US_COVERAGE_MIN = 0.90", "US_COVERAGE_MIN = 0.80"),
    ('us_bad_frac_10pct', "US_BAD_MAX_FRAC = 0.01", "US_BAD_MAX_FRAC = 0.10"),
    ('funding_at_t_end', "        if t < t_end and t in fund and Q > 0:", "        if t in fund and Q > 0:"),
    ('plan2_last_date_dropped', "    while t is not None and t <= day_key(d1):", "    while t is not None and t < day_key(d1):"),
    ('plan2_last_ignored', "    d1 = min(sel['last'] or p2['session_date_last'], p2['session_date_last'])", "    d1 = p2['session_date_last']"),
    ('plan2_no_floor', "    d0 = max(sel['first'], p2['session_date_first_min'])", "    d0 = sel['first']"),
    ('us_buffer_zero', "US_START_BUFFER_DAYS = 2", "US_START_BUFFER_DAYS = 0"),
    ('contract_size_unchecked', "        if num(ins.get('contract_size')) != CONTRACT_SOL:\n            continue\n", ""),
    ('cde_offhour_accepted', "if e.get('symbol') != symbol or abs(t - hb) > 60 or r is None", "if e.get('symbol') != symbol or r is None"),
    ('cde_dup_ignored', "            if hb in ev and ev[hb] != r:\n                problems.append('cde: conflicting duplicate at %s' % iso_t(hb))\n                continue\n", ""),
    ('premium_beta_band_wide', "PREM_CORR_MIN, PREM_BETA_BAND = 0.5, (0.5, 2.0)", "PREM_CORR_MIN, PREM_BETA_BAND = 0.5, (-1000.0, 1000.0)"),
    ('premium_beta_band_13', "PREM_CORR_MIN, PREM_BETA_BAND = 0.5, (0.5, 2.0)", "PREM_CORR_MIN, PREM_BETA_BAND = 0.5, (0.5, 13.0)"),
    ('premium_corr_min_0', "PREM_CORR_MIN, PREM_BETA_BAND = 0.5,", "PREM_CORR_MIN, PREM_BETA_BAND = 0.0,"),
    ('premium_corr_min_099', "PREM_CORR_MIN, PREM_BETA_BAND = 0.5,", "PREM_CORR_MIN, PREM_BETA_BAND = 0.99,"),
    ('premium_no_noise_correction', "                beta = syy / sxy", "                beta = sxy / sxx"),
    ('premium_level_band_wide', "PREM_LEVEL_T_MIN, PREM_RATIO_BAND = 5.0, (0.5, 2.0)", "PREM_LEVEL_T_MIN, PREM_RATIO_BAND = 5.0, (-1000.0, 1000.0)"),
    ('premium_level_never_informative', "PREM_LEVEL_T_MIN, PREM_RATIO_BAND = 5.0,", "PREM_LEVEL_T_MIN, PREM_RATIO_BAND = 1e18,"),
    ('premium_regression_fail_ignored', "        if out['regression_pass'] is False or out['level_pass'] is False:", "        if out['level_pass'] is False:"),
    ('premium_level_fail_ignored', "        if out['regression_pass'] is False or out['level_pass'] is False:", "        if out['regression_pass'] is False:"),
    ('premium_min_days_10', "PREM_MIN_DAYS, PREM_MIN_EVENTS_PER_DAY = 120, 12", "PREM_MIN_DAYS, PREM_MIN_EVENTS_PER_DAY = 10, 12"),
    ('premium_min_events_per_day_1', "PREM_MIN_DAYS, PREM_MIN_EVENTS_PER_DAY = 120, 12", "PREM_MIN_DAYS, PREM_MIN_EVENTS_PER_DAY = 120, 1"),
    ('premium_annual_cap_removed', "    if abs(out['mean_rate_annualized']) > ANNUAL_RATE_MAX:", "    if False:"),
    ('premium_marks_ignored', "                marks[hb] = (fm, sm)", "                marks[hb] = (sm * (1 + 24 * r), sm)"),
    ('ratio_staleness_unchecked', "    if worst > RATIO_STALE_MAX:", "    if False:"),
    ('ratio_drop_unchecked', "        if cur < top * (1 - RATIO_DROP_TOL) and not dropped:", "        if False:"),
    ('ratio_drop_stepwise', "        top = cur if top is None else max(top, cur)\n", "        top = out[-1] if out else cur\n"),
    ('kobe_range_unchecked', "            if v is None or not RATIO_MIN <= v <= RATIO_MAX:", "            if v is None:"),
    ('kobe_window_unfiltered', "            if not lo <= t <= T1:\n                continue\n", ""),
    ('kobe_non200_ignored', "            if b is None:\n                pb.append('%s: not retrieved' % q['id'])\n            else:", "            if b is None:\n                pass\n            else:"),
    ('binance_gap_unchecked', "    if gap_b > FUND_GAP_MAX:", "    if False:"),
    ('binance_window_unfiltered', "            if not T0 < hb < T1:\n                continue\n", ""),
    ('binance_60s_unchecked', "            if abs(s - hb) > 60:\n                problems.append('binance %s line %d: settlement %s is not within 60 s of an hour' % (name, i, iso_t(s)))",
     "            if False:\n                problems.append('binance %s line %d: settlement %s is not within 60 s of an hour' % (name, i, iso_t(s)))"),
    ('kline_checksum_unchecked', "    if want != sha_bytes(zip_body):", "    if False:"),
    ('fill_ignored', "            c = fills.get(t - HOUR)", "            c = None"),
    ('missing_unchecked', "    if missing:\n        problems.append('sol: %d candles missing", "    if False:\n        problems.append('sol: %d candles missing"),
    ('drift_never', "            return abs(Q - J * Rx) / (J * Rx) > dmax", "            return False"),
    ('halves_split', "    h = n // 2", "    h = n // 3"),
    ('top3_wrong_end', "    rest = sorted(x)[:-TOP_DROP] if n > TOP_DROP else []", "    rest = sorted(x)[TOP_DROP:] if n > TOP_DROP else []"),
    ('margin_target_wrong', "        L = E / (1.0 + mt)", "        L = E / (1.0 + ml)"),
    ('cash_staleness_unchecked', "    if worst > CASH_STALE_MAX:", "    if False:"),
    ('fred_fallback_rate', "CASH_FALLBACK_PERCENT = 6.00", "CASH_FALLBACK_PERCENT = 3.00"),
    ('fred_html_not_fallback', "    fallback = fred_body is None or not fred_is_csv(fred_body)", "    fallback = fred_body is None"),
    # v1.2 rules (F1, F3, F7, N1, N5) and the v1.1 reviewer's mutants
    ('phase2_completion_unchecked', "        if not isinstance(st2, dict) or st2.get('reason') != 'COMPLETED':", "        if False:"),
    ('phase2_receipt_count_unchecked', "        if len(ctx['recs2']) != len(pl2['requests']):", "        if False:"),
    ('us_day_rule_removed', "        if thin_days:\n", "        if False:\n"),
    ('us_day_min_hours_11', "US_DAY_MIN_HOURS = 12 ", "US_DAY_MIN_HOURS = 11 "),
    ('us_day_min_hours_13', "US_DAY_MIN_HOURS = 12 ", "US_DAY_MIN_HOURS = 13 "),
    ('us_month_rule_removed', "        if thin:\n", "        if False:\n"),
    ('us_month_cov_070', "US_MONTH_COVERAGE_MIN = 0.80", "US_MONTH_COVERAGE_MIN = 0.70"),
    ('cash_bounds_ignored', "        variants['cash'] = [criteria(prim_lo, us_lo if us['gate']['pass'] else None)]", "        variants['cash'] = [dict(C)]"),
    ('cash_lower_bound_is_fallback', "CASH_LOWER_BOUND_PERCENT = 0.0 ", "CASH_LOWER_BOUND_PERCENT = 5.60 "),
    ('cash_lower_bound_us_uses_fallback', "month_rows(us_sims[k], cash_lo, u0, T1)", "month_rows(us_sims[k], cash, u0, T1)"),
    ('decide_cash_part_dropped', "        if cash_undecided:\n            parts.append(", "        if False:\n            parts.append("),
    ('us_maintenance_35_wrong', "(('maintenance_35', 0.35), ('maintenance_venue_initial',", "(('maintenance_35', 0.25), ('maintenance_venue_initial',"),
    ('venue_margin_ignored', "            us_s['venue_short_initial_margin'] = venue_margin(sel.get('short_initial_margin'))", "            us_s['venue_short_initial_margin'] = None"),
    ('instrument_unreadable_skipped', "(no instrument)')\n            return None, cands", "(no instrument)')\n            continue"),
    ('list_line_hash_unchecked', "        if len(parts) != 2 or not re.match(r'^[0-9a-f]{64}$', parts[0]):", "        if len(parts) != 2:"),
    ('tools_type_unchecked', "    tools = rec.get('tools_sha256') if isinstance(rec.get('tools_sha256'), dict) else {}", "    tools = rec.get('tools_sha256') or {}"),
    ('plan2_requests_unchecked', "            if not isinstance(reqs2, list) or not all(isinstance(q, dict) and {'id', 'method', 'url'} <= set(q) for q in reqs2):",
     "            if False:"),
    ('cde_symbol_unchecked', "if e.get('symbol') != symbol or abs(t - hb) > 60", "if abs(t - hb) > 60"),
    ('cde_rate_cap_removed', "r is None or abs(r) > FUNDING_ABS_MAX:", "r is None:"),
    ('kobe_dup_ignored', "            if t in obs and obs[t] != v:", "            if False:"),
    ('kobe_unreadable_date_ignored', "                problems.append('%s: entry %d has no readable date' % (rid, j))", "                pass"),
    ('binance_dup_ignored', "            if hb in ev and ev[hb] != rate:", "            if False:"),
    ('binance_rate_cap_removed', "iv <= 0 or abs(rate) > FUNDING_ABS_MAX:", "iv <= 0:"),
    ('us_min_months_8', "US_MIN_MONTHS = 9", "US_MIN_MONTHS = 8"),
    ('fund_gap_edges_ignored', "    pts = [t_start] + ts + [t_end]", "    pts = ts if len(ts) > 1 else [t_start, t_end]"),
    ('manifest_name_unchecked', "    if os.path.basename(cfg_path) != INPUTS_NAME or entries.get(INPUTS_NAME) != (sha_file(cfg_path) if os.path.isfile(cfg_path) else None):", "    if False:"),
    ('manifest_hash_unchecked', "    if os.path.basename(cfg_path) != INPUTS_NAME or entries.get(INPUTS_NAME) != (sha_file(cfg_path) if os.path.isfile(cfg_path) else None):", "    if os.path.basename(cfg_path) != INPUTS_NAME:"),
    ('files_sha256_type_unchecked', "    if not isinstance(rec.get('files_sha256'), dict):\n        problems.append('capture record: files_sha256 is not an object')\n", ""),
    ('day_rule_skips_first_day', "        thin_days = [iso_day(d) for d in sorted(dcount) if dcount[d] < US_DAY_MIN_HOURS]", "        thin_days = [iso_day(d) for d in sorted(dcount)[1:] if dcount[d] < US_DAY_MIN_HOURS]"),
    ('day_rule_skips_last_day', "        thin_days = [iso_day(d) for d in sorted(dcount) if dcount[d] < US_DAY_MIN_HOURS]", "        thin_days = [iso_day(d) for d in sorted(dcount)[:-1] if dcount[d] < US_DAY_MIN_HOURS]"),
    ('fill_bounds_ignored', "        variants['fill'] = [criteria(prim, us_fill['low']), criteria(prim, us_fill['high'])]", "        variants['fill'] = []"),
    ('fill_bound_zero', "                    ff.update({t: sgn * A for t in us_missing})", "                    ff.update({t: 0.0 for t in us_missing})"),
    ('fill_high_only', "                for tag, sgn in (('low', -1.0), ('high', 1.0)):", "                for tag, sgn in (('low', 1.0), ('high', 1.0)):"),
    ('decide_fill_part_dropped', "        if fill_undecided:\n            parts.append(", "        if False:\n            parts.append("),
    ('fred_blank_not_missing', "        if f[1] in ('.', ''):\n            continue", "        if f[1] == '.':\n            continue"),
    ('fred_DATE_header_rejected', "    return cells in (['DATE', FRED_SERIES], ['observation_date', FRED_SERIES])", "    return cells in (['observation_date', FRED_SERIES],)"),
    ('premium_level_t_50', "PREM_LEVEL_T_MIN, PREM_RATIO_BAND = 5.0,", "PREM_LEVEL_T_MIN, PREM_RATIO_BAND = 50.0,"),
    ('phase2_dir_absent_ignored', "                    us_problems.append('phase-2 run directory absent')", "                    pass"),
    ('fred_rows_unchecked', "        if v is None or not 0.0 <= v <= 20.0:\n            problems.append('fred line %d: value' % i)\n            continue",
     "        if v is None or not 0.0 <= v <= 20.0:\n            continue"),
    ('tool_hash_unchecked', "    if rec.get('protocol') != PROTOCOL or tools.get(CAPTURE_TOOL) != CAPTURE_SHA256 or tools.get('p009.py') != own:", "    if False:"),
    ('plan2_reproduction_unchecked', "        if canonical(again) != canonical(pl2):", "        if False:"),
    ('receipt_body_unchecked', "        if not os.path.isfile(p) or sha_file(p) != r.get('sha256'):", "        if False:"),
    ('receipt_plan_unchecked', "                r.get('request_body_sha256') != (sha_bytes(bb) if bb is not None else None):", "                False:"),
    ('stopped_reads_unchecked', "    if not isinstance(stopped, dict) or stopped.get('reads') != len(recs):", "    if False:"),
    ('listing_unchecked', "    if set(listed) != on_disk:", "    if False:"),
    ('ds_store_not_ignored', "            if rel != RECORD and not ignored(fn):", "            if rel != RECORD:"),
    ('frozen_list_unchecked', "    list_sha = check_list(pdir, problems, entries)", "    list_sha = check_list(pdir, [], entries)"),
    ('record_pin_unchecked', "    if rsha != record_pin:", "    if False:"),
    ('list_pin_unchecked', "    if list_sha != list_pin:", "    if False:"),
    # v1.4 rules (F1-F4, N6) and the v1.3 reviewer's mutants
    ('joint_corner_skipped', "            variants['cash_fill'] = [criteria(prim_lo, us_fill['low_at_lower_cash']), criteria(prim_lo, us_fill['high_at_lower_cash'])]",
     "            variants['cash_fill'] = list(variants['fill'])"),
    ('joint_fill_uses_fallback_cash', "                        fill_sums[tag + '_at_lower_cash'] = {\n                            'S1': summarize(s1, month_rows(s1, cash_lo, u0, T1), u0, T1),",
     "                        fill_sums[tag + '_at_lower_cash'] = {\n                            'S1': summarize(s1, month_rows(s1, cash, u0, T1), u0, T1),"),
    ('joint_integer_uses_fallback_cash', "                            'integer_contracts_usd_10000': summarize(si, month_rows(si, cash_lo, u0, T1), u0, T1)}\n                us_fill = ",
     "                            'integer_contracts_usd_10000': summarize(si, month_rows(si, cash, u0, T1), u0, T1)}\n                us_fill = "),
    ('decide_joint_part_dropped', "        if joint:\n            parts.append(", "        if False:\n            parts.append("),
    ('decide_joint_as_us_venue', "        joint = [k for k in joint_undecided if k not in named]", "        joint = []"),
    ('fill_skips_integer_replay_C9', "                    si = simulate(TU, RU, ff, COSTS['S1'], contract=CONTRACT_SOL, capital=10000.0)\n                    fill_sums[tag] = ",
     "                    si = simulate(TU, RU, fund_c, COSTS['S1'], contract=CONTRACT_SOL, capital=10000.0)\n                    fill_sums[tag] = "),
    ('fill_bound_upper_tail_only', "                A = max(abs(quantile(us_rates, US_FILL_QUANTILE)), abs(quantile(us_rates, 1.0 - US_FILL_QUANTILE)))",
     "                A = abs(quantile(us_rates, 1.0 - US_FILL_QUANTILE))"),
    ('fill_quantile_25pct', "US_FILL_QUANTILE = 0.01 ", "US_FILL_QUANTILE = 0.25 "),
    ('manifest_unreadable_not_stopped', "    if bad_manifest:", "    if False:"),
    # v1.5 rules (F1-F3, N1, N2) and the v1.4 reviewer's mutants
    ('cde_array_accepts_objects', "    return arr if isinstance(arr, list) else None", "    return arr if isinstance(arr, (list, dict)) else None"),
    ('cde_array_null_as_empty', "    return arr if isinstance(arr, list) else None", "    return arr if isinstance(arr, list) else []"),
    ('non_array_answer_gates', "            no_events.setdefault(kind, []).append(qd)\n",
     "            no_events.setdefault(kind, []).append(qd)\n            up.append('session date %s has no array' % qd)\n"),
    ('non_array_kind_merged', "                    ('200 body not a JSON array' if r.get('status') == 200 else 'status %s' % r.get('status')))",
     "                    ('200 body not a JSON array' if r.get('status') == 200 else 'status other'))"),
    ('server_error_min_600', "US_SERVER_ERROR_MIN = 500 ", "US_SERVER_ERROR_MIN = 600 "),
    ('interval_rule_restored', "        sel = pl2['selected']\n        up = []\n",
     "        sel = pl2['selected']\n        up = []\n        if num(sel.get('funding_interval_minutes')) != 60.0:\n            up.append('interval')\n"),
    ('readings_skipped', "            if pchk['verdict'] == 'unverifiable':\n                us_read = {}", "            if False:\n                us_read = {}"),
    ('unverifiable_gates', "        elif out['regression_pass'] is None and out['level_pass'] is None:\n            out['verdict'] = 'unverifiable'",
     "        elif out['regression_pass'] is None and out['level_pass'] is None:\n            problems.append('unverifiable')\n            out['verdict'] = 'unverifiable'"),
    ('too_few_days_gates', "        out['verdict'] = 'unverifiable'\n        out['unverifiable_reason'] = ('%d days",
     "        problems.append('few days')\n        out['verdict'] = 'unverifiable'\n        out['unverifiable_reason'] = ('%d days"),
    ('reading_flip_dropped', "US_READINGS = ((1.0, 'x1'), (-1.0, 'x-1'), ", "US_READINGS = ((1.0, 'x1'), "),
    ('reading_fill_unscaled', "                            ff.update({t: sgn * abs(fac) * A for t in us_missing})",
     "                            ff.update({t: sgn * A for t in us_missing})"),
    ('reading_fill_sign_follows_factor', "                            ff.update({t: sgn * abs(fac) * A for t in us_missing})",
     "                            ff.update({t: sgn * fac * A for t in us_missing})"),
    ('reading_lower_cash_uses_cash', "                            us_read[tag + '_at_lower_cash'] = {\n                                'S1': summarize(s1, month_rows(s1, cash_lo, u0, T1), u0, T1),",
     "                            us_read[tag + '_at_lower_cash'] = {\n                                'S1': summarize(s1, month_rows(s1, cash, u0, T1), u0, T1),"),
    ('reading_variants_empty', "        variants['reading'] = [rc[tag] for tag in sorted(rc)]", "        variants['reading'] = []"),
    ('reading_fills_dropped', "                    if us_missing:\n                        for ftag, sgn in (('low', -1.0), ('high', 1.0)):\n                            ff = dict(fk)",
     "                    if False:\n                        for ftag, sgn in (('low', -1.0), ('high', 1.0)):\n                            ff = dict(fk)"),
    ('decide_reading_part_dropped', "        if reading_undecided:\n            parts.append(", "        if False:\n            parts.append("),
    ('decide_reading_as_us_venue', "        named = set(cash_undecided) | set(fill_undecided) | set(reading_undecided)",
     "        named = set(cash_undecided) | set(fill_undecided)"),
    ('level_t_min_2', "PREM_LEVEL_T_MIN, PREM_RATIO_BAND = 5.0, ", "PREM_LEVEL_T_MIN, PREM_RATIO_BAND = 2.0, "),
    ('beta_plain_ols', "                beta = syy / sxy", "                beta = sxy / sxx"),
    ('quantile_index_truncated', "    return sorted_vals[int(math.floor(q * (len(sorted_vals) - 1) + 0.5))]", "    return sorted_vals[int(q * (len(sorted_vals) - 1))]"),
    ('instrument_json_not_strict', "        arr = strict_json(body)", "        arr = json.loads(body)"),
    ('strict_json_allows_overflow', "    return json.loads(b, parse_constant=_no_constant, parse_float=_finite_float)",
     "    return json.loads(b, parse_constant=_no_constant)"),
    ('strict_json_allows_nan', "    return json.loads(b, parse_constant=_no_constant, parse_float=_finite_float)",
     "    return json.loads(b, parse_float=_finite_float)"),
    ('venue_margin_as_percent', "    return x / 10000.0", "    return x / 100.0"),
    ('venue_margin_non_integer_ok', "    if x is None or x != math.floor(x) or not 1 <= x <= VENUE_MARGIN_BPS_MAX:",
     "    if x is None or not 1 <= x <= VENUE_MARGIN_BPS_MAX:"),
    # v1.6 (N1, N4) and the v1.5 reviewer's mutants
    ('reading_false_kept', "                if V[k] != C[k]:\n                    out[k] = None",
     "                if V[k] != C[k] and not (src == 'reading' and C[k] is False):\n                    out[k] = None"),
    ('reading_lower_cash_not_merged', "        variants['reading'] = [rc[tag] for tag in sorted(rc)]",
     "        variants['reading'] = [rc[tag] for tag in sorted(rc) if not tag.endswith('_at_lower_cash')]"),
    ('exit0_failed_4xx_empty', "US_EXIT0_FAILED_4XX = (401, 403, 407, 408, 429)", "US_EXIT0_FAILED_4XX = ()"),
]
C_MUTANTS = [
    ('retry_twice', "                if retryable and len(attempts) == 1 and retries < lim['retries_total']:",
     "                if retryable and len(attempts) <= 2 and retries < lim['retries_total']:"),
    ('spacing_ignored', "                    if w > 0:\n                        SLEEP(w)", "                    if False:\n                        SLEEP(w)"),
    ('redirect_followed', "    opener = urllib.request.build_opener(_NoRedirect)", "    opener = urllib.request.build_opener()"),
    ('existing_dir_not_refused', "    if os.path.exists(cap):", "    if False:"),
    ('list_check_skipped', "    bad = check_list(pdir, listed)", "    bad = []"),
    ('consecutive_stop_disabled', "            if consec >= lim['consecutive_failures_stop']:", "            if False:"),
    ('retry_budget_ignored', "if retryable and len(attempts) == 1 and retries < lim['retries_total']:", "if retryable and len(attempts) == 1 and True:"),
    ('primary_check_skipped', "        st['phase1_status'] = 'PRIMARY_COMPLETE' if prim <= okids else 'PRIMARY_INCOMPLETE'",
     "        st['phase1_status'] = 'PRIMARY_COMPLETE'"),
    ('fred_required', "if q['id'].startswith(('kobe-', 'binance-klines-')))", "if q['id'] != 'cde-instruments')"),
    ('klines_not_required', "if q['id'].startswith(('kobe-', 'binance-klines-')))", "if q['id'].startswith('kobe-'))"),
    ('body_cap_ignored', "    if len(data) > max_bytes:\n        return st, keep, data[:max_bytes], 'BODY_TOO_LARGE'",
     "    if False:\n        return st, keep, data[:max_bytes], 'BODY_TOO_LARGE'"),
    ('retry_on_4xx', "                retryable = (st is None or st == 429 or 500 <= st <= 599) and err != 'BODY_TOO_LARGE'",
     "                retryable = (st is None or st >= 400) and err != 'BODY_TOO_LARGE'"),
    ('time_cap_disabled', "            if CLOCK() - t0 > lim['seconds']:", "            if False:"),
    ('record_only_on_exception', "    finally:\n        with _Deferred():\n            _write_record(cap, root, pdir, st, pf)\n",
     "    except BaseException:\n        with _Deferred():\n            _write_record(cap, root, pdir, st, pf)\n        raise\n    finally:\n"),
    ('preflight_skipped', "    if any(v is not None for v in pf.values()):", "    if False:"),
    ('selfhash_skipped', "    if listed.get('capture_009.py') != sha_file(os.path.abspath(__file__)):", "    if False:"),
    ('signals_not_handled', "        signal.signal(s, _raise_interrupt)", "        pass"),
    ('retry_after_ignored', "    ra = (hd or {}).get('retry-after')", "    ra = None"),
    ('ua_with_email', "UA = 'sol-research-capture-009/1.6 (public market data; no account)'", "UA = 'sol-research-capture-009/1.6 (operator@example.com)'"),
    ('exit3_reported_as_0', "        return 0 if all1 and all2 else 3", "        return 0"),
    ('plan2_not_ready_exit0', "        if pl['status'] != 'PHASE2_PLAN_READY':\n            return 3", "        if pl['status'] != 'PHASE2_PLAN_READY':\n            return 0"),
    ('signals_never_deferred', "    if hasattr(signal, 'pthread_sigmask'):\n        signal.pthread_sigmask(signal.SIG_BLOCK, SIGNALS)\n    raise KeyboardInterrupt('signal %d' % signum)\n",
     "    raise KeyboardInterrupt('signal %d' % signum)\n\n\nclass _Deferred:\n    def __enter__(self):\n        return self\n\n    def __exit__(self, *exc):\n        return False\n"),
    ('proxy_bypass_ignored', "    if urllib.request.proxy_bypass(host):\n        return None\n", ""),
    ('proxy_scheme_not_added', "    if '://' not in px:\n        px = 'http://' + px\n", ""),
    ('say_unprotected', "    except (OSError, ValueError):\n        pass", "    except ZeroDivisionError:\n        pass"),
    ('preflight_proxy_port_80', "(u.hostname, u.port or 443)", "(u.hostname, u.port or 80)"),
    ('setup_cap_unblocked', "    mask = _block()                     # a signal during the set-up is delivered inside the try, so the record is always written",
     "    mask = None"),
    ('setup_phase_unblocked', "    mask = _block()                     # a signal during the set-up is delivered inside the try, so STOPPED is always written",
     "    mask = None"),
    ('retry_after_cap_ignored', "    return min(max(v, lim['retry_wait_s']), lim['retry_after_max_s'])", "    return max(v, lim['retry_wait_s'])"),
    ('retry_after_floor_ignored', "    return min(max(v, lim['retry_wait_s']), lim['retry_after_max_s'])", "    return min(v, lim['retry_after_max_s'])"),
    ('no_timeout', "HTTP(rq['method'], rq['url'], b, lim['timeout_s'], lim['body_bytes'])", "HTTP(rq['method'], rq['url'], b, None, lim['body_bytes'])"),
    ('stopped_reads_zero', "        n = sum(1 for ln in open(rpath, encoding='utf-8') if ln.strip())", "        n = 0"),
    ('phase2_200_only_ok', "            all(not r['error'] and isinstance(r['status'], int) and r['status'] < pm.US_SERVER_ERROR_MIN and",
     "            all(not r['error'] and r['status'] == 200 and"),
    ('phase2_5xx_ok', "            all(not r['error'] and isinstance(r['status'], int) and r['status'] < pm.US_SERVER_ERROR_MIN and",
     "            all(not r['error'] and isinstance(r['status'], int) and"),
    ('phase2_network_error_ok', "            all(not r['error'] and isinstance(r['status'], int) and r['status'] < pm.US_SERVER_ERROR_MIN and",
     "            all((r['status'] or 0) < pm.US_SERVER_ERROR_MIN and"),
    ('phase2_rate_limit_ok', "                r['status'] not in pm.US_EXIT0_FAILED_4XX for r in recs2)", "                True for r in recs2)"),
    ('preflight_auth_user_only', "            if u.username and u.password:", "            if u.username:"),
]
GROUPS = [['pass'], ['us_no_marks'], ['us_low_noisy'], ['us_nontrading_errobj'], ['interval_480'], ['instrument_nan'], ['fred_blocked_no_marks'],
          ['us_no_marks_negative'], ['fred_blocked_no_marks_negative'], ['us_nontrading_429'], ['us_low_biased'], ['us_nontrading_500'],
          ['us_nontrading_500_late_503'], ['us_nontrading_400_late_503'],
          ['us_trading_date_503'], ['cash_varying'], ['us_nontrading_400'], ['fred_blocked_fill_corner'], ['us_neg_tail'], ['us_nontrading_404'], ['us_trading_date_400'],
          ['us_dates_utc'], ['us_dates_shifted'], ['liquidation'], ['liquidation_mid'], ['fill_spike'], ['us_negative'], ['us_low_funding'], ['thin_carry'], ['precedence'],
          ['formats', 'pass'], ['us_coverage'], ['us_bad_many'], ['us_bad_few'], ['us_offhour_few'], ['us_dup_conflict'], ['us_sign_flip'],
          ['us_percent'], ['us_no_marks'], ['early_instrument'], ['first_late_august'], ['interval_480'], ['last_session_early'],
          ['binance_gap'], ['binance_out_of_window_bad'], ['binance_offhour_in_window'], ['ratio_stale'], ['ratio_drop'], ['ratio_out_of_range'],
          ['kobe_prelaunch_null'], ['kobe_window_failed'], ['cash_stale'], ['fred_blocked'], ['fred_html'], ['fred_bad_rows'], ['sol_missing'],
          ['kline_checksum_bad'], ['no_funding_drift'], ['calm_drift'], ['neg_funding'], ['us_instruments_403'], ['instrument_ambiguous'], ['instrument_none'],
          ['us_short'], ['us_noisy'], ['us_x12_noisy'], ['us_zero_mean_ok'], ['us_x12_zero_mean'], ['us_tail_truncated'], ['us_gap_96h'],
          ['us_month_thin'], ['us_8_months'], ['us_9_months'], ['fred_blocked_flip'], ['fred_blocked_us_negative'],
          ['instrument_unreadable'], ['us_gap_12h'], ['us_day_thin'], ['us_tail_empty'], ['us_head_empty'], ['us_dates_failed'],
          ['us_object_body'], ['us_missing_decides'], ['us_first_day_thin'], ['us_last_day_thin'], ['us_coverage_overall']]


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


_T = {}


def tests(pdir):
    """The fixture module, loaded once per process; gen_prices (pure, deterministic, returns tuples) is memoized."""
    if pdir not in _T:
        T = load(os.path.join(pdir, 'test_p009.py'), 'test_p009_for_mutation')
        gp, memo = T.gen_prices, {}

        def gen_prices(*args, **kw):
            k = repr((args, sorted(kw.items())))
            if k not in memo:
                memo[k] = gp(*args, **kw)
            return list(memo[k])
        T.gen_prices = gen_prices
        _T[pdir] = T
    return _T[pdir]


def score(job):
    pdir, work, kind, name, old, new, fname = job
    T = tests(pdir)
    src = open(os.path.join(pdir, fname)).read()
    entry = {'kind': kind, 'mutant': name}
    if src.count(old) != 1:
        entry.update(caught=False, how='ANCHOR NOT FOUND EXACTLY ONCE (%d)' % src.count(old))
        return entry
    mdir = os.path.join(work, '%s-%s' % (kind, name))
    proto = os.path.join(mdir, 'proto')
    os.makedirs(proto)
    for fn in ('p009.py', 'capture_009.py', 'capture-plan-009.json'):
        shutil.copyfile(os.path.join(pdir, fn), os.path.join(proto, fn))
    open(os.path.join(proto, fname), 'w').write(src.replace(old, new))
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            if kind == 'p009':
                checks = {}
                T.unit_tests(proto, checks)
                failed = sorted(k for k, v in checks.items() if v is not True)
                where = 'unit' if failed else None
                if not failed:
                    listed = set(n for g in GROUPS for n in g)
                    extra = [[w_['name']] for w_ in T.worlds() if w_['name'] not in listed]
                    for i, g in enumerate(GROUPS + extra):
                        checks, _ = T.suite(proto, os.path.join(mdir, 'g%02d' % i), set(g))
                        failed = sorted(k for k, v in checks.items() if v is not True)
                        if failed:
                            where = g
                            break
            else:
                checks = {}
                T.capture_tests(pdir, os.path.join(mdir, 'cap'), checks, files_override={'capture_009.py': os.path.join(proto, fname)})
                T.http_tests(pdir, checks, cap_path=os.path.join(proto, fname))
                os.makedirs(os.path.join(mdir, 'sig'))
                T.signal_tests(pdir, os.path.join(mdir, 'sig'), checks, files_override={'capture_009.py': os.path.join(proto, fname)})
                failed = sorted(k for k, v in checks.items() if v is not True)
                where = 'capture tests'
        entry.update(caught=bool(failed), how='failed checks', where=where, failed=failed[:5])
    except Exception as e:
        scrub = lambda x: x.replace(work, '<work>').replace(pdir, '<protocol>')
        entry.update(caught=True, how='harness error', error=scrub('%s: %s' % (type(e).__name__, str(e)[:200])),
                     trace=[scrub(x) for x in traceback.format_exc().splitlines()[-3:]])
    shutil.rmtree(mdir, ignore_errors=True)
    return entry


INPUT_FILES = ('p009.py', 'capture_009.py', 'capture-plan-009.json', 'protocol-009-v1.6-inputs.json', 'test_p009.py', 'mutate_p009.py')


def input_hashes(pdir):
    """sha256 of every file the run depends on, so the record names exactly what was scored."""
    return {n: hashlib.sha256(open(os.path.join(pdir, n), 'rb').read()).hexdigest() for n in INPUT_FILES}


def main(argv):
    a = dict(zip(argv[1::2], argv[2::2]))
    if not {'--protocol-dir', '--work', '--out'} <= set(a):
        sys.stderr.write(__doc__)
        return 2
    pdir, work = os.path.abspath(a['--protocol-dir']), os.path.abspath(a['--work'])
    jobs_n = int(a.get('--jobs', '1'))
    os.makedirs(work)
    inputs_at_start = input_hashes(pdir)
    jobs = [(pdir, work, kind, name, old, new, fname)
            for kind, mutants, fname in (('p009', P_MUTANTS, 'p009.py'), ('capture', C_MUTANTS, 'capture_009.py'))
            for name, old, new in mutants]

    def log(entry):
        print(json.dumps({k: entry.get(k) for k in ('kind', 'mutant', 'caught', 'how', 'where')}), file=sys.stderr, flush=True)
        return entry
    if jobs_n <= 1:
        out = [log(score(j)) for j in jobs]
    else:
        with concurrent.futures.ProcessPoolExecutor(jobs_n, mp_context=multiprocessing.get_context('spawn')) as ex:
            futs = [ex.submit(score, j) for j in jobs]
            for f in concurrent.futures.as_completed(futs):
                log(f.result())
            out = [f.result() for f in futs]
    res = {'mutants': len(out), 'caught': sum(1 for e in out if e['caught']),
           'caught_by_failed_checks': sum(1 for e in out if e['caught'] and e['how'] == 'failed checks'),
           'caught_by_harness_error': sum(1 for e in out if e['caught'] and e['how'] == 'harness error'),
           'survivors': [e['kind'] + ':' + e['mutant'] for e in out if not e['caught']], 'results': out,
           'inputs_sha256': inputs_at_start, 'inputs_unchanged_during_run': input_hashes(pdir) == inputs_at_start}
    with open(a['--out'], 'x') as f:
        f.write(json.dumps(res, indent=1, sort_keys=True) + '\n')
    print(json.dumps({k: res[k] for k in ('mutants', 'caught', 'caught_by_failed_checks', 'caught_by_harness_error', 'survivors')}))
    return 0 if not res['survivors'] and res['inputs_unchanged_during_run'] else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv))
