import sys
# Narrow README edits for recorder 2.1.0, rule v2 (PROPOSED), proposed dq-003 and the dq-001 provenance note (refuses to run twice).
# usage: python3 -I readme_update_v210.py <staging root README.md> <data/lst-recorder-v2-20261115/README.md>
root_p, rec_p = sys.argv[1], sys.argv[2]
XCHK = 'four cross-checks (most sharing PublicNode or chain history, so not independent sources) agree on 4.658 slots/s'

s = open(root_p, encoding='utf-8').read()
assert 'lst_recorder_v2_1_0.py' not in s, 'root README already updated'
old = 'four references agree on 4.658 slots/s'
assert s.count(old) == 1
s = s.replace(old, XCHK)
lines = s.split('\n')
i = next(k for k, l in enumerate(lines) if l.startswith('- Same folder — `timing-diagnostic-001/`'))
lines.insert(i + 1, '- Same folder — `clock-coverage-calibration-rule-v2.md`, `lst_recorder_v2_1_0.py`, `verify_run_v2_1_0.py`, `test_recorder_v2_1_0.py` and '
                    '`pilot-dq-003-native.PROPOSED.md`: an **offline-only** corrected rule v2 with recorder and verifier 2.1.0. The epoch check is epoch-counter '
                    'consistency only; the 200 ms target is a pinned assumption; the complete budget is 8 preflight + 52 scheduled = 60 reads and 120 + 600 = 720 s; '
                    'each block-time point may use one alternative, for listed null or skipped cases only. 53/53 mocked checks pass under cloud Python 3.10.20 and '
                    '3.13.18 and the Mac VM Python 3.10.12. Not reviewed, frozen or run; no API preflight or public request was made. '
                    '`pilot-dq-001-freeze-provenance-note.md`: 8/9 dq-001 pins match, because the living README changed after the freeze.')
n = next(k for k, l in enumerate(lines) if l.startswith('python3 -I -B data/lst-recorder-v2-20261115/timing-diagnostic-001/timing_diagnostic_001.py'))
lines.insert(n + 1, 'python3 -I -B data/lst-recorder-v2-20261115/test_recorder_v2_1_0.py /tmp/v210test   # offline mocked recorder 2.1.0 tests (scratch outside this folder; no public request)')
open(root_p, 'w', encoding='utf-8').write('\n'.join(lines))

t = open(rec_p, encoding='utf-8').read()
assert 'lst_recorder_v2_1_0.py' not in t, 'recorder README already updated'
old = 'four independent references agree on 4.658 slots/s'
assert t.count(old) == 1
t = t.replace(old, XCHK)
sec = '''## Update: recorder 2.1.0, rule v2 and proposed dq-003 (offline only; not reviewed, frozen or run)
- `clock-coverage-calibration-rule-v2.md`, `.json`: **PROPOSED** corrected rule; v1 is preserved unchanged.
  - The epoch check is epoch-counter consistency only. The 200 ms target is a pinned operating assumption.
  - Complete budget: 8 preflight + 52 scheduled = 60 reads; 120 + 600 = 720 s; 5 MB.
  - Each block-time point may use one alternative, for listed null or skipped cases only.
  - Every threshold carries its calibration origin; several are design fit on exposed rec24 data.
- `lst_recorder_v2_1_0.py`, `verify_run_v2_1_0.py`, `test_recorder_v2_1_0.py`: minimal new versions under new filenames; 2.0.0 and 2.0.1 are unchanged.
- `offline-checks/test-recorder-v2.1.0-cloud-py31020.json`, `-cloud-py31318.json`, `-mac-vm-py31012.json`: 53/53 mocked checks over 66 recorder runs, no public request, no real sleep.
- `pilot-dq-003-native.PROPOSED.md`, `.config.json`: a reviewable proposed pilot with the unchanged dq-002 schedule. Not frozen; no preflight or request made.
- `pilot-dq-001-freeze-provenance-note.md`: 8/9 dq-001 pins match, because this living README changed after the freeze. Nothing was restored or rewritten.
- Wording corrections for timing diagnostic 001 (its files are unchanged):
  - its 0/325 and 41/42 replays are design fit on exposed rec24 data, not validation;
  - its "suspended" intervals are clock-divergence intervals, not confirmed OS sleep;
  - `cf-cache-status: DYNAMIC` rules out the Cloudflare edge cache only.

## Commands'''
assert t.count('## Commands') == 1
t = t.replace('## Commands', sec)
old_cmd = 'python3 -I -B timing-diagnostic-001/timing_diagnostic_001.py --root ../.. --out /tmp/td1.json --md /tmp/td1.md   # read-only replay\n'
assert t.count(old_cmd) == 1
t = t.replace(old_cmd, old_cmd + 'python3 -I -B test_recorder_v2_1_0.py <scratch dir outside this folder> --out <results.json>   # 2.1.0 mocked tests\n'
                                  'python3 -I verify_run_v2_1_0.py runs/<run_id> --out <report.json>   # 2.1.0 offline verifier\n')
open(rec_p, 'w', encoding='utf-8').write(t)
print('README files updated')
