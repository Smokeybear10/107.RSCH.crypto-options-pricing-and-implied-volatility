#!/usr/bin/env python3
"""Protocol 009 v1.6: SOL staked carry. A pre-registered measurement of a paid premium (not alpha), for a US ~$10k account.

v1.6 is a repair of v1.5, answering its independent review (REPAIR REQUIRED, F1, N1-N7); v1.5 repaired v1.4, which repaired v1.3,
v1.2, v1.1 and v1.0 in turn. All earlier versions are preserved unchanged and were never run on real data.

Position (fixed before any outcome data was read):
  - long J JitoSOL, valued at R (SOL per JitoSOL, the stake pool's redemption ratio) times P (SOL/USD);
  - short Q SOL of a SOL perpetual, with margin cash M at the perp venue; equity E = J*R*P + M;
  - entry: L = E/(1 + 0.60) in JitoSOL, Q = L/P, M = E - L - costs (margin = 60% of the short notional);
  - every hour: the short is marked to the close; it is liquidated when the hour's high would take M below 25% of the short
    notional (closed at the breach price, 1% penalty plus the perp cost); funding events pay rate*Q*P to the short;
  - every 00:00 UTC: rebalance to the 60% target when the margin fraction is outside [0.45, 0.90], the hedge drifts more than 2%
    from J*R (integer contracts: when the nearest contract count changes), or the short was liquidated;
  - exit at the window end at both legs' costs.
Premium sources: Binance USD-M SOLUSDT funding (primary window 2022-12-01 .. 2026-11-01 UTC, on disk, exposed in earlier
studies) and Coinbase Derivatives' nano SOL perp-style funding (US window), the venue a US account can use. Staking: Jito's
public JitoSOL/SOL ratio. Cash: FRED DGS3MO (3-month Treasury, investment-yield basis). Missing Coinbase SOL candles are filled
from Binance SOLUSDT spot hourly klines (data.binance.vision, checksum-verified).

usage:
  python -B -I p009.py analyze --data-root DATA_ROOT --inputs PROTO/protocol-009-v1.6-inputs.json --out NEW_OUTPUT_DIR \\
      --record-pin CAPTURE_RECORD_SHA256 --list-pin FROZEN_LIST_SHA256
capture_009.py imports plan2() from this file. Nothing here sends a request. Standard library only.
"""
import datetime
import hashlib
import io
import json
import math
import os
import platform
import re
import sys
import urllib.parse
import zipfile

VERSION = 'p009-1.6'
PROTOCOL = '009 v1.6'
DAY, HOUR = 86400, 3600
UTC = datetime.timezone.utc


def k_of(y, m, d):
    return int(datetime.datetime(y, m, d, tzinfo=UTC).timestamp())


# ---------------- frozen design ----------------
STUDY = 'sol-staked-carry-20261126'
PROTO_NAME = 'protocol-009-v1.6'
CAPTURE_NAME = 'capture-009-v1.6'
LIST_NAME = 'protocol-009-v1.6.sha256'
INPUTS_NAME = 'protocol-009-v1.6-inputs.json'
RECORD = 'capture-record-009.json'
T0 = k_of(2022, 12, 1)            # primary window start (00:00 UTC)
T1 = k_of(2026, 11, 1)            # window end for both windows (exclusive instant; exit at T1)
US_FLOOR = '2025-08-01'           # Phase-2 session dates start no earlier; the US window starts no earlier than this + 2 days
US_START_BUFFER_DAYS = 2
PRM = {'m_target': 0.60, 'm_low': 0.45, 'm_high': 0.90, 'maintenance': 0.25, 'drift_max': 0.02, 'liq_penalty': 0.01}
MAINT_VARIANTS = [0.15, 0.35]     # descriptive only (primary; 0.35 also in the US window)
COSTS = {'S0': (0.0, 0.0), 'S1': (0.0025, 0.0025), 'S3': (0.0062, 0.0062)}   # per side, fraction of traded notional: (JitoSOL leg, perp leg)
BOOT_REPS, BOOT_SEED, BOOT_BLOCK = 10000, 9009, 6
HURDLE_ANNUAL = 0.02
MAXDD_MIN = -0.10
TOP_DROP = 3
US_MIN_MONTHS = 9
US_COVERAGE_MIN = 0.90
US_BAD_MAX_FRAC = 0.01            # bad US entries (see parse_cde), as a share of the window's hours
US_DAY_MIN_HOURS = 12             # every UTC day of the US window has funding events in at least 12 of its hours
US_FILL_QUANTILE = 0.01           # missing US hours are also filled at -A and +A, A = max |1st, 99th percentile| of observed rates
# A Phase-2 answer that is not a 200 JSON array (any status, a network error, null, an empty or non-array body) is a date with no
# events, counted by kind and reported; the coverage, per-day and monthly rules and the fill decide whether hours were lost.
US_SERVER_ERROR_MIN = 500         # capture exit 0 needs every Phase-2 answer below this status, with no network error,
US_EXIT0_FAILED_4XX = (401, 403, 407, 408, 429)   # and none of these refusals, timeouts or rate limits (after any retry)
US_MONTH_COVERAGE_MIN = 0.80      # every calendar month of the US window
PREM_MIN_DAYS, PREM_MIN_EVENTS_PER_DAY = 120, 12
PREM_CORR_MIN, PREM_BETA_BAND = 0.5, (0.5, 2.0)          # daily-mean regression, noise-corrected slope var(y)/cov(x, y)
PREM_LEVEL_T_MIN, PREM_RATIO_BAND = 5.0, (0.5, 2.0)      # mean rate / mean premium/24, when the mean premium is clear of 0
US_READINGS = ((1.0, 'x1'), (-1.0, 'x-1'), (0.01, '/100'), (1.0 / 12.0, '/12'), (1.0 / 24.0, '/24'))
                                  # when the sign/unit check is unverifiable, C8 and C9 are evaluated with the captured rates
                                  # times each factor (the published rate, a flipped sign, percent, a 12-hour and a 1-day figure)
                                  # and keep a value only when every reading agrees
VENUE_MARGIN_BPS_MAX = 10000      # short_initial_margin is documented as an integer number of basis points (example 5000 = 50%)
ANNUAL_RATE_MAX = 1.0
RATIO_STALE_MAX = 5 * DAY
CASH_STALE_MAX = 7 * DAY
CASH_PUBLICATION_LAG = DAY        # a DGS3MO value dated D is used from D + 1 day 00:00 UTC
FUND_GAP_MAX = 8 * HOUR + 300
RATIO_MIN, RATIO_MAX, RATIO_DROP_TOL = 1.0, 2.0, 0.001
FUNDING_ABS_MAX = 0.01            # |rate| per event above 1% is treated as a parse or unit error (Binance in-window, US)
CONTRACT_SOL = 5.0
CASH_FALLBACK_PERCENT = 6.00      # only when the FRED DGS3MO CSV is not retrieved as that CSV; above any plausible DGS3MO value of the
                                  # window (the Fed funds target peaked at 5.25-5.50%)
CASH_LOWER_BOUND_PERCENT = 0.0    # under the fallback every criterion is also evaluated at 0% cash; a criterion that differs is unresolved
ACCOUNTS = [1000.0, 10000.0]
SOL_HEADER = 'hour_start_unix,open,high,low,close,volume'
BINANCE_HEADER = 'calc_time,funding_interval_hours,last_funding_rate'
FRED_SERIES = 'DGS3MO'
CAPTURE_TOOL = 'capture_009.py'
CAPTURE_SHA256 = 'a5aaacb860b545389aa271fd713bf933a48d9f3d7f2cd40f513f4c81c30b712b'          # filled at freeze time with the frozen capture_009.py sha256
IGNORED_NAMES = ('.DS_Store',)                 # Finder files; names starting with '._' are ignored too
SUPPORTED = ('PROVISIONALLY SUPPORTED (paid carry premium under retail frictions; not alpha; needs live US-venue fee, fill, '
             'margin and eligibility checks and a later unused window)')
QUALIFICATION = (
    'Protocol 009 measures a known trade, not a discovery: staking yield plus perp funding paid by leveraged longs, harvested '
    'delta-neutral. Much of the primary evidence follows from public facts (Binance USD-M funding has a fixed interest term of '
    '0.01% per 8 h when the premium is small, JitoSOL publishes its APY, the T-bill path is public). C1-C7 are, to second order, '
    'functions of data already on the operator disk and exposed in earlier studies (the Coinbase SOL candles used by 001-008 and '
    'the Binance funding used by 002 and the funding-increment study) plus the public staking yield, so their blindness rests on '
    'trust, not on unseen data; whether 001-008 inspected SOL intraday extremes is not recorded, so treat them as seen. The v1.1 '
    'margin band, kept in v1.2, needs a 16.0% intraday rally from its 0.45 floor to liquidate at 25% maintenance (v1.0: 13.0% '
    'from 0.30 at 15%) and 28.0% from the 60% target (v1.0: 30.4%). The non-funding parts of C8 and C9 (staking, the '
    'price path, liquidations, costs, cash) are likewise computable from exposed data; only the US funding level was not '
    'inspected for this study (the venue publishes it). The claim therefore rests on that funding and on a later unused window. The long leg is valued at the redemption '
    'ratio; a JitoSOL market discount in stress is not modelled beyond the leg cost. The perp is marked to Coinbase SOL-USD '
    'closes (Binance SOLUSDT spot klines where Coinbase has no candle), and funding is paid on that spot notional, not on the '
    'venue futures mark times the multiplier; the perp basis P&L (futures mark versus spot) is not modelled. The US window lies '
    'inside the primary period (it tests the venue, not a new period) and is short. The 25% maintenance level is an assumption: '
    'the venue short initial margin captured with the instrument list is reported, and the US replays are also run at 35% and at '
    'that initial margin used as maintenance (descriptive); C9 assumes 25%, so a live check must confirm the broker maintenance '
    'or a higher margin target is needed. At $1,000 one 5-SOL contract cannot hedge cleanly; the $1,000 replay is descriptive '
    'and the claim is for an account of about $10,000. Costs are a flat 25 bps per side (62 bps stress), probably below a retail '
    'taker fee plus swap on the JitoSOL leg and above the perp per-contract fees. If the FRED CSV was not retrieved, every '
    'criterion is evaluated at a 6.00% fallback and at 0% cash, and one that differs is unresolved. US hours without a funding '
    'event are paid nothing (the venue publishes no rate for a closed hour, e.g. the weekly Friday closure); C8 and C9 are also '
    'evaluated with those hours filled at -A and +A (A from the observed 1st and 99th percentiles), under the fallback at both '
    'cash levels, and one that differs is unresolved, so a C8 or C9 within the fill swing of its threshold is unresolved. '
    'Session dates are requested for every calendar day through 2026-11-04, since the venue clears Friday-evening-to-Sunday '
    'trading as Monday; a date answered with anything but a 200 JSON array is read as a date without events, and the coverage, '
    'per-day and monthly rules decide whether trading hours were lost. The sign/unit check verifies '
    'the rate against the premium, not who pays: the payment sign (a long pays a positive rate) is taken from the venue US500 '
    'filing; errors of x2 or x0.5 pass by design (and x3 can pass under a positive snapshot bias). A failed check (an informative '
    'check that rejects the rate) fails the US gate, so at a tiny premium a systematic snapshot bias of a fraction of a basis '
    'point can leave C8 unresolved although it is false under every reading. When the check is unverifiable (a small premium under noisy marks), C8 and C9 '
    'are evaluated with the rates read as published, sign-flipped, as percent, as a 12-hour and as a 1-day figure, and keep a '
    'value only when every reading agrees, so a pass needs C8 and C9 to hold with the sign flipped too (a funding leg too '
    'small to matter). The venue '
    'short initial margin is read in basis points, its documented unit (an integer 1-10000; the raw value is reported); another '
    'value is reported raw and its replay skipped. Fixed transfer and '
    'withdrawal fees, taxes (staking income is ordinary income; futures 60/40; T-bills state-exempt), auto-deleveraging, funding '
    'caps, withdrawal delays, smart-contract, custody and counterparty risk are not modelled; the comparison is pre-tax. Any '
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
    """'YYYY-MM-DD' (a time part after 'T' or a space is ignored) -> 00:00 UTC unix seconds, else None."""
    if not isinstance(s, str) or not re.match(r'^\d{4}-\d{2}-\d{2}([T ].*)?$', s):
        return None
    try:
        return int(datetime.datetime.strptime(s[:10], '%Y-%m-%d').replace(tzinfo=UTC).timestamp())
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
    out, d = [], datetime.datetime.fromtimestamp(a, UTC)
    while True:
        t = int(d.timestamp())
        out.append(t)
        if t >= b:
            return out
        d = datetime.datetime(d.year + (d.month == 12), d.month % 12 + 1, 1, tzinfo=UTC)


def first_month_start_at_or_after(t):
    d = datetime.datetime.fromtimestamp(t, UTC)
    if d.day == 1 and t % DAY == 0:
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


def _no_constant(c):
    raise ValueError('non-finite JSON constant %s' % c)


def _finite_float(x):
    v = float(x)
    if not math.isfinite(v):
        raise ValueError('non-finite JSON number')
    return v


def strict_json(b):
    """json.loads that rejects NaN, Infinity and numbers that overflow to infinity (ValueError), so they never reach a record or
    a canonical comparison."""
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


def body_bytes(rq):
    """Request body bytes exactly as sent: canonical JSON of the plan's body object, or None."""
    if rq.get('body') is None:
        return None
    return json.dumps(rq['body'], sort_keys=True, separators=(',', ':')).encode('utf-8')


def ignored(name):
    return name in IGNORED_NAMES or name.startswith('._')


def load_json(path, problems, tag):
    try:
        with open(path, 'rb') as f:
            return json.loads(f.read().decode('utf-8'))
    except (OSError, ValueError, UnicodeDecodeError) as e:
        problems.append('%s: unreadable JSON (%s)' % (tag, type(e).__name__))
        return None


def read_receipts(run_dir, problems, tag):
    p = os.path.join(run_dir, 'receipts.ndjson')
    if not os.path.isfile(p):
        problems.append('%s: receipts.ndjson missing' % tag)
        return []
    out = []
    try:
        text = open(p, 'rb').read().decode('utf-8')
    except UnicodeDecodeError:
        problems.append('%s: receipts.ndjson is not UTF-8' % tag)
        return []
    for i, ln in enumerate(text.split('\n')):
        if not ln:
            continue
        try:
            r = json.loads(ln)
        except ValueError:
            problems.append('%s: receipts line %d is not JSON' % (tag, i + 1))
            continue
        if isinstance(r, dict):
            out.append(r)
        else:
            problems.append('%s: receipts line %d is not an object' % (tag, i + 1))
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


def parse_klines(zip_body, checksum_body, month, problems):
    """Binance SOLUSDT spot 1h klines for one month: the zip's sha256 must equal the CHECKSUM file's first token; one CSV member;
    rows open_time,open,high,low,close,...; open_time in ms (13 digits) or microseconds (16 digits); an optional header row."""
    tag = 'klines %s' % month
    try:
        want = checksum_body.decode('ascii').split()[0].lower()
    except (UnicodeDecodeError, IndexError):
        problems.append('%s: unreadable CHECKSUM' % tag)
        return {}
    if want != sha_bytes(zip_body):
        problems.append('%s: zip sha256 does not match the published CHECKSUM' % tag)
        return {}
    try:
        z = zipfile.ZipFile(io.BytesIO(zip_body))
        names = [n for n in z.namelist() if n.lower().endswith('.csv')]
        if len(names) != 1:
            problems.append('%s: %d CSV members' % (tag, len(names)))
            return {}
        text = z.read(names[0]).decode('utf-8')
    except (zipfile.BadZipFile, UnicodeDecodeError, KeyError) as e:
        problems.append('%s: unreadable zip (%s)' % (tag, type(e).__name__))
        return {}
    rows = {}
    for i, ln in enumerate(text.replace('\r\n', '\n').split('\n')):
        if not ln.strip():
            continue
        f = ln.split(',')
        if i == 0 and not re.match(r'^\d+$', f[0].strip()):
            continue                                  # header row
        try:
            ot = int(f[0])
        except ValueError:
            problems.append('%s line %d: open_time' % (tag, i + 1))
            continue
        s = ot // 1000000 if ot >= 10 ** 14 else ot // 1000
        o, h, lo, c = (num(x) for x in f[1:5]) if len(f) >= 5 else (None,) * 4
        if s % HOUR or None in (o, h, lo, c) or min(o, h, lo, c) <= 0 or h < max(o, c, lo) or lo > min(o, c):
            problems.append('%s line %d: row' % (tag, i + 1))
            continue
        rows[s] = (o, h, lo, c)
    return rows


def parse_binance(dir_path, names, problems):
    """Every row is read; only settlements strictly inside the primary window are validated (rate readable, |rate| <= 1%,
    interval > 0, within 60 s of an hour, no conflicting duplicate). An unreadable calc_time anywhere is a problem."""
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
            try:
                ms = int(f[0])
            except ValueError:
                problems.append('binance %s line %d: calc_time' % (name, i))
                continue
            s = int(round(ms / 1000.0))
            hb = (s + HOUR // 2) // HOUR * HOUR
            if not T0 < hb < T1:
                continue
            rate, iv = (num(f[2]), num(f[1])) if len(f) == 3 else (None, None)
            if rate is None or iv is None or iv <= 0 or abs(rate) > FUNDING_ABS_MAX:
                problems.append('binance %s line %d: rate or interval' % (name, i))
                continue
            if abs(s - hb) > 60:
                problems.append('binance %s line %d: settlement %s is not within 60 s of an hour' % (name, i, iso_t(s)))
                continue
            if hb in ev and ev[hb] != rate:
                problems.append('binance: conflicting duplicate settlement %s' % iso_t(hb))
                continue
            ev[hb] = rate
    return ev


def parse_kobe(bodies, problems):
    """Entries dated inside [T0 - 5 days, T1] must be readable with a ratio in [1, 2]; entries dated outside are ignored;
    an entry whose date cannot be read is a problem."""
    obs, lo = {}, T0 - RATIO_STALE_MAX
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
            t = parse_iso(e.get('date')) if isinstance(e, dict) else None
            if t is None:
                problems.append('%s: entry %d has no readable date' % (rid, j))
                continue
            if not lo <= t <= T1:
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


def fred_header_ok(first_line):
    cells = [c.strip().strip('"').strip() for c in first_line.split(',')]
    return cells in (['DATE', FRED_SERIES], ['observation_date', FRED_SERIES])


def fred_is_csv(body):
    first = body.decode('utf-8-sig', errors='replace').replace('\r\n', '\n').split('\n', 1)[0]
    return fred_header_ok(first)


def parse_fred(body, problems):
    text = body.decode('utf-8-sig', errors='replace').replace('\r\n', '\n')
    lines = [ln for ln in text.split('\n') if ln != '']
    if not lines or not fred_header_ok(lines[0]):
        problems.append('fred: header')
        return {}
    vals = {}
    for i, ln in enumerate(lines[1:], 2):
        f = [c.strip().strip('"').strip() for c in ln.split(',')]
        if len(f) != 2 or day_key(f[0]) is None:
            problems.append('fred line %d: row' % i)
            continue
        if f[1] in ('.', ''):
            continue
        v = num(f[1])
        if v is None or not 0.0 <= v <= 20.0:
            problems.append('fred line %d: value' % i)
            continue
        vals[day_key(f[0])] = v
    if not vals:
        problems.append('fred: no values')
    return vals


def select_instrument(body, problems):
    """Frozen US-venue rule: is_perp true (JSON true or the string "true"), contract_unit naming SOL/Solana, contract_size 5; the
    earliest first trading session date wins; a tie on that date is ambiguous (no instrument); a candidate whose symbol or first
    session date cannot be read also means no instrument."""
    try:
        arr = strict_json(body)
    except (ValueError, RecursionError):
        problems.append('instruments: body is not JSON (or holds a non-finite number)')
        return None, []
    if not isinstance(arr, list):
        problems.append('instruments: body is not an array')
        return None, []
    cands = []
    for ins in arr:
        if not isinstance(ins, dict):
            continue
        perp = ins.get('is_perp')
        if not (perp is True or (isinstance(perp, str) and perp.strip().lower() == 'true')):
            continue
        if not re.search(r'\bsol(ana)?\b', str(ins.get('contract_unit') or ''), re.I):
            continue
        if num(ins.get('contract_size')) != CONTRACT_SOL:
            continue
        sym, first, last = ins.get('symbol'), ins.get('first_trading_session_date'), ins.get('last_trading_session_date')
        if not isinstance(sym, str) or not re.match(r'^[A-Za-z0-9._-]{2,32}$', sym) or day_key(first) is None:
            problems.append('instruments: a SOL perp candidate has an unreadable symbol or first session date (no instrument)')
            return None, cands
        cands.append({'symbol': sym, 'first': first[:10], 'last': last[:10] if day_key(last) is not None else None,
                      'product_code': ins.get('product_code'), 'instrument_id': ins.get('instrument_id'),
                      'funding_interval_minutes': ins.get('funding_interval_minutes'), 'contract_unit': ins.get('contract_unit'),
                      'short_initial_margin': ins.get('short_initial_margin'), 'long_initial_margin': ins.get('long_initial_margin')})
    cands.sort(key=lambda c: (c['first'], c['symbol']))
    if not cands:
        return None, cands
    if len(cands) > 1 and cands[1]['first'] == cands[0]['first']:
        problems.append('instruments: two SOL perp candidates share the earliest first session date')
        return None, cands
    return cands[0], cands


def venue_margin(v):
    """The venue short initial margin as a fraction. The instrument reference documents it as an integer number of basis points
    (example 5000 = 50%): an integral value in [1, 10000] is read as bps; anything else is None (the raw value is reported)."""
    x = num(v)
    if x is None or x != math.floor(x) or not 1 <= x <= VENUE_MARGIN_BPS_MAX:
        return None
    return x / 10000.0


def quantile(sorted_vals, q):
    return sorted_vals[int(math.floor(q * (len(sorted_vals) - 1) + 0.5))]


def cde_array(body):
    """The parsed list of a Phase-2 body, or None when the body is not a JSON array (null, empty, an object, not JSON)."""
    if body is None:
        return None
    try:
        arr = json.loads(body)
    except (ValueError, RecursionError):
        return None
    return arr if isinstance(arr, list) else None


def parse_cde(arrays, symbol, u0, u1, problems):
    """US funding events strictly inside (u0, u1), from the Phase-2 answers that are JSON arrays ((id, list) pairs; any other
    answer is a date without events, counted by the caller). Bad entries are counted and their hours treated as missing: an entry
    without a readable event_time (anywhere), and inside the window an entry of another symbol, more than 60 s off the hour, or
    with an unreadable rate or |rate| > 1%. Conflicting duplicates are problems. Returns ({hour: rate}, {hour: (future_mark,
    spot_mark)}, bad_count)."""
    ev, marks, bad = {}, {}, 0
    for rid, arr in arrays:
        for e in arr:
            t = parse_iso(e.get('event_time')) if isinstance(e, dict) else None
            if t is None:
                bad += 1
                continue
            hb = (t + HOUR // 2) // HOUR * HOUR
            if not u0 < hb < u1:
                continue
            r = num(e.get('funding_rate'))
            if e.get('symbol') != symbol or abs(t - hb) > 60 or r is None or abs(r) > FUNDING_ABS_MAX:
                bad += 1
                continue
            if hb in ev and ev[hb] != r:
                problems.append('cde: conflicting duplicate at %s' % iso_t(hb))
                continue
            ev[hb] = r
            fm, sm = num(e.get('future_mark_price')), num(e.get('spot_mark_price'))
            if fm is not None and sm is not None and fm > 0 and sm > 0:
                marks[hb] = (fm, sm)
    return ev, marks, bad


def premium_checks(ev, marks):
    """Sign and unit of the US funding rate from the captured marks. The venue defines the hourly rate as 0.75 x the hour's TWAP
    (3-minute samples) of p/24 plus 0.25 x the previous rate, p = (future_mark - spot_mark) / spot_mark; the captured marks are
    one noisy snapshot per event. So both series are averaged per UTC day (days with at least 12 events carrying both marks;
    at least 120 such days), x = mean p/24 and y = mean rate, and two checks are made:
      regression: informative when |corr(x, y)| >= 0.5; passes when the noise-corrected slope var(y)/cov(x, y) (the OLS slope
                  divided by corr^2) lies in [0.5, 2] (a negative correlation gives a negative slope and fails);
      level:      informative when the mean of x is at least 5 standard errors from 0 (or x has no spread); passes when
                  mean(y)/mean(x) lies in [0.5, 2].
    Any informative check that fails fails the gate (verdict 'failed'); an informative check that passes with none failing is
    'verified'; with no informative check the verdict is 'unverifiable', which is not a gate problem: C8 and C9 are then
    evaluated under every reading in US_READINGS (analyze). |mean rate| x 8760 <= 1 is a gate problem. No binning and no
    ordering by the rate. Returns (out, problems)."""
    days = {}
    for t, (fm, sm) in marks.items():
        if t in ev:
            days.setdefault(t // DAY, []).append(((fm - sm) / sm / 24.0, ev[t]))
    xs, ys = [], []
    for d in sorted(days):
        v = days[d]
        if len(v) >= PREM_MIN_EVENTS_PER_DAY:
            xs.append(math.fsum(a for a, _ in v) / len(v))
            ys.append(math.fsum(b for _, b in v) / len(v))
    out = {'events_with_marks': sum(len(v) for v in days.values()), 'days_used': len(xs),
           'mean_rate_annualized': (mean(list(ev.values())) or 0.0) * 8760.0, 'corr': None, 'beta': None, 'level_t': None,
           'level_ratio': None, 'regression_pass': None, 'level_pass': None, 'verdict': None, 'unverifiable_reason': None}
    problems = []
    if len(xs) < PREM_MIN_DAYS:
        out['verdict'] = 'unverifiable'
        out['unverifiable_reason'] = ('%d days with >= %d marked events (min %d)'
                                      % (len(xs), PREM_MIN_EVENTS_PER_DAY, PREM_MIN_DAYS))
    else:
        n = len(xs)
        mx, my = math.fsum(xs) / n, math.fsum(ys) / n
        sxx = math.fsum((x - mx) ** 2 for x in xs)
        syy = math.fsum((y - my) ** 2 for y in ys)
        sxy = math.fsum((x - mx) * (y - my) for x, y in zip(xs, ys))
        if sxx > 0 and syy > 0:
            r = sxy / math.sqrt(sxx * syy)
            out['corr'] = r
            if abs(r) >= PREM_CORR_MIN:
                beta = syy / sxy
                out['beta'] = beta
                out['regression_pass'] = PREM_BETA_BAND[0] <= beta <= PREM_BETA_BAND[1]
        if mx != 0:
            se = math.sqrt(sxx / (n - 1)) / math.sqrt(n)
            out['level_t'] = mx / se if se > 0 else None
            if se == 0 or abs(mx / se) >= PREM_LEVEL_T_MIN:
                out['level_ratio'] = my / mx
                out['level_pass'] = PREM_RATIO_BAND[0] <= my / mx <= PREM_RATIO_BAND[1]
        if out['regression_pass'] is False or out['level_pass'] is False:
            out['verdict'] = 'failed'
            problems.append('US funding sign or unit check failed: corr %s, noise-corrected slope %s (band [%s, %s]), level ratio %s (band [%s, %s])'
                            % (('%.3g' % out['corr']) if out['corr'] is not None else None,
                               ('%.4g' % out['beta']) if out['beta'] is not None else None, PREM_BETA_BAND[0], PREM_BETA_BAND[1],
                               ('%.4g' % out['level_ratio']) if out['level_ratio'] is not None else None, PREM_RATIO_BAND[0], PREM_RATIO_BAND[1]))
        elif out['regression_pass'] is None and out['level_pass'] is None:
            out['verdict'] = 'unverifiable'
            out['unverifiable_reason'] = ('daily |corr| below %s and the mean premium/24 within %s standard errors of 0'
                                          % (PREM_CORR_MIN, PREM_LEVEL_T_MIN))
        else:
            out['verdict'] = 'verified'
    if abs(out['mean_rate_annualized']) > ANNUAL_RATE_MAX:
        problems.append('US mean funding annualizes to %.4g (max %s)' % (out['mean_rate_annualized'], ANNUAL_RATE_MAX))
    return out, problems


# ---------------- the frozen Phase-2 rule (imported by capture_009.py) ----------------
def plan2(phase1_dir, plan):
    problems = []
    recs = read_receipts(phase1_dir, problems, 'phase1')
    rec = [r for r in recs if r.get('id') == 'cde-instruments']
    if len(rec) != 1 or rec[0].get('status') != 200 or rec[0].get('error'):
        return {'status': 'US_SKIPPED_INSTRUMENTS_NOT_RETRIEVED', 'requests': [], 'problems': problems}
    try:
        body = open(os.path.join(phase1_dir, 'raw', str(rec[0].get('file'))), 'rb').read()
    except OSError:
        return {'status': 'US_SKIPPED_INSTRUMENTS_BODY_MISSING', 'requests': [], 'problems': problems}
    if sha_bytes(body) != rec[0].get('sha256'):
        return {'status': 'US_SKIPPED_INSTRUMENTS_BODY_MISMATCH', 'requests': [], 'problems': problems}
    sel, cands = select_instrument(body, problems)
    if sel is None:
        return {'status': 'US_SKIPPED_NO_UNIQUE_INSTRUMENT', 'candidates': cands, 'requests': [], 'problems': problems}
    p2 = plan['phase2']
    d0 = max(sel['first'], p2['session_date_first_min'])
    d1 = min(sel['last'] or p2['session_date_last'], p2['session_date_last'])
    dates, t = [], day_key(d0)
    while t is not None and t <= day_key(d1):
        dates.append(iso_day(t))
        t += DAY
    if not dates:
        return {'status': 'US_SKIPPED_NO_SESSION_DATES', 'selected': sel, 'candidates': cands, 'requests': [], 'problems': problems}
    if len(dates) > p2['max_requests']:
        return {'status': 'US_SKIPPED_PLAN_TOO_LARGE', 'selected': sel, 'candidates': cands, 'requests': [], 'problems': problems}
    reqs = [{'id': 'cde-funding-%03d' % i, 'method': 'GET', 'body': None,
             'url': '%s?symbol=%s&trading_session_date=%s' % (p2['url'], urllib.parse.quote(sel['symbol'], safe=''), d)}
            for i, d in enumerate(dates)]
    return {'status': 'PHASE2_PLAN_READY', 'selected': sel, 'candidates': cands, 'requests': reqs, 'problems': problems}


# ---------------- stage A: provenance and capture custody ----------------
def check_list(pdir, problems, entries=None):
    """Verify every file the frozen list names; entries (a dict, optional) receives name -> listed sha256."""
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


def check_run(run_dir, reqs, problems, tag, digests, root):
    recs = read_receipts(run_dir, problems, tag)
    stopped = load_json(os.path.join(run_dir, 'STOPPED.json'), problems, '%s STOPPED.json' % tag)
    if not isinstance(stopped, dict) or stopped.get('reads') != len(recs):
        problems.append('%s: STOPPED reads do not equal %d receipts' % (tag, len(recs)))
    for i, r in enumerate(recs):
        if r.get('index') != i or i >= len(reqs):
            problems.append('%s: receipt %d out of plan order' % (tag, i))
            continue
        rq = reqs[i]
        bb = body_bytes(rq)
        if (r.get('id'), r.get('method'), r.get('url')) != (rq['id'], rq['method'], rq['url']) or \
                r.get('request_body_sha256') != (sha_bytes(bb) if bb is not None else None):
            problems.append('%s: receipt %d does not match the plan' % (tag, i))
        p = os.path.join(run_dir, 'raw', str(r.get('file')))
        if not os.path.isfile(p) or sha_file(p) != r.get('sha256'):
            problems.append('%s: body %s does not match its receipt' % (tag, r.get('file')))
        else:
            digests[os.path.relpath(p, root)] = r.get('sha256')
    return recs, stopped if isinstance(stopped, dict) else None


def stage_a(root, cfg, cfg_path, pdir, record_pin, list_pin):
    problems, digests, entries = [], {}, {}
    list_sha = check_list(pdir, problems, entries)
    if list_sha != list_pin:
        problems.append('frozen list sha256 differs from the pin given to analyze')
    bad_manifest = not isinstance(cfg, dict)
    if os.path.basename(cfg_path) != INPUTS_NAME or entries.get(INPUTS_NAME) != (sha_file(cfg_path) if os.path.isfile(cfg_path) else None):
        problems.append('the inputs manifest is not the frozen %s named in the frozen list' % INPUTS_NAME)
        bad_manifest = True
    if not isinstance(cfg, dict):
        problems.append('the inputs manifest is not a readable JSON object')
    if bad_manifest:                    # nothing it names can be trusted, so stop here (gate A fails; never a crash)
        return {'pass': False, 'problems': problems[:50], 'n_problems': len(problems)}, digests, {'list_sha256': list_sha}, None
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
    plan = load_json(plan_p, problems, 'capture plan') if os.path.isfile(plan_p) else None
    if plan is None or sha_file(plan_p) != cfg['capture']['plan_sha256']:
        problems.append('capture plan does not match its pin')
    cap = os.path.join(root, cfg['capture']['dir'])
    rec_p = os.path.join(cap, RECORD)
    info = {'list_sha256': list_sha}
    rec = load_json(rec_p, problems, 'capture record') if os.path.isfile(rec_p) else None
    if not isinstance(rec, dict) or not isinstance(plan, dict):
        problems.append('capture record or plan absent or unreadable')
        return {'pass': False, 'problems': problems[:50], 'n_problems': len(problems)}, digests, info, None
    rsha = sha_file(rec_p)
    info['capture_record'] = {'sha256': rsha, 'stopped_at': rec.get('stopped_at'), 'utc': rec.get('utc'),
                              'phase1_status': rec.get('phase1_status'), 'phase2_status': rec.get('phase2_status'),
                              'files': len(rec['files_sha256']) if isinstance(rec.get('files_sha256'), dict) else None}
    if rsha != record_pin:
        problems.append('capture record sha256 differs from the pin given to analyze')
    own = sha_file(os.path.abspath(__file__))
    tools = rec.get('tools_sha256') if isinstance(rec.get('tools_sha256'), dict) else {}
    if rec.get('protocol') != PROTOCOL or tools.get(CAPTURE_TOOL) != CAPTURE_SHA256 or tools.get('p009.py') != own:
        problems.append('capture record: protocol or tool hashes are not the frozen ones')
    if rec.get('sha256_list') != list_sha:
        problems.append('capture record: frozen list sha256 differs')
    listed = rec.get('files_sha256') if isinstance(rec.get('files_sha256'), dict) else {}
    if not isinstance(rec.get('files_sha256'), dict):
        problems.append('capture record: files_sha256 is not an object')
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
        if not os.path.isfile(q) or sha_file(q) != h:
            problems.append('capture record: %s does not match' % rel)
    p1 = os.path.join(cap, 'phase1-run-001')
    recs1, _ = check_run(p1, plan['phase1']['requests'], problems, 'phase1', digests, root)
    pl2_p = os.path.join(cap, 'plan2-001', 'phase2-request-plan-009.json')
    pl2 = load_json(pl2_p, problems, 'plan2') if os.path.isfile(pl2_p) else None
    recs2, stopped2, us_problems = [], None, []
    if pl2 is not None and not isinstance(pl2, dict):
        problems.append('plan2 is not an object')
        pl2 = None
    if isinstance(pl2, dict):
        again = plan2(p1, plan)
        if canonical(again) != canonical(pl2):
            problems.append('plan2 is not reproduced by the frozen rule')
        if pl2.get('status') == 'PHASE2_PLAN_READY':
            reqs2 = pl2.get('requests')
            if not isinstance(reqs2, list) or not all(isinstance(q, dict) and {'id', 'method', 'url'} <= set(q) for q in reqs2):
                problems.append('plan2 READY without a readable request list')
            else:
                p2 = os.path.join(cap, 'phase2-run-001')
                if os.path.isdir(p2):
                    recs2, stopped2 = check_run(p2, reqs2, problems, 'phase2', digests, root)
                else:
                    us_problems.append('phase-2 run directory absent')
    return {'pass': not problems, 'problems': problems[:50], 'n_problems': len(problems)}, digests, info, \
        {'plan': plan, 'recs1': recs1, 'p1': p1, 'plan2': pl2, 'recs2': recs2, 'stopped2': stopped2,
         'p2': os.path.join(cap, 'phase2-run-001'), 'us_problems': us_problems}


# ---------------- stage B: series and gates ----------------
def price_path(rows, fills, t_start, t_end, problems):
    """(t, close, high) for t = t_start .. t_end hourly: close and high of the candle ending at t, from Coinbase, else from the
    Binance klines fill; a candle missing from both is a problem (no carry-forward)."""
    out, filled, missing = [], [], []
    c0 = t_start - HOUR
    c = rows.get(c0) or fills.get(c0)
    if c is None:
        problems.append('sol: no candle before %s' % iso_t(t_start))
        return [], [], []
    if c0 not in rows:
        filled.append(iso_t(c0))
    out.append((t_start, c[3], c[3]))
    for t in range(t_start + HOUR, t_end + 1, HOUR):
        c = rows.get(t - HOUR)
        if c is None:
            c = fills.get(t - HOUR)
            if c is None:
                missing.append(iso_t(t - HOUR))
                c = (out[-1][1],) * 4
            else:
                filled.append(iso_t(t - HOUR))
        out.append((t, c[3], c[1]))
    if missing:
        problems.append('sol: %d candles missing from both Coinbase and the Binance fill (first %s)' % (len(missing), missing[0]))
    return out, filled, missing


def ratio_path(obs, T, problems, tag):
    """As-of ratio at each hour (the entry's date is the instant it is taken as known). Problems: no observation at or before
    an hour; an observation more than 5 days old at a 00:00 UTC mark; a value more than 0.1% below the running maximum."""
    out, j, cur, cur_t, worst, top, dropped = [], -1, None, None, 0, None, False
    for (t, _, _) in T:
        while j + 1 < len(obs) and obs[j + 1][0] <= t:
            j += 1
            cur_t, cur = obs[j]
        if cur is None:
            problems.append('%s: no ratio observation at or before %s' % (tag, iso_t(t)))
            return []
        if t % DAY == 0:
            worst = max(worst, t - cur_t)
        top = cur if top is None else max(top, cur)
        if cur < top * (1 - RATIO_DROP_TOL) and not dropped:
            dropped = True
            problems.append('%s: ratio falls by more than %s below its running maximum at %s' % (tag, RATIO_DROP_TOL, iso_t(t)))
        out.append(cur)
    if worst > RATIO_STALE_MAX:
        problems.append('%s: ratio stale by %.2f days at a 00:00 UTC mark (max %d)' % (tag, worst / DAY, RATIO_STALE_MAX // DAY))
    return out


def cash_path(vals, t_start, t_end, problems, tag):
    """Daily cash rate at each 00:00 UTC from the latest value dated at least one day earlier (publication lag)."""
    days = sorted(vals)
    out, j, worst = {}, -1, 0
    for d in range(t_start, t_end, DAY):
        while j + 1 < len(days) and days[j + 1] + CASH_PUBLICATION_LAG <= d:
            j += 1
        if j < 0:
            problems.append('%s: no published rate before %s' % (tag, iso_day(d)))
            return {}
        worst = max(worst, d - (days[j] + CASH_PUBLICATION_LAG))
        out[d] = vals[days[j]] / 100.0 / 365.0
    if worst > CASH_STALE_MAX:
        problems.append('%s: rate stale by %d days' % (tag, worst // DAY))
    return out


def fund_gaps(ev, t_start, t_end):
    ts = sorted(t for t in ev if t_start < t < t_end)
    pts = [t_start] + ts + [t_end]
    return ts, max(b - a for a, b in zip(pts[:-1], pts[1:]))


# ---------------- stage C: the carry engine ----------------
def simulate(T, R, fund, cost, prm=PRM, contract=None, capital=1.0):
    """T: [(t, close, high)] hourly; R: as-of ratios aligned with T; fund: {instant: rate}, applied for t_start < t < t_end;
    cost: (JitoSOL leg, perp leg) per side. contract=None is divisible; otherwise the short is a whole number of contracts (at
    least one) and the hedge is re-set whenever the nearest contract count changes. Components are attributed directly and
    sum exactly to the equity change: staking + long_price + short_marks + funding - costs - liquidation_penalties."""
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
    comp = {'staking': 0.0, 'long_price': 0.0, 'short_marks': 0.0, 'funding': 0.0, 'costs': c, 'liquidation_penalties': 0.0}
    marks = {t_start: capital}
    events = [{'t': iso_t(t_start), 'kind': 'open', 'cost': c}]
    liq = nreb = 0
    Pp, Rp = P0, R0
    for k in range(1, len(T)):
        t, P, Hh = T[k]
        Rk = R[k]
        comp['staking'] += J * (Rk - Rp) * P
        comp['long_price'] += J * Rp * (P - Pp)
        if Q > 0:
            Hx = max(Hh, Pp)
            Pl = None
            if M < mm * Q * Pp:
                Pl = Pp
            elif M - Q * (Hx - Pp) < mm * Q * Hx:
                Pl = (M + Q * Pp) / (Q * (1.0 + mm))
            if Pl is not None:
                M -= Q * (Pl - Pp)
                comp['short_marks'] -= Q * (Pl - Pp)
                pen, cc = lp * Q * Pl, cp * Q * Pl
                M -= pen + cc
                comp['liquidation_penalties'] += pen
                comp['costs'] += cc
                events.append({'t': iso_t(t), 'kind': 'liquidation', 'price': Pl, 'penalty': pen, 'cost': cc})
                liq += 1
                Q = 0.0
            else:
                M -= Q * (P - Pp)
                comp['short_marks'] -= Q * (P - Pp)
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
    comp['identity_error'] = (E_final - capital) - (comp['staking'] + comp['long_price'] + comp['short_marks'] + comp['funding']
                                                    - comp['costs'] - comp['liquidation_penalties'])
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
    """Daily 00:00 marks from the start, then the exit equity after exit costs."""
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


# ---------------- stage D: criteria and decision (pure functions) ----------------
def criteria(prim, us_stats):
    """prim: {'S1': summary, 'S3': summary}; us_stats: None when the US gate failed, else {'S1': summary,
    'integer_contracts_usd_10000': summary}."""
    S, S3 = prim['S1'], prim['S3']
    C = {'C1_excess_ci_above_zero': S['mean_x'] > 0 and S['ci_x']['lo95'] > 0,
         'C2_economic_hurdle_2pct': S['annualized_mean_x'] >= HURDLE_ANNUAL,
         'C3_both_halves': S['mean_x_half1'] > 0 and S['mean_x_half2'] > 0,
         'C4_stress_costs_S3': S3['mean_x'] > 0,
         'C5_no_liquidation': S['liquidations'] == 0,
         'C6_drawdown_within_10pct': S['max_drawdown_daily'] >= MAXDD_MIN,
         'C7_not_top3_driven': S['mean_x_without_top3'] is not None and S['mean_x_without_top3'] > 0}
    if us_stats is None:
        C['C8_us_venue_hurdle_and_funding'] = None
        C['C9_us_10k_contracts'] = None
    else:
        U, I = us_stats['S1'], us_stats['integer_contracts_usd_10000']
        C['C8_us_venue_hurdle_and_funding'] = U['annualized_mean_x'] >= HURDLE_ANNUAL and U['components_over_capital']['funding'] >= 0
        C['C9_us_10k_contracts'] = I['annualized_mean_x'] >= 0 and I['liquidations'] == 0
    return C


def merge_bounds(C, variants):
    """variants: {'cash': [criteria at 0% cash], 'fill': [criteria with missing US hours at -A, at +A], 'cash_fill': [the same
    fills at 0% cash], 'reading': [C8 and C9 under each other reading of an unverifiable rate, with its fills and at each cash
    level]}. A criterion keeps its value only when every variant agrees with it; else it is None and is listed under
    the source(s) that changed it."""
    out, und = dict(C), {}
    for src, vs in variants.items():
        for V in vs:
            for k in C:
                if V[k] != C[k]:
                    out[k] = None
                    und.setdefault(src, [])
                    if k not in und[src]:
                        und[src].append(k)
    return out, {k: sorted(v) for k, v in und.items()}


def decide(C, us_reasons, cash_undecided=(), fill_undecided=(), joint_undecided=(), reading_undecided=(), reading_reason=None):
    """A false criterion -> NOT SUPPORTED; else any unresolved one -> INCOMPLETE naming the US venue (gate, the reading of an
    unverifiable rate, or missing hours) and/or the cash series (alone, or only together with the missing hours); else
    PROVISIONALLY SUPPORTED. Gates A and B are decided before this."""
    if any(v is False for v in C.values()):
        return 'NOT SUPPORTED'
    if any(v is None for v in C.values()):
        parts = []
        named = set(cash_undecided) | set(fill_undecided) | set(reading_undecided)
        joint = [k for k in joint_undecided if k not in named]
        if any(v is None for k, v in C.items() if k not in named and k not in joint):
            parts.append('US venue unverified: %s' % '; '.join(us_reasons[:3]))
        if reading_undecided:
            parts.append('US funding sign and unit unverifiable (%s): the reading of the rate (%s) decides %s'
                         % (reading_reason, ', '.join(t for _, t in US_READINGS), ', '.join(k.split('_')[0] for k in reading_undecided)))
        if fill_undecided:
            parts.append('US venue unverified: hours without a US funding event decide %s' % ', '.join(k.split('_')[0] for k in fill_undecided))
        if cash_undecided:
            parts.append('cash series not retrieved: %s differ between %.2f%% and %.2f%% cash'
                         % (', '.join(k.split('_')[0] for k in cash_undecided), CASH_FALLBACK_PERCENT, CASH_LOWER_BOUND_PERCENT))
        if joint:
            parts.append('cash series not retrieved and hours without a US funding event together decide %s (%.2f%% cash with '
                         'the missing hours at -A or +A)' % (', '.join(k.split('_')[0] for k in joint), CASH_LOWER_BOUND_PERCENT))
        return 'INCOMPLETE (%s)' % ' | '.join(parts)
    return SUPPORTED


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
def analyze(root, cfg_path, out, record_pin, list_pin):
    os.makedirs(out, exist_ok=False)
    started = datetime.datetime.now(UTC).isoformat()
    try:
        cfg = json.load(open(cfg_path, encoding='utf-8'))
    except (OSError, ValueError):
        cfg = None
    pdir = os.path.dirname(os.path.abspath(cfg_path))
    res = {'protocol': PROTOCOL, 'version': VERSION, 'code_sha256': sha_file(os.path.abspath(__file__)),
           'inputs_config_sha256': sha_file(cfg_path) if os.path.isfile(cfg_path) else None, 'qualification': QUALIFICATION, 'pins': {'record': record_pin, 'list': list_pin},
           'design': {'primary_window': [iso_t(T0), iso_t(T1)], 'params': PRM, 'maintenance_variants': MAINT_VARIANTS,
                      'costs_per_side': COSTS,
                      'bootstrap': {'reps': BOOT_REPS, 'seed': BOOT_SEED, 'block_months': BOOT_BLOCK, 'prng': 'mulberry32',
                                    'method': 'circular block', 'interval': 'sorted[floor(q*(R-1)+0.5)], q = 0.025, 0.975'},
                      'hurdle_annual': HURDLE_ANNUAL, 'maxdd_min': MAXDD_MIN, 'us_min_months': US_MIN_MONTHS,
                      'us_coverage_min': US_COVERAGE_MIN, 'us_bad_max_frac': US_BAD_MAX_FRAC, 'us_day_min_hours': US_DAY_MIN_HOURS,
                      'us_fill_quantile': US_FILL_QUANTILE,
                      'us_phase2_non_array_answer': 'a date without events (counted by kind); coverage rules decide',
                      'us_month_coverage_min': US_MONTH_COVERAGE_MIN, 'us_phase2_must_complete': True,
                      'us_premium_checks': {'min_days': PREM_MIN_DAYS, 'min_events_per_day': PREM_MIN_EVENTS_PER_DAY,
                                            'corr_min': PREM_CORR_MIN, 'beta_band': PREM_BETA_BAND, 'level_t_min': PREM_LEVEL_T_MIN,
                                            'ratio_band': PREM_RATIO_BAND, 'annual_rate_max': ANNUAL_RATE_MAX,
                                            'readings_when_unverifiable': [[f_, t_] for f_, t_ in US_READINGS]},
                      'venue_margin': 'short_initial_margin read as integer basis points in [1, %d]' % VENUE_MARGIN_BPS_MAX,
                      'cash': 'FRED %s percent / 100 / 365 per calendar day; a value dated D is used from D+1 00:00 UTC; if the CSV is '
                              'not retrieved, %.2f%% a year with every criterion also evaluated at %.2f%%'
                              % (FRED_SERIES, CASH_FALLBACK_PERCENT, CASH_LOWER_BOUND_PERCENT)}}
    gA, digests, info, ctx = stage_a(root, cfg, cfg_path, pdir, record_pin, list_pin)
    res['gates'] = {'A': gA}
    res['inputs_sha256'] = digests
    res['capture'] = info
    outs = {}

    def finish(decision, C=None):
        res['criteria'] = C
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
    # ---- B: primary series
    pb = []
    sol = parse_sol(os.path.join(root, cfg['sol']['path']), pb)
    fund_b = parse_binance(os.path.join(root, cfg['binance']['dir']), sorted(cfg['binance']['files']), pb)
    plan, recs1, p1 = ctx['plan'], ctx['recs1'], ctx['p1']
    by_id = {r.get('id'): r for r in recs1}

    def body_of(rid):
        r = by_id.get(rid)
        if r is None or r.get('status') != 200 or r.get('error'):
            return None
        return open(os.path.join(p1, 'raw', r['file']), 'rb').read()
    kobe_bodies = []
    for q in plan['phase1']['requests']:
        if q['id'].startswith('kobe-'):
            b = body_of(q['id'])
            if b is None:
                pb.append('%s: not retrieved' % q['id'])
            else:
                kobe_bodies.append((q['id'], b))
    kline_fills = {}
    for m in plan['kline_months']:
        zb, cb = body_of('binance-klines-%s' % m), body_of('binance-klines-%s-checksum' % m)
        if zb is None or cb is None:
            pb.append('klines %s: not retrieved' % m)
        else:
            kline_fills.update(parse_klines(zb, cb, m, pb))
    kobe_obs = parse_kobe(kobe_bodies, pb)
    fred_body = body_of('fred-%s' % FRED_SERIES.lower())
    fallback = fred_body is None or not fred_is_csv(fred_body)
    cash_lo = {d: CASH_LOWER_BOUND_PERCENT / 100.0 / 365.0 for d in range(T0, T1, DAY)}
    if fallback:
        cash_source, fred = 'fallback constant %.2f%% a year (the FRED %s CSV was not retrieved)' % (CASH_FALLBACK_PERCENT, FRED_SERIES), {}
        cash = {d: CASH_FALLBACK_PERCENT / 100.0 / 365.0 for d in range(T0, T1, DAY)}
    else:
        cash_source, fred = 'FRED %s' % FRED_SERIES, parse_fred(fred_body, pb)
        cash = cash_path(fred, T0, T1, pb, 'cash') if fred else {}
    T, filled, candles_missing = price_path(sol, kline_fills, T0, T1, pb)
    if not kobe_obs:
        pb.append('ratio: no observations')
    R = ratio_path(kobe_obs, T, pb, 'ratio') if T and kobe_obs else []
    ts_b, gap_b = fund_gaps(fund_b, T0, T1)
    if gap_b > FUND_GAP_MAX:
        pb.append('binance: funding gap of %.2f h in the primary window (max 8h05m)' % (gap_b / HOUR))
    res['gates']['B'] = {'pass': not pb and bool(R) and bool(cash), 'problems': pb[:50], 'n_problems': len(pb),
                         'sol_candles_filled_from_binance': filled, 'sol_candles_missing': candles_missing[:50], 'primary_hours': (T1 - T0) // HOUR,
                         'binance_events_primary': len(ts_b), 'binance_max_gap_hours': gap_b / HOUR, 'ratio_observations': len(kobe_obs),
                         'cash_days': len(fred), 'cash_source': cash_source}
    if not res['gates']['B']['pass']:
        return finish('INCOMPLETE (data gate: B series)')
    # ---- C: primary
    prim, sims = {}, {}
    for sc in ('S0', 'S1', 'S3'):
        sims[sc] = simulate(T, R, fund_b, COSTS[sc])
        rows = month_rows(sims[sc], cash, T0, T1)
        prim[sc] = summarize(sims[sc], rows, T0, T1)
        if sc == 'S1':
            prim_rows = rows
    fo = simulate(T, [1.0] * len(T), fund_b, COSTS['S1'])
    prim['funding_only_S1'] = summarize(fo, month_rows(fo, cash, T0, T1), T0, T1)
    for mmv in MAINT_VARIANTS:
        sv = simulate(T, R, fund_b, COSTS['S1'], prm=dict(PRM, maintenance=mmv))
        prim['maintenance_%d_S1' % int(round(mmv * 100))] = summarize(sv, month_rows(sv, cash, T0, T1), T0, T1)
    res['primary'] = prim
    prim_lo = {sc: summarize(sims[sc], month_rows(sims[sc], cash_lo, T0, T1), T0, T1) for sc in ('S1', 'S3')} if fallback else None
    us_lo = us_fill = us_read = None
    outs['monthly-primary-S1.csv'] = write(os.path.join(out, 'monthly-primary-S1.csv'), months_csv(prim_rows))
    outs['daily-primary-S1.csv'] = write(os.path.join(out, 'daily-primary-S1.csv'), daily_csv(sims['S1'], T0, T1))
    outs['events-primary-S1.csv'] = write(os.path.join(out, 'events-primary-S1.csv'), events_csv(sims['S1']))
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
        u0 = first_month_start_at_or_after(max(day_key(sel['first']), day_key(US_FLOOR)) + US_START_BUFFER_DAYS * DAY)
        st2 = ctx.get('stopped2')
        if not isinstance(st2, dict) or st2.get('reason') != 'COMPLETED':
            up.append('Phase 2 did not complete (STOPPED reason %r)' % (st2.get('reason') if isinstance(st2, dict) else None))
        if len(ctx['recs2']) != len(pl2['requests']):
            up.append('Phase 2 has %d receipts for %d planned requests' % (len(ctx['recs2']), len(pl2['requests'])))
        # every answer that is not a 200 JSON array is a date without events (a weekend or holiday under the cleared reading, or a
        # lost trading date); the coverage, per-day and monthly rules below and the fill decide whether that lost window hours
        arrays, no_events = [], {}
        for r in ctx['recs2']:
            qd = urllib.parse.parse_qs(urllib.parse.urlsplit(str(r.get('url'))).query).get('trading_session_date', [''])[0]
            body = open(os.path.join(ctx['p2'], 'raw', r['file']), 'rb').read() if r.get('status') == 200 and not r.get('error') else None
            arr = cde_array(body)
            if arr is not None:
                arrays.append((r['id'], arr))
                continue
            kind = ('network error or size cap' if r.get('error') else
                    ('200 body not a JSON array' if r.get('status') == 200 else 'status %s' % r.get('status')))
            no_events.setdefault(kind, []).append(qd)
        fund_c, marks_c, bad = parse_cde(arrays, sel['symbol'], u0, T1, up)
        n_us = len(month_starts(u0, T1)) - 1 if u0 < T1 else 0
        hours = list(range(u0 + HOUR, T1, HOUR)) if u0 < T1 else []
        have = sum(1 for t in hours if t in fund_c)
        cov = have / len(hours) if hours else 0.0
        run_, gap_max = 0, 0
        for t in hours:
            run_ = 0 if t in fund_c else run_ + 1
            gap_max = max(gap_max, run_)
        mcov, dcount = {}, {}
        if u0 < T1:
            mb = month_starts(u0, T1)
            for a_, b_ in zip(mb[:-1], mb[1:]):
                hh = [t for t in range(max(a_, u0 + HOUR), b_, HOUR) if t < T1]
                mcov[ym(a_)] = sum(1 for t in hh if t in fund_c) / len(hh) if hh else 0.0
        for t in hours:
            dcount.setdefault(t // DAY * DAY, 0)
            if t in fund_c:
                dcount[t // DAY * DAY] += 1
        thin_days = [iso_day(d) for d in sorted(dcount) if dcount[d] < US_DAY_MIN_HOURS]
        pchk, pprob = premium_checks(fund_c, marks_c)
        us.update({'selected': sel, 'candidates': pl2.get('candidates'), 'window': [iso_t(u0), iso_t(T1)], 'months': n_us,
                   'hours_with_funding': have, 'hours': len(hours), 'coverage': cov, 'longest_missing_hours': gap_max,
                   'monthly_coverage': mcov, 'days': len(dcount), 'days_below_min_hours': thin_days[:50],
                   'phase2_stopped': st2.get('reason') if isinstance(st2, dict) else None,
                   'funding_interval_minutes': sel.get('funding_interval_minutes'),
                   'dates_without_events': {k: len(v) for k, v in sorted(no_events.items())},
                   'dates_without_events_first': {k: v[:20] for k, v in sorted(no_events.items())},
                   'bad_entries': bad, 'premium_checks': pchk,
                   'requests': len(pl2['requests']), 'receipts': len(ctx['recs2']),
                   'non_200': sum(1 for r in ctx['recs2'] if r.get('status') != 200 or r.get('error'))})
        if n_us < US_MIN_MONTHS:
            up.append('US window has %d full months (min %d)' % (n_us, US_MIN_MONTHS))
        if cov < US_COVERAGE_MIN:
            up.append('US funding covers %.4f of hours (min %.2f)' % (cov, US_COVERAGE_MIN))
        if hours and bad > US_BAD_MAX_FRAC * len(hours):
            up.append('%d bad US entries (max %.0f)' % (bad, US_BAD_MAX_FRAC * len(hours)))
        if thin_days:
            up.append('%d UTC days have fewer than %d hours with funding (first %s)' % (len(thin_days), US_DAY_MIN_HOURS, thin_days[0]))
        thin = sorted(m for m, v in mcov.items() if v < US_MONTH_COVERAGE_MIN)
        if thin:
            up.append('US funding covers less than %.2f of the hours in %s' % (US_MONTH_COVERAGE_MIN, ', '.join(thin[:6])))
        up += pprob
        us['gate']['problems'] += up
        us['gate']['pass'] = not us['gate']['problems']
        if us['gate']['pass']:
            k0 = (u0 - T0) // HOUR
            TU, RU = T[k0:], R[k0:]
            us_s, us_sims = {}, {}
            for sc in ('S1', 'S3'):
                sim = us_sims[sc] = simulate(TU, RU, fund_c, COSTS[sc])
                rows = month_rows(sim, cash, u0, T1)
                us_s[sc] = summarize(sim, rows, u0, T1)
                if sc == 'S1':
                    outs['monthly-us-S1.csv'] = write(os.path.join(out, 'monthly-us-S1.csv'), months_csv(rows))
            simb = simulate(TU, RU, fund_b, COSTS['S1'])
            us_s['binance_funding_same_window_S1'] = summarize(simb, month_rows(simb, cash, u0, T1), u0, T1)
            for acct in ACCOUNTS:
                sim = us_sims['integer_contracts_usd_%d' % int(acct)] = simulate(TU, RU, fund_c, COSTS['S1'], contract=CONTRACT_SOL, capital=acct)
                us_s['integer_contracts_usd_%d' % int(acct)] = summarize(sim, month_rows(sim, cash, u0, T1), u0, T1)
            # descriptive: the venue margin; C9 stays at 25%
            us_s['venue_short_initial_margin_raw'] = sel.get('short_initial_margin')
            us_s['venue_short_initial_margin'] = venue_margin(sel.get('short_initial_margin'))
            for tag, mmv in (('maintenance_35', 0.35), ('maintenance_venue_initial', us_s['venue_short_initial_margin'])):
                if mmv is None:
                    us_s['integer_contracts_usd_10000_%s' % tag] = None
                    continue
                sim = simulate(TU, RU, fund_c, COSTS['S1'], prm=dict(PRM, maintenance=mmv), contract=CONTRACT_SOL, capital=10000.0)
                us_s['integer_contracts_usd_10000_%s' % tag] = summarize(sim, month_rows(sim, cash, u0, T1), u0, T1)
            us['stats'] = us_s
            if fallback:
                us_lo = {k: summarize(us_sims[k], month_rows(us_sims[k], cash_lo, u0, T1), u0, T1) for k in ('S1', 'integer_contracts_usd_10000')}
            # hours without a funding event are paid nothing; C8 and C9 must not depend on that (at either cash level)
            us_missing = [t for t in hours if t not in fund_c]
            if us_missing:
                us_rates = sorted(v for t, v in fund_c.items() if u0 < t < T1)
                A = max(abs(quantile(us_rates, US_FILL_QUANTILE)), abs(quantile(us_rates, 1.0 - US_FILL_QUANTILE)))
                fill_sums = {}
                for tag, sgn in (('low', -1.0), ('high', 1.0)):
                    ff = dict(fund_c)
                    ff.update({t: sgn * A for t in us_missing})
                    s1 = simulate(TU, RU, ff, COSTS['S1'])
                    si = simulate(TU, RU, ff, COSTS['S1'], contract=CONTRACT_SOL, capital=10000.0)
                    fill_sums[tag] = {'S1': summarize(s1, month_rows(s1, cash, u0, T1), u0, T1),
                                      'integer_contracts_usd_10000': summarize(si, month_rows(si, cash, u0, T1), u0, T1)}
                    if fallback:
                        fill_sums[tag + '_at_lower_cash'] = {
                            'S1': summarize(s1, month_rows(s1, cash_lo, u0, T1), u0, T1),
                            'integer_contracts_usd_10000': summarize(si, month_rows(si, cash_lo, u0, T1), u0, T1)}
                us_fill = dict(fill_sums, hours=len(us_missing), rate_bound=A)
            # an unverifiable sign/unit check: C8 and C9 under every reading of the rate (with its fills, at each cash level)
            if pchk['verdict'] == 'unverifiable':
                us_read = {}
                for fac, rtag in US_READINGS[1:]:
                    fk = {t: fac * v for t, v in fund_c.items()}
                    series = [(rtag, fk)]
                    if us_missing:
                        for ftag, sgn in (('low', -1.0), ('high', 1.0)):
                            ff = dict(fk)
                            ff.update({t: sgn * abs(fac) * A for t in us_missing})
                            series.append(('%s_fill_%s' % (rtag, ftag), ff))
                    for tag, ff in series:
                        s1 = simulate(TU, RU, ff, COSTS['S1'])
                        si = simulate(TU, RU, ff, COSTS['S1'], contract=CONTRACT_SOL, capital=10000.0)
                        us_read[tag] = {'S1': summarize(s1, month_rows(s1, cash, u0, T1), u0, T1),
                                        'integer_contracts_usd_10000': summarize(si, month_rows(si, cash, u0, T1), u0, T1)}
                        if fallback:
                            us_read[tag + '_at_lower_cash'] = {
                                'S1': summarize(s1, month_rows(s1, cash_lo, u0, T1), u0, T1),
                                'integer_contracts_usd_10000': summarize(si, month_rows(si, cash_lo, u0, T1), u0, T1)}
    res['us'] = us
    C = criteria(prim, us.get('stats') if us['gate']['pass'] else None)
    variants = {}
    if fallback:
        variants['cash'] = [criteria(prim_lo, us_lo if us['gate']['pass'] else None)]
        res['cash_lower_bound'] = {'cash_percent': CASH_LOWER_BOUND_PERCENT, 'primary': prim_lo, 'us': us_lo,
                                   'criteria_at_fallback': dict(C), 'criteria_at_lower_bound': variants['cash'][0]}
    if us_fill is not None:
        variants['fill'] = [criteria(prim, us_fill['low']), criteria(prim, us_fill['high'])]
        us_fill['criteria_low'], us_fill['criteria_high'] = variants['fill']
        if fallback:
            variants['cash_fill'] = [criteria(prim_lo, us_fill['low_at_lower_cash']), criteria(prim_lo, us_fill['high_at_lower_cash'])]
            us_fill['criteria_low_at_lower_cash'], us_fill['criteria_high_at_lower_cash'] = variants['cash_fill']
        res['us']['missing_hours_bounds'] = us_fill
    if us_read is not None:
        rc = {tag: criteria(prim, v) for tag, v in us_read.items()}
        variants['reading'] = [rc[tag] for tag in sorted(rc)]
        res['us']['readings'] = {'factors': [[fac, rtag] for fac, rtag in US_READINGS], 'stats': us_read,
                                 'criteria': {tag: {k: v[k] for k in ('C8_us_venue_hurdle_and_funding', 'C9_us_10k_contracts')}
                                              for tag, v in sorted(rc.items())}}
    C, undecided = merge_bounds(C, variants)
    res['unresolved_by'] = undecided
    return finish(decide(C, us['gate']['problems'], undecided.get('cash', []), undecided.get('fill', []),
                         undecided.get('cash_fill', []), undecided.get('reading', []),
                         (us.get('premium_checks') or {}).get('unverifiable_reason')), C)

def main(argv):
    a = argv[1:]
    keys = ['analyze', '--data-root', None, '--inputs', None, '--out', None, '--record-pin', None, '--list-pin', None]
    if len(a) != len(keys) or any(k is not None and a[i] != k for i, k in enumerate(keys)):
        sys.stderr.write(__doc__)
        return 2
    analyze(a[2], a[4], a[6], a[8], a[10])
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
