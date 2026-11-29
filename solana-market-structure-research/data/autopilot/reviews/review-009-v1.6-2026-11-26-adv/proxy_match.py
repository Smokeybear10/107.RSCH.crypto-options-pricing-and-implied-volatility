"""Does capture_009._proxy_for() (the TLS preflight's proxy choice) match the proxy urllib actually uses for the capture's HTTPS
requests? For each environment below, a child process (python -I, no network) builds the capture's own opener
(urllib.request.build_opener(_NoRedirect)), runs its ProxyHandler on a Request for each host and records the host:port urllib
would connect to, then compares with _proxy_for(host) (port 443 when none is given, as the preflight uses). No request is sent.
usage: python3 -B -I proxy_match.py OUT.json"""
import json, os, subprocess, sys
CAP = '/home/claude/work/review009v16/copy/capture_009.py'
CHILD = r'''
import importlib.util, json, sys, urllib.request
spec = importlib.util.spec_from_file_location('cap', sys.argv[1]); cap = importlib.util.module_from_spec(spec); spec.loader.exec_module(cap)
hosts = ['kobe.mainnet.jito.network', 'data.binance.vision', 'fred.stlouisfed.org', 'api.exchange.fairx.net']
res = {}
for h in hosts:
    opener = urllib.request.build_opener(cap._NoRedirect)
    ph = [x for x in opener.handlers if isinstance(x, urllib.request.ProxyHandler)]
    req = urllib.request.Request('https://%s/x' % h)
    for p in ph:
        if hasattr(p, 'https_open'):
            p.https_open(req)
    used = req.host if req._tunnel_host else None          # urllib connects to req.host (the proxy) when tunnelling
    if used is not None and ':' not in used.rsplit(']', 1)[-1]:
        used = used + ':443'                                   # http.client.HTTPSConnection default port
    u = cap._proxy_for(h)
    pre = None if u is None else '%s:%s' % (u.hostname, u.port or 443)
    res[h] = {'urllib': used, 'preflight': pre, 'match': (used or '').lower() == (pre or '')}
print(json.dumps(res))
'''
ENVS = {
    'none': {},
    'https_proxy_with_port': {'https_proxy': 'http://proxy.example:3128'},
    'HTTPS_PROXY_upper_only': {'HTTPS_PROXY': 'http://proxy.example:3128'},
    'schemeless_no_port': {'https_proxy': 'proxy.example'},
    'https_scheme_proxy': {'https_proxy': 'https://proxy.example'},
    'user_only': {'https_proxy': 'http://u@proxy.example:8080'},
    'no_proxy_suffix': {'https_proxy': 'http://proxy.example:3128', 'no_proxy': '.binance.vision,fred.stlouisfed.org'},
    'no_proxy_star': {'https_proxy': 'http://proxy.example:3128', 'no_proxy': '*'},
    'no_proxy_upper': {'https_proxy': 'http://proxy.example:3128', 'NO_PROXY': 'jito.network'},
    'http_proxy_only': {'http_proxy': 'http://proxy.example:3128'},
    'all_proxy_only': {'all_proxy': 'http://proxy.example:3128'},
    'ipv6_proxy': {'https_proxy': 'http://[::1]:3128'},
    'trailing_slash': {'https_proxy': 'http://proxy.example:3128/'},
}
out = {}
for name, env in ENVS.items():
    e = {k: v for k, v in os.environ.items() if 'proxy' not in k.lower()}
    e.update(env)
    r = subprocess.run([sys.executable, '-I', '-c', CHILD, CAP], env=e, capture_output=True, text=True, timeout=60)
    try:
        out[name] = json.loads(r.stdout)
    except ValueError:
        out[name] = {'error': r.stderr[-300:]}
    print(name, json.dumps(out[name]), flush=True)
out['all_match'] = all(v.get('match') for k, d in out.items() if isinstance(d, dict) for v in d.values() if isinstance(v, dict))
print('all_match', out['all_match'])
json.dump(out, open(sys.argv[1], 'x'), indent=1)
