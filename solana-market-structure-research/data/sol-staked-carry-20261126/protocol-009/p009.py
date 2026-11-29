#!/usr/bin/env python3
"""Protocol 009: SOL staked carry. A pre-registered measurement of a paid premium (not alpha), for a US $1k-$10k account.

Position (fixed before any outcome data was read):
  - long J JitoSOL, valued at R (SOL per JitoSOL, the stake pool's redemption ratio) times P (SOL/USD);
  - short Q SOL of a SOL perpetual, with margin cash M at the perp venue; equity E = J*R*P + M;
  - entry: L = E/(1 + 0.5) in JitoSOL, Q = L/P (delta-neutral), M = E - L - costs (margin = 50% of the short notional);
  - every hour: the short is marked to the close; a short is liquidated when the hour's high would take M below 15% of
    the short notional (closed at the breach price, 1% penalty plus the perp cost); funding events pay rate*Q*P to the short;
  - every 00:00 UTC: rebalance to the 50% target (paying both legs' costs on the traded notional) when the margin fraction
    is outside [0.30, 0.80], the hedge drifts more than 2% from J*R, or the short was liquidated;
  - exit at the window end at both legs' costs.
Premium sources: Binance USD-M SOLUSDT funding (primary window 2022-12-01 .. 2026-11-01 UTC, already on disk and exposed in
earlier studies) and Coinbase Derivatives' nano SOL perp-style funding (US window: its first full month .. 2026-10), the venue a
US account can use. Staking: Jito's public JitoSOL/SOL ratio. Cash benchmark: FRED DTB3 (3-month T-bill, percent / 365 per day).

usage:
  python -B -I p009.py analyze --data-root DATA_ROOT --inputs PROTOCOL_DIR/protocol-009-inputs.json --out NEW_OUTPUT_DIR
capture_009.py imports plan2() from this file. Nothing here sends a request. Standard library only.
"""
import datetime
import hashlib
import importlib.util
import json
import math
import os
import platform
import re
import sys

VERSION = 'p009-1.0'
PROTOCOL = '009'
DAY, HOUR = 86400, 3600
UTC = datetime.timezone.utc


def k_of(y, m, d):
    return int(datetime.datetime(y, m, d, tzinfo=UTC).timestamp())


# ---------------- frozen design ----------------
STUDY = 'sol-staked-carry-20261126'
PROTOCOL_DIR = STUDY + '/protocol-009'
CAPTURE_DIR = STUDY + '/capture-009'
T0 = k_of(2022, 12, 1)            # primary window start (00:00 UTC), first full month after JitoSOL's 2022-10-31 launch + 1 month
T1 = k_of(2026, 11, 1)            # window end for both windows (exclusive instant; exit at T1)
US_SESSION_MIN, US_SESSION_LAST = '2025-08-01', '2026-11-01'
US_START_BUFFER_DAYS = 2           # the US window starts at the first month start >= first trading session date + 2 days
PRM = {'m_target': 0.50, 'm_low': 0.30, 'm_high': 0.80, 'maintenance': 0.15, 'drift_max': 0.02, 'liq_penalty': 0.01}
COSTS = {'S0': (0.0, 0.0), 'S1': (0.0010, 0.0010), 'S3': (0.0062, 0.0062)}   # per side, fraction of traded notional: (JitoSOL leg, perp leg)
BOOT_REPS, BOOT_SEED, BOOT_BLOCK = 10000, 9009, 3
HURDLE_ANNUAL = 0.02
MAXDD_MIN = -0.10
TOP_DROP = 3
US_MIN_MONTHS = 9
US_COVERAGE_MIN = 0.95
SOL_MISSING_MAX = 0.005
RATIO_STALE_MAX = 5 * DAY
CASH_STALE_MAX = 7 * DAY
FUND_GAP_MAX = 8 * HOUR + 300
RATIO_MIN, RATIO_MAX, RATIO_DROP_TOL = 1.0, 2.0, 0.001
FUNDING_ABS_MAX = 0.01             # |rate| per event above 1% is treated as a parse or unit error
CONTRACT_SOL = 5.0
CASH_FALLBACK_PERCENT = 5.30       # only when the FRED DTB3 CSV is not retrieved as a CSV; near the window's peak, so conservative
ACCOUNTS = [1000.0, 10000.0]
SOL_HEADER = 'hour_start_unix,open,high,low,close,volume'
BINANCE_HEADER = 'calc_time,funding_interval_hours,last_funding_rate'
CAPTURE_TOOL = 'capture_009.py'
CAPTURE_SHA256 = '7ed90a3fdc21f83d59a5418b8987e9ab02397919e769e281b2d57a72de639da2'          # filled at freeze time with the frozen capture_009.py sha256
LIST_NAME = 'protocol-009.sha256'
SUPPORTED = ('PROVISIONALLY SUPPORTED (paid carry premium under retail frictions; not alpha; needs live US-venue fee, fill, '
             'margin and eligibility checks and a later unused window)')
QUALIFICATION = (
    'Protocol 009 measures a known trade, not a discovery: staking yield plus perp funding paid by leveraged longs, harvested '
    'delta-neutral. SOL prices (001-008) and Binance SOLUSDT funding (002 and the earlier funding-increment study) were exposed '
    'before this protocol was written, and the average funding level of SOL perps is public knowledge; only the frictions, '
    'margin path and US-venue funding are uncertain here. The long leg is valued at the stake pool redemption ratio, so a '
    'JitoSOL market discount in stress (selling instead of unstaking) is not modelled beyond the leg cost. The perp is marked '
    'to Coinbase SOL-USD spot closes, not the venue mark price, and funding uses that close. Binance funding is a proxy for the '
    'global premium; a US account cannot trade Binance, which is why the US-venue window (Coinbase Derivatives, hourly funding) '
    'is required to be positive too, over a short window. Margin cash earns nothing; the cash benchmark is the 3-month T-bill. '
    'Hourly highs bound the liquidation check, but venue-specific margin rules, auto-deleveraging, funding caps, withdrawal '
    'delays, smart-contract, custody and counterparty risk are not modelled. Integer-contract replays are descriptive. Any '
    'positive result is provisional: it needs a separately frozen, genuinely unused later window plus live fee, fill, margin '
    'and state-eligibility checks before capital.')


# ---------------- helpers ----------------
def sha_bytes(b):
    return hashlib.sha256(b).hexdigest()


def sha_file(path):
    with open(path, 'rb') as f:
        return sha_bytes(f.read())


def canonical(o):
    return json.dumps(o, sort_keys=True, separators=(',', ':'), ensure_ascii=True, allow_nan=False)


def iso_day(t):
    return datetime.datetime.fromtimestamp(t, UTC).strftime('%Y-%m-%d')


def iso_t(t):
    return datetime.datetime.fromtimestamp(t, UTC).strftime('%Y-%m-%dT%H:%M:%SZ')


def ym(t):
    return datetime.datetime.fromtimestamp(t, UTC).strftime('%Y-%m')


def day_key(s):
    if not isinstance(s, str) or not re.match(r'^\d{4}-\d{2}-\d{2}$', s):
        return None
    try:
        return int(datetime.datetime.strptime(s, '%Y-%m-%d').replace(tzinfo=UTC).timestamp())
    except ValueError:
        return None


ISO_RE = re.compile(r'^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2}):(\d{2})(\.\d+)?(Z|\+00:00|\+0000)$')


def parse_iso(s):
    """UTC timestamps only ('Z' or +00:00); fractions of a second are truncated. Returns unix seconds or None."""
    if not isinstance(s, str):
        return None
    m = ISO_RE.match(s)
    if not m:
        return None
    try:
        return int(datetime.datetime(*(int(m.group(i)) for i in range(1, 7)), tzinfo=UTC).timestamp())
    except ValueError:
        return None


def month_starts(a, b):
    """Month-start instants from a (a month start) through b (a month start), inclusive."""
    out, d = [], datetime.datetime.fromtimestamp(a, UTC)
    while True:
        t = int(d.timestamp())
        out.append(t)
        if t >= b:
            return out
        d = datetime.datetime(d.year + (d.month == 12), d.month % 12 + 1, 1, tzinfo=UTC)


def first_month_start_at_or_after(t):
    d = datetime.datetime.fromtimestamp(t, UTC)
    if d.day == 1 and d.hour == 0 and d.minute == 0 and d.second == 0:
        return t
    return int(datetime.datetime(d.year + (d.month == 12), d.month % 12 + 1, 1, tzinfo=UTC).timestamp())


def num(x):
    """A finite float from a JSON number or a decimal string; None otherwise (booleans are rejected)."""
    if isinstance(x, bool):
        return None
    if isinstance(x, (int, float)):
        v = float(x)
    elif isinstance(x, str) and re.match(r'^[+-]?(\d+(\.\d*)?|\.\d+)([eE][+-]?\d+)?$', x.strip()):
        v = float(x.strip())
    else:
        return None
    return v if math.isfinite(v) else None


def mean(v):
    return math.fsum(v) / len(v) if v else None


def mulberry32(seed):
    state = [seed & 0xFFFFFFFF]

    def rnd():
        state[0] = (state[0] + 0x6D2B79F5) & 0xFFFFFFFF
        t = state[0]
        t = ((t ^ (t >> 15)) * (t | 1)) & 0xFFFFFFFF
        t ^= (t + (((t ^ (t >> 7)) * (t | 61)) & 0xFFFFFFFF)) & 0xFFFFFFFF
        return ((t ^ (t >> 14)) & 0xFFFFFFFF) / 4294967296.0
    return rnd


def body_bytes(rq):
    """Request body bytes exactly as sent: canonical JSON of the plan's body object, or None."""
    if rq.get('body') is None:
        return None
    return json.dumps(rq['body'], sort_keys=True, separators=(',', ':')).encode('utf-8')


def read_receipts(run_dir, problems, tag):
    p = os.path.join(run_dir, 'receipts.ndjson')
    if not os.path.isfile(p):
        problems.append('%s: receipts.ndjson missing' % tag)
        return []
    out = []
    for i, ln in enumerate(open(p, 'rb').read().decode('utf-8').split('\n')):
        if not ln:
            continue
        try:
            out.append(json.loads(ln))
        except ValueError:
            problems.append('%s: receipts line %d is not JSON' % (tag, i + 1))
    return out


# ---------------- parsers ----------------
def parse_sol(path, problems):
    text = open(path, 'rb').read().decode('utf-8')
    lines = text.split('\n')
    if lines and lines[-1] == '':
        lines.pop()
    if not lines or lines[0].strip() != SOL_HEADER:
        problems.append('sol: header is not %s' % SOL_HEADER)
        return {}
    rows, prev = {}, None
    for i, ln in enumerate(lines[1:], 2):
        f = ln.strip().split(',')
        if len(f) != 6:
            problems.append('sol line %d: %d fields' % (i, len(f)))
            continue
        try:
            t = int(f[0])
        except ValueError:
            problems.append('sol line %d: hour_start_unix' % i)
            continue
        o, h, lo, c = (num(x) for x in f[1:5])
        if None in (o, h, lo, c) or min(o, h, lo, c) <= 0 or h < max(o, c, lo) or lo > min(o, c):
            problems.append('sol line %d: OHLC' % i)
            continue
        if t % HOUR or (prev is not None and t <= prev):
            problems.append('sol line %d: hour order' % i)
            continue
        rows[t] = (o, h, lo, c)
        prev = t
    return rows


def parse_binance(dir_path, names, problems):
    ev = {}
    for name in names:
        text = open(os.path.join(dir_path, name), 'rb').read().decode('utf-8').replace('\r\n', '\n')
        lines = text.split('\n')
        if lines and lines[-1] == '':
            lines.pop()
        if not lines or lines[0] != BINANCE_HEADER:
            problems.append('binance %s: header' % name)
            continue
        for i, ln in enumerate(lines[1:], 2):
            f = ln.split(',')
            if len(f) != 3:
                problems.append('binance %s line %d: fields' % (name, i))
                continue
            try:
                ms = int(f[0])
            except ValueError:
                problems.append('binance %s line %d: calc_time' % (name, i))
                continue
            rate, iv = num(f[2]), num(f[1])
            if rate is None or iv is None or iv <= 0 or abs(rate) > FUNDING_ABS_MAX:
                problems.append('binance %s line %d: rate or interval' % (name, i))
                continue
            s = int(round(ms / 1000.0))
            hb = (s + HOUR // 2) // HOUR * HOUR
            if abs(s - hb) > 60:
                problems.append('binance %s line %d: settlement %s is not within 60 s of an hour' % (name, i, iso_t(s)))
                continue
            if hb in ev and ev[hb] != rate:
                problems.append('binance: conflicting duplicate settlement %s' % iso_t(hb))
                continue
            ev[hb] = rate
    return ev


def parse_kobe(bodies, problems):
    obs = {}
    for rid, b in bodies:
        try:
            d = json.loads(b)
        except ValueError:
            problems.append('%s: body is not JSON' % rid)
            continue
        rs = d.get('ratios') if isinstance(d, dict) else None
        if not isinstance(rs, list):
            problems.append('%s: no ratios array' % rid)
            continue
        for j, e in enumerate(rs):
            v = num(e.get('data')) if isinstance(e, dict) else None
            t = parse_iso(e.get('date')) if isinstance(e, dict) else None
            if v is None or t is None:
                problems.append('%s: entry %d unreadable' % (rid, j))
                continue
            if not RATIO_MIN <= v <= RATIO_MAX:
                problems.append('%s: ratio %r at %s outside [%s, %s]' % (rid, v, iso_t(t), RATIO_MIN, RATIO_MAX))
                continue
            if t in obs and obs[t] != v:
                problems.append('kobe: conflicting duplicate at %s' % iso_t(t))
                continue
            obs[t] = v
    return sorted(obs.items())


def parse_fred(body, problems):
    text = body.decode('utf-8-sig').replace('\r\n', '\n')
    lines = [ln for ln in text.split('\n') if ln != '']
    if not lines or lines[0].split(',') not in (['DATE', 'DTB3'], ['observation_date', 'DTB3']):
        problems.append('fred: header')
        return {}
    vals = {}
    for i, ln in enumerate(lines[1:], 2):
        f = ln.split(',')
        if len(f) != 2 or day_key(f[0]) is None:
            problems.append('fred line %d: row' % i)
            continue
        if f[1].strip() in ('.', ''):
            continue
        v = num(f[1])
        if v is None or not 0.0 <= v <= 20.0:
            problems.append('fred line %d: value' % i)
            continue
        vals[day_key(f[0])] = v
    return vals


def fred_is_csv(body):
    first = body.decode('utf-8-sig', errors='replace').replace('\r\n', '\n').split('\n', 1)[0]
    return first.split(',') in (['DATE', 'DTB3'], ['observation_date', 'DTB3'])


def select_instrument(body, problems):
    """Frozen US-venue rule: is_perp true, contract_unit naming SOL/Solana, contract_size 5; the earliest first trading
    session date wins; a tie on that date is ambiguous (no instrument)."""
    try:
        arr = json.loads(body)
    except ValueError:
        problems.append('instruments: body is not JSON')
        return None, []
    if not isinstance(arr, list):
        problems.append('instruments: body is not an array')
        return None, []
    cands = []
    for ins in arr:
        if not isinstance(ins, dict) or ins.get('is_perp') is not True:
            continue
        if not re.search(r'\bsol(ana)?\b', str(ins.get('contract_unit') or ''), re.I):
            continue
        if num(ins.get('contract_size')) != CONTRACT_SOL:
            continue
        sym, first, last = ins.get('symbol'), ins.get('first_trading_session_date'), ins.get('last_trading_session_date')
        if not isinstance(sym, str) or not re.match(r'^[A-Z0-9]{2,16}$', sym) or day_key(first) is None:
            problems.append('instruments: a SOL perp candidate has an unreadable symbol or first session date')
            continue
        cands.append({'symbol': sym, 'first': first, 'last': last if day_key(last) is not None else None,
                      'product_code': ins.get('product_code'), 'instrument_id': ins.get('instrument_id'),
                      'funding_interval_minutes': ins.get('funding_interval_minutes'), 'contract_unit': ins.get('contract_unit')})
    cands.sort(key=lambda c: (c['first'], c['symbol']))
    if not cands:
        return None, cands
    if len(cands) > 1 and cands[1]['first'] == cands[0]['first']:
        problems.append('instruments: two SOL perp candidates share the earliest first session date')
        return None, cands
    return cands[0], cands


def parse_cde(bodies, symbol, problems):
    ev = {}
    for rid, b in bodies:
        try:
            arr = json.loads(b)
        except ValueError:
            problems.append('%s: body is not JSON' % rid)
            continue
        if not isinstance(arr, list):
            problems.append('%s: body is not an array' % rid)
            continue
        for e in arr:
            if not isinstance(e, dict) or e.get('symbol') != symbol:
                problems.append('%s: an entry is not for %s' % (rid, symbol))
                continue
            r, t = num(e.get('funding_rate')), parse_iso(e.get('event_time'))
            if r is None or t is None or abs(r) > FUNDING_ABS_MAX:
                problems.append('%s: unreadable funding entry' % rid)
                continue
            hb = (t + HOUR // 2) // HOUR * HOUR
            if abs(t - hb) > 60:
                problems.append('%s: event_time %s is not on the hour' % (rid, iso_t(t)))
                continue
            if hb in ev and ev[hb] != r:
                problems.append('cde: conflicting duplicate at %s' % iso_t(hb))
                continue
            ev[hb] = r
    return ev


# ---------------- the frozen Phase-2 rule (imported by capture_009.py) ----------------
def plan2(phase1_dir, plan):
    problems = []
    recs = read_receipts(phase1_dir, problems, 'phase1')
    rec = [r for r in recs if r.get('id') == 'cde-instruments']
    if len(rec) != 1 or rec[0].get('status') != 200 or rec[0].get('error'):
        return {'status': 'US_SKIPPED_INSTRUMENTS_NOT_RETRIEVED', 'requests': [], 'problems': problems}
    body = open(os.path.join(phase1_dir, 'raw', rec[0]['file']), 'rb').read()
    if sha_bytes(body) != rec[0].get('sha256'):
        return {'status': 'US_SKIPPED_INSTRUMENTS_BODY_MISMATCH', 'requests': [], 'problems': problems}
    sel, cands = select_instrument(body, problems)
    if sel is None:
        return {'status': 'US_SKIPPED_NO_UNIQUE_INSTRUMENT', 'candidates': cands, 'requests': [], 'problems': problems}
    d0 = max(sel['first'], plan['phase2']['session_date_first_min'])
    d1 = min(sel['last'] or plan['phase2']['session_date_last'], plan['phase2']['session_date_last'])
    dates, t = [], day_key(d0)
    while t is not None and t <= day_key(d1):
        dates.append(iso_day(t))
        t += DAY
    if not dates:
        return {'status': 'US_SKIPPED_NO_SESSION_DATES', 'selected': sel, 'candidates': cands, 'requests': [], 'problems': problems}
    if len(dates) > plan['phase2']['max_requests']:
        return {'status': 'US_SKIPPED_PLAN_TOO_LARGE', 'selected': sel, 'candidates': cands, 'requests': [], 'problems': problems}
    reqs = [{'id': 'cde-funding-%03d' % i, 'method': 'GET', 'body': None,
             'url': '%s?symbol=%s&trading_session_date=%s' % (plan['phase2']['url'], sel['symbol'], d)} for i, d in enumerate(dates)]
    return {'status': 'PHASE2_PLAN_READY', 'selected': sel, 'candidates': cands, 'requests': reqs, 'problems': problems}


# ---------------- stage A: provenance and capture custody ----------------
def check_list(pdir, problems):
    p = os.path.join(pdir, LIST_NAME)
    if not os.path.isfile(p):
        problems.append('frozen list %s missing' % LIST_NAME)
        return None
    for ln in open(p, encoding='utf-8').read().split('\n'):
        if not ln.strip():
            continue
        h, name = ln.split(None, 1)
        name = name.strip().lstrip('*')
        q = os.path.join(pdir, name)
        if not os.path.isfile(q) or sha_file(q) != h:
            problems.append('frozen list: %s does not match' % name)
    return sha_file(p)


def check_run(run_dir, reqs, problems, tag, digests, root):
    recs = read_receipts(run_dir, problems, tag)
    sp = os.path.join(run_dir, 'STOPPED.json')
    stopped = json.load(open(sp)) if os.path.isfile(sp) else None
    if stopped is None:
        problems.append('%s: STOPPED.json missing' % tag)
    elif stopped.get('reads') != len(recs):
        problems.append('%s: STOPPED reads %r != %d receipts' % (tag, stopped.get('reads'), len(recs)))
    for i, r in enumerate(recs):
        if r.get('index') != i or i >= len(reqs):
            problems.append('%s: receipt %d out of plan order' % (tag, i))
            continue
        rq = reqs[i]
        bb = body_bytes(rq)
        if (r.get('id'), r.get('method'), r.get('url')) != (rq['id'], rq['method'], rq['url']) or \
                r.get('request_body_sha256') != (sha_bytes(bb) if bb is not None else None):
            problems.append('%s: receipt %d does not match the plan' % (tag, i))
        p = os.path.join(run_dir, 'raw', r.get('file') or '?')
        if not os.path.isfile(p) or sha_file(p) != r.get('sha256'):
            problems.append('%s: body %s does not match its receipt' % (tag, r.get('file')))
        else:
            digests[os.path.relpath(p, root)] = r.get('sha256')
    return recs, stopped


def stage_a(root, cfg, pdir):
    problems, digests = [], {}
    list_sha = check_list(pdir, problems)
    s = cfg['sol']
    sp = os.path.join(root, s['path'])
    if not os.path.isfile(sp) or sha_file(sp) != s['sha256']:
        problems.append('sol csv does not match its pin')
    else:
        digests[s['path']] = s['sha256']
    b = cfg['binance']
    bd = os.path.join(root, b['dir'])
    texts = []
    for name in b['files']:
        q = os.path.join(bd, name)
        if not os.path.isfile(q) or sha_file(q) != b['files'][name]:
            problems.append('binance file %s does not match its pin' % name)
            continue
        texts.append(open(q, 'rb').read())
        digests[b['dir'] + '/' + name] = b['files'][name]
    if len(texts) == len(b['files']) and sha_bytes(b'\x00'.join(texts)) != b['nul_joined_sha256']:
        problems.append('binance NUL-joined digest does not match its pin')
    for k in ('provenance', 'encoded'):
        q = os.path.join(root, b[k]['path'])
        if not os.path.isfile(q) or sha_file(q) != b[k]['sha256']:
            problems.append('binance %s file does not match its pin' % k)
    plan_p = os.path.join(pdir, cfg['capture']['plan'])
    plan = json.load(open(plan_p)) if os.path.isfile(plan_p) else None
    if plan is None or sha_file(plan_p) != cfg['capture']['plan_sha256']:
        problems.append('capture plan does not match its pin')
    cap = os.path.join(root, cfg['capture']['dir'])
    rec_p = os.path.join(cap, 'capture-record-009.json')
    info = {'list_sha256': list_sha}
    if not os.path.isfile(rec_p) or plan is None:
        problems.append('capture record or plan absent')
        return {'pass': False, 'problems': problems}, digests, info, None, None
    rec = json.load(open(rec_p))
    info['capture_record'] = {'sha256': sha_file(rec_p), 'stopped_at': rec.get('stopped_at'), 'utc': rec.get('utc'),
                              'phase1_status': rec.get('phase1_status'), 'phase2_status': rec.get('phase2_status'),
                              'files': len(rec.get('files_sha256') or {})}
    own = sha_file(os.path.abspath(__file__))
    tools = rec.get('tools_sha256') or {}
    if rec.get('protocol') != PROTOCOL or tools.get(CAPTURE_TOOL) != CAPTURE_SHA256 or tools.get('p009.py') != own:
        problems.append('capture record: protocol or tool hashes are not the frozen ones')
    if rec.get('sha256_list') != list_sha:
        problems.append('capture record: frozen list sha256 differs')
    listed = rec.get('files_sha256') or {}
    on_disk = set()
    for r_, ds, fs in os.walk(cap):
        for fn in fs:
            rel = os.path.relpath(os.path.join(r_, fn), cap)
            if rel != 'capture-record-009.json':
                on_disk.add(rel)
    if set(listed) != on_disk:
        problems.append('capture record: listed files differ from the files on disk')
    for rel, h in listed.items():
        q = os.path.join(cap, rel)
        if not os.path.isfile(q) or sha_file(q) != h:
            problems.append('capture record: %s does not match' % rel)
    p1 = os.path.join(cap, 'phase1-run-001')
    recs1, st1 = check_run(p1, plan['phase1']['requests'], problems, 'phase1', digests, root)
    pl2_p = os.path.join(cap, 'plan2-001', 'phase2-request-plan-009.json')
    pl2 = json.load(open(pl2_p)) if os.path.isfile(pl2_p) else None
    recs2, us_problems = [], []
    if pl2 is not None:
        again = plan2(p1, plan)
        if canonical(again) != canonical(pl2):
            problems.append('plan2 is not reproduced by the frozen rule')
        if pl2.get('status') == 'PHASE2_PLAN_READY':
            p2 = os.path.join(cap, 'phase2-run-001')
            if os.path.isdir(p2):
                recs2, st2 = check_run(p2, pl2['requests'], problems, 'phase2', digests, root)
            else:
                us_problems.append('phase-2 run directory absent')
    return {'pass': not problems, 'problems': problems[:50], 'n_problems': len(problems)}, digests, info, \
        {'plan': plan, 'recs1': recs1, 'p1': p1, 'plan2': pl2, 'recs2': recs2, 'p2': os.path.join(cap, 'phase2-run-001'),
         'us_problems': us_problems}, rec


# ---------------- stage B: series and gates ----------------
def price_path(rows, t_start, t_end, problems):
    """(t, close, high) for t = t_start .. t_end hourly: close and high of the candle ending at t; a missing candle carries the
    previous close forward with high = close."""
    out, missing, prev = [], 0, None
    c0 = t_start - HOUR
    for k in range(7):
        if c0 - k * HOUR in rows:
            prev = rows[c0 - k * HOUR][3]
            break
    if prev is None:
        problems.append('sol: no candle within 7 hours before %s' % iso_t(t_start))
        return [], 0
    out.append((t_start, prev, prev))
    for t in range(t_start + HOUR, t_end + 1, HOUR):
        c = rows.get(t - HOUR)
        if c is None:
            missing += 1
            out.append((t, prev, prev))
        else:
            out.append((t, c[3], c[1]))
            prev = c[3]
    return out, missing


def ratio_path(obs, T, problems, tag):
    """As-of ratio at every hour of T; staleness is checked at every 00:00 UTC; the as-of series may not fall by more than
    RATIO_DROP_TOL between consecutive hours."""
    out, j, cur, cur_t, worst = [], -1, None, None, 0
    for (t, _, _) in T:
        while j + 1 < len(obs) and obs[j + 1][0] <= t:
            j += 1
            cur_t, cur = obs[j]
        if cur is None:
            problems.append('%s: no ratio observation at or before %s' % (tag, iso_t(t)))
            return []
        if t % DAY == 0:
            worst = max(worst, t - cur_t)
        if out and cur < out[-1] * (1 - RATIO_DROP_TOL):
            problems.append('%s: ratio falls by more than %s at %s' % (tag, RATIO_DROP_TOL, iso_t(t)))
        out.append(cur)
    if worst > RATIO_STALE_MAX:
        problems.append('%s: ratio stale by %.2f days at a 00:00 UTC mark (max %d)' % (tag, worst / DAY, RATIO_STALE_MAX // DAY))
    return out


def cash_path(vals, t_start, t_end, problems, tag):
    days = sorted(vals)
    out, j, worst = {}, -1, 0
    for d in range(t_start, t_end, DAY):
        while j + 1 < len(days) and days[j + 1] <= d:
            j += 1
        if j < 0:
            problems.append('%s: no T-bill observation at or before %s' % (tag, iso_day(d)))
            return {}
        worst = max(worst, d - days[j])
        out[d] = vals[days[j]] / 100.0 / 365.0
    if worst > CASH_STALE_MAX:
        problems.append('%s: T-bill rate stale by %d days' % (tag, worst // DAY))
    return out


def fund_gaps(ev, t_start, t_end):
    ts = sorted(t for t in ev if t_start < t < t_end)
    pts = [t_start] + ts + [t_end]
    return ts, max(b - a for a, b in zip(pts[:-1], pts[1:]))


# ---------------- stage C: the carry engine ----------------
def simulate(T, R, fund, cost, prm=PRM, contract=None, capital=1.0):
    """T: [(t, close, high)] hourly from t_start to t_end; R: as-of ratios aligned with T; fund: {instant: rate}, applied for
    t_start < t < t_end; cost: (JitoSOL leg, perp leg) per side. contract=None is divisible; otherwise the short is a whole
    number of contracts (at least one). Returns marks at every 00:00 (equity before any rebalance), the exit equity and a
    component breakdown whose sum equals the equity change."""
    cs, cp = cost
    mt, ml, mh, mm, dmax, lp = (prm[k] for k in ('m_target', 'm_low', 'm_high', 'maintenance', 'drift_max', 'liq_penalty'))
    t_start, t_end = T[0][0], T[-1][0]

    def target(E, Rx, P):
        L = E / (1.0 + mt)
        if contract is None:
            Q = L / P
        else:
            Q = contract * max(1, int(math.floor(L / P / contract + 0.5)))
        return L / (Rx * P), Q, L

    def drifted(J, Q, Rx):
        if contract is None:
            return abs(Q - J * Rx) / (J * Rx) > dmax
        return contract * max(1, int(math.floor(J * Rx / contract + 0.5))) != Q

    P0, R0 = T[0][1], R[0]
    J, Q, L = target(capital, R0, P0)
    c = cs * L + cp * Q * P0
    M = capital - L - c
    comp = {'staking': 0.0, 'funding': 0.0, 'costs': c, 'liquidation_penalties': 0.0}
    marks = {t_start: capital}
    events = [{'t': iso_t(t_start), 'kind': 'open', 'cost': c}]
    liq = nreb = 0
    Pp, Rp = P0, R0
    for k in range(1, len(T)):
        t, P, Hh = T[k]
        Rk = R[k]
        comp['staking'] += J * (Rk - Rp) * P
        if Q > 0:
            Hx = max(Hh, Pp)
            Pl = None
            if M < mm * Q * Pp:
                Pl = Pp
            elif M - Q * (Hx - Pp) < mm * Q * Hx:
                Pl = (M + Q * Pp) / (Q * (1.0 + mm))
            if Pl is not None:
                M -= Q * (Pl - Pp)
                pen, cc = lp * Q * Pl, cp * Q * Pl
                M -= pen + cc
                comp['liquidation_penalties'] += pen
                comp['costs'] += cc
                events.append({'t': iso_t(t), 'kind': 'liquidation', 'price': Pl, 'penalty': pen, 'cost': cc})
                liq += 1
                Q = 0.0
            else:
                M -= Q * (P - Pp)
        if t < t_end and t in fund and Q > 0:
            f = fund[t] * Q * P
            M += f
            comp['funding'] += f
        if t % DAY == 0:
            E = J * Rk * P + M
            marks[t] = E
            if t < t_end:
                reason = None
                if Q <= 0:
                    reason = 'rehedge_after_liquidation'
                elif M / (Q * P) < ml:
                    reason = 'margin_low'
                elif M / (Q * P) > mh:
                    reason = 'margin_high'
                elif drifted(J, Q, Rk):
                    reason = 'hedge_drift'
                if reason:
                    J2, Q2, L2 = target(E, Rk, P)
                    cc = cs * abs(L2 - J * Rk * P) + cp * abs(Q2 - Q) * P
                    J, Q = J2, Q2
                    M = E - L2 - cc
                    comp['costs'] += cc
                    nreb += 1
                    events.append({'t': iso_t(t), 'kind': 'rebalance', 'reason': reason, 'cost': cc})
        Pp, Rp = P, Rk
    PN, RN = T[-1][1], R[-1]
    xc = cs * J * RN * PN + cp * Q * PN
    comp['costs'] += xc
    E_final = J * RN * PN + M - xc
    events.append({'t': iso_t(t_end), 'kind': 'exit', 'cost': xc})
    comp['hedge_and_price_residual'] = (E_final - capital) - comp['staking'] - comp['funding'] + comp['costs'] + comp['liquidation_penalties']
    return {'marks': marks, 'E_final': E_final, 'components': comp, 'liquidations': liq, 'rebalances': nreb, 'events': events,
            'capital': capital}


def month_rows(sim, cash, t_start, t_end):
    rows = []
    b = month_starts(t_start, t_end)
    for a, c in zip(b[:-1], b[1:]):
        Ea = sim['marks'][a]
        Ec = sim['E_final'] if c == t_end else sim['marks'][c]
        cm = 1.0
        for d in range(a, c, DAY):
            cm *= 1.0 + cash[d]
        rows.append({'month': ym(a), 'r': Ec / Ea - 1.0, 'cash': cm - 1.0, 'x': Ec / Ea - cm})
    return rows


def max_drawdown(sim, t_start, t_end):
    seq = [sim['marks'][t] for t in range(t_start, t_end, DAY)] + [sim['E_final']]
    peak, worst = seq[0], 0.0
    for e in seq:
        peak = max(peak, e)
        worst = min(worst, e / peak - 1.0)
    return worst


def block_boot(x, reps=BOOT_REPS, seed=BOOT_SEED, block=BOOT_BLOCK):
    """Circular block bootstrap of the mean: ceil(n/block) uniform block starts per replicate, blocks wrap around, truncated
    to n; percentile interval sorted[floor(q*(reps-1)+0.5)], q = 0.025 and 0.975."""
    n = len(x)
    if n == 0:
        return {'lo95': None, 'hi95': None}
    rnd = mulberry32(seed)
    nb = -(-n // block)
    means = []
    for _ in range(reps):
        vals = []
        for _ in range(nb):
            s = int(rnd() * n)
            vals.extend(x[(s + j) % n] for j in range(block))
        means.append(math.fsum(vals[:n]) / n)
    means.sort()
    return {'lo95': means[int(math.floor(0.025 * (reps - 1) + 0.5))], 'hi95': means[int(math.floor(0.975 * (reps - 1) + 0.5))]}


def summarize(sim, rows, t_start, t_end):
    x = [r['x'] for r in rows]
    n = len(x)
    h = n // 2
    rest = sorted(x)[:-TOP_DROP] if n > TOP_DROP else []
    return {'months': n, 'mean_x': mean(x), 'annualized_mean_x': 12.0 * mean(x) if n else None,
            'sd_x': math.sqrt(math.fsum((v - mean(x)) ** 2 for v in x) / (n - 1)) if n > 1 else None,
            'ci_x': block_boot(x), 'mean_x_half1': mean(x[:h]), 'mean_x_half2': mean(x[h:]), 'n_half1': h, 'n_half2': n - h,
            'mean_x_without_top3': mean(rest), 'mean_r': mean([r['r'] for r in rows]), 'mean_cash': mean([r['cash'] for r in rows]),
            'total_return': sim['E_final'] / sim['capital'] - 1.0, 'max_drawdown_daily': max_drawdown(sim, t_start, t_end),
            'liquidations': sim['liquidations'], 'rebalances': sim['rebalances'],
            'components_over_capital': {k: v / sim['capital'] for k, v in sim['components'].items()},
            'worst_month_x': min(x) if x else None, 'best_month_x': max(x) if x else None}


# ---------------- outputs ----------------
def write(path, text):
    with open(path, 'x', encoding='utf-8', newline='') as f:
        f.write(text)
    return sha_file(path)


def clean(o):
    if isinstance(o, float):
        return o if math.isfinite(o) else None
    if isinstance(o, dict):
        return {k: clean(v) for k, v in o.items()}
    if isinstance(o, list):
        return [clean(v) for v in o]
    return o


def months_csv(rows):
    return 'month,r,cash,x\n' + ''.join('%s,%r,%r,%r\n' % (r['month'], r['r'], r['cash'], r['x']) for r in rows)


def daily_csv(sim, t_start, t_end):
    return 'day_utc,equity_mark\n' + ''.join('%s,%r\n' % (iso_day(t), sim['marks'][t]) for t in range(t_start, t_end + 1, DAY)) + \
        'exit,%r\n' % sim['E_final']


def events_csv(sim):
    return 't_utc,kind,detail,cost\n' + ''.join('%s,%s,%s,%r\n' % (e['t'], e['kind'], e.get('reason', e.get('price', '')),
                                                                    e.get('cost', 0.0)) for e in sim['events'])


# ---------------- main ----------------
def analyze(root, cfg_path, out):
    os.makedirs(out, exist_ok=False)
    started = datetime.datetime.now(UTC).isoformat()
    cfg = json.load(open(cfg_path))
    pdir = os.path.dirname(os.path.abspath(cfg_path))
    res = {'protocol': PROTOCOL, 'version': VERSION, 'code_sha256': sha_file(os.path.abspath(__file__)),
           'inputs_config_sha256': sha_file(cfg_path), 'qualification': QUALIFICATION,
           'design': {'primary_window': [iso_t(T0), iso_t(T1)], 'params': PRM, 'costs_per_side': COSTS,
                      'bootstrap': {'reps': BOOT_REPS, 'seed': BOOT_SEED, 'block_months': BOOT_BLOCK, 'prng': 'mulberry32',
                                    'method': 'circular block', 'interval': 'sorted[floor(q*(R-1)+0.5)], q = 0.025, 0.975'},
                      'hurdle_annual': HURDLE_ANNUAL, 'maxdd_min': MAXDD_MIN, 'us_min_months': US_MIN_MONTHS,
                      'us_coverage_min': US_COVERAGE_MIN,
                      'cash': 'FRED DTB3 percent / 100 / 365 per calendar day, as of 00:00 UTC; %.2f%% a year if the CSV is not retrieved' % CASH_FALLBACK_PERCENT}}
    gA, digests, info, ctx, rec = stage_a(root, cfg, pdir)
    res['gates'] = {'A': gA}
    res['inputs_sha256'] = digests
    res['capture'] = info
    outs = {}

    def finish(decision, criteria=None):
        res['criteria'] = criteria
        res['decision'] = decision
        res['outputs_sha256'] = outs
        res['results_canonical_sha256'] = sha_bytes(canonical(clean(res)).encode())
        write(os.path.join(out, 'results.json'), json.dumps(clean(res), indent=1, sort_keys=True, allow_nan=False) + '\n')
        write(os.path.join(out, 'run-info.json'), json.dumps({'started_utc': started, 'finished_utc': datetime.datetime.now(UTC).isoformat(),
                                                              'python': sys.version, 'platform': platform.platform(),
                                                              'excluded_from_digests': True}, indent=1) + '\n')
        print(json.dumps({'decision': decision, 'results_canonical_sha256': res['results_canonical_sha256']}))
        return res

    if not gA['pass']:
        return finish('INCOMPLETE (data gate: A provenance/custody)')
    # ---- B: series and gates (primary)
    pb = []
    sol = parse_sol(os.path.join(root, cfg['sol']['path']), pb)
    fund_b = parse_binance(os.path.join(root, cfg['binance']['dir']), sorted(cfg['binance']['files']), pb)
    plan, recs1, p1 = ctx['plan'], ctx['recs1'], ctx['p1']
    kobe_bodies, fred_body, ok1 = [], None, True
    for r in recs1:
        if r.get('id') == 'fred-dtb3' and (r.get('status') != 200 or r.get('error')):
            continue
        if r.get('id', '').startswith('kobe-') or r.get('id') == 'fred-dtb3':
            if r.get('status') != 200 or r.get('error'):
                pb.append('%s: status %r' % (r.get('id'), r.get('status')))
                ok1 = False
                continue
            b = open(os.path.join(p1, 'raw', r['file']), 'rb').read()
            if r['id'] == 'fred-dtb3':
                fred_body = b
            else:
                kobe_bodies.append((r['id'], b))
    need = [q['id'] for q in plan['phase1']['requests'] if q['id'].startswith('kobe-')]
    if sorted(r.get('id') for r in recs1 if r.get('id') in need) != sorted(need):
        pb.append('phase1: not every primary request has a receipt')
        ok1 = False
    obs = parse_kobe(kobe_bodies, pb) if ok1 else []
    if fred_body is None or not fred_is_csv(fred_body):
        cash_source, fred = 'fallback constant %.2f%% a year (the FRED DTB3 CSV was not retrieved)' % CASH_FALLBACK_PERCENT, {}
    else:
        cash_source, fred = 'FRED DTB3', parse_fred(fred_body, pb)
    T, missing = price_path(sol, T0, T1, pb)
    n_hours = (T1 - T0) // HOUR
    if missing > SOL_MISSING_MAX * n_hours:
        pb.append('sol: %d missing candles in the primary window (max %.1f)' % (missing, SOL_MISSING_MAX * n_hours))
    R = ratio_path(obs, T, pb, 'ratio') if T and obs else []
    if cash_source == 'FRED DTB3':
        cash = cash_path(fred, T0, T1, pb, 'cash') if fred else {}
    else:
        cash = {d: CASH_FALLBACK_PERCENT / 100.0 / 365.0 for d in range(T0, T1, DAY)}
    ts_b, gap_b = fund_gaps(fund_b, T0, T1)
    if gap_b > FUND_GAP_MAX:
        pb.append('binance: funding gap of %.2f h in the primary window (max 8h05m)' % (gap_b / HOUR))
    res['gates']['B'] = {'pass': not pb and bool(R) and bool(cash), 'problems': pb[:50], 'n_problems': len(pb),
                         'sol_missing_candles_primary': missing, 'primary_hours': n_hours, 'binance_events_primary': len(ts_b),
                         'binance_max_gap_hours': gap_b / HOUR, 'ratio_observations': len(obs), 'tbill_days': len(fred),
                         'cash_source': cash_source}
    if not res['gates']['B']['pass']:
        return finish('INCOMPLETE (data gate: B series)')
    # ---- C/D: primary
    prim = {}
    sims = {}
    for sc in ('S0', 'S1', 'S3'):
        sims[sc] = simulate(T, R, fund_b, COSTS[sc])
        rows = month_rows(sims[sc], cash, T0, T1)
        prim[sc] = summarize(sims[sc], rows, T0, T1)
        if sc == 'S1':
            prim_rows = rows
    fo = simulate(T, [1.0] * len(T), fund_b, COSTS['S1'])
    prim['funding_only_S1'] = summarize(fo, month_rows(fo, cash, T0, T1), T0, T1)
    res['primary'] = prim
    outs['monthly-primary-S1.csv'] = write(os.path.join(out, 'monthly-primary-S1.csv'), months_csv(prim_rows))
    outs['daily-primary-S1.csv'] = write(os.path.join(out, 'daily-primary-S1.csv'), daily_csv(sims['S1'], T0, T1))
    outs['events-primary-S1.csv'] = write(os.path.join(out, 'events-primary-S1.csv'), events_csv(sims['S1']))
    S = prim['S1']
    C = {'C1_excess_ci_above_zero': S['mean_x'] > 0 and S['ci_x']['lo95'] > 0,
         'C2_economic_hurdle_2pct': S['annualized_mean_x'] >= HURDLE_ANNUAL,
         'C3_both_halves': S['mean_x_half1'] > 0 and S['mean_x_half2'] > 0,
         'C4_stress_costs_S3': prim['S3']['mean_x'] > 0,
         'C5_no_liquidation': S['liquidations'] == 0,
         'C6_drawdown_within_10pct': S['max_drawdown_daily'] >= MAXDD_MIN,
         'C7_not_top3_driven': S['mean_x_without_top3'] is not None and S['mean_x_without_top3'] > 0}
    # ---- US venue window
    us = {'gate': {'pass': False, 'problems': list(ctx['us_problems'])}}
    pl2 = ctx['plan2']
    if pl2 is None:
        us['gate']['problems'].append('plan2 absent (capture stopped before it)')
    elif pl2.get('status') != 'PHASE2_PLAN_READY':
        us['gate']['problems'].append('plan2 status %s' % pl2.get('status'))
    else:
        sel = pl2['selected']
        up = []
        if num(sel.get('funding_interval_minutes')) != 60.0:
            up.append('selected instrument funding_interval_minutes %r is not 60' % sel.get('funding_interval_minutes'))
        bodies = []
        for r in ctx['recs2']:
            if r.get('status') == 200 and not r.get('error'):
                bodies.append((r['id'], open(os.path.join(ctx['p2'], 'raw', r['file']), 'rb').read()))
        fund_c = parse_cde(bodies, sel['symbol'], up)
        u0 = first_month_start_at_or_after(day_key(sel['first']) + US_START_BUFFER_DAYS * DAY)
        n_us = len(month_starts(u0, T1)) - 1 if u0 < T1 else 0
        hours = list(range(u0 + HOUR, T1, HOUR)) if u0 < T1 else []
        cov = (sum(1 for t in hours if t in fund_c) / len(hours)) if hours else 0.0
        us.update({'selected': sel, 'candidates': pl2.get('candidates'), 'window': [iso_t(u0), iso_t(T1)], 'months': n_us,
                   'hours_with_funding': sum(1 for t in hours if t in fund_c), 'hours': len(hours), 'coverage': cov,
                   'requests': len(pl2['requests']), 'receipts': len(ctx['recs2']),
                   'non_200': sum(1 for r in ctx['recs2'] if r.get('status') != 200 or r.get('error'))})
        if n_us < US_MIN_MONTHS:
            up.append('US window has %d full months (min %d)' % (n_us, US_MIN_MONTHS))
        if cov < US_COVERAGE_MIN:
            up.append('US funding covers %.4f of hours (min %.2f)' % (cov, US_COVERAGE_MIN))
        us['gate']['problems'] += up
        us['gate']['pass'] = not us['gate']['problems']
        if us['gate']['pass']:
            k0 = (u0 - T0) // HOUR
            TU, RU = T[k0:], R[k0:]
            us_s = {}
            for sc in ('S1', 'S3'):
                sim = simulate(TU, RU, fund_c, COSTS[sc])
                rows = month_rows(sim, cash, u0, T1)
                us_s[sc] = summarize(sim, rows, u0, T1)
                if sc == 'S1':
                    outs['monthly-us-S1.csv'] = write(os.path.join(out, 'monthly-us-S1.csv'), months_csv(rows))
            simb = simulate(TU, RU, fund_b, COSTS['S1'])
            us_s['binance_funding_same_window_S1'] = summarize(simb, month_rows(simb, cash, u0, T1), u0, T1)
            for acct in ACCOUNTS:
                sim = simulate(TU, RU, fund_c, COSTS['S1'], contract=CONTRACT_SOL, capital=acct)
                us_s['integer_contracts_usd_%d' % int(acct)] = summarize(sim, month_rows(sim, cash, u0, T1), u0, T1)
            us['stats'] = us_s
    res['us'] = us
    C['C8_us_venue_positive'] = (us['stats']['S1']['mean_x'] > 0) if us['gate']['pass'] else None
    if any(v is False for v in C.values()):
        decision = 'NOT SUPPORTED'
    elif C['C8_us_venue_positive'] is None:
        decision = 'INCOMPLETE (US venue unverified: %s)' % '; '.join(us['gate']['problems'][:3])
    else:
        decision = SUPPORTED
    return finish(decision, C)


def main(argv):
    a = argv[1:]
    if len(a) != 7 or a[0] != 'analyze' or a[1] != '--data-root' or a[3] != '--inputs' or a[5] != '--out':
        sys.stderr.write(__doc__)
        return 2
    analyze(a[2], a[4], a[6])
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
