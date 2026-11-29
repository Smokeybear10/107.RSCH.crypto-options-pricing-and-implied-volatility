#!/usr/bin/env python3
"""Attended capture for protocol 009 v1.6. Public, keyless endpoints only: no account, key, cookie, login or personal data is
sent (the User-Agent is a fixed string).

usage: python3 -B -I PROTO/capture_009.py --data-root DATA_ROOT      (Python 3.10 or later; run natively, attended, once)
Before any request it refuses (exit 2) when: the Python is older than 3.10; any file of the frozen list protocol-009-v1.6.sha256
differs; this running file is not the listed capture_009.py; the capture directory already exists; or the TLS preflight (a TLS
handshake with each host, through the proxy urllib would use, port 443 when the proxy names none, no HTTP request) fails. Then:
  Phase 1  the 105 requests of capture-plan-009.json: the FRED DGS3MO CSV and the Coinbase Derivatives instrument list first,
           then 97 Jito JitoSOL/SOL ratio POSTs (15-day windows from 2022-11-16) and the Binance SOLUSDT 1h kline zips and CHECKSUM files for
           the 3 months with missing Coinbase candles;
  plan2    the frozen rule p009.plan2() picks the nano SOL perp-style instrument and lists one funding-rate GET per calendar
           date through 2026-11-04 (the venue clears Friday-evening-to-Sunday trading as Monday);
  Phase 2  those GETs.
Each request: spacing and caps from the plan, no redirect is followed, at most one retry after a 429, a 5xx or a network error,
within a total retry budget, after Retry-After (between 5 and 60 s) or 5 s. Every final response body is saved with a receipt.
SIGINT, SIGTERM and SIGHUP stop the capture (the process then ends through the interrupt, not with 0, 1 or 3); from the first
one, further signals are deferred until the files are written, and signals are also deferred while a phase is being set up.
STOPPED.json and the capture record are written atomically (a temporary file, fsync, rename). The record is written once on
every exit after the capture directory is created (not after SIGKILL or power loss) and its sha256 is printed for pinning in
the chat; if nothing was printed (a closed Terminal), compute it with: shasum -a 256 <capture dir>/capture-record-009.json.
Exit 0: every Phase-1 request returned HTTP 200, Phase 2 completed with a receipt per request, and every Phase-2 answer has a
status below 500 other than 401, 403, 407, 408 and 429, with no network error (a non-array answer is a date without events;
the analysis applies every US rule); 1: a Jito window or kline file is missing (the
primary series cannot be built); 3: the primary series are complete but the FRED CSV, the instrument list, the Phase-2 plan or
Phase 2 is missing, partial or stopped early.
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

VERSION = 'capture-009-1.6'
PROTOCOL = '009 v1.6'
STUDY = 'sol-staked-carry-20261126'
PROTO_NAME = 'protocol-009-v1.6'
CAPTURE_NAME = 'capture-009-v1.6'
LIST_NAME = 'protocol-009-v1.6.sha256'
RECORD = 'capture-record-009.json'
UA = 'sol-research-capture-009/1.6 (public market data; no account)'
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
    hdr = {'User-Agent': UA, 'Accept': '*/*'}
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
    return st, keep, data, None


def _proxy_for(host):
    """The HTTPS proxy urllib would use for host (environment, or the macOS system settings when the environment has none),
    honouring no_proxy / the bypass list; a proxy without a scheme is read as http://. None for a direct connection."""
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
            s = socket.create_connection((u.hostname, u.port or 443), timeout=timeout)     # urllib's HTTPS default for a portless proxy
            auth = ''
            if u.username and u.password:             # as urllib: credentials only with both a user and a password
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


def wall():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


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
    """Block SIGINT, SIGTERM and SIGHUP while files are written; the previous mask is restored on exit (a pending signal is then
    delivered)."""

    def __enter__(self):
        self.old = signal.pthread_sigmask(signal.SIG_BLOCK, SIGNALS) if hasattr(signal, 'pthread_sigmask') else None
        return self

    def __exit__(self, *exc):
        if self.old is not None:
            signal.pthread_sigmask(signal.SIG_SETMASK, self.old)
        return False


def write_atomic(path, text):
    """Write a new file: a temporary file in the same folder, fsync, then rename. Refuses to replace an existing file."""
    if os.path.exists(path):
        raise FileExistsError(path)
    tmp = path + '.partial'
    with open(tmp, 'x', encoding='utf-8') as f:
        f.write(text)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def say(obj, **kw):
    """Print one JSON line; a closed terminal (after SIGHUP) must not stop the capture."""
    try:
        print(json.dumps(obj, **kw), flush=True)
    except (OSError, ValueError):
        pass


def _block():
    return signal.pthread_sigmask(signal.SIG_BLOCK, SIGNALS) if hasattr(signal, 'pthread_sigmask') else None


def _restore(mask):
    if mask is not None:
        signal.pthread_sigmask(signal.SIG_SETMASK, mask)


def run_phase(run_dir, reqs, lim, body_of):
    mask = _block()                     # a signal during the set-up is delivered inside the try, so STOPPED is always written
    os.makedirs(os.path.join(run_dir, 'raw'))
    rpath = os.path.join(run_dir, 'receipts.ndjson')
    rp = open(rpath, 'x')
    t0, last, total, retries, consec, reason = CLOCK(), None, 0, 0, 0, 'COMPLETED'
    try:
        _restore(mask)
        for i, rq in enumerate(reqs):
            if CLOCK() - t0 > lim['seconds']:
                reason = 'TIME_CAP'
                break
            b = body_of(rq)
            attempts = []
            while True:
                if last is not None:
                    w = lim['spacing_s'] - (CLOCK() - last)
                    if w > 0:
                        SLEEP(w)
                last = CLOCK()
                started = wall()
                st, hd, data, err = HTTP(rq['method'], rq['url'], b, lim['timeout_s'], lim['body_bytes'])
                attempts.append({'status': st, 'error': err, 'started_utc': started})
                retryable = (st is None or st == 429 or 500 <= st <= 599) and err != 'BODY_TOO_LARGE'
                if retryable and len(attempts) == 1 and retries < lim['retries_total']:
                    retries += 1
                    SLEEP(retry_wait(hd, lim))
                    continue
                break
            fn = '%03d.body' % i
            with open(os.path.join(run_dir, 'raw', fn), 'xb') as f:
                f.write(data)
            ok = st == 200 and err is None
            rec = {'index': i, 'id': rq['id'], 'method': rq['method'], 'url': rq['url'],
                   'request_body_sha256': sha_bytes(b) if b is not None else None, 'status': st, 'error': err,
                   'headers': hd, 'file': fn, 'bytes': len(data), 'sha256': sha_bytes(data), 'attempts': attempts,
                   'finished_utc': wall()}
            rp.write(json.dumps(rec, sort_keys=True) + '\n')
            rp.flush()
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
            n = sum(1 for ln in open(rpath, encoding='utf-8') if ln.strip())
            write_atomic(os.path.join(run_dir, 'STOPPED.json'),
                         json.dumps({'reason': reason, 'reads': n, 'bytes': total, 'retries': retries,
                                     'elapsed_s': round(CLOCK() - t0, 6), 'tool': VERSION}, sort_keys=True) + '\n')
    return {'reason': reason, 'reads': n, 'bytes': total, 'retries': retries}


def _raise_interrupt(signum, frame):
    """Stop the capture. Further signals stay blocked from here until the capture record has been written."""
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
    if listed.get('capture_009.py') != sha_file(os.path.abspath(__file__)):
        print(json.dumps({'refused': 'this capture_009.py is not the frozen one; run the copy in %s/%s' % (STUDY, PROTO_NAME)}))
        return 2
    plan = json.load(open(os.path.join(pdir, 'capture-plan-009.json')))
    cap = os.path.join(root, STUDY, CAPTURE_NAME)
    if os.path.exists(cap):
        print(json.dumps({'refused': '%s already exists; a capture is never repeated or overwritten' % CAPTURE_NAME}))
        return 2
    pf = {h: PREFLIGHT(h) for h in plan['preflight_hosts']}
    if any(v is not None for v in pf.values()):
        print(json.dumps({'refused': 'TLS preflight failed (no HTTP request was sent; nothing was created)', 'hosts': pf}))
        return 2
    mask0 = signal.pthread_sigmask(signal.SIG_BLOCK, []) if hasattr(signal, 'pthread_sigmask') else None
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location('p009_frozen_for_capture', os.path.join(pdir, 'p009.py'))
    pm = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(pm)
    old = {s: signal.getsignal(s) for s in SIGNALS}
    for s in old:
        signal.signal(s, _raise_interrupt)
    mask = _block()                     # a signal during the set-up is delivered inside the try, so the record is always written
    os.makedirs(cap)
    st = {'stopped_at': 'phase1', 'phase1_status': None, 'plan2_status': None, 'phase2_status': None}
    p1 = os.path.join(cap, 'phase1-run-001')
    try:
        _restore(mask)
        s1 = run_phase(p1, plan['phase1']['requests'], plan['phase1']['limits'], pm.body_bytes)
        say(dict(s1, phase='phase1'), sort_keys=True)
        recs = [json.loads(ln) for ln in open(os.path.join(p1, 'receipts.ndjson'), encoding='utf-8') if ln.strip()]
        okids = set(r['id'] for r in recs if r['status'] == 200 and not r['error'])
        prim = set(q['id'] for q in plan['phase1']['requests'] if q['id'].startswith(('kobe-', 'binance-klines-')))
        st['phase1_status'] = 'PRIMARY_COMPLETE' if prim <= okids else 'PRIMARY_INCOMPLETE'
        if st['phase1_status'] != 'PRIMARY_COMPLETE':
            return 1
        all1 = s1['reason'] == 'COMPLETED' and set(q['id'] for q in plan['phase1']['requests']) <= okids
        pl = pm.plan2(p1, plan)
        os.makedirs(os.path.join(cap, 'plan2-001'))
        with _Deferred():
            write_atomic(os.path.join(cap, 'plan2-001', 'phase2-request-plan-009.json'), json.dumps(pl, indent=1, sort_keys=True) + '\n')
        st['stopped_at'], st['plan2_status'] = 'plan2', pl['status']
        say({'phase': 'plan2', 'status': pl['status'], 'requests': len(pl['requests']),
             'selected': (pl.get('selected') or {}).get('symbol')}, sort_keys=True)
        if pl['status'] != 'PHASE2_PLAN_READY':
            return 3
        p2 = os.path.join(cap, 'phase2-run-001')
        s2 = run_phase(p2, pl['requests'], plan['phase2']['limits'], pm.body_bytes)
        st['stopped_at'], st['phase2_status'] = 'phase2', s2['reason']
        say(dict(s2, phase='phase2'), sort_keys=True)
        recs2 = [json.loads(ln) for ln in open(os.path.join(p2, 'receipts.ndjson'), encoding='utf-8') if ln.strip()]
        all2 = s2['reason'] == 'COMPLETED' and len(recs2) == len(pl['requests']) and \
            all(not r['error'] and isinstance(r['status'], int) and r['status'] < pm.US_SERVER_ERROR_MIN and
                r['status'] not in pm.US_EXIT0_FAILED_4XX for r in recs2)
        return 0 if all1 and all2 else 3
    finally:
        with _Deferred():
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
               what='capture record written once by capture_009.py after the last step that ran',
               tools_sha256={'capture_009.py': sha_file(os.path.abspath(__file__)), 'p009.py': sha_file(os.path.join(pdir, 'p009.py'))},
               sha256_list=sha_file(os.path.join(pdir, LIST_NAME)), files_sha256=files, preflight=pf)
    rp = os.path.join(cap, RECORD)
    write_atomic(rp, json.dumps(rec, indent=1, sort_keys=True) + '\n')
    say({'capture_record': os.path.relpath(rp, root), 'capture_record_sha256': sha_file(rp),
         'stopped_at': st['stopped_at'], 'phase1_status': st['phase1_status'], 'plan2_status': st['plan2_status'],
         'phase2_status': st['phase2_status'], 'files': len(files),
         'pin': 'send this capture_record_sha256 in the chat so that it is pinned outside the operator folder; only the first '
                'printed pin is valid'}, indent=1)


if __name__ == '__main__':
    sys.exit(main(sys.argv))
