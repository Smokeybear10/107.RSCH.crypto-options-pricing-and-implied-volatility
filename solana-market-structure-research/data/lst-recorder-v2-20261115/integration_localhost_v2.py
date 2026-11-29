#!/usr/bin/env python3
"""Real-clock, real-urllib integration check of LST recorder v2 against a local mock HTTP server (no external network).

usage: python3 -I integration_localhost_v2.py <scratch_dir> [--out results.json]
Runs the unmodified RealClock and RealFetcher path on a compressed schedule against 127.0.0.1: one clean run (expects
COMPLETED and a verifier PASS) and one run whose 6th request gets HTTP 429 (expects an immediate HTTP_429 stop, no retry).
"""
import json, os, sys, threading, time, datetime, email.utils
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lst_recorder_v2 as R  # noqa: E402
import verify_run_v2 as V  # noqa: E402

STATE = {'n': 0, 'fail_at': None, 't0': time.time()}


class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass

    def _send(self, code, obj):
        b = json.dumps(obj).encode()
        self.send_response(code); self.send_header('content-type', 'application/json'); self.send_header('content-length', str(len(b)))
        self.send_header('date', email.utils.format_datetime(datetime.datetime.now(datetime.timezone.utc), usegmt=True)); self.end_headers(); self.wfile.write(b)

    def handle_one(self, body):
        STATE['n'] += 1
        if STATE['fail_at'] == STATE['n']: return self._send(429, {'error': 'rate limited'})
        slot = 280000000 + int((time.time() - STATE['t0']) * 2.5)
        if self.path.startswith('/rpc'):
            m = json.loads(body)['method']
            if m == 'getMultipleAccounts': return self._send(200, {'jsonrpc': '2.0', 'id': 1, 'result': {'context': {'slot': slot}, 'value': [{'lamports': 1}] * 9}})
            if m == 'getEpochInfo': return self._send(200, {'jsonrpc': '2.0', 'id': 1, 'result': {'epoch': 880, 'absoluteSlot': slot}})
            return self._send(200, {'jsonrpc': '2.0', 'id': 1, 'result': 1794762000})
        if self.path.startswith('/jup'): return self._send(200, {'outAmount': '1000', 'contextSlot': slot})
        if self.path.startswith('/cb'): return self._send(200, {'price': '0', 'time': '2026-11-15T17:00:00Z'})
        return self._send(200, {'data': []})

    def do_GET(self): self.handle_one(None)

    def do_POST(self): self.handle_one(self.rfile.read(int(self.headers.get('content-length', 0))))


def cfg_for(port):
    c = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'pilot-dq-001.config.json')))
    b = 'http://127.0.0.1:%d' % port
    c['endpoints'] = {'rpc': b + '/rpc', 'jup': b + '/jup', 'cb': b + '/cb', 'gt': b + '/gt'}
    c['wall_cap_s'] = 40; c['checkpoint_every_s'] = 5
    c['spacing_ms'] = {'global': 101, 'rpc': 101, 'cb': 101, 'jup': 301, 'gt': 401}
    c['series'] = [
        {'name': 'state', 'offset_s': 0.5, 'period_s': 12, 'count': 3, 'tolerance_s': 2, 'leg_deadline_s': 3, 'requests': ['state_gma', 'state_epoch']},
        {'name': 'quotes', 'offset_s': 2, 'period_s': 15, 'count': 2, 'tolerance_s': 3, 'leg_deadline_s': 9, 'requests': c['series'][1]['requests']},
        {'name': 'dex', 'offset_s': 6, 'period_s': 60, 'count': 1, 'tolerance_s': 3, 'leg_deadline_s': 6, 'requests': ['gt:0', 'gt:1', 'gt:2', 'gt:3', 'gt:4']},
        {'name': 'clock', 'offset_s': 25, 'period_s': 60, 'count': 1, 'tolerance_s': 3, 'requests': ['clock_blocktime']}]
    c['guards'].update({'slot_rate_min_interval_s': 10})
    return c


def main():
    scratch = sys.argv[1]; os.makedirs(scratch, exist_ok=True)
    out_fn = sys.argv[sys.argv.index('--out') + 1] if '--out' in sys.argv else None
    os.environ['NO_PROXY'] = os.environ['no_proxy'] = '127.0.0.1,localhost'
    srv = ThreadingHTTPServer(('127.0.0.1', 0), H); port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    res = {}
    for name, fail_at, expect in (('clean', None, 'COMPLETED'), ('http429', 6, 'HTTP_429')):
        STATE.update(n=0, fail_at=fail_at, t0=time.time())
        study = os.path.join(scratch, name); os.makedirs(study, exist_ok=True)
        t = time.time(); reason = R.Recorder(cfg_for(port), study, 'run').run(); el = time.time() - t
        rep = V.verify(os.path.join(study, 'runs', 'run'))
        ok = reason == expect and (rep['verdict'].startswith('DATA-QUALITY PASS') if name == 'clean' else (rep['run']['reads'] == 6 and STATE['n'] == 6))
        res[name] = {'pass': ok, 'reason': reason, 'verdict': rep['verdict'], 'reads': rep['run']['reads'], 'server_requests': STATE['n'], 'elapsed_s': round(el, 1),
                     'min_gap_global_ms': rep['run']['min_gap_global_ms'], 'min_gap_by_stream_ms': rep['run']['min_gap_by_stream_ms'], 'checks': rep['checks']}
    srv.shutdown()
    out = {'what': 'real-clock, real-urllib integration check against a 127.0.0.1 mock server (no external network)', 'python': sys.version.split()[0],
           'results': res, 'all_pass': all(v['pass'] for v in res.values())}
    txt = json.dumps(out, indent=1, sort_keys=True)
    if out_fn: open(out_fn, 'w').write(txt + '\n')
    print(json.dumps({k: (v['pass'], v['reason'], v['reads'], v['elapsed_s']) for k, v in res.items()}))


if __name__ == '__main__':
    main()
