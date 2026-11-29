#!/usr/bin/env python3
"""LST recorder v2.1.1: a file-backed, fail-closed public-data recorder with a calibrated clock rule (Python 3.10+,
standard library only). Implements clock-coverage-calibration-rule-v2 (PROPOSED; not frozen) with the corrections of
clock-coverage-calibration-rule-v2-addendum-a.md. Version 2.1.0 stays unchanged in lst_recorder_v2_1_0.py.

Changes in 2.1.1 (root review of 2.1.0, 2026-11-15; no constant, budget, source or schedule changed):
- The window fit (preflight <= preflight_max_s and preflight + collection_s <= total_max_s, on both the monotonic
  and the wall clock) is checked again immediately after the calibration record is durable and before t0 is set or
  any scheduled request is sent. A slow fsync of that record is therefore a DATA GATE, not a late start.
- The preflight time budget and window checks use both clocks (the larger elapsed value).
- The completed-task idle tail also stops at the total time cap (total_max_s), not only at the window end. If the
  total cap has already passed when the tail is checked (for example after a slow checkpoint write), the run stops
  with TOTAL_TIME_CAP instead of COMPLETED, even when the window end has also passed.
- Before the in-run clock read is sent, its state source must be the latest valid state receipt (same seq and slot);
  otherwise the run stops with INTERNAL_CLOCK_SOURCE_MISMATCH before the request.
- STOPPED.json and the stop record carry total_over_budget_s.

Blocking-I/O limitation (honest scope): budgets are enforced at decision points: before each send, between phases,
on every idle tick and at every checkpoint. A single blocking call (fsync, write, statvfs or the study-size walk, DNS
resolution, TLS setup, or a slowly trickled HTTP body; urllib's timeout bounds each socket operation, not the whole
reply) can overrun a budget by its own duration, and Python cannot interrupt it. The overrun is detected when the call
returns, the run stops at the next decision point, and the verifier fails it. No hard-kill guarantee is claimed; a
hard wall-clock limit needs an external supervisor, and even that cannot instantly end an uninterruptible kernel wait.

Public, no-key HTTP reads only. No wallet, key, signature, order, account or paid service. No retries, no automatic
restart, no backfill, no background continuation: the process exits when the run stops.

Changes from 2.0.1, which stays unchanged in lst_recorder_v2_0_1.py:
- A bounded preflight before t0 calibrates the Solana slot rate. It makes at most budget.preflight_max_reads reads
  (8), stays within preflight_max_s (120 s) and preflight_max_bytes, and keeps the scheduled reads (52) reserved.
  Reads: getEpochInfo (epoch-counter consistency), getRecentPerformanceSamples(60) and two historical getBlockTime
  points at least 1,000 s apart (no waiting). A point may use one earlier alternative slot, only after a null result
  or a listed skipped/unavailable error code; every other error fails closed. Checks: cross-check agreement, the
  pinned operating-range assumption, chain-versus-wall lag, server Date, cache headers and a documented suspend
  detector. Any failure is a DATA GATE before the first scheduled request.
- The absolute slot-rate band is replaced by an interval guard on both the monotonic and the wall base.
- A cumulative elapsed-time audit (monotonic, wall, chain, server Date) runs at every checkpoint and at the stop.
- RPC replies follow a server-Date window and cache-header policy; the in-run clock read checks chain lag.
- A total time cap (preflight + collection <= total_max_s) and clock provenance are journaled.
- The boot-versus-monotonic guard is named BOOT_MONO_DIVERGENCE: a clock-divergence episode, not confirmed OS sleep.
Unchanged: fixed whole-window denominators, fresh pre-send deadlines, no redirects, durable hash-chained journaling,
duplicate-start refusal, caps and fail-closed stops.

usage: python3 -B -I lst_recorder_v2_1_1.py --config <config.json> --study-dir <study dir> --run-id <new id>
"""
import email.utils, errno, hashlib, json, math, os, platform, statistics, sys, time, urllib.error, urllib.parse, urllib.request

VERSION = '2.1.1'
RULE = 'clock-coverage-calibration-rule-v2'
GENESIS = 'GENESIS'
HEADER_KEYS = ('date', 'age', 'cache-control', 'content-type', 'retry-after', 'cf-cache-status')


class StopRun(Exception):
    def __init__(self, reason, detail=None):
        super().__init__(reason)
        self.reason, self.detail = reason, detail


class Refused(Exception):
    pass


class RealClock:
    def wall_ns(self): return time.time_ns()
    def mono_ns(self): return time.monotonic_ns()

    def boot_ns(self):
        try: return time.clock_gettime_ns(time.CLOCK_BOOTTIME)
        except (AttributeError, OSError): return None

    def sleep(self, s): time.sleep(max(0.0, s))

    def provenance(self):
        out = {'source': 'CPython runtime self-report (time.get_clock_info, platform, sys); not an OS attestation',
               'python': sys.version.split()[0], 'python_implementation': platform.python_implementation(), 'executable': sys.executable,
               'sys_platform': sys.platform, 'platform': platform.platform(), 'boot_clock_available': self.boot_ns() is not None}
        for name in ('time', 'monotonic'):
            ci = time.get_clock_info(name)
            out[name] = {'implementation': ci.implementation, 'monotonic': ci.monotonic, 'adjustable': ci.adjustable, 'resolution': ci.resolution}
        return out


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class RealFetcher:
    def __init__(self, user_agent):
        self.ua = user_agent
        self.opener = urllib.request.build_opener(NoRedirect())

    def fetch(self, method, url, body, timeout_s, max_bytes):
        hdr = {'user-agent': self.ua, 'accept': 'application/json'}
        if body is not None: hdr['content-type'] = 'application/json'
        req = urllib.request.Request(url, data=body, headers=hdr, method=method)
        try:
            with self.opener.open(req, timeout=timeout_s) as r:
                return r.status, {k.lower(): v for k, v in r.headers.items()}, r.read(max_bytes + 1), None
        except urllib.error.HTTPError as e:
            try: data = e.read(max_bytes + 1)
            except Exception: data = b''
            return e.code, {k.lower(): v for k, v in (e.headers.items() if e.headers else [])}, data, None
        except Exception as e:  # URLError, timeout, TLS or proxy refusal: recorded, never retried
            return -1, {}, b'', (type(e).__name__ + ': ' + str(e))[:300]


def fsync_dir(path):
    try:
        fd = os.open(path, os.O_RDONLY)
        try: os.fsync(fd)
        finally: os.close(fd)
    except OSError:
        pass


def create_once(path, data):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        off = 0
        while off < len(data): off += os.write(fd, data[off:])
        os.fsync(fd)
    finally:
        os.close(fd)
    fsync_dir(os.path.dirname(path))


class Journal:
    """Append-only, hash-chained NDJSON journal. Each line carries seq and prev (sha256 of the previous line)."""

    def __init__(self, run_dir, max_file_bytes, writer=None):
        self.dir, self.max = run_dir, max_file_bytes
        self.idx, self.fd, self.prev, self.seq = -1, None, GENESIS, 0
        self.bytes, self.file_bytes, self.files = 0, 0, []
        self._write = writer or os.write
        self._open_next()

    def _open_next(self):
        if self.fd is not None:
            os.fsync(self.fd); os.close(self.fd)
        self.idx += 1
        fn = 'journal-%03d.ndjson' % self.idx
        self.fd = os.open(os.path.join(self.dir, fn), os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_APPEND, 0o600)
        fsync_dir(self.dir)
        self.files.append(fn); self.file_bytes = 0

    def append(self, rec):
        self.seq += 1
        rec = dict(rec, seq=self.seq, prev=self.prev)
        line = json.dumps(rec, sort_keys=True, separators=(',', ':'), ensure_ascii=True).encode('ascii')
        if self.file_bytes and self.file_bytes + len(line) + 1 > self.max: self._open_next()
        data = line + b'\n'; off = 0
        while off < len(data): off += self._write(self.fd, data[off:])
        os.fsync(self.fd)
        self.prev = hashlib.sha256(line).hexdigest()
        self.bytes += len(data); self.file_bytes += len(data)
        return rec

    def close(self):
        if self.fd is not None:
            os.fsync(self.fd); os.close(self.fd); self.fd = None


def tree_bytes(path):
    tot = 0
    for root, _, files in os.walk(path):
        for f in files:
            try: tot += os.path.getsize(os.path.join(root, f))
            except OSError: pass
    return tot


def unfinished_runs(runs_root, exclude=None):
    out = []
    if not os.path.isdir(runs_root): return out
    for name in sorted(os.listdir(runs_root)):
        p = os.path.join(runs_root, name)
        if name == exclude or not os.path.isdir(p): continue
        if os.path.exists(os.path.join(p, 'RUN.lock')) and not any(os.path.exists(os.path.join(p, f)) for f in ('STOPPED.json', 'CLOSED_AFTER_CRASH.json')):
            out.append(name)
    return out


def is_int(x): return isinstance(x, int) and not isinstance(x, bool)


def date_ms_of(value):
    """HTTP Date header to Unix milliseconds (UTC); None when absent or unparseable."""
    if not value: return None
    try:
        dt = email.utils.parsedate_to_datetime(value)
    except Exception:
        return None
    if dt is None: return None
    if dt.tzinfo is None:
        import datetime
        dt = dt.replace(tzinfo=datetime.timezone.utc)
    return int(dt.timestamp() * 1000)


def header_policy(server_date_rule, hdrs, send_wall_ns, recv_wall_ns):
    """Server-Date window and cache classification of one reply (rule v2 section 3)."""
    age = str(hdrs.get('age') or '').strip(); cf = str(hdrs.get('cf-cache-status') or '').strip().upper()
    cached = age not in ('', '0') or cf in server_date_rule['cached_cf_cache_status']
    d = date_ms_of(hdrs.get('date'))
    out = {'cached': cached, 'date_ms': d, 'date_window_ok': None}
    if hdrs.get('date') and d is None: out['date_unparseable'] = True
    if d is not None and not cached:
        lo = send_wall_ns // 10**6 - 999 - server_date_rule['tolerance_ms']; hi = recv_wall_ns // 10**6 + server_date_rule['tolerance_ms']
        out['date_window_ok'] = lo <= d <= hi
    return out


def interval_decision(rule, r_ref, dslot, dmono_s, dwall_s):
    """Two-base interval guard of rule v2: returns the evaluation record (fail_bases empty when it passes)."""
    G = rule['interval_guard']
    out = {'dslot': dslot, 'dmono_s': round(dmono_s, 3), 'dwall_s': round(dwall_s, 3), 'evaluated': max(dmono_s, dwall_s) >= G['min_interval_s'], 'fail_bases': []}
    if out['evaluated']:
        for name, dt in (('mono', dmono_s), ('wall', dwall_s)):
            exp = r_ref * dt; allow = max(G['allowance_slots_abs'], G['allowance_rel'] * exp); res = dslot - exp
            out[name] = {'expected_slots': round(exp, 2), 'residual_slots': round(res, 2), 'allowance_slots': round(allow, 2)}
            if abs(res) > allow: out['fail_bases'].append(name)
    return out


def audit_decision(rule, r_ref, first, last, date_first, date_last, final):
    """Cumulative elapsed-time audit of rule v2 from the first and latest valid state receipts."""
    if r_ref is None: return {'status': 'NOT_EVALUABLE_NO_CALIBRATION', 'fails': []}
    if first is None or last is None or first['seq'] == last['seq']:
        return {'status': 'NOT_EVALUABLE_FEWER_THAN_TWO_STATE_SAMPLES', 'fails': ['fewer_than_two_state_samples'] if final else []}
    Cu, D = rule['cumulative'], rule['server_date']
    dm = (last['recv_mono_ns'] - first['recv_mono_ns']) / 1e9; dw = (last['recv_wall_ns'] - first['recv_wall_ns']) / 1e9; dc = (last['slot'] - first['slot']) / r_ref
    tol = max(Cu['chain_tolerance_slots_abs'] / r_ref, Cu['chain_tolerance_rel'] * dm)
    fails = []
    if abs(dw - dm) > Cu['wall_mono_tolerance_s']: fails.append('wall_minus_mono')
    if abs(dc - dm) > tol: fails.append('chain_minus_mono')
    if abs(dc - dw) > tol: fails.append('chain_minus_wall')
    out = {'span_mono_s': round(dm, 3), 'span_wall_s': round(dw, 3), 'span_chain_s': round(dc, 3), 'chain_tolerance_s': round(tol, 3),
           'wall_minus_mono_s': round(dw - dm, 3), 'chain_minus_mono_s': round(dc - dm, 3), 'chain_minus_wall_s': round(dc - dw, 3)}
    if date_first is not None and date_last is not None and date_first['seq'] != date_last['seq']:
        dD = (date_last['date_ms'] - date_first['date_ms']) / 1000; dW = (date_last['recv_wall_ns'] - date_first['recv_wall_ns']) / 1e9
        out.update({'date_span_s': dD, 'date_wall_span_s': round(dW, 3), 'server_date_minus_wall_s': round(dD - dW, 3)})
        if abs(dD - dW) > D['audit_tolerance_s']: fails.append('server_date_minus_wall')
        if final and dW < D['audit_min_span_s']: fails.append('server_date_span_short')
    elif final:
        fails.append('server_date_unavailable')
    out['status'] = 'FAIL' if fails else 'PASS'; out['fails'] = fails
    return out


class Recorder:
    PRIORITY = {'state': 0, 'clock': 1, 'quotes': 2, 'dex': 3}

    def __init__(self, cfg, study_dir, run_id, clock=None, fetcher=None, writer=None, statvfs=None, tree_bytes_fn=None, flock=True):
        self.cfg, self.study, self.run_id = cfg, study_dir, run_id
        self.clock = clock or RealClock()
        self.fetcher = fetcher or RealFetcher('lst-recorder-v2/' + VERSION)
        self.writer, self.statvfs = writer, statvfs or os.statvfs
        self.tree_bytes = tree_bytes_fn or tree_bytes
        self.use_flock = flock
        self.runs_root = os.path.join(study_dir, 'runs')
        self.run_dir = os.path.join(self.runs_root, run_id)
        self.cfg_sha = hashlib.sha256(json.dumps(cfg, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
        self.lock_fd = None; self.flock_state = 'not tried'
        self.journal = None; self.ck_fd = None
        self.reads = 0; self.bytes_rx = 0; self.written_other = 0
        self.last_send = {}; self.last_global = None
        self.metrics = {}; self.tasks = []; self.done = {}
        self.guards = []; self.last_state_slot = None; self.last_state_mono = None; self.server_off = {}
        self.last_ck_mono = None; self.study_bytes0 = None; self.stop_reason = None; self.stop_detail = None
        self.phase = 'setup'; self.pf_reads = 0; self.pf_bytes = 0; self.pf0_mono = self.pf0_wall = None
        self.t0_mono = self.t0_wall = None; self.t0_set = False
        self.cal = None; self.provenance = None
        self.first_state = None; self.last_state = None; self.date_first = None; self.date_last = None; self.n_state_valid = 0
        self.clock_src = None; self.final_audit = None

    # ---------- setup ----------
    def validate_config(self):
        c = self.cfg; B = c.get('budget') or {}; R = c.get('clock_rule') or {}
        n = sum(s['count'] * len(s['requests']) for s in c['series'])
        probs = []
        if c.get('version') != VERSION: probs.append('config version %s != %s' % (c.get('version'), VERSION))
        if R.get('rule_version') != RULE: probs.append('clock_rule.rule_version')
        if n != B.get('scheduled_reads'): probs.append('scheduled reads %d != budget %s' % (n, B.get('scheduled_reads')))
        if c['caps']['reads'] != B.get('total_reads') or B.get('preflight_max_reads', 10**9) + n > c['caps']['reads']: probs.append('read budget')
        alt = (R.get('blocktime') or {}).get('max_alternatives_per_point')
        if alt not in (0, 1): probs.append('max_alternatives_per_point must be 0 or 1')
        elif 2 + 2 * (1 + alt) > B.get('preflight_max_reads', 0): probs.append('worst-case preflight reads exceed preflight_max_reads')
        if c['wall_cap_s'] != B.get('collection_s') or B.get('preflight_max_s', 10**9) + c['wall_cap_s'] > B.get('total_max_s', 0): probs.append('time budget')
        if c['caps']['bytes_rx'] != B.get('total_bytes') or not 0 < B.get('preflight_max_bytes', 0) < c['caps']['bytes_rx']: probs.append('byte budget')
        if c['caps']['min_free_bytes'] != B.get('min_free_bytes') or c['caps']['study_max_bytes'] != B.get('study_max_bytes'): probs.append('disk budget')
        if any(lab.startswith('pf_') for s in c['series'] for lab in s['requests']): probs.append('scheduled label uses the pf_ prefix')
        if probs: raise Refused('CONFIG_BUDGET_INCONSISTENT: ' + '; '.join(probs))

    def acquire(self):
        os.makedirs(self.runs_root, exist_ok=True)
        if self.use_flock:
            fd = os.open(os.path.join(self.study, 'RECORDER.lock'), os.O_RDWR | os.O_CREAT, 0o600)
            try:
                import fcntl
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                self.lock_fd, self.flock_state = fd, 'held'
            except BlockingIOError:
                os.close(fd); raise Refused('DUPLICATE_START: another recorder process holds the study lock')
            except OSError as e:
                os.close(fd); self.flock_state = 'unavailable (%s)' % errno.errorcode.get(e.errno, e.errno)
        other = unfinished_runs(self.runs_root, exclude=self.run_id)
        if other: raise Refused('DUPLICATE_START: unfinished run(s) without STOPPED.json: %s' % ', '.join(other))
        try: os.mkdir(self.run_dir)
        except FileExistsError: raise Refused('DUPLICATE_START: run directory already exists (no restart or resume)')
        ident = {'version': VERSION, 'run_id': self.run_id, 'pid': os.getpid(), 'config_sha256': self.cfg_sha,
                 'start_wall_ns': self.clock.wall_ns(), 'flock': self.flock_state}
        create_once(os.path.join(self.run_dir, 'RUN.lock'), json.dumps(ident, sort_keys=True).encode() + b'\n')
        self.written_other += 300

    def build_tasks(self):
        c = self.cfg; n = 0
        for s in c['series']:
            for occ in range(s['count']):
                due = s['offset_s'] + occ * s['period_s']; prev = None
                for idx, label in enumerate(s['requests']):
                    dl = due + (s['tolerance_s'] if idx == 0 else s.get('leg_deadline_s', s['tolerance_s']))
                    t = {'id': n, 'series': s['name'], 'occ': occ, 'idx': idx, 'label': label, 'stream': self.stream_of(label),
                         'due_ns': int(due * 1e9), 'deadline_ns': int(dl * 1e9), 'dep': prev}
                    self.tasks.append(t); prev = n; n += 1
        for name, spec in self.expected_metrics().items():
            self.metrics[name] = {'expected': spec, 'valid': 0, 'invalid': 0, 'missed': 0, 'not_run': 0}

    def expected_metrics(self):
        out = {}
        for s in self.cfg['series']:
            if s['name'] == 'state': out['state'] = s['count']
            elif s['name'] == 'quotes':
                out['cb'] = s['count']
                for lab in s['requests']:
                    if lab.startswith('jup:'):
                        _, L, d, sz = lab.split(':')
                        if d == 'buy': out['pair_%s_%sk' % (L, sz)] = s['count']
            elif s['name'] == 'dex': out['dex'] = s['count'] * len(s['requests'])
            elif s['name'] == 'clock': out['clock'] = s['count']
        return out

    @staticmethod
    def stream_of(label):
        if label.startswith('state_') or label == 'clock_blocktime' or label.startswith('pf_'): return 'rpc'
        if label.startswith('jup:'): return 'jup'
        if label == 'cb_ticker': return 'cb'
        if label.startswith('gt:'): return 'gt'
        raise ValueError('unknown label ' + label)

    # ---------- time ----------
    def rel(self): return self.clock.mono_ns() - self.t0_mono

    def guard(self, kind, detail):
        g = {'kind': 'guard', 'guard': kind, 'phase': self.phase, 'detail': detail, 'rel_ms': self.rel() // 10**6, 'wall_ms': self.clock.wall_ns() // 10**6}
        self.guards.append({'guard': kind, 'phase': self.phase, 'detail': detail}); self.journal.append(g)
        if self.cfg['guards']['action'] == 'stop':
            raise StopRun(('DATA_GATE_PREFLIGHT_GUARD_' if self.phase == 'preflight' else 'GUARD_') + kind, detail)

    def clocks(self): return self.clock.wall_ns(), self.clock.mono_ns(), self.clock.boot_ns()

    def check_clocks(self, before, after, expected_s, what):
        g = self.cfg['guards']
        (w0, m0, b0), (w1, m1, b1) = before, after
        dw, dm = (w1 - w0) / 1e9, (m1 - m0) / 1e9
        if dm < 0: self.guard('MONO_BACKWARD', {'dm_s': dm, 'during': what})
        if dw < -g['wall_mono_divergence_s']: self.guard('WALL_BACKWARD', {'dw_s': dw, 'during': what})
        if b0 is not None and b1 is not None and (b1 - b0) / 1e9 - dm > g['boot_mono_divergence_s']:
            self.guard('BOOT_MONO_DIVERGENCE', {'db_s': round((b1 - b0) / 1e9, 3), 'dm_s': round(dm, 3), 'during': what, 'label': 'clock-divergence episode, not confirmed OS sleep'})
        if expected_s is not None and dm - expected_s > g['stall_s']: self.guard('STALL', {'dm_s': round(dm, 3), 'expected_s': round(expected_s, 3), 'during': what})
        if abs(dw - dm) > g['wall_mono_divergence_s']:
            self.guard('WALL_MONO_DIVERGENCE', {'dw_s': round(dw, 3), 'dm_s': round(dm, 3), 'during': what, 'label': 'clock-divergence episode, not confirmed OS sleep'})

    def sleep(self, s):
        before = self.clocks(); self.clock.sleep(s); self.check_clocks(before, self.clocks(), s, 'sleep')

    # ---------- caps ----------
    def check_time_budget(self, complete=False):
        stamp = self.clocks()
        elapsed_mono_s = (stamp[1] - self.t0_mono) / 1e9
        elapsed_wall_s = (stamp[0] - self.t0_wall) / 1e9
        total_s = max((stamp[1] - self.pf0_mono) / 1e9, (stamp[0] - self.pf0_wall) / 1e9)
        if total_s >= self.cfg['budget']['total_max_s'] and not complete:
            raise StopRun('TOTAL_TIME_CAP', {'total_s': total_s})
        if max(elapsed_mono_s, elapsed_wall_s) >= self.cfg['wall_cap_s'] and not complete:
            raise StopRun('WALL_CAP', {'elapsed_mono_s': elapsed_mono_s, 'elapsed_wall_s': elapsed_wall_s})
        return stamp

    def check_disk_and_size(self):
        st = self.statvfs(self.run_dir); free = st.f_bavail * st.f_frsize
        if free < self.cfg['caps']['min_free_bytes']: raise StopRun('DISK_GUARD', {'free_bytes': free})
        size = self.tree_bytes(self.study)
        if size > self.cfg['caps']['study_max_bytes']: raise StopRun('STUDY_SIZE_CAP', {'study_bytes': size})
        return free, size

    # ---------- preflight (rule v2 section 1) ----------
    def pf_call(self, label, method, params):
        c = self.cfg; B = c['budget']
        if self.pf_reads + 1 > B['preflight_max_reads']:
            raise StopRun('DATA_GATE_PREFLIGHT_READ_BUDGET', {'label': label, 'preflight_reads': self.pf_reads, 'max': B['preflight_max_reads']})
        while True:  # spacing wait; guards stay active while sleeping
            now = self.clock.mono_ns(); start = now
            if self.last_global is not None: start = max(start, self.last_global + c['spacing_ms']['global'] * 10**6)
            if 'rpc' in self.last_send: start = max(start, self.last_send['rpc'] + c['spacing_ms']['rpc'] * 10**6)
            if start <= now: break
            self.sleep(min((start - now) / 1e9, c['guards']['tick_s']))
        before = self.clocks()
        elapsed = max((before[1] - self.pf0_mono) / 1e9, (before[0] - self.pf0_wall) / 1e9)  # both clocks
        if elapsed + c['timeout_s'] > B['preflight_max_s']:  # fresh pre-send check: the read could not finish inside the budget
            raise StopRun('DATA_GATE_PREFLIGHT_TIME_BUDGET', {'label': label, 'elapsed_s': round(elapsed, 3), 'timeout_s': c['timeout_s'], 'max_s': B['preflight_max_s']})
        remaining = min(B['preflight_max_bytes'] - self.pf_bytes, c['caps']['bytes_rx'] - self.bytes_rx)
        if remaining < 2: raise StopRun('DATA_GATE_PREFLIGHT_BYTE_BUDGET', {'label': label, 'preflight_bytes': self.pf_bytes})
        limit = min(c['caps']['max_response_bytes'], remaining - 1)
        body = json.dumps({'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params}, separators=(',', ':')).encode()
        gap_g = None if self.last_global is None else (before[1] - self.last_global) // 10**6
        gap_s = None if 'rpc' not in self.last_send else (before[1] - self.last_send['rpc']) // 10**6
        self.reads += 1; self.pf_reads += 1; self.last_global = before[1]; self.last_send['rpc'] = before[1]
        url = c['endpoints']['rpc']
        status, hdrs, data, err = self.fetcher.fetch('POST', url, body, c['timeout_s'], limit)
        after = self.clocks()
        over = len(data) > limit
        data = data[:limit + 1] if over else data
        self.bytes_rx += len(data); self.pf_bytes += len(data)
        text = data.decode('utf-8', errors='replace')
        rec = {'kind': 'req', 'phase': 'preflight', 'series': 'preflight', 'occ': 0, 'idx': self.pf_reads - 1, 'task': None, 'label': label, 'stream': 'rpc',
               'method': 'POST', 'url': url, 'req_body': body.decode(), 'rpc_method': method, 'params': params,
               'send_pf_rel_ms': (before[1] - self.pf0_mono) // 10**6, 'dur_ms': (after[1] - before[1]) // 10**6,
               'send_wall_ns': before[0], 'recv_wall_ns': after[0], 'send_mono_ns': before[1], 'recv_mono_ns': after[1],
               'send_boot_ns': before[2], 'recv_boot_ns': after[2], 'gap_global_ms': gap_g, 'gap_stream_ms': gap_s, 'status': status, 'err': err,
               'headers': {k: hdrs[k] for k in HEADER_KEYS if k in hdrs}, 'bytes': len(data), 'body_sha256': hashlib.sha256(data).hexdigest(),
               'truncated': over, 'body': text}
        rec.update(header_policy(c['clock_rule']['server_date'], hdrs, before[0], after[0]))
        if err: outcome = ('stop', 'FETCH_ERROR', err)
        elif status != 200: outcome = ('stop', 'HTTP_%s' % status, hdrs.get('retry-after'))
        elif over: outcome = ('stop', 'BYTE_BUDGET', {'bytes': len(data)})
        else:
            try: j = json.loads(text)
            except Exception: j = None
            if not isinstance(j, dict): outcome = ('stop', 'PARSE_ERROR', None)
            elif 'error' in j:
                e = j['error'] if isinstance(j['error'], dict) else {}
                outcome = ('rpc_error', e.get('code'), str(e.get('message', ''))[:200])
            elif 'result' not in j: outcome = ('stop', 'SHAPE', None)
            else: outcome = ('ok', j['result'], None)
        rec['pf_outcome'] = outcome[1] if outcome[0] == 'stop' else outcome[0]
        if outcome[0] == 'rpc_error': rec['rpc_error_code'] = outcome[1]
        self.journal.append(rec)
        self.check_clocks(before, after, None, 'preflight request')
        if (after[1] - before[1]) / 1e9 > c['timeout_s'] + c['guards']['stall_s']:
            self.guard('STALL', {'dur_s': (after[1] - before[1]) / 1e9, 'during': 'preflight request'})
        if outcome[0] == 'stop': raise StopRun('DATA_GATE_PREFLIGHT_' + outcome[1], {'label': label, 'detail': outcome[2]})
        if rec['cached']: raise StopRun('DATA_GATE_PREFLIGHT_CACHED_REPLY', {'label': label, 'headers': rec['headers']})
        if rec['date_ms'] is None: raise StopRun('DATA_GATE_PREFLIGHT_SERVER_DATE_MISSING', {'label': label})
        if not rec['date_window_ok']:
            raise StopRun('DATA_GATE_PREFLIGHT_SERVER_DATE', {'label': label, 'date_ms': rec['date_ms'], 'send_wall_ms': before[0] // 10**6, 'recv_wall_ms': after[0] // 10**6})
        return outcome, rec

    def pf_blocktime(self, key, s0):
        Bt = self.cfg['clock_rule']['blocktime']; allowed = Bt['alternative_allowed']
        tried, s = [], s0
        for k in range(1 + Bt['max_alternatives_per_point']):  # the primary point plus at most one alternative (validated)
            lab = 'pf_bt_%s' % key + ('' if k == 0 else '_alt%d' % k)
            (kind, val, msg), rec = self.pf_call(lab, 'getBlockTime', [s])
            if kind == 'ok' and is_int(val):
                return {'requested_slot': s0, 'slot': s, 'block_time': val, 'alternatives_used': k, 'tried': tried, 'label': lab}
            documented = (kind == 'ok' and val is None and allowed['null_result']) or (kind == 'rpc_error' and val in allowed['rpc_error_codes'])
            tried.append({'slot': s, 'outcome': 'null' if kind == 'ok' and val is None else ('rpc_error' if kind == 'rpc_error' else 'shape'), 'code': val if kind == 'rpc_error' else None, 'message': msg})
            if not documented:
                if kind == 'rpc_error': raise StopRun('DATA_GATE_PREFLIGHT_RPC_ERROR', {'label': lab, 'code': val, 'message': msg})
                raise StopRun('DATA_GATE_PREFLIGHT_SHAPE', {'label': lab, 'result_type': type(val).__name__})
            s -= Bt['alternative_step_back_slots']
        raise StopRun('DATA_GATE_PREFLIGHT_BLOCKTIME_UNAVAILABLE', {'point': key, 'requested_slot': s0, 'tried': tried})

    def preflight(self):
        C = self.cfg['clock_rule']; P = C['perf']; prov = self.provenance or {}; sd = C['suspend_detector']; B = self.cfg['budget']
        if sd['accept_boot_clock'] and prov.get('boot_clock_available'):
            detector = 'boot-versus-monotonic and wall-versus-monotonic divergence'
        elif prov.get('sys_platform') == 'darwin' and (prov.get('monotonic') or {}).get('implementation') in sd['accept_macos_monotonic_implementations']:
            detector = 'wall-versus-monotonic divergence only (no boot clock; mach_absolute_time is documented not to advance during sleep; not observed on this route)'
        else:
            raise StopRun('DATA_GATE_PREFLIGHT_NO_DOCUMENTED_SUSPEND_DETECTOR', {'sys_platform': prov.get('sys_platform'), 'monotonic': prov.get('monotonic'),
                                                                                'boot_clock_available': prov.get('boot_clock_available')})
        # 1. epoch-counter consistency (does not attest the 200 ms activation)
        (kind, res, msg), rec = self.pf_call('pf_epoch', 'getEpochInfo', [{'commitment': 'confirmed'}])
        if kind == 'rpc_error': raise StopRun('DATA_GATE_PREFLIGHT_RPC_ERROR', {'label': 'pf_epoch', 'code': res, 'message': msg})
        if not (isinstance(res, dict) and all(is_int(res.get(k)) for k in ('absoluteSlot', 'epoch', 'slotIndex', 'slotsInEpoch'))):
            raise StopRun('DATA_GATE_PREFLIGHT_SHAPE', {'label': 'pf_epoch'})
        spe = C['epoch_counter']['slots_per_epoch']
        if not (res['slotsInEpoch'] == spe and 0 <= res['slotIndex'] < spe and res['absoluteSlot'] - res['slotIndex'] == spe * res['epoch']):
            raise StopRun('DATA_GATE_PREFLIGHT_EPOCH_COUNTER_INCONSISTENT', {k: res[k] for k in ('absoluteSlot', 'epoch', 'slotIndex', 'slotsInEpoch')})
        s_now, epoch, slot_index, recv_wall_now = res['absoluteSlot'], res['epoch'], res['slotIndex'], rec['recv_wall_ns']
        # 2. the 60 most recent performance samples
        (kind, res, msg), rec = self.pf_call('pf_perf', 'getRecentPerformanceSamples', [P['limit']])
        if kind == 'rpc_error': raise StopRun('DATA_GATE_PREFLIGHT_RPC_ERROR', {'label': 'pf_perf', 'code': res, 'message': msg})
        if not isinstance(res, list): raise StopRun('DATA_GATE_PREFLIGHT_SHAPE', {'label': 'pf_perf'})
        if len(res) < P['required_samples']: raise StopRun('DATA_GATE_PREFLIGHT_PERF_INSUFFICIENT', {'samples': len(res), 'required': P['required_samples']})
        used = res[:P['required_samples']]
        if not all(isinstance(x, dict) and all(is_int(x.get(k)) for k in ('slot', 'numSlots', 'samplePeriodSecs')) for x in used):
            raise StopRun('DATA_GATE_PREFLIGHT_SHAPE', {'label': 'pf_perf'})
        if any(x['samplePeriodSecs'] != P['sample_period_s'] or x['numSlots'] <= 0 for x in used) or any(b['slot'] >= a['slot'] for a, b in zip(used, used[1:])):
            raise StopRun('DATA_GATE_PREFLIGHT_PERF_INVALID', {'periods': sorted({x['samplePeriodSecs'] for x in used}), 'min_numSlots': min(x['numSlots'] for x in used)})
        newest_age, oldest_age = s_now - used[0]['slot'], s_now - used[-1]['slot']
        lo, hi = P['newest_age_slots_window']
        if not lo <= newest_age <= hi or oldest_age > P['max_oldest_age_slots']:
            raise StopRun('DATA_GATE_PREFLIGHT_PERF_STALE', {'newest_age_slots': newest_age, 'oldest_age_slots': oldest_age})
        r_perf = statistics.median([x['numSlots'] / x['samplePeriodSecs'] for x in used])
        # 3. two historical block times at least min_chain_span_s apart, resolved slots stored
        pts = C['blocktime']['points_back_from_s_now']
        bt_b = self.pf_blocktime('b', s_now - pts['b'])
        bt_a = self.pf_blocktime('a', s_now - pts['a'])
        span = bt_b['block_time'] - bt_a['block_time']
        if span < C['blocktime']['min_chain_span_s']:
            raise StopRun('DATA_GATE_PREFLIGHT_CHAIN_SPAN_SHORT', {'span_s': span, 'slot_a': bt_a['slot'], 'slot_b': bt_b['slot']})
        r_chain = (bt_b['slot'] - bt_a['slot']) / span
        # 4. cross-check agreement and the pinned operating-range assumption
        r_ref = (r_perf + r_chain) / 2
        if abs(r_perf - r_chain) > C['agreement_max_rel'] * r_ref:
            raise StopRun('DATA_GATE_PREFLIGHT_TIMING_CROSS_CHECKS_DISAGREE', {'r_perf': r_perf, 'r_chain': r_chain})
        ratio = r_ref / C['target']['nominal_slots_per_s']; lo, hi = C['operating_range_over_target']
        if not lo <= ratio <= hi:
            raise StopRun('DATA_GATE_PREFLIGHT_OUTSIDE_ASSUMED_OPERATING_RANGE', {'r_ref': r_ref, 'ratio_to_target': ratio, 'range': [lo, hi]})
        # 5. chain versus local wall
        lag = recv_wall_now / 1e9 - (bt_b['block_time'] + (s_now - bt_b['slot']) / r_ref)
        lo, hi = C['chain_lag_window_s']
        if not lo <= lag <= hi: raise StopRun('DATA_GATE_PREFLIGHT_CHAIN_WALL_OFFSET', {'chain_lag_s': lag, 'window_s': [lo, hi]})
        # 6. the scheduled window must still fit the complete budget (checked again after the calibration record is durable)
        elapsed = self.window_fit_check('before durable calibration')
        self.cal = {'s_now': s_now, 'epoch': epoch, 'slot_index': slot_index, 'perf_samples_used': len(used), 'perf_newest_slot': used[0]['slot'],
                    'perf_oldest_slot': used[-1]['slot'], 'perf_newest_age_slots': newest_age, 'perf_oldest_age_slots': oldest_age, 'r_perf': r_perf,
                    'blocktime_b': bt_b, 'blocktime_a': bt_a, 'chain_span_s': span, 'r_chain': r_chain, 'r_ref': r_ref,
                    'agreement_rel': abs(r_perf - r_chain) / r_ref, 'ratio_to_target': ratio, 'chain_lag_s': lag,
                    'preflight_reads': self.pf_reads, 'preflight_bytes': self.pf_bytes, 'preflight_elapsed_s': elapsed,
                    'suspend_detector': detector, 'boot_clock_available': prov.get('boot_clock_available')}
        self.journal.append(dict({'kind': 'calibration', 'rule': RULE}, **self.cal))

    def window_fit_check(self, when):
        """Preflight <= preflight_max_s and preflight + collection_s <= total_max_s on both clocks, and 52 reads still reserved."""
        B = self.cfg['budget']; w, m, _ = self.clocks()
        el_m, el_w = (m - self.pf0_mono) / 1e9, (w - self.pf0_wall) / 1e9; elapsed = max(el_m, el_w)
        if elapsed > B['preflight_max_s'] or elapsed + self.cfg['wall_cap_s'] > B['total_max_s'] or self.reads + B['scheduled_reads'] > self.cfg['caps']['reads']:
            raise StopRun('DATA_GATE_PREFLIGHT_WINDOW_IMPOSSIBLE', {'when': when, 'elapsed_mono_s': round(el_m, 3), 'elapsed_wall_s': round(el_w, 3), 'reads': self.reads})
        return elapsed

    # ---------- requests ----------
    def build_request(self, t):
        c = self.cfg; ep = c['endpoints']; lab = t['label']
        rpc = lambda method, params: ('POST', ep['rpc'], json.dumps({'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params}, separators=(',', ':')).encode())
        if lab == 'state_gma':
            keys = [u['pool'] for u in c['universe']] + [u['mint'] for u in c['universe']] + [u['reserve'] for u in c['universe']]
            return rpc('getMultipleAccounts', [keys, {'encoding': 'base64', 'commitment': 'confirmed'}])
        if lab == 'state_epoch': return rpc('getEpochInfo', [{'commitment': 'confirmed'}])
        if lab == 'clock_blocktime':
            if self.last_state is None: return None
            self.clock_src = dict(self.last_state)
            return rpc('getBlockTime', [self.last_state['slot']])
        if lab == 'cb_ticker': return ('GET', ep['cb'], None)
        if lab.startswith('jup:'):
            _, L, d, sz = lab.split(':'); u = next(x for x in c['universe'] if x['sym'] == L); SOL = 'So11111111111111111111111111111111111111112'
            amt = c['sizes']['S' + sz] if d == 'buy' else c['sizes']['L' + sz][L]
            q = {'inputMint': SOL if d == 'buy' else u['mint'], 'outputMint': u['mint'] if d == 'buy' else SOL, 'amount': str(amt), 'slippageBps': '50'}
            return ('GET', ep['jup'] + '?' + urllib.parse.urlencode(q), None)
        if lab.startswith('gt:'):
            p = c['dex_pools'][int(lab.split(':')[1])]
            return ('GET', ep['gt'] + '/networks/solana/pools/' + p['id'] + '/trades?trade_volume_in_usd_greater_than=1000', None)
        raise ValueError(lab)

    def validate(self, t, j):
        """Presence/shape checks only; no price or amount value is interpreted. Returns (valid, reason, slot)."""
        lab = t['label']
        if t['stream'] == 'rpc':
            if not isinstance(j, dict) or 'error' in j or 'result' not in j: return False, 'RPC_ERROR', None
            r = j['result']
            if lab == 'state_gma':
                try:
                    v, slot = r['value'], int(r['context']['slot'])
                except Exception: return False, 'SHAPE', None
                n = len(self.cfg['universe']) * 3
                if not isinstance(v, list) or len(v) != n or any(x is None for x in v): return False, 'NULL_ACCOUNT', slot
                if self.last_state_slot is not None and slot <= self.last_state_slot: return False, 'STALE_SLOT', slot
                return True, 'OK', slot
            if lab == 'state_epoch':
                ok = isinstance(r, dict) and is_int(r.get('absoluteSlot')) and is_int(r.get('epoch'))
                return ok, 'OK' if ok else 'SHAPE', r.get('absoluteSlot') if isinstance(r, dict) else None
            if lab == 'clock_blocktime': return is_int(r), 'OK' if is_int(r) else 'SHAPE', None
        if lab == 'cb_ticker':
            ok = isinstance(j, dict) and isinstance(j.get('price'), str) and isinstance(j.get('time'), str)
            return ok, 'OK' if ok else 'SHAPE', None
        if t['stream'] == 'jup':
            ok = isinstance(j, dict) and str(j.get('outAmount', '')).isdigit() and int(j['outAmount']) > 0 and 'error' not in j
            slot = j.get('contextSlot') if isinstance(j, dict) and is_int(j.get('contextSlot')) else None
            return ok, 'OK' if ok else 'SHAPE', slot
        if t['stream'] == 'gt':
            ok = isinstance(j, dict) and isinstance(j.get('data'), list)
            return ok, 'OK' if ok else 'SHAPE', None
        return False, 'UNKNOWN', None

    def execute(self, t):
        c = self.cfg; Rl = c['clock_rule']
        if self.reads >= c['caps']['reads']: raise StopRun('REQUEST_CAP', {'reads': self.reads})
        spec = self.build_request(t)
        if spec is None:
            self.miss(t, 'NO_SLOT_FOR_PARAM', self.rel())
            return False, 'NO_SLOT_FOR_PARAM'
        method, url, body = spec
        if t['label'] == 'clock_blocktime' and (self.clock_src is None or self.last_state is None or self.clock_src.get('seq') != self.last_state['seq']
                                                or self.clock_src.get('slot') != self.last_state['slot']):
            raise StopRun('INTERNAL_CLOCK_SOURCE_MISMATCH', {'clock_src': self.clock_src, 'last_state': self.last_state})  # before any send
        remaining = c['caps']['bytes_rx'] - self.bytes_rx
        if remaining < 2: raise StopRun('BYTE_CAP', {'bytes_rx': self.bytes_rx, 'when': 'before send'})
        limit = min(c['caps']['max_response_bytes'], remaining - 1)  # fetch reads at most limit + 1 <= remaining bytes
        before = self.check_time_budget(); send_rel = before[1] - self.t0_mono
        if send_rel > t['deadline_ns']:
            self.miss(t, 'LATE', send_rel)
            return False, 'LATE'
        gap_g = None if self.last_global is None else (before[1] - self.last_global) // 10**6
        gap_s = None if t['stream'] not in self.last_send else (before[1] - self.last_send[t['stream']]) // 10**6
        self.reads += 1; self.last_global = before[1]; self.last_send[t['stream']] = before[1]
        clock_src = self.clock_src if t['label'] == 'clock_blocktime' else None
        status, hdrs, data, err = self.fetcher.fetch(method, url, body, c['timeout_s'], limit)
        after = self.clocks()
        over = len(data) > limit
        data = data[:limit + 1] if over else data
        self.bytes_rx += len(data)
        text = data.decode('utf-8', errors='replace')
        rec = {'kind': 'req', 'phase': 'collection', 'task': t['id'], 'series': t['series'], 'occ': t['occ'], 'idx': t['idx'], 'label': t['label'], 'stream': t['stream'],
               'method': method, 'url': url, 'req_body': body.decode() if body else None,
               'due_rel_ms': t['due_ns'] // 10**6, 'deadline_rel_ms': t['deadline_ns'] // 10**6, 'send_rel_ms': send_rel // 10**6, 'lateness_ms': (send_rel - t['due_ns']) // 10**6,
               'send_wall_ms': before[0] // 10**6, 'recv_wall_ms': after[0] // 10**6, 'dur_ms': (after[1] - before[1]) // 10**6,
               'send_wall_ns': before[0], 'recv_wall_ns': after[0], 'send_mono_ns': before[1], 'recv_mono_ns': after[1],
               'send_boot_ms': before[2] // 10**6 if before[2] is not None else None, 'recv_boot_ms': after[2] // 10**6 if after[2] is not None else None,
               'gap_global_ms': gap_g, 'gap_stream_ms': gap_s, 'status': status, 'err': err,
               'headers': {k: hdrs[k] for k in HEADER_KEYS if k in hdrs},
               'bytes': len(data), 'body_sha256': hashlib.sha256(data).hexdigest(), 'truncated': over, 'body': text}
        hp = header_policy(Rl['server_date'], hdrs, before[0], after[0]); rec.update(hp)
        valid, why, slot, j = False, None, None, None
        stop = None
        if err: why, stop = 'FETCH_ERROR', ('FETCH_ERROR', err)
        elif status == 429: why, stop = 'HTTP_429', ('HTTP_429', hdrs.get('retry-after'))
        elif status != 200: why, stop = 'HTTP_%s' % status, ('HTTP_%s' % status, None)
        elif over: why, stop = 'BYTE_CAP', ('BYTE_CAP', {'bytes_rx': self.bytes_rx})
        else:
            try: j = json.loads(text)
            except Exception: j = None
            if j is None: why, stop = 'PARSE_ERROR', ('PARSE_ERROR', None)
            else:
                valid, why, slot = self.validate(t, j)
                if why == 'RPC_ERROR': stop = ('RPC_ERROR', (j.get('error') if isinstance(j, dict) else None))
        rec.update({'valid': valid, 'valid_reason': why, 'slot': slot})
        ic = None
        if t['label'] == 'state_gma' and valid and self.last_state is not None and self.cal is not None:
            ic = interval_decision(Rl, self.cal['r_ref'], slot - self.last_state['slot'], (after[1] - self.last_state['recv_mono_ns']) / 1e9,
                                   (after[0] - self.last_state['recv_wall_ns']) / 1e9)
            rec['interval_check'] = ic
        lag = None
        if t['label'] == 'clock_blocktime' and valid and clock_src is not None:
            lag = clock_src['recv_wall_ns'] / 1e9 - j['result']
            rec['chain_lag_s'] = round(lag, 3); rec['chain_lag_slot'] = clock_src['slot']; rec['chain_lag_state_seq'] = clock_src['seq']
        sd = hdrs.get('date')
        if sd and not hdrs.get('age'):
            try:
                off = date_ms_of(sd) - after[0] / 1e6
                host = urllib.parse.urlsplit(url).netloc; rec['server_offset_ms'] = round(off)
                prev = self.server_off.get(host)
                self.server_off[host] = off
            except Exception:
                prev = None
        else:
            prev = None
        jr = self.journal.append(rec)
        self.done[t['id']] = ('ok', why) if valid else ('invalid', why)  # settled before any stop or guard below
        if t['label'] == 'state_gma' and valid:
            st = {'seq': jr['seq'], 'slot': slot, 'recv_mono_ns': after[1], 'recv_wall_ns': after[0], 'date_ms': hp['date_ms']}
            if self.first_state is None: self.first_state = st
            self.last_state = st; self.n_state_valid += 1
            if hp['date_ms'] is not None and not hp['cached'] and hp['date_window_ok']:
                if self.date_first is None: self.date_first = st
                self.date_last = st
            self.last_state_slot, self.last_state_mono = slot, after[1]
        if stop: raise StopRun(stop[0], stop[1])
        if self.bytes_rx > c['caps']['bytes_rx']: raise StopRun('BYTE_CAP', {'bytes_rx': self.bytes_rx})
        self.check_clocks(before, after, None, 'request')
        if (after[1] - before[1]) / 1e9 > c['timeout_s'] + self.cfg['guards']['stall_s']:
            self.guard('STALL', {'dur_s': (after[1] - before[1]) / 1e9, 'during': 'request'})
        if t['stream'] == 'rpc' and hp['cached']: self.guard('CACHED_RPC_REPLY', {'label': t['label'], 'headers': rec['headers']})
        if t['stream'] == 'rpc' and hp['date_window_ok'] is False:
            self.guard('SERVER_DATE_WINDOW', {'label': t['label'], 'date_ms': hp['date_ms'], 'send_wall_ms': before[0] // 10**6, 'recv_wall_ms': after[0] // 10**6})
        if 'server_offset_ms' in rec and prev is not None and abs(rec['server_offset_ms'] - prev) > self.cfg['guards']['server_time_jump_s'] * 1000:
            self.guard('SERVER_TIME_JUMP', {'host': urllib.parse.urlsplit(url).netloc, 'prev_offset_ms': round(prev), 'offset_ms': rec['server_offset_ms']})
        if ic is not None and ic['fail_bases']: self.guard('SLOT_RATE_ANOMALY', ic)
        if lag is not None and not Rl['chain_lag_window_s'][0] <= lag <= Rl['chain_lag_window_s'][1]:
            self.guard('CHAIN_WALL_OFFSET', {'chain_lag_s': lag, 'slot': clock_src['slot']})
        return valid, why

    # ---------- accounting ----------
    @staticmethod
    def unit_of(t):
        """Accounting unit of a task: one state sample (GMA + epoch), one ticker, one $1k or $10k quote pair, one DEX poll or one clock read."""
        if t['series'] == 'state': return ('state', t['occ'])
        if t['series'] == 'clock': return ('clock', t['occ'])
        if t['series'] == 'dex': return ('dex', t['occ'], t['label'])
        if t['label'] == 'cb_ticker': return ('cb', t['occ'])
        _, L, d, sz = t['label'].split(':')
        return ('pair_%s_%sk' % (L, sz), t['occ'])

    def required_frac(self, name):
        req = self.cfg['required']
        if name in req: return req[name]
        return req['pair_1k'] if name.endswith('_1k') else req['pair_10k']

    def settle(self):
        """Recompute unit outcomes; return the metrics that can no longer reach their required fraction or gap limit."""
        units = {}
        for t in self.tasks: units.setdefault(self.unit_of(t), []).append(t)
        for m in self.metrics.values(): m.update(valid=0, invalid=0, missed=0, not_run=0, pending=0, outcomes=[])
        for key in sorted(units, key=lambda k: (k[0], k[1], k[2] if len(k) > 2 else '')):
            outs = [self.done.get(t['id']) for t in units[key]]
            m = self.metrics[key[0]]
            failed = [o for o in outs if o is not None and o[0] != 'ok']
            if failed:
                kind = 'not_run' if all(o[0] == 'not_run' for o in failed) else ('missed' if any(o[0] == 'missed' for o in failed) else 'invalid')
            elif any(o is None for o in outs): kind = 'pending'
            else: kind = 'valid'
            m[kind] += 1; m['outcomes'].append(kind)
        bad = []
        gaps = self.cfg.get('max_gap_units', {})
        for name, m in self.metrics.items():
            m['required'] = math.ceil(self.required_frac(name) * m['expected'] - 1e-9)
            m['max_achievable'] = m['valid'] + m['pending']
            run = longest = 0
            for k in m['outcomes']:
                run = run + 1 if k in ('missed', 'invalid', 'not_run') else 0
                longest = max(longest, run)
            m['longest_failed_run'] = longest
            lim = gaps.get(name, gaps.get('pair_1k' if name.endswith('_1k') else ('pair_10k' if name.endswith('_10k') else None)))
            if m['max_achievable'] < m['required'] or (lim is not None and longest > lim): bad.append(name)
        return bad

    def checkpoint(self, final=False):
        free, size = (None, None)
        try:
            st = self.statvfs(self.run_dir); free = st.f_bavail * st.f_frsize; size = self.tree_bytes(self.study)
        except OSError:
            pass
        audit = audit_decision(self.cfg['clock_rule'], (self.cal or {}).get('r_ref'), self.first_state, self.last_state, self.date_first, self.date_last, final)
        ck = {'kind': 'checkpoint', 'final': final, 'phase': self.phase, 'rel_ms': self.rel() // 10**6, 'wall_ms': self.clock.wall_ns() // 10**6, 'reads': self.reads,
              'bytes_rx': self.bytes_rx, 'metrics': self.metrics, 'guards': len(self.guards), 'free_bytes': free, 'study_bytes': size, 'audit': audit}
        rec = self.journal.append(ck)
        line = json.dumps({'seq': rec['seq'], 'journal_head_prev': rec['prev'], 'rel_ms': ck['rel_ms'], 'wall_ms': ck['wall_ms'], 'reads': self.reads,
                           'bytes_rx': self.bytes_rx, 'final': final, 'audit_status': audit['status'],
                           'metrics': {k: {x: v[x] for x in ('expected', 'valid', 'missed', 'invalid', 'not_run', 'pending')} for k, v in self.metrics.items()}},
                          sort_keys=True, separators=(',', ':')).encode() + b'\n'
        off = 0
        while off < len(line): off += os.write(self.ck_fd, line[off:])
        os.fsync(self.ck_fd); self.written_other += len(line)
        self.last_ck_mono = self.clock.mono_ns()
        if final: self.final_audit = audit
        elif audit['status'] == 'FAIL': self.guard('ELAPSED_TIME_DISAGREE', audit)

    # ---------- run ----------
    def run(self):
        self.validate_config()
        self.acquire()
        self.journal = Journal(self.run_dir, self.cfg['caps']['journal_file_bytes'], self.writer)
        self.ck_fd = os.open(os.path.join(self.run_dir, 'checkpoints.ndjson'), os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_APPEND, 0o600)
        fsync_dir(self.run_dir)
        self.build_tasks(); self.settle()
        w, m, b = self.clocks(); self.pf0_mono, self.pf0_wall = m, w; self.t0_mono, self.t0_wall = m, w  # t0 is provisional until preflight passes
        self.provenance = self.clock.provenance()
        self.phase = 'preflight'
        self.journal.append({'kind': 'preflight_start', 'version': VERSION, 'rule': RULE, 'run_id': self.run_id, 'config_sha256': self.cfg_sha, 'config': self.cfg,
                             'pf0_wall_ms': w // 10**6, 'pf0_mono_ns': m, 'pf0_boot_ms': b // 10**6 if b is not None else None, 'flock': self.flock_state,
                             'pid': os.getpid(), 'clock_provenance': self.provenance, 'expected': {k: v['expected'] for k, v in self.metrics.items()},
                             'tasks': len(self.tasks)})
        try:
            self.check_disk_and_size()
            self.preflight()
            self.window_fit_check('after durable calibration')  # the calibration record's fsync may have been slow
            w, m, b = self.clocks(); self.t0_mono, self.t0_wall = m, w; self.t0_set = True
            self.phase = 'collection'
            self.journal.append({'kind': 'start', 'version': VERSION, 'run_id': self.run_id, 't0_wall_ms': w // 10**6, 't0_mono_ns': m,
                                 't0_boot_ms': b // 10**6 if b is not None else None, 'r_ref': self.cal['r_ref'], 'reads_before_t0': self.reads,
                                 'bytes_before_t0': self.bytes_rx, 'preflight_elapsed_s': round((m - self.pf0_mono) / 1e9, 3),
                                 'preflight_elapsed_wall_s': round((w - self.pf0_wall) / 1e9, 3)})
            free, size = self.check_disk_and_size(); self.study_bytes0 = size
            self.loop()
            self.stop_reason = 'COMPLETED'
        except StopRun as e:
            self.stop_reason, self.stop_detail = e.reason, e.detail
        except Exception as e:  # unexpected program error: still closed cleanly and labelled
            self.stop_reason, self.stop_detail = 'EXCEPTION', repr(e)[:300]
        self.finish()
        return self.stop_reason

    def miss(self, t, reason, now):
        self.done[t['id']] = ('missed', reason)
        self.journal.append({'kind': 'miss', 'task': t['id'], 'series': t['series'], 'occ': t['occ'], 'idx': t['idx'], 'label': t['label'], 'reason': reason,
                             'due_rel_ms': t['due_ns'] // 10**6, 'deadline_rel_ms': t['deadline_ns'] // 10**6, 'now_rel_ms': now // 10**6})

    def loop(self):
        c = self.cfg; g = c['guards']
        while True:
            complete = all(t['id'] in self.done for t in self.tasks)
            self.check_time_budget(complete)
            if self.last_ck_mono is None or (self.clock.mono_ns() - self.last_ck_mono) / 1e9 >= c['checkpoint_every_s']:
                self.check_disk_and_size(); self.checkpoint()
            stamp = self.check_time_budget(complete)
            now = stamp[1] - self.t0_mono
            if complete:  # guarded idle tail: hold to the window end, but never past the total time cap
                remaining_s = c['wall_cap_s'] - max(now / 1e9, (stamp[0] - self.t0_wall) / 1e9)
                total_left_s = c['budget']['total_max_s'] - max((stamp[1] - self.pf0_mono) / 1e9, (stamp[0] - self.pf0_wall) / 1e9)
                if total_left_s < -1e-6 or (remaining_s > 1e-6 and total_left_s <= 1e-6):  # already over the cap (e.g. a slow tail checkpoint), or the cap comes first
                    raise StopRun('TOTAL_TIME_CAP', {'during': 'completed-task tail', 'window_left_s': round(remaining_s, 3), 'total_left_s': round(total_left_s, 3)})
                if remaining_s <= 1e-6: return  # window end reached inside the total cap (1 us tolerance avoids sub-resolution sleeps)
                self.sleep(min(remaining_s, total_left_s, g['tick_s']))
                continue
            pend = [t for t in self.tasks if t['id'] not in self.done]
            changed = False
            for t in pend:
                if now > t['deadline_ns']: self.miss(t, 'LATE', now); changed = True
                elif t['dep'] is not None and t['dep'] in self.done and self.done[t['dep']][0] != 'ok': self.miss(t, 'DEP_FAILED', now); changed = True
            if changed:
                bad = self.settle()
                if bad: raise StopRun('COVERAGE_UNRECOVERABLE', bad)
                continue
            ready = []
            for t in pend:
                if t['dep'] is not None and t['dep'] not in self.done: continue
                start = t['due_ns']
                if self.last_global is not None: start = max(start, self.last_global - self.t0_mono + c['spacing_ms']['global'] * 10**6)
                if t['stream'] in self.last_send: start = max(start, self.last_send[t['stream']] - self.t0_mono + c['spacing_ms'][t['stream']] * 10**6)
                ready.append((start, self.PRIORITY[t['series']], t['due_ns'], t['id'], t))
            ready.sort(key=lambda x: x[:4])
            start, _, _, _, t = ready[0]
            if start > now:
                self.sleep(min((start - now) / 1e9, g['tick_s'])); continue
            self.execute(t)  # execute settles the task outcome itself (ok, invalid or missed)
            bad = self.settle()
            if bad: raise StopRun('COVERAGE_UNRECOVERABLE', bad)

    def total_over_budget(self):
        w, m, _ = self.clocks()
        return round(max(0.0, max((m - self.pf0_mono) / 1e9, (w - self.pf0_wall) / 1e9) - self.cfg['budget']['total_max_s']), 3)

    def finish(self):
        unrun = [t for t in self.tasks if t['id'] not in self.done]
        for t in unrun: self.done[t['id']] = ('not_run', 'STOPPED')
        self.settle()
        try:
            if unrun: self.journal.append({'kind': 'unrun', 'labels': ['%s#%d:%s' % (t['series'], t['occ'], t['label']) for t in unrun]})
            self.journal.append({'kind': 'stop', 'reason': self.stop_reason, 'detail': self.stop_detail, 'phase': self.phase, 'rel_ms': self.rel() // 10**6,
                                 'total_rel_ms': (self.clock.mono_ns() - self.pf0_mono) // 10**6, 'wall_ms': self.clock.wall_ns() // 10**6,
                                 'total_over_budget_s': self.total_over_budget(),
                                 'reads': self.reads, 'preflight_reads': self.pf_reads, 'bytes_rx': self.bytes_rx, 'guards': self.guards})
            self.checkpoint(final=True)
        finally:
            self.journal.close()
            os.fsync(self.ck_fd); os.close(self.ck_fd)
        files = []
        for fn in self.journal.files + ['checkpoints.ndjson']:
            b = open(os.path.join(self.run_dir, fn), 'rb').read()
            files.append({'file': fn, 'bytes': len(b), 'sha256': hashlib.sha256(b).hexdigest()})
        stopped = {'version': VERSION, 'rule': RULE, 'run_id': self.run_id, 'config_sha256': self.cfg_sha, 'reason': self.stop_reason, 'detail': self.stop_detail,
                   'phase_at_stop': self.phase, 'collection_started': self.t0_set, 'pf0_wall_ms': self.pf0_wall // 10**6, 't0_wall_ms': self.t0_wall // 10**6,
                   'stop_wall_ms': self.clock.wall_ns() // 10**6, 'elapsed_mono_s': round(self.rel() / 1e9, 3),
                   'total_elapsed_mono_s': round((self.clock.mono_ns() - self.pf0_mono) / 1e9, 3), 'total_over_budget_s': self.total_over_budget(),
                   'reads': self.reads, 'preflight_reads': self.pf_reads, 'bytes_rx': self.bytes_rx, 'preflight_bytes': self.pf_bytes,
                   'calibration': self.cal, 'final_audit': self.final_audit, 'clock_provenance': self.provenance,
                   'metrics': self.metrics, 'guards': self.guards, 'journal_last_seq': self.journal.seq,
                   'journal_head_sha256': self.journal.prev, 'files': files, 'flock': self.flock_state}
        create_once(os.path.join(self.run_dir, 'STOPPED.json'), json.dumps(stopped, indent=1, sort_keys=True).encode() + b'\n')
        if self.lock_fd is not None: os.close(self.lock_fd)


def main(argv):
    def arg(name):
        return argv[argv.index(name) + 1] if name in argv else None
    cfg_path, study, run_id = arg('--config'), arg('--study-dir'), arg('--run-id')
    if not (cfg_path and study and run_id): print(__doc__); return 2
    cfg = json.load(open(cfg_path))
    try:
        reason = Recorder(cfg, study, run_id).run()
    except Refused as e:
        print('REFUSED:', e); return 3
    print('STOPPED:', reason)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
