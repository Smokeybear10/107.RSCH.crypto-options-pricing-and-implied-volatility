#!/usr/bin/env python3
"""Offline tests for capture_008m.py v1.2 (no SEC host is ever contacted).

Part 1, fake SEC (fetch and the TLS preflight replaced by an in-memory server), end to end with p008m.py v1.3:
synthetic world -> capture phase1 -> p008m plan2 -> capture phase2 -> p008m metadata. It also covers failure handling (redirect,
server error, body over cap, oversized page-0 total, malformed JSON), the stop rule, real >= 1.1 s spacing, refusal to reuse a run
directory or to run without a valid one-line User-Agent, and that the User-Agent text is never written to disk, even when an
error message contains it.

Part 2, the REAL fetch against a local HTTP server on 127.0.0.1: a redirect is not followed, a body shorter than its
Content-Length and a cut chunked body fail, the byte cap holds, a dripping body is stopped at the phase deadline, the watchdog
stops dripped headers and a dripped chunk-size line by the deadline, a request still connecting at its deadline (a slow connect
stands in for a slow DNS lookup) is never sent, and a response that echoes the User-Agent in a header or in a 403 body is never
written.

Part 3, the shared time rule on a virtual clock: p008m plan2's Phase-2 feasibility equals what capture() can complete.

usage: python -B -I test_capture_008m.py --capture-dir DIR --protocol-dir V13_DIR --work NEW_DIR --out RESULT.json
"""
import contextlib
import hashlib
import http.server
import importlib.util
import io
import json
import os
import platform
import socket
import subprocess
import sys
import threading
import time

UA = 'Synthetic Tester synthetic.tester@example.invalid'


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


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
        body = self.routes[url]
        if len(body) > cap:
            return 200, url, body[:cap], 'body over cap', False, {'content-type': 'application/json'}
        return 200, url, body, None, True, {'content-type': 'application/json'}


GOOD = b'{"hits":{"total":{"value":0,"relation":"eq"},"hits":[]},"timed_out":false}'


class Local(http.server.BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'
    seen = []

    def log_message(self, *a):
        pass

    def do_GET(self):
        Local.seen.append(self.path)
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
            self.send_header('X-Echo', self.headers.get('User-Agent', ''))
            self.end_headers()
            self.wfile.write(GOOD)
        elif self.path == '/echo_403':
            b = ('<html>Forbidden for %s</html>' % self.headers.get('User-Agent', '')).encode()
            self.send_response(403)
            self.send_header('Content-Length', str(len(b)))
            self.end_headers()
            self.wfile.write(b)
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
    tp = load('fixtures_v13', os.path.join(pdir, 'test_p008m.py'))
    pm = load('p008m_v13_rules', os.path.join(pdir, 'p008m.py'))
    frozen_cfg = json.load(open(os.path.join(pdir, tp.INPUTS)))
    plan_bytes = open(os.path.join(pdir, tp.PLAN), 'rb').read()
    plan = json.loads(plan_bytes)
    code = os.path.join(pdir, tp.CODE)
    checks = {}
    real_fetch, real_preflight = cap.fetch, cap.preflight

    def C(k, v):
        checks[k] = bool(v)

    def world_routes(wname, page_mod=None):
        w = tp.world(wname)
        bodies = tp.efts_bodies(w, {})
        if page_mod:
            bodies = page_mod(bodies)
        routes = {plan['phase1']['requests'][n]['url']: b for n, b in enumerate(bodies)}
        return w, routes

    def run_cli(argv, fake, ua=UA):
        cap.fetch, cap.preflight = fake.fetch, (lambda host: None)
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

    def on_disk(root, needles):
        for d, _, fs in os.walk(root):
            for f in fs:
                t = open(os.path.join(d, f), 'rb').read()
                if any(n in t for n in needles):
                    return True
        return False

    def e2e(name, wname, faults1=None, page_mod=None, p2_faults=None):
        w, routes = world_routes(wname, page_mod)
        root, cfg, cpath = tp.setup(work, name, w, frozen_cfg, plan_bytes, {'phase1_missing': True})
        fake1 = FakeSEC(routes, faults1)
        p1 = os.path.join(root, cfg['phase1_run_dir'])
        rc1 = run_cli(['phase1', '--plan', os.path.join(root, cfg['plan']['path']), '--run-dir', p1], fake1)
        r2 = p008m('plan2', root, cpath, os.path.join(work, name, 'plan2-out'))
        res = {'rc1': rc1, 'plan2': r2, 'calls1': len(fake1.calls), 'root': root, 'cfg': cfg, 'p1': p1}
        if r2['status'] == 'PHASE2_PLAN_READY':
            pl = json.load(open(os.path.join(work, name, 'plan2-out', 'phase2-request-plan-008M.json')))
            w['fetch'] = [r['url'].split('CIK')[1][:10] for r in pl['requests']]
            w['calib'] = tp.calibration(w['fetch'], w['calib_per'], w['times'], w.get('calib_start'))
            routes2 = {r['url']: tp.subm_body(w, c, {}) for r, c in zip(pl['requests'], w['fetch'])}
            fake2 = FakeSEC(routes2, p2_faults)
            res['rc2'] = run_cli(['phase2', '--plan2', os.path.join(work, name, 'plan2-out', 'phase2-request-plan-008M.json'),
                                  '--phase1-run-dir', p1, '--run-dir', os.path.join(root, cfg['phase2_run_dir'])], fake2)
            res['calls2'] = len(fake2.calls)
        res['meta'] = p008m('metadata', root, cpath, os.path.join(work, name, 'metadata-out'))
        res['ua_on_disk'] = on_disk(root, [UA.encode(), b'example.invalid', b'Synthetic Tester'])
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
    C('user_agent_never_written', not ok['ua_on_disk'] and not bl['ua_on_disk'] and not eu['ua_on_disk'] and eu['rc1'] == 1
      and eu['plan2']['status'] == 'DATA_GATE_PHASE1_CAPTURE')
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
    rc_exist = run_cli(['phase1', '--plan', os.path.join(ok['root'], ok['cfg']['plan']['path']), '--run-dir', ok['p1']], fake)
    bad_uas = ['Synthetic Tester\nsynthetic.tester@example.invalid', 'Synthetic Tester\rsynthetic.tester@example.invalid',
               ' Synthetic Tester synthetic.tester@example.invalid', 'Synthétic Tester synthetic.tester@example.invalid',
               'SyntheticTester', '']
    rcs = [run_cli(['phase1', '--plan', os.path.join(ok['root'], ok['cfg']['plan']['path']), '--run-dir', os.path.join(work, 'never-%d' % i)], fake, ua)
           for i, ua in enumerate(bad_uas)]
    C('refuses_reused_run_dir_and_invalid_user_agents', rc_exist == 2 and rcs == [2] * len(bad_uas) and not fake.calls
      and not any(os.path.exists(os.path.join(work, 'never-%d' % i)) for i in range(len(bad_uas))))
    C('scrub_removes_user_agent_and_its_words', cap.scrub("ValueError: b'%s' for Synthetic and synthetic.tester@example.invalid" % UA, UA)
      == "ValueError: b'<declared-user-agent>' for <ua> and <ua>" and cap.ua_ok(UA))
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
    needles = [UA.encode(), b'synthetic.tester@example.invalid', b'Synthetic Tester']
    leaks = {}
    for pth in ('/echo_header', '/echo_403'):
        rdir = os.path.join(work, 'run-echo' + pth.replace('/', '-'))
        st_e = cap.capture([{'id': 'e0', 'url': base + pth}], rdir, {'reads': 5, 'total_bytes': 10 ** 6, 'body_bytes': 600000, 'seconds': 10.0}, UA)
        leaks[pth] = (st_e['reason'].startswith('FAILED: privacy'), on_disk(rdir, needles))
    C('real_echoed_user_agent_never_written', leaks == {'/echo_header': (True, False), '/echo_403': (True, False)})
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
    src = open(os.path.join(cdir, 'capture_008m.py'), 'rb').read()
    res = {'what': 'capture_008m.py v1.2 offline tests (fake SEC, local real fetch, virtual clock; frozen p008m.py v1.3)',
           'all_pass': all(checks.values()), 'checks': checks,
           'capture_sha256': hashlib.sha256(src).hexdigest(), 'p008m_sha256': hashlib.sha256(open(code, 'rb').read()).hexdigest(),
           'runtime': {'python': platform.python_version(), 'system': platform.system(), 'machine': platform.machine()}}
    open(out, 'w').write(json.dumps(res, indent=2, sort_keys=True) + '\n')
    print(json.dumps({'all_pass': res['all_pass'], 'failed': [k for k, v in checks.items() if not v]}))


if __name__ == '__main__':
    main()
