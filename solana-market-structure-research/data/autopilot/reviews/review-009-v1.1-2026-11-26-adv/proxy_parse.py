"""How capture_009._preflight and urllib pick a proxy (parsing only; no connection is opened)."""
import json, sys, urllib.parse, urllib.request
rows = []
for px in ('http://proxy.example:3128', 'proxy.example:3128', 'http://user:pw@proxy.example:8080', 'https://proxy.example:443'):
    u = urllib.parse.urlparse(px)
    pre = {'host': u.hostname, 'port': u.port or 80}
    try:
        ur = urllib.request._parse_proxy(px)
    except Exception as e:
        ur = repr(e)
    rows.append({'HTTPS_PROXY': px, 'preflight_connects_to': pre, 'urllib_parse_proxy': ur})
# NO_PROXY: urllib bypasses the proxy for listed hosts, the preflight never reads NO_PROXY
import os
os.environ['https_proxy'] = 'http://proxy.example:3128'; os.environ['no_proxy'] = 'fred.stlouisfed.org'
rows.append({'no_proxy=fred.stlouisfed.org': {'urllib_bypasses_proxy_for_fred': bool(urllib.request.proxy_bypass('fred.stlouisfed.org')),
                                              'preflight_reads_no_proxy': False}})
print(json.dumps(rows, indent=1))
