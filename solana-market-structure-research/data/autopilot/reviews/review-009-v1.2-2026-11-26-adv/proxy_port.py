"""Which TCP address does urllib connect to for an https:// request through a proxy given without a port, and which one does
the frozen _preflight() use? socket.create_connection is replaced by a recorder that raises at once, so nothing is sent
anywhere (no DNS, no connection). usage: python3 -B -I proxy_port.py OUT.json"""
import importlib.util, json, os, socket, sys, urllib.request
spec = importlib.util.spec_from_file_location('cap', '/home/claude/work/review009v12/copy/capture_009.py')
cap = importlib.util.module_from_spec(spec); spec.loader.exec_module(cap)
seen = []


def rec(addr, *a, **k):
    seen.append(addr)
    raise OSError('recorder: no connection made')


socket.create_connection = rec
import http.client
http.client.socket.create_connection = rec
out = {}
for k in list(os.environ):
    if k.lower().endswith('_proxy'):
        os.environ.pop(k)
for px in ('http://proxy.invalid', 'proxy.invalid', 'http://proxy.invalid:3128'):
    os.environ['HTTPS_PROXY'] = px
    seen.clear()
    try:
        urllib.request.build_opener().open('https://kobe.mainnet.jito.network/api/v1/jitosol_sol_ratio', timeout=1)
    except Exception as e:
        pass
    url_addr = list(seen)
    seen.clear()
    cap.socket.create_connection = rec
    pf = cap._preflight('kobe.mainnet.jito.network', timeout=1)
    out[px] = {'urllib_connects_to': url_addr, 'preflight_connects_to': list(seen), 'preflight_result': pf}
    print(px, json.dumps(out[px]))
json.dump(out, open(sys.argv[1], 'x'), indent=1)
