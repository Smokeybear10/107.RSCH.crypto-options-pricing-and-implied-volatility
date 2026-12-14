"""Feasibility probe 011-P2 (supersedes 011-P1, which was never run): which JitoSOL/SOL pools qualify, and does free hourly
history reach the window start? It requests NO candle inside the study window (2026-06-15T00:00Z to 2026-11-14T00:00Z).

Sends at most 1 + 2 x (eligible pools, at most 3) + 1 public GETs to the keyless GeckoTerminal API, 15 s apart:
  1. the JitoSOL token's pool list (GET /networks/solana/tokens/<JitoSOL>/pools?page=1, in the order GeckoTerminal returns)
  2. for each selected pool: 3 hourly candles ending at 2026-06-14T23:59:59Z (before the window: does history reach T0?)
  3. for each selected pool: 3 hourly candles ending at 2026-11-14T02:59:59Z (after the window end: candles 00:00-02:00Z)
  4. for the first selected pool: 3 hourly candles ending at 2026-05-25T00:00:00Z (older than the free six months?)
Eligibility, in GeckoTerminal's order, up to 3 pools: the two tokens are JitoSOL and wrapped SOL; created on or before
2026-06-01; a fee tier written in the pool name ("... 0.01%") of at most 0.05%; current reserve_in_usd of at least $1,000,000.

What is kept: HTTP status, content type, byte count; for each listed pool its address, name, DEX id, token addresses,
creation time, the fee parsed from the name, its current reserve_in_usd (liquidity today, December 2026, outside the window)
and whether it is eligible; the attribute key names of the first listed pool; for candles only the count, the candle start
times and one flag saying whether every close lies in [1.0, 2.0] SOL per JitoSOL. No price or volume is stored or printed.
No account, key, cookie or personal data is sent. The User-Agent names no person.

Usage (Python 3.9+, standard library only):
  python3 -B -I probe_jitosol_pools_011_p2.py OUT.json
OUT.json must not exist yet; the same summary is printed.
"""
import datetime
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

UA = 'sol-research-probe-011/0.2 (public market data; no account)'
BASE = 'https://api.geckoterminal.com/api/v2'
JITOSOL = 'J1toso1uCk3RLmjorhTtrVwY9HJ7X8V9yYac6Y7kGCPn'
WSOL = 'So11111111111111111111111111111111111111112'
T0 = 1781481600                     # 2026-06-15T00:00:00Z
T1 = 1794614400                     # 2026-11-14T00:00:00Z
CREATED_BY = datetime.datetime(2026, 6, 1, tzinfo=datetime.timezone.utc)
FEE_MAX_PCT = 0.05
RESERVE_MIN_USD = 1000000.0
SPACING_S = 15.0
MAX_POOLS = 3
BEFORE = T0 - 1                     # 2026-06-14T23:59:59Z: candles 21:00-23:00Z on 2026-06-14
AFTER = T1 + 3 * 3600 - 1           # 2026-11-14T02:59:59Z: candles 00:00-02:00Z on 2026-11-14 (window end is exclusive)
OLD = 1779667200                    # 2026-05-25T00:00:00Z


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


def rel_addr(rel, key):
    try:
        v = rel[key]['data']['id']
    except (KeyError, TypeError):
        return None
    return v.split('_', 1)[1] if isinstance(v, str) and '_' in v else v


def fee_from_name(name):
    """The fee tier written at the end of a pool name, in percent ('JitoSOL / SOL 0.01%' -> 0.01); None if absent."""
    if not isinstance(name, str):
        return None
    m = re.search(r'(\d+(?:\.\d+)?)\s*%\s*$', name.strip())
    return float(m.group(1)) if m else None


def created_ok(s):
    if not isinstance(s, str):
        return False
    try:
        t = datetime.datetime.fromisoformat(s.replace('Z', '+00:00'))
    except ValueError:
        return False
    return t.tzinfo is not None and t <= CREATED_BY


def reserve(a):
    try:
        v = float(a.get('reserve_in_usd'))
    except (TypeError, ValueError):
        return None
    return v if v == v and v not in (float('inf'), float('-inf')) else None


def pools_summary(obj):
    rows = obj.get('data') if isinstance(obj, dict) else None
    out, keys = [], None
    for p in rows if isinstance(rows, list) else []:
        if not isinstance(p, dict):
            continue
        a = p.get('attributes') if isinstance(p.get('attributes'), dict) else {}
        if keys is None:
            keys = sorted(a)[:80]
        rel = p.get('relationships') if isinstance(p.get('relationships'), dict) else {}
        name = a.get('name')[:80] if isinstance(a.get('name'), str) else None
        row = {'address': a.get('address') if isinstance(a.get('address'), str) else None, 'name': name,
               'pool_created_at': a.get('pool_created_at') if isinstance(a.get('pool_created_at'), str) else None,
               'dex': rel_addr(rel, 'dex'), 'base': rel_addr(rel, 'base_token'), 'quote': rel_addr(rel, 'quote_token'),
               'fee_pct_from_name': fee_from_name(name), 'reserve_in_usd_now': reserve(a)}
        why = []
        if not row['address']:
            why.append('no address')
        if {row['base'], row['quote']} != {JITOSOL, WSOL}:
            why.append('not JitoSOL/wSOL')
        if not created_ok(row['pool_created_at']):
            why.append('created after 2026-06-01 or unreadable')
        if row['fee_pct_from_name'] is None:
            why.append('no fee tier in the name')
        elif row['fee_pct_from_name'] > FEE_MAX_PCT:
            why.append('fee above 0.05%')
        if row['reserve_in_usd_now'] is None or row['reserve_in_usd_now'] < RESERVE_MIN_USD:
            why.append('reserve below $1M or unreadable')
        row['eligible'] = not why
        row['ineligible_because'] = why
        out.append(row)
    return out, keys


def candles_summary(obj):
    """Count, start times and one orientation flag; never a price or volume."""
    try:
        rows = obj['data']['attributes']['ohlcv_list']
    except (KeyError, TypeError):
        return {'ohlcv_list': 'absent'}
    if not isinstance(rows, list):
        return {'ohlcv_list': 'not a list'}
    starts, flag, inside = [], True, 0
    for r in rows:
        if not (isinstance(r, list) and len(r) >= 5 and isinstance(r[0], (int, float))):
            flag = None
            continue
        starts.append(iso(r[0]))
        if T0 <= r[0] < T1:
            inside += 1
        try:
            c = float(r[4])
        except (TypeError, ValueError):
            c = None
        if flag is not None and (c is None or not 1.0 <= c <= 2.0):
            flag = False
    meta = obj.get('meta') if isinstance(obj, dict) else None
    mb = mq = None
    if isinstance(meta, dict):
        mb = meta.get('base', {}).get('address') if isinstance(meta.get('base'), dict) else None
        mq = meta.get('quote', {}).get('address') if isinstance(meta.get('quote'), dict) else None
    return {'candles': len(rows), 'starts': sorted(starts), 'candles_inside_window': inside,
            'closes_in_1_2': flag if rows else None, 'meta_base': mb, 'meta_quote': mq}


def ohlcv_url(pool, end):
    q = urllib.parse.urlencode({'aggregate': 1, 'before_timestamp': end, 'limit': 3, 'currency': 'token', 'token': JITOSOL})
    return '%s/networks/solana/pools/%s/ohlcv/hour?%s' % (BASE, pool, q)


def main(argv):
    if len(argv) != 2:
        print(__doc__)
        return 2
    out_path = argv[1]
    if os.path.exists(out_path):
        print('refusing: %s exists' % out_path)
        return 2
    res = {'probe': '011-P2', 'supersedes': '011-P1 (never run)',
           'what': 'pool metadata, statuses and candle times outside the window only; no price or volume kept',
           'ua': UA, 'eligibility': 'tokens {JitoSOL, wSOL}; created <= 2026-06-01; fee tier in the name <= 0.05%%; '
                                    'reserve_in_usd now >= $1,000,000; first %d in the order GeckoTerminal returns' % MAX_POOLS,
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
            pools, keys = pools_summary(obj) if obj is not None else ([], None)
            row['pools'] = pools
            row['first_pool_attribute_keys'] = keys
            sel = [p['address'] for p in pools if p['eligible']][:MAX_POOLS]
            res['selected_pools'] = sel
            res['selected_fees_pct'] = [p['fee_pct_from_name'] for p in pools if p['address'] in sel][:MAX_POOLS]
            for i, p in enumerate(sel):
                plan.append(('pool%d_before_window' % (i + 1), ohlcv_url(p, BEFORE), p))
                plan.append(('pool%d_after_window' % (i + 1), ohlcv_url(p, AFTER), p))
            if sel:
                plan.append(('pool1_older_than_6_months', ohlcv_url(sel[0], OLD), sel[0]))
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
