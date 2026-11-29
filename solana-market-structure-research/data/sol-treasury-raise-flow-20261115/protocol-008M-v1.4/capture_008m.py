#!/usr/bin/env python3
"""Bounded EDGAR metadata capture for protocol 008-M v1.4. It executes the frozen request plan exactly, one request at a time.

  phase1  the 20 frozen EFTS page requests (canonical sha256 93175148...), with the stop rule of edgar-metadata-plan-008M-v1.4.json
  phase2  exactly the requests of a p008m.py plan2 output whose status is PHASE2_PLAN_READY, within its residual limits

Rules (the plan's combined_budget.capture_rule, shared with p008m.py plan2):
  - 1.2 s between request starts; no retries; no redirects (any 3xx is a failure);
  - per-body and total byte caps enforced while reading; a body shorter than its Content-Length is a failure;
  - a request may start only if (seconds since the phase's first send) + 20 s <= the phase's seconds cap;
  - every request has a hard deadline, min(its start + 20 s, first send + seconds cap), enforced by a watchdog that ends DNS,
    connect, TLS, proxy CONNECT, status line, headers, chunk framing and body reads alike; after connecting, a request is
    sent only if its deadline has not passed by the clock;
  - completion is guaranteed only when every response finishes within 1.2 s; slower responses fail closed;
  - a response whose headers, body or error text contain the declared User-Agent or its e-mail address (case-insensitive) is
    not saved (privacy stop), and the body of any failed response is never saved;
  - a malformed Content-Length, or a worker that ends without a result, is a failure, never a crash;
  - any failure stops all retrieval.
Before the run directory is created, one TCP connection and TLS handshake to each host the stage needs (phase1: efts.sec.gov
and data.sec.gov, so that a blocked Phase-2 host stops the run before any GET; phase2: data.sec.gov), through the configured
HTTPS proxy, if any, checks reachability. No HTTP request is sent, so a local network or certificate problem consumes nothing.

The declared SEC User-Agent comes only from the SEC_UA environment variable. It must be one line of printable ASCII: a requester
name and exactly one bare e-mail address (no brackets, quotes or trailing punctuation). It is never written to disk or printed:
error text has it, its address and each of its words removed (case-insensitive) before it is shortened, and a response that
echoes it is discarded. Receipts record
user_agent_declared: true. Bodies, receipts and STOPPED.json follow the plan's receipt_contract, which p008m.py validates.

usage:
  SEC_UA='Name contact@example.org' python -B -I capture_008m.py phase1 --plan PLAN.json --run-dir NEW_DIR
  SEC_UA='Name contact@example.org' python -B -I capture_008m.py phase2 --plan2 PHASE2_PLAN.json --phase1-run-dir P1_DIR --run-dir NEW_DIR
"""
import base64
import datetime
import hashlib
import http.client
import json
import os
import re
import socket
import ssl
import sys
import threading
import time
import urllib.parse
import urllib.request

VERSION = 'capture-008m-1.3'
UTC = datetime.timezone.utc
SPACING_S = 1.2                      # plan capture_rule.spacing_s (validator minimum 1.1 s between starts)
REQUEST_DEADLINE_S = 20.0            # plan capture_rule.request_deadline_s
PHASE1_REQUESTS_CANONICAL_SHA256 = '93175148d9231b8bdd1e19e9a98d2d67df6ca59b50529f38036509235df036ed'
EFTS_PREFIX = 'https://efts.sec.gov/LATEST/search-index?'
SUBM_RE = re.compile(r'^https://data\.sec\.gov/submissions/CIK\d{10}\.json$')
PHASE1_LIMITS = {'reads': 20, 'total_bytes': 5000000, 'body_bytes': 600000, 'seconds': 120.0}
PHASE1_STOP_TOTAL, PAGE_SIZE = 1900, 100
UA_LINE_RE = re.compile(r'[\x21-\x7e](?:[\x20-\x7e]*[\x21-\x7e])?')     # one line of printable ASCII, no edge spaces
EMAIL_RE = re.compile(r'[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}', re.ASCII)   # a bare address
READ_CHUNK = 65536


def canonical(o):
    return json.dumps(o, sort_keys=True, separators=(',', ':'), allow_nan=False, ensure_ascii=True)


def now_iso():
    return datetime.datetime.now(UTC).isoformat()


def ua_address(ua):
    """The one e-mail address token of the User-Agent, or None."""
    toks = [t for t in ua.split() if '@' in t] if isinstance(ua, str) else []
    return toks[0] if len(toks) == 1 and EMAIL_RE.fullmatch(toks[0]) else None


def ua_ok(ua):
    """One line of printable ASCII: at least one name word and exactly one bare e-mail address (F2)."""
    return (isinstance(ua, str) and UA_LINE_RE.fullmatch(ua) is not None and ua_address(ua) is not None
            and any('@' not in t for t in ua.split()))


def scrub(text, ua):
    """Remove the User-Agent, its address and each of its words from error text, case-insensitively, before it is shortened,
    written or printed."""
    if not text or not ua:
        return text
    text = re.sub(re.escape(ua), '<declared-user-agent>', text, flags=re.IGNORECASE)
    for tok in sorted(set(ua.split()), key=len, reverse=True):
        text = re.sub(r'(?<![A-Za-z0-9])' + re.escape(tok) + r'(?![A-Za-z0-9])', '<ua>', text, flags=re.IGNORECASE)
    return text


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


_CTX = _ssl_context()


def _connection(u, timeout):
    """http.client connection for URL parts u: HTTPS (through the configured proxy with CONNECT, if any) or plain HTTP (local
    tests only; never used by main, which accepts https plan URLs only)."""
    if u.scheme == 'http':
        return http.client.HTTPConnection(u.hostname, u.port or 80, timeout=timeout)
    proxy = urllib.request.getproxies().get('https')
    if proxy:
        p = urllib.parse.urlsplit(proxy)
        hdr = {}
        if p.username:
            hdr['Proxy-Authorization'] = 'Basic ' + base64.b64encode(
                ('%s:%s' % (urllib.parse.unquote(p.username), urllib.parse.unquote(p.password or ''))).encode()).decode()
        c = http.client.HTTPSConnection(p.hostname, p.port, timeout=timeout, context=_CTX)
        c.set_tunnel(u.hostname, u.port or 443, headers=hdr or None)
        return c
    return http.client.HTTPSConnection(u.hostname, u.port or 443, timeout=timeout, context=_CTX)


def echoes(ua, headers, body, err=None):
    """True when the headers, the body or the error text carry the declared User-Agent or its e-mail address (case-insensitive)."""
    needles = [n for n in (ua.lower(), (ua_address(ua) or '').lower()) if n]
    hay = ([body.decode('latin-1').lower()] + ['%s: %s' % (str(k).lower(), str(v).lower()) for k, v in headers.items()]
           + ([str(err).lower()] if err else []))
    return any(n in h for n in needles for h in hay)


def fetch(url, ua, cap, deadline):
    """One GET that always returns by the monotonic deadline: a watchdog shuts the socket down and abandons the worker if the
    request is still running then (DNS, connect, TLS, headers, chunk framing or body). After connecting, a request is sent
    only if its deadline has not passed by the clock. A worker that raises or ends without a result is a failure, never a
    crash. Returns (status, response_url, body, error, eof, headers). The error text is raw and may carry the User-Agent:
    capture() checks it for an echo, then scrubs and shortens it before anything is written or printed."""
    box, hold = {}, {}

    def work():
        try:
            box['r'] = _fetch_once(url, ua, cap, deadline, hold)
        except Exception as e:                       # outside _fetch_once's own handler: report, never crash
            box['r'] = (None, url, b'', '%s: %s' % (type(e).__name__, str(e)), False, {})
    th = threading.Thread(target=work, daemon=True)
    th.start()
    th.join(max(0.0, deadline - time.monotonic()))
    if th.is_alive():
        hold['killed'] = True
        sock = getattr(hold.get('conn'), 'sock', None)
        try:
            if sock is not None:
                sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        th.join(0.5)
        return None, url, b'', 'TimeoutError: request deadline reached (watchdog)', False, {}
    return box.get('r') or (None, url, b'', 'request worker ended without a result', False, {})


def _fetch_once(url, ua, cap, deadline, hold):
    """The request itself: per-read socket timeouts bounded by the time left; the watchdog in fetch() is the hard limit."""
    u = urllib.parse.urlsplit(url)
    path = (u.path or '/') + ('?' + u.query if u.query else '')
    conn, resp, status, headers, chunks, n = None, None, None, {}, [], 0
    try:
        left = deadline - time.monotonic()
        if left <= 0:
            raise TimeoutError('request deadline reached before connecting')
        conn = _connection(u, left)
        hold['conn'] = conn
        conn.connect()                               # DNS, TCP, proxy CONNECT and TLS: nothing is sent yet
        if hold.get('killed') or time.monotonic() >= deadline:     # never send late, whether or not the watchdog woke yet
            raise TimeoutError('request deadline reached while connecting; nothing sent')
        conn.request('GET', path, headers={'User-Agent': ua, 'Accept': 'application/json'})
        sock = conn.sock
        left = deadline - time.monotonic()
        if left <= 0:
            raise TimeoutError('request deadline reached before the response')
        sock.settimeout(left)
        resp = conn.getresponse()
        status = resp.status
        headers = {k.lower(): v for k, v in resp.getheaders()}
        while n <= cap and not resp.isclosed():      # http.client closes the response once the declared length is read
            left = deadline - time.monotonic()
            if left <= 0:
                raise TimeoutError('request deadline exceeded while reading the body')
            sock.settimeout(left)
            b = resp.read1(min(READ_CHUNK, cap + 1 - n))
            if not b:
                break
            chunks.append(b)
            n += len(b)
    except Exception as e:           # transport error, deadline, incomplete chunked body: nothing usable
        body = b''.join(chunks)
        return status, url, body[:cap], '%s: %s' % (type(e).__name__, str(e)), False, headers   # raw: capture() checks, then scrubs
    finally:
        for x in (resp, conn):
            if x is not None:
                try:
                    x.close()
                except Exception:
                    pass
    body = b''.join(chunks)
    if n > cap:
        return status, url, body[:cap], 'body over cap', False, headers
    cl = headers.get('content-length')
    if cl is not None and re.fullmatch(r'[0-9]+', cl.strip()) is None:
        return status, url, body, 'malformed Content-Length', False, headers
    if cl is not None and int(cl.strip()) != n:
        return status, url, body, 'truncated body: %d of %s bytes' % (n, cl.strip()), False, headers
    if status != 200:
        return status, url, body, 'HTTP %d' % status, True, headers
    return status, url, body, None, True, headers


def preflight(host):
    """CONNECT (if a proxy is configured) and TLS handshake only: no HTTP request is sent. Raises on failure."""
    proxy = urllib.request.getproxies().get('https')
    if proxy:
        c = _connection(urllib.parse.urlsplit('https://%s/' % host), 15)
        c.connect()
        c.close()
    else:
        with socket.create_connection((host, 443), timeout=15) as s:
            with _CTX.wrap_socket(s, server_hostname=host):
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
            if (time.monotonic() - first_send) + REQUEST_DEADLINE_S > limits['seconds']:
                reason = 'TIME_CAP_BEFORE_NEXT_REQUEST'
                break
        cap = min(limits['body_bytes'], limits['total_bytes'] - total)
        if cap <= 0:
            reason = 'BYTE_CAP'
            break
        send_utc, send_mono = now_iso(), time.monotonic()
        phase_end = (send_mono if first_send is None else first_send) + limits['seconds']
        status, rurl, body, err, eof, headers = fetch(rq['url'], ua, cap, min(send_mono + REQUEST_DEADLINE_S, phase_end))
        raw_err = err
        err = None if raw_err is None else scrub(raw_err, ua)[:300]      # scrubbed before it is shortened
        if echoes(ua, headers, body, raw_err):            # privacy stop: neither body nor headers are written
            body, headers, eof = b'', {}, False
            err = 'privacy: the response echoed the declared User-Agent; neither body nor headers saved'
        recv_mono, recv_utc = time.monotonic(), now_iso()
        if first_send is None:
            first_send = send_mono
        try:
            data = json.loads(body.decode('utf-8')) if (body and eof) else None
            ok_json = data is not None
        except (ValueError, UnicodeDecodeError):
            data, ok_json = None, False
        received = len(body)
        failed = status != 200 or rurl != rq['url'] or err is not None or not eof or not ok_json
        if failed:
            body = b''                                   # the body of a failed response is never saved (F2)
        write_sync(os.path.join(run_dir, 'raw', '%02d.body' % n), body)
        rec = {'index': n, 'id': rq['id'], 'url': rq['url'], 'method': 'GET', 'status': status, 'response_url': rurl, 'eof': eof,
               'error': err, 'json_parse_success': ok_json, 'body_file': 'raw/%02d.body' % n, 'bytes': len(body),
               'saved_bytes': os.path.getsize(os.path.join(run_dir, 'raw', '%02d.body' % n)),
               'raw_response_sha256': hashlib.sha256(body).hexdigest(), 'send_utc': send_utc, 'recv_utc': recv_utc,
               'send_mono': send_mono, 'recv_mono': recv_mono,
               'gap_start_s': None if last_send_mono is None else send_mono - last_send_mono,
               'headers': headers, 'received_bytes': received, 'user_agent_declared': True}
        write_sync(rp, (json.dumps(rec, sort_keys=True) + '\n').encode(), mode='ab')
        total += len(body)
        last_send_mono, last_recv_mono, n_done = send_mono, recv_mono, n + 1
        if failed:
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
    ua = os.environ.get('SEC_UA', '')
    if not ua_ok(ua):
        sys.stderr.write('SEC_UA must be one line of printable ASCII: a requester name and exactly one bare e-mail address (never written to disk)\n')
        return 2
    run_dir = opts['--run-dir']
    if os.path.exists(run_dir):
        sys.stderr.write('run directory exists: %s (never reused)\n' % run_dir)
        return 2
    if argv[1] == 'phase1':
        plan = json.load(open(opts['--plan']))
        reqs = plan['phase1']['requests']
        rule = plan.get('combined_budget', {}).get('capture_rule', {})
        if not (len(reqs) == 20 and hashlib.sha256(canonical(reqs).encode()).hexdigest() == PHASE1_REQUESTS_CANONICAL_SHA256
                and all(r['url'].startswith(EFTS_PREFIX) for r in reqs)
                and rule.get('spacing_s') == SPACING_S and rule.get('request_deadline_s') == REQUEST_DEADLINE_S):
            sys.stderr.write('Phase-1 requests or capture rule differ from the frozen plan\n')
            return 2
        hosts, limits, stop, nb = ('efts.sec.gov', 'data.sec.gov'), PHASE1_LIMITS, phase1_stop({}), None   # Phase 2's host too
    else:
        p2 = json.load(open(opts['--plan2']))
        if p2.get('status') != 'PHASE2_PLAN_READY' or not p2.get('requests'):
            sys.stderr.write('plan2 status is %r: no Phase 2\n' % p2.get('status'))
            return 2
        reqs, limits = p2['requests'], p2['limits']
        if not all(SUBM_RE.match(r['url']) for r in reqs) or len(reqs) > limits['reads']:
            sys.stderr.write('Phase-2 requests outside the allowlist or over the residual read cap\n')
            return 2
        if SPACING_S * (len(reqs) - 1) + REQUEST_DEADLINE_S > limits['seconds']:
            sys.stderr.write('Phase 2 is not feasible under the shared capture rule: nothing sent\n')
            return 2
        p1 = [json.loads(x) for x in open(os.path.join(opts['--phase1-run-dir'], 'receipts.ndjson')) if x.strip()]
        nb = datetime.datetime.fromisoformat(p1[-1]['send_utc']) + datetime.timedelta(seconds=SPACING_S)
        hosts, stop = ('data.sec.gov',), None
    for host in hosts:
        try:
            preflight(host)
        except Exception as e:
            sys.stderr.write('preflight (TLS only, no request sent) failed for %s: %s: %s\nnothing written\n'
                             % (host, type(e).__name__, scrub(str(e), ua)[:300]))
            return 3
    st = capture(reqs, run_dir, limits, ua, stop, nb)
    print(json.dumps(st, sort_keys=True))
    return 0 if st['reason'] == 'COMPLETED' else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv))
