#!/usr/bin/env python3
"""Offline tests for LST recorder v2.0.1 (mocked endpoints and localhost only).

usage: python3 -B -I test_recorder_v2_0_1.py <scratch_dir> [--out results.json]
A FakeWorld drives true time; the recorder sees local wall/monotonic/boot clocks that can jump, stall, suspend or
freeze; a FakeFetcher answers public-endpoint shapes from true time (Solana slot about 2.5/s, HTTP Date header).
Scenarios: normal run, 429 / fetch error / JSON-RPC error stops, wall jump, guest suspend, stall, frozen-clock VM
pause, wall going backward, stale slot, late (missed) scheduled samples, partial-write crash and its closure,
duplicate starts, request / byte / disk / study-size / wall caps, and request spacing.
"""
import email.utils, json, os, sys, tempfile, datetime
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lst_recorder_v2_0_1 as R  # noqa: E402
import verify_run_v2 as V  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
BASE_CFG = json.load(open(os.path.join(HERE, 'pilot-dq-001.config.json')))
BASE_CFG['version'] = R.VERSION
T0_TRUE = 1794762000 * 10**9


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
            elif k == 'suspend': self.true += x; self.mono_off -= x                     # guest suspend: mono stops, boot and wall run
            elif k == 'stall': self.true += x                                           # process not scheduled; all clocks run
            elif k == 'frozen_pause': self.true += x; self.wall_off -= x; self.mono_off -= x; self.boot_off -= x  # host pause, guest clocks frozen
            self.applied.append(k)

    def advance(self, s): self.true += int(s * 1e9); self._apply()


class FakeClock:
    def __init__(self, w): self.w = w
    def wall_ns(self): return self.w.true + self.w.wall_off
    def mono_ns(self): return self.w.true + self.w.mono_off
    def boot_ns(self): return self.w.true + self.w.boot_off
    def sleep(self, s): self.w.advance(s)


class FakeFetcher:
    def __init__(self, w, fail=None, latency=None, stale_slot=False, big_body=0):
        self.w, self.fail, self.latency, self.stale, self.big = w, fail or {}, latency or {}, stale_slot, big_body
        self.n = 0; self.last_slot = None

    def slot(self): return 280000000 + int((self.w.true - T0_TRUE) / 1e9 * 2.5)

    def fetch(self, method, url, body, timeout_s, max_bytes):
        self.n += 1
        lab = 'rpc' if 'publicnode' in url else ('jup' if 'jup.ag' in url else ('cb' if 'coinbase' in url else 'gt'))
        self.w.advance(self.latency.get(lab, 0.15))
        hdr = {'date': email.utils.format_datetime(datetime.datetime.fromtimestamp(self.w.true / 1e9, datetime.timezone.utc), usegmt=True)}
        f = self.fail.get(self.n)
        if f == 'fetch': return -1, {}, b'', 'URLError: <urlopen error Tunnel connection failed: 403 Forbidden>'
        if f == '429': return 429, dict(hdr, **{'retry-after': '600'}), b'{"error":"rate limited"}', None
        if f == '500': return 500, hdr, b'oops', None
        slot = self.slot()
        if lab == 'rpc':
            req = json.loads(body); m = req['method']
            if f == 'rpcerror': return 200, hdr, json.dumps({'jsonrpc': '2.0', 'id': 1, 'error': {'code': -32005, 'message': 'busy'}}).encode(), None
            if m == 'getMultipleAccounts':
                if self.stale and self.last_slot is not None: slot = self.last_slot
                self.last_slot = slot
                out = {'jsonrpc': '2.0', 'id': 1, 'result': {'context': {'slot': slot}, 'value': [{'data': ['AA==', 'base64'], 'lamports': 1} for _ in range(9)]}}
            elif m == 'getEpochInfo': out = {'jsonrpc': '2.0', 'id': 1, 'result': {'epoch': 880, 'absoluteSlot': slot, 'slotIndex': 1, 'slotsInEpoch': 432000}}
            else: out = {'jsonrpc': '2.0', 'id': 1, 'result': 1794762000}
        elif lab == 'jup': out = {'inputMint': 'x', 'outputMint': 'y', 'outAmount': '1000', 'contextSlot': slot}
        elif lab == 'cb': out = {'price': '0', 'time': '2026-11-15T17:00:00Z'}
        else: out = {'data': [], 'pad': 'x' * self.big}
        return 200, hdr, json.dumps(out).encode(), None


CONSISTENCY = []


class SV:
    def __init__(self, free): self.f_bavail, self.f_frsize = free, 1


def run_case(name, scratch, cfg_patch=None, events=None, fail=None, latency=None, stale=False, big=0, free=10 * 10**9, size=1000, writer=None, run_id='r1', study=None, recorder_cls=R.Recorder):
    cfg = json.loads(json.dumps(BASE_CFG))
    for k, v in (cfg_patch or {}).items():
        if isinstance(v, dict) and isinstance(cfg.get(k), dict): cfg[k].update(v)
        else: cfg[k] = v
    study = study or os.path.join(scratch, name)
    os.makedirs(study, exist_ok=True)
    w = FakeWorld(events)
    rec = recorder_cls(cfg, study, run_id, clock=FakeClock(w), fetcher=FakeFetcher(w, fail, latency, stale, big), writer=writer,
                     statvfs=lambda p: SV(free), tree_bytes_fn=lambda p: size)
    reason = rec.run()
    rep = V.verify(os.path.join(study, 'runs', run_id))
    CONSISTENCY.append((name, rep['checks'].get('metrics_match_stopped'), rep['checks'].get('stopped_file_hashes_match'), rep['checks'].get('journal_integrity'),
                        rep['checks'].get('reads_match_stopped'), rep['checks'].get('bytes_match_stopped')))
    return reason, rep, rec


def main():
    scratch = sys.argv[1]; os.makedirs(scratch, exist_ok=True)
    out_fn = sys.argv[sys.argv.index('--out') + 1] if '--out' in sys.argv else None
    res = {}

    def check(name, cond, info):
        res[name] = {'pass': bool(cond), 'info': info}

    # 1 normal
    reason, rep, rec = run_case('normal', scratch)
    m = rep['data_quality']['metrics']
    check('normal_completed_all_expected_valid', reason == 'COMPLETED' and rep['verdict'].startswith('DATA-QUALITY PASS') and all(v['valid'] == v['expected'] for v in m.values())
          and rep['run']['reads'] == 52, {'reason': reason, 'reads': rep['run']['reads'], 'verdict': rep['verdict'], 'expected': {k: v['expected'] for k, v in m.items()}})
    check('normal_spacing_and_integrity', rep['checks']['global_spacing_ok'] and rep['checks']['stream_spacing_ok'] and rep['checks']['journal_integrity']
          and rep['checks']['stopped_file_hashes_match'] and rep['checks']['metrics_match_stopped'] and rep['run']['min_gap_by_stream_ms']['jup'] >= 3010,
          {'min_gap_global_ms': rep['run']['min_gap_global_ms'], 'min_gap_by_stream_ms': rep['run']['min_gap_by_stream_ms'], 'checks': rep['checks']})
    check('normal_holds_full_duration_without_extra_reads', rec.rel() == int(BASE_CFG['wall_cap_s'] * 1e9) and rec.fetcher.n == 52,
          {'elapsed_s': rec.rel() / 1e9, 'requests': rec.fetcher.n})
    # 2 stops on errors, no retry
    for nm, f, exp in (('http429', {3: '429'}, 'HTTP_429'), ('fetch_error', {1: 'fetch'}, 'FETCH_ERROR'), ('rpc_error', {2: 'rpcerror'}, 'RPC_ERROR'), ('http500', {5: '500'}, 'HTTP_500')):
        reason, rep, rec = run_case(nm, scratch, fail=f)
        n = list(f)[0]
        check('stop_' + nm, reason == exp and rep['run']['reads'] == n and rep['checks']['stopped_marker_present'], {'reason': reason, 'reads': rep['run']['reads'], 'verdict': rep['verdict']})
    # 3 clock anomalies
    for nm, ev, exp in (('wall_jump', [{'at_s': 100, 'kind': 'wall_jump', 's': 120}], 'GUARD_WALL_MONO_DIVERGENCE'),
                        ('suspend', [{'at_s': 100, 'kind': 'suspend', 's': 300}], 'GUARD_SUSPEND_DETECTED'),
                        ('stall', [{'at_s': 100, 'kind': 'stall', 's': 200}], 'GUARD_STALL'),
                        ('frozen_vm_pause', [{'at_s': 100, 'kind': 'frozen_pause', 's': 600}], None),
                        ('wall_backward', [{'at_s': 100, 'kind': 'wall_jump', 's': -10}], 'GUARD_WALL_BACKWARD')):
        reason, rep, rec = run_case(nm, scratch, events=ev)
        ok = (reason == exp) if exp else reason in ('GUARD_SERVER_TIME_JUMP', 'GUARD_SLOT_RATE_ANOMALY')
        check('guard_' + nm, ok and rep['checks']['stopped_marker_present'] and rep['verdict'].startswith('DATA-QUALITY FAIL'),
              {'reason': reason, 'guards': rep['run']['guards'], 'verdict': rep['verdict'][:120]})
    # 4 stale slot -> invalid state sample -> coverage unrecoverable
    reason, rep, rec = run_case('stale_slot', scratch, stale=True)
    check('stale_slot_fail_closed', reason == 'COVERAGE_UNRECOVERABLE' and rep['data_quality']['metrics']['state']['invalid'] >= 1, {'reason': reason, 'state': rep['data_quality']['metrics']['state']})
    # 5 late scheduled sample counted as MISSED, never backfilled, then fail closed
    reason, rep, rec = run_case('late_miss', scratch, latency={'gt': 12.0})
    missed = rep['data_quality']['missed_tasks']
    check('late_sample_missed_fail_closed', reason == 'COVERAGE_UNRECOVERABLE' and any(x['reason'] == 'LATE' and x['label'] == 'state_gma' for x in missed)
          and rep['data_quality']['metrics']['state']['missed'] >= 1 and not rep['run']['guards'], {'reason': reason, 'missed': missed[:3], 'metrics_state': rep['data_quality']['metrics']['state']})
    # 6 caps
    for nm, patch, kw, exp in (('request_cap', {'caps': {'reads': 5}}, {}, 'REQUEST_CAP'), ('byte_cap', {}, {'big': 1200000}, 'BYTE_CAP'),
                               ('disk_guard', {}, {'free': 4 * 10**9}, 'DISK_GUARD'), ('study_size_cap', {}, {'size': 101 * 10**6}, 'STUDY_SIZE_CAP'),
                               ('wall_cap', {'wall_cap_s': 100}, {}, 'WALL_CAP')):
        reason, rep, rec = run_case(nm, scratch, cfg_patch=patch, **kw)
        extra = rep['run']['reads'] <= (5 if nm == 'request_cap' else 60) and rep['run']['bytes_rx'] <= 5000000
        check('cap_' + nm, reason == exp and extra and rep['checks']['stopped_marker_present'], {'reason': reason, 'reads': rep['run']['reads'], 'bytes_rx': rep['run']['bytes_rx']})
    # 7 partial write crash: torn tail detected, restart refused, closure admits a new run
    st = os.path.join(scratch, 'crash'); os.makedirs(st, exist_ok=True)
    calls = {'n': 0}

    def torn_writer(fd, data):
        calls['n'] += 1
        if calls['n'] == 12:
            os.write(fd, data[:len(data) // 2]); raise SimulatedCrash()
        return os.write(fd, data)
    crashed = False
    try: run_case('crash', scratch, writer=torn_writer, study=st)
    except SimulatedCrash: crashed = True
    rd = os.path.join(st, 'runs', 'r1')
    rep = V.verify(rd)
    refused_same = refused_new = False
    w = FakeWorld()
    try: R.Recorder(BASE_CFG, st, 'r1', clock=FakeClock(w), fetcher=FakeFetcher(w), statvfs=lambda p: SV(10**10), tree_bytes_fn=lambda p: 1).run()
    except R.Refused: refused_same = True
    try: R.Recorder(BASE_CFG, st, 'r2', clock=FakeClock(w), fetcher=FakeFetcher(w), statvfs=lambda p: SV(10**10), tree_bytes_fn=lambda p: 1).run()
    except R.Refused: refused_new = True
    closure = V.verify(rd, close_crashed=True)
    admitted = R.unfinished_runs(os.path.join(st, 'runs')) == []
    check('partial_write_crash', crashed and rep['journal']['torn_tail'] is not None and not rep['checks']['stopped_marker_present'] and refused_same and refused_new
          and closure.get('closed_after_crash') and admitted and rep['checks']['journal_integrity'],
          {'torn_tail': rep['journal']['torn_tail'], 'records_before_tear': rep['journal']['records'], 'refused_same_id': refused_same, 'refused_new_id': refused_new, 'admitted_after_closure': admitted})
    # 8 duplicate concurrent start (advisory study lock) and reuse of a finished run id
    st2 = os.path.join(scratch, 'dup'); os.makedirs(st2, exist_ok=True)
    w = FakeWorld()
    a = R.Recorder(BASE_CFG, st2, 'a', clock=FakeClock(w), fetcher=FakeFetcher(w), statvfs=lambda p: SV(10**10), tree_bytes_fn=lambda p: 1)
    a.acquire()
    b_ref = False
    try: R.Recorder(BASE_CFG, st2, 'b', clock=FakeClock(w), fetcher=FakeFetcher(w), statvfs=lambda p: SV(10**10), tree_bytes_fn=lambda p: 1).acquire()
    except R.Refused as e: b_ref = str(e)
    check('duplicate_concurrent_start_refused', bool(b_ref), {'flock': a.flock_state, 'refusal': b_ref})
    os.close(a.lock_fd)
    reason, rep, rec = run_case('reuse', scratch)
    reuse_ref = False
    try: run_case('reuse', scratch)
    except R.Refused as e: reuse_ref = str(e)
    check('finished_run_id_not_restartable', bool(reuse_ref), {'refusal': reuse_ref})
    # A checkpoint can block after the scheduler's clock read.
    class SlowCheckpoint(R.Recorder):
        def checkpoint(self, final=False):
            super().checkpoint(final)
            if not final and not getattr(self, 'delayed', False):
                self.delayed = True
                self.clock.w.advance(21)

    reason, rep, rec = run_case('late_checkpoint', scratch, recorder_cls=SlowCheckpoint)
    check('late_checkpoint_missed_before_send', reason == 'COVERAGE_UNRECOVERABLE' and rec.fetcher.n == 0
          and any(x['label'] == 'state_gma' and x['reason'] == 'LATE' for x in rep['data_quality']['missed_tasks']),
          {'reason': reason, 'requests': rec.fetcher.n, 'missed': rep['data_quality']['missed_tasks']})
    reason, rep, rec = run_case('checkpoint_wall_cap', scratch, cfg_patch={'wall_cap_s': 10}, recorder_cls=SlowCheckpoint)
    check('checkpoint_wall_cap_before_send', reason == 'WALL_CAP' and rec.fetcher.n == 0,
          {'reason': reason, 'requests': rec.fetcher.n})

    # Request construction happens after scheduling; a second time check must precede fetch.
    class SlowBuild(R.Recorder):
        def build_request(self, task):
            spec = super().build_request(task)
            self.clock.w.advance(16)
            return spec

    reason, rep, rec = run_case('late_presend', scratch, recorder_cls=SlowBuild)
    check('presend_deadline_missed_without_call', reason == 'COVERAGE_UNRECOVERABLE' and rec.fetcher.n == 0
          and any(x['label'] == 'state_gma' and x['reason'] == 'LATE' for x in rep['data_quality']['missed_tasks']),
          {'reason': reason, 'requests': rec.fetcher.n, 'missed': rep['data_quality']['missed_tasks']})
    reason, rep, rec = run_case('presend_wall_cap', scratch, cfg_patch={'wall_cap_s': 10}, recorder_cls=SlowBuild)
    check('presend_elapsed_budget_without_call', reason == 'WALL_CAP' and rec.fetcher.n == 0,
          {'reason': reason, 'requests': rec.fetcher.n})

    class WallJumpBuild(R.Recorder):
        def build_request(self, task):
            spec = super().build_request(task)
            self.clock.w.wall_off += 6 * 10**9
            return spec

    reason, rep, rec = run_case('presend_absolute_wall', scratch, cfg_patch={'wall_cap_s': 10}, recorder_cls=WallJumpBuild)
    check('presend_absolute_wall_budget_without_call', reason == 'WALL_CAP' and rec.fetcher.n == 0,
          {'reason': reason, 'requests': rec.fetcher.n})

    # Test the production opener against loopback only; redirected targets must get no requests.
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    from unittest.mock import patch
    import threading
    calls = []

    class RedirectHandler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def respond(self):
            calls.append((self.command, self.path))
            if self.path.startswith('/redirect/'):
                self.send_response(int(self.path.rsplit('/', 1)[1]))
                self.send_header('Location', '/target')
            else:
                self.send_response(200)
            self.send_header('Content-Length', '0')
            self.end_headers()

        do_GET = respond

        def do_POST(self):
            self.rfile.read(int(self.headers.get('Content-Length', '0')))
            self.respond()

    server = ThreadingHTTPServer(('127.0.0.1', 0), RedirectHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = 'http://127.0.0.1:%d' % server.server_address[1]
    try:
        with patch('urllib.request.getproxies', return_value={}):
            fetcher = R.RealFetcher('lst-recorder-v2-offline-test')
            for code in (301, 302, 303, 307, 308):
                before = len(calls)
                status, _, _, err = fetcher.fetch('GET', base + '/redirect/%d' % code, None, 2, 1024)
                check('http_%d_not_followed' % code, status == code and err is None and calls[before:] == [('GET', '/redirect/%d' % code)],
                      {'status': status, 'requests': calls[before:]})
            cfg = json.loads(json.dumps(BASE_CFG))
            cfg['endpoints']['rpc'] = base + '/redirect/302'
            study = os.path.join(scratch, 'redirect_recorder'); os.makedirs(study)
            world = FakeWorld()
            rec = R.Recorder(cfg, study, 'run', clock=FakeClock(world), fetcher=fetcher,
                             statvfs=lambda p: SV(10**10), tree_bytes_fn=lambda p: 1)
            before = len(calls)
            reason = rec.run()
            rep = V.verify(os.path.join(study, 'runs', 'run'))
            check('redirect_stops_recorder_after_one_call', reason == 'HTTP_302' and rep['run']['reads'] == 1
                  and calls[before:] == [('POST', '/redirect/302')],
                  {'reason': reason, 'requests': calls[before:], 'verdict': rep['verdict']})
    finally:
        server.shutdown(); server.server_close(); thread.join(timeout=2)

    check('every_stopped_run_self_consistent', all(all(x is True for x in row[1:]) for row in CONSISTENCY), {'rows': CONSISTENCY})
    out = {'what': 'offline tests of lst_recorder_v2_0_1.py and verify_run_v2.py (mocked endpoints and localhost only)', 'python': sys.version.split()[0],
           'results': res, 'passed': sum(v['pass'] for v in res.values()), 'total': len(res), 'all_pass': all(v['pass'] for v in res.values())}
    txt = json.dumps(out, indent=1, sort_keys=True, default=str)
    if out_fn: open(out_fn, 'w').write(txt + '\n')
    print(json.dumps({k: v['pass'] for k, v in res.items()}, indent=1)); print('passed %d/%d' % (out['passed'], out['total']))


if __name__ == '__main__':
    main()
