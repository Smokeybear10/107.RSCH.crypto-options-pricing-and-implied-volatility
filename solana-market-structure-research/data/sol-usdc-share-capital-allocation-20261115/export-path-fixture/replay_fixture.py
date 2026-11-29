#!/usr/bin/env python3
"""Protocol-007 export-path fixture: verify a saved body against its recorded sha256, parse it into a canonical
aligned table (header 'date_utc,unix,value,missing'; one row per day; LF line ends; no trailing spaces) and print the
table digest. Synthetic fixture only, not market data. usage: python3 -B -I replay_fixture.py <body.json> <expected sha256>"""
import datetime as dt, hashlib, json, sys
b = open(sys.argv[1], 'rb').read()
assert hashlib.sha256(b).hexdigest() == sys.argv[2], 'body sha256 mismatch'
rows = json.loads(b)
days = {int(r['date']): r['totalCirculating']['peggedUSD'] for r in rows}
t0, t1 = min(days), max(days)
out = ['date_utc,unix,value,missing']
for t in range(t0, t1 + 86400, 86400):
    v = days.get(t)
    out.append('%s,%d,%s,%d' % (dt.datetime.fromtimestamp(t, dt.timezone.utc).strftime('%Y-%m-%d'), t, '' if v is None else repr(float(v)), v is None))
txt = '\n'.join(out) + '\n'
print(json.dumps({'body_bytes': len(b), 'rows': len(out) - 1, 'table_sha256': hashlib.sha256(txt.encode()).hexdigest()}))
