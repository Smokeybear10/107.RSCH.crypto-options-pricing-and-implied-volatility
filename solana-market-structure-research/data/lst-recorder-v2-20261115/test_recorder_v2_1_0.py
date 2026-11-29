#!/usr/bin/env python3
"""Offline mocked tests for LST recorder 2.1.0 and verify_run_v2_1_0.py (no public request; loopback only for redirects).

usage: python3 -B -I test_recorder_v2_1_0.py <scratch_dir> [--out results.json]

A FakeWorld drives true time. The recorder sees local wall, monotonic and boot clocks that can jump, freeze, stall or
pause; a FakeFetcher answers PublicNode, Jupiter, Coinbase and GeckoTerminal shapes from a FakeChain (about 4.66
slots/s, piecewise). Nothing really sleeps: FakeClock.sleep advances fake time. The base config is the proposed
pilot-dq-003-native config; the clock-rule constants come from clock-coverage-calibration-rule-v2.json.
Scenario groups: proposed config, full window and budgets, preflight freshness and budget exhaustion, bounded
block-time alternatives, general errors, regime and cross-check mismatches, both clock bases, suspend-like and frozen
pauses, cumulative drift, stale provider data, missing and cached headers, fewer than two state samples, partial
writes, duplicate starts, caps, fresh send deadlines, redirects and verifier self-consistency.
"""
import datetime, email.utils, json, math, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lst_recorder_v2_1_0 as R  # noqa: E402
import verify_run_v2_1_0 as V  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
BASE_CFG = json.load(open(os.path.join(HERE, 'pilot-dq-003-native.PROPOSED.config.json')))
RULE = json.load(open(os.path.join(HERE, 'clock-coverage-calibration-rule-v2.json')))
DQ2 = json.load(open(os.path.join(HERE, 'pilot-dq-002-native.config.json')))
T0_TRUE = 1794762000 * 10**9
T0_UNIX = 1794762000
CI = {'adjustable': False, 'monotonic': True, 'resolution': 1e-09}
LINUX_PROV = {'source': 'fake clock (test)', 'sys_platform': 'linux', 'boot_clock_available': True, 'python': 'test',
              'monotonic': dict(CI, implementation='clock_gettime(CLOCK_MONOTONIC)'), 'time': dict(CI, implementation='clock_gettime(CLOCK_REALTIME)', adjustable=True, monotonic=False)}
MAC_PROV = {'source': 'fake clock (test)', 'sys_platform': 'darwin', 'boot_clock_available': False, 'python': 'test',
            'monotonic': dict(CI, implementation='mach_absolute_time()'), 'time': dict(CI, implementation='clock_gettime(CLOCK_REALTIME)', adjustable=True, monotonic=False)}


class SimulatedCrash(BaseException):
    pass


class FakeWorld:
    def __init__(self, events=None):
        self.true = T0_TRUE; self.wall_off = 0; self.mono_off = -T0_TRUE + 10**12; self.boot_off = -T0_TRUE + 2 * 10**12
        self.events = sorted(events or [], key=lambda e: e['at_s']); self.applied = []

    def _apply(self):
        while self.events and (self.true - T0_TRUE) / 1e9 >= self.events[0]['at_s']:
            e = self.events.pop(0); x = int(e.get('s', 0) * 1e9); k = e['kind']
            if k == 'wall_jump': self.wall_off += x
            elif k == 'suspend': self.true += x; self.mono_off -= x            # monotonic stops; wall and boot run (suspend-like pause)
            elif k == 'stall': self.true += x                                  # process not scheduled; all clocks run
            elif k == 'frozen_pause': self.true += x; self.wall_off -= x; self.mono_off -= x; self.boot_off -= x  # every local clock frozen
            self.applied.append(k)

    def advance(self, s): self.true += int(s * 1e9); self._apply()


class FakeClock:
    def __init__(self, w, boot=True, prov=None): self.w, self.boot, self.prov = w, boot, prov or LINUX_PROV
    def wall_ns(self): return self.w.true + self.w.wall_off
    def mono_ns(self): return self.w.true + self.w.mono_off
    def boot_ns(self): return self.w.true + self.w.boot_off if self.boot else None
    def sleep(self, s): self.w.advance(s)
    def provenance(self): return dict(self.prov)


class FakeChain:
    """Slot number as a piecewise-linear function of true time (seconds since T0_TRUE)."""
    def __init__(self, rate=4.66, s0=469900000, changes=None):
        self.s0 = s0; self.segs = [(0.0, rate)] + sorted(changes or [])

    def slot_at(self, t):
        if t <= 0: return self.s0 + self.segs[0][1] * t
        s, pt, pr = self.s0, 0.0, self.segs[0][1]
        for ct, cr in self.segs[1:]:
            if t <= ct: break
            s += pr * (ct - pt); pt, pr = ct, cr
        return s + pr * (t - pt)

    def time_of(self, slot):
        if slot <= self.s0: return (slot - self.s0) / self.segs[0][1]
        s, pt, pr = self.s0, 0.0, self.segs[0][1]
        for ct, cr in self.segs[1:]:
            end = s + pr * (ct - pt)
            if slot <= end: break
            s, pt, pr = end, ct, cr
        return pt + (slot - s) / pr


def rpc_err(code, msg): return json.dumps({'jsonrpc': '2.0', 'id': 1, 'error': {'code': code, 'message': msg}}).encode()


class FakeFetcher:
    def __init__(self, w, chain=None, fail=None, latency=None, perf=None, epoch_spe=432000, epoch_shift=0, bt_rules=None, bt_offset_s=0.0, bt_scale=1.0,
                 skew=None, no_date=None, cache=None, gma_hook=None, big_body=0, lag_slots=2):
        self.w, self.chain = w, chain or FakeChain()
        self.fail, self.latency = fail or {}, latency or {}
        self.perf = dict({'rate': None, 'n': 60, 'period': 60, 'newest_age_s': 20.0, 'gap_after': None, 'gap_s': 0, 'dup': False, 'pad': 0}, **(perf or {}))
        self.epoch_spe, self.epoch_shift, self.bt_rules = epoch_spe, epoch_shift, bt_rules or {}
        self.bt_offset_s, self.bt_scale, self.skew, self.no_date, self.cache = bt_offset_s, bt_scale, skew, no_date, cache
        self.gma_hook, self.big, self.lag = gma_hook, big_body, lag_slots
        self.n = 0; self.calls = []; self.s_anchor = None; self.n_gma = 0; self.last_gma = None

    def t(self): return (self.w.true - T0_TRUE) / 1e9

    def fetch(self, method, url, body, timeout_s, max_bytes):
        self.n += 1
        h = 'rpc' if 'publicnode' in url else ('jup' if 'jup.ag' in url else ('cb' if 'coinbase' in url else 'gt'))
        self.w.advance(self.latency.get(h, 0.15))
        m = json.loads(body)['method'] if h == 'rpc' else None
        self.calls.append((h, m))
        skew = self.skew(h, self) if callable(self.skew) else (self.skew or {}).get(h, 0.0)
        hdr = {}
        if not (self.no_date and self.no_date(h, m, self)):
            hdr['date'] = email.utils.format_datetime(datetime.datetime.fromtimestamp(self.w.true / 1e9 + skew, datetime.timezone.utc), usegmt=True)
        if h == 'rpc': hdr['cf-cache-status'] = 'DYNAMIC'
        extra = self.cache(h, m, self) if self.cache else None
        if extra: hdr.update(extra)
        f = self.fail.get(self.n)
        if f == 'fetch': return -1, {}, b'', 'URLError: <urlopen error Tunnel connection failed: 403 Forbidden>'
        if f == '429': return 429, dict(hdr, **{'retry-after': '600'}), b'{"error":"rate limited"}', None
        if f in ('403', '500'): return int(f), hdr, b'denied', None
        slot = int(math.floor(self.chain.slot_at(self.t())))
        if h == 'rpc':
            p = json.loads(body).get('params') or []
            if f == 'rpcerror': return 200, hdr, rpc_err(-32005, 'Node is unhealthy'), None
            if m == 'getEpochInfo':
                s = slot - self.lag
                if self.s_anchor is None: self.s_anchor = s
                res = {'epoch': s // 432000 + self.epoch_shift, 'absoluteSlot': s, 'slotIndex': s % 432000, 'slotsInEpoch': self.epoch_spe, 'blockHeight': s - 1000}
            elif m == 'getRecentPerformanceSamples':
                P = self.perf; rate = P['rate'] or self.chain.segs[0][1]; res = []
                t_new = self.t() - P['newest_age_s']
                for k in range(min(p[0], P['n'])):
                    tk = t_new - 60 * k - (P['gap_s'] if P['gap_after'] is not None and k > P['gap_after'] else 0)
                    sk = int(math.floor(self.chain.slot_at(tk)))
                    if P['dup'] and k == 5: sk = res[-1]['slot']
                    x = {'slot': sk, 'numSlots': int(round(rate * P['period'])), 'numTransactions': 0, 'numNonVoteTransactions': 0, 'samplePeriodSecs': P['period']}
                    if P['pad']: x['pad'] = 'x' * P['pad']
                    res.append(x)
            elif m == 'getBlockTime':
                s = p[0]; rule = self.bt_rules.get(s - self.s_anchor) if self.s_anchor is not None else None
                if rule == 'skip': return 200, hdr, rpc_err(-32007, 'Slot %d was skipped, or missing due to ledger jump to recent snapshot' % s), None
                if isinstance(rule, int): return 200, hdr, rpc_err(rule, 'error %d for slot %d' % (rule, s)), None
                res = None if rule == 'null' else int(math.floor(T0_UNIX + self.chain.time_of(s) * self.bt_scale + self.bt_offset_s))
            else:
                self.n_gma += 1; s = slot - self.lag
                if self.gma_hook: s = self.gma_hook(self.n_gma, s, self)
                self.last_gma = s
                res = {'context': {'apiVersion': 'test', 'slot': s}, 'value': [{'data': ['AA==', 'base64'], 'lamports': 1} for _ in range(9)]}
            return 200, hdr, json.dumps({'jsonrpc': '2.0', 'id': 1, 'result': res}).encode(), None
        if h == 'jup': out = {'inputMint': 'x', 'outputMint': 'y', 'outAmount': '1000', 'contextSlot': slot}
        elif h == 'cb': out = {'price': '0', 'time': '2026-11-15T17:00:00Z'}
        else: out = {'data': [], 'pad': 'x' * self.big}
        return 200, hdr, json.dumps(out).encode(), None


class SV:
    def __init__(self, free): self.f_bavail, self.f_frsize = free, 1


def patched(patch):
    cfg = json.loads(json.dumps(BASE_CFG))
    for path, v in (patch or {}).items():
        d = cfg; ks = path.split('.')
        for k in ks[:-1]: d = d[k]
        d[ks[-1]] = v
    return cfg


ROWS = []


def run_case(name, scratch, patch=None, events=None, boot=True, prov=None, recorder_cls=R.Recorder, free=10 * 10**9, size=1000, writer=None,
             run_id='r1', study=None, **fk):
    cfg = patched(patch)
    study = study or os.path.join(scratch, name)
    os.makedirs(study, exist_ok=True)
    w = FakeWorld(events)
    fetcher = FakeFetcher(w, **fk)
    rec = recorder_cls(cfg, study, run_id, clock=FakeClock(w, boot, prov), fetcher=fetcher, writer=writer, statvfs=lambda p: SV(free), tree_bytes_fn=lambda p: size)
    reason = rec.run()
    rep = V.verify(os.path.join(study, 'runs', run_id))
    ROWS.append({'case': name, 'reason': reason, 'verdict': rep['verdict'][:60],
                 'self_consistent': all(rep['checks'].get(k) is True for k in ('journal_integrity', 'stopped_file_hashes_match', 'stopped_seq_and_head_match',
                                                                                  'reads_match_stopped', 'bytes_match_stopped'))
                 and rep['checks'].get('metrics_match_stopped', True) is True and rep['checks'].get('final_audit_matches_recorder', True) is True
                 and rep['checks'].get('interval_decisions_match_recorder', True) is True and rep['checks'].get('preflight_gate_recomputed', True) is True})
    return reason, rep, rec, fetcher


def stop_s(state_index, delta=0.0):
    """True-time seconds of a moment shortly after scheduled state sample k (preflight takes about 3.5 s)."""
    return 3.5 + 5 + 60 * state_index + delta


def main():
    scratch = sys.argv[1]; os.makedirs(scratch, exist_ok=True)
    out_fn = sys.argv[sys.argv.index('--out') + 1] if '--out' in sys.argv else None
    res = {}

    def check(name, cond, info):
        res[name] = {'pass': bool(cond), 'info': info}

    gate = lambda rep, why: rep['verdict'].startswith('DATA GATE (preflight: %s' % why)
    # ---------------- proposed config and rule
    sched = sum(s['count'] * len(s['requests']) for s in BASE_CFG['series'])
    same = all(BASE_CFG[k] == DQ2[k] for k in ('endpoints', 'universe', 'sizes', 'dex_pools', 'wall_cap_s', 'timeout_s', 'checkpoint_every_s', 'caps', 'spacing_ms',
                                                'series', 'required', 'max_gap_units'))
    check('proposed_config_matches_rule_v2_and_unchanged_dq002_schedule', same and sched == 52 and BASE_CFG['clock_rule'] == RULE['constants'] and BASE_CFG['budget'] == RULE['budget']
          and BASE_CFG['version'] == R.VERSION and not any(k.startswith('slot_rate') for k in BASE_CFG['guards']),
          {'scheduled_reads': sched, 'unchanged_from_dq002': same})
    refusals = {}
    for nm, p in (('reads_59', {'caps.reads': 59, 'budget.total_reads': 59}), ('time_700', {'budget.total_max_s': 700}),
                  ('scheduled_mismatch', {'budget.scheduled_reads': 51}), ('two_alternatives', {'clock_rule.blocktime.max_alternatives_per_point': 2}),
                  ('worst_case_over_reads', {'budget.preflight_max_reads': 5}), ('wrong_version', {'version': '2.0.1'})):
        try:
            R.Recorder(patched(p), os.path.join(scratch, 'refuse_' + nm), 'r').validate_config(); refusals[nm] = None
        except R.Refused as e: refusals[nm] = str(e)[:120]
    check('config_budget_inconsistencies_refused', all(refusals.values()), refusals)
    # ---------------- pure decision units
    rr = RULE['constants']; rref = 4.664
    u = {'healthy': R.interval_decision(rr, rref, 280, 60.0, 60.0)['fail_bases'], 'mono_freeze_8s': R.interval_decision(rr, rref, 317, 60.0, 68.0)['fail_bases'],
         'wall_jump_8s': R.interval_decision(rr, rref, 280, 60.0, 68.0)['fail_bases'], 'short_pause_1_5s': R.interval_decision(rr, rref, 287, 60.0, 61.5)['fail_bases'],
         'under_30s_not_evaluated': R.interval_decision(rr, rref, 140, 20.0, 29.0)['evaluated']}
    check('interval_guard_unit_both_bases', u == {'healthy': [], 'mono_freeze_8s': ['mono'], 'wall_jump_8s': ['wall'], 'short_pause_1_5s': [], 'under_30s_not_evaluated': False}, u)

    def S(seq, slot, mono_s, wall_s, date_s=None): return {'seq': seq, 'slot': slot, 'recv_mono_ns': int(mono_s * 1e9), 'recv_wall_ns': int(wall_s * 1e9), 'date_ms': None if date_s is None else int(date_s * 1000)}
    a = S(1, 1000000, 100, 1000, 1000); ok_b = S(9, 1000000 + int(rref * 540), 640, 1540, 1540)
    au = {'pass': R.audit_decision(rr, rref, a, ok_b, a, ok_b, True)['status'],
          'chain_drift_3pct': R.audit_decision(rr, rref, a, S(9, 1000000 + int(rref * 300 * 1.03), 400, 1300, 1300), a, S(9, 0, 400, 1300, 1300), False)['fails'],
          'date_drift_3s': R.audit_decision(rr, rref, a, ok_b, a, S(9, 0, 640, 1540, 1543), True)['fails'],
          'one_state_final': R.audit_decision(rr, rref, a, a, None, None, True),
          'no_date_final': R.audit_decision(rr, rref, a, ok_b, None, None, True)['fails'],
          'date_span_short_final': R.audit_decision(rr, rref, a, ok_b, a, S(3, 0, 200, 1100, 1100), True)['fails']}
    check('cumulative_audit_unit', au['pass'] == 'PASS' and 'chain_minus_mono' in au['chain_drift_3pct'] and au['date_drift_3s'] == ['server_date_minus_wall']
          and au['one_state_final']['status'] == 'NOT_EVALUABLE_FEWER_THAN_TWO_STATE_SAMPLES' and au['no_date_final'] == ['server_date_unavailable']
          and au['date_span_short_final'] == ['server_date_span_short'], au)
    sdr = rr['server_date']; fmt = lambda s: email.utils.format_datetime(datetime.datetime.fromtimestamp(s, datetime.timezone.utc), usegmt=True)
    hu = {'no_date': R.header_policy(sdr, {}, 10**18, 10**18 + 10**8),
          'in_window': R.header_policy(sdr, {'date': fmt(10**9)}, 10**18, 10**18 + 2 * 10**8)['date_window_ok'],
          'ahead_3s': R.header_policy(sdr, {'date': fmt(10**9 + 3)}, 10**18, 10**18 + 2 * 10**8)['date_window_ok'],
          'age_cached': R.header_policy(sdr, {'date': fmt(10**9), 'age': '5'}, 10**18, 10**18)['cached'],
          'cf_hit_cached': R.header_policy(sdr, {'date': fmt(10**9), 'cf-cache-status': 'HIT'}, 10**18, 10**18)['cached'],
          'dynamic_not_cached': R.header_policy(sdr, {'date': fmt(10**9), 'cf-cache-status': 'DYNAMIC'}, 10**18, 10**18)['cached'],
          'unparseable': R.header_policy(sdr, {'date': 'yesterday'}, 10**18, 10**18)}
    check('header_policy_unit', hu['no_date']['date_ms'] is None and hu['in_window'] is True and hu['ahead_3s'] is False and hu['age_cached'] and hu['cf_hit_cached']
          and not hu['dynamic_not_cached'] and hu['unparseable'].get('date_unparseable') and hu['unparseable']['date_window_ok'] is None, {k: str(v)[:80] for k, v in hu.items()})
    # ---------------- normal run, full window and complete budget
    reason, rep, rec, fk = run_case('normal', scratch)
    m = rep['data_quality']['metrics']
    check('normal_completed_pass', reason == 'COMPLETED' and rep['verdict'].startswith('DATA-QUALITY PASS') and all(v['valid'] == v['expected'] for v in m.values()),
          {'reason': reason, 'verdict': rep['verdict'], 'failed_checks': [k for k, v in rep['checks'].items() if not v]})
    st = json.load(open(os.path.join(scratch, 'normal', 'runs', 'r1', 'STOPPED.json')))
    check('normal_full_window_and_complete_budget', st['elapsed_mono_s'] == 600.0 and st['total_elapsed_mono_s'] <= 720 and rep['run']['preflight_reads'] == 4
          and rep['run']['collection_reads'] == 52 and rep['run']['reads'] == 56 and rep['run']['bytes_rx'] <= 5000000 and rep['run']['preflight_bytes'] <= 100000
          and rep['checks']['no_collection_send_at_or_after_window'] and rep['checks']['full_window_held'] and fk.n == 56
          and st['calibration']['preflight_elapsed_s'] <= 120,
          {'elapsed_s': st['elapsed_mono_s'], 'total_s': st['total_elapsed_mono_s'], 'reads': rep['run']['reads'], 'preflight_s': round(st['calibration']['preflight_elapsed_s'], 3)})
    cal = st['calibration']
    check('normal_calibration_recorded_and_recomputed', rep['checks']['calibration_matches_recompute'] and cal['blocktime_b']['slot'] == cal['s_now'] - 150
          and cal['blocktime_a']['slot'] == cal['s_now'] - 5400 and cal['chain_span_s'] >= 1000 and 0.80 <= cal['ratio_to_target'] <= 1.01
          and st['final_audit']['status'] == 'PASS' and rep['checks']['fresh_send_deadlines_held'],
          {k: (round(v, 4) if isinstance(v, float) else v) for k, v in cal.items() if k in ('r_perf', 'r_chain', 'r_ref', 'chain_span_s', 'chain_lag_s', 'ratio_to_target')})
    check('normal_spacing_and_provenance', rep['checks']['global_spacing_ok'] and rep['checks']['stream_spacing_ok'] and rep['run']['min_gap_by_stream_ms']['jup'] >= 3010
          and st['clock_provenance']['sys_platform'] == 'linux' and 'boot' in cal['suspend_detector'], {'min_gap_global_ms': rep['run']['min_gap_global_ms']})
    # ---------------- preflight freshness and budget exhaustion
    reason, rep, rec, fk = run_case('perf_stale_newest', scratch, perf={'newest_age_s': 300})
    check('preflight_perf_newest_stale_gate', reason == 'DATA_GATE_PREFLIGHT_PERF_STALE' and gate(rep, 'PERF_STALE') and rep['run']['collection_reads'] == 0, {'reason': reason, 'verdict': rep['verdict']})
    reason, rep, rec, fk = run_case('perf_oldest_too_old', scratch, perf={'gap_after': 30, 'gap_s': 7200})
    check('preflight_perf_oldest_stale_gate', reason == 'DATA_GATE_PREFLIGHT_PERF_STALE' and gate(rep, 'PERF_STALE'), {'reason': reason})
    reason, rep, rec, fk = run_case('perf_insufficient', scratch, perf={'n': 59})
    check('preflight_perf_insufficient_gate', reason == 'DATA_GATE_PREFLIGHT_PERF_INSUFFICIENT' and gate(rep, 'PERF_INSUFFICIENT'), {'reason': reason})
    reason, rep, rec, fk = run_case('perf_period', scratch, perf={'period': 30})
    reason2, rep2, _, _ = run_case('perf_duplicate_slot', scratch, perf={'dup': True})
    check('preflight_perf_invalid_gate', reason == reason2 == 'DATA_GATE_PREFLIGHT_PERF_INVALID' and gate(rep, 'PERF_INVALID') and gate(rep2, 'PERF_INVALID'), {'reason': [reason, reason2]})
    reason, rep, rec, fk = run_case('preflight_time_budget', scratch, patch={'timeout_s': 40}, latency={'rpc': 35.0})
    check('preflight_time_budget_stops_before_send', reason == 'DATA_GATE_PREFLIGHT_TIME_BUDGET' and gate(rep, 'TIME_BUDGET') and fk.n == 3 and rep['run']['collection_reads'] == 0
          and rep['checks']['preflight_sends_inside_budget'], {'reason': reason, 'requests': fk.n, 'detail': rec.stop_detail})
    reason, rep, rec, fk = run_case('preflight_byte_budget', scratch, perf={'pad': 2000})
    check('preflight_byte_budget_gate', reason == 'DATA_GATE_PREFLIGHT_BYTE_BUDGET' and gate(rep, 'BYTE_BUDGET') and rep['run']['preflight_bytes'] <= 100000, {'reason': reason, 'pf_bytes': rep['run']['preflight_bytes']})

    class LooseBudget(R.Recorder):  # defensive check only: a valid config cannot reach it, because worst case 6 <= 8 is validated
        def validate_config(self):
            pass
    reason, rep, rec, fk = run_case('preflight_read_budget', scratch, patch={'budget.preflight_max_reads': 5}, recorder_cls=LooseBudget, bt_rules={-150: 'skip', -5400: 'skip'})
    check('preflight_read_budget_stops_before_exceeding', reason == 'DATA_GATE_PREFLIGHT_READ_BUDGET' and fk.n == 5 and gate(rep, 'READ_BUDGET'), {'reason': reason, 'requests': fk.n})

    class SlowAfterReads(R.Recorder):
        def pf_blocktime(self, key, s0):
            out = super().pf_blocktime(key, s0)
            if key == 'a': self.clock.w.advance(118)
            return out
    reason, rep, rec, fk = run_case('window_impossible', scratch, recorder_cls=SlowAfterReads)
    check('impossible_window_not_started', reason == 'DATA_GATE_PREFLIGHT_WINDOW_IMPOSSIBLE' and rep['run']['collection_reads'] == 0 and gate(rep, 'WINDOW_IMPOSSIBLE'), {'reason': reason})
    reason, rep, rec, fk = run_case('reserved_reads', scratch, bt_rules={-150: 'skip', -5400: 'null'})
    check('scheduled_reads_reserved_after_alternatives', reason == 'COMPLETED' and rep['run']['preflight_reads'] == 6 and rep['run']['collection_reads'] == 52
          and rep['run']['reads'] == 58 and rep['verdict'].startswith('DATA-QUALITY PASS'), {'reads': rep['run']['reads'], 'verdict': rep['verdict'][:80]})
    # ---------------- bounded block-time alternatives (documented cases only)
    reason, rep, rec, fk = run_case('skipped_b', scratch, bt_rules={-150: 'skip'})
    cal = rec.cal or {}
    check('skipped_slot_one_alternative_resolved_slot_stored', reason == 'COMPLETED' and cal['blocktime_b']['slot'] == cal['s_now'] - 154 and cal['blocktime_b']['alternatives_used'] == 1
          and cal['blocktime_b']['tried'][0]['code'] == -32007 and rep['verdict'].startswith('DATA-QUALITY PASS') and rep['preflight']['resolved_slots']['b'] == cal['s_now'] - 154,
          {'resolved_b': cal.get('blocktime_b'), 'verdict': rep['verdict'][:60]})
    reason, rep, rec, fk = run_case('null_a', scratch, bt_rules={-5400: 'null'})
    check('null_blocktime_one_alternative', reason == 'COMPLETED' and rec.cal['blocktime_a']['slot'] == rec.cal['s_now'] - 5404 and rep['verdict'].startswith('DATA-QUALITY PASS'),
          {'resolved_a': rec.cal['blocktime_a']['slot'] - rec.cal['s_now']})
    codes = {}
    for code in (-32004, -32009):
        reason, rep, rec, fk = run_case('code_%d' % -code, scratch, bt_rules={-150: code})
        codes[code] = (reason, rec.cal['blocktime_b']['alternatives_used'] if rec.cal else None)
    check('listed_unavailable_codes_one_alternative', all(v == ('COMPLETED', 1) for v in codes.values()), codes)
    reason, rep, rec, fk = run_case('alternative_also_skipped', scratch, bt_rules={-150: 'skip', -154: 'skip'})
    check('second_failure_gates_without_further_retry', reason == 'DATA_GATE_PREFLIGHT_BLOCKTIME_UNAVAILABLE' and fk.n == 4 and gate(rep, 'BLOCKTIME_UNAVAILABLE'),
          {'reason': reason, 'requests': fk.n, 'calls': fk.calls})
    gen = {}
    for nm, rule_ in (('cleaned_up_-32001', {-5400: -32001}), ('unhealthy_-32005', {-150: -32005})):
        reason, rep, rec, fk = run_case(nm, scratch, bt_rules=rule_)
        gen[nm] = (reason, fk.n, gate(rep, 'RPC_ERROR'))
    check('unlisted_rpc_errors_fail_closed_no_alternative', gen == {'cleaned_up_-32001': ('DATA_GATE_PREFLIGHT_RPC_ERROR', 4, True), 'unhealthy_-32005': ('DATA_GATE_PREFLIGHT_RPC_ERROR', 3, True)}, gen)
    # ---------------- general errors fail closed (no retry)
    errs = {}
    for nm, f, exp, n in (('pf_429', {2: '429'}, 'DATA_GATE_PREFLIGHT_HTTP_429', 2), ('pf_transport', {1: 'fetch'}, 'DATA_GATE_PREFLIGHT_FETCH_ERROR', 1),
                          ('pf_auth_403', {3: '403'}, 'DATA_GATE_PREFLIGHT_HTTP_403', 3), ('pf_rpc_error', {1: 'rpcerror'}, 'DATA_GATE_PREFLIGHT_RPC_ERROR', 1)):
        reason, rep, rec, fk = run_case(nm, scratch, fail=f)
        errs[nm] = reason == exp and fk.n == n and rep['run']['collection_reads'] == 0 and rep['verdict'].startswith('DATA GATE')
    check('preflight_general_errors_fail_closed', all(errs.values()), errs)
    errs = {}
    for nm, f, exp in (('col_429', {7: '429'}, 'HTTP_429'), ('col_transport', {5: 'fetch'}, 'FETCH_ERROR'), ('col_rpc_error', {6: 'rpcerror'}, 'RPC_ERROR'), ('col_500', {9: '500'}, 'HTTP_500')):
        reason, rep, rec, fk = run_case(nm, scratch, fail=f)
        errs[nm] = (reason, fk.n, rep['verdict'][:40])
    check('collection_errors_stop_without_retry', all(errs[k][0] == e and errs[k][1] == n for k, e, n in (('col_429', 'HTTP_429', 7), ('col_transport', 'FETCH_ERROR', 5),
                                                                                                         ('col_rpc_error', 'RPC_ERROR', 6), ('col_500', 'HTTP_500', 9))), errs)
    # ---------------- regime, cross-check, epoch-counter and clock-source mismatches
    mm = {}
    for nm, kw, exp in (('regime_400ms', {'chain': FakeChain(rate=2.33)}, 'OUTSIDE_ASSUMED_OPERATING_RANGE'),
                        ('regime_too_fast', {'chain': FakeChain(rate=5.15)}, 'OUTSIDE_ASSUMED_OPERATING_RANGE'),
                        ('cross_checks_disagree', {'chain': FakeChain(rate=4.40), 'perf': {'rate': 4.66}}, 'TIMING_CROSS_CHECKS_DISAGREE'),
                        ('epoch_spe', {'epoch_spe': 400000}, 'EPOCH_COUNTER_INCONSISTENT'), ('epoch_shift', {'epoch_shift': 1}, 'EPOCH_COUNTER_INCONSISTENT'),
                        ('chain_span_short', {'bt_scale': 0.85}, 'CHAIN_SPAN_SHORT'), ('chain_wall_offset', {'bt_offset_s': 8.0}, 'CHAIN_WALL_OFFSET'),
                        ('pf_server_date_skew', {'skew': {'rpc': 3.0}}, 'SERVER_DATE'),
                        ('pf_date_missing', {'no_date': lambda h, m, f: h == 'rpc'}, 'SERVER_DATE_MISSING'),
                        ('pf_cached', {'cache': lambda h, m, f: {'cf-cache-status': 'HIT'} if h == 'rpc' and m == 'getRecentPerformanceSamples' else None}, 'CACHED_REPLY')):
        reason, rep, rec, fk = run_case(nm, scratch, **kw)
        mm[nm] = (reason == 'DATA_GATE_PREFLIGHT_' + exp and gate(rep, exp) and rep['run']['collection_reads'] == 0, reason)
    check('preflight_mismatches_gate_before_collection', all(v[0] for v in mm.values()), mm)
    sdet = {}
    for nm, prov, boot in (('mac_continuous', dict(MAC_PROV, monotonic=dict(CI, implementation='mach_continuous_time()')), False),
                           ('linux_no_boot', dict(LINUX_PROV, boot_clock_available=False), False)):
        reason, rep, rec, fk = run_case(nm, scratch, prov=prov, boot=boot)
        sdet[nm] = (reason, fk.n)
    check('no_documented_suspend_detector_gates_without_reads', all(v == ('DATA_GATE_PREFLIGHT_NO_DOCUMENTED_SUSPEND_DETECTOR', 0) for v in sdet.values()), sdet)
    reason, rep, rec, fk = run_case('native_macos', scratch, prov=MAC_PROV, boot=False)
    st = json.load(open(os.path.join(scratch, 'native_macos', 'runs', 'r1', 'STOPPED.json')))
    check('native_macos_route_without_boot_clock', reason == 'COMPLETED' and rep['verdict'].startswith('DATA-QUALITY PASS') and st['calibration']['boot_clock_available'] is False
          and 'not observed' in st['calibration']['suspend_detector'], {'detector': st['calibration']['suspend_detector']})
    # ---------------- both clock bases, suspend-like and frozen pauses
    off = {'guards.wall_mono_divergence_s': 1000, 'guards.boot_mono_divergence_s': 1000, 'guards.server_time_jump_s': 1000, 'clock_rule.server_date.tolerance_ms': 100000}
    reason, rep, rec, fk = run_case('mono_base', scratch, patch=off, events=[{'at_s': stop_s(0, 25), 'kind': 'suspend', 's': 8}])
    g = rec.guards[0]['detail'] if rec.guards else {}
    check('interval_guard_trips_on_monotonic_base', reason == 'GUARD_SLOT_RATE_ANOMALY' and g.get('fail_bases') == ['mono'], {'reason': reason, 'detail': g})
    reason, rep, rec, fk = run_case('wall_base', scratch, patch=off, events=[{'at_s': stop_s(0, 25), 'kind': 'wall_jump', 's': 8}])
    g = rec.guards[0]['detail'] if rec.guards else {}
    check('interval_guard_trips_on_wall_base', reason == 'GUARD_SLOT_RATE_ANOMALY' and g.get('fail_bases') == ['wall'], {'reason': reason, 'detail': g})
    reason, rep, rec, fk = run_case('suspend_like_native', scratch, prov=MAC_PROV, boot=False, events=[{'at_s': stop_s(1, 20), 'kind': 'suspend', 's': 30}])
    check('suspend_like_pause_native_wall_mono_divergence', reason == 'GUARD_WALL_MONO_DIVERGENCE' and 'not confirmed OS sleep' in rec.guards[0]['detail']['label'],
          {'reason': reason, 'detail': rec.guards[0]['detail'] if rec.guards else None})
    reason, rep, rec, fk = run_case('boot_divergence_linux', scratch, patch={'guards.wall_mono_divergence_s': 1000}, events=[{'at_s': stop_s(1, 20), 'kind': 'suspend', 's': 30}])
    check('boot_mono_divergence_renamed_guard', reason == 'GUARD_BOOT_MONO_DIVERGENCE', {'reason': reason})
    reason, rep, rec, fk = run_case('frozen_pause', scratch, events=[{'at_s': stop_s(1, 20), 'kind': 'frozen_pause', 's': 600}])
    check('frozen_pause_caught_by_server_date_or_slot', reason in ('GUARD_SERVER_DATE_WINDOW', 'GUARD_SERVER_TIME_JUMP', 'GUARD_SLOT_RATE_ANOMALY'), {'reason': reason})
    reason, rep, rec, fk = run_case('short_pause_limit', scratch, events=[{'at_s': stop_s(2, 20), 'kind': 'suspend', 's': 1.5}])
    check('short_pause_below_both_detectors_documented_limit', reason == 'COMPLETED' and rep['verdict'].startswith('DATA-QUALITY PASS'), {'reason': reason, 'verdict': rep['verdict'][:60]})
    cg = {}
    for nm, ev, exp in (('wall_jump', [{'at_s': 100, 'kind': 'wall_jump', 's': 120}], 'GUARD_WALL_MONO_DIVERGENCE'),
                        ('wall_backward', [{'at_s': 100, 'kind': 'wall_jump', 's': -10}], 'GUARD_WALL_BACKWARD'),
                        ('stall', [{'at_s': 100, 'kind': 'stall', 's': 200}], 'GUARD_STALL')):
        reason, rep, rec, fk = run_case('clock_' + nm, scratch, events=ev)
        cg[nm] = reason == exp and rep['verdict'].startswith('DATA-QUALITY FAIL')
    check('inherited_clock_guards', all(cg.values()), cg)
    # ---------------- cumulative drift
    reason, rep, rec, fk = run_case('cumulative_chain_drift', scratch, chain=FakeChain(rate=4.66, changes=[(13.5, 4.80)]))
    ivals = [r.get('interval_check', {}).get('fail_bases') for r in V.load_journal(os.path.join(scratch, 'cumulative_chain_drift', 'runs', 'r1'))[1] if r.get('label') == 'state_gma']
    check('cumulative_chain_drift_caught_after_intervals_pass', reason == 'GUARD_ELAPSED_TIME_DISAGREE' and all(not x for x in ivals if x is not None)
          and 'chain_minus_mono' in rec.guards[0]['detail']['fails'], {'reason': reason, 'audit': rec.guards[0]['detail'] if rec.guards else None})
    # ---------------- stale provider data
    reason, rep, rec, fk = run_case('stale_frozen_slot', scratch, gma_hook=lambda n, s, f: f.last_gma if n > 1 else s)
    check('stale_provider_frozen_slot_fail_closed', reason == 'COVERAGE_UNRECOVERABLE' and rep['data_quality']['metrics']['state']['invalid'] >= 1, {'reason': reason})
    reason, rep, rec, fk = run_case('stale_lagging', scratch, gma_hook=lambda n, s, f: s - 40 if n >= 3 else s)
    reason2, rep2, rec2, _ = run_case('backend_jump', scratch, gma_hook=lambda n, s, f: s + 40 if n >= 3 else s)
    check('stale_or_jumping_provider_caught_by_interval_guard', reason == reason2 == 'GUARD_SLOT_RATE_ANOMALY', {'lagging': reason, 'jump': reason2})
    # ---------------- missing and cached headers in collection
    gma_n = lambda h, m, f: h == 'rpc' and m == 'getMultipleAccounts'
    reason, rep, rec, fk = run_case('date_missing_middle', scratch, no_date=lambda h, m, f: gma_n(h, m, f) and 3 <= f.n_gma + 1 <= 8)
    check('missing_date_on_middle_state_replies_passes', reason == 'COMPLETED' and rep['verdict'].startswith('DATA-QUALITY PASS'), {'verdict': rep['verdict'][:80]})
    reason, rep, rec, fk = run_case('date_missing_all_collection', scratch, no_date=lambda h, m, f: h == 'rpc' and f.n > 4)
    check('missing_date_on_all_collection_rpc_fails_audit', reason == 'COMPLETED' and rep['verdict'].startswith('DATA-QUALITY FAIL') and rec.final_audit['fails'] == ['server_date_unavailable'],
          {'verdict': rep['verdict'][:100], 'final_audit': rec.final_audit})
    reason, rep, rec, fk = run_case('cached_rpc_hit', scratch, cache=lambda h, m, f: {'cf-cache-status': 'HIT'} if gma_n(h, m, f) and f.n_gma + 1 == 3 else None)
    reason2, rep2, rec2, _ = run_case('cached_rpc_age', scratch, cache=lambda h, m, f: {'age': '5'} if h == 'rpc' and m == 'getEpochInfo' and f.n > 4 else None)
    check('cached_rpc_reply_stops', reason == reason2 == 'GUARD_CACHED_RPC_REPLY', {'hit': reason, 'age': reason2})
    reason, rep, rec, fk = run_case('cached_jupiter', scratch, cache=lambda h, m, f: {'age': '30'} if h == 'jup' else None)
    check('cached_non_rpc_recorded_not_stopped', reason == 'COMPLETED' and rep['verdict'].startswith('DATA-QUALITY PASS'), {'verdict': rep['verdict'][:60]})
    reason, rep, rec, fk = run_case('collection_date_skew', scratch, skew=lambda h, f: 3.0 if (h == 'rpc' and f.n > 4) else 0.0)
    check('rpc_server_date_window_stops', reason == 'GUARD_SERVER_DATE_WINDOW', {'reason': reason})
    # ---------------- fewer than two state samples
    reason, rep, rec, fk = run_case('one_state_only', scratch, fail={6: '500'})
    check('fewer_than_two_state_samples_not_evaluable_and_fail', reason == 'HTTP_500' and rec.final_audit['status'] == 'NOT_EVALUABLE_FEWER_THAN_TWO_STATE_SAMPLES'
          and rep['verdict'].startswith('DATA-QUALITY FAIL'), {'final_audit': rec.final_audit})
    # ---------------- partial writes and duplicates
    st_dir = os.path.join(scratch, 'crash'); os.makedirs(st_dir, exist_ok=True)
    calls = {'n': 0}

    def torn_writer(fd, data):
        calls['n'] += 1
        if calls['n'] == 12:
            os.write(fd, data[:len(data) // 2]); raise SimulatedCrash()
        return os.write(fd, data)
    crashed = False
    try: run_case('crash', scratch, writer=torn_writer, study=st_dir)
    except SimulatedCrash: crashed = True
    rd = os.path.join(st_dir, 'runs', 'r1'); rep = V.verify(rd)
    w = FakeWorld(); refused_same = refused_new = False
    try: R.Recorder(BASE_CFG, st_dir, 'r1', clock=FakeClock(w), fetcher=FakeFetcher(w), statvfs=lambda p: SV(10**10), tree_bytes_fn=lambda p: 1).run()
    except R.Refused: refused_same = True
    try: R.Recorder(BASE_CFG, st_dir, 'r2', clock=FakeClock(w), fetcher=FakeFetcher(w), statvfs=lambda p: SV(10**10), tree_bytes_fn=lambda p: 1).run()
    except R.Refused: refused_new = True
    closure = V.verify(rd, close_crashed=True)
    check('partial_write_torn_tail_refusal_and_closure', crashed and rep['journal']['torn_tail'] is not None and not rep['checks']['stopped_marker_present'] and refused_same
          and refused_new and closure.get('closed_after_crash') and R.unfinished_runs(os.path.join(st_dir, 'runs')) == [] and rep['checks']['journal_integrity'],
          {'torn_tail': rep['journal']['torn_tail'], 'records_before_tear': rep['journal']['records']})
    st2 = os.path.join(scratch, 'dup'); os.makedirs(st2, exist_ok=True); w = FakeWorld()
    a_ = R.Recorder(BASE_CFG, st2, 'a', clock=FakeClock(w), fetcher=FakeFetcher(w), statvfs=lambda p: SV(10**10), tree_bytes_fn=lambda p: 1); a_.acquire()
    b_ref = False
    try: R.Recorder(BASE_CFG, st2, 'b', clock=FakeClock(w), fetcher=FakeFetcher(w), statvfs=lambda p: SV(10**10), tree_bytes_fn=lambda p: 1).acquire()
    except R.Refused as e: b_ref = str(e)
    check('duplicate_concurrent_start_refused', bool(b_ref), {'flock': a_.flock_state, 'refusal': b_ref})
    os.close(a_.lock_fd)
    run_case('reuse', scratch)
    reuse_ref = False
    try: run_case('reuse', scratch)
    except R.Refused as e: reuse_ref = str(e)
    check('finished_run_id_not_restartable', bool(reuse_ref), {'refusal': reuse_ref})
    # ---------------- caps
    caps = {}
    for nm, kw, exp in (('byte_cap', {'big_body': 1200000}, 'BYTE_CAP'), ('disk_guard', {'free': 4 * 10**9}, 'DISK_GUARD'),
                        ('study_size_cap', {'size': 101 * 10**6}, 'STUDY_SIZE_CAP'), ('wall_cap', {'patch': {'wall_cap_s': 100, 'budget.collection_s': 100}}, 'WALL_CAP')):
        reason, rep, rec, fk = run_case('cap_' + nm, scratch, **kw)
        caps[nm] = (reason, fk.n, rep['run']['bytes_rx'] <= 5000000, rep['verdict'][:30])
    check('caps_fail_closed', all(caps[k][0] == e for k, e in (('byte_cap', 'BYTE_CAP'), ('disk_guard', 'DISK_GUARD'), ('study_size_cap', 'STUDY_SIZE_CAP'), ('wall_cap', 'WALL_CAP')))
          and caps['disk_guard'][1] == 0 and caps['study_size_cap'][1] == 0 and all(v[2] for v in caps.values()), caps)
    # ---------------- fresh send deadlines (inherited from 2.0.1)
    class SlowCheckpoint(R.Recorder):
        def checkpoint(self, final=False):
            super().checkpoint(final)
            if not final and not getattr(self, 'delayed', False):
                self.delayed = True; self.clock.w.advance(21)
    reason, rep, rec, fk = run_case('late_checkpoint', scratch, recorder_cls=SlowCheckpoint)
    check('late_checkpoint_missed_before_send', reason == 'COVERAGE_UNRECOVERABLE' and rep['run']['collection_reads'] == 0
          and any(x['label'] == 'state_gma' and x['reason'] == 'LATE' for x in rep['data_quality']['missed_tasks']), {'reason': reason})

    class SlowBuild(R.Recorder):
        def build_request(self, task):
            spec = super().build_request(task); self.clock.w.advance(16); return spec
    reason, rep, rec, fk = run_case('late_presend', scratch, recorder_cls=SlowBuild)
    check('presend_deadline_missed_without_call', reason == 'COVERAGE_UNRECOVERABLE' and rep['run']['collection_reads'] == 0, {'reason': reason})
    # ---------------- redirects are not followed (loopback only)
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    from unittest.mock import patch
    import threading
    hits = []

    class RedirectHandler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def respond(self):
            hits.append((self.command, self.path))
            if self.path.startswith('/redirect/'):
                self.send_response(int(self.path.rsplit('/', 1)[1])); self.send_header('Location', '/target')
            else:
                self.send_response(200)
            self.send_header('Content-Length', '0'); self.end_headers()
        do_GET = respond

        def do_POST(self):
            self.rfile.read(int(self.headers.get('Content-Length', '0'))); self.respond()
    server = ThreadingHTTPServer(('127.0.0.1', 0), RedirectHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True); thread.start()
    base = 'http://127.0.0.1:%d' % server.server_address[1]
    try:
        with patch('urllib.request.getproxies', return_value={}):
            fetcher = R.RealFetcher('lst-recorder-v2-offline-test')
            red = {}
            for code in (301, 302, 303, 307, 308):
                before = len(hits)
                status, _, _, err = fetcher.fetch('GET', base + '/redirect/%d' % code, None, 2, 1024)
                red[code] = status == code and err is None and hits[before:] == [('GET', '/redirect/%d' % code)]
            check('http_redirects_not_followed', all(red.values()), red)
            cfg = patched({'endpoints.rpc': base + '/redirect/302'})
            study = os.path.join(scratch, 'redirect_recorder'); os.makedirs(study)
            world = FakeWorld(); before = len(hits)
            reason = R.Recorder(cfg, study, 'run', clock=FakeClock(world), fetcher=fetcher, statvfs=lambda p: SV(10**10), tree_bytes_fn=lambda p: 1).run()
            rep = V.verify(os.path.join(study, 'runs', 'run'))
            check('redirect_stops_preflight_after_one_call', reason == 'DATA_GATE_PREFLIGHT_HTTP_302' and rep['run']['reads'] == 1 and hits[before:] == [('POST', '/redirect/302')]
                  and rep['verdict'].startswith('DATA GATE'), {'reason': reason, 'requests': hits[before:]})
    finally:
        server.shutdown(); server.server_close(); thread.join(timeout=2)
    # ---------------- verifier self-consistency across every run
    check('every_run_verifier_self_consistent', all(r['self_consistent'] for r in ROWS), {'rows': ROWS})
    out = {'what': 'offline mocked tests of lst_recorder_v2_1_0.py and verify_run_v2_1_0.py (no public request; loopback only for redirects)',
           'python': sys.version.split()[0], 'results': res, 'passed': sum(v['pass'] for v in res.values()), 'total': len(res), 'all_pass': all(v['pass'] for v in res.values()),
           'runs': len(ROWS)}
    txt = json.dumps(out, indent=1, sort_keys=True, default=str)
    if out_fn: open(out_fn, 'w').write(txt + '\n')
    print(json.dumps({k: v['pass'] for k, v in res.items()}, indent=1)); print('passed %d/%d (runs %d)' % (out['passed'], out['total'], len(ROWS)))


if __name__ == '__main__':
    main()
