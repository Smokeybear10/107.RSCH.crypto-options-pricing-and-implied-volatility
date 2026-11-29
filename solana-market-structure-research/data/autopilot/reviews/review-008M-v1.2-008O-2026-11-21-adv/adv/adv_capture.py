#!/usr/bin/env python3
"""Capture-tool probes (capture_008m.py, v1.2 folder) against a raw socket server on 127.0.0.1 only. No SEC host is contacted;
run with the proxy variables unset. The User-Agent is a synthetic fixture value.
  K1 header drip:  status line at once, then one header byte every 0.4 s for ~8 s; fetch deadline = now + 2 s
  K2 chunk-size drip: a chunked body whose second chunk-size line (with a chunk extension) drips one byte every 0.4 s; deadline 2 s
  K3 body drip with Content-Length (the shipped test's case): control, deadline 2 s
  K4 server reflects the User-Agent in a response header of a 200 JSON response -> receipts.ndjson
  K5 server reflects the User-Agent in the body of a 403 response -> raw/00.body
  K6 virtual clock: a plan2-feasible Phase 2 (12 requests, residual 34.3 s) when each response takes 1.5 s
usage: python3 -B -I adv_capture.py CAPTURE_DIR PROTOCOL_DIR WORK_DIR OUT.json
"""
import importlib.util
import json
import os
import socket
import sys
import threading
import time

cdir, pdir, work, outp = sys.argv[1:5]
os.makedirs(work)
for k in ('HTTPS_PROXY', 'https_proxy', 'HTTP_PROXY', 'http_proxy'):
    assert k not in os.environ, 'run with proxy variables unset'
spec = importlib.util.spec_from_file_location('cap12', os.path.join(cdir, 'capture_008m.py'))
cap = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cap)
spec = importlib.util.spec_from_file_location('pm12', os.path.join(pdir, 'p008m.py'))
pm = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pm)
UA = 'Probe Person probe.person@example.invalid'
BODY = b'{"hits":{"total":{"value":0,"relation":"eq"},"hits":[]},"timed_out":false}'


def handle(conn):
    try:
        req = b''
        while b'\r\n\r\n' not in req:
            req += conn.recv(4096)
        path = req.split(b' ')[1].decode()
        ua = [ln.split(b':', 1)[1].strip() for ln in req.split(b'\r\n') if ln.lower().startswith(b'user-agent:')][0]
        if path == '/header_drip':
            conn.sendall(b'HTTP/1.1 200 OK\r\n')
            for ch in b'X-Pad: ' + b'a' * 13 + b'\r\n':
                conn.sendall(bytes([ch]))
                time.sleep(0.4)
            conn.sendall(b'Content-Length: %d\r\n\r\n' % len(BODY) + BODY)
        elif path == '/chunk_drip':
            conn.sendall(b'HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n' + b'%x\r\n' % 20 + BODY[:20] + b'\r\n')
            for ch in b'%x;ext=' % (len(BODY) - 20) + b'a' * 12 + b'\r\n':
                conn.sendall(bytes([ch]))
                time.sleep(0.4)
            conn.sendall(BODY[20:] + b'\r\n0\r\n\r\n')
        elif path == '/body_drip':
            conn.sendall(b'HTTP/1.1 200 OK\r\nContent-Length: %d\r\n\r\n' % len(BODY))
            for i in range(0, len(BODY), 10):
                conn.sendall(BODY[i:i + 10])
                time.sleep(0.6)
        elif path == '/echo_header':
            conn.sendall(b'HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nX-Seen-User-Agent: ' + ua
                         + b'\r\nContent-Length: %d\r\n\r\n' % len(BODY) + BODY)
        elif path == '/echo_403':
            page = b'<html>Undeclared tool. Your request carried User-Agent: ' + ua + b'</html>'
            conn.sendall(b'HTTP/1.1 403 Forbidden\r\nContent-Length: %d\r\n\r\n' % len(page) + page)
    except OSError:
        pass
    finally:
        try:
            conn.close()
        except OSError:
            pass


srv = socket.socket()
srv.bind(('127.0.0.1', 0))
srv.listen(16)
port = srv.getsockname()[1]


def serve():
    while True:
        try:
            c, _ = srv.accept()
        except OSError:
            return
        threading.Thread(target=handle, args=(c,), daemon=True).start()


threading.Thread(target=serve, daemon=True).start()
base = 'http://127.0.0.1:%d' % port
out = {}
for key, path in (('K1_header_drip', '/header_drip'), ('K2_chunk_size_drip', '/chunk_drip'), ('K3_body_drip_control', '/body_drip')):
    t0 = time.monotonic()
    r = cap.fetch(base + path, UA, 100000, t0 + 2.0)
    el = time.monotonic() - t0
    out[key] = {'deadline_s': 2.0, 'elapsed_s': round(el, 2), 'status': r[0], 'error': r[3], 'eof': r[4], 'body_len': len(r[2]),
                'deadline_exceeded_by_s': round(el - 2.0, 2)}
for key, path in (('K4_ua_echo_in_200_header', '/echo_header'), ('K5_ua_echo_in_403_body', '/echo_403')):
    rd = os.path.join(work, key)
    st = cap.capture([{'id': 'x0', 'url': base + path}], rd, {'reads': 2, 'total_bytes': 10 ** 6, 'body_bytes': 600000, 'seconds': 30.0}, UA)
    hits = []
    for d, _, fs in os.walk(rd):
        for f in fs:
            b = open(os.path.join(d, f), 'rb').read()
            if UA.encode() in b or b'probe.person@example.invalid' in b:
                hits.append(os.path.relpath(os.path.join(d, f), rd))
    out[key] = {'stopped': st['reason'], 'files_containing_user_agent': sorted(hits)}
srv.close()


class VClock:
    t = 1000.0

    @staticmethod
    def monotonic():
        return VClock.t

    @staticmethod
    def sleep(s):
        VClock.t += max(0.0, s)


real_time, real_fetch = cap.time, cap.fetch


def slow_fetch(url, ua, c, deadline):
    VClock.t += 1.5
    return 200, url, b'{"cik":"1"}', None, True, {}


cap.time, cap.fetch = VClock, slow_fetch
n = 12
need = 1.2 * (n - 1) + 20.0
res = {'reads': 19, 'total_bytes': 4 * 10 ** 6, 'seconds': round(need + 1.1, 6)}
planned = pm.budget_problem(n, res, 1) is None
st = cap.capture([{'id': 'p%d' % i, 'url': 'https://data.sec.gov/submissions/CIK%010d.json' % i} for i in range(n)],
                 os.path.join(work, 'K6'), dict(res, body_bytes=600000), UA)
cap.time, cap.fetch = real_time, real_fetch
out['K6_feasible_plan_slow_responses'] = {'requests': n, 'residual_s': res['seconds'], 'plan2_ready': planned,
                                          'capture_reason': st['reason'], 'gets_spent': st['reads']}
open(outp, 'w').write(json.dumps(out, indent=1, sort_keys=True) + '\n')
print(json.dumps(out, indent=1, sort_keys=True))
