"""Adversarial worlds for protocol 009. Each demo builds a synthetic world with the frozen generator, captures it with the
real capture_009.py against the frozen fake network (plus a reviewer fault/override), analyzes it with the real p009.py and
prints the outcome. Usage: python3.13 -B -I demos.py OUT.json [NAME,...]   (run from /tmp)."""
import json
import os
import shutil
import sys
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import harness as H  # noqa: E402

T = H.T
kt, HOUR, DAY = T.kt, T.HOUR, T.DAY
WORK = os.path.join(H.REVIEW, 'demo-work')


def run(w, tag, post=None, plan2_override=None):
    work = os.path.join(WORK, tag)
    H.fresh(work)
    try:
        root, pdir, code, exc, net = H.build_capture(w, work, plan2_override=plan2_override)
        if post:
            post(root, pdir)
        res = H.analyze(root, pdir, tag)
        b = H.brief(res)
        b['capture_exit'] = code
        b['capture_exception'] = type(exc).__name__ if exc else None
        return b
    finally:
        shutil.rmtree(work, ignore_errors=True)


def cap_dir(root):
    return os.path.join(root, T.STUDY, 'capture-009')


# ---------------- demos ----------------
def d_ds_store():
    """Finder writes .DS_Store into a folder the operator opens; gate A then fails for good."""
    out = {}
    out['control_pass'] = run(H.world('pass'), 'dss-control')

    def add(root, pdir):
        open(os.path.join(cap_dir(root), '.DS_Store'), 'wb').write(b'\x00\x00\x00\x01Bud1')
    out['with_.DS_Store_in_capture-009'] = run(H.world('pass'), 'dss', post=add)
    return out


def d_early_instrument():
    """US window start (first session + 2 days) vs Phase-2 request floor (2025-08-01) disagree for early listings."""
    out = {}
    for first in ('2025-07-21', '2025-06-29', '2025-06-28', '2025-06-02'):
        w = H.world('early_%s' % first, instruments=[T.BTC_PERP, T.SOL_DATED, dict(T.SOL_PERP, first_trading_session_date=first)])
        out['first_session_%s' % first] = run(w, 'early-%s' % first)
    return out


def d_c8_weak():
    """C8 needs only US mean excess > 0: zero or negative US funding still yields PROVISIONALLY SUPPORTED."""
    out = {}
    for lab, f in (('cde_rate_zero', lambda t: 0.0), ('cde_rate_minus_1.3pct_per_year', lambda t: -0.0000015)):
        out[lab] = run(H.world('c8_%s' % lab, cde_rate=f), 'c8-%s' % lab)
    return out


def _cde_override(transform):
    """A fault hook that answers every funding-rate GET itself (status 200) with transformed fixture events."""
    def f(method, url, body, n, w=None):
        return None

    def make(w):
        def fault(method, url, body, n):
            if '/rest/funding-rate' not in url:
                return None
            qs = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
            ev = T.session_events(qs['trading_session_date'][0], w['cde_rate'], qs['symbol'][0])
            ev = transform(ev, qs['trading_session_date'][0])
            return 200, json.dumps(ev).encode()
        return fault
    return make


def d_sign_unit():
    """The US funding rate's sign and unit are assumed; the captured future/spot marks that could check them are ignored."""
    out = {}

    # (a) every event says the future trades 1% BELOW spot (shorts should pay under the usual convention), rate positive
    def disc(ev, d):
        for e in ev:
            e['spot_mark_price'], e['future_mark_price'] = '200.00', '198.00'
        return ev
    w = H.world('sign_discount')
    w['faults'] = _cde_override(disc)(w)
    out['future_below_spot_but_rate_positive'] = run(w, 'sign-discount')

    # (b) the same hourly rate quoted in percent (100x): accepted by the |rate| <= 1% bound
    w = H.world('unit_percent', cde_rate=lambda t: 100.0 * (0.0000125 + 0.000002 * (((t // HOUR) % 5) - 2) / 2.0))
    out['rate_quoted_in_percent_100x'] = run(w, 'unit-percent')
    return out


def d_prelaunch_kobe():
    """Window 000 (2022-10-17 .. 11-01) starts two weeks before JitoSOL existed; one pre-launch entry with data 0 or null
    gates the whole study although the primary window starts 2022-12-01."""
    out = {}
    for lab, val in (('data_0', 0), ('data_null', None)):
        w = H.world('prelaunch_%s' % lab)

        def make(w, val=val):
            def fault(method, url, body, n):
                if 'jitosol_sol_ratio' in url and b'"start":"2022-10-17' in (body or b''):
                    a, b = kt(2022, 10, 17), kt(2022, 11, 1)
                    pre = [{'data': val, 'date': T.iso(t)} for t in range(a, kt(2022, 10, 31), DAY)]
                    sel = [{'data': v, 'date': T.iso(t)} for t, v in w['ratio'] if a <= t < b]
                    return 200, json.dumps({'ratios': pre + sel}).encode()
                return None
            return fault
        w['faults'] = make(w)
        out[lab] = run(w, 'prelaunch-%s' % lab)
    return out


def d_binance_out_of_window():
    """Binance rows OUTSIDE the primary window (2021-11 .. 2022-11) are validated too; rules not in the protocol text."""
    out = {}
    nov22 = kt(2022, 11, 9, 16)
    w = H.world('bin_oow_rate', bin_rate=lambda t: -0.0125 if t == nov22 else 0.0001 + 0.00002 * (((t // (8 * HOUR)) % 7) - 3) / 3.0)
    out['one_rate_-1.25pct_on_2022-11-09'] = run(w, 'bin-oow-rate')
    w = H.world('bin_oow_time')
    ms, iv, r = w['bin']['2021-12'][0]
    w['bin']['2021-12'][0] = (ms + 120000, iv, r)
    out['one_settlement_2min_off_in_2021-12'] = run(w, 'bin-oow-time')
    return out


def d_missing_spike_candle():
    """A missing candle is filled with high = previous close, so a missing spike hour hides a liquidation."""
    out = {}
    spike = kt(2024, 3, 15, 13)
    out['control_liquidation_world'] = run(H.world('liq', spikes=((spike, 1.7),)), 'liq-control')
    out['same_world_spike_candle_missing'] = run(H.world('liq_missing', spikes=((spike, 1.7),), remove=(spike,)), 'liq-missing')
    return out


def d_cde_one_null():
    """One unreadable US funding entry out of ~10,000 fails the US gate although coverage is ~100%."""
    def one_null(ev, d):
        if d == '2026-01-15':
            ev[5]['funding_rate'] = None
        return ev
    w = H.world('cde_null')
    w['faults'] = _cde_override(one_null)(w)
    return {'one_null_rate_2026-01-15': run(w, 'cde-null')}


def d_precedence_world():
    """A world where a primary criterion is false AND the US venue is unresolved: the precedence rule decides."""
    w = H.world('neg_and_no_us', bin_rate=lambda t: -0.00005, instruments=[T.BTC_PERP, T.SOL_DATED])
    return {'neg_funding_and_no_instrument': run(w, 'prec')}


def d_interrupt_before_fred():
    """Ctrl-C right before the FRED request: no FRED receipt at all; analysis still gives a decision on the fallback."""
    w = H.world('int_fred')
    N1 = 101

    def boom(m, u, b, n):
        if n == N1 - 1:          # the 100th HTTP call is the FRED GET (index 99)
            raise KeyboardInterrupt()
        return None
    w['faults'] = boom
    return {'ctrl_c_at_fred': run(w, 'int-fred')}


DEMOS = {'ds_store': d_ds_store, 'early_instrument': d_early_instrument, 'c8_weak': d_c8_weak, 'sign_unit': d_sign_unit,
         'prelaunch_kobe': d_prelaunch_kobe, 'binance_out_of_window': d_binance_out_of_window,
         'missing_spike_candle': d_missing_spike_candle, 'cde_one_null': d_cde_one_null, 'precedence_world': d_precedence_world,
         'interrupt_before_fred': d_interrupt_before_fred}


def main(argv):
    out_path = argv[1]
    names = argv[2].split(',') if len(argv) > 2 else list(DEMOS)
    res = {}
    for n in names:
        res[n] = DEMOS[n]()
        print(n, json.dumps(res[n], default=str)[:3000], flush=True)
    with open(out_path, 'w') as f:
        f.write(json.dumps(res, indent=1, sort_keys=True, default=str) + '\n')
    shutil.rmtree(WORK, ignore_errors=True)


if __name__ == '__main__':
    main(sys.argv)
