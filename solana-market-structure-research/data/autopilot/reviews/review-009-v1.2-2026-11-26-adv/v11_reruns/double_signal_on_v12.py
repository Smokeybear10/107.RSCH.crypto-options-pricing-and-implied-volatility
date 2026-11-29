"""The real capture_009.py in a child process, mid Phase 2 (~500 files on disk), receives two signals delta ms apart
(closing a Terminal window can deliver SIGHUP twice: the tty hangup and the shell's own HUP to its jobs; an operator
often presses Ctrl-C twice). No network: a stub HTTP layer answers instantly and blocks on Phase-2 request 400.
usage: python3 -B -I double_signal.py WORK OUT.json"""
import json, os, shutil, signal, subprocess, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import harness as H
T = H.T
work, outp = sys.argv[1], sys.argv[2]
os.makedirs(work)
w = T.base_world('sigbase')
root0, pdir0 = T.build_root(w, work, H.COPY)
RUNNER = r'''
import importlib.util, json, sys, time
sys.dont_write_bytecode = True
cap_path, root, flag = sys.argv[1], sys.argv[2], sys.argv[3]
spec = importlib.util.spec_from_file_location('cap', cap_path); cap = importlib.util.module_from_spec(spec); spec.loader.exec_module(cap)
INS = json.dumps([{"symbol": "SLPZ30", "is_perp": True, "contract_unit": "Solana", "contract_size": "5",
                   "first_trading_session_date": "2025-08-18", "last_trading_session_date": "2030-12-20", "funding_interval_minutes": 60}]).encode()
n = [0]
def http(method, url, body, timeout, max_bytes):
    if 'funding-rate' in url:
        n[0] += 1
        if n[0] == 400:
            open(flag, 'w').write('blocked')
            time.sleep(30)
        return 200, {}, b'[]', None
    if 'instruments' in url:
        return 200, {}, INS, None
    if 'fred' in url:
        return 200, {}, b'observation_date,DGS3MO\n2024-01-02,5.0\n', None
    return 200, {}, b'{"ratios": []}', None
cap.HTTP, cap.PREFLIGHT, cap.SLEEP = http, (lambda h: None), (lambda s: None)
sys.exit(cap.main(['capture_009.py', '--data-root', root]))
'''
rp = os.path.join(work, 'runner.py')
open(rp, 'w').write(RUNNER)
env = {k: v for k, v in os.environ.items() if not k.lower().endswith('_proxy')}
rows = []
for sig in (signal.SIGHUP, signal.SIGINT, signal.SIGTERM):
    for delta_ms in (None, 0, 1, 3, 10, 30):
        for rep in range(3):
            tag = '%s-%s-%d' % (sig.name, delta_ms, rep)
            root = os.path.join(work, 'r-' + tag)
            pd = os.path.join(root, T.STUDY, T.PROTO_NAME)
            shutil.copytree(pdir0, pd)
            flag = os.path.join(work, 'flag-' + tag)
            p = subprocess.Popen([sys.executable, '-B', '-I', rp, os.path.join(pd, 'capture_009.py'), root, flag],
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=env)
            t_end = time.time() + 60
            while not os.path.exists(flag) and time.time() < t_end and p.poll() is None:
                time.sleep(0.01)
            time.sleep(0.2)
            p.send_signal(sig)
            if delta_ms is not None:
                time.sleep(delta_ms / 1000.0)
                p.send_signal(sig)
            try:
                rc = p.wait(timeout=30)
            except subprocess.TimeoutExpired:
                p.kill(); rc = 'killed'
            cd = os.path.join(root, T.STUDY, T.CAPTURE_NAME)
            nfiles = sum(len(fs) for _, _, fs in os.walk(cd))
            rec = os.path.join(cd, 'capture-record-009.json')
            rec_ok = False
            if os.path.isfile(rec):
                try:
                    json.load(open(rec)); rec_ok = True
                except ValueError:
                    rec_ok = False
            st2 = os.path.isfile(os.path.join(cd, 'phase2-run-001', 'STOPPED.json'))
            rows.append({'signal': sig.name, 'second_after_ms': delta_ms, 'rep': rep, 'exit': rc, 'files': nfiles,
                         'record_readable': rec_ok, 'phase2_STOPPED': st2})
            shutil.rmtree(root, ignore_errors=True)
summary = {}
for r in rows:
    k = '%s second=%s' % (r['signal'], r['second_after_ms'])
    s = summary.setdefault(k, {'trials': 0, 'record_and_STOPPED': 0, 'record_missing_or_unreadable': 0, 'STOPPED_missing': 0})
    s['trials'] += 1
    s['record_and_STOPPED'] += r['record_readable'] and r['phase2_STOPPED']
    s['record_missing_or_unreadable'] += not r['record_readable']
    s['STOPPED_missing'] += not r['phase2_STOPPED']
for k, v in summary.items():
    print(k, json.dumps(v))
json.dump({'summary': summary, 'rows': rows}, open(outp, 'x'), indent=1)
shutil.rmtree(work, ignore_errors=True)
