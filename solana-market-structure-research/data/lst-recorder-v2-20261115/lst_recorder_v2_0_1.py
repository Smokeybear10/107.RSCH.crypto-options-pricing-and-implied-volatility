#!/usr/bin/env python3
"""LST recorder v2.0.1: a file-backed, fail-closed public-data recorder (Python 3.10+, standard library only).

Public, no-key HTTP reads only. No wallet, key, signature, order, account or paid service. No retries, no automatic
restart, no backfill, no background continuation: the process exits when the run stops.

Durability: every request receipt (and every miss, guard and checkpoint) is appended to a hash-chained NDJSON journal
and fsync'd before the next request. Files are created exclusively and only ever appended, never renamed, truncated or
deleted, so a crash, suspension or lost link leaves at most one torn final line, which the verifier detects.

Guards: expected scheduled samples are counted against observed valid ones; a task that cannot start before its
deadline is recorded as MISSED (never backfilled); stalls, monotonic/wall/boot-clock divergence, server-time jumps and
Solana slot-rate anomalies are detected; global and per-stream request spacing and request, byte, disk, study-size and
wall caps are enforced; the run stops as soon as a stop rule fires or required coverage can no longer be reached.

usage: python3 -B -I lst_recorder_v2_0_1.py --config <config.json> --study-dir <study dir> --run-id <new id>
"""
import email.utils, errno, hashlib, json, math, os, sys, time, urllib.error, urllib.parse, urllib.request

VERSION = '2.0.1'
GENESIS = 'GENESIS'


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

    # ---------- setup ----------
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
        if label.startswith('state_') or label == 'clock_blocktime': return 'rpc'
        if label.startswith('jup:'): return 'jup'
        if label == 'cb_ticker': return 'cb'
        if label.startswith('gt:'): return 'gt'
        raise ValueError('unknown label ' + label)

    # ---------- time ----------
    def rel(self): return self.clock.mono_ns() - self.t0_mono

    def guard(self, kind, detail):
        g = {'kind': 'guard', 'guard': kind, 'detail': detail, 'rel_ms': self.rel() // 10**6, 'wall_ms': self.clock.wall_ns() // 10**6}
        self.guards.append({'guard': kind, 'detail': detail}); self.journal.append(g)
        if self.cfg['guards']['action'] == 'stop': raise StopRun('GUARD_' + kind, detail)

    def clocks(self): return self.clock.wall_ns(), self.clock.mono_ns(), self.clock.boot_ns()

    def check_clocks(self, before, after, expected_s, what):
        g = self.cfg['guards']
        (w0, m0, b0), (w1, m1, b1) = before, after
        dw, dm = (w1 - w0) / 1e9, (m1 - m0) / 1e9
        if dm < 0: self.guard('MONO_BACKWARD', {'dm_s': dm, 'during': what})
        if dw < -g['wall_mono_divergence_s']: self.guard('WALL_BACKWARD', {'dw_s': dw, 'during': what})
        if b0 is not None and b1 is not None and (b1 - b0) / 1e9 - dm > g['boot_mono_divergence_s']:
            self.guard('SUSPEND_DETECTED', {'db_s': round((b1 - b0) / 1e9, 3), 'dm_s': round(dm, 3), 'during': what})
        if expected_s is not None and dm - expected_s > g['stall_s']: self.guard('STALL', {'dm_s': round(dm, 3), 'expected_s': round(expected_s, 3), 'during': what})
        if abs(dw - dm) > g['wall_mono_divergence_s']: self.guard('WALL_MONO_DIVERGENCE', {'dw_s': round(dw, 3), 'dm_s': round(dm, 3), 'during': what})

    def sleep(self, s):
        before = self.clocks(); self.clock.sleep(s); self.check_clocks(before, self.clocks(), s, 'sleep')

    # ---------- caps ----------
    def check_time_budget(self, complete=False):
        stamp = self.clocks()
        elapsed_mono_s = (stamp[1] - self.t0_mono) / 1e9
        elapsed_wall_s = (stamp[0] - self.t0_wall) / 1e9
        if max(elapsed_mono_s, elapsed_wall_s) >= self.cfg['wall_cap_s'] and not complete:
            raise StopRun('WALL_CAP', {'elapsed_mono_s': elapsed_mono_s, 'elapsed_wall_s': elapsed_wall_s})
        return stamp

    def check_disk_and_size(self):
        st = self.statvfs(self.run_dir); free = st.f_bavail * st.f_frsize
        if free < self.cfg['caps']['min_free_bytes']: raise StopRun('DISK_GUARD', {'free_bytes': free})
        size = self.tree_bytes(self.study)
        if size > self.cfg['caps']['study_max_bytes']: raise StopRun('STUDY_SIZE_CAP', {'study_bytes': size})
        return free, size

    # ---------- requests ----------
    def build_request(self, t):
        c = self.cfg; ep = c['endpoints']; lab = t['label']
        rpc = lambda method, params: ('POST', ep['rpc'], json.dumps({'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params}, separators=(',', ':')).encode())
        if lab == 'state_gma':
            keys = [u['pool'] for u in c['universe']] + [u['mint'] for u in c['universe']] + [u['reserve'] for u in c['universe']]
            return rpc('getMultipleAccounts', [keys, {'encoding': 'base64', 'commitment': 'confirmed'}])
        if lab == 'state_epoch': return rpc('getEpochInfo', [{'commitment': 'confirmed'}])
        if lab == 'clock_blocktime':
            if self.last_state_slot is None: return None
            return rpc('getBlockTime', [self.last_state_slot])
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
                ok = isinstance(r, dict) and isinstance(r.get('absoluteSlot'), int) and isinstance(r.get('epoch'), int)
                return ok, 'OK' if ok else 'SHAPE', r.get('absoluteSlot') if isinstance(r, dict) else None
            if lab == 'clock_blocktime': return isinstance(r, int), 'OK' if isinstance(r, int) else 'SHAPE', None
        if lab == 'cb_ticker':
            ok = isinstance(j, dict) and isinstance(j.get('price'), str) and isinstance(j.get('time'), str)
            return ok, 'OK' if ok else 'SHAPE', None
        if t['stream'] == 'jup':
            ok = isinstance(j, dict) and str(j.get('outAmount', '')).isdigit() and int(j['outAmount']) > 0 and 'error' not in j
            slot = j.get('contextSlot') if isinstance(j, dict) and isinstance(j.get('contextSlot'), int) else None
            return ok, 'OK' if ok else 'SHAPE', slot
        if t['stream'] == 'gt':
            ok = isinstance(j, dict) and isinstance(j.get('data'), list)
            return ok, 'OK' if ok else 'SHAPE', None
        return False, 'UNKNOWN', None

    def execute(self, t):
        c = self.cfg
        if self.reads >= c['caps']['reads']: raise StopRun('REQUEST_CAP', {'reads': self.reads})
        spec = self.build_request(t)
        if spec is None:
            self.miss(t, 'NO_SLOT_FOR_PARAM', self.rel())
            return False, 'NO_SLOT_FOR_PARAM'
        method, url, body = spec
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
        status, hdrs, data, err = self.fetcher.fetch(method, url, body, c['timeout_s'], limit)
        after = self.clocks()
        over = len(data) > limit
        data = data[:limit + 1] if over else data
        self.bytes_rx += len(data)
        text = data.decode('utf-8', errors='replace')
        rec = {'kind': 'req', 'task': t['id'], 'series': t['series'], 'occ': t['occ'], 'idx': t['idx'], 'label': t['label'], 'stream': t['stream'],
               'method': method, 'url': url, 'req_body': body.decode() if body else None,
               'due_rel_ms': t['due_ns'] // 10**6, 'send_rel_ms': send_rel // 10**6, 'lateness_ms': (send_rel - t['due_ns']) // 10**6,
               'send_wall_ms': before[0] // 10**6, 'recv_wall_ms': after[0] // 10**6, 'dur_ms': (after[1] - before[1]) // 10**6,
               'send_boot_ms': before[2] // 10**6 if before[2] is not None else None, 'recv_boot_ms': after[2] // 10**6 if after[2] is not None else None,
               'gap_global_ms': gap_g, 'gap_stream_ms': gap_s, 'status': status, 'err': err,
               'headers': {k: hdrs[k] for k in ('date', 'age', 'cache-control', 'content-type', 'retry-after', 'cf-cache-status') if k in hdrs},
               'bytes': len(data), 'body_sha256': hashlib.sha256(data).hexdigest(), 'truncated': over, 'body': text}
        valid, why, slot = False, None, None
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
        sd = hdrs.get('date')
        if sd and not hdrs.get('age'):
            try:
                off = email.utils.parsedate_to_datetime(sd).timestamp() * 1000 - after[0] / 1e6
                host = urllib.parse.urlsplit(url).netloc; rec['server_offset_ms'] = round(off)
                prev = self.server_off.get(host)
                self.server_off[host] = off
            except Exception:
                prev = None
        else:
            prev = None
        self.journal.append(rec)
        self.done[t['id']] = ('ok', why) if valid else ('invalid', why)  # settled before any stop or guard below
        if stop: raise StopRun(stop[0], stop[1])
        if self.bytes_rx > c['caps']['bytes_rx']: raise StopRun('BYTE_CAP', {'bytes_rx': self.bytes_rx})
        self.check_clocks(before, after, None, 'request')
        if (after[1] - before[1]) / 1e9 > c['timeout_s'] + self.cfg['guards']['stall_s']:
            self.guard('STALL', {'dur_s': (after[1] - before[1]) / 1e9, 'during': 'request'})
        if 'server_offset_ms' in rec and prev is not None and abs(rec['server_offset_ms'] - prev) > self.cfg['guards']['server_time_jump_s'] * 1000:
            self.guard('SERVER_TIME_JUMP', {'host': urllib.parse.urlsplit(url).netloc, 'prev_offset_ms': round(prev), 'offset_ms': rec['server_offset_ms']})
        if t['label'] == 'state_gma' and valid:
            if self.last_state_slot is not None and self.last_state_mono is not None:
                dt = (after[1] - self.last_state_mono) / 1e9
                if dt >= self.cfg['guards']['slot_rate_min_interval_s']:
                    rate = (slot - self.last_state_slot) / dt
                    if not (self.cfg['guards']['slot_rate_min'] <= rate <= self.cfg['guards']['slot_rate_max']):
                        self.guard('SLOT_RATE_ANOMALY', {'slots_per_s': round(rate, 3), 'dt_s': round(dt, 3), 'dslot': slot - self.last_state_slot})
            self.last_state_slot, self.last_state_mono = slot, after[1]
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
        ck = {'kind': 'checkpoint', 'final': final, 'rel_ms': self.rel() // 10**6, 'wall_ms': self.clock.wall_ns() // 10**6, 'reads': self.reads,
              'bytes_rx': self.bytes_rx, 'metrics': self.metrics, 'guards': len(self.guards), 'free_bytes': free, 'study_bytes': size}
        rec = self.journal.append(ck)
        line = json.dumps({'seq': rec['seq'], 'journal_head_prev': rec['prev'], 'rel_ms': ck['rel_ms'], 'wall_ms': ck['wall_ms'], 'reads': self.reads,
                           'bytes_rx': self.bytes_rx, 'final': final, 'metrics': {k: {x: v[x] for x in ('expected', 'valid', 'missed', 'invalid', 'not_run', 'pending')}
                                                                                  for k, v in self.metrics.items()}}, sort_keys=True, separators=(',', ':')).encode() + b'\n'
        off = 0
        while off < len(line): off += os.write(self.ck_fd, line[off:])
        os.fsync(self.ck_fd); self.written_other += len(line)
        self.last_ck_mono = self.clock.mono_ns()

    # ---------- run ----------
    def run(self):
        self.acquire()
        self.journal = Journal(self.run_dir, self.cfg['caps']['journal_file_bytes'], self.writer)
        self.ck_fd = os.open(os.path.join(self.run_dir, 'checkpoints.ndjson'), os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_APPEND, 0o600)
        fsync_dir(self.run_dir)
        self.build_tasks(); self.settle()
        w, m, b = self.clocks(); self.t0_mono, self.t0_wall = m, w
        self.journal.append({'kind': 'start', 'version': VERSION, 'run_id': self.run_id, 'config_sha256': self.cfg_sha, 'config': self.cfg,
                             't0_wall_ms': w // 10**6, 't0_boot_ms': b // 10**6 if b is not None else None, 'flock': self.flock_state, 'pid': os.getpid(),
                             'expected': {k: v['expected'] for k, v in self.metrics.items()}, 'tasks': len(self.tasks)})
        try:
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
            if complete:
                remaining_s = c['wall_cap_s'] - max(now / 1e9, (stamp[0] - self.t0_wall) / 1e9)
                if remaining_s <= 0: return
                self.sleep(min(remaining_s, g['tick_s']))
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

    def finish(self):
        unrun = [t for t in self.tasks if t['id'] not in self.done]
        for t in unrun: self.done[t['id']] = ('not_run', 'STOPPED')
        self.settle()
        try:
            if unrun: self.journal.append({'kind': 'unrun', 'labels': ['%s#%d:%s' % (t['series'], t['occ'], t['label']) for t in unrun]})
            self.journal.append({'kind': 'stop', 'reason': self.stop_reason, 'detail': self.stop_detail, 'rel_ms': self.rel() // 10**6,
                                 'wall_ms': self.clock.wall_ns() // 10**6, 'reads': self.reads, 'bytes_rx': self.bytes_rx, 'guards': self.guards})
            self.checkpoint(final=True)
        finally:
            self.journal.close()
            os.fsync(self.ck_fd); os.close(self.ck_fd)
        files = []
        for fn in self.journal.files + ['checkpoints.ndjson']:
            b = open(os.path.join(self.run_dir, fn), 'rb').read()
            files.append({'file': fn, 'bytes': len(b), 'sha256': hashlib.sha256(b).hexdigest()})
        stopped = {'version': VERSION, 'run_id': self.run_id, 'config_sha256': self.cfg_sha, 'reason': self.stop_reason, 'detail': self.stop_detail,
                   't0_wall_ms': self.t0_wall // 10**6, 'stop_wall_ms': self.clock.wall_ns() // 10**6, 'elapsed_mono_s': round(self.rel() / 1e9, 3),
                   'reads': self.reads, 'bytes_rx': self.bytes_rx, 'metrics': self.metrics, 'guards': self.guards, 'journal_last_seq': self.journal.seq,
                   'journal_head_sha256': self.journal.prev, 'files': files, 'flock': self.flock_state}
        create_once(os.path.join(self.run_dir, 'STOPPED.json'), json.dumps(stopped, indent=1, sort_keys=True).encode() + b'\n')
        if self.lock_fd is not None: os.close(self.lock_fd)


def main(argv):
    def arg(name):
        return argv[argv.index(name) + 1] if name in argv else None
    cfg_path, study, run_id = arg('--config'), arg('--study-dir'), arg('--run-id')
    if not (cfg_path and study and run_id): print(__doc__); return 2
    cfg = json.load(open(cfg_path))
    if cfg.get('version') != VERSION: print('config version mismatch'); return 2
    try:
        reason = Recorder(cfg, study, run_id).run()
    except Refused as e:
        print('REFUSED:', e); return 3
    print('STOPPED:', reason)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
