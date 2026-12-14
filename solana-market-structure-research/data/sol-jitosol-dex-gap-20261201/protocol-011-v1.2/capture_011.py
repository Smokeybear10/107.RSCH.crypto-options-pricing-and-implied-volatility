#!/usr/bin/env python3
"""Attended capture for protocol 011 v1.2. Public, keyless endpoints only: no account, key, cookie, login or personal data is
sent (the User-Agent is a fixed string).

usage: python3 -B -I PROTO/capture_011.py --data-root DATA_ROOT      (Python 3.10 or later; run natively, attended, once)
Before any request it refuses (exit 2) when: the Python is older than 3.10; any file of the frozen list
protocol-011-v1.2.sha256 differs; this running file is not the listed capture_011.py; the plan is not the one p011.make_plan()
builds from the frozen inputs; the plan's start_by time has passed; the capture directory already exists; or the TLS preflight
(a TLS handshake with each host, through the proxy urllib would use, no HTTP request) fails. Then it sends the requests of
capture-plan-011.json in order: Jito Kobe JitoSOL/SOL ratio POSTs (15-day windows), one Solana RPC read of Jito's stake-pool
account, and GeckoTerminal hourly candle GETs (4 pages per frozen pool).
Each request: the plan's spacing per host, no redirect is followed, up to 3 retries after a 429, a 5xx, a network error, a body
shorter than its Content-Length, an HTTP 200 body that is not JSON, or an RPC answer that is an error or has no account (within a
total retry budget), after Retry-After (between 20 and 90 s) or 20 s. Every final response body is saved with a receipt.
Pre-check: before the first GeckoTerminal request, the frozen p011.precheck runs on the Kobe and stake-pool answers (the gate B
checks that use no DEX price). If it finds a problem, the capture stops there and no DEX request is ever sent.
SIGINT, SIGTERM and SIGHUP stop the capture; files are then still written. STOPPED.json and the capture record are written atomically, once, on every exit after the capture directory is created
(not after SIGKILL or power loss); the record's sha256 is printed for pinning in the chat (or: shasum -a 256 <capture
dir>/capture-record-011.json).
Exit 0: every request returned HTTP 200; 4: the pre-check failed (no DEX request was sent); 3: anything else after the
capture directory was created, including a stop by SIGINT, SIGTERM or SIGHUP. Raw bodies and receipts are fsynced as they
are written.
"""
import base64
import datetime
import hashlib
import importlib.util
import json
import os
import signal
import socket
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

VERSION = 'capture-011-1.2'
PROTOCOL = '011 v1.2'
STUDY = 'sol-jitosol-dex-gap-20261201'
PROTO_NAME = 'protocol-011-v1.2'
CAPTURE_NAME = 'capture-011-v1.2'
LIST_NAME = 'protocol-011-v1.2.sha256'
INPUTS_NAME = 'protocol-011-v1.2-inputs.json'
RECORD = 'capture-record-011.json'
UA = 'sol-research-capture-011/1.2 (public market data; no account)'
SIGNALS = tuple(getattr(signal, n) for n in ('SIGINT', 'SIGTERM', 'SIGHUP') if hasattr(signal, n))


def sha_bytes(b):
    return hashlib.sha256(b).hexdigest()


def sha_file(p):
    with open(p, 'rb') as f:
        return sha_bytes(f.read())


def ignored(name):
    return name == '.DS_Store' or name.startswith('._')


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _http(method, url, body, timeout, max_bytes):
    """One request. Returns (status or None, kept headers, body bytes, error text or None)."""
    hdr = {'User-Agent': UA, 'Accept': 'application/json'}
    if body is not None:
        hdr['Content-Type'] = 'application/json'
    req = urllib.request.Request(url, data=body, method=method, headers=hdr)
    opener = urllib.request.build_opener(_NoRedirect)
    try:
        with opener.open(req, timeout=timeout) as r:
            st, h, data = r.status, r.headers, r.read(max_bytes + 1)
    except urllib.error.HTTPError as e:
        st, h = e.code, e.headers
        try:
            data = e.read(max_bytes + 1)
        except Exception:
            data = b''
    except Exception as e:
        return None, {}, b'', '%s: %s' % (type(e).__name__, str(e)[:200])
    keep = {}
    for k, v in (h.items() if h is not None else []):
        if k.lower() in ('content-type', 'content-length', 'date', 'retry-after', 'location'):
            keep[k.lower()] = v
    if len(data) > max_bytes:
        return st, keep, data[:max_bytes], 'BODY_TOO_LARGE'
    want = keep.get('content-length', '')
    if st == 200 and want.isdigit() and int(want) != len(data) and 'transfer-encoding' not in h:
        return None, {}, b'', 'INCOMPLETE_BODY: %d of %s bytes' % (len(data), want)    # read(n) does not raise when the peer closes early
    return st, keep, data, None


def bad_answer(host, data):
    """An HTTP 200 answer that cannot be used and may be transient: a body that is not JSON (an HTML page, an empty body), or
    from the RPC an error answer or one without an account. The error text, or None."""
    try:
        d = json.loads(data)
    except ValueError:
        return 'NOT_JSON'
    if host == 'rpc' and not (isinstance(d, dict) and 'error' not in d and isinstance(d.get('result'), dict)
                              and d['result'].get('value') is not None):
        return 'RPC_ERROR'
    return None


def _proxy_for(host):
    """The HTTPS proxy urllib would use for host, honouring no_proxy; a proxy without a scheme is read as http://."""
    if urllib.request.proxy_bypass(host):
        return None
    px = urllib.request.getproxies().get('https')
    if not px:
        return None
    if '://' not in px:
        px = 'http://' + px
    return urllib.parse.urlsplit(px)


def _preflight(host, timeout=15):
    """TLS handshake only (no HTTP request), directly or through the proxy urllib would use. None when it succeeds."""
    try:
        u = _proxy_for(host)
        if u is not None:
            s = socket.create_connection((u.hostname, u.port or 443), timeout=timeout)
            auth = ''
            if u.username and u.password:
                tok = base64.b64encode(('%s:%s' % (urllib.parse.unquote(u.username), urllib.parse.unquote(u.password))).encode()).decode()
                auth = 'Proxy-Authorization: Basic %s\r\n' % tok
            s.sendall(('CONNECT %s:443 HTTP/1.1\r\nHost: %s:443\r\n%s\r\n' % (host, host, auth)).encode())
            resp = b''
            while b'\r\n\r\n' not in resp:
                c = s.recv(4096)
                if not c:
                    break
                resp += c
            if b' 200' not in resp.split(b'\r\n')[0]:
                s.close()
                return 'proxy refused: %s' % resp.split(b'\r\n')[0][:80].decode(errors='replace')
        else:
            s = socket.create_connection((host, 443), timeout=timeout)
        t = ssl.create_default_context().wrap_socket(s, server_hostname=host)
        t.close()
        return None
    except Exception as e:
        return '%s: %s' % (type(e).__name__, str(e)[:160])


HTTP = _http                 # tests replace these
PREFLIGHT = _preflight
SLEEP = time.sleep
CLOCK = time.monotonic
WALL = lambda: datetime.datetime.now(datetime.timezone.utc)


def wall():
    return WALL().isoformat()


def read_list(pdir):
    p = os.path.join(pdir, LIST_NAME)
    if not os.path.isfile(p):
        return None
    out = {}
    for ln in open(p, 'rb').read().decode('utf-8', errors='replace').split('\n'):
        if ln.strip():
            parts = ln.split(None, 1)
            if len(parts) != 2:
                out['<unreadable line %d>' % len(out)] = ''
                continue
            out[parts[1].strip().lstrip('*')] = parts[0]
    return out


def check_list(pdir, listed):
    if listed is None:
        return ['%s missing' % LIST_NAME]
    bad = []
    for name, h in listed.items():
        q = os.path.join(pdir, name)
        if not os.path.isfile(q) or sha_file(q) != h:
            bad.append(name)
    return bad


def retry_wait(hd, lim):
    ra = (hd or {}).get('retry-after')
    try:
        v = float(ra)
    except (TypeError, ValueError):
        return lim['retry_wait_s']
    return min(max(v, lim['retry_wait_s']), lim['retry_after_max_s'])


class _Deferred:
    """Block SIGINT, SIGTERM and SIGHUP while files are written; the previous mask is restored on exit."""

    def __enter__(self):
        self.old = signal.pthread_sigmask(signal.SIG_BLOCK, SIGNALS) if hasattr(signal, 'pthread_sigmask') else None
        return self

    def __exit__(self, *exc):
        if self.old is not None:
            signal.pthread_sigmask(signal.SIG_SETMASK, self.old)
        return False


def fsync_dir(d):
    try:
        fd = os.open(d, os.O_RDONLY)
    except OSError:
        return
    try:
        os.fsync(fd)
    except OSError:
        pass
    finally:
        os.close(fd)


def write_atomic(path, text):
    """Write a new file: a temporary file in the same folder, fsync, rename, then fsync the folder. Refuses to replace an
    existing file."""
    if os.path.exists(path):
        raise FileExistsError(path)
    tmp = path + '.partial'
    with open(tmp, 'x', encoding='utf-8') as f:
        f.write(text)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)
    fsync_dir(os.path.dirname(os.path.abspath(path)))


def say(obj, **kw):
    try:
        print(json.dumps(obj, **kw), flush=True)
    except (OSError, ValueError):
        pass


def _block():
    return signal.pthread_sigmask(signal.SIG_BLOCK, SIGNALS) if hasattr(signal, 'pthread_sigmask') else None


def _restore(mask):
    if mask is not None:
        signal.pthread_sigmask(signal.SIG_SETMASK, mask)


def run(cap, plan, body_of, precheck=None):
    lim, spacing = plan['limits'], plan['spacing_s']
    mask = _block()
    os.makedirs(os.path.join(cap, 'raw'))
    rpath = os.path.join(cap, 'receipts.ndjson')
    rp = open(rpath, 'x')
    t0, total, retries, consec, reason, n_ok = CLOCK(), 0, 0, 0, 'COMPLETED', 0
    last, got, when, pre, pre_problems = {}, {}, {}, 'NOT_RUN', []
    try:
        _restore(mask)
        for i, rq in enumerate(plan['requests']):
            if CLOCK() - t0 > lim['seconds']:
                reason = 'TIME_CAP'
                break
            if precheck is not None and pre == 'NOT_RUN' and rq['host'] == 'gt':
                pre_problems = precheck(got, when)
                pre = 'FAILED' if pre_problems else 'PASSED'
                say({'precheck': pre, 'problems': pre_problems[:10]}, sort_keys=True)
                if pre_problems:
                    reason = 'PRECHECK_FAILED'
                    break
            b = body_of(rq)
            attempts = []
            while True:
                h = rq['host']
                if h in last:
                    w = spacing[h] - (CLOCK() - last[h])
                    if w > 0:
                        SLEEP(w)
                last[h] = CLOCK()
                started = wall()
                st, hd, data, err = HTTP(rq['method'], rq['url'], b, lim['timeout_s'], lim['body_bytes'])
                if st == 200 and err is None:
                    err = bad_answer(h, data)
                attempts.append({'status': st, 'error': err, 'started_utc': started})
                retryable = (st is None or st == 429 or 500 <= st <= 599 or err in ('RPC_ERROR', 'NOT_JSON')) and err != 'BODY_TOO_LARGE'
                if retryable and len(attempts) <= lim['retries_per_request'] and retries < lim['retries_total']:
                    retries += 1
                    SLEEP(retry_wait(hd, lim))
                    continue
                break
            fn = '%03d.body' % i
            with open(os.path.join(cap, 'raw', fn), 'xb') as f:
                f.write(data)
                f.flush()
                os.fsync(f.fileno())
            ok = st == 200 and err is None
            n_ok += ok
            rec = {'index': i, 'id': rq['id'], 'method': rq['method'], 'url': rq['url'],
                   'request_body_sha256': sha_bytes(b) if b is not None else None, 'status': st, 'error': err,
                   'headers': hd, 'file': fn, 'bytes': len(data), 'sha256': sha_bytes(data), 'attempts': attempts,
                   'finished_utc': wall()}
            rp.write(json.dumps(rec, sort_keys=True) + '\n')
            rp.flush()
            os.fsync(rp.fileno())
            if ok:
                got[rq['id']], when[rq['id']] = data, rec['finished_utc']
            say({'request': rq['id'], 'status': st, 'attempts': len(attempts), 'bytes': len(data)}, sort_keys=True)
            total += len(data)
            consec = 0 if ok else consec + 1
            if total > lim['total_bytes']:
                reason = 'BYTE_CAP'
                break
            if consec >= lim['consecutive_failures_stop']:
                reason = 'CONSECUTIVE_FAILURES'
                break
    except BaseException:
        reason = 'INTERRUPTED'
        raise
    finally:
        with _Deferred():
            rp.close()
            fsync_dir(os.path.join(cap, 'raw'))
            n = sum(1 for ln in open(rpath, encoding='utf-8') if ln.strip())
            write_atomic(os.path.join(cap, 'STOPPED.json'),
                         json.dumps({'reason': reason, 'reads': n, 'ok': n_ok, 'bytes': total, 'retries': retries,
                                     'precheck': pre, 'precheck_problems': pre_problems[:20],
                                     'elapsed_s': round(CLOCK() - t0, 6), 'tool': VERSION}, sort_keys=True) + '\n')
    return {'reason': reason, 'reads': n, 'ok': n_ok, 'bytes': total, 'retries': retries, 'precheck': pre}


def _raise_interrupt(signum, frame):
    if hasattr(signal, 'pthread_sigmask'):
        signal.pthread_sigmask(signal.SIG_BLOCK, SIGNALS)
    raise KeyboardInterrupt('signal %d' % signum)


def main(argv):
    a = argv[1:]
    if len(a) != 2 or a[0] != '--data-root':
        sys.stderr.write(__doc__)
        return 2
    if sys.version_info < (3, 10):
        print(json.dumps({'refused': 'Python 3.10 or later is required', 'python': sys.version.split()[0]}))
        return 2
    root = a[1]
    pdir = os.path.join(root, STUDY, PROTO_NAME)
    listed = read_list(pdir)
    bad = check_list(pdir, listed)
    if bad:
        print(json.dumps({'refused': 'the frozen list does not match', 'files': bad[:10]}))
        return 2
    if listed.get('capture_011.py') != sha_file(os.path.abspath(__file__)):
        print(json.dumps({'refused': 'this capture_011.py is not the frozen one; run the copy in %s/%s' % (STUDY, PROTO_NAME)}))
        return 2
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location('p011_frozen_for_capture', os.path.join(pdir, 'p011.py'))
    pm = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(pm)
    plan = json.load(open(os.path.join(pdir, 'capture-plan-011.json'), encoding='utf-8'))
    inputs = json.load(open(os.path.join(pdir, INPUTS_NAME), encoding='utf-8'))
    if pm.canonical(plan) != pm.canonical(pm.make_plan(inputs['pools'])):
        print(json.dumps({'refused': 'the capture plan is not the one make_plan() builds from the frozen inputs'}))
        return 2
    if WALL().timestamp() >= pm.parse_iso(plan['start_by']):
        print(json.dumps({'refused': 'too late: the capture had to start before %s' % plan['start_by']}))
        return 2
    cap = os.path.join(root, STUDY, CAPTURE_NAME)
    if os.path.exists(cap):
        print(json.dumps({'refused': '%s already exists; a capture is never repeated or overwritten' % CAPTURE_NAME}))
        return 2
    pf = {h: PREFLIGHT(h) for h in plan['preflight_hosts']}
    if any(v is not None for v in pf.values()):
        print(json.dumps({'refused': 'TLS preflight failed (no HTTP request was sent; nothing was created)', 'hosts': pf}))
        return 2
    mask0 = signal.pthread_sigmask(signal.SIG_BLOCK, []) if hasattr(signal, 'pthread_sigmask') else None
    old = {s: signal.getsignal(s) for s in SIGNALS}
    for s in old:
        signal.signal(s, _raise_interrupt)
    mask = _block()
    os.makedirs(cap)
    st = {'reason': 'INTERRUPTED_BEFORE_START', 'reads': 0, 'ok': 0, 'bytes': 0, 'retries': 0, 'precheck': 'NOT_RUN'}

    def pre(got, when):
        return pm.precheck(got, plan, {k: pm.parse_iso(v) for k, v in when.items()})
    try:
        _restore(mask)
        st = run(cap, plan, pm.body_bytes, pre)
        if st['reason'] == 'PRECHECK_FAILED':
            return 4
        return 0 if st['reason'] == 'COMPLETED' and st['ok'] == len(plan['requests']) else 3
    finally:
        with _Deferred():
            sp = os.path.join(cap, 'STOPPED.json')
            if os.path.isfile(sp):
                try:
                    s2 = json.load(open(sp, encoding='utf-8'))
                    st = {k: s2.get(k) for k in ('reason', 'reads', 'ok', 'bytes', 'retries', 'precheck')}
                except ValueError:
                    pass
            _write_record(cap, root, pdir, st, pf)
        for s, h in old.items():
            signal.signal(s, h)
        if mask0 is not None:
            signal.pthread_sigmask(signal.SIG_SETMASK, mask0)


def _write_record(cap, root, pdir, st, pf):
    files = {}
    for r_, ds, fs in os.walk(cap):
        for fn in fs:
            rel = os.path.relpath(os.path.join(r_, fn), cap)
            if rel != RECORD and not ignored(fn):
                files[rel] = sha_file(os.path.join(r_, fn))
    rec = dict(st, protocol=PROTOCOL, tool=VERSION, utc=wall(),
               what='capture record written once by capture_011.py after the last request',
               tools_sha256={'capture_011.py': sha_file(os.path.abspath(__file__)), 'p011.py': sha_file(os.path.join(pdir, 'p011.py'))},
               sha256_list=sha_file(os.path.join(pdir, LIST_NAME)), files_sha256=files, preflight=pf)
    rp = os.path.join(cap, RECORD)
    write_atomic(rp, json.dumps(rec, indent=1, sort_keys=True) + '\n')
    say({'capture_record': os.path.relpath(rp, root), 'capture_record_sha256': sha_file(rp), 'reason': st.get('reason'),
         'reads': st.get('reads'), 'ok': st.get('ok'), 'precheck': st.get('precheck'), 'files': len(files),
         'pin': 'send this capture_record_sha256 in the chat so that it is pinned outside the operator folder; only the first '
                'printed pin is valid'}, indent=1)


if __name__ == '__main__':
    try:
        sys.exit(main(sys.argv))
    except KeyboardInterrupt:          # SIGINT, SIGTERM or SIGHUP: the files and the record were written before this point
        sys.exit(3)
