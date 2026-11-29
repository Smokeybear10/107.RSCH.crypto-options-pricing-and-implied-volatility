#!/usr/bin/env python3
"""Bounded EDGAR metadata capture for protocol 008-M v1.1: executes the frozen request plan exactly, one request at a time.

  phase1  the 20 frozen EFTS page requests (canonical sha256 93175148...), stop rule of edgar-metadata-plan-008M-v1.1.json
  phase2  exactly the requests of a p008m.py plan2 output whose status is PHASE2_PLAN_READY, within its residual limits

Rules: >= 1.1 s between request starts (1.2 s used), no retries, no redirects (any 3xx is a failure), per-body and total byte
caps enforced while reading, combined 120 s cap, any failure stops all retrieval. Before creating the run directory it checks
TLS reachability of the host without sending any HTTP request, so a local network or certificate problem consumes nothing.

The declared SEC User-Agent comes only from the SEC_UA environment variable and is never written to disk; receipts record
user_agent_declared: true. Bodies, receipts and STOPPED.json follow the plan's receipt_contract, which p008m.py validates.

usage:
  SEC_UA='Name contact@example.org' python -B -I capture_008m.py phase1 --plan PLAN.json --run-dir NEW_DIR
  SEC_UA='Name contact@example.org' python -B -I capture_008m.py phase2 --plan2 PHASE2_PLAN.json --phase1-run-dir P1_DIR --run-dir NEW_DIR
"""
import datetime
import hashlib
import json
import os
import re
import socket
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

VERSION = 'capture-008m-1.0'
UTC = datetime.timezone.utc
SPACING_S = 1.2                      # plan minimum 1.1 s between starts
PHASE1_REQUESTS_CANONICAL_SHA256 = '93175148d9231b8bdd1e19e9a98d2d67df6ca59b50529f38036509235df036ed'
EFTS_PREFIX = 'https://efts.sec.gov/LATEST/search-index?'
SUBM_RE = re.compile(r'^https://data\.sec\.gov/submissions/CIK\d{10}\.json$')
PHASE1_LIMITS = {'reads': 20, 'total_bytes': 5000000, 'body_bytes': 600000, 'seconds': 120.0}
PHASE1_STOP_TOTAL, PAGE_SIZE = 1900, 100
TIMEOUT_S = 30


def canonical(o):
    return json.dumps(o, sort_keys=True, separators=(',', ':'), allow_nan=False, ensure_ascii=True)


def now_iso():
    return datetime.datetime.now(UTC).isoformat()


def _ssl_context():
    """Verified TLS. Explicit SSL_CERT_FILE/SSL_CERT_DIR (proxied sandboxes) win; otherwise certifi when present (python.org
    macOS builds ship without system roots); otherwise the platform default."""
    if os.environ.get('SSL_CERT_FILE') or os.environ.get('SSL_CERT_DIR'):
        return ssl.create_default_context()
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        return ssl.create_default_context()


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None                  # urllib then raises HTTPError with the 3xx status: recorded as a failure


_CTX = _ssl_context()
_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler(), urllib.request.HTTPSHandler(context=_CTX), _NoRedirect())


def fetch(url, ua, cap):
    """One GET. Returns (status, response_url, body, error, eof, headers). Reads at most cap + 1 bytes."""
    req = urllib.request.Request(url, headers={'User-Agent': ua, 'Accept': 'application/json'}, method='GET')
    try:
        with _OPENER.open(req, timeout=TIMEOUT_S) as r:
            body = r.read(cap + 1)
            return r.status, r.geturl(), body[:cap], (None if len(body) <= cap else 'body over cap'), len(body) <= cap, \
                {k.lower(): v for k, v in r.getheaders()}
    except urllib.error.HTTPError as e:
        try:
            body = e.read(cap + 1)
        except Exception:
            body = b''
        return e.code, url, body[:cap], 'HTTP %d' % e.code, len(body) <= cap, {k.lower(): v for k, v in (e.headers or {}).items()}
    except Exception as e:           # transport error: nothing usable received
        return None, url, b'', '%s: %s' % (type(e).__name__, str(e)[:200]), False, {}


def preflight(host):
    """CONNECT (if a proxy is configured) and TLS handshake only: no HTTP request is sent. Raises on failure."""
    proxy = urllib.request.getproxies().get('https')
    ctx = _CTX
    if proxy:
        import http.client
        import base64
        p = urllib.parse.urlsplit(proxy)
        hdr = {}
        if p.username:
            hdr['Proxy-Authorization'] = 'Basic ' + base64.b64encode(
                ('%s:%s' % (urllib.parse.unquote(p.username), urllib.parse.unquote(p.password or ''))).encode()).decode()
        c = http.client.HTTPSConnection(p.hostname, p.port, timeout=15, context=ctx)
        c.set_tunnel(host, 443, headers=hdr or None)
        c.connect()
        c.close()
    else:
        with socket.create_connection((host, 443), timeout=15) as s:
            with ctx.wrap_socket(s, server_hostname=host):
                pass


def write_sync(path, data, mode='wb'):
    with open(path, mode) as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())


def capture(reqs, run_dir, limits, ua, stop_after=None, not_before_utc=None):
    os.makedirs(os.path.join(run_dir, 'raw'))              # must be new
    rp = os.path.join(run_dir, 'receipts.ndjson')
    write_sync(rp, b'')
    total, first_send, last_send_mono, last_recv_mono, reason, n_done = 0, None, None, None, 'COMPLETED', 0
    if not_before_utc is not None:
        wait = (not_before_utc - datetime.datetime.now(UTC)).total_seconds()
        if wait > 0:
            time.sleep(wait)
    for n, rq in enumerate(reqs):
        if n >= limits['reads']:
            reason = 'READ_CAP'
            break
        if last_send_mono is not None:
            wait = last_send_mono + SPACING_S - time.monotonic()
            if wait > 0:
                time.sleep(wait)
            if (time.monotonic() - first_send) + TIMEOUT_S > limits['seconds']:
                reason = 'TIME_CAP_BEFORE_NEXT_REQUEST'
                break
        cap = min(limits['body_bytes'], limits['total_bytes'] - total)
        if cap <= 0:
            reason = 'BYTE_CAP'
            break
        send_utc, send_mono = now_iso(), time.monotonic()
        status, rurl, body, err, eof, headers = fetch(rq['url'], ua, cap)
        recv_mono, recv_utc = time.monotonic(), now_iso()
        if first_send is None:
            first_send = send_mono
        try:
            data = json.loads(body.decode('utf-8')) if (body and eof) else None
            ok_json = data is not None
        except (ValueError, UnicodeDecodeError):
            data, ok_json = None, False
        write_sync(os.path.join(run_dir, 'raw', '%02d.body' % n), body)
        rec = {'index': n, 'id': rq['id'], 'url': rq['url'], 'method': 'GET', 'status': status, 'response_url': rurl, 'eof': eof,
               'error': err, 'json_parse_success': ok_json, 'body_file': 'raw/%02d.body' % n, 'bytes': len(body),
               'saved_bytes': os.path.getsize(os.path.join(run_dir, 'raw', '%02d.body' % n)),
               'raw_response_sha256': hashlib.sha256(body).hexdigest(), 'send_utc': send_utc, 'recv_utc': recv_utc,
               'send_mono': send_mono, 'recv_mono': recv_mono,
               'gap_start_s': None if last_send_mono is None else send_mono - last_send_mono,
               'headers': headers, 'user_agent_declared': True}
        write_sync(rp, (json.dumps(rec, sort_keys=True) + '\n').encode(), mode='ab')
        total += len(body)
        last_send_mono, last_recv_mono, n_done = send_mono, recv_mono, n + 1
        if status != 200 or rurl != rq['url'] or err is not None or not eof or not ok_json:
            reason = 'FAILED: %s' % (err or ('status %r' % status if status != 200 else 'redirected' if rurl != rq['url'] else 'json parse'))
            break
        if (recv_mono - first_send) > limits['seconds']:
            reason = 'TIME_CAP'
            break
        if stop_after is not None and stop_after(n, data):
            break
    elapsed = 0.0 if first_send is None else round(last_recv_mono - first_send, 6)
    st = {'reason': reason, 'reads': n_done, 'bytes': total, 'no_retry': True, 'elapsed_s': elapsed, 'tool': VERSION}
    write_sync(os.path.join(run_dir, 'STOPPED.json'), (json.dumps(st, sort_keys=True) + '\n').encode())
    return st


def phase1_stop(state):
    def stop(n, data):
        hits = data.get('hits', {}) if isinstance(data, dict) else {}
        tot = hits.get('total', {}).get('value') if isinstance(hits.get('total'), dict) else None
        if n == 0:
            state['total0'] = tot
            if not isinstance(tot, int) or tot > PHASE1_STOP_TOTAL:
                return True
        page = hits.get('hits') if isinstance(hits.get('hits'), list) else []
        return len(page) < PAGE_SIZE or PAGE_SIZE * (n + 1) >= state['total0']
    return stop


def main(argv):
    if len(argv) < 2 or argv[1] not in ('phase1', 'phase2'):
        sys.stderr.write(__doc__)
        return 2
    opts = dict(zip(argv[2::2], argv[3::2]))
    ua = os.environ.get('SEC_UA', '').strip()
    if not re.search(r'\S+\s+\S+@\S+\.\S+', ua):
        sys.stderr.write('SEC_UA must hold a declared name and contact e-mail (not written to disk)\n')
        return 2
    run_dir = opts['--run-dir']
    if os.path.exists(run_dir):
        sys.stderr.write('run directory exists: %s (never reused)\n' % run_dir)
        return 2
    if argv[1] == 'phase1':
        plan = json.load(open(opts['--plan']))
        reqs = plan['phase1']['requests']
        if not (len(reqs) == 20 and hashlib.sha256(canonical(reqs).encode()).hexdigest() == PHASE1_REQUESTS_CANONICAL_SHA256
                and all(r['url'].startswith(EFTS_PREFIX) for r in reqs)):
            sys.stderr.write('Phase-1 requests differ from the frozen 008 requests\n')
            return 2
        host, limits, stop, nb = 'efts.sec.gov', PHASE1_LIMITS, phase1_stop({}), None
    else:
        p2 = json.load(open(opts['--plan2']))
        if p2.get('status') != 'PHASE2_PLAN_READY' or not p2.get('requests'):
            sys.stderr.write('plan2 status is %r: no Phase 2\n' % p2.get('status'))
            return 2
        reqs, limits = p2['requests'], p2['limits']
        if not all(SUBM_RE.match(r['url']) for r in reqs) or len(reqs) > limits['reads']:
            sys.stderr.write('Phase-2 requests outside the allowlist or over the residual read cap\n')
            return 2
        p1 = [json.loads(x) for x in open(os.path.join(opts['--phase1-run-dir'], 'receipts.ndjson')) if x.strip()]
        nb = datetime.datetime.fromisoformat(p1[-1]['send_utc']) + datetime.timedelta(seconds=SPACING_S)
        host, stop = 'data.sec.gov', None
    try:
        preflight(host)
    except Exception as e:
        sys.stderr.write('preflight (TLS only, no request sent) failed for %s: %s: %s\nnothing written\n' % (host, type(e).__name__, str(e)[:300]))
        return 3
    st = capture(reqs, run_dir, limits, ua, stop, nb)
    print(json.dumps(st, sort_keys=True))
    return 0 if st['reason'] == 'COMPLETED' else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv))
