"""Feasibility probe 011-P1: which JitoSOL/SOL pools exist and how far back does free hourly history go? (no prices kept)

Sends at most 6 public GET requests to the keyless GeckoTerminal API (api.geckoterminal.com), 15 s apart:
  1. the JitoSOL token's pool list (GeckoTerminal's own top-20 order)
  2-4. for each of the first 3 eligible pools: 3 hourly candles ending at 2026-06-15T02:00Z
  5. for the first eligible pool: 3 hourly candles ending at 2026-05-25T00:00Z (expected outside the free 6 months)
  6. for the first eligible pool: 3 hourly candles ending at 2026-11-14T00:00Z (the planned window end)
A pool is eligible when its two tokens are JitoSOL and wrapped SOL and it was created on or before 2026-06-01.

What is kept: HTTP status, content type, byte count; for the pool list only identifiers (pool address, name, DEX id,
base and quote token addresses, creation time); for candles only the candle count, the candle start times and one
true/false flag saying whether every close lies in [1.0, 2.0] SOL per JitoSOL (the expected orientation; the stake
pool ratio is about 1.2-1.3). No price, volume, liquidity or other value is stored or printed, so nothing written
is outcome data. No account, key, cookie or personal data is sent. The User-Agent names no person.

Usage (Python 3.9+, standard library only):
  python3 -B -I probe_jitosol_pools_011.py OUT.json
OUT.json must not exist yet; the same summary is printed.
"""
import datetime
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

UA = 'sol-research-probe-011/0.1 (public market data; no account)'
BASE = 'https://api.geckoterminal.com/api/v2'
JITOSOL = 'J1toso1uCk3RLmjorhTtrVwY9HJ7X8V9yYac6Y7kGCPn'
WSOL = 'So11111111111111111111111111111111111111112'
CREATED_BY = '2026-06-01T00:00:00Z'
SPACING_S = 15.0
MAX_POOLS = 3
ENDS = (('window_start', '2026-06-15T02:00:00Z'), ('older_than_6_months', '2026-05-25T00:00:00Z'),
        ('window_end', '2026-11-14T00:00:00Z'))


def ts(iso):
    return int(datetime.datetime.strptime(iso, '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=datetime.timezone.utc).timestamp())


def iso(t):
    return datetime.datetime.fromtimestamp(int(t), datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def fetch(url):
    opener = urllib.request.build_opener(NoRedirect)
    req = urllib.request.Request(url, headers={'User-Agent': UA, 'Accept': 'application/json'})
    try:
        with opener.open(req, timeout=20) as r:
            return r.status, r.headers.get('Content-Type', ''), r.read(5_000_000), None
    except urllib.error.HTTPError as e:
        return e.code, e.headers.get('Content-Type', '') if e.headers else '', b'', None
    except Exception as e:  # network errors: record the class name only
        return None, '', b'', type(e).__name__


def addr(rel, key):
    """Token address from a relationships block ('solana_<address>' ids); identifiers only."""
    try:
        v = rel[key]['data']['id']
    except (KeyError, TypeError):
        return None
    return v.split('_', 1)[1] if isinstance(v, str) and '_' in v else v


def pools_summary(obj):
    rows = obj.get('data') if isinstance(obj, dict) else None
    out = []
    for p in rows if isinstance(rows, list) else []:
        if not isinstance(p, dict):
            continue
        a = p.get('attributes') if isinstance(p.get('attributes'), dict) else {}
        rel = p.get('relationships') if isinstance(p.get('relationships'), dict) else {}
        dex = addr(rel, 'dex')
        out.append({'address': a.get('address') if isinstance(a.get('address'), str) else None,
                    'name': a.get('name')[:60] if isinstance(a.get('name'), str) else None,
                    'pool_created_at': a.get('pool_created_at') if isinstance(a.get('pool_created_at'), str) else None,
                    'dex': dex, 'base': addr(rel, 'base_token'), 'quote': addr(rel, 'quote_token')})
    return out


def created_ok(s):
    if not isinstance(s, str):
        return False
    try:
        t = datetime.datetime.fromisoformat(s.replace('Z', '+00:00'))
    except ValueError:
        return False
    if t.tzinfo is None:
        return False
    return t <= datetime.datetime(2026, 6, 1, tzinfo=datetime.timezone.utc)


def eligible(p):
    return (p['address'] and {p['base'], p['quote']} == {JITOSOL, WSOL} and created_ok(p['pool_created_at']))


def candles_summary(obj):
    """Count, start times and one orientation flag; never a price or volume."""
    try:
        rows = obj['data']['attributes']['ohlcv_list']
    except (KeyError, TypeError):
        return {'ohlcv_list': 'absent'}
    if not isinstance(rows, list):
        return {'ohlcv_list': 'not a list'}
    starts, flag = [], True
    for r in rows:
        if not (isinstance(r, list) and len(r) >= 5 and isinstance(r[0], (int, float))):
            flag = None
            continue
        starts.append(iso(r[0]))
        c = r[4]
        try:
            c = float(c)
        except (TypeError, ValueError):
            c = None
        if flag is not None and (c is None or not 1.0 <= c <= 2.0):
            flag = False
    meta = obj.get('meta') if isinstance(obj, dict) else None
    mb = mq = None
    if isinstance(meta, dict):
        mb = meta.get('base', {}).get('address') if isinstance(meta.get('base'), dict) else None
        mq = meta.get('quote', {}).get('address') if isinstance(meta.get('quote'), dict) else None
    return {'candles': len(rows), 'starts': sorted(starts), 'closes_in_1_2': flag if rows else None,
            'meta_base': mb, 'meta_quote': mq}


def ohlcv_url(pool, end_iso):
    q = urllib.parse.urlencode({'aggregate': 1, 'before_timestamp': ts(end_iso), 'limit': 3,
                                'currency': 'token', 'token': JITOSOL})
    return '%s/networks/solana/pools/%s/ohlcv/hour?%s' % (BASE, pool, q)


def main(argv):
    if len(argv) != 2:
        print(__doc__)
        return 2
    out_path = argv[1]
    if os.path.exists(out_path):
        print('refusing: %s exists' % out_path)
        return 2
    res = {'probe': '011-P1', 'what': 'identifiers, statuses and candle times only; no prices, volumes or liquidity kept',
           'ua': UA, 'eligibility': 'tokens {JitoSOL, wSOL}, created <= %s, first %d in GeckoTerminal order' % (CREATED_BY, MAX_POOLS),
           'requests': []}
    plan = [('pool_list', '%s/networks/solana/tokens/%s/pools?page=1' % (BASE, JITOSOL), None)]
    sent = 0
    while plan:
        tag, url, pool = plan.pop(0)
        if sent:
            time.sleep(SPACING_S)
        sent += 1
        status, ctype, body, err = fetch(url)
        row = {'tag': tag, 'url': url, 'status': status, 'content_type': ctype.split(';')[0], 'bytes': len(body), 'error': err}
        obj = None
        if status == 200 and body:
            try:
                obj = json.loads(body)
            except ValueError:
                row['json'] = 'not JSON'
        del body
        if tag == 'pool_list':
            pools = pools_summary(obj) if obj is not None else []
            row['pools'] = pools
            sel = [p['address'] for p in pools if eligible(p)][:MAX_POOLS]
            res['selected_pools'] = sel
            for i, p in enumerate(sel):
                plan.append(('pool%d_%s' % (i + 1, ENDS[0][0]), ohlcv_url(p, ENDS[0][1]), p))
            if sel:
                for name, end in ENDS[1:]:
                    plan.append(('pool1_%s' % name, ohlcv_url(sel[0], end), sel[0]))
        else:
            row['pool'] = pool
            if obj is not None:
                row.update(candles_summary(obj))
        obj = None
        res['requests'].append(row)
    with open(out_path, 'x') as f:
        json.dump(res, f, indent=1, sort_keys=True)
    print(json.dumps(res, indent=1, sort_keys=True))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
