#!/usr/bin/env python3
"""Timing diagnostic 001: read-only replay of already-recorded clock metadata (standard library only; no network).

usage: python3 -I -B timing_diagnostic_001.py --root <staging root> [--out <file.json>] [--md <file.md>]

Question: was the frozen absolute slot-rate band [1.5, 4.0] slots/s, which stopped pilot-dq-002-native, justified?

Inputs are opened read-only and never modified:
- rec24-20261115T0518Z (LST study raw folder; each segment's sha256 is checked against segments.json). Only RPC clock
  records are used:
    state_gma: result.context.slot, decoded from the context object alone (the account value array is never decoded);
    state_epoch: result.{absoluteSlot, epoch, slotIndex, slotsInEpoch};
    perf_samples: result[0].{slot, numSlots, samplePeriodSecs};
    clock_blocktime: meta.slot and the integer result.
  The response text of quote, ticker and DEX records is never decoded or inspected. No price, amount, discount,
  target, forecast or alpha field is read.
- pilot-dq-002-native journal: recorder-extracted fields only (labels, times, HTTP Date and cf-cache-status headers,
  the recorded `slot`), plus the getEpochInfo body's epoch counters. Jupiter rows contribute only the recorded
  contextSlot; their quote bodies are not read.

Time bases are kept apart:
- local wall: Date.now (rec24) and time.time (pilot);
- local monotonic: performance.timeOrigin + performance.now (rec24) and time.monotonic (pilot);
- server HTTP Date: 1 s resolution, truncated;
- chain time: getBlockTime, a stake-weighted mean of validators' vote timestamps, 1 s resolution;
- node processing rate: getRecentPerformanceSamples numSlots / samplePeriodSecs;
- official target: the published slot-time schedule.
"""
import bisect, datetime, email.utils, gzip, hashlib, json, os, statistics, sys

VERSION = 'timing-diagnostic-001'
FROZEN_BAND = [1.5, 4.0]
OFFICIAL = {
    'source': 'https://solana.com/upgrades/reduced-slot-times (read 2026-11-15)',
    'simd': 'SIMD-0525',
    'slot_ms_before_reductions': 400, 'nominal_slots_per_s_before_reductions': 2.5,
    'steps_mainnet': [{'date': '2026-08-21', 'epoch': 1020, 'start_slot': 440640000, 'slot_ms': 350},
                      {'date': '2026-08-28', 'epoch': 1024, 'start_slot': 442368000, 'slot_ms': 300},
                      {'date': '2026-09-18', 'epoch': 1037, 'start_slot': 447984000, 'slot_ms': 250},
                      {'date': '2026-10-09', 'epoch': 1053, 'start_slot': 454896000, 'slot_ms': 200}],
    'slot_ms_now': 200, 'nominal_slots_per_s_now': 5.0,
    'epoch_200ms': 1053, 'epoch_200ms_start_slot': 454896000, 'activation_utc_approx': '2026-10-09T14:35:00Z',
    'slots_per_epoch': 432000,
}
DOCS = ['https://solana.com/upgrades/reduced-slot-times', 'https://solana.com/docs/rpc/http/getrecentperformancesamples',
        'https://solana.com/docs/rpc/http/getblocktime', 'https://solana.com/docs/rpc/http/getepochinfo', 'https://solana.com/docs/rpc']
REC24 = 'data/sol-lst-discount-state-20261115/raw/rec24-20261115T0518Z'
P002_DIR = 'data/lst-recorder-v2-20261115/runs/pilot-dq-002-native'
HEALTHY = {'dwall_min_s': 50.0, 'dwall_max_s': 70.0, 'abs_wall_minus_mono_max_s': 1.0}
SUSPENDED_MIN_S = 1.0          # wall advanced at least this much more than monotonic: the Mac was asleep inside the interval
RUN_MIN_INTERVALS = 10         # healthy runs of at least ten consecutive one-minute intervals
CLOCK_MIN_DT_S = 300           # chain-time pairs at least five minutes apart
AGREE_REL = 0.05               # independent references must agree within 5% (relative to their median)
P002_CONFIG = 'data/lst-recorder-v2-20261115/pilot-dq-002-native.config.json'
# Proposed rule-v1 interval-guard constants (authoritative copy: clock-coverage-calibration-rule-v1.json); used here only for a design check on rec24.
RULE_V1 = {'allow_slots_abs': 25, 'allow_rel': 0.05, 'min_interval_s': 30, 'wall_mono_divergence_max_s': 2.0}
_DEC = json.JSONDecoder()


def iso(sec): return datetime.datetime.fromtimestamp(sec, datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%S.%fZ')[:-5] + 'Z'
def ts(s): return datetime.datetime.strptime(s, '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=datetime.timezone.utc).timestamp()
def r4(x): return None if x is None else round(x, 4)


def dist(v):
    v = sorted(x for x in v if x is not None)
    if not v: return {'n': 0}
    q = lambda p: v[min(len(v) - 1, max(0, int(round(p * (len(v) - 1)))))]
    med = statistics.median(v)
    return {'n': len(v), 'min': r4(v[0]), 'p01': r4(q(0.01)), 'p05': r4(q(0.05)), 'median': r4(med), 'p95': r4(q(0.95)), 'p99': r4(q(0.99)),
            'max': r4(v[-1]), 'mad': r4(statistics.median([abs(x - med) for x in v]))}


def share_le(v, x):
    v = [y for y in v if y is not None]
    return r4(sum(1 for y in v if y <= x) / len(v)) if v else None


def context_slot(text):
    """result.context.slot from a getMultipleAccounts response, decoding only the context object (never the account values)."""
    key = '"context"'
    i = text.find(key)
    if i < 0 or text.find(key, i + 1) >= 0: return None
    j = text.find('{', i)
    if j < 0 or text[i + len(key):j].strip() != ':': return None
    obj, _ = _DEC.raw_decode(text, j)
    s = obj.get('slot') if isinstance(obj, dict) else None
    return s if isinstance(s, int) else None


def rpc_result(text):
    try: return json.loads(text).get('result')
    except Exception: return None


# ---------------------------------------------------------------- rec24
def load_rec24(root):
    d = os.path.join(root, REC24)
    man = json.load(open(os.path.join(d, 'segments.json')))
    gma, epo, perf, clk, seg_sha = [], [], [], [], []
    n = 0
    for k in sorted(int(x) for x in man):
        b = open(os.path.join(d, 'seg-%04d.ndjson.gz' % k), 'rb').read()
        h = hashlib.sha256(b).hexdigest()
        if h != man[str(k)]['sha256']: raise SystemExit('rec24 segment %d: sha256 mismatch' % k)
        seg_sha.append(h)
        for line in gzip.decompress(b).split(b'\n'):
            if not line: continue
            n += 1
            r = json.loads(line)
            if r.get('stream') != 'rpc': continue
            lab, st, t = r.get('label'), r.get('status'), r.get('text') or ''
            base = {'seq': r['seq'], 'send_ms': r['send_ms'], 'recv_ms': r['recv_ms'], 'mono_send_ms': r.get('perf_send_ms'), 'mono_ms': r.get('perf_ms'), 'status': st}
            if lab == 'state_gma':
                gma.append(dict(base, slot=context_slot(t) if st == 200 else None))
            elif lab == 'state_epoch':
                res = rpc_result(t) if st == 200 else None
                if isinstance(res, dict): epo.append(dict(base, **{f: res.get(f) for f in ('absoluteSlot', 'epoch', 'slotIndex', 'slotsInEpoch')}))
            elif lab == 'perf_samples':
                res = rpc_result(t) if st == 200 else None
                if isinstance(res, list) and res and isinstance(res[0], dict):
                    perf.append(dict(base, **{f: res[0].get(f) for f in ('slot', 'numSlots', 'samplePeriodSecs')}))
            elif lab == 'clock_blocktime':
                res = rpc_result(t) if st == 200 else None
                clk.append(dict(base, slot=(r.get('meta') or {}).get('slot'), block_time=res if isinstance(res, int) and not isinstance(res, bool) else None))
    return {'records': n, 'segments': len(seg_sha), 'segment_sha256': seg_sha, 'gma': gma, 'epoch': epo, 'perf': perf, 'clock': clk}


def rec24_analysis(R):
    out = {}
    g = [x for x in R['gma'] if isinstance(x['slot'], int)]
    out['state_gma'] = {'records': len(R['gma']), 'valid_context_slot': len(g), 'first_utc': iso(g[0]['recv_ms'] / 1000), 'last_utc': iso(g[-1]['recv_ms'] / 1000),
                        'first_slot': g[0]['slot'], 'last_slot': g[-1]['slot']}
    rows = []
    for a, b in zip(g, g[1:]):
        dw = (b['recv_ms'] - a['recv_ms']) / 1000; dm = (b['mono_ms'] - a['mono_ms']) / 1000; ds = b['slot'] - a['slot']; sus = dw - dm
        if HEALTHY['dwall_min_s'] <= dw <= HEALTHY['dwall_max_s'] and abs(sus) < HEALTHY['abs_wall_minus_mono_max_s']: cls = 'healthy'
        elif sus >= SUSPENDED_MIN_S: cls = 'suspended'
        elif dw > HEALTHY['dwall_max_s']: cls = 'awake_gap'
        else: cls = 'other'
        rows.append({'from_utc': iso(a['recv_ms'] / 1000), 'to_utc': iso(b['recv_ms'] / 1000), 'dslot': ds, 'dwall_s': round(dw, 3), 'dmono_s': round(dm, 3),
                     'wall_minus_mono_s': round(sus, 3), 'rate_wall': r4(ds / dw) if dw > 0 else None, 'rate_mono': r4(ds / dm) if dm > 0 else None, 'class': cls})
    by = {c: [r for r in rows if r['class'] == c] for c in ('healthy', 'suspended', 'awake_gap', 'other')}
    H = by['healthy']
    hm = [r['rate_mono'] for r in H]
    med = statistics.median(hm) if hm else None
    out['state_intervals'] = {
        'definition': 'consecutive valid getMultipleAccounts (confirmed) context slots; healthy = 50-70 s apart on the wall clock with |wall - monotonic| < 1 s; '
                      'suspended = wall advanced >= 1 s more than monotonic (the browser monotonic clock stops while the Mac sleeps); awake_gap = > 70 s apart without suspension',
        'counts': {c: len(v) for c, v in by.items()},
        'healthy_rate_mono': dist(hm), 'healthy_rate_wall': dist([r['rate_wall'] for r in H]),
        'healthy_residual_slots_vs_median_rate': dist([r['dslot'] - med * r['dmono_s'] for r in H]) if med else None,
        'suspended': {'rate_wall': dist([r['rate_wall'] for r in by['suspended']]), 'rate_mono': dist([r['rate_mono'] for r in by['suspended']]),
                      'wall_minus_mono_s': dist([r['wall_minus_mono_s'] for r in by['suspended']]),
                      'total_wall_minus_mono_s_all_intervals': round(sum(r['wall_minus_mono_s'] for r in rows), 1),
                      'intervals': [{k: r[k] for k in ('from_utc', 'to_utc', 'dwall_s', 'dmono_s', 'wall_minus_mono_s', 'rate_wall', 'rate_mono')} for r in by['suspended']]},
        'awake_gap': {'rate_wall': dist([r['rate_wall'] for r in by['awake_gap']]), 'rate_mono': dist([r['rate_mono'] for r in by['awake_gap']]),
                      'largest': sorted(({k: r[k] for k in ('from_utc', 'to_utc', 'dwall_s', 'rate_wall', 'rate_mono')} for r in by['awake_gap']), key=lambda r: -r['dwall_s'])[:5]},
        'other': [{k: r[k] for k in ('from_utc', 'to_utc', 'dwall_s', 'dmono_s', 'rate_wall', 'rate_mono')} for r in by['other']],
    }
    # healthy runs: maximal runs of consecutive healthy intervals
    runs, cur = [], []
    for r in rows:
        if r['class'] == 'healthy': cur.append(r)
        else:
            if cur: runs.append(cur)
            cur = []
    if cur: runs.append(cur)
    lr = []
    for run in runs:
        if len(run) < RUN_MIN_INTERVALS: continue
        ds = sum(r['dslot'] for r in run); dw = sum(r['dwall_s'] for r in run); dm = sum(r['dmono_s'] for r in run)
        lr.append({'from_utc': run[0]['from_utc'], 'to_utc': run[-1]['to_utc'], 'intervals': len(run), 'dslot': ds, 'dwall_s': round(dw, 1), 'dmono_s': round(dm, 1),
                   'rate_wall': r4(ds / dw), 'rate_mono': r4(ds / dm)})
    out['healthy_runs'] = {'definition': 'maximal runs of >= %d consecutive healthy intervals; endpoint rate over the run' % RUN_MIN_INTERVALS,
                           'n': len(lr), 'rate_mono': dist([x['rate_mono'] for x in lr]), 'runs': lr}
    out['frozen_band_replay_on_rec24_healthy'] = {
        'definition': 'the frozen v2 slot-rate guard ([1.5, 4.0] slots/s on the monotonic base, intervals >= 30 s) replayed on rec24 healthy one-minute intervals',
        'n': len(hm), 'above_max': sum(1 for x in hm if x > FROZEN_BAND[1]), 'below_min': sum(1 for x in hm if x < FROZEN_BAND[0]),
        'share_tripped': r4(sum(1 for x in hm if not FROZEN_BAND[0] <= x <= FROZEN_BAND[1]) / len(hm)) if hm else None}
    # PERF
    P = [x for x in R['perf'] if isinstance(x.get('numSlots'), int) and isinstance(x.get('samplePeriodSecs'), int) and x['samplePeriodSecs'] > 0]
    out['perf_samples'] = {
        'definition': 'getRecentPerformanceSamples (limit 1) every 30 min: the newest 60-second sample of the serving node; rate = numSlots / samplePeriodSecs '
                      '(official: "recent 60-second performance samples ... the number of transactions and slots recorded in that time window")',
        'records_valid': len(P), 'samplePeriodSecs_values': sorted({x['samplePeriodSecs'] for x in P}), 'numSlots': dist([x['numSlots'] for x in P]),
        'rate': dist([x['numSlots'] / x['samplePeriodSecs'] for x in P]),
        'rows': [{'recv_utc': iso(x['recv_ms'] / 1000), 'sample_slot': x['slot'], 'numSlots': x['numSlots'], 'samplePeriodSecs': x['samplePeriodSecs'],
                  'rate': r4(x['numSlots'] / x['samplePeriodSecs'])} for x in P]}
    # CLOCK
    C = R['clock']
    cu, seen = [], set()
    for x in C:
        if isinstance(x['slot'], int) and x['block_time'] is not None and x['slot'] not in seen:
            seen.add(x['slot']); cu.append(x)
    gbs = {x['slot']: x for x in g}
    pairs = []
    for a, b in zip(cu, cu[1:]):
        dT = b['block_time'] - a['block_time']; ds = b['slot'] - a['slot']
        if dT < CLOCK_MIN_DT_S or ds <= 0: continue
        drift = ((b['recv_ms'] - b['mono_ms']) - (a['recv_ms'] - a['mono_ms'])) / 1000
        ga, gb = gbs.get(a['slot']), gbs.get(b['slot'])
        row = {'from_slot': a['slot'], 'to_slot': b['slot'], 'dslot': ds, 'dchain_s': dT, 'rate_chain': r4(ds / dT)}
        if ga and gb:
            row['dwall_gma_s'] = round((gb['recv_ms'] - ga['recv_ms']) / 1000, 3); row['dmono_gma_s'] = round((gb['mono_ms'] - ga['mono_ms']) / 1000, 3)
            row['wall_minus_chain_s'] = round(row['dwall_gma_s'] - dT, 3); row['mono_minus_chain_s'] = round(row['dmono_gma_s'] - dT, 3)
            row['local_suspension_s'] = round(row['dwall_gma_s'] - row['dmono_gma_s'], 1)   # between the receipts that returned the two slots
        else:
            row['local_suspension_s'] = round(drift, 1)                                      # between the two clock receipts
        pairs.append(row)
    lag = [gbs[x['slot']]['recv_ms'] / 1000 - x['block_time'] for x in cu if x['slot'] in gbs]
    awake = [p for p in pairs if p['local_suspension_s'] < SUSPENDED_MIN_S]; across = [p for p in pairs if p['local_suspension_s'] >= SUSPENDED_MIN_S]
    out['clock_blocktime'] = {
        'definition': 'getBlockTime(slot) every 10 min on the latest state slot (retry slot-10 if null): official "estimated production time ... stake-weighted mean of the Vote '
                      'timestamps", Unix seconds; pairs of consecutive distinct slots >= %d s apart in chain time' % CLOCK_MIN_DT_S,
        'records': len(C), 'null_or_invalid': sum(1 for x in C if x['block_time'] is None), 'valid_distinct_slots': len(cu), 'pairs': len(pairs),
        'pairs_awake': len(awake), 'pairs_spanning_local_suspension': len(across),
        'rate_chain_all': dist([p['rate_chain'] for p in pairs]), 'rate_chain_awake_pairs': dist([p['rate_chain'] for p in awake]),
        'rate_chain_pairs_spanning_local_suspension': dist([p['rate_chain'] for p in across]),
        'wall_minus_chain_s_awake_pairs': dist([p.get('wall_minus_chain_s') for p in awake]),
        'wall_minus_chain_s_pairs_spanning_suspension': dist([p.get('wall_minus_chain_s') for p in across]),
        'mono_minus_chain_s_pairs_spanning_suspension': dist([p.get('mono_minus_chain_s') for p in across]),
        'gma_receipt_minus_block_time_s': dist(lag),
        'gma_receipt_minus_block_time_note': 'local wall time at which the provider returned confirmed slot s, minus the chain time of s; mixes confirmation lag, network '
                                             'latency, vote-timestamp bias and 1-s truncation; a stable small value means the local wall clock tracked chain time',
        'whole_span': ({'from_slot': cu[0]['slot'], 'to_slot': cu[-1]['slot'], 'dchain_s': cu[-1]['block_time'] - cu[0]['block_time'],
                        'rate_chain': r4((cu[-1]['slot'] - cu[0]['slot']) / (cu[-1]['block_time'] - cu[0]['block_time']))} if len(cu) >= 2 else None),
        'pairs_rows': pairs}
    # EPOCH
    E = [x for x in R['epoch'] if all(isinstance(x.get(f), int) for f in ('absoluteSlot', 'epoch', 'slotIndex', 'slotsInEpoch'))]
    def sched(x): return x['slotsInEpoch'] == OFFICIAL['slots_per_epoch'] and x['absoluteSlot'] - x['slotIndex'] == OFFICIAL['epoch_200ms_start_slot'] + (x['epoch'] - OFFICIAL['epoch_200ms']) * OFFICIAL['slots_per_epoch']
    recv = [x['recv_ms'] for x in g]
    pe = []
    for x in E:
        k = bisect.bisect_right(recv, x['send_ms']) - 1
        if k >= 0 and 0 <= x['send_ms'] - recv[k] < 5000:
            a = g[k]; pe.append({'d_slot': x['absoluteSlot'] - a['slot'], 'd_recv_s': (x['recv_ms'] - a['recv_ms']) / 1000})
    out['epoch_counters'] = {
        'definition': 'getEpochInfo (confirmed) sent right after each state getMultipleAccounts; official: epochs are a fixed 432,000 slots',
        'records_valid': len(E), 'epochs_seen': sorted({x['epoch'] for x in E}), 'epoch_start_slots_seen': sorted({x['absoluteSlot'] - x['slotIndex'] for x in E}),
        'slotsInEpoch_values': sorted({x['slotsInEpoch'] for x in E}), 'all_match_official_schedule': all(sched(x) for x in E),
        'paired_with_preceding_gma': len(pe), 'epoch_minus_gma_slot': dist([p['d_slot'] for p in pe]), 'epoch_minus_gma_recv_s': dist([p['d_recv_s'] for p in pe]),
        'epoch_minus_gma_residual_slots': dist([p['d_slot'] - med * p['d_recv_s'] for p in pe]) if med else None,
        'negative_d_slot': sum(1 for p in pe if p['d_slot'] < 0),
        'residual_note': 'd_slot minus (healthy median rate x receipt gap): the slot offset between two requests about 1 s apart (commitment lag and backend differences)'}
    # anchor since the official 200 ms activation
    t_act = ts(OFFICIAL['activation_utc_approx'])
    out['since_official_200ms_activation'] = {
        'note': 'rate = (slot - 454,896,000) / (receipt time - 2026-10-09T14:35Z); the official time is approximate, and a 30-minute error changes the rate by under 0.06%',
        'first': {'slot': g[0]['slot'], 'utc': iso(g[0]['recv_ms'] / 1000), 'rate': r4((g[0]['slot'] - OFFICIAL['epoch_200ms_start_slot']) / (g[0]['recv_ms'] / 1000 - t_act))},
        'last': {'slot': g[-1]['slot'], 'utc': iso(g[-1]['recv_ms'] / 1000), 'rate': r4((g[-1]['slot'] - OFFICIAL['epoch_200ms_start_slot']) / (g[-1]['recv_ms'] / 1000 - t_act))}}
    return out, hm, rows


def rule_v1_design_check(rows, r_ref):
    """Replay the proposed rule-v1 interval guard on rec24 intervals (design check only; pilot-dq-002-native is not used)."""
    J, k, m = RULE_V1['allow_slots_abs'], RULE_V1['allow_rel'], RULE_V1['min_interval_s']
    def ok(ds, dt):
        exp = r_ref * dt
        return abs(ds - exp) <= max(J, k * exp)
    def trips(r):
        if max(r['dmono_s'], r['dwall_s']) < m: return None
        return not (ok(r['dslot'], r['dmono_s']) and ok(r['dslot'], r['dwall_s']))
    H = [r for r in rows if r['class'] == 'healthy']; S = [r for r in rows if r['class'] == 'suspended']
    hs = [trips(r) for r in H]; ss = [(trips(r), r['wall_minus_mono_s'] > RULE_V1['wall_mono_divergence_max_s']) for r in S]
    half = max(J / 60, k * r_ref)
    return {'definition': 'proposed clock-coverage-calibration-rule-v1 interval guard: for consecutive valid state samples with max(dmono, dwall) >= %d s, require '
                          '|dslot - r_ref x dt| <= max(%d slots, %.0f%% of r_ref x dt) on both the monotonic and the wall base; r_ref = the diagnostic reference median; '
                          'the existing 2-s wall-versus-monotonic guard shown alongside' % (m, J, 100 * k),
            'r_ref': r4(r_ref), 'band_at_60s_slots_per_s': [r4(r_ref - half), r4(r_ref + half)],
            'healthy_intervals': len(H), 'healthy_tripped': sum(1 for x in hs if x),
            'suspended_intervals': len(S), 'suspended_eligible': sum(1 for t, _ in ss if t is not None),
            'suspended_eligible_under_2_0_1_rule_dmono_ge_30s': sum(1 for r in S if r['dmono_s'] >= m),
            'suspended_tripped_slot_rule': sum(1 for t, _ in ss if t), 'suspended_tripped_wall_mono_guard': sum(1 for _, w in ss if w),
            'suspended_tripped_either': sum(1 for t, w in ss if t or w), 'suspended_missed_by_both': sum(1 for t, w in ss if not t and not w)}


# ---------------------------------------------------------------- pilot-dq-002-native
def pilot002(root, rec24_healthy_mono):
    d = os.path.join(root, P002_DIR); p = os.path.join(d, 'journal-000.ndjson')
    raw = open(p, 'rb').read()
    recs = [json.loads(l) for l in raw.split(b'\n') if l]
    start = next(r for r in recs if r.get('kind') == 'start')
    guard = next((r for r in recs if r.get('kind') == 'guard'), None)
    stop = next((r for r in recs if r.get('kind') == 'stop'), None)
    req = [r for r in recs if r.get('kind') == 'req']
    t0 = start['t0_wall_ms']
    out = {'journal_sha256': hashlib.sha256(raw).hexdigest(), 'stopped_json_sha256': hashlib.sha256(open(os.path.join(d, 'STOPPED.json'), 'rb').read()).hexdigest(),
           'version': start.get('version'), 'config_sha256': start.get('config_sha256'), 't0_utc': iso(t0 / 1000), 't0_boot_ms': start.get('t0_boot_ms'),
           'guard': {'guard': guard.get('guard'), 'detail': guard.get('detail')} if guard else None, 'stop_reason': stop.get('reason') if stop else None,
           'reads': len(req), 'frozen_guards_in_journal': {k: (start.get('config') or {}).get('guards', {}).get(k) for k in ('slot_rate_min', 'slot_rate_max', 'slot_rate_min_interval_s', 'wall_mono_divergence_s')}}
    cfg_raw = open(os.path.join(root, P002_CONFIG), 'rb').read()
    canon = hashlib.sha256(json.dumps(json.loads(cfg_raw), sort_keys=True, separators=(',', ':')).encode()).hexdigest()
    out['frozen_config_file_sha256'] = hashlib.sha256(cfg_raw).hexdigest(); out['frozen_config_canonical_json_sha256'] = canon
    out['journal_config_sha256_is_canonical_json_of_frozen_file'] = canon == start.get('config_sha256')
    rpc = []
    for r in req:
        if r['stream'] != 'rpc': continue
        h = r.get('headers') or {}
        rpc.append({'seq': r['seq'], 'label': r['label'], 'status': r['status'], 'valid_reason': r.get('valid_reason'), 'slot': r.get('slot'),
                    'due_rel_ms': r['due_rel_ms'], 'send_rel_ms': r['send_rel_ms'], 'dur_ms': r['dur_ms'], 'recv_rel_mono_ms': r['send_rel_ms'] + r['dur_ms'],
                    'send_wall_utc': iso(r['send_wall_ms'] / 1000), 'recv_wall_ms': r['recv_wall_ms'], 'recv_wall_minus_t0_ms': r['recv_wall_ms'] - t0,
                    'http_date': h.get('date'), 'cf_cache_status': h.get('cf-cache-status'), 'age': h.get('age'), 'server_offset_ms': r.get('server_offset_ms')})
    out['rpc_rows'] = rpc
    gma = [x for x in rpc if x['label'] == 'state_gma' and x['valid_reason'] == 'OK']
    if len(gma) >= 2:
        a, b = gma[0], gma[-1]
        dm = (b['recv_rel_mono_ms'] - a['recv_rel_mono_ms']) / 1000; dw = (b['recv_wall_ms'] - a['recv_wall_ms']) / 1000
        dd = email.utils.parsedate_to_datetime(b['http_date']).timestamp() - email.utils.parsedate_to_datetime(a['http_date']).timestamp()
        ds = b['slot'] - a['slot']
        rm = ds / dm
        out['gma_pair'] = {'slots': [a['slot'], b['slot']], 'dslot': ds, 'dmono_s': round(dm, 3), 'dwall_s': round(dw, 3), 'wall_minus_mono_ms': round((dw - dm) * 1000),
                           'dserver_date_s': dd, 'rate_mono': r4(rm), 'rate_wall': r4(ds / dw),
                           'rate_server_date_bounds': [r4(ds / (dd + 1)), r4(ds / (dd - 1))] if dd > 1 else None,
                           'reproduces_guard': bool(guard and abs(rm - guard['detail']['slots_per_s']) < 0.005),
                           'note': 'dmono uses send_rel_ms + dur_ms (millisecond floors); the guard used the exact monotonic receipt times'}
        out['rate_vs_rec24_healthy_mono'] = {'share_of_rec24_healthy_intervals_at_or_below': share_le(rec24_healthy_mono, rm),
                                             'inside_rec24_healthy_min_max': bool(rec24_healthy_mono) and min(rec24_healthy_mono) <= rm <= max(rec24_healthy_mono)}
    ep = [x for x in req if x['stream'] == 'rpc' and x['label'] == 'state_epoch' and x.get('valid')]
    if ep:
        res = json.loads(ep[0]['body'])['result']
        e = {f: res.get(f) for f in ('absoluteSlot', 'epoch', 'slotIndex', 'slotsInEpoch')}
        e['matches_official_schedule'] = res['slotsInEpoch'] == OFFICIAL['slots_per_epoch'] and res['absoluteSlot'] - res['slotIndex'] == OFFICIAL['epoch_200ms_start_slot'] + (res['epoch'] - OFFICIAL['epoch_200ms']) * OFFICIAL['slots_per_epoch']
        if gma:
            e['minus_first_gma_slot'] = res['absoluteSlot'] - gma[0]['slot']; e['minus_first_gma_recv_s'] = (ep[0]['recv_wall_ms'] - gma[0]['recv_wall_ms']) / 1000
        e['second_sample_epoch'] = 'not sent: the guard stopped the run after the second getMultipleAccounts'
        out['epoch_sample'] = e
    j = [r for r in req if r['stream'] == 'jup' and isinstance(r.get('slot'), int)]
    if len(j) >= 2:
        xs = [r['recv_wall_ms'] / 1000 for r in j]; ys = [r['slot'] for r in j]; n = len(j); mx, my = sum(xs) / n, sum(ys) / n
        slope = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sum((x - mx) ** 2 for x in xs)
        jj = {'n': n, 'span_wall_s': round(xs[-1] - xs[0], 3), 'dslot': ys[-1] - ys[0], 'endpoint_rate_wall': r4((ys[-1] - ys[0]) / (xs[-1] - xs[0])),
              'least_squares_rate_wall': r4(slope), 'monotone_nondecreasing': all(b >= a for a, b in zip(ys, ys[1:])),
              'note': 'recorder-extracted Jupiter contextSlot only (a second, independent provider); no quote field read'}
        if len(gma) >= 2:
            a, b = gma[0], gma[-1]; ta, tb = a['recv_wall_ms'] / 1000, b['recv_wall_ms'] / 1000
            off = [y - (a['slot'] + (b['slot'] - a['slot']) * (x - ta) / (tb - ta)) for x, y in zip(xs, ys) if ta <= x <= tb]
            jj['minus_gma_interpolated_slots'] = dist(off)
        out['jupiter_context_slot'] = jj
    offs = {}
    for r in req:
        if 'server_offset_ms' in r: offs.setdefault(r['stream'], []).append(r['server_offset_ms'])
    out['server_date_offset_ms'] = {k: dist(v) for k, v in sorted(offs.items())}
    out['notes'] = ['HTTP Date has 1-s resolution and is truncated, so offsets in (-1000, 0] are what an accurate local wall clock shows',
                    'native macOS route: no CLOCK_BOOTTIME (t0_boot_ms is null), so there is no boot-versus-monotonic suspend check on this route']
    return out


# ---------------------------------------------------------------- decision
def decide(A, P):
    refs = {'rec24_state_healthy_median_mono': A['state_intervals']['healthy_rate_mono'].get('median'),
            'rec24_perf_samples_median': A['perf_samples']['rate'].get('median'),
            'rec24_chain_time_median': A['clock_blocktime']['rate_chain_all'].get('median'),
            'official_schedule_anchor_mean_since_2026_10_09': A['since_official_200ms_activation']['last']['rate']}
    vals = [v for v in refs.values() if v]
    med = statistics.median(vals) if vals else None
    spread = (max(vals) - min(vals)) / med if len(vals) >= 2 else None
    agree = len(vals) == 4 and spread <= AGREE_REL
    inside = med is not None and FROZEN_BAND[0] <= med <= FROZEN_BAND[1]
    rep = A['frozen_band_replay_on_rec24_healthy']
    pr = (P.get('gma_pair') or {}).get('rate_mono')
    pin = (P.get('rate_vs_rec24_healthy_mono') or {}).get('inside_rec24_healthy_min_max')
    if not agree:
        verdict, label = 'UNKNOWN: the independent timing references are missing or disagree by more than 5%.', 'UNKNOWN'
    elif inside:
        verdict, label = 'BAND CONSISTENT WITH REFERENCES: the stop needs another explanation, which remains UNKNOWN.', 'CONSISTENT_CAUSE_UNKNOWN'
    else:
        verdict = ('NOT JUSTIFIED: four independent references agree on %.3f slots/s (spread %.1f%%), above the 4.0 ceiling; the frozen band would have tripped on '
                   '%d of %d rec24 healthy one-minute intervals. The ceiling fits the pre-reduction 400 ms regime (2.5 slots/s nominal), not the official 200 ms '
                   'regime in force since 2026-10-09 (5.0 nominal). The pilot reading of %.3f slots/s is %s the rec24 healthy range.'
                   % (med, 100 * spread, rep['above_max'] + rep['below_min'], rep['n'], pr if pr is not None else float('nan'), 'inside' if pin else 'outside'))
        label = 'NOT_JUSTIFIED'
    return {'references_slots_per_s': refs, 'reference_median': r4(med), 'reference_spread_rel': r4(spread), 'references_agree_within': AGREE_REL,
            'references_agree': agree, 'frozen_band': FROZEN_BAND, 'reference_inside_frozen_band': inside, 'official_nominal_now': OFFICIAL['nominal_slots_per_s_now'],
            'reference_over_nominal': r4(med / OFFICIAL['nominal_slots_per_s_now']) if med else None, 'pilot_rate_mono': pr, 'pilot_inside_rec24_healthy_range': pin,
            'verdict_label': label, 'verdict': verdict,
            'not_concluded': ['whether the remaining 535 s of pilot-dq-002-native would have passed its other checks (the run stopped)',
                              'that the provider is faulty or healthy beyond these timing fields',
                              'that the run was a 600-second success: pilot-dq-002-native stays DATA-QUALITY FAIL under its frozen rule',
                              'anything about LST prices, discounts, flows or trading',
                              'why the measured rate sits below the 5.0 nominal (slots running longer than target would explain it, but this was not diagnosed)']}


def main():
    a = sys.argv
    if '--root' not in a: raise SystemExit(__doc__)
    root = a[a.index('--root') + 1]
    out_fn = a[a.index('--out') + 1] if '--out' in a else None
    md_fn = a[a.index('--md') + 1] if '--md' in a else None
    R = load_rec24(root)
    A, hm, rows = rec24_analysis(R)
    P = pilot002(root, hm)
    D = decide(A, P)
    A['rule_v1_design_check'] = rule_v1_design_check(rows, D['reference_median'])
    res = {'version': VERSION, 'reads': 'already-recorded metadata only; no network; inputs opened read-only', 'official_schedule': OFFICIAL, 'official_docs_read_2026_11_15': DOCS,
           'thresholds': {'healthy': HEALTHY, 'suspended_min_s': SUSPENDED_MIN_S, 'run_min_intervals': RUN_MIN_INTERVALS, 'clock_min_dt_s': CLOCK_MIN_DT_S, 'agree_rel': AGREE_REL},
           'inputs': {'rec24_records': R['records'], 'rec24_segments': R['segments'], 'rec24_segments_sha256_verified': True,
                      'rec24_segment_sha256_digest': hashlib.sha256(''.join(R['segment_sha256']).encode()).hexdigest(),
                      'rec24_rpc_counts': {k: len(R[k]) for k in ('gma', 'epoch', 'perf', 'clock')},
                      'pilot_journal_sha256': P['journal_sha256'], 'pilot_stopped_json_sha256': P['stopped_json_sha256']},
           'rec24': A, 'pilot_dq_002_native': P, 'decision': D}
    txt = json.dumps(res, indent=1, sort_keys=True, ensure_ascii=False) + '\n'
    if out_fn: open(out_fn, 'w', encoding='utf-8').write(txt)
    if md_fn: open(md_fn, 'w', encoding='utf-8').write(markdown(res))
    print(json.dumps(D, indent=1, ensure_ascii=False))


def markdown(res):
    D, A, P, I = res['decision'], res['rec24'], res['pilot_dq_002_native'], res['inputs']
    si = A['state_intervals']; hm = si['healthy_rate_mono']; pf = A['perf_samples']; ck = A['clock_blocktime']; ec = A['epoch_counters']
    an = A['since_official_200ms_activation']; rp = A['frozen_band_replay_on_rec24_healthy']; dc = A['rule_v1_design_check']
    g = P.get('gma_pair') or {}; e = P.get('epoch_sample') or {}; j = P.get('jupiter_context_slot') or {}; so = P['server_date_offset_ms']
    sus = si['suspended']; rs = si['healthy_residual_slots_vs_median_rate']; runs = A['healthy_runs']['runs']; ref = D['references_slots_per_s']
    def f(x, n=3): return ('%.' + str(n) + 'f') % x
    def rng(d, n=3): return '%s to %s' % (f(d['min'], n), f(d['max'], n))
    jo = j.get('minus_gma_interpolated_slots') or {}
    L = ['# Timing diagnostic 001: was the frozen slot-rate band [1.5, 4.0] justified?', '',
         '## Verdict',
         '- **%s** for the current 200 ms slot regime. %s' % (D['verdict_label'].replace('_', ' '), D['verdict'].split(': ', 1)[1][:1].upper() + D['verdict'].split(': ', 1)[1][1:]),
         '- The 1.5 floor is not contradicted, but it is uncalibrated: it sits at %.0f%% of the reference rate, so it would flag only a near-halt.' % (100 * 1.5 / D['reference_median']),
         '- **pilot-dq-002-native stays DATA-QUALITY FAIL** under its frozen rule. No threshold was widened, nothing was rerun, and no file of runs 001 or 002 was changed.',
         '- Nothing here concerns LST prices, discounts, flows or trading.', '',
         '## Question',
         '- Pilot dq-002-native (recorder %s, native macOS) stopped after one state interval with `%s`: %d slots over %s s of monotonic time, %s slots/s, above the frozen 4.0 ceiling.' % (
             P['version'], P['stop_reason'], P['guard']['detail']['dslot'], f(P['guard']['detail']['dt_s']), f(P['guard']['detail']['slots_per_s'])),
         '- The band [%s, %s] was introduced in the recorder v2 2.0.0 design (`pilot-dq-001.md`) and carried into 2.0.1. Neither pilot document cites a calibration source, and no recorded rate or official schedule was checked when it was set.' % tuple(D['frozen_band']), '',
         '## What was read',
         '- **rec24** (%d segments, %s records; every segment sha256 verified): clock fields only. That is %d state `getMultipleAccounts` replies (%d with a context slot; the account values are never decoded), %d `getEpochInfo`, %d `getRecentPerformanceSamples` and %d `getBlockTime` replies, with local wall and monotonic receipt times.' % (
             I['rec24_segments'], '{:,}'.format(I['rec24_records']), I['rec24_rpc_counts']['gma'], A['state_gma']['valid_context_slot'], I['rec24_rpc_counts']['epoch'], I['rec24_rpc_counts']['perf'], I['rec24_rpc_counts']['clock']),
         '- **pilot-dq-002-native** journal (sha256 `%s…`): recorder-extracted slots, times, Date and cf-cache-status headers, the `getEpochInfo` counters, and Jupiter `contextSlot` values. No quote body was read.' % P['journal_sha256'][:12],
         '- **Config check:** the journal\'s config hash is the canonical-JSON hash of the frozen config file (`%s…`): %s.' % (P['frozen_config_file_sha256'][:8], P['journal_config_sha256_is_canonical_json_of_frozen_file']),
         '- **Official documents** (read 2026-11-15): Solana reduced slot times (%s), `getRecentPerformanceSamples`, `getBlockTime`, `getEpochInfo`; Python `time`; Apple `mach_absolute_time`.' % res['official_schedule']['simd'],
         '- No request was made to any data provider, and every input was opened read-only.', '',
         '## Time bases, kept apart',
         '| Base | Source | Measures | Resolution and known effects |', '|---|---|---|---|',
         '| Local wall | `Date.now` (rec24), `time.time` (pilot) | civil time on the Mac | 1 ms; NTP slew (pilot: wall ran %d ms ahead of monotonic over 60 s) |' % g.get('wall_minus_mono_ms', 0),
         '| Local monotonic | `performance.now` (rec24), `time.monotonic` (pilot) | elapsed time while awake | sub-ms; stops while the Mac sleeps (rec24 lost %s s); Python uses `mach_absolute_time` on macOS, which Apple documents as not incrementing during sleep |' % '{:,.0f}'.format(sus['total_wall_minus_mono_s_all_intervals']),
         '| Server Date | HTTP `Date` header | the provider\'s civil time | 1 s, truncated: an accurate local clock shows offsets in (−1000, 0] ms |',
         '| Chain time | `getBlockTime(slot)` | stake-weighted mean of validators\' vote timestamps | 1 s; an estimate, independent of the Mac |',
         '| Node rate | `getRecentPerformanceSamples` | slots recorded in the serving node\'s 60-second window | per sample; samplePeriodSecs is the node\'s nominal window |',
         '| Provider slot | `getMultipleAccounts`/`getEpochInfo` (confirmed), Jupiter `contextSlot` | the slot the reply reflects | 1 slot; commitment lag and load-balanced backends differ by a few slots; `cf-cache-status: DYNAMIC` means no CDN cache |',
         '| Official target | solana.com reduced slot times | target slot duration | 200 ms since epoch 1053 (2026-10-09), so 5.0 slots/s nominal; 400 ms before 2026-08-21, so 2.5 nominal |', '',
         '## Four independent references',
         '| Reference | Base | Slots/s |', '|---|---|---|',
         '| rec24 healthy one-minute intervals (n = %d), median | provider slot over local monotonic | %s (p01 %s, p99 %s; range %s) |' % (hm['n'], f(hm['median']), f(hm['p01']), f(hm['p99']), rng(hm)),
         '| rec24 performance samples (n = %d), median | serving node, 60-s windows | %s (range %s) |' % (pf['rate']['n'], f(pf['rate']['median']), rng(pf['rate'])),
         '| rec24 `getBlockTime` pairs ≥ 5 min apart (n = %d), median | chain time | %s (range %s) |' % (ck['rate_chain_all']['n'], f(ck['rate_chain_all']['median']), rng(ck['rate_chain_all'])),
         '| Official anchor: (slot − 454,896,000) since 2026-10-09 ~14:35Z | official schedule and local wall | %s at the last rec24 sample (%s at the first) |' % (f(an['last']['rate']), f(an['first']['rate'])),
         '',
         '- **Agreement:** the spread is %.1f%% of the median %s. That is %.2f of the 5.0 nominal; slots running a little longer than target would produce this, but that was not diagnosed.' % (
             100 * D['reference_spread_rel'], f(D['reference_median']), D['reference_over_nominal']),
         '- **Long healthy runs:** %s.' % '; '.join('%d intervals from %s to %s at %s' % (r['intervals'], r['from_utc'][11:16] + 'Z', r['to_utc'][11:16] + 'Z', f(r['rate_mono'])) for r in runs),
         '- **Epoch counters:** every `getEpochInfo` reply (n = %d) is in epoch %s, which starts at slot %s, with %s slots per epoch. This matches the official schedule: %s.' % (
             ec['records_valid'], ', '.join(map(str, ec['epochs_seen'])), ', '.join('{:,}'.format(x) for x in ec['epoch_start_slots_seen']), ', '.join('{:,}'.format(x) for x in ec['slotsInEpoch_values']), ec['all_match_official_schedule']), '',
         '## The frozen band, replayed',
         '- On rec24\'s %d healthy one-minute intervals, the frozen guard trips **%d of %d** (%d above 4.0, %d below 1.5).' % (rp['n'], rp['above_max'] + rp['below_min'], rp['n'], rp['above_max'], rp['below_min']),
         '- The 4.0 ceiling sits below the slowest healthy minute (%s). The band brackets the pre-reduction 2.5 slots/s and excludes the current 5.0 nominal.' % f(hm['min']), '',
         '## Pilot dq-002-native in context',
         '- **State pair:** slots %s to %s, %d slots. Elapsed time: %s s monotonic (guard %s), %s s wall, %d s by server Date (±1 s).' % (
             '{:,}'.format(g['slots'][0]), '{:,}'.format(g['slots'][1]), g['dslot'], f(g['dmono_s']), f(P['guard']['detail']['dt_s']), f(g['dwall_s']), g['dserver_date_s']),
         '- **Rates:** %s (monotonic), %s (wall), %s to %s (server Date bounds). This reproduces the guard: %s.' % (
             f(g['rate_mono']), f(g['rate_wall']), f(g['rate_server_date_bounds'][0]), f(g['rate_server_date_bounds'][1]), g['reproduces_guard']),
         '- **Against rec24:** %.0f%% of rec24 healthy minutes were at or below %s, which is inside their range %s.' % (
             100 * P['rate_vs_rec24_healthy_mono']['share_of_rec24_healthy_intervals_at_or_below'], f(g['rate_mono']), rng(hm)),
         '- **Paired `getEpochInfo`:** %s s after the first state reply, it was %+d slots ahead, in epoch %d at slotIndex %s. This matches the official schedule: %s. The second sample\'s epoch read was never sent, because the guard stopped the run.' % (
             f(e['minus_first_gma_recv_s']), e['minus_first_gma_slot'], e['epoch'], '{:,}'.format(e['slotIndex']), e['matches_official_schedule']),
         '- **Jupiter `contextSlot`** (an independent provider; %d values over %s s): %s slots/s at the endpoints, %s by least squares. It was ahead of the interpolated PublicNode confirmed slot by %s slots (median; range %s).' % (
             j['n'], f(j['span_wall_s'], 1), f(j['endpoint_rate_wall']), f(j['least_squares_rate_wall']), f(jo['median'], 1), rng(jo, 1)),
         '- **Server Date offsets, in ms:** %s. All are consistent with an accurate local wall clock. RPC `cf-cache-status`: %s.' % (
             '; '.join('%s %s to %s' % (k, f(v['min'], 0), f(v['max'], 0)) for k, v in so.items()), ', '.join(sorted({x['cf_cache_status'] for x in P['rpc_rows'] if x['cf_cache_status']}))),
         '- **No boot clock** (`t0_boot_ms` null) on the native route. The wall-versus-monotonic guard is the remaining local suspend detector.', '',
         '## rec24 clocks and known recording gaps',
         '- **Wall versus chain:** wall elapsed minus chain elapsed between the receipts of the two slots of a `getBlockTime` pair. Over %d awake pairs: median %s s, range %s s. Over %d pairs spanning a Mac sleep: range %s s. The wall clock kept chain time, even across sleep.' % (
             ck['pairs_awake'], f(ck['wall_minus_chain_s_awake_pairs']['median']), rng(ck['wall_minus_chain_s_awake_pairs']), ck['pairs_spanning_local_suspension'], rng(ck['wall_minus_chain_s_pairs_spanning_suspension'])),
         '- **Monotonic versus chain:** across those sleeps, %s s. The browser\'s monotonic clock stopped while the Mac slept, losing %s s in total.' % (
             rng(ck['mono_minus_chain_s_pairs_spanning_suspension'], 0), '{:,.0f}'.format(sus['total_wall_minus_mono_s_all_intervals'])),
         '- **Chain rate is unaffected by local sleep:** %s for awake pairs, %s for pairs spanning a sleep (medians).' % (
             f(ck['rate_chain_awake_pairs']['median']), f(ck['rate_chain_pairs_spanning_local_suspension']['median'])),
         '- **Suspended state intervals:** %d, from about 09:29Z to 16:22Z and 17:37Z to 18:00Z. Their wall-based rate stayed %s; their monotonic-based rate was %s. These are the sleeps behind the rec24 STOP-DATA closure.' % (
             si['counts']['suspended'], rng(sus['rate_wall']), rng(sus['rate_mono'], 1)),
         '- **Provider receipt lag:** a state reply arrived %s s (median; range %s s, n = %d) after the chain time of its confirmed slot.' % (
             f(ck['gma_receipt_minus_block_time_s']['median'], 2), rng(ck['gma_receipt_minus_block_time_s'], 2), ck['gma_receipt_minus_block_time_s']['n']),
         '- **Cross-request offset:** `getEpochInfo` sent about %s s after the state reply was %+d slots ahead (median). %d of %d were behind (minimum %d). The load-balanced provider\'s backends and commitment views differ by a few slots, occasionally about 20.' % (
             f(ec['epoch_minus_gma_recv_s']['median'], 2), int(ec['epoch_minus_gma_slot']['median']), ec['negative_d_slot'], ec['paired_with_preceding_gma'], ec['epoch_minus_gma_slot']['min']),
         '- **One-minute jitter:** healthy-minute slot counts minus the median rate × elapsed time: p01 %s, p99 %s, extremes %s slots.' % (f(rs['p01'], 1), f(rs['p99'], 1), rng(rs, 1)), '',
         '## Secondary finding: check both time bases',
         '- The 2.0.1 check measures Δt on the monotonic clock only, and runs when that Δt ≥ 30 s.',
         '- rec24 scheduled samples by wall time, so a sleep shrank the monotonic Δt: only %d of its %d suspended intervals would have been checked. Recorder v2 schedules by monotonic time, so its state intervals stay about 60 s on that clock and the check would run.' % (
             dc['suspended_eligible_under_2_0_1_rule_dmono_ge_30s'], dc['suspended_intervals']),
         '- The 2-s wall-versus-monotonic guard fires on all %d suspended rec24 intervals.' % dc['suspended_tripped_wall_mono_guard'],
         '- The proposed rule v1 checks both bases whenever either Δt ≥ 30 s. On rec24 it would trip %d of %d healthy minutes and %d of %d suspended intervals; the remaining one is shorter than 30 s on both clocks. Its band at 60 s is %s to %s slots/s. This is a design check: the pilot was not used.' % (
             dc['healthy_tripped'], dc['healthy_intervals'], dc['suspended_tripped_slot_rule'], dc['suspended_intervals'], f(dc['band_at_60s_slots_per_s'][0]), f(dc['band_at_60s_slots_per_s'][1])), '',
         '## Not concluded'] + ['- ' + x[0].upper() + x[1:] + '.' for x in D['not_concluded']] + [
         '',
         '## Replay',
         '```',
         'python3 -I -B data/lst-recorder-v2-20261115/timing-diagnostic-001/timing_diagnostic_001.py --root . \\',
         '  --out data/lst-recorder-v2-20261115/timing-diagnostic-001/timing-diagnostic-001.json \\',
         '  --md data/lst-recorder-v2-20261115/timing-diagnostic-001/timing-diagnostic-001.md',
         '```',
         'It runs from the staging root, uses the standard library only, makes no network call and opens its inputs read-only. The rule proposal is in `../clock-coverage-calibration-rule-v1.md`.', '']
    return '\n'.join(L)


if __name__ == '__main__':
    main()
