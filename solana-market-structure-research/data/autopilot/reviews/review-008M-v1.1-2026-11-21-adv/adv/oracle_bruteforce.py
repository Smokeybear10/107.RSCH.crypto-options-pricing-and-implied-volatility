"""Reviewer's independent oracle for the v1.1 reading-robust rule (written from protocol-008M-v1.1.md, not from test_p008m.py).
Holidays derived by rule; ET via zoneinfo. Compares p008m.robust_class over a dense grid of digits x filing dates."""
import datetime as dt
import importlib.util
import sys
import zoneinfo

NY = zoneinfo.ZoneInfo('America/New_York')
UTC = dt.timezone.utc
code = sys.argv[1]
spec = importlib.util.spec_from_file_location('p008m_copy', code)
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


def nth_wd(y, mo, wd, n):
    d = dt.date(y, mo, 1)
    d += dt.timedelta(days=(wd - d.weekday()) % 7)
    return d + dt.timedelta(weeks=n - 1)


def last_wd(y, mo, wd):
    d = dt.date(y, mo + 1, 1) - dt.timedelta(days=1)
    return d - dt.timedelta(days=(d.weekday() - wd) % 7)


def observed(d):
    return d - dt.timedelta(days=1) if d.weekday() == 5 else d + dt.timedelta(days=1) if d.weekday() == 6 else d


hol = set()
for y in (2024, 2025, 2026, 2027):
    for d in (observed(dt.date(y, 1, 1)), nth_wd(y, 1, 0, 3), nth_wd(y, 2, 0, 3), last_wd(y, 5, 0), observed(dt.date(y, 6, 19)),
              observed(dt.date(y, 7, 4)), nth_wd(y, 9, 0, 1), nth_wd(y, 10, 0, 2), observed(dt.date(y, 11, 11)), nth_wd(y, 11, 3, 4),
              observed(dt.date(y, 12, 25))):
        hol.add(d)
closures = {dt.date(2025, 1, 9), dt.date(2025, 12, 24), dt.date(2025, 12, 26)}
mine = {d.isoformat() for d in hol | closures if dt.date(2024, 1, 1) <= d <= dt.date(2026, 12, 31)}
print('holiday list identical to frozen NON_BUSINESS:', mine == set(m.NON_BUSINESS), sorted(mine ^ set(m.NON_BUSINESS)))


def biz(d):
    return d.weekday() < 5 and d not in hol and d not in closures


def nbiz(d):
    d += dt.timedelta(days=1)
    while not biz(d):
        d += dt.timedelta(days=1)
    return d


def cls(wall, fd):
    t = wall.time()
    if not (biz(wall.date()) and dt.time(6) <= t < dt.time(22, 1)):
        return 'HOURS'
    if t <= dt.time(17, 30):
        return 'REG' if fd == wall.date() else 'ADJ'
    return 'LATE' if fd in (wall.date(), nbiz(wall.date())) else 'ADJ'


def oracle(digits, fd):
    inst = {'ET': digits.replace(tzinfo=NY).astimezone(UTC), 'EST': (digits + dt.timedelta(hours=5)).replace(tzinfo=UTC),
            'UTC': digits.replace(tzinfo=UTC)}
    c = {}
    for r, u in inst.items():
        wall = digits if r == 'ET' else u.astimezone(NY).replace(tzinfo=None)
        c[r] = cls(wall, fd)
    s = set(c.values())
    if s == {'REG'}:
        latest = max(inst.values())
        a = latest + dt.timedelta(seconds=5400)
        midnight = dt.datetime(a.year, a.month, a.day, tzinfo=UTC)
        dec = midnight if a == midnight else midnight + dt.timedelta(days=1)
        return 'REG', dec, c
    if len(s) == 1:
        return s.pop(), None, c
    return 'DEP', None, c


MAP = {m.A_REG: 'REG', m.A_DEP: 'DEP', m.A_LATE: 'LATE', m.A_ADJ: 'ADJ', m.A_HOURS: 'HOURS'}
times = [dt.time(h, mi) for h in range(24) for mi in range(0, 60, 5)]
for hh, mm, ss in ((5, 59, 59), (9, 59, 59), (10, 59, 59), (16, 30, 1), (17, 29, 59), (17, 30, 1), (22, 0, 59), (22, 1, 0), (23, 59, 59),
                   (0, 59, 59), (1, 30, 0), (2, 30, 0)):
    times.append(dt.time(hh, mm, ss))
times.append(dt.time(17, 30, 0, 500000))
times.append(dt.time(16, 30, 0, 1))
bad, n, reg = [], 0, 0
d = dt.date(2024, 12, 20)
while d <= dt.date(2026, 11, 10):
    fds = {d, nbiz(d), d - dt.timedelta(days=1), d + dt.timedelta(days=1)}
    for t in times:
        digits = dt.datetime.combine(d, t)
        for fd in fds:
            n += 1
            want, wdec, wc = oracle(digits, fd)
            got = m.robust_class(digits, fd)
            gc = MAP[got['availability']]
            gdec = got.get('_dec')
            if want == 'REG':
                reg += 1
            if gc != want or gdec != wdec:
                bad.append((digits.isoformat(), fd.isoformat(), want, gc, wc, got['classes_by_reading']))
            exp_str = '|'.join('%s:%s' % (r, wc[r]) for r in ('ET', 'EST', 'UTC'))
            if exp_str != got['classes_by_reading']:
                bad.append(('per-reading', digits.isoformat(), fd.isoformat(), exp_str, got['classes_by_reading']))
    d += dt.timedelta(days=1)
print('grid points', n, 'robust REG points', reg, 'disagreements', len(bad))
for b in bad[:15]:
    print('  ', b)
