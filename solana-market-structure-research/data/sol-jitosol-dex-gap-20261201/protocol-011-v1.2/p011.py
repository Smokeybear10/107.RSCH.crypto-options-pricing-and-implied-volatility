#!/usr/bin/env python3
"""Protocol 011 v1.2 analysis: JitoSOL DEX price against its stake-pool value (two legs, D and P).

usage: python3 -B -I p011.py analyze --data-root DATA --out NEW_DIR --record-sha256 PIN --list-sha256 LIST_PIN
DATA is the research data folder; the frozen protocol is DATA/sol-jitosol-dex-gap-20261201/protocol-011-v1.2 and the capture is
DATA/sol-jitosol-dex-gap-20261201/capture-011-v1.2. NEW_DIR must not exist. PIN is the capture_record_sha256 pinned in the chat and
in runs.ndjson before this run; LIST_PIN is the sha256 of protocol-011-v1.2.sha256.
Standard library only. Deterministic: the same inputs give the same results_canonical_sha256 (floats in the canonical digest
are rounded to 10 significant digits so a last-digit libm difference between platforms cannot change it).
"""
import base64
import datetime
import hashlib
import json
import math
import os
import platform
import re
import struct
import sys
from bisect import bisect_left, bisect_right

VERSION = 'p011-1.2'
PROTOCOL = '011 v1.2'
STUDY = 'sol-jitosol-dex-gap-20261201'
PROTO_NAME = 'protocol-011-v1.2'
CAPTURE_NAME = 'capture-011-v1.2'
LIST_NAME = 'protocol-011-v1.2.sha256'
INPUTS_NAME = 'protocol-011-v1.2-inputs.json'
PLAN_NAME = 'capture-plan-011.json'
RECORD = 'capture-record-011.json'
CAPTURE_TOOL = 'capture_011.py'
CAPTURE_SHA256 = '9067d78d52b36feacaf1ae7c3b147141c6df96742e04bbcb4d09385c59cd4a44'
UTC = datetime.timezone.utc
HOUR, DAY = 3600, 86400

JITOSOL = 'J1toso1uCk3RLmjorhTtrVwY9HJ7X8V9yYac6Y7kGCPn'
WSOL = 'So11111111111111111111111111111111111111112'
STAKE_POOL = 'Jito4APyf642JPZPx3hGc6WWJ8zPKtRbRs4P815Awbb'
STAKE_POOL_PROGRAM = 'SPoo1Ku8WFXoNDMHPsrGSTSG1Y47rzgn41SLUNakuHy'
T0 = 1782864000                   # 2026-07-01T00:00:00Z, first window hour (candle start)
T1 = 1794614400                   # 2026-11-14T00:00:00Z, window end (exclusive; the last candle starts at T1 - 1 h)
WINDOW_HOURS = (T1 - T0) // HOUR  # 3264
WINDOW_DAYS = (T1 - T0) / DAY     # 136.0
T_HALF = T0 + (T1 - T0) // 2      # 2026-09-07T00:00:00Z
CAPTURE_BY = 1797552000           # 2026-12-18T00:00:00Z: every request must have finished before this
START_BY = CAPTURE_BY - HOUR      # the capture tool refuses to start from this time on
KOBE_FROM = T0 - 7 * DAY          # Kobe entries dated outside [KOBE_FROM, KOBE_TO] are ignored
KOBE_TO = CAPTURE_BY              # past the window, so that the snapshots reach the day of the chain read
KOBE_URL = 'https://kobe.mainnet.jito.network/api/v1/jitosol_sol_ratio'
RPC_URL = 'https://api.mainnet-beta.solana.com'
CHAIN_ID = 'chain-stake-pool'
GT_BASE = 'https://api.geckoterminal.com/api/v2/networks/solana/pools/'
GT_LIMIT = 1000
GT_PAGE_ENDS = (T1 - 1, T1 - 1 - 1000 * HOUR, T1 - 1 - 2000 * HOUR, T0 + 1000 * HOUR - 1)
KOBE_WINDOWS = tuple((KOBE_FROM + 15 * DAY * k, min(KOBE_FROM + 15 * DAY * (k + 1), KOBE_TO)) for k in range(12))

THETA = 0.0025                    # signal threshold: 25 bp
COST = 0.0010                     # base cost per trade, fraction of the traded value (fees, spread, impact at $1k-$10k)
COST_STRESS = 0.0025
WITHDRAW_FEE = 0.0010             # Jito direct unstake (withdraw stake), 0.1% of the withdrawal value
DEPOSIT_FEE = 0.0                 # Jito SOL deposit (mint at the pool rate); no fee documented
LOCK = 72 * HOUR                  # D: SOL returns 72 h after the entry fill (direct unstake takes up to one epoch, about 2-3 days)
COOL_P = 24 * HOUR                # P: no new signal hour within 24 h of the entry hour
ENTRY_WAIT_MAX = 6                # entry is the first hour within 6 h after the signal hour with a market price
FAIR_STALE = 48 * HOUR            # r_lo / r_hi must come from a snapshot at most 48 h before / after the hour's close
RATIO_MIN, RATIO_MAX = 1.0, 2.0
RATIO_DROP_MAX = 1e-4             # consecutive Kobe snapshots may not fall by more than 1 bp
CHAIN_BELOW_MAX = 1e-4            # the stake pool's own rate may be at most 1 bp below the last Kobe snapshot before the read ...
CHAIN_ABOVE_MAX = 7e-4            # ... and at most 7 bp above it (the rate rises about 3 bp per epoch)
RISE_MIN, RISE_MAX = 2e-4, 20e-4  # Kobe's rise over every 7 days, up to the last snapshot before the chain read
RISE_STALE = 49 * HOUR            # in that check only, the snapshot 7 days on may be up to 49 h old (one missing day, minutes of scatter)
CLOSE_MIN, CLOSE_MAX = 0.5, 3.0   # a close outside is a parse or unit error
COVERAGE_MIN = 0.95               # share of window hours with a close in at least one used pool
POOLS_HOUR_MIN = 2                # an hour has a price only when at least two used pools traded in it
PRICED_MIN = 0.80                 # share of window hours with a price
WEEK_PRICED_MIN = 0.50            # the same share in every 7-day block from T0 (the last block has 5 days)
ACTIVE_MIN = 0.50                 # a pool is used only when it has a candle in at least half of the window hours
POOLS_USED_MIN = 2
POOL_ORIENT_MAX = 0.02            # each used pool: median |close / r_lo - 1| over its hours
POOL_AGREE_MAX = 0.0020           # each used pool: median |close / median(other used closes) - 1| over shared hours
AGREE_MIN_HOURS = 100             # shared hours needed for that check
FEE_MAX = 0.0005                  # every frozen pool fee tier is at most 5 bp
LOCK_DESC = 168 * HOUR            # descriptive D variant: a one-week lock (mass-unstake cooldowns)
N_MIN = 15
HURDLE = 0.01                     # C4: annualized excess over holding JitoSOL
TOP_DROP = 3
BOOT_REPS = 10000
BOOT_SEED = 20261201
DESC_THETAS = (0.0010, 0.0015, 0.0050)
WEEK = 7 * DAY
IGNORED_NAMES = ('.DS_Store',)
QUALIFICATION = ('An edge is claimed only for a leg that is SUPPORTED, and only provisionally: hourly closes are trade prices, not '
                 'quotes; the base cost, the 72 h lock and the absence of a SOL deposit fee are assumptions; the window is the free '
                 'six months; and a later, separately frozen, unused window must confirm it before any money is used.')


# ---------------- small helpers ----------------
def sha_bytes(b):
    return hashlib.sha256(b).hexdigest()


def sha_file(path):
    with open(path, 'rb') as f:
        return sha_bytes(f.read())


def canonical(o):
    return json.dumps(o, sort_keys=True, separators=(',', ':'), ensure_ascii=True, allow_nan=False)


def round_floats(o):
    if isinstance(o, float):
        return float('%.10g' % o) if math.isfinite(o) else None
    if isinstance(o, dict):
        return {k: round_floats(v) for k, v in o.items()}
    if isinstance(o, list):
        return [round_floats(v) for v in o]
    return o


def iso_t(t):
    return datetime.datetime.fromtimestamp(t, UTC).strftime('%Y-%m-%dT%H:%M:%SZ')


ISO_RE = re.compile(r'^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2}):(\d{2})(\.\d+)?(Z|\+00:00|\+0000)$')


def parse_iso(s):
    """UTC timestamps only ('Z' or +00:00); fractions of a second are truncated. Unix seconds or None."""
    if not isinstance(s, str):
        return None
    m = ISO_RE.match(s)
    if not m:
        return None
    try:
        return int(datetime.datetime(*(int(m.group(i)) for i in range(1, 7)), tzinfo=UTC).timestamp())
    except ValueError:
        return None


def num(x):
    """A finite float from a JSON number or a decimal string; None otherwise (booleans are rejected)."""
    if isinstance(x, bool):
        return None
    try:
        if isinstance(x, (int, float)):
            v = float(x)
        elif isinstance(x, str) and re.match(r'^[+-]?(\d+(\.\d*)?|\.\d+)([eE][+-]?\d+)?$', x.strip()):
            v = float(x.strip())
        else:
            return None
    except OverflowError:
        return None
    return v if math.isfinite(v) else None


def _no_constant(c):
    raise ValueError('non-finite JSON constant %s' % c)


def _finite_float(x):
    v = float(x)
    if not math.isfinite(v):
        raise ValueError('non-finite JSON number')
    return v


def strict_json(b):
    return json.loads(b, parse_constant=_no_constant, parse_float=_finite_float)


def mean(v):
    return math.fsum(v) / len(v) if v else None


def median(v):
    s = sorted(v)
    n = len(s)
    if not n:
        return None
    return s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2.0


def mulberry32(seed):
    state = [seed & 0xFFFFFFFF]

    def rnd():
        state[0] = (state[0] + 0x6D2B79F5) & 0xFFFFFFFF
        t = state[0]
        t = ((t ^ (t >> 15)) * (t | 1)) & 0xFFFFFFFF
        t ^= (t + (((t ^ (t >> 7)) * (t | 61)) & 0xFFFFFFFF)) & 0xFFFFFFFF
        return ((t ^ (t >> 14)) & 0xFFFFFFFF) / 4294967296.0
    return rnd


def ignored(name):
    return name in IGNORED_NAMES or name.startswith('._')


def body_bytes(rq):
    """Request body bytes exactly as sent: canonical JSON of the plan's body object, or None."""
    if rq.get('body') is None:
        return None
    return json.dumps(rq['body'], sort_keys=True, separators=(',', ':')).encode('utf-8')


def load_json(path, problems, tag):
    try:
        with open(path, 'rb') as f:
            return json.loads(f.read().decode('utf-8'))
    except (OSError, ValueError, UnicodeDecodeError) as e:
        problems.append('%s: unreadable JSON (%s)' % (tag, type(e).__name__))
        return None


# ---------------- the capture plan (also used to build capture-plan-011.json) ----------------
def gt_url(pool, end):
    return '%s%s/ohlcv/hour?aggregate=1&before_timestamp=%d&limit=%d&currency=token&token=%s' % (GT_BASE, pool, end, GT_LIMIT, JITOSOL)


def make_plan(pools):
    reqs = []
    for k, (a, b) in enumerate(KOBE_WINDOWS):
        reqs.append({'id': 'kobe-%02d' % k, 'method': 'POST', 'url': KOBE_URL, 'host': 'kobe',
                     'body': {'range_filter': {'start': iso_t(a), 'end': iso_t(b)}}})
    reqs.append({'id': CHAIN_ID, 'method': 'POST', 'url': RPC_URL, 'host': 'rpc',
                 'body': {'jsonrpc': '2.0', 'id': 1, 'method': 'getAccountInfo',
                          'params': [STAKE_POOL, {'encoding': 'base64', 'commitment': 'finalized'}]}})
    for i, p in enumerate(pools):
        for j, e in enumerate(GT_PAGE_ENDS):
            reqs.append({'id': 'gt-pool%d-page%d' % (i + 1, j), 'method': 'GET', 'url': gt_url(p, e), 'host': 'gt', 'body': None})
    return {'protocol': PROTOCOL, 'what': 'frozen capture plan for protocol 011 (public, keyless; no account or personal data)',
            'start_by': iso_t(START_BY), 'finish_by': iso_t(CAPTURE_BY),
            'preflight_hosts': ['kobe.mainnet.jito.network', 'api.mainnet-beta.solana.com', 'api.geckoterminal.com'],
            'spacing_s': {'kobe': 2.0, 'rpc': 3.0, 'gt': 15.0},
            'limits': {'timeout_s': 30, 'body_bytes': 5000000, 'total_bytes': 60000000, 'retries_per_request': 3,
                       'retries_total': 30, 'retry_wait_s': 20, 'retry_after_max_s': 90, 'seconds': 2400,
                       'consecutive_failures_stop': 6},
            'requests': reqs}


# ---------------- custody ----------------
def check_list(pdir, problems, entries=None):
    p = os.path.join(pdir, LIST_NAME)
    if not os.path.isfile(p):
        problems.append('frozen list %s missing' % LIST_NAME)
        return None
    try:
        text = open(p, 'rb').read().decode('utf-8')
    except UnicodeDecodeError:
        problems.append('frozen list %s is not UTF-8' % LIST_NAME)
        return sha_file(p)
    for ln in text.split('\n'):
        if not ln.strip():
            continue
        parts = ln.split(None, 1)
        if len(parts) != 2 or not re.match(r'^[0-9a-f]{64}$', parts[0]):
            problems.append('frozen list: unreadable line %r' % ln[:80])
            continue
        h, name = parts
        name = name.strip().lstrip('*')
        if entries is not None:
            entries[name] = h
        q = os.path.join(pdir, name)
        if not os.path.isfile(q) or sha_file(q) != h:
            problems.append('frozen list: %s does not match' % name)
    return sha_file(p)


def read_receipts(run_dir, problems):
    p = os.path.join(run_dir, 'receipts.ndjson')
    if not os.path.isfile(p):
        problems.append('receipts.ndjson missing')
        return []
    out = []
    try:
        text = open(p, 'rb').read().decode('utf-8')
    except UnicodeDecodeError:
        problems.append('receipts.ndjson is not UTF-8')
        return []
    for i, ln in enumerate(text.split('\n')):
        if not ln:
            continue
        try:
            r = json.loads(ln)
        except ValueError:
            problems.append('receipts line %d is not JSON' % (i + 1))
            continue
        if isinstance(r, dict):
            out.append(r)
        else:
            problems.append('receipts line %d is not an object' % (i + 1))
    return out


def gate_a(data_root, record_pin, list_pin):
    """Provenance and custody. Returns (gate dict, bodies {id: bytes or None}, info, inputs)."""
    problems, entries = [], {}
    pdir = os.path.join(data_root, STUDY, PROTO_NAME)
    cap = os.path.join(data_root, STUDY, CAPTURE_NAME)
    list_sha = check_list(pdir, problems, entries)
    info = {'list_sha256': list_sha}
    if list_sha != list_pin:
        problems.append('frozen list sha256 differs from the pin given to analyze')
    own = sha_file(os.path.abspath(__file__))
    if entries.get('p011.py') != own:
        problems.append('this p011.py is not the frozen one named in the list')
    if entries.get(CAPTURE_TOOL) != CAPTURE_SHA256:
        problems.append('the listed capture tool is not the one this p011.py was frozen with')
    inp_p, plan_p = os.path.join(pdir, INPUTS_NAME), os.path.join(pdir, PLAN_NAME)
    inputs = load_json(inp_p, problems, 'inputs') if os.path.isfile(inp_p) else None
    plan = load_json(plan_p, problems, 'plan') if os.path.isfile(plan_p) else None
    for nm, p in ((INPUTS_NAME, inp_p), (PLAN_NAME, plan_p)):
        if not os.path.isfile(p) or entries.get(nm) != sha_file(p):
            problems.append('%s is not the frozen file named in the list' % nm)
    pools = inputs.get('pools') if isinstance(inputs, dict) else None
    fees = inputs.get('fees') if isinstance(inputs, dict) else None
    if not (isinstance(pools, list) and len(pools) >= POOLS_USED_MIN and
            all(isinstance(p, str) and re.match(r'^[1-9A-HJ-NP-Za-km-z]{32,44}$', p) for p in pools) and len(set(pools)) == len(pools)):
        problems.append('inputs: pools is not a list of at least %d distinct base58 addresses' % POOLS_USED_MIN)
        pools = None
    if pools is not None and not (isinstance(fees, list) and len(fees) == len(pools) and
                                  all(num(f) is not None and 0.0 <= num(f) <= FEE_MAX for f in fees)):
        problems.append('inputs: fees is not one fee tier in [0, %s] per pool' % FEE_MAX)
        pools = None
    if pools is not None and (not isinstance(plan, dict) or canonical(plan) != canonical(make_plan(pools))):
        problems.append('the capture plan is not reproduced by make_plan(inputs pools)')
    bodies = {}
    rec_p = os.path.join(cap, RECORD)
    rec = load_json(rec_p, problems, 'capture record') if os.path.isfile(rec_p) else None
    if not isinstance(rec, dict) or not isinstance(plan, dict) or pools is None:
        problems.append('capture record, plan or pools absent or unreadable')
        return {'pass': False, 'problems': problems[:50], 'n_problems': len(problems)}, bodies, info, None
    rsha = sha_file(rec_p)
    info['capture_record'] = {'sha256': rsha, 'utc': rec.get('utc'), 'reason': rec.get('reason'), 'reads': rec.get('reads'),
                              'retries': rec.get('retries'), 'bytes': rec.get('bytes')}
    if rsha != record_pin:
        problems.append('capture record sha256 differs from the pin given to analyze')
    tools = rec.get('tools_sha256') if isinstance(rec.get('tools_sha256'), dict) else {}
    if rec.get('protocol') != PROTOCOL or tools.get(CAPTURE_TOOL) != CAPTURE_SHA256 or tools.get('p011.py') != own:
        problems.append('capture record: protocol or tool hashes are not the frozen ones')
    if rec.get('sha256_list') != list_sha:
        problems.append('capture record: frozen list sha256 differs')
    listed = rec.get('files_sha256') if isinstance(rec.get('files_sha256'), dict) else None
    if listed is None:
        problems.append('capture record: files_sha256 is not an object')
        listed = {}
    on_disk = set()
    for r_, ds, fs in os.walk(cap):
        for fn in fs:
            rel = os.path.relpath(os.path.join(r_, fn), cap)
            if rel != RECORD and not ignored(fn):
                on_disk.add(rel)
    if set(listed) != on_disk:
        problems.append('capture record: listed files differ from the files on disk')
    for rel, h in listed.items():
        q = os.path.join(cap, rel)
        if not isinstance(h, str) or not os.path.isfile(q) or sha_file(q) != h:
            problems.append('capture record: %s does not match' % rel)
    recs = read_receipts(cap, problems)
    stopped = load_json(os.path.join(cap, 'STOPPED.json'), problems, 'STOPPED.json') if os.path.isfile(os.path.join(cap, 'STOPPED.json')) else None
    if not isinstance(stopped, dict) or stopped.get('reads') != len(recs):
        problems.append('STOPPED.json reads do not equal the %d receipts' % len(recs))
    rec_t = parse_iso(rec.get('utc'))
    if rec_t is None or rec_t >= CAPTURE_BY:
        problems.append('capture record: written at an unreadable time or after %s' % iso_t(CAPTURE_BY))
    reqs, times = plan['requests'], {}
    for i, r in enumerate(recs):
        if r.get('index') != i or i >= len(reqs):
            problems.append('receipt %d out of plan order' % i)
            continue
        rq = reqs[i]
        bb = body_bytes(rq)
        if (r.get('id'), r.get('method'), r.get('url')) != (rq['id'], rq['method'], rq['url']) or \
                r.get('request_body_sha256') != (sha_bytes(bb) if bb is not None else None):
            problems.append('receipt %d does not match the plan' % i)
            continue
        done = parse_iso(r.get('finished_utc'))
        if done is None or done >= CAPTURE_BY:
            problems.append('receipt %d: finished at an unreadable time or after %s' % (i, iso_t(CAPTURE_BY)))
            continue
        p = os.path.join(cap, 'raw', str(r.get('file')))
        if not os.path.isfile(p) or sha_file(p) != r.get('sha256'):
            problems.append('body %s does not match its receipt' % r.get('file'))
            continue
        if r.get('status') == 200 and not r.get('error'):
            bodies[rq['id']] = open(p, 'rb').read()
            times[rq['id']] = done
    info['receipts'] = len(recs)
    return {'pass': not problems, 'problems': problems[:50], 'n_problems': len(problems)}, bodies, info, \
        {'pools': pools, 'fees': [num(f) for f in fees], 'plan': plan, 'times': times}


# ---------------- parsers ----------------
def parse_kobe(bodies, problems):
    """Snapshots dated inside [KOBE_FROM, KOBE_TO]: readable date, ratio in [1, 2]; duplicates must agree."""
    obs = {}
    for rid, b in bodies:
        try:
            d = strict_json(b)
        except ValueError:
            problems.append('%s: body is not JSON' % rid)
            continue
        rs = d.get('ratios') if isinstance(d, dict) else None
        if not isinstance(rs, list):
            problems.append('%s: no ratios array' % rid)
            continue
        for j, e in enumerate(rs):
            t = parse_iso(e.get('date')) if isinstance(e, dict) else None
            if t is None:
                problems.append('%s: entry %d has no readable date' % (rid, j))
                continue
            if not KOBE_FROM <= t <= KOBE_TO:
                continue
            v = num(e.get('data'))
            if v is None or not RATIO_MIN <= v <= RATIO_MAX:
                problems.append('%s: ratio %r at %s unreadable or outside [%s, %s]' % (rid, e.get('data'), iso_t(t), RATIO_MIN, RATIO_MAX))
                continue
            if t in obs and obs[t] != v:
                problems.append('kobe: conflicting duplicate at %s' % iso_t(t))
                continue
            obs[t] = v
    return sorted(obs.items())


B58 = '123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz'


def b58(raw):
    n, s = int.from_bytes(raw, 'big'), ''
    while n:
        n, r = divmod(n, 58)
        s = B58[r] + s
    return '1' * (len(raw) - len(raw.lstrip(b'\0'))) + s


def parse_chain(body, problems):
    """SOL per JitoSOL from the stake-pool account: total_lamports / pool_token_supply (SPL stake-pool layout: account type at
    0, pool mint at 162, total_lamports at 258, pool_token_supply at 266). None, with a problem, when anything is off."""
    try:
        v = strict_json(body)['result']['value']
        owner, (data, enc) = v['owner'], v['data']
        raw = base64.b64decode(data, validate=True)
    except (ValueError, KeyError, TypeError):
        problems.append('%s: no readable account' % CHAIN_ID)
        return None
    if owner != STAKE_POOL_PROGRAM or enc != 'base64' or len(raw) < 274 or raw[0] != 1 or b58(raw[162:194]) != JITOSOL:
        problems.append('%s: not the JitoSOL stake pool' % CHAIN_ID)
        return None
    lamports, supply = struct.unpack_from('<QQ', raw, 258)
    r = lamports / supply if supply else None
    if r is None or not RATIO_MIN <= r <= RATIO_MAX:
        problems.append('%s: rate %r outside [%s, %s]' % (CHAIN_ID, r, RATIO_MIN, RATIO_MAX))
        return None
    return r


def parse_gt(pool, bodies, problems):
    """Hourly candles of one pool from its pages: {candle start: (close, volume)} for window hours with volume > 0.
    Every row must be readable; duplicates across pages must agree; meta must name JitoSOL and wSOL."""
    out = {}
    for rid, b in bodies:
        try:
            d = strict_json(b)
        except ValueError:
            problems.append('%s: body is not JSON' % rid)
            continue
        try:
            rows = d['data']['attributes']['ohlcv_list']
        except (KeyError, TypeError):
            problems.append('%s: no data.attributes.ohlcv_list' % rid)
            continue
        if not isinstance(rows, list):
            problems.append('%s: ohlcv_list is not a list' % rid)
            continue
        meta = d.get('meta') if isinstance(d, dict) else None
        toks = set()
        if isinstance(meta, dict):
            for k in ('base', 'quote'):
                m = meta.get(k)
                if isinstance(m, dict) and isinstance(m.get('address'), str):
                    toks.add(m['address'])
        if toks != {JITOSOL, WSOL}:
            problems.append('%s: meta does not name JitoSOL and wSOL' % rid)
            continue
        for j, r in enumerate(rows):
            if not isinstance(r, list) or len(r) < 6:
                problems.append('%s: row %d unreadable' % (rid, j))
                continue
            t, c, v = num(r[0]), num(r[4]), num(r[5])
            if t is None or c is None or v is None or t != int(t) or int(t) % HOUR or v < 0:
                problems.append('%s: row %d unreadable' % (rid, j))
                continue
            t = int(t)
            if not T0 <= t < T1:
                continue
            if v == 0:
                continue
            if not CLOSE_MIN <= c <= CLOSE_MAX:
                problems.append('%s: close %r at %s outside [%s, %s]' % (rid, c, iso_t(t), CLOSE_MIN, CLOSE_MAX))
                continue
            if t in out:
                if out[t][0] != c:
                    problems.append('%s: conflicting duplicate candle at %s' % (pool[:8], iso_t(t)))
                continue
            out[t] = (c, v)
    return out


# ---------------- fair value and market price ----------------
class Fair:
    """r_lo(T): the last snapshot dated at or before T; r_hi(T): the first dated at or after T. None when the snapshot is more
    than FAIR_STALE away."""

    def __init__(self, snaps):
        self.t = [a for a, _ in snaps]
        self.v = [b for _, b in snaps]

    def lo(self, T, stale=FAIR_STALE):
        i = bisect_right(self.t, T) - 1
        if i < 0 or T - self.t[i] > stale:
            return None
        return self.v[i]

    def hi(self, T):
        i = bisect_left(self.t, T)
        if i >= len(self.t) or self.t[i] - T > FAIR_STALE:
            return None
        return self.v[i]


def leg_prices(candles, used, fees, leg, combine=None):
    """Executable price per hour for one leg from the used pools. Each close is moved to the trader's side by twice its pool's
    fee (a last trade may have been on the other side): D buys at close(1 + 2f), P sells at close(1 - 2f). Three or more pools:
    the median; two: the less favourable (max for D, min for P); one: no price. combine (descriptive) replaces the rule."""
    by_h = {}
    for k in used:
        f = fees[k]
        for t, (c, v) in candles[k].items():
            by_h.setdefault(t, []).append(c * (1.0 + 2.0 * f) if leg == 'D' else c * (1.0 - 2.0 * f))
    out = {}
    for t, cs in by_h.items():
        if len(cs) < POOLS_HOUR_MIN:
            continue
        if combine is not None:
            out[t] = combine(cs)
        elif len(cs) >= 3:
            out[t] = median(cs)
        else:
            out[t] = max(cs) if leg == 'D' else min(cs)
    return out


def raw_median(candles, used):
    """{hour: plain median of the used pools' closes} for hours with a price (descriptive outputs)."""
    by_h = {}
    for k in used:
        for t, (c, v) in candles[k].items():
            by_h.setdefault(t, []).append(c)
    return {t: median(cs) for t, cs in by_h.items() if len(cs) >= POOLS_HOUR_MIN}


# ---------------- the two legs ----------------
def simulate(leg, M, fair, theta, cost, cool_p=COOL_P, delay=True, wait_from=1, lock=LOCK):
    """Trades of one leg. leg 'D': signal m(t) <= r_lo(t+1h)(1-theta); 'P': m(t) >= r_hi(t+1h)(1+theta). Entry at the first
    hour e in [t+wait_from h, t+(wait_from+5) h] with a market price (delay=True; wait_from 1 is the primary rule) or at t
    itself (delay=False). D: g = r_lo(e+1h)(1-fee_w)/(m(e)(1+c))-1,
    next signal hour >= e + 73 h; P: g = m(e)(1-c)(1-fee_d)/r_hi(e+1h)-1, next signal hour >= e + cool_p."""
    hours = range(T0, T1, HOUR)
    trades, missed, free = [], 0, T0
    for t in hours:
        if t < free or t not in M:
            continue
        T = t + HOUR
        if leg == 'D':
            r = fair.lo(T)
            sig = r is not None and M[t] <= r * (1.0 - theta)
        else:
            r = fair.hi(T)
            sig = r is not None and M[t] >= r * (1.0 + theta)
        if not sig:
            continue
        e = None
        if delay:
            for k in range(wait_from, wait_from + ENTRY_WAIT_MAX):
                u = t + k * HOUR
                if u < T1 and u in M:
                    e = u
                    break
        else:
            e = t
        if e is None:
            missed += 1
            continue
        Te = e + HOUR
        if leg == 'D':
            re_ = fair.lo(Te)
            if re_ is None:
                missed += 1
                continue
            g = re_ * (1.0 - WITHDRAW_FEE) / (M[e] * (1.0 + cost)) - 1.0
            free = e + lock + HOUR
        else:
            re_ = fair.hi(Te)
            if re_ is None:
                missed += 1
                continue
            g = M[e] * (1.0 - cost) * (1.0 - DEPOSIT_FEE) / re_ - 1.0
            free = e + cool_p
        trades.append({'signal': t, 'entry': e, 'm': M[e], 'r': re_, 'g': g})
    return trades, missed


def regain(trades, leg, cost):
    """The same trades at another cost."""
    out = []
    for x in trades:
        if leg == 'D':
            g = x['r'] * (1.0 - WITHDRAW_FEE) / (x['m'] * (1.0 + cost)) - 1.0
        else:
            g = x['m'] * (1.0 - cost) * (1.0 - DEPOSIT_FEE) / x['r'] - 1.0
        out.append(dict(x, g=g))
    return out


def bootstrap_ci(g):
    n = len(g)
    if n < 2:
        return None, None
    rnd = mulberry32(BOOT_SEED)
    ms = []
    for _ in range(BOOT_REPS):
        ms.append(math.fsum(g[int(rnd() * n)] for _ in range(n)) / n)
    ms.sort()
    return ms[int(math.floor(0.025 * (BOOT_REPS - 1) + 0.5))], ms[int(math.floor(0.975 * (BOOT_REPS - 1) + 0.5))]


def annualize(mult):
    return math.exp(math.log(mult) * 365.0 / WINDOW_DAYS) - 1.0 if mult > 0 else -1.0


def excess(trades, leg, bench):
    """Annualized excess over holding JitoSOL. P: prod(1+g) (capital stays staked). D: prod(1+g) / bench."""
    mult = math.exp(math.fsum(math.log1p(x['g']) for x in trades)) if trades else 1.0
    return annualize(mult / bench if leg == 'D' else mult)


def criteria(trades, stress, leg, bench):
    g = [x['g'] for x in trades]
    n = len(g)
    lo, hi = bootstrap_ci(g)
    h1 = [x['g'] for x in trades if x['entry'] < T_HALF]
    h2 = [x['g'] for x in trades if x['entry'] >= T_HALF]
    ex, ex_s = excess(trades, leg, bench), excess(stress, leg, bench)
    top = sorted(g, reverse=True)[TOP_DROP:]
    C = {'C1': n >= N_MIN,
         'C2': bool(n >= 2 and mean(g) > 0 and lo is not None and lo > 0),
         'C3': bool(h1 and h2 and math.fsum(h1) > 0 and math.fsum(h2) > 0),
         'C4': ex >= HURDLE,
         'C5': ex_s >= 0,
         'C6': bool(top and mean(top) > 0)}
    stats = {'n': n, 'mean_g': mean(g), 'median_g': median(g), 'ci95': [lo, hi], 'sum_g_halves': [math.fsum(h1), math.fsum(h2)],
             'n_halves': [len(h1), len(h2)], 'excess_annual': ex, 'excess_annual_stress': ex_s,
             'mean_g_without_top3': mean(top) if top else None, 'mean_g_stress': mean([x['g'] for x in stress])}
    return C, stats


def decide(C, gate_ok):
    if not gate_ok:
        return 'INCOMPLETE (data gate)'
    if not C['C1']:
        rest = all(v for k, v in C.items() if k != 'C1')
        return 'INCOMPLETE (fewer than %d trades; every other criterion met)' % N_MIN if rest else 'NOT SUPPORTED'
    if all(C.values()):
        return 'SUPPORTED (provisional)'
    return 'NOT SUPPORTED'


# ---------------- gates on the data ----------------
def fair_value_level(kobe, fair, bodies, times, problems):
    """Is Kobe's ratio the stake pool's own rate? The last snapshot before the chain read must match the account, and the ratio
    must rise by RISE_MIN to RISE_MAX over every 7 days up to that snapshot. Returns figures for the gate's stats."""
    chain = parse_chain(bodies[CHAIN_ID], problems) if CHAIN_ID in bodies else None
    at = times.get(CHAIN_ID)
    last = fair.lo(at) if at is not None else None
    dev = None
    if chain is not None:
        if last is None:
            problems.append('kobe: no snapshot in the 48 h before the chain read')
        else:
            dev = chain / last - 1.0
            if not -CHAIN_BELOW_MAX <= dev <= CHAIN_ABOVE_MAX:
                problems.append('the stake pool rate differs from the last kobe snapshot by %r, outside [-%s, %s]' % (dev, CHAIN_BELOW_MAX, CHAIN_ABOVE_MAX))
    rises = []
    for t, v in kobe:
        if at is None or t + WEEK > at:
            break
        w = fair.lo(t + WEEK, RISE_STALE)
        g = w / v - 1.0 if w is not None else None
        if g is None or not RISE_MIN <= g <= RISE_MAX:
            problems.append('kobe: the rise over the 7 days from %s is %r, outside [%s, %s]' % (iso_t(t), g, RISE_MIN, RISE_MAX))
        if g is not None:
            rises.append(g)
    return {'chain_rate': chain, 'chain_over_last_kobe_minus_1': dev,
            'kobe_rise_7d': [min(rises), max(rises)] if rises else None, 'kobe_rise_spans': len(rises)}


def gate_fair(bodies, plan, times, problems):
    """The checks of gate B that use no DEX price: every Kobe and stake-pool request answered with HTTP 200, Kobe readable and
    never falling by more than 1 bp, its level (fair_value_level), the fair value defined for every window hour, and both ends
    of the benchmark. The capture tool runs them before its first DEX request (precheck); gate B runs them again."""
    for q in plan['requests']:
        if q['host'] != 'gt' and q['id'] not in bodies:
            problems.append('%s: not retrieved with HTTP 200' % q['id'])
    kobe = parse_kobe([(q['id'], bodies[q['id']]) for q in plan['requests'] if q['host'] == 'kobe' and q['id'] in bodies], problems)
    for (a, x), (b, y) in zip(kobe, kobe[1:]):
        if y < x * (1.0 - RATIO_DROP_MAX):
            problems.append('kobe: ratio falls by more than 1 bp from %s to %s' % (iso_t(a), iso_t(b)))
    fair = Fair(kobe)
    level = fair_value_level(kobe, fair, bodies, times, problems)
    no_fair = [t for t in range(T0, T1, HOUR) if fair.lo(t + HOUR) is None or fair.hi(t + HOUR) is None]
    if no_fair:
        problems.append('fair value missing for %d window hours (first %s)' % (len(no_fair), iso_t(no_fair[0])))
    if fair.lo(T0) is None or fair.hi(T1) is None:
        problems.append('benchmark ratio r_hi(T1)/r_lo(T0) unavailable')
    return kobe, fair, level, len(no_fair)


def precheck(bodies, plan, times):
    """The capture tool's check before its first DEX request: the problems of gate_fair on the answers so far."""
    problems = []
    gate_fair(bodies, plan, times, problems)
    return problems


def gate_b(bodies, pools, fees, plan, times):
    problems = []
    kobe, fair, level, n_no_fair = gate_fair(bodies, plan, times, problems)
    for q in plan['requests']:
        if q['host'] == 'gt' and q['id'] not in bodies:
            problems.append('%s: not retrieved with HTTP 200' % q['id'])
    candles = []
    for i, p in enumerate(pools):
        pre = 'gt-pool%d-' % (i + 1)
        candles.append(parse_gt(p, [(q['id'], bodies[q['id']]) for q in plan['requests'] if q['id'].startswith(pre) and q['id'] in bodies],
                                problems))
    used = [k for k in range(len(pools)) if len(candles[k]) >= ACTIVE_MIN * WINDOW_HOURS]
    if len(used) < POOLS_USED_MIN:
        problems.append('only %d pools have a candle in at least %.0f%% of window hours (need %d)' % (len(used), 100 * ACTIVE_MIN, POOLS_USED_MIN))
    hours = set(t for k in used for t in candles[k])
    cov = len(hours) / float(WINDOW_HOURS)
    if cov < COVERAGE_MIN:
        problems.append('a used pool traded in %.4f of window hours, below %.2f' % (cov, COVERAGE_MIN))
    priced = set(t for t in hours if sum(1 for k in used if t in candles[k]) >= POOLS_HOUR_MIN)
    pcov = len(priced) / float(WINDOW_HOURS)
    if pcov < PRICED_MIN:
        problems.append('at least %d used pools traded in %.4f of window hours, below %.2f' % (POOLS_HOUR_MIN, pcov, PRICED_MIN))
    weeks = []
    for a in range(T0, T1, WEEK):
        block = range(a, min(a + WEEK, T1), HOUR)
        weeks.append(sum(1 for t in block if t in priced) / float(len(block)))
        if weeks[-1] < WEEK_PRICED_MIN:
            problems.append('the week from %s has a price in %.4f of its hours, below %.2f' % (iso_t(a), weeks[-1], WEEK_PRICED_MIN))
    per_pool = []
    for k in range(len(pools)):
        pc = candles[k]
        orient = median([abs(c / fair.lo(t + HOUR) - 1.0) for t, (c, v) in pc.items() if fair.lo(t + HOUR) is not None])
        dev = []
        for t, (c, v) in pc.items():
            others = [candles[j][t][0] for j in used if j != k and t in candles[j]]
            if others:
                dev.append(abs(c / median(others) - 1.0))
        agree = median(dev)
        per_pool.append({'pool': pools[k], 'fee': fees[k], 'candles': len(pc), 'used': k in used, 'orientation_median_abs': orient,
                         'shared_hours': len(dev), 'agreement_median_abs': agree})
        if k not in used:
            continue
        if orient is None or orient > POOL_ORIENT_MAX:
            problems.append('pool %d orientation: median |close/r_lo - 1| = %r, above %s' % (k + 1, orient, POOL_ORIENT_MAX))
        if len(dev) < AGREE_MIN_HOURS:
            problems.append('pool %d: only %d hours shared with another used pool (need %d)' % (k + 1, len(dev), AGREE_MIN_HOURS))
        elif agree > POOL_AGREE_MAX:
            problems.append('pool %d disagrees: median |close/median(others) - 1| = %r, above %s' % (k + 1, agree, POOL_AGREE_MAX))
    prices = {leg: leg_prices(candles, used, fees, leg) for leg in ('D', 'P')}
    stats = {'kobe_snapshots': len(kobe), 'fair_value_level': level, 'hours_with_a_trade': len(hours), 'coverage': cov,
             'hours_with_price': len(priced), 'priced_share': pcov, 'lowest_weekly_priced_share': min(weeks), 'pools': per_pool, 'used_pools': [k + 1 for k in used],
             'candles_per_pool': [len(c) for c in candles], 'hours_without_fair_value': n_no_fair}
    return {'pass': not problems, 'problems': problems[:50], 'n_problems': len(problems), 'stats': stats}, prices, fair, candles, used


# ---------------- outputs ----------------
def write(path, text):
    with open(path, 'x', encoding='utf-8', newline='') as f:
        f.write(text)
    return sha_file(path)


def trades_csv(trades):
    return 'signal_utc,entry_utc,m,r,g\n' + ''.join('%s,%s,%r,%r,%r\n' % (iso_t(x['signal']), iso_t(x['entry']), x['m'], x['r'], x['g'])
                                                      for x in trades)


def block_ci(trades):
    """Descriptive: 95% interval of the mean g with whole calendar weeks (from T0) resampled, same PRNG and seed."""
    weeks = {}
    for x in trades:
        weeks.setdefault((x['entry'] - T0) // WEEK, []).append(x['g'])
    blocks = [weeks[k] for k in sorted(weeks)]
    if len(blocks) < 2:
        return [None, None]
    rnd = mulberry32(BOOT_SEED)
    ms = []
    for _ in range(BOOT_REPS):
        gs = []
        for _ in range(len(blocks)):
            gs.extend(blocks[int(rnd() * len(blocks))])
        ms.append(math.fsum(gs) / len(gs))
    ms.sort()
    return [ms[int(math.floor(0.025 * (BOOT_REPS - 1) + 0.5))], ms[int(math.floor(0.975 * (BOOT_REPS - 1) + 0.5))]]


def descriptive(prices, fair, candles, used, fees, bench, primary):
    out = {}
    summ = lambda tr, leg: {'n': len(tr), 'mean_g': mean([x['g'] for x in tr]), 'excess_annual': excess(tr, leg, bench)}
    for leg in ('D', 'P'):
        M = prices[leg]
        d = {}
        for th in DESC_THETAS:
            tr, ms = simulate(leg, M, fair, th, COST)
            d['theta_%g_bp' % (th * 1e4)] = dict(summ(tr, leg), missed=ms)
        d['no_entry_delay'] = summ(simulate(leg, M, fair, THETA, COST, delay=False)[0], leg)
        d['entry_delay_3h'] = summ(simulate(leg, M, fair, THETA, COST, wait_from=3)[0], leg)
        d['cost_0'] = summ(simulate(leg, M, fair, THETA, 0.0)[0], leg)
        if leg == 'P':
            d['cooldown_1h'] = summ(simulate(leg, M, fair, THETA, COST, cool_p=HOUR)[0], leg)
        else:
            d['lock_168h'] = summ(simulate(leg, M, fair, THETA, COST, lock=LOCK_DESC)[0], leg)
        best = leg_prices(candles, used, fees, leg, combine=min if leg == 'D' else max)
        d['best_pool_price'] = summ(simulate(leg, best, fair, THETA, COST)[0], leg)
        d['raw_median_close'] = summ(simulate(leg, raw_median(candles, used), fair, THETA, COST)[0], leg)
        d['weekly_block_ci95'] = block_ci(primary[leg])
        out[leg] = d
    R = raw_median(candles, used)
    dev = sorted(R[t] / fair.lo(t + HOUR) - 1.0 for t in R if fair.lo(t + HOUR) is not None)
    q = lambda p: dev[min(len(dev) - 1, int(p * (len(dev) - 1) + 0.5))] if dev else None
    out['raw_median_over_r_lo_minus_1_quantiles'] = {k: q(p) for k, p in (('p01', 0.01), ('p05', 0.05), ('p50', 0.5), ('p95', 0.95), ('p99', 0.99))}
    out['hours_d_price_below_r_lo_by_theta'] = sum(1 for t, m in prices['D'].items() if fair.lo(t + HOUR) is not None and m <= fair.lo(t + HOUR) * (1 - THETA))
    out['hours_p_price_above_r_hi_by_theta'] = sum(1 for t, m in prices['P'].items() if fair.hi(t + HOUR) is not None and m >= fair.hi(t + HOUR) * (1 + THETA))
    return out


def analyze(data_root, out, record_pin, list_pin):
    os.makedirs(out, exist_ok=False)
    started = datetime.datetime.now(UTC).isoformat()
    res = {'protocol': PROTOCOL, 'version': VERSION, 'code_sha256': sha_file(os.path.abspath(__file__)),
           'pins': {'record': record_pin, 'list': list_pin}, 'qualification': QUALIFICATION,
           'design': {'window': [iso_t(T0), iso_t(T1)], 'theta': THETA, 'cost': COST, 'cost_stress': COST_STRESS,
                      'withdraw_fee': WITHDRAW_FEE, 'deposit_fee': DEPOSIT_FEE, 'lock_h': LOCK // HOUR, 'cool_p_h': COOL_P // HOUR,
                      'entry_wait_max_h': ENTRY_WAIT_MAX, 'n_min': N_MIN, 'hurdle_annual': HURDLE, 'top_drop': TOP_DROP,
                      'price': 'each used pool close moved by 2 x its fee to the trader side; median of 3, less favourable of 2, none of 1',
                      'active_min': ACTIVE_MIN, 'pools_used_min': POOLS_USED_MIN, 'pool_orient_max': POOL_ORIENT_MAX,
                      'pool_agree_max': POOL_AGREE_MAX, 'agree_min_hours': AGREE_MIN_HOURS, 'coverage_min': COVERAGE_MIN,
                      'pools_hour_min': POOLS_HOUR_MIN, 'priced_min': PRICED_MIN, 'week_priced_min': WEEK_PRICED_MIN,
                      'chain_band': [-CHAIN_BELOW_MAX, CHAIN_ABOVE_MAX], 'kobe_rise_7d_band': [RISE_MIN, RISE_MAX],
                      'kobe_rise_stale_h': RISE_STALE // HOUR,
                      'capture_by': iso_t(CAPTURE_BY),
                      'bootstrap': {'reps': BOOT_REPS, 'seed': BOOT_SEED, 'prng': 'mulberry32', 'resample': 'trades, iid',
                                    'interval': 'sorted[floor(q*(R-1)+0.5)], q = 0.025, 0.975'}}}
    outs = {}

    def finish(decisions, legs=None, gb=None, desc=None):
        res['legs'] = legs
        res['decision'] = decisions
        res['outputs_sha256'] = outs
        if desc is not None:
            res['descriptive'] = desc
        res['results_canonical_sha256'] = sha_bytes(canonical(round_floats(res)).encode())
        write(os.path.join(out, 'results.json'), json.dumps(round_floats(res), indent=1, sort_keys=True, allow_nan=False) + '\n')
        write(os.path.join(out, 'run-info.json'), json.dumps({'started_utc': started, 'finished_utc': datetime.datetime.now(UTC).isoformat(),
                                                              'python': sys.version, 'platform': platform.platform(),
                                                              'excluded_from_digests': True}, indent=1) + '\n')
        print(json.dumps({'decision': decisions, 'results_canonical_sha256': res['results_canonical_sha256']}, sort_keys=True))
        return res

    gA, bodies, info, ctx = gate_a(data_root, record_pin, list_pin)
    res['gates'] = {'A': gA}
    res['capture'] = info
    if not gA['pass']:
        return finish({'D': 'INCOMPLETE (data gate: A provenance/custody)', 'P': 'INCOMPLETE (data gate: A provenance/custody)'})
    gB, prices, fair, candles, used = gate_b(bodies, ctx['pools'], ctx['fees'], ctx['plan'], ctx['times'])
    res['gates']['B'] = gB
    res['design']['fees'] = ctx['fees']
    if not gB['pass']:
        return finish({'D': 'INCOMPLETE (data gate: B data)', 'P': 'INCOMPLETE (data gate: B data)'})
    bench = fair.hi(T1) / fair.lo(T0)
    legs, decisions, primary = {}, {}, {}
    for leg in ('D', 'P'):
        tr, missed = simulate(leg, prices[leg], fair, THETA, COST)
        primary[leg] = tr
        st = regain(tr, leg, COST_STRESS)
        C, stats = criteria(tr, st, leg, bench)
        stats['missed_signals'] = missed
        decisions[leg] = decide(C, True)
        legs[leg] = {'criteria': C, 'stats': stats}
        outs['trades-%s.csv' % leg] = write(os.path.join(out, 'trades-%s.csv' % leg), trades_csv(tr))
    res['benchmark_jitosol_multiple'] = bench
    return finish(decisions, legs, gB, descriptive(prices, fair, candles, used, ctx['fees'], bench, primary))


def main(argv):
    a = argv[1:]
    if len(a) != 9 or a[0] != 'analyze' or a[1::2] != ['--data-root', '--out', '--record-sha256', '--list-sha256']:
        sys.stderr.write(__doc__)
        return 2
    analyze(a[2], a[4], a[6], a[8])
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
