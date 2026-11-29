"""v1.1 F1 residual: missing US hours are paid zero funding. v1.2 bounds the loss (Phase 2 COMPLETED with a receipt for every
request, >= 90% of hours, >= 80% in every month, no run > 72 h, <= 1% bad entries) but a Phase 2 that completes with some
session dates failing (HTTP 500 after the retry, receipts present, capture exit 3) still passes the US gate, and the
engine pays zero on those days. If the failed days are the negative-funding days, C8 flips.
World: US funding 6e-6/h plus the frozen wiggle, but -4e-5/h on the session dates whose YYYYMMDD is divisible by 11 (about 1
day in 11, never two in a row). (a) complete capture; (b) the same world where those session dates return 500 twice.
Real capture_009.py on the frozen fake network and real p009.py analyze; synthetic data only.
usage: python3 -B -I missing_days_bias.py WORK OUT.json"""
import json, os, shutil, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import harness as H
T, kt, HOUR, DAY = H.T, H.kt, H.HOUR, H.DAY
work, outp = sys.argv[1], sys.argv[2]
os.makedirs(work)
wiggle = lambda t: 0.000002 * (((t // HOUR) % 5) - 2) / 2.0
bad_date = lambda d: int(d.replace('-', '')) % 11 == 0
session_of = lambda t: T.iday(t + 2 * HOUR)            # the frozen generator puts hour t in session date D when D-2h <= t < D+22h
rate = lambda t: -0.00004 if bad_date(session_of(t)) else 0.000006 + wiggle(t)


def fail_bad_dates(m, u, b, n):
    if '/rest/funding-rate' in u and bad_date(u.rsplit('=', 1)[1]):
        return 500, b'{"message":"internal error"}'
    return None


out = {}
for tag, kw in (('a_complete', {}), ('b_bad_dates_return_500', {'faults': fail_bad_dates})):
    s, root = H.world(tag, work, cde_rate=rate, **kw)
    keep = {k: s[k] for k in ('capture_exit', 'gate_A', 'gate_B', 'us_gate', 'us_coverage', 'us_phase2_stopped', 'us_problems',
                              'us_S1_annualized_excess', 'us_S1_funding_component', 'decision')}
    keep['C8'] = (s['criteria'] or {}).get('C8_us_venue_hurdle_and_funding')
    keep['C9'] = (s['criteria'] or {}).get('C9_us_10k_contracts')
    res = json.load(open(os.path.join(root, 'out-%s' % tag, 'results.json')))
    u = res['us']
    keep.update(longest_missing_hours=u.get('longest_missing_hours'), min_monthly_coverage=min((u.get('monthly_coverage') or {0: None}).values()),
                non_200_receipts=u.get('non_200'), receipts=u.get('receipts'), requests=u.get('requests'))
    out[tag] = keep
    print(tag, json.dumps(keep), flush=True)
    shutil.rmtree(root, ignore_errors=True)
json.dump(out, open(outp, 'x'), indent=1, sort_keys=True)
shutil.rmtree(work, ignore_errors=True)
