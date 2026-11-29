#!/usr/bin/env python3
"""Offline verifier for LST recorder 2.1.1 runs (clock-coverage-calibration-rule-v2 with addendum A; standard library only).

usage: python3 -B -I verify_run_v2_1_1.py <run_dir> --config <frozen config.json> [--out report.json] [--close-crashed]

Reads only the run directory and the frozen config. Version 2.1.0 of this verifier stays unchanged.
Changes in 2.1.1 (root review of 2.1.0, 2026-11-15):
- Every semantic problem gates the verdict: a run with any entry in `problems` can never be DATA-QUALITY PASS or a
  DATA GATE; a valid hash chain alone does not certify correct interpretation.
- Denominators come from the frozen config file (--config): expected units, task count and the schedule are derived
  from it, and the journal's own config, expected counts, RUN.lock and STOPPED.json config hashes must match it.
- Critical facts are recomputed from raw request and reply bodies instead of trusting recorder-extracted fields: the
  body bytes and sha256, every request's method, URL and body, each reply's validity, reason and slot (including
  stale-slot ordering), server-Date and cache classification, the clock read's state source (the latest valid state
  receipt before it), its requested slot and its chain lag. Recorded fields that disagree are problems.
- Every scheduled task must have exactly one outcome (receipt, miss or unrun entry); unscheduled or duplicate outcomes
  are problems.
- The total time budget is also checked against STOPPED.json, which is written after the final journal and
  checkpoint I/O: a slow final write that pushes the run past total_max_s fails total_time_within_budget.
Unchanged from 2.1.0: journal integrity, STOPPED.json hashes, preflight recomputation and gate consistency, budgets,
spacing, fresh send deadlines, the two-base interval guard, the cumulative elapsed-time audit and the full window.
No price or quote field is interpreted beyond the recorder's own presence and shape rules. --close-crashed: only for a
run with no STOPPED.json; writes CLOSED_AFTER_CRASH.json (exclusive create); it never edits or truncates the journal.
"""
import email.utils, hashlib, json, os, statistics, sys, urllib.parse

GENESIS = 'GENESIS'
VERSIONS = ('2.1.0', '2.1.1')
ROUTE_GATES = ('FETCH_ERROR', 'HTTP_401', 'HTTP_403', 'HTTP_407', 'HTTP_451')
SOL = 'So11111111111111111111111111111111111111112'


def is_int(x): return isinstance(x, int) and not isinstance(x, bool)
def canon_sha(x): return hashlib.sha256(json.dumps(x, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def load_journal(run_dir):
    files = sorted(f for f in os.listdir(run_dir) if f.startswith('journal-') and f.endswith('.ndjson'))
    recs, problems, prev, seq, torn = [], [], GENESIS, 0, None
    for fi, fn in enumerate(files):
        data = open(os.path.join(run_dir, fn), 'rb').read()
        lines = data.split(b'\n')
        tail = lines.pop()
        if tail:
            if fi == len(files) - 1: torn = {'file': fn, 'bytes': len(tail), 'offset': len(data) - len(tail)}
            else: problems.append('non-final file %s has an unterminated line' % fn)
        for ln in lines:
            try: line_ascii = ln.decode('ascii')
            except UnicodeDecodeError: problems.append('non-ASCII line at seq %d' % (seq + 1)); break
            try: r = json.loads(line_ascii)
            except Exception: problems.append('unparseable line after seq %d in %s' % (seq, fn)); break
            if r.get('seq') != seq + 1: problems.append('seq jump %s -> %s' % (seq, r.get('seq')))
            if r.get('prev') != prev: problems.append('chain break at seq %s' % r.get('seq'))
            prev = hashlib.sha256(ln).hexdigest(); seq = r.get('seq', seq + 1); recs.append(r)
    return files, recs, problems, prev, seq, torn


def date_ms_of(value):
    if not value: return None
    try: dt = email.utils.parsedate_to_datetime(value)
    except Exception: return None
    if dt is None: return None
    if dt.tzinfo is None:
        import datetime
        dt = dt.replace(tzinfo=datetime.timezone.utc)
    return int(dt.timestamp() * 1000)


def header_check(sd, r):
    h = r.get('headers') or {}
    age = str(h.get('age') or '').strip(); cf = str(h.get('cf-cache-status') or '').strip().upper()
    cached = age not in ('', '0') or cf in sd['cached_cf_cache_status']
    d = date_ms_of(h.get('date')); ok = None
    if d is not None and not cached:
        ok = r['send_wall_ns'] // 10**6 - 999 - sd['tolerance_ms'] <= d <= r['recv_wall_ns'] // 10**6 + sd['tolerance_ms']
    return cached, d, ok


def body_reproducible(r):
    b = (r.get('body') or '').encode('utf-8')
    return len(b) == r.get('bytes') and hashlib.sha256(b).hexdigest() == r.get('body_sha256')


def derive_schedule(cfg):
    """Expected units, task count and per-task due/deadline (ns) from the frozen config, as recorder 2.1.x builds them."""
    exp, sched = {}, {}
    for s in cfg['series']:
        if s['name'] == 'state': exp['state'] = s['count']
        elif s['name'] == 'quotes':
            exp['cb'] = s['count']
            for lab in s['requests']:
                if lab.startswith('jup:'):
                    _, L, d, sz = lab.split(':')
                    if d == 'buy': exp['pair_%s_%sk' % (L, sz)] = s['count']
        elif s['name'] == 'dex': exp['dex'] = s['count'] * len(s['requests'])
        elif s['name'] == 'clock': exp['clock'] = s['count']
        for occ in range(s['count']):
            due = s['offset_s'] + occ * s['period_s']
            for idx, lab in enumerate(s['requests']):
                sched[(s['name'], occ, lab)] = (int(due * 1e9), int((due + (s['tolerance_s'] if idx == 0 else s.get('leg_deadline_s', s['tolerance_s']))) * 1e9))
    return exp, len(sched), sched


def expected_request(cfg, label, clock_slot=None):
    """(method, url, body text or None) that recorder 2.1.x sends for a scheduled label."""
    ep = cfg['endpoints']
    rpc = lambda m, p: ('POST', ep['rpc'], json.dumps({'jsonrpc': '2.0', 'id': 1, 'method': m, 'params': p}, separators=(',', ':')))
    if label == 'state_gma':
        u = cfg['universe']
        return rpc('getMultipleAccounts', [[x['pool'] for x in u] + [x['mint'] for x in u] + [x['reserve'] for x in u], {'encoding': 'base64', 'commitment': 'confirmed'}])
    if label == 'state_epoch': return rpc('getEpochInfo', [{'commitment': 'confirmed'}])
    if label == 'clock_blocktime': return None if clock_slot is None else rpc('getBlockTime', [clock_slot])
    if label == 'cb_ticker': return ('GET', ep['cb'], None)
    if label.startswith('jup:'):
        _, L, d, sz = label.split(':'); u = next(x for x in cfg['universe'] if x['sym'] == L)
        amt = cfg['sizes']['S' + sz] if d == 'buy' else cfg['sizes']['L' + sz][L]
        q = {'inputMint': SOL if d == 'buy' else u['mint'], 'outputMint': u['mint'] if d == 'buy' else SOL, 'amount': str(amt), 'slippageBps': '50'}
        return ('GET', ep['jup'] + '?' + urllib.parse.urlencode(q), None)
    if label.startswith('gt:'):
        p = cfg['dex_pools'][int(label.split(':')[1])]
        return ('GET', ep['gt'] + '/networks/solana/pools/' + p['id'] + '/trades?trade_volume_in_usd_greater_than=1000', None)
    return None


def recompute_receipt(r, cfg, prev_state_slot):
    """(valid, reason, slot) from the raw status, error, truncation flag and body, by the recorder's presence/shape rules."""
    if r.get('err'): return False, 'FETCH_ERROR', None
    st = r.get('status')
    if st == 429: return False, 'HTTP_429', None
    if st != 200: return False, 'HTTP_%s' % st, None
    if r.get('truncated'): return False, 'BYTE_CAP', None
    try: j = json.loads(r.get('body') or '')
    except Exception: j = None
    if j is None: return False, 'PARSE_ERROR', None
    lab, stream = r['label'], r['stream']
    if stream == 'rpc':
        if not isinstance(j, dict) or 'error' in j or 'result' not in j: return False, 'RPC_ERROR', None
        res = j['result']
        if lab == 'state_gma':
            try: v, slot = res['value'], int(res['context']['slot'])
            except Exception: return False, 'SHAPE', None
            if not isinstance(v, list) or len(v) != len(cfg['universe']) * 3 or any(x is None for x in v): return False, 'NULL_ACCOUNT', slot
            if prev_state_slot is not None and slot <= prev_state_slot: return False, 'STALE_SLOT', slot
            return True, 'OK', slot
        if lab == 'state_epoch':
            ok = isinstance(res, dict) and is_int(res.get('absoluteSlot')) and is_int(res.get('epoch'))
            return ok, 'OK' if ok else 'SHAPE', res.get('absoluteSlot') if isinstance(res, dict) else None
        if lab == 'clock_blocktime': return is_int(res), 'OK' if is_int(res) else 'SHAPE', None
    if lab == 'cb_ticker':
        ok = isinstance(j, dict) and isinstance(j.get('price'), str) and isinstance(j.get('time'), str)
        return ok, 'OK' if ok else 'SHAPE', None
    if stream == 'jup':
        ok = isinstance(j, dict) and str(j.get('outAmount', '')).isdigit() and int(j['outAmount']) > 0 and 'error' not in j
        slot = j.get('contextSlot') if isinstance(j, dict) and is_int(j.get('contextSlot')) else None
        return ok, 'OK' if ok else 'SHAPE', slot
    if stream == 'gt':
        ok = isinstance(j, dict) and isinstance(j.get('data'), list)
        return ok, 'OK' if ok else 'SHAPE', None
    return False, 'UNKNOWN', None


def classify(r):
    if r.get('err'): return ('stop', 'FETCH_ERROR')
    if r.get('status') != 200: return ('stop', 'HTTP_%s' % r.get('status'))
    if r.get('truncated'): return ('stop', 'BYTE_BUDGET')
    try: j = json.loads(r.get('body') or '')
    except Exception: return ('stop', 'PARSE_ERROR')
    if not isinstance(j, dict): return ('stop', 'PARSE_ERROR')
    if 'error' in j: return ('rpc_error', (j['error'] if isinstance(j['error'], dict) else {}).get('code'))
    if 'result' not in j: return ('stop', 'SHAPE')
    return ('ok', j['result'])


def recompute_preflight(pf, cfg, prov):
    """Walk the rule-v2 preflight over the journaled receipts. Returns (calibration or None, first gate or None)."""
    C = cfg['clock_rule']; P = C['perf']; Bt = C['blocktime']; sd = C['server_date']; spec = C['suspend_detector']
    queue = list(pf)

    def take(label, method, params):
        if not queue: return None, 'NO_RECEIPT_FOR_' + label
        r = queue.pop(0)
        if r.get('label') != label: return None, 'UNEXPECTED_LABEL_' + str(r.get('label'))
        try: body = json.loads(r.get('req_body') or '')
        except Exception: body = None
        if r.get('url') != cfg['endpoints']['rpc'] or r.get('method') != 'POST' or not isinstance(body, dict) or body.get('method') != method or body.get('params') != params:
            return None, 'WRONG_REQUEST_' + label
        out = classify(r)
        if out[0] == 'stop': return None, out[1]
        cached, d, ok = header_check(sd, r)
        if cached: return None, 'CACHED_REPLY'
        if d is None: return None, 'SERVER_DATE_MISSING'
        if not ok: return None, 'SERVER_DATE'
        return (out, r), None

    if not ((spec['accept_boot_clock'] and prov.get('boot_clock_available')) or
            (prov.get('sys_platform') == 'darwin' and (prov.get('monotonic') or {}).get('implementation') in spec['accept_macos_monotonic_implementations'])):
        return None, 'NO_DOCUMENTED_SUSPEND_DETECTOR'
    got, gate = take('pf_epoch', 'getEpochInfo', [{'commitment': 'confirmed'}])
    if gate: return None, gate
    (kind, res), r_epoch = got
    if kind == 'rpc_error': return None, 'RPC_ERROR'
    if not (isinstance(res, dict) and all(is_int(res.get(k)) for k in ('absoluteSlot', 'epoch', 'slotIndex', 'slotsInEpoch'))): return None, 'SHAPE'
    spe = C['epoch_counter']['slots_per_epoch']
    if not (res['slotsInEpoch'] == spe and 0 <= res['slotIndex'] < spe and res['absoluteSlot'] - res['slotIndex'] == spe * res['epoch']):
        return None, 'EPOCH_COUNTER_INCONSISTENT'
    s_now = res['absoluteSlot']
    got, gate = take('pf_perf', 'getRecentPerformanceSamples', [P['limit']])
    if gate: return None, gate
    (kind, res), _ = got
    if kind == 'rpc_error': return None, 'RPC_ERROR'
    if not isinstance(res, list): return None, 'SHAPE'
    if len(res) < P['required_samples']: return None, 'PERF_INSUFFICIENT'
    used = res[:P['required_samples']]
    if not all(isinstance(x, dict) and all(is_int(x.get(k)) for k in ('slot', 'numSlots', 'samplePeriodSecs')) for x in used): return None, 'SHAPE'
    if any(x['samplePeriodSecs'] != P['sample_period_s'] or x['numSlots'] <= 0 for x in used) or any(b['slot'] >= a['slot'] for a, b in zip(used, used[1:])):
        return None, 'PERF_INVALID'
    newest, oldest = s_now - used[0]['slot'], s_now - used[-1]['slot']
    if not P['newest_age_slots_window'][0] <= newest <= P['newest_age_slots_window'][1] or oldest > P['max_oldest_age_slots']: return None, 'PERF_STALE'
    r_perf = statistics.median([x['numSlots'] / x['samplePeriodSecs'] for x in used])
    points = {}
    for key in ('b', 'a'):
        s = s_now - Bt['points_back_from_s_now'][key]
        resolved = None
        for k in range(1 + Bt['max_alternatives_per_point']):
            lab = 'pf_bt_%s' % key + ('' if k == 0 else '_alt%d' % k)
            got, gate = take(lab, 'getBlockTime', [s])
            if gate: return None, gate
            (kind, val), rr = got
            if kind == 'ok' and is_int(val): resolved = {'slot': s, 'block_time': val, 'alternatives_used': k}; break
            documented = (kind == 'ok' and val is None and Bt['alternative_allowed']['null_result']) or (kind == 'rpc_error' and val in Bt['alternative_allowed']['rpc_error_codes'])
            if not documented: return None, 'RPC_ERROR' if kind == 'rpc_error' else 'SHAPE'
            s -= Bt['alternative_step_back_slots']
        if resolved is None: return None, 'BLOCKTIME_UNAVAILABLE'
        points[key] = resolved
    if queue: return None, 'EXTRA_PREFLIGHT_RECEIPTS'
    span = points['b']['block_time'] - points['a']['block_time']
    if span < Bt['min_chain_span_s']: return None, 'CHAIN_SPAN_SHORT'
    r_chain = (points['b']['slot'] - points['a']['slot']) / span
    r_ref = (r_perf + r_chain) / 2
    if abs(r_perf - r_chain) > C['agreement_max_rel'] * r_ref: return None, 'TIMING_CROSS_CHECKS_DISAGREE'
    ratio = r_ref / C['target']['nominal_slots_per_s']
    if not C['operating_range_over_target'][0] <= ratio <= C['operating_range_over_target'][1]: return None, 'OUTSIDE_ASSUMED_OPERATING_RANGE'
    lag = r_epoch['recv_wall_ns'] / 1e9 - (points['b']['block_time'] + (s_now - points['b']['slot']) / r_ref)
    if not C['chain_lag_window_s'][0] <= lag <= C['chain_lag_window_s'][1]: return None, 'CHAIN_WALL_OFFSET'
    return {'s_now': s_now, 'r_perf': r_perf, 'r_chain': r_chain, 'r_ref': r_ref, 'slot_a': points['a']['slot'], 'slot_b': points['b']['slot'],
            'alternatives_a': points['a']['alternatives_used'], 'alternatives_b': points['b']['alternatives_used'], 'chain_lag_s': lag, 'chain_span_s': span}, None


def interval_decision(rule, r_ref, dslot, dm, dw):
    G = rule['interval_guard']
    if max(dm, dw) < G['min_interval_s']: return None
    bad = []
    for name, dt in (('mono', dm), ('wall', dw)):
        exp = r_ref * dt
        if abs(dslot - exp) > max(G['allowance_slots_abs'], G['allowance_rel'] * exp): bad.append(name)
    return bad


def audit_status(rule, r_ref, states, date_states):
    if r_ref is None: return 'NOT_EVALUABLE_NO_CALIBRATION', []
    if len(states) < 2: return 'NOT_EVALUABLE_FEWER_THAN_TWO_STATE_SAMPLES', ['fewer_than_two_state_samples']
    Cu, D = rule['cumulative'], rule['server_date']
    a, b = states[0], states[-1]
    dm = (b['recv_mono_ns'] - a['recv_mono_ns']) / 1e9; dw = (b['recv_wall_ns'] - a['recv_wall_ns']) / 1e9; dc = (b['slot'] - a['slot']) / r_ref
    tol = max(Cu['chain_tolerance_slots_abs'] / r_ref, Cu['chain_tolerance_rel'] * dm)
    fails = []
    if abs(dw - dm) > Cu['wall_mono_tolerance_s']: fails.append('wall_minus_mono')
    if abs(dc - dm) > tol: fails.append('chain_minus_mono')
    if abs(dc - dw) > tol: fails.append('chain_minus_wall')
    if len(date_states) >= 2:
        x, y = date_states[0], date_states[-1]
        dD = (y['date_ms'] - x['date_ms']) / 1000; dW = (y['recv_wall_ns'] - x['recv_wall_ns']) / 1e9
        if abs(dD - dW) > D['audit_tolerance_s']: fails.append('server_date_minus_wall')
        if dW < D['audit_min_span_s']: fails.append('server_date_span_short')
    else:
        fails.append('server_date_unavailable')
    return ('FAIL' if fails else 'PASS'), fails


def unit_of(series, occ, lab):
    if series == 'state': return ('state', occ)
    if series == 'clock': return ('clock', occ)
    if series == 'dex': return ('dex', occ, lab)
    if lab == 'cb_ticker': return ('cb', occ)
    _, L, d, sz = lab.split(':')
    return ('pair_%s_%sk' % (L, sz), occ)


def verify(run_dir, frozen_config=None, close_crashed=False):
    rep = {'run_dir': os.path.basename(os.path.normpath(run_dir)), 'verifier': 'verify_run_v2_1_1', 'checks': {}, 'problems': []}
    present = sorted(os.listdir(run_dir)); rep['files_present'] = present
    files, recs, jproblems, head, last_seq, torn = load_journal(run_dir)
    P = rep['problems']; P += jproblems
    rep['journal'] = {'files': files, 'records': len(recs), 'last_seq': last_seq, 'head_sha256': head, 'torn_tail': torn}
    pstart = next((r for r in recs if r.get('kind') == 'preflight_start'), None)
    start = next((r for r in recs if r.get('kind') == 'start'), None)
    stop = next((r for r in recs if r.get('kind') == 'stop'), None)
    calrec = next((r for r in recs if r.get('kind') == 'calibration'), None)
    unrun = next((r for r in recs if r.get('kind') == 'unrun'), None)
    stopped = json.load(open(os.path.join(run_dir, 'STOPPED.json'))) if 'STOPPED.json' in present else None
    runlock = json.load(open(os.path.join(run_dir, 'RUN.lock'))) if 'RUN.lock' in present else {}
    jcfg = (pstart or {}).get('config') or {}
    if frozen_config is None: P.append('frozen config not supplied (--config is required; the journal config is not trusted)')
    cfg = frozen_config if frozen_config is not None else jcfg
    rule = cfg.get('clock_rule') or {}; B = cfg.get('budget') or {}
    c = rep['checks']
    # ---- config provenance and denominators from the frozen config
    fsha = canon_sha(cfg) if cfg else None
    c['journal_config_matches_frozen'] = bool(pstart) and canon_sha(jcfg) == fsha and pstart.get('config_sha256') == fsha
    c['run_lock_config_matches_frozen'] = runlock.get('config_sha256') == fsha
    c['stopped_config_matches_frozen'] = stopped is None or stopped.get('config_sha256') == fsha
    c['recorder_version_matches_config'] = bool(pstart) and pstart.get('version') == cfg.get('version') and cfg.get('version') in VERSIONS
    for k in ('journal_config_matches_frozen', 'run_lock_config_matches_frozen', 'stopped_config_matches_frozen', 'recorder_version_matches_config'):
        if not c[k]: P.append('config provenance: %s is false' % k)
    expected, ntasks, sched = derive_schedule(cfg) if cfg else ({}, 0, {})
    c['expected_counts_match_frozen_config'] = bool(pstart) and pstart.get('expected') == expected and pstart.get('tasks') == ntasks
    if not c['expected_counts_match_frozen_config']: P.append('denominators: journal expected/tasks differ from the frozen config')
    reqs = [r for r in recs if r.get('kind') == 'req']
    pf = [r for r in reqs if r.get('phase') == 'preflight']; col = [r for r in reqs if r.get('phase') == 'collection']
    misses = [r for r in recs if r.get('kind') == 'miss']; guards = [r for r in recs if r.get('kind') == 'guard']
    c['run_lock_present'] = 'RUN.lock' in present
    c['preflight_start_first'] = bool(recs) and recs[0].get('kind') == 'preflight_start'
    c['journal_integrity'] = not jproblems
    c['no_torn_tail'] = torn is None
    c['stopped_marker_present'] = stopped is not None
    if stopped:
        ok = True
        for f in stopped['files']:
            p = os.path.join(run_dir, f['file']); b = open(p, 'rb').read() if os.path.exists(p) else b''
            if len(b) != f['bytes'] or hashlib.sha256(b).hexdigest() != f['sha256']: ok = False; P.append('file mismatch ' + f['file'])
        c['stopped_file_hashes_match'] = ok
        c['stopped_seq_and_head_match'] = stopped['journal_last_seq'] == last_seq and stopped['journal_head_sha256'] == head
        c['stop_record_present'] = stop is not None and stop.get('reason') == stopped['reason']
    reason = (stopped or {}).get('reason') or (stop or {}).get('reason')
    # ---- raw bodies of every receipt must reproduce their recorded bytes and sha256
    for r in reqs:
        if not body_reproducible(r): P.append('body not reproducible from its recorded bytes/sha256 at seq %s' % r.get('seq'))
    # ---- budgets and counters
    rx = sum(r['bytes'] for r in reqs); pf_rx = sum(r['bytes'] for r in pf)
    rep['run'] = {'reads': len(reqs), 'preflight_reads': len(pf), 'collection_reads': len(col), 'bytes_rx': rx, 'preflight_bytes': pf_rx, 'stop_reason': reason,
                  'guards': [g.get('guard') for g in guards], 'status_counts': {}}
    for r in reqs: rep['run']['status_counts'][str(r['status'])] = rep['run']['status_counts'].get(str(r['status']), 0) + 1
    if stopped:
        c['reads_match_stopped'] = stopped['reads'] == len(reqs) and stopped['preflight_reads'] == len(pf)
        c['bytes_match_stopped'] = stopped['bytes_rx'] == rx and stopped['preflight_bytes'] == pf_rx
    if cfg:
        c['budget_reads'] = len(reqs) <= cfg['caps']['reads'] and len(pf) <= B['preflight_max_reads'] and len(col) <= B['scheduled_reads']
        c['budget_bytes'] = rx <= cfg['caps']['bytes_rx'] and pf_rx <= B['preflight_max_bytes']
        c['no_redirect_followed'] = all(not (300 <= (r.get('status') or 0) < 400) for r in reqs[:-1])
        if pf and pstart:
            pf0m, pf0w = pstart['pf0_mono_ns'], pstart['pf0_wall_ms']
            c['preflight_sends_inside_budget'] = all(max((r['send_mono_ns'] - pf0m) / 1e9, r['send_wall_ns'] / 1e9 - pf0w / 1000) + cfg['timeout_s'] <= B['preflight_max_s'] for r in pf)
        if stop:
            c['total_time_within_budget'] = stop['total_rel_ms'] / 1000 <= B['total_max_s'] and (stop.get('total_over_budget_s') or 0) == 0 and (
                stopped is None or (stopped['total_elapsed_mono_s'] <= B['total_max_s'] and (stopped.get('total_over_budget_s') or 0) == 0))  # STOPPED.json follows the final I/O
    sends = sorted((r['send_mono_ns'], r['stream']) for r in reqs)
    gaps_g = [(b[0] - a[0]) // 10**6 for a, b in zip(sends, sends[1:])]
    by_stream = {}
    for t, s in sends: by_stream.setdefault(s, []).append(t)
    gaps_s = {s: min(((b - a) // 10**6 for a, b in zip(v, v[1:])), default=None) for s, v in by_stream.items()}
    rep['run'].update({'min_gap_global_ms': min(gaps_g) if gaps_g else None, 'min_gap_by_stream_ms': gaps_s})
    if cfg:
        sp = cfg['spacing_ms']
        c['global_spacing_ok'] = (not gaps_g) or min(gaps_g) >= sp['global']
        c['stream_spacing_ok'] = all(v is None or v >= sp[s] for s, v in gaps_s.items())
    # ---- preflight recomputation (raw bodies and requests)
    prov = (pstart or {}).get('clock_provenance') or {}
    cal, gate = recompute_preflight(pf, cfg, prov) if cfg else (None, 'NO_CONFIG')
    rep['preflight'] = {'recomputed_gate': gate, 'recomputed': cal, 'clock_provenance': prov,
                        'resolved_slots': None if not calrec else {'a': calrec['blocktime_a']['slot'], 'b': calrec['blocktime_b']['slot']}}
    pf_gate_reason = reason[len('DATA_GATE_PREFLIGHT_'):] if reason and reason.startswith('DATA_GATE_PREFLIGHT_') else None
    if pf_gate_reason is not None:
        budget_stop = gate is not None and gate.startswith('NO_RECEIPT_FOR_')
        consistent = (gate == pf_gate_reason) or (budget_stop and (
            (pf_gate_reason == 'READ_BUDGET' and len(pf) == B['preflight_max_reads']) or
            (pf_gate_reason == 'TIME_BUDGET' and stop is not None and stop['total_rel_ms'] / 1000 + cfg['timeout_s'] > B['preflight_max_s']) or
            (pf_gate_reason == 'BYTE_BUDGET' and pf_rx >= B['preflight_max_bytes'] - 1) or
            (pf_gate_reason.startswith('GUARD_') and any(g.get('phase') == 'preflight' for g in guards))))
        if pf_gate_reason == 'WINDOW_IMPOSSIBLE' and gate is None: consistent = True
        c['preflight_gate_recomputed'] = consistent
        c['no_collection_request_after_preflight_gate'] = not col and start is None
    elif reason in ('DISK_GUARD', 'STUDY_SIZE_CAP') and not pf:
        c['no_request_before_disk_or_size_stop'] = not reqs
    else:
        c['preflight_passed_recomputed'] = gate is None and calrec is not None
        if gate is None and calrec is not None:
            same = lambda x: (abs(cal['r_ref'] - x['r_ref']) < 1e-9 and abs(cal['r_perf'] - x['r_perf']) < 1e-9 and abs(cal['r_chain'] - x['r_chain']) < 1e-9 and
                              cal['slot_a'] == x['blocktime_a']['slot'] and cal['slot_b'] == x['blocktime_b']['slot'] and abs(cal['chain_lag_s'] - x['chain_lag_s']) < 1e-9)
            c['calibration_matches_recompute'] = same(calrec) and (stopped is None or (stopped.get('calibration') is not None and same(stopped['calibration']))) \
                and (start is None or abs(start['r_ref'] - cal['r_ref']) < 1e-9)
            if not c['calibration_matches_recompute']: P.append('calibration records differ from the recomputed preflight')
    r_ref = cal['r_ref'] if cal else None
    # ---- collection: every fact recomputed from raw requests and replies
    all_valid = False
    rep['data_quality'] = {'metrics': {}, 'missed_tasks': []}
    if start is not None and cfg:
        t0 = start['t0_mono_ns']
        c['fresh_send_deadlines_held'] = all((r['series'], r['occ'], r['label']) in sched and
                                             sched[(r['series'], r['occ'], r['label'])][0] <= r['send_mono_ns'] - t0 <= sched[(r['series'], r['occ'], r['label'])][1] for r in col)
        c['no_collection_send_at_or_after_window'] = all(r['send_mono_ns'] - t0 < cfg['wall_cap_s'] * 10**9 for r in col)
        c['preflight_elapsed_within_budget'] = start['preflight_elapsed_s'] <= B['preflight_max_s'] and start.get('preflight_elapsed_wall_s', 0) <= B['preflight_max_s']
        states, date_states, viol, outcome, count = [], [], [], {}, {}
        last_gma = None
        for r in col:
            key = (r['series'], r['occ'], r['label']); count[key] = count.get(key, 0) + 1
            if key not in sched: P.append('unscheduled receipt at seq %s' % r['seq']); continue
            want = expected_request(cfg, r['label'], last_gma['slot'] if last_gma else None)
            if want is None: P.append('request without a recomputable form (clock read without a valid state source) at seq %s' % r['seq'])
            elif (r.get('method'), r.get('url'), r.get('req_body')) != want: P.append('request differs from the frozen config at seq %s' % r['seq'])
            v, why, slot = recompute_receipt(r, cfg, last_gma['slot'] if last_gma else None)
            if (v, why, slot) != (bool(r.get('valid')), r.get('valid_reason'), r.get('slot')):
                P.append('recorded validity/reason/slot differ from the raw reply at seq %s' % r['seq'])
            outcome[key] = 'ok' if v else 'invalid'
            cached, d, ok = header_check(rule['server_date'], r)
            if (r.get('cached'), r.get('date_ms'), r.get('date_window_ok')) != (cached, d, ok): P.append('recorded header classification differs at seq %s' % r['seq'])
            if r['stream'] == 'rpc' and (cached or ok is False): viol.append(('header', r['seq']))
            if r['label'] == 'state_gma' and v:
                st = {'seq': r['seq'], 'slot': slot, 'recv_mono_ns': r['recv_mono_ns'], 'recv_wall_ns': r['recv_wall_ns'], 'date_ms': d}
                if last_gma is not None and r_ref is not None:
                    bad = interval_decision(rule, r_ref, slot - last_gma['slot'], (st['recv_mono_ns'] - last_gma['recv_mono_ns']) / 1e9,
                                            (st['recv_wall_ns'] - last_gma['recv_wall_ns']) / 1e9)
                    if (bad or []) != ((r.get('interval_check') or {}).get('fail_bases') or []): P.append('interval decision mismatch at seq %s' % r['seq'])
                    if bad: viol.append(('interval', r['seq']))
                states.append(st); last_gma = st
                if d is not None and not cached and ok: date_states.append(st)
            if r['label'] == 'clock_blocktime' and v:
                src = None
                for x in states:  # the latest valid state receipt before this clock read
                    if x['seq'] < r['seq']: src = x
                res = json.loads(r['body'])['result']
                if src is None: P.append('clock read without a valid state source at seq %s' % r['seq'])
                else:
                    if r.get('chain_lag_state_seq') != src['seq'] or r.get('chain_lag_slot') != src['slot']:
                        P.append('clock source differs: recorded seq %s slot %s, recomputed seq %s slot %s (seq %s)' % (r.get('chain_lag_state_seq'), r.get('chain_lag_slot'), src['seq'], src['slot'], r['seq']))
                    lag = src['recv_wall_ns'] / 1e9 - res
                    if r.get('chain_lag_s') is None or abs(r['chain_lag_s'] - lag) > 0.0015: P.append('recorded chain lag differs at seq %s' % r['seq'])
                    if not rule['chain_lag_window_s'][0] <= lag <= rule['chain_lag_window_s'][1]: viol.append(('chain_lag', r['seq']))
        for r in misses:
            key = (r['series'], r['occ'], r['label']); count[key] = count.get(key, 0) + 1
            if key not in sched: P.append('unscheduled miss at seq %s' % r['seq'])
            outcome[key] = 'missed'
        for lab in (unrun or {}).get('labels', []):
            try:
                s_occ, l = lab.split(':', 1); s_name, occ = s_occ.split('#'); key = (s_name, int(occ), l)
            except ValueError:
                P.append('unparseable unrun label %s' % lab); continue
            count[key] = count.get(key, 0) + 1
            if key not in sched: P.append('unscheduled unrun entry %s' % lab)
        dup = sorted('%s#%d:%s' % k for k, n in count.items() if n > 1); lost = sorted('%s#%d:%s' % k for k in sched if k not in count)
        if dup: P.append('tasks with more than one outcome: %s' % ', '.join(dup[:5]))
        if lost: P.append('scheduled tasks without any outcome: %s' % ', '.join(lost[:5]))
        st_status, st_fails = audit_status(rule, r_ref, states, date_states)
        rep['collection'] = {'valid_state_samples': len(states), 'date_bearing_state_samples': len(date_states), 'rule_violations': viol,
                             'final_audit_recomputed': {'status': st_status, 'fails': st_fails}, 'final_audit_recorded': (stopped or {}).get('final_audit')}
        c['interval_decisions_match_recorder'] = not any(p.startswith('interval decision mismatch') for p in P)
        c['final_audit_matches_recorder'] = stopped is None or ((stopped.get('final_audit') or {}).get('status') == st_status)
        c['every_rule_violation_stopped_the_run'] = all(any(g['seq'] > v[1] for g in guards) for v in viol) if viol else True
        c['final_audit_pass'] = st_status == 'PASS'
        if reason == 'COMPLETED':
            c['full_window_held'] = stop is not None and max(stop['rel_ms'], stop['wall_ms'] - start['t0_wall_ms']) >= cfg['wall_cap_s'] * 1000
        units = {}
        for (s_name, occ, lab) in sched: units.setdefault(unit_of(s_name, occ, lab), []).append((s_name, occ, lab))
        metrics = {k: {'expected': v, 'valid': 0, 'invalid': 0, 'missed': 0, 'not_run': 0} for k, v in expected.items()}
        for key, members in units.items():
            outs = [outcome.get(m) for m in members]
            if all(o == 'ok' for o in outs): kind = 'valid'
            elif any(o == 'missed' for o in outs): kind = 'missed'
            elif any(o == 'invalid' for o in outs): kind = 'invalid'
            else: kind = 'not_run'
            if key[0] in metrics: metrics[key[0]][kind] += 1
        rep['data_quality'] = {'metrics': metrics, 'missed_tasks': [{k: r.get(k) for k in ('series', 'occ', 'label', 'reason', 'due_rel_ms', 'deadline_rel_ms', 'now_rel_ms')} for r in misses]}
        if stopped:
            c['metrics_match_stopped'] = all(stopped['metrics'].get(k, {}).get(x) == v[x] for k, v in metrics.items() for x in ('expected', 'valid', 'missed', 'invalid', 'not_run'))
        all_valid = bool(metrics) and all(v['valid'] == v['expected'] for v in metrics.values())
    # ---- verdict: semantic problems always gate
    gate_checks = ('journal_integrity', 'stopped_marker_present', 'stopped_file_hashes_match', 'stopped_seq_and_head_match', 'reads_match_stopped', 'bytes_match_stopped',
                   'journal_config_matches_frozen', 'run_lock_config_matches_frozen', 'stopped_config_matches_frozen', 'recorder_version_matches_config')
    integrity = all(c.get(k, False) for k in gate_checks)
    clean = not P
    rep['semantic_problem_count'] = len(P)
    if pf_gate_reason is not None and integrity and clean and c.get('preflight_gate_recomputed') and c.get('no_collection_request_after_preflight_gate'):
        verdict = 'DATA GATE (preflight: %s; no scheduled request sent)' % pf_gate_reason
    elif reason in ('DISK_GUARD', 'STUDY_SIZE_CAP') and not reqs and integrity and clean:
        verdict = 'DATA GATE (%s before any request)' % reason
    elif reason in ROUTE_GATES and integrity and clean:
        verdict = 'DATA GATE (%s: public route unavailable under existing no-cost access; no retry)' % reason
    elif all(v for v in c.values()) and clean and reason == 'COMPLETED' and all_valid and not guards and not misses:
        verdict = 'DATA-QUALITY PASS (frozen config matched; facts recomputed from raw bodies; every expected sample valid; no guard, miss or problem; budgets and full window held)'
    else:
        verdict = 'DATA-QUALITY FAIL (%s)' % ', '.join([k for k, v in c.items() if not v] + ([reason] if reason and reason != 'COMPLETED' else [])
                                                      + ([] if all_valid else ['expected samples missing or invalid']) + (['guards: ' + ','.join(rep['run']['guards'])] if guards else [])
                                                      + (['%d semantic problem(s)' % len(P)] if P else []))
    rep['verdict'] = verdict
    if close_crashed:
        if stopped: raise SystemExit('run has STOPPED.json; nothing to close')
        closure = {'closed_after_crash': True, 'journal_records': len(recs), 'last_seq': last_seq, 'head_sha256': head, 'torn_tail': torn, 'problems': P}
        fd = os.open(os.path.join(run_dir, 'CLOSED_AFTER_CRASH.json'), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        os.write(fd, json.dumps(closure, indent=1, sort_keys=True).encode() + b'\n'); os.fsync(fd); os.close(fd)
        rep['closed_after_crash'] = True
    return rep


def main():
    a = sys.argv
    if len(a) < 2 or '--config' not in a: raise SystemExit(__doc__)
    run_dir = a[1]
    frozen = json.load(open(a[a.index('--config') + 1]))
    out_fn = a[a.index('--out') + 1] if '--out' in a else None
    rep = verify(run_dir, frozen_config=frozen, close_crashed='--close-crashed' in a)
    txt = json.dumps(rep, indent=1, sort_keys=True)
    if out_fn: open(out_fn, 'w').write(txt + '\n')
    print(txt)


if __name__ == '__main__':
    main()
