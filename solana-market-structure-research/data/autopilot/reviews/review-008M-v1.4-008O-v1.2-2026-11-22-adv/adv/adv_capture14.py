#!/usr/bin/env python3
"""Probes of capture_008m.py 1.3 and run_008m_v14.py (copies). Real fetch()/capture() against a local server on 127.0.0.1 only;
synthetic User-Agent only. Run under env -i (no proxy variables).

Privacy (F2 retest and residuals): each case runs capture() on one request and searches the run directory case-insensitively for
the User-Agent, its address, the name, the address prefix 'synthetic.pr', the local part 'synthetic.probe', and the encoded
forms 'synthetic.probe%40', 'synthetic.probe\\u0040', 'synthetic.probe&#64;' and base64 of the User-Agent.
  E1  200, header X-Echo = the User-Agent percent-encoded
  E2  200, JSON body {"seen": "<address with @ written as \\u0040>"}
  E3  200, header X-Echo = the address with @ written as &#64;
  E4  403, header X-Contact = the bare address                      (control: privacy stop)
  E5  403, header X-Echo = the User-Agent percent-encoded           (failed response: its headers are still saved)
  E6  200, header X-Echo = the User-Agent cut after 28 characters    (partial echo)
  E7  200, header X-Echo = base64 of the User-Agent
  E8  200, header X-Echo = 'synthetic.probe at example.invalid'
  E9  200, body echoes the bare address                              (control: privacy stop; received_bytes?)
  E10 404 whose reason phrase echoes the address                     (reason phrase is never recorded: control)
User-Agent shape (ua_ok) on edge forms.
Runner: a KeyboardInterrupt (Ctrl-C) after Phase 1 started, during Phase 1 and during plan2: is a capture record written?
Frozen-list check: a changed file that the list pins but the runner does not require (the md, a test file).

usage: python3 -B -I adv_capture14.py CAPTURE_DIR WORK_DIR OUT.json
"""
import base64
import hashlib
import http.server
import importlib.util
import json
import os
import shutil
import socket
import sys
import threading
import time
import types
import urllib.parse

cdir, work, outp = sys.argv[1], sys.argv[2], sys.argv[3]
os.makedirs(work)
assert not any(k.lower().endswith('_proxy') for k in os.environ), 'run under env -i'


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


cap = load('cap_probe', os.path.join(cdir, 'capture_008m.py'))
runner = load('run_probe', os.path.join(cdir, 'run_008m_v14.py'))
UA = 'Synthetic Probe synthetic.probe@example.invalid'
ADDR = 'synthetic.probe@example.invalid'
GOOD = b'{"hits":{"total":{"value":0,"relation":"eq"},"hits":[]},"timed_out":false}'
NEEDLES = {'user_agent': UA, 'address': ADDR, 'name': 'Synthetic Probe', 'address_prefix': 'synthetic.pr', 'local_part': 'synthetic.probe',
           'pct': 'synthetic.probe%40', 'json_u': 'synthetic.probe\\u0040', 'html_entity': 'synthetic.probe&#64;',
           'b64': base64.b64encode(UA.encode()).decode()}


def found(root):
    hits = {}
    for d, _, fs in os.walk(root):
        for f in fs:
            t = open(os.path.join(d, f), 'rb').read().decode('latin-1').lower()
            for k, n in NEEDLES.items():
                if n.lower() in t:
                    hits.setdefault(k, set()).add(os.path.relpath(os.path.join(d, f), root))
    return {k: sorted(v) for k, v in hits.items()}


class H(http.server.BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'

    def log_message(self, *a):
        pass

    def raw(self, data):
        self.wfile.write(data)
        self.wfile.flush()
        self.close_connection = True

    def do_GET(self):
        ua = self.headers.get('User-Agent', '')
        addr = [t for t in ua.split() if '@' in t][0]
        p = self.path
        if p == '/E1':
            self.raw(b'HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nX-Echo: ' + urllib.parse.quote(ua).encode()
                     + b'\r\nContent-Length: %d\r\n\r\n' % len(GOOD) + GOOD)
        elif p == '/E2':
            b = ('{"hits":{"total":{"value":0,"relation":"eq"},"hits":[]},"timed_out":false,"seen":"%s"}' % addr.replace('@', '\\u0040')).encode()
            self.raw(b'HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: %d\r\n\r\n' % len(b) + b)
        elif p == '/E3':
            self.raw(b'HTTP/1.1 200 OK\r\nX-Echo: ' + addr.replace('@', '&#64;').encode() + b'\r\nContent-Length: %d\r\n\r\n' % len(GOOD) + GOOD)
        elif p == '/E4':
            self.raw(b'HTTP/1.1 403 Forbidden\r\nX-Contact: ' + addr.encode() + b'\r\nContent-Length: 9\r\n\r\nForbidden')
        elif p == '/E5':
            self.raw(b'HTTP/1.1 403 Forbidden\r\nX-Echo: ' + urllib.parse.quote(ua).encode() + b'\r\nContent-Length: 9\r\n\r\nForbidden')
        elif p == '/E6':
            self.raw(b'HTTP/1.1 200 OK\r\nX-Echo: ' + ua[:28].encode() + b'\r\nContent-Length: %d\r\n\r\n' % len(GOOD) + GOOD)
        elif p == '/E7':
            self.raw(b'HTTP/1.1 200 OK\r\nX-Echo: ' + base64.b64encode(ua.encode()) + b'\r\nContent-Length: %d\r\n\r\n' % len(GOOD) + GOOD)
        elif p == '/E8':
            self.raw(b'HTTP/1.1 200 OK\r\nX-Echo: ' + addr.replace('@', ' at ').encode() + b'\r\nContent-Length: %d\r\n\r\n' % len(GOOD) + GOOD)
        elif p == '/E9':
            b = ('{"seen":"%s","pad":"%s"}' % (addr, 'x' * 300)).encode()
            self.raw(b'HTTP/1.1 200 OK\r\nContent-Length: %d\r\n\r\n' % len(b) + b)
        elif p == '/E10':
            self.raw(b'HTTP/1.1 404 Not Found for ' + addr.encode() + b'\r\nContent-Length: 0\r\n\r\n')
        else:
            self.raw(b'HTTP/1.1 404 Not Found\r\nContent-Length: 0\r\n\r\n')


class Q(http.server.ThreadingHTTPServer):
    def handle_error(self, *a):
        pass


srv = Q(('127.0.0.1', 0), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
base = 'http://127.0.0.1:%d' % srv.server_address[1]
lim = {'reads': 2, 'total_bytes': 10 ** 6, 'body_bytes': 600000, 'seconds': 10.0}
out = {'capture_sha256': hashlib.sha256(open(os.path.join(cdir, 'capture_008m.py'), 'rb').read()).hexdigest(),
       'runner_sha256': hashlib.sha256(open(os.path.join(cdir, 'run_008m_v14.py'), 'rb').read()).hexdigest(), 'privacy': {}}
for case in ('E1', 'E2', 'E3', 'E4', 'E5', 'E6', 'E7', 'E8', 'E9', 'E10'):
    rd = os.path.join(work, 'run-' + case)
    st = cap.capture([{'id': case, 'url': base + '/' + case}], rd, lim, UA)
    rec = json.loads(open(os.path.join(rd, 'receipts.ndjson')).readline())
    out['privacy'][case] = {'stop_reason': st['reason'], 'status': rec['status'], 'bytes': rec['bytes'], 'received_bytes': rec['received_bytes'],
                            'headers_saved': sorted(rec['headers']), 'on_disk': found(rd)}
srv.shutdown()

# User-Agent shape rule
shapes = ['Synthetic Probe synthetic.probe@example.invalid', 'Synthetic ( synthetic.probe@example.invalid )',
          'Synthetic < synthetic.probe@example.invalid >', 'Synthetic synthetic.probe@example.invalid synthetic',
          'S synthetic.probe@example.invalid', 'Synthetic synthetic.probe%40x@example.invalid', 'Synthetic synthetic.probe@localhost',
          'Synthetic synthetic.probe@example.invalid\t', 'Synthetic  Probe   synthetic.probe@example.invalid',
          'HTTP synthetic.probe@example.invalid', 'Synthetic synthetic.probe@-example.invalid', 'Synthetic .probe@example.invalid',
          'Synthetic probe..x@example.invalid']
out['ua_ok'] = {s: cap.ua_ok(s) for s in shapes}
out['scrub_examples'] = {'name_word_HTTP': cap.scrub('HTTP 403', 'HTTP synthetic.probe@example.invalid'),
                         'single_letter_name': cap.scrub('TimeoutError: a request deadline', 'S synthetic.probe@example.invalid'),
                         'address_inside_a_token': cap.scrub('ValueError: xsynthetic.probe@example.invalid', UA)}

# Runner: Ctrl-C after Phase 1 started
S8, VD = runner.S8, runner.VDIR
src_m = os.path.join(os.path.dirname(os.path.abspath(cdir)), os.path.basename(cdir))


def runner_root(name):
    root = os.path.join(work, name, 'data')
    m = os.path.join(root, S8, VD)
    os.makedirs(m)
    for f in runner.REQUIRED + ('protocol-008M-v1.4.md',):
        shutil.copy(os.path.join(cdir, f), os.path.join(m, f))
    names = sorted(runner.REQUIRED + ('protocol-008M-v1.4.md',))
    open(os.path.join(m, runner.LIST), 'w').write(''.join('%s  %s\n' % (hashlib.sha256(open(os.path.join(m, n), 'rb').read()).hexdigest(), n) for n in names))
    return root, m


class Ctrl:
    def __init__(self, root, at):
        self.root, self.at, self.calls = root, at, []

    def __call__(self, argv, **kw):
        step = argv[4]
        self.calls.append(step)
        if step == 'phase1':
            p1 = argv[argv.index('--run-dir') + 1]
            os.makedirs(os.path.join(p1, 'raw'))
            open(os.path.join(p1, 'receipts.ndjson'), 'w').write('{"index": 0}\n')        # one GET spent
            if self.at == 'phase1':
                raise KeyboardInterrupt
            return types.SimpleNamespace(returncode=1)
        if step == self.at:
            raise KeyboardInterrupt
        return types.SimpleNamespace(returncode=1)


out['runner_interrupt'] = {}
for at in ('phase1', 'plan2'):
    root, m = runner_root('ctrl-c-' + at)
    si = Ctrl(root, at)
    try:
        rc, summ = runner.pipeline(root, si)
        how = 'returned %r' % rc
    except BaseException as e:
        how = 'raised ' + type(e).__name__
    out['runner_interrupt'][at] = {'calls': si.calls, 'outcome': how, 'phase1_run_dir_exists': os.path.isdir(os.path.join(root, json.load(open(os.path.join(m, runner.INPUTS)))['phase1_run_dir'])),
                                   'record_written': os.path.isfile(os.path.join(m, runner.RECORD))}
# Frozen-list check: a listed but not required file changed
root, m = runner_root('list-md-changed')
open(os.path.join(m, 'protocol-008M-v1.4.md'), 'a').write('\nedited\n')
calls = []
rc, summ = runner.pipeline(root, lambda argv, **kw: calls.append(argv[4]) or types.SimpleNamespace(returncode=2))
out['list_check_listed_not_required_file_changed'] = {'exit': rc, 'why': summ.get('why'), 'calls': calls}
open(outp, 'w').write(json.dumps(out, indent=1, sort_keys=True) + '\n')
print(json.dumps(out, indent=1, sort_keys=True))
