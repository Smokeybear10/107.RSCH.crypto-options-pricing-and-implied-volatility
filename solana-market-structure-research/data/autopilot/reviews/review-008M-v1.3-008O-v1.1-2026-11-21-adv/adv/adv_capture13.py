#!/usr/bin/env python3
"""Capture-tool probes for capture_008m.py (capture-008m-1.2, the v1.3 folder) against a raw socket server on 127.0.0.1 only.
No SEC host is contacted; run with the proxy variables unset. Every User-Agent is a synthetic fixture value.
  P1 status line echoes the User-Agent in UPPER case (invalid status line -> BadStatusLine): is it on disk?
  P2 the same in the original case (control: scrub should remove it)
  P3 User-Agent 'Probe Person <probe.person@example.invalid>'; a 403 HTML page echoes it HTML-escaped (&lt;...&gt;): on disk?
  P4 same User-Agent shape; a 200 response header carries only the bare e-mail address: on disk?
  P5 plain User-Agent; the echo sits across the byte cap, so the saved prefix holds part of the e-mail address: on disk?
  P6 Content-Length: '\\xb2' (latin-1 superscript two; isdigit() is true, int() fails): does capture() fail cleanly?
  P7 no-late-send: a connect that finishes 50 ms after the deadline while the watchdog wakes 300 ms late (simulated scheduling
     delay): is the request sent after its deadline?
usage: python3 -B -I adv_capture13.py CAPTURE_DIR WORK_DIR OUT.json
"""
import importlib.util
import json
import os
import socket
import subprocess
import sys
import threading
import time

cdir, work, outp = sys.argv[1:4]
os.makedirs(work)
for k in ('HTTPS_PROXY', 'https_proxy', 'HTTP_PROXY', 'http_proxy', 'ALL_PROXY', 'all_proxy'):
    assert k not in os.environ, 'run with proxy variables unset'
spec = importlib.util.spec_from_file_location('cap13', os.path.join(cdir, 'capture_008m.py'))
cap = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cap)
UA = 'Probe Person probe.person@example.invalid'
UA_BR = 'Probe Person <probe.person@example.invalid>'
EMAIL = b'probe.person@example.invalid'
BODY = b'{"hits":{"total":{"value":0,"relation":"eq"},"hits":[]},"timed_out":false}'
seen = []


def handle(conn):
    try:
        req = b''
        while b'\r\n\r\n' not in req:
            ch = conn.recv(4096)
            if not ch:
                return
            req += ch
        seen.append((time.monotonic(), req.split(b' ')[1].decode()))
        path = req.split(b' ')[1].decode()
        ua = [ln.split(b':', 1)[1].strip() for ln in req.split(b'\r\n') if ln.lower().startswith(b'user-agent:')][0]
        if path == '/status_upper':
            conn.sendall(b'HTTX/1.1 200 ' + ua.upper() + b'\r\nContent-Length: 0\r\n\r\n')
        elif path == '/status_same':
            conn.sendall(b'HTTX/1.1 200 ' + ua + b'\r\nContent-Length: 0\r\n\r\n')
        elif path == '/echo_403_html_escaped':
            esc = ua.replace(b'&', b'&amp;').replace(b'<', b'&lt;').replace(b'>', b'&gt;')
            page = b'<html>Undeclared automated tool: ' + esc + b'</html>'
            conn.sendall(b'HTTP/1.1 403 Forbidden\r\nContent-Length: %d\r\n\r\n' % len(page) + page)
        elif path == '/echo_bare_email_header':
            em = [t for t in ua.split() if b'@' in t][0].strip(b'<>()')
            conn.sendall(b'HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nX-Contact: ' + em
                         + b'\r\nContent-Length: %d\r\n\r\n' % len(BODY) + BODY)
        elif path == '/echo_across_cap':
            page = b'{"pad":"' + b'p' * 950 + b'","seen":"' + ua + b'"}'
            conn.sendall(b'HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: %d\r\n\r\n' % len(page) + page)
        elif path == '/bad_length':
            conn.sendall(b'HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: \xb2\r\nConnection: close\r\n\r\n' + BODY)
        elif path == '/late_send':
            conn.sendall(b'HTTP/1.1 200 OK\r\nContent-Length: %d\r\n\r\n' % len(BODY) + BODY)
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


def on_disk(d, needles):
    hits = []
    for dd, _, fs in os.walk(d):
        for f in fs:
            b = open(os.path.join(dd, f), 'rb').read()
            for n in needles:
                if n in b or n.lower() in b.lower():
                    hits.append((os.path.relpath(os.path.join(dd, f), d), n.decode()))
    return sorted(set(hits))


out = {}
lim = {'reads': 2, 'total_bytes': 10 ** 6, 'body_bytes': 600000, 'seconds': 30.0}
for key, path, ua, needles in (('P1_status_line_echo_upper_case', '/status_upper', UA, [UA.encode(), EMAIL, b'Probe Person']),
                               ('P2_status_line_echo_same_case', '/status_same', UA, [UA.encode(), EMAIL, b'Probe Person']),
                               ('P3_bracketed_email_403_html_escaped', '/echo_403_html_escaped', UA_BR, [EMAIL, b'Probe Person']),
                               ('P4_bracketed_email_bare_in_header', '/echo_bare_email_header', UA_BR, [EMAIL])):
    rd = os.path.join(work, key)
    st = cap.capture([{'id': 'x0', 'url': base + path}], rd, lim, ua)
    out[key] = {'ua_ok': cap.ua_ok(ua), 'stopped': st['reason'][:160], 'privacy_stop': st['reason'].startswith('FAILED: privacy'),
                'on_disk_case_insensitive': on_disk(rd, needles)}
rd = os.path.join(work, 'P5_echo_across_byte_cap')
cutpos = len(b'{"pad":"') + 950 + len(b'","seen":"') + len(b'Probe Person probe.pe')   # cap falls inside the e-mail address
st = cap.capture([{'id': 'x0', 'url': base + '/echo_across_cap'}], rd, dict(lim, body_bytes=cutpos), UA)
saved = open(os.path.join(rd, 'raw', '00.body'), 'rb').read()
out['P5_echo_across_byte_cap'] = {'stopped': st['reason'][:120], 'saved_bytes': len(saved), 'saved_tail': saved[-40:].decode('latin-1'),
                                  'full_email_on_disk': bool(on_disk(rd, [EMAIL])), 'name_on_disk': bool(on_disk(rd, [b'Probe Person']))}
# P6: run capture() in a child process (it may crash) and inspect what it left
child = os.path.join(work, 'p6_child.py')
open(child, 'w').write('import importlib.util,sys\nspec=importlib.util.spec_from_file_location("c", sys.argv[1])\nc=importlib.util.module_from_spec(spec)\n'
                       'spec.loader.exec_module(c)\nprint(c.capture([{"id":"x0","url":sys.argv[2]}], sys.argv[3], {"reads":2,"total_bytes":10**6,'
                       '"body_bytes":600000,"seconds":30.0}, sys.argv[4]))\n')
rd6 = os.path.join(work, 'P6_bad_content_length')
p = subprocess.run([sys.executable, '-B', '-I', child, os.path.join(cdir, 'capture_008m.py'), base + '/bad_length', rd6, UA],
                   capture_output=True, text=True, timeout=60, env={'PATH': '/usr/bin:/bin'})
out['P6_bad_content_length'] = {'exit_code': p.returncode, 'stderr_last_lines': p.stderr.strip().splitlines()[-2:],
                                'ua_in_stderr': UA in p.stderr or 'probe.person' in p.stderr,
                                'receipts_lines': len([x for x in open(os.path.join(rd6, 'receipts.ndjson')) if x.strip()]) if os.path.exists(os.path.join(rd6, 'receipts.ndjson')) else None,
                                'stopped_json_written': os.path.exists(os.path.join(rd6, 'STOPPED.json')),
                                'requests_seen_by_server': sum(1 for _, pth in seen if pth == '/bad_length')}
# P7: simulated late watchdog wake-up
real_cc, RealThread = socket.create_connection, cap.threading.Thread
t_dead = {}


def slow_cc(*a, **kw):
    time.sleep(max(0.0, t_dead['deadline'] + 0.05 - time.monotonic()))        # connect completes 50 ms after the deadline
    return real_cc(*a, **kw)


class LateJoinThread(RealThread):
    def join(self, timeout=None):
        if timeout is not None and timeout > 0.5:
            time.sleep(timeout + 0.3)                                          # the watchdog wakes 300 ms late
            return RealThread.join(self, 0)
        return RealThread.join(self, timeout)


class ThreadingShim:
    Thread = LateJoinThread


socket.create_connection, cap.threading = slow_cc, ThreadingShim
seen.clear()
t_dead['deadline'] = time.monotonic() + 1.0
r = cap.fetch(base + '/late_send', UA, 10000, t_dead['deadline'])
time.sleep(0.5)
socket.create_connection, cap.threading = real_cc, threading
late = [round(t - t_dead['deadline'], 3) for t, pth in seen if pth == '/late_send']
out['P7_no_late_send_with_late_watchdog'] = {'fetch_error': r[3], 'request_received_by_server': bool(late),
                                             'received_seconds_after_deadline': late}
srv.close()
open(outp, 'w').write(json.dumps(out, indent=1, sort_keys=True) + '\n')
print(json.dumps(out, indent=1, sort_keys=True))
