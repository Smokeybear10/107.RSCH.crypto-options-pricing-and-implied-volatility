"""Where protocol 011 v1.1's Kobe limits come from (RISE_MIN, RISE_MAX, CHAIN_ABOVE_MAX). Offline.

Reads the Kobe JitoSOL/SOL ratio answers saved by study 009's capture and uses only entries dated before the study window
(2026-06-15T00:00Z). Later entries are dropped as they are read and enter no figure. A Kobe ratio is the stake pool's own rate,
not a market price.

usage: python3 -B -I kobe_rise_011.py CAPTURE_009_DIR OUT.json
"""
import datetime
import hashlib
import json
import pathlib
import sys
from bisect import bisect_right

T0, HOUR, DAY = 1781481600, 3600, 86400
src, out = pathlib.Path(sys.argv[1]), sys.argv[2]
iso = lambda t: datetime.datetime.fromtimestamp(t, datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
ts = lambda y, m, d: int(datetime.datetime(y, m, d, tzinfo=datetime.timezone.utc).timestamp())
obs, files = {}, 0
for f in sorted(src.rglob('*')):
    if not f.is_file():
        continue
    try:
        d = json.loads(f.read_bytes())
    except ValueError:
        continue
    if isinstance(d, dict) and isinstance(d.get('ratios'), list):
        files += 1
        for e in d['ratios']:
            t = int(datetime.datetime.fromisoformat(e['date'].replace('Z', '+00:00')).timestamp())
            if t < T0:
                obs[t] = float(e['data'])
s = sorted(obs.items())
t_, v_ = [a for a, _ in s], [b for _, b in s]
assert t_[-1] < T0


def figures(frm):
    rise = []
    for t, v in s:
        if t < frm or t + 7 * DAY > t_[-1]:
            continue
        i = bisect_right(t_, t + 7 * DAY) - 1                # the last snapshot at or before t + 7 days, as in p011.py
        if t + 7 * DAY - t_[i] <= 48 * HOUR:
            rise.append(v_[i] / v - 1)
    k = [i for i, t in enumerate(t_) if t >= frm]
    step = lambda n: max(v_[i + n] / v_[i] - 1 for i in k if i + n < len(v_) and t_[i + n] - t_[i] <= 60 * HOUR)
    return {'spans': len(rise), 'rise_7d_bp_min': round(min(rise) * 1e4, 2), 'rise_7d_bp_max': round(max(rise) * 1e4, 2),
            'largest_rise_bp_over_1_snapshot': round(step(1) * 1e4, 2), 'largest_rise_bp_over_2_snapshots': round(step(2) * 1e4, 2)}


res = {'what': 'Kobe JitoSOL/SOL ratio before the protocol 011 window only', 'source': 'study 009 capture (capture-009-v1.6)',
       'source_record_sha256': hashlib.sha256((src / 'capture-record-009.json').read_bytes()).hexdigest(), 'files_with_ratios': files,
       'snapshots': len(s), 'first': iso(t_[0]), 'last': iso(t_[-1]), 'window_start': iso(T0),
       'all_history': figures(0), 'from_2025_06_15': figures(ts(2025, 6, 15)), 'from_2026_01_01': figures(ts(2026, 1, 1))}
with open(out, 'x') as f:
    f.write(json.dumps(res, indent=1, sort_keys=True) + '\n')
print(json.dumps(res, indent=1, sort_keys=True))
