"""Reviewer's offline adversarial tests of capture_008m.py's REAL fetch()/capture() (the shipped tests replace fetch and preflight).
Only 127.0.0.1 is contacted; run with an empty environment so no proxy is configured.
usage: env -i PATH=... python3 -B -I adv_capture.py CODE_DIR WORK_DIR"""
import http.server
import importlib.util
import json
import os
import re
import socket
import sys
import threading
import time

cdir, work = sys.argv[1], sys.argv[2]
os.makedirs(work)
assert not any(k.lower().endswith('_proxy') for k in os.environ), 'proxy env present'
spec = importlib.util.spec_from_file_location('cap_copy', os.path.join(cdir, 'capture_008m.py'))
cap = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cap)
spec2 = importlib.util.spec_from_file_location('p_copy', os.path.join(cdir, 'p008m.py'))
p008m = importlib.util.module_from_spec(spec2)
spec2.loader.exec_module(p008m)
GOOD = b'{"hits":{"total":{"value":0,"relation":"eq"},"hits":[]},"timed_out":false}'
seen = []


class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        seen.append(self.path)
        if self.path == '/redirect':
            self.send_response(301)
            self.send_header('Location', '/target')
            self.send_header('Content-Length', '0')
            self.end_headers()
        elif self.path == '/target':
            self.send_response(200)
            self.send_header('Content-Length', str(len(GOOD)))
            self.end_headers()
            self.wfile.write(GOOD)
        elif self.path == '/truncated':
            self.send_response(200)
            self.send_header('Content-Length', '5000')
            self.end_headers()
            self.wfile.write(GOOD)            # far fewer bytes than announced, then close
            self.wfile.flush()
            self.connection.shutdown(socket.SHUT_WR)
        elif self.path == '/drip':
            self.send_response(200)
            self.send_header('Content-Length', str(len(GOOD)))
            self.end_headers()
            for i in range(0, len(GOOD), 10):
                self.wfile.write(GOOD[i:i + 10])
                self.wfile.flush()
                time.sleep(0.6)               # each chunk well inside the 30 s socket timeout
        else:
            self.send_response(404)
            self.end_headers()


srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
base = 'http://127.0.0.1:%d' % srv.server_address[1]
UA_OK = 'Reviewer Test reviewer@example.invalid'
out = {}

# C1 redirect: real _NoRedirect handler
st, rurl, body, err, eof, hdr = cap.fetch(base + '/redirect', UA_OK, 600000)
out['C1_redirect'] = {'status': st, 'response_url_equals_request': rurl == base + '/redirect', 'error': err, 'eof': eof,
                      'server_paths_requested': list(seen)}
# C2 truncated body (Content-Length 5000, 76 bytes sent)
seen.clear()
st, rurl, body, err, eof, hdr = cap.fetch(base + '/truncated', UA_OK, 600000)
out['C2_truncated_body'] = {'status': st, 'bytes': len(body), 'content_length': hdr.get('content-length'), 'error': err, 'eof': eof,
                            'note': 'eof True + error None although Content-Length unmet; only the JSON parse would catch a truncation'}
# C3 time cap only checked after a response: limit 2 s, one dripping response of ~5 s
rd = os.path.join(work, 'run-drip')
t0 = time.monotonic()
st3 = cap.capture([{'id': 'd0', 'url': base + '/drip'}, {'id': 'd1', 'url': base + '/target'}], rd,
                  {'reads': 5, 'total_bytes': 10 ** 6, 'body_bytes': 600000, 'seconds': 2.0}, UA_OK)
out['C3_time_cap_not_enforced_during_read'] = {'limit_s': 2.0, 'stopped': st3, 'wall_s': round(time.monotonic() - t0, 2)}
# C4 User-Agent with a bare LF (e.g. SEC_UA="$(cat ua.txt)" from a two-line file): main()'s check accepts it; the header
#    ValueError text carries the full UA into receipts.ndjson, STOPPED.json and stdout.
ua_bad = 'Reviewer Test\nreviewer@example.invalid'
out['C4_main_regex_accepts_LF_UA'] = bool(re.search(r'\S+\s+\S+@\S+\.\S+', ua_bad.strip()))
seen.clear()
rd4 = os.path.join(work, 'run-ua')
st4 = cap.capture([{'id': 'u0', 'url': base + '/target'}], rd4, {'reads': 5, 'total_bytes': 10 ** 6, 'body_bytes': 600000, 'seconds': 120.0}, ua_bad)
leaks = {}
for f in ('receipts.ndjson', 'STOPPED.json'):
    t = open(os.path.join(rd4, f), 'rb').read()
    leaks[f] = (b'reviewer@example.invalid' in t, b'Reviewer Test' in t)
out['C4_ua_leak'] = {'stopped_reason': st4['reason'][:160], 'email_and_name_on_disk': leaks, 'server_requests': len(seen)}
# C5 plan2 feasibility vs capture's 30 s reserve: residual 25 s, 3 CIKs -> plan2 READY, capture stops after 1 GET
res = {'reads': 5, 'total_bytes': 4 * 10 ** 6, 'seconds': 25.0}
bp = p008m.budget_problem(3, res, 15)
calls = []


def fake_fetch(url, ua, c):
    calls.append(url)
    return 200, url, b'{"cik":"1"}', None, True, {}


real_fetch, cap.fetch = cap.fetch, fake_fetch
st5 = cap.capture([{'id': 'p%d' % i, 'url': 'https://data.sec.gov/submissions/CIK%010d.json' % i} for i in range(3)],
                  os.path.join(work, 'run-p2'), {'reads': 5, 'total_bytes': 4 * 10 ** 6, 'body_bytes': 600000, 'seconds': 25.0}, UA_OK)
cap.fetch = real_fetch
out['C5_plan2_vs_capture_time_rule'] = {'plan2_budget_problem': bp, 'capture_reason': st5['reason'], 'gets_spent': len(calls)}
# C6 _shards arithmetic accepted although impossible
out['C6_shards_successful_gt_total_accepted'] = p008m.shards_problem({'total': 5, 'successful': 6, 'skipped': -1, 'failed': 0}) is None
srv.shutdown()
for k, v in out.items():
    print(k, json.dumps(v, default=str))
json.dump(out, open(os.path.join(work, 'adv-capture-report.json'), 'w'), indent=1, default=str)
