#!/usr/bin/env python3
"""Offline tests for capture_008m.py v1.3 and run_008m_v14.py (no SEC host is ever contacted).

Part 1, fake SEC (fetch and the TLS preflight replaced by an in-memory server), end to end with p008m.py v1.4:
synthetic world -> capture phase1 -> p008m plan2 -> capture phase2 -> p008m metadata. It also covers failure handling (redirect,
server error, body over cap, oversized page-0 total, malformed JSON), the stop rule, real >= 1.1 s spacing, refusal to reuse a run
directory or to run without a valid User-Agent (one line: a name and exactly one bare e-mail address), and that the User-Agent
text is never written to disk, even when an error message contains it in another case. The Phase-1 TLS preflight checks both
efts.sec.gov and data.sec.gov, so a blocked Phase-2 host stops the run before any GET. Unit checks: scrub and echoes are
case-insensitive, use the bare address and look at error text, and error text is scrubbed before it is shortened.

Part 2, the REAL fetch against a local HTTP server on 127.0.0.1: a redirect is not followed, a body shorter than its
Content-Length and a cut chunked body fail, the byte cap holds, a dripping body is stopped at the phase deadline, the watchdog
stops dripped headers and a dripped chunk-size line by the deadline, a request still connecting at its deadline (a slow connect
stands in for a slow DNS lookup) is never sent, and a response that echoes the User-Agent in a header or in a 403 body is never
written. v1.4 (review F2, F7): an invalid status line echoing the User-Agent in upper case, the bare address echoed in upper case
in a 200 header, an echo straddling the byte cap and a plain 403 page leave nothing on disk (failed bodies are never saved); a
Content-Length of '\\xb2' is a failure, not a crash; with no watchdog flag at all, the clock check alone stops a request whose
connect finished after its deadline; a worker that raises or ends without a result is a failure.

Part 3, the shared time rule on a virtual clock: p008m plan2's Phase-2 feasibility equals what capture() can complete.

Part 4 (review F5, F6), the runner run_008m_v14.py on temporary data roots holding copies of p008m.py, capture_008m.py, the runner,
the fixture inputs and the plan, with a fixture sha256 list. The capture steps run in-process against the fake SEC; the validator
steps run p008m.py for real. Covered: the full path; a Phase-2 refusal after Phase 1 (record written); a crash in a step (record
written); a Phase-1 failure that wrote a run directory (record written, exit 1 for the gated stage); a Phase-1 refusal that wrote
nothing (no record); a changed, unlisted, malformed or missing list (nothing run, nothing written); a second call refuses and the
record is never overwritten.

usage: python -B -I test_capture_008m.py --capture-dir DIR --protocol-dir V14_DIR --work NEW_DIR --out RESULT.json
(--capture-dir holds capture_008m.py and run_008m_v14.py; --protocol-dir holds p008m.py, test_p008m.py, the inputs and the plan)
"""
import contextlib
import hashlib
import http.server
import importlib.util
import io
import json
import os
import platform
import shutil
import socket
import subprocess
import sys
import threading
import time
import types

UA = 'Synthetic Tester synthetic.tester@example.invalid'
ADDR = 'synthetic.tester@example.invalid'
NEEDLES = [UA.encode(), ADDR.encode(), b'Synthetic Tester', b'synthetic.te']


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def sha_file(p):
    return hashlib.sha256(open(p, 'rb').read()).hexdigest()


def on_disk(root, needles):
    """Case-insensitive search of every file under root."""
    low = [n.lower() for n in needles]
    for d, _, fs in os.walk(root):
        for f in fs:
            t = open(os.path.join(d, f), 'rb').read().lower()
            if any(n in t for n in low):
                return True
    return False


class FakeSEC:
    def __init__(self, routes, faults=None):
        self.routes, self.faults, self.calls = routes, faults or {}, []

    def fetch(self, url, ua, cap, deadline):
        self.calls.append((url, ua))
        f = self.faults.get(len(self.calls) - 1)
        if f == 'redirect':
            return 301, url, b'', 'HTTP 301', True, {'location': 'https://www.sec.gov/'}
        if f == 'server_error':
            return 503, url, b'busy', 'HTTP 503', True, {}
        if f == 'malformed':
            return 200, url, b'{"hits": ', None, True, {'content-type': 'application/json'}
        if f == 'error_with_ua':
            return None, url, b'', "ValueError: Invalid header value b'%s'" % ua, False, {}
        if f == 'error_with_ua_upper':
            return None, url, b'', "BadStatusLine: 'HTTX/1.1 200 %s'" % ua.upper(), False, {}
        body = self.routes.get(url)
        if body is None:                                   # a request this fake was not set up for: a failure, never a crash
            return 404, url, b'', 'HTTP 404', True, {}
        if len(body) > cap:
            return 200, url, body[:cap], 'body over cap', False, {'content-type': 'application/json'}
        return 200, url, body, None, True, {'content-type': 'application/json'}


GOOD = b'{"hits":{"total":{"value":0,"relation":"eq"},"hits":[]},"timed_out":false}'
PAD = 950
STRADDLE = b'{"pad":"' + b'p' * PAD + b'","seen":"' + UA.encode() + b'"}'
STRADDLE_CAP = len(b'{"pad":"') + PAD + len(b'","seen":"') + len(b'Synthetic Tester synthetic.te')   # the cap falls inside the address


class Local(http.server.BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'
    seen = []

    def log_message(self, *a):
        pass

    def raw(self, data):
        self.wfile.write(data)
        self.wfile.flush()
        self.close_connection = True

    def do_GET(self):
        Local.seen.append(self.path)
        ua = self.headers.get('User-Agent', '')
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
            self.wfile.write(GOOD)
            self.wfile.flush()
            self.connection.shutdown(socket.SHUT_WR)
            self.close_connection = True
        elif self.path == '/chunked_cut':
            self.send_response(200)
            self.send_header('Transfer-Encoding', 'chunked')
            self.end_headers()
            self.wfile.write(b'%x\r\n%s\r\n' % (20, GOOD[:20]))
            self.wfile.flush()
            self.connection.shutdown(socket.SHUT_WR)
            self.close_connection = True
        elif self.path == '/big':
            b = b'{"x":"' + b'a' * 2000 + b'"}'
            self.send_response(200)
            self.send_header('Content-Length', str(len(b)))
            self.end_headers()
            self.wfile.write(b)
        elif self.path == '/drip':
            self.send_response(200)
            self.send_header('Content-Length', str(len(GOOD)))
            self.end_headers()
            for i in range(0, len(GOOD), 10):
                try:
                    self.wfile.write(GOOD[i:i + 10])
                    self.wfile.flush()
                except OSError:
                    return
                time.sleep(0.6)
        elif self.path == '/echo_header':
            self.send_response(200)
            self.send_header('Content-Length', str(len(GOOD)))
            self.send_header('X-Echo', ua)
            self.end_headers()
            self.wfile.write(GOOD)
        elif self.path == '/echo_403':
            b = ('<html>Forbidden for %s</html>' % ua).encode()
            self.send_response(403)
            self.send_header('Content-Length', str(len(b)))
            self.end_headers()
            self.wfile.write(b)
        elif self.path == '/status_upper':                 # an invalid status line that echoes the User-Agent in upper case
            self.raw(b'HTTX/1.1 200 ' + ua.upper().encode() + b'\r\nContent-Length: 0\r\n\r\n')
        elif self.path == '/address_header_upper':         # a 200 response that carries only the bare address, upper-cased
            addr = [t for t in ua.split() if '@' in t][0]
            self.raw(b'HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nX-Contact: ' + addr.upper().encode()
                     + b'\r\nContent-Length: %d\r\n\r\n' % len(GOOD) + GOOD)
        elif self.path == '/straddle':                     # the echo sits across the byte cap
            self.raw(b'HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: %d\r\n\r\n' % len(STRADDLE) + STRADDLE)
        elif self.path == '/forbidden':                    # a plain 403 page: a failed body, never saved
            b = b'<html>Forbidden</html>'
            self.raw(b'HTTP/1.1 403 Forbidden\r\nContent-Length: %d\r\n\r\n' % len(b) + b)
        elif self.path == '/bad_length':                   # '\xb2'.isdigit() is true but int() fails
            self.raw(b'HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: \xb2\r\nConnection: close\r\n\r\n' + GOOD)
        elif self.path in ('/drip_headers', '/drip_chunk'):
            head = (b'HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nTransfer-Encoding: chunked\r\nX-Pad: '
                    + b'p' * 12 + b'\r\n\r\n')
            drip = head if self.path == '/drip_headers' else b''
            if self.path == '/drip_chunk':
                self.wfile.write(head)
                self.wfile.flush()
                drip = b'%x' % len(GOOD) + b'\r\n'
            try:
                for i in range(len(drip)):
                    self.wfile.write(drip[i:i + 1])
                    self.wfile.flush()
                    time.sleep(0.4)
            except OSError:
                pass
            self.close_connection = True
        else:
            self.send_response(404)
            self.send_header('Content-Length', '0')
            self.end_headers()


class QuietServer(http.server.ThreadingHTTPServer):
    def handle_error(self, request, client_address):     # a client that stops reading early is expected here
        pass


class VClock:
    """Virtual monotonic clock for capture(): sleep advances it, every fetch takes 0.05 s."""
    def __init__(self):
        self.t = 1000.0

    def monotonic(self):
        return self.t

    def sleep(self, s):
        self.t += max(0.0, s)


def main():
    a = dict(zip(sys.argv[1::2], sys.argv[2::2]))
    cdir, pdir, work, out = a['--capture-dir'], a['--protocol-dir'], a['--work'], a['--out']
    os.makedirs(work)
    cap = load('capture_under_test', os.path.join(cdir, 'capture_008m.py'))
    runner = load('runner_under_test', os.path.join(cdir, 'run_008m_v14.py'))
    tp = load('fixtures_v14', os.path.join(pdir, 'test_p008m.py'))
    pm = load('p008m_v14_rules', os.path.join(pdir, 'p008m.py'))
    frozen_cfg = json.load(open(os.path.join(pdir, tp.INPUTS)))
    plan_bytes = open(os.path.join(pdir, tp.PLAN), 'rb').read()
    plan = json.loads(plan_bytes)
    code = os.path.join(pdir, tp.CODE)
    checks, notes = {}, {}
    real_fetch, real_preflight, real_once = cap.fetch, cap.preflight, cap._fetch_once

    def C(k, v):
        checks[k] = bool(v)

    def world_routes(wname, page_mod=None):
        w = tp.world(wname)
        bodies = tp.efts_bodies(w, {})
        if page_mod:
            bodies = page_mod(bodies)
        routes = {plan['phase1']['requests'][n]['url']: b for n, b in enumerate(bodies)}
        return w, routes

    def run_cli(argv, fake, ua=UA, preflight_error=None, fail_host=None, hosts_seen=None):
        def pf(host):
            if hosts_seen is not None:
                hosts_seen.append(host)
            if preflight_error and fail_host in (None, host):
                raise OSError(preflight_error)
        cap.fetch, cap.preflight = fake.fetch, pf
        old = os.environ.get('SEC_UA')
        os.environ['SEC_UA'] = ua
        buf = io.StringIO()
        try:
            with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(io.StringIO()):
                rc = cap.main(['capture_008m.py'] + argv)
        finally:
            if old is None:
                os.environ.pop('SEC_UA', None)
            else:
                os.environ['SEC_UA'] = old
        return rc

    def p008m(cmd, root, cpath, o):
        r = subprocess.run([sys.executable, '-B', '-I', code, cmd, '--data-root', root, '--inputs', cpath, '--out', o], capture_output=True, text=True)
        assert r.returncode == 0, r.stderr[-2000:]
        return json.load(open(os.path.join(o, '%s-008M.json' % ('plan2-status' if cmd == 'plan2' else 'metadata'))))

    def phase2_routes(w, plan2_path):
        pl = json.load(open(plan2_path))
        w['fetch'] = [r['url'].split('CIK')[1][:10] for r in pl['requests']]
        w['calib'] = tp.calibration(w['fetch'], w['calib_per'], w['times'], w.get('calib_start'))
        return {r['url']: tp.subm_body(w, c, {}) for r, c in zip(pl['requests'], w['fetch'])}

    def e2e(name, wname, faults1=None, page_mod=None, p2_faults=None):
        w, routes = world_routes(wname, page_mod)
        root, cfg, cpath = tp.setup(work, name, w, frozen_cfg, plan_bytes, {'phase1_missing': True})
        fake1 = FakeSEC(routes, faults1)
        p1 = os.path.join(root, cfg['phase1_run_dir'])
        hosts = {'phase1': [], 'phase2': []}
        rc1 = run_cli(['phase1', '--plan', os.path.join(root, cfg['plan']['path']), '--run-dir', p1], fake1, hosts_seen=hosts['phase1'])
        r2 = p008m('plan2', root, cpath, os.path.join(work, name, 'plan2-out'))
        res = {'rc1': rc1, 'plan2': r2, 'calls1': len(fake1.calls), 'root': root, 'cfg': cfg, 'p1': p1, 'hosts': hosts}
        if r2['status'] == 'PHASE2_PLAN_READY':
            p2plan = os.path.join(work, name, 'plan2-out', 'phase2-request-plan-008M.json')
            fake2 = FakeSEC(phase2_routes(w, p2plan), p2_faults)
            res['rc2'] = run_cli(['phase2', '--plan2', p2plan, '--phase1-run-dir', p1, '--run-dir', os.path.join(root, cfg['phase2_run_dir'])], fake2,
                                 hosts_seen=hosts['phase2'])
            res['calls2'] = len(fake2.calls)
        res['meta'] = p008m('metadata', root, cpath, os.path.join(work, name, 'metadata-out'))
        res['ua_on_disk'] = on_disk(root, NEEDLES)
        recs = [json.loads(x) for x in open(os.path.join(p1, 'receipts.ndjson')) if x.strip()] if os.path.exists(os.path.join(p1, 'receipts.ndjson')) else []
        res['min_gap'] = min([r['gap_start_s'] for r in recs if r['gap_start_s'] is not None] or [None]) if recs else None
        return res

    # ---- part 1: fake SEC, end to end ----
    ok = e2e('e2e_tz_ambiguous', 'tz_ambiguous')
    C('e2e_three_issuer_world_accepted', ok['rc1'] == 0 and ok['plan2']['status'] == 'PHASE2_PLAN_READY' and ok.get('rc2') == 0
      and ok['meta']['status'] == 'METADATA_ACCEPTED_ASSUMED_LAG_SCREEN_ONLY' and ok['calls1'] == 1 and ok.get('calls2') == 3)
    bl = e2e('e2e_baseline', 'baseline')
    C('e2e_baseline_two_pages_twelve_ciks_accepted', bl['rc1'] == 0 and bl['calls1'] == 2 and bl.get('calls2') == 12
      and bl['meta']['status'] == 'METADATA_ACCEPTED_ASSUMED_LAG_SCREEN_ONLY'
      and bl['meta']['counts']['resolved_primary_accessions'] == 11 and bl['min_gap'] is not None and bl['min_gap'] >= 1.1)
    eu = e2e('error_text_contains_ua', 'baseline', faults1={0: 'error_with_ua'})
    eu2 = e2e('error_text_contains_ua_upper_case', 'baseline', faults1={0: 'error_with_ua_upper'})
    C('user_agent_never_written', not ok['ua_on_disk'] and not bl['ua_on_disk'] and not eu['ua_on_disk'] and eu['rc1'] == 1
      and eu['plan2']['status'] == 'DATA_GATE_PHASE1_CAPTURE' and not eu2['ua_on_disk'] and eu2['rc1'] == 1
      and eu2['plan2']['status'] == 'DATA_GATE_PHASE1_CAPTURE')
    rd = e2e('redirect_page0', 'baseline', faults1={0: 'redirect'})
    C('redirect_stops_and_gates', rd['rc1'] == 1 and rd['calls1'] == 1 and rd['plan2']['status'] == 'DATA_GATE_PHASE1_CAPTURE')
    se = e2e('server_error_page1', 'baseline', faults1={1: 'server_error'})
    C('server_error_no_retry_gates', se['rc1'] == 1 and se['calls1'] == 2 and se['plan2']['status'] == 'DATA_GATE_PHASE1_CAPTURE')
    mj = e2e('malformed_page0', 'baseline', faults1={0: 'malformed'})
    C('malformed_json_stops_and_gates', mj['rc1'] == 1 and mj['calls1'] == 1 and mj['plan2']['status'] == 'DATA_GATE_PHASE1_CAPTURE')

    def big_total(bodies):
        b0 = json.loads(bodies[0])
        b0['hits']['total']['value'] = 2500
        return [json.dumps(b0, sort_keys=True, separators=(',', ':')).encode()] + bodies[1:]
    bt = e2e('page0_total_over_1900', 'baseline', page_mod=big_total)
    C('oversized_total_stops_after_page0', bt['rc1'] == 0 and bt['calls1'] == 1 and bt['plan2']['status'] == 'DATA_GATE_ENUMERATION_BUDGET')

    def huge(bodies):
        return [bodies[0] + b' ' * 600001] + bodies[1:]
    hb = e2e('body_over_cap', 'baseline', page_mod=huge)
    C('body_over_cap_stops_and_gates', hb['rc1'] == 1 and hb['calls1'] == 1 and hb['plan2']['status'] == 'DATA_GATE_PHASE1_CAPTURE')
    p2f = e2e('phase2_server_error', 'baseline', p2_faults={3: 'server_error'})
    C('phase2_failure_no_retry_gates', p2f.get('rc2') == 1 and p2f.get('calls2') == 4 and p2f['meta']['status'] == 'DATA_GATE_PHASE2_CAPTURE')
    fake = FakeSEC({})
    rc_pf = run_cli(['phase1', '--plan', os.path.join(ok['root'], ok['cfg']['plan']['path']), '--run-dir', os.path.join(work, 'never-pf')], fake,
                    preflight_error='proxy refused the CONNECT: 403 host is not on the allow list', fail_host='data.sec.gov')
    notes['preflight_hosts'] = ok['hosts']
    C('phase1_preflight_checks_both_hosts', ok['hosts'] == {'phase1': ['efts.sec.gov', 'data.sec.gov'], 'phase2': ['data.sec.gov']}
      and rc_pf == 3 and not fake.calls and not os.path.exists(os.path.join(work, 'never-pf')))
    rc_exist = run_cli(['phase1', '--plan', os.path.join(ok['root'], ok['cfg']['plan']['path']), '--run-dir', ok['p1']], fake)
    bad_uas = ['Synthetic Tester\nsynthetic.tester@example.invalid', 'Synthetic Tester\rsynthetic.tester@example.invalid',
               ' Synthetic Tester synthetic.tester@example.invalid', 'Synthétic Tester synthetic.tester@example.invalid',
               'SyntheticTester', '',
               'Synthetic Tester <synthetic.tester@example.invalid>', 'Synthetic Tester (synthetic.tester@example.invalid)',
               'Synthetic Tester "synthetic.tester@example.invalid"', 'Synthetic Tester synthetic.tester@example.invalid.',
               'Synthetic Tester synthetic.tester@example.invalid other.person@example.invalid',
               'synthetic.tester@example.invalid', 'Synthetic Tester synthetic.tester@example',
               'Synthetic Tester synthetic.tester@@example.invalid']
    rcs = [run_cli(['phase1', '--plan', os.path.join(ok['root'], ok['cfg']['plan']['path']), '--run-dir', os.path.join(work, 'never-%d' % i)], fake, ua)
           for i, ua in enumerate(bad_uas)]
    notes['bad_user_agent_exit_codes'] = rcs
    C('refuses_reused_run_dir_and_invalid_user_agents', rc_exist == 2 and rcs == [2] * len(bad_uas) and not fake.calls
      and not any(os.path.exists(os.path.join(work, 'never-%d' % i)) for i in range(len(bad_uas))))
    good_uas = [UA, 'Synthetic synthetic.tester@example.invalid', 'Synthetic Q. Tester-Smith synthetic.tester+sec@mail.example.invalid']
    C('accepts_name_and_one_bare_address', all(cap.ua_ok(u) for u in good_uas)
      and [cap.ua_address(u) for u in good_uas] == [ADDR, ADDR, 'synthetic.tester+sec@mail.example.invalid'])
    C('scrub_removes_user_agent_and_its_words', cap.scrub("ValueError: b'%s' for Synthetic and synthetic.tester@example.invalid" % UA, UA)
      == "ValueError: b'<declared-user-agent>' for <ua> and <ua>" and cap.ua_ok(UA))
    up = UA.upper()
    C('scrub_is_case_insensitive', cap.scrub("BadStatusLine: 'HTTX/1.1 200 %s'" % up, UA) == "BadStatusLine: 'HTTX/1.1 200 <declared-user-agent>'"
      and cap.scrub('contact SYNTHETIC.TESTER@EXAMPLE.INVALID or tester', UA) == 'contact <ua> or <ua>')
    C('echoes_uses_the_bare_address_any_case_and_error_text',
      cap.echoes(UA, {}, b'', "BadStatusLine: 'HTTX/1.1 200 %s'" % up) and cap.echoes(UA, {}, b'', 'contact Synthetic.Tester@Example.Invalid')
      and cap.echoes(UA, {'x-contact': 'SYNTHETIC.TESTER@EXAMPLE.INVALID'}, b'') and cap.echoes(UA, {}, b'seen Synthetic.Tester@example.INVALID')
      and not cap.echoes(UA, {'server': 'x'}, b'{"a":1}', 'HTTP 503') and not cap.echoes(UA, {}, b'Synthetic Tester'))

    def long_error(url, ua, c, deadline):      # name words near the 300-character limit: scrubbed first, then shortened
        return None, url, b'', 'E' * 295 + ' Synthetic Tester', False, {}
    cap.fetch = long_error
    rdir = os.path.join(work, 'run-long-error')
    st_l = cap.capture([{'id': 'l0', 'url': 'https://efts.sec.gov/LATEST/search-index?q=x'}], rdir,
                       {'reads': 1, 'total_bytes': 10 ** 6, 'body_bytes': 600000, 'seconds': 30.0}, UA)
    rec_l = json.loads(open(os.path.join(rdir, 'receipts.ndjson')).readline())
    C('error_text_scrubbed_before_it_is_shortened', rec_l['error'] == 'E' * 295 + ' <ua>' and st_l['reason'] == 'FAILED: ' + rec_l['error']
      and not on_disk(rdir, [b'synt', b'tester']))
    # ---- part 2: the real fetch against 127.0.0.1 ----
    cap.fetch, cap.preflight = real_fetch, real_preflight
    srv = QuietServer(('127.0.0.1', 0), Local)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = 'http://127.0.0.1:%d' % srv.server_address[1]
    Local.seen.clear()
    r_red = cap.fetch(base + '/redirect', UA, 10000, time.monotonic() + 5)
    C('real_redirect_not_followed', r_red[0] == 301 and r_red[3] == 'HTTP 301' and Local.seen == ['/redirect'])
    r_tr = cap.fetch(base + '/truncated', UA, 10000, time.monotonic() + 5)
    r_cc = cap.fetch(base + '/chunked_cut', UA, 10000, time.monotonic() + 5)
    r_ok = cap.fetch(base + '/target', UA, 10000, time.monotonic() + 5)
    C('real_short_bodies_fail_full_body_passes', r_tr[4] is False and str(r_tr[3]).startswith('truncated body: 74 of 5000')
      and r_cc[4] is False and r_cc[3] is not None and r_ok[3] is None and r_ok[4] is True and r_ok[2] == GOOD)
    r_big = cap.fetch(base + '/big', UA, 1000, time.monotonic() + 5)
    C('real_byte_cap', r_big[3] == 'body over cap' and r_big[4] is False and len(r_big[2]) == 1000)
    t0 = time.monotonic()
    st_drip = cap.capture([{'id': 'd0', 'url': base + '/drip'}, {'id': 'd1', 'url': base + '/target'}], os.path.join(work, 'run-drip'),
                          {'reads': 5, 'total_bytes': 10 ** 6, 'body_bytes': 600000, 'seconds': 2.0}, UA)
    wall = time.monotonic() - t0
    C('real_deadline_enforced_during_a_read', st_drip['reason'].startswith('FAILED') and st_drip['reads'] == 1 and wall < 2.6
      and st_drip['elapsed_s'] <= 2.2)
    lim = {'reads': 5, 'total_bytes': 10 ** 6, 'body_bytes': 600000, 'seconds': 10.0}
    leaks = {}
    for pth in ('/echo_header', '/echo_403', '/status_upper', '/address_header_upper'):
        rdir = os.path.join(work, 'run-echo' + pth.replace('/', '-'))
        st_e = cap.capture([{'id': 'e0', 'url': base + pth}], rdir, lim, UA)
        leaks[pth] = (st_e['reason'].startswith('FAILED: privacy'), on_disk(rdir, NEEDLES))
    notes['echo_cases'] = leaks
    C('real_echoed_user_agent_never_written', leaks['/echo_header'] == (True, False) and leaks['/echo_403'] == (True, False))
    C('real_upper_case_echoes_stopped', leaks['/status_upper'] == (True, False) and leaks['/address_header_upper'] == (True, False))
    rdir = os.path.join(work, 'run-straddle')
    st_s = cap.capture([{'id': 's0', 'url': base + '/straddle'}], rdir, dict(lim, body_bytes=STRADDLE_CAP), UA)
    rec_s = json.loads(open(os.path.join(rdir, 'receipts.ndjson')).readline())
    C('real_echo_across_byte_cap_not_saved', st_s['reason'] == 'FAILED: body over cap' and rec_s['bytes'] == 0 and rec_s['saved_bytes'] == 0
      and rec_s['received_bytes'] == STRADDLE_CAP and os.path.getsize(os.path.join(rdir, 'raw', '00.body')) == 0 and not on_disk(rdir, NEEDLES))
    rdir = os.path.join(work, 'run-forbidden')
    st_f = cap.capture([{'id': 'f0', 'url': base + '/forbidden'}, {'id': 'f1', 'url': base + '/target'}], rdir, lim, UA)
    rec_f = [json.loads(x) for x in open(os.path.join(rdir, 'receipts.ndjson')) if x.strip()]
    C('real_failed_body_never_saved', st_f['reason'] == 'FAILED: HTTP 403' and st_f['reads'] == 1 and len(rec_f) == 1
      and rec_f[0]['status'] == 403 and rec_f[0]['bytes'] == 0 and rec_f[0]['received_bytes'] == len(b'<html>Forbidden</html>')
      and rec_f[0]['raw_response_sha256'] == hashlib.sha256(b'').hexdigest() and os.path.getsize(os.path.join(rdir, 'raw', '00.body')) == 0)
    r_bl = cap.fetch(base + '/bad_length', UA, 10000, time.monotonic() + 5)
    rdir = os.path.join(work, 'run-bad-length')
    st_b = cap.capture([{'id': 'b0', 'url': base + '/bad_length'}], rdir, lim, UA)
    C('real_malformed_content_length_fails_cleanly', r_bl[0] == 200 and r_bl[3] == 'malformed Content-Length' and r_bl[4] is False
      and st_b['reason'] == 'FAILED: malformed Content-Length' and os.path.isfile(os.path.join(rdir, 'STOPPED.json'))
      and len([x for x in open(os.path.join(rdir, 'receipts.ndjson')) if x.strip()]) == 1)
    walls = {}
    for pth in ('/drip_headers', '/drip_chunk'):
        t0 = time.monotonic()
        r_d = cap.fetch(base + pth, UA, 10000, time.monotonic() + 2.0)
        walls[pth] = (round(time.monotonic() - t0, 2), r_d[3] is not None and r_d[4] is False)
    C('real_watchdog_bounds_header_and_chunk_drips', all(w < 2.6 and failed for w, failed in walls.values()))
    real_cc = socket.create_connection

    def slow_cc(*args, **kw):                  # a connect that outlives the deadline, as a slow DNS lookup would
        time.sleep(2.5)
        return real_cc(*args, **kw)
    Local.seen.clear()
    socket.create_connection = slow_cc         # http.client binds it when the connection object is made
    try:
        t0 = time.monotonic()
        r_z = cap.fetch(base + '/late_send', UA, 10000, time.monotonic() + 1.0)
        w_z = time.monotonic() - t0
    finally:
        socket.create_connection = real_cc
    time.sleep(3.0)                            # the abandoned worker finishes connecting about 1 s after fetch() returned
    C('real_watchdog_never_sends_after_deadline', w_z < 2.0 and r_z[3] is not None and r_z[4] is False and '/late_send' not in Local.seen)
    dl = {}

    def slow_cc2(*args, **kw):                 # the connect completes 150 ms after the deadline
        time.sleep(max(0.0, dl['t'] + 0.15 - time.monotonic()))
        return real_cc(*args, **kw)
    Local.seen.clear()
    socket.create_connection = slow_cc2
    try:
        dl['t'] = time.monotonic() + 0.5
        r_cl = cap._fetch_once(base + '/late_send_clock', UA, 10000, dl['t'], {})    # no watchdog flag: only the clock check stands
    finally:
        socket.create_connection = real_cc
    time.sleep(0.5)
    C('real_clock_check_never_sends_after_deadline', r_cl[3] is not None and 'nothing sent' in r_cl[3] and r_cl[4] is False
      and '/late_send_clock' not in Local.seen)

    def ends_without_result(url, ua, c, deadline, hold):
        raise SystemExit(0)                    # not an Exception: the worker ends and leaves no result

    def raises_error(url, ua, c, deadline, hold):
        raise RuntimeError('worker failed for %s' % ua)
    outs = []
    for stand_in in (ends_without_result, raises_error):
        cap._fetch_once = stand_in
        try:
            outs.append(cap.fetch(base + '/target', UA, 10000, time.monotonic() + 2.0))
        except BaseException as e:
            outs.append(('raised', type(e).__name__))
        finally:
            cap._fetch_once = real_once
    sts = []
    for k, stand_in in enumerate((ends_without_result, raises_error)):     # through capture(): a failure, and an echo in the error
        cap._fetch_once = stand_in
        try:
            rdir = os.path.join(work, 'run-worker-%d' % k)
            sts.append((cap.capture([{'id': 'w0', 'url': base + '/target'}], rdir, lim, UA)['reason'], on_disk(rdir, NEEDLES)))
        except BaseException as e:
            sts.append(('raised ' + type(e).__name__, None))
        finally:
            cap._fetch_once = real_once
    notes['worker_failures'] = [str(o[3] if len(o) > 3 else o).replace(UA, '<UA>') for o in outs] + [s[0] for s in sts]
    C('worker_failure_is_a_result_never_a_crash',
      outs[0] == (None, base + '/target', b'', 'request worker ended without a result', False, {})
      and len(outs[1]) == 6 and outs[1][0] is None and outs[1][4] is False and outs[1][3] == 'RuntimeError: worker failed for ' + UA
      and sts == [('FAILED: request worker ended without a result', False),
                  ('FAILED: privacy: the response echoed the declared User-Agent; neither body nor headers saved', False)])
    srv.shutdown()
    # ---- part 3: plan2 feasibility == what capture() completes (virtual clock, instant responses) ----
    vc = VClock()
    real_time = cap.time

    class T:
        monotonic = staticmethod(vc.monotonic)
        sleep = staticmethod(vc.sleep)

    def vfetch(url, ua, c, deadline):
        vc.t += 0.05
        return 200, url, b'{"cik":"1"}', None, True, {}
    cap.time, cap.fetch = T, vfetch
    agree, n_cases, refused = True, 0, True
    for n in (1, 2, 3, 8, 12, 19):
        need = 1.2 * (n - 1) + 20.0
        for secs in (need - 0.5, need + 0.5):            # away from the exact boundary, where clock rounding decides
            res = {'reads': 19, 'total_bytes': 4 * 10 ** 6, 'seconds': secs}
            planned = pm.budget_problem(n, res, 1) is None
            rdir = os.path.join(work, 'vclock-%d-%.2f' % (n, secs))
            st = cap.capture([{'id': 'p%d' % i, 'url': 'https://data.sec.gov/submissions/CIK%010d.json' % i} for i in range(n)], rdir,
                             {'reads': 19, 'total_bytes': 4 * 10 ** 6, 'body_bytes': 600000, 'seconds': secs}, UA)
            completes = st['reason'] == 'COMPLETED' and st['reads'] == n
            # planned implies the capture completes; with two or more requests the converse holds too (one request needs no check)
            agree = agree and planned == (secs >= need) and (not planned or completes) and (n == 1 or completes == planned)
            n_cases += 1
            if not planned:                                  # the real CLI refuses an infeasible plan2 before any request
                p2p = os.path.join(work, 'plan2-infeasible-%d-%.2f.json' % (n, secs))
                open(p2p, 'w').write(json.dumps({'status': 'PHASE2_PLAN_READY', 'limits': dict(res, body_bytes=600000),
                                                 'requests': [{'id': 'p%d' % i, 'method': 'GET',
                                                               'url': 'https://data.sec.gov/submissions/CIK%010d.json' % i} for i in range(n)]}))
                fk = FakeSEC({})
                rc = run_cli(['phase2', '--plan2', p2p, '--phase1-run-dir', ok['p1'], '--run-dir', rdir + '-cli'], fk)
                refused = refused and rc == 2 and not fk.calls and not os.path.exists(rdir + '-cli')
                cap.time, cap.fetch = T, vfetch
    cap.time, cap.fetch = real_time, real_fetch
    C('plan2_feasibility_matches_capture_rule', agree and refused and n_cases == 12)
    # ---- part 4: the runner on temporary data roots (capture in-process against the fake SEC, p008m.py for real) ----

    def runner_root(name, wname='tz_ambiguous'):
        w, routes = world_routes(wname)
        root, cfg, _ = tp.setup(work, name, w, frozen_cfg, plan_bytes, {'phase1_missing': True})
        m = os.path.join(root, runner.S8, runner.VDIR)
        assert os.path.join(root, cfg['plan']['path']) == os.path.join(m, runner.PLAN)
        open(os.path.join(m, runner.INPUTS), 'w').write(json.dumps(cfg, indent=2) + '\n')
        shutil.copy(os.path.join(pdir, 'p008m.py'), os.path.join(m, 'p008m.py'))
        for t in ('capture_008m.py', 'run_008m_v14.py'):
            shutil.copy(os.path.join(cdir, t), os.path.join(m, t))
        write_list(m, sorted(runner.REQUIRED))
        return {'w': w, 'routes': routes, 'root': root, 'cfg': cfg, 'm': m}

    def write_list(m, names, extra_line=None):
        txt = ''.join('%s  %s\n' % (sha_file(os.path.join(m, n)), n) for n in names) + (extra_line or '')
        open(os.path.join(m, runner.LIST), 'w').write(txt)

    class StandIn:
        """The runner's `run`: capture steps in-process against the fake SEC, p008m.py steps as real subprocesses."""
        def __init__(self, R, faults1=None, p1_ua=UA, p1_preflight=None, p2_preflight=None, crash_at=None):
            self.R, self.faults1, self.p1_ua, self.p1_preflight, self.p2_preflight, self.crash_at = R, faults1, p1_ua, p1_preflight, p2_preflight, crash_at
            self.calls = []

        def __call__(self, argv, **kw):
            step = argv[4]
            self.calls.append(step)
            if step == self.crash_at:
                raise RuntimeError('stand-in crash at %s' % step)
            if os.path.basename(argv[3]) == 'capture_008m.py':
                if step == 'phase1':
                    rc = run_cli(argv[4:], FakeSEC(self.R['routes'], self.faults1), self.p1_ua, self.p1_preflight)
                else:
                    routes2 = phase2_routes(self.R['w'], argv[argv.index('--plan2') + 1])
                    rc = run_cli(argv[4:], FakeSEC(routes2), UA, self.p2_preflight)
                return types.SimpleNamespace(returncode=rc)
            r = subprocess.run(argv, capture_output=True, text=True, timeout=900)
            return types.SimpleNamespace(returncode=r.returncode)

    def go(R, si):
        try:
            return runner.pipeline(R['root'], si)
        except BaseException as e:                       # a runner that escapes its own handler is a failed check, not a harness crash
            return 'raised', {'error': type(e).__name__}

    def record_of(R):
        p = os.path.join(R['m'], runner.RECORD)
        return json.load(open(p)) if os.path.isfile(p) else None

    def listed_ok(R, rec):
        """The record lists every file under the run and output directories that exist, with its sha256, and nothing else."""
        want = {}
        for rel in (R['cfg']['phase1_run_dir'], R['cfg']['phase2_run_dir'], os.path.join(runner.S8, runner.VDIR, 'plan2-out-001'),
                    os.path.join(runner.S8, runner.VDIR, 'metadata-out-001')):
            for d, _, fs in os.walk(os.path.join(R['root'], rel)):
                for f in fs:
                    p = os.path.join(d, f)
                    want[os.path.relpath(p, R['root'])] = sha_file(p)
        return rec is not None and rec['files_sha256'] == want and bool(want)

    def tools_ok(R, rec):
        return (rec is not None and rec['tools_sha256'] == {t: sha_file(os.path.join(R['m'], t)) for t in runner.TOOLS}
                and rec['sha256_list'] == sha_file(os.path.join(R['m'], runner.LIST)) and rec['user_agent_declared'] is True)

    # R1: the full path
    R = runner_root('runner_full')
    si = StandIn(R)
    rc, summ = go(R, si)
    rec = record_of(R)
    mp = os.path.join(R['m'], 'metadata-out-001', 'metadata-008M.json')
    meta = json.load(open(mp)) if os.path.isfile(mp) else {}
    recp = os.path.join(R['m'], runner.RECORD)
    notes['runner_full'] = {'exit': rc, 'stopped_at': summ.get('stopped_at'), 'calls': si.calls, 'metadata_status': meta.get('status')}
    C('runner_full_path_writes_one_complete_record', rc == 0 and si.calls == ['phase1', 'plan2', 'phase2', 'metadata']
      and summ.get('stopped_at') == 'metadata' and meta.get('status') == 'METADATA_ACCEPTED_ASSUMED_LAG_SCREEN_ONLY'
      and rec is not None and rec['stopped_at'] == 'metadata' and rec['metadata_status'] == meta.get('status')
      and rec['metadata_results_canonical_sha256'] == meta.get('results_canonical_sha256') and listed_ok(R, rec) and tools_ok(R, rec)
      and summ.get('capture_record_sha256') == sha_file(recp) and not on_disk(R['root'], NEEDLES)
      and UA.lower() not in json.dumps(summ).lower())
    # R3 (on the R1 root): a second call refuses before any step; write_record never overwrites
    si2 = StandIn(R)
    before = sha_file(recp)
    rc2, summ2 = go(R, si2)
    try:
        runner.write_record(R['root'], R['m'], R['cfg'], os.path.join(R['m'], 'metadata-out-001'), os.path.join(R['m'], 'plan2-out-001'), 'again')
        overwrite = 'written'
    except FileExistsError:
        overwrite = 'refused'
    C('runner_refuses_a_second_run_and_never_overwrites_the_record', rc2 == 2 and summ2.get('result') == 'NOT_RUN' and si2.calls == []
      and 'capture record already exists' in summ2.get('why', '') and overwrite == 'refused' and sha_file(recp) == before)
    # R2: Phase 1 completes, the Phase-2 TLS preflight fails: the record is written (F5)
    R = runner_root('runner_phase2_refusal')
    si = StandIn(R, p2_preflight='proxy refused the CONNECT: 403 host is not on the allow list')
    rc, summ = go(R, si)
    rec = record_of(R)
    notes['runner_phase2_refusal'] = {'exit': rc, 'stopped_at': summ.get('stopped_at'), 'calls': si.calls}
    C('runner_phase2_refusal_writes_the_record', rc == 3 and si.calls == ['phase1', 'plan2', 'phase2']
      and summ.get('stopped_at') == 'phase2 refused (exit 3)' and rec is not None and rec['stopped_at'] == 'phase2 refused (exit 3)'
      and rec['metadata_status'] is None and rec['metadata_results_canonical_sha256'] is None and listed_ok(R, rec) and tools_ok(R, rec)
      and any(k.endswith('phase1-run-001/receipts.ndjson') for k in rec['files_sha256'])
      and any(k.endswith('plan2-out-001/phase2-request-plan-008M.json') for k in rec['files_sha256'])
      and not os.path.exists(os.path.join(R['root'], R['cfg']['phase2_run_dir'])) and not os.path.exists(os.path.join(R['m'], 'metadata-out-001')))
    # R6: Phase 1 fails after its first GET (redirect): the stage gates, the record is written and the runner exits 1
    R = runner_root('runner_phase1_failure')
    si = StandIn(R, faults1={0: 'redirect'})
    rc, summ = go(R, si)
    rec = record_of(R)
    notes['runner_phase1_failure'] = {'exit': rc, 'stopped_at': summ.get('stopped_at'), 'calls': si.calls, 'metadata_status': summ.get('metadata_status')}
    C('runner_gated_stage_writes_record_and_exits_1', rc == 1 and si.calls == ['phase1', 'plan2', 'metadata']
      and summ.get('metadata_status', '').startswith('DATA_GATE') and rec is not None and rec['stopped_at'] == 'metadata'
      and rec['metadata_status'] == summ.get('metadata_status') and listed_ok(R, rec) and tools_ok(R, rec))
    # R7: a step crashes after Phase 1: the record is still written
    R = runner_root('runner_crash')
    si = StandIn(R, crash_at='plan2')
    rc, summ = go(R, si)
    rec = record_of(R)
    C('runner_crash_in_a_step_still_writes_the_record', rc == 1 and si.calls == ['phase1', 'plan2']
      and summ.get('stopped_at') == 'runner error: RuntimeError' and rec is not None and rec['stopped_at'] == 'runner error: RuntimeError'
      and listed_ok(R, rec) and tools_ok(R, rec) and not any('plan2-out-001' in k for k in rec['files_sha256']))
    # R8: an existing run or output directory (an earlier, unrecorded run) refuses before any step
    Ra = runner_root('runner_existing_run_dir')
    os.makedirs(os.path.join(Ra['root'], Ra['cfg']['phase1_run_dir']))
    sia = StandIn(Ra)
    rca, sa = go(Ra, sia)
    Rb = runner_root('runner_existing_output_dir')
    os.makedirs(os.path.join(Rb['m'], 'plan2-out-001'))
    sib = StandIn(Rb)
    rcb, sb = go(Rb, sib)
    C('runner_refuses_existing_run_or_output_dirs', rca == 2 and rcb == 2 and sia.calls == [] and sib.calls == []
      and 'already exists' in sa.get('why', '') and 'already exists' in sb.get('why', '') and record_of(Ra) is None and record_of(Rb) is None)
    # R5: Phase 1 refuses before writing anything (invalid User-Agent; TLS preflight failure): no record, nothing written
    nothing = True
    for nm, kw in (('runner_phase1_bad_ua', {'p1_ua': 'Synthetic Tester <synthetic.tester@example.invalid>'}),
                   ('runner_phase1_preflight', {'p1_preflight': 'proxy refused the CONNECT: 403 host is not on the allow list'})):
        R = runner_root(nm)
        si = StandIn(R, **kw)
        rc, summ = go(R, si)
        nothing = (nothing and rc in (2, 3) and summ == {'stage': 'phase1', 'result': 'NOT_RUN', 'exit': rc} and si.calls == ['phase1']
                   and record_of(R) is None and not os.path.exists(os.path.join(R['root'], R['cfg']['phase1_run_dir'])))
    C('runner_phase1_refusal_leaves_no_record', nothing)
    # R4: the frozen-list check (F6): nothing runs and nothing is written unless every listed file matches and the list pins the
    # tools, the inputs and the plan
    cases = {}
    R = runner_root('runner_list_tool_changed')
    open(os.path.join(R['m'], 'capture_008m.py'), 'ab').write(b'\n# changed after the list was written\n')
    cases['tool_changed'] = (R, 'capture_008m.py missing or differs from the frozen list')
    R = runner_root('runner_list_inputs_changed')
    open(os.path.join(R['m'], runner.INPUTS), 'ab').write(b'\n')
    cases['inputs_changed'] = (R, runner.INPUTS + ' missing or differs from the frozen list')
    R = runner_root('runner_list_unpinned_runner')
    write_list(R['m'], sorted(set(runner.REQUIRED) - {'run_008m_v14.py'}))
    cases['runner_not_pinned'] = (R, 'the list does not pin run_008m_v14.py')
    R = runner_root('runner_list_unpinned_plan')
    write_list(R['m'], sorted(set(runner.REQUIRED) - {runner.PLAN}))
    cases['plan_not_pinned'] = (R, 'the list does not pin ' + runner.PLAN)
    R = runner_root('runner_list_malformed')
    write_list(R['m'], sorted(runner.REQUIRED), extra_line='not a list line\n')
    cases['malformed_line'] = (R, 'malformed list line')
    R = runner_root('runner_list_missing')
    os.rename(os.path.join(R['m'], runner.LIST), os.path.join(R['root'], 'moved-list'))
    cases['list_missing'] = (R, runner.LIST + ' missing')
    list_ok = {}
    for k, (R, why) in cases.items():
        si = StandIn(R)
        rc, summ = go(R, si)
        list_ok[k] = (rc == 2 and summ.get('result') == 'NOT_RUN' and why in summ.get('why', '') and si.calls == [] and record_of(R) is None
                      and not os.path.exists(os.path.join(R['root'], R['cfg']['phase1_run_dir'])))
    notes['runner_list_cases'] = list_ok
    C('runner_list_check_refuses_before_any_step', all(list_ok.values()) and len(list_ok) == 6)
    cap.fetch, cap.preflight = real_fetch, real_preflight
    src = open(os.path.join(cdir, 'capture_008m.py'), 'rb').read()
    res = {'what': 'capture_008m.py v1.3 and run_008m_v14.py offline tests (fake SEC, local real fetch, virtual clock, runner on '
                   'temporary roots; frozen p008m.py v1.4)',
           'all_pass': all(checks.values()), 'checks': checks, 'notes': notes,
           'capture_sha256': hashlib.sha256(src).hexdigest(), 'runner_sha256': sha_file(os.path.join(cdir, 'run_008m_v14.py')),
           'p008m_sha256': sha_file(code),
           'runtime': {'python': platform.python_version(), 'system': platform.system(), 'machine': platform.machine()}}
    open(out, 'w').write(json.dumps(res, indent=2, sort_keys=True) + '\n')
    print(json.dumps({'all_pass': res['all_pass'], 'failed': [k for k, v in checks.items() if not v]}))


if __name__ == '__main__':
    main()
