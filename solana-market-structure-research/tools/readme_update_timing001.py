import sys
# Narrow README edits for recorder 2.0.1, native pilot dq-002 (FAIL), timing diagnostic 001 and the PROPOSED rule v1 (refuses to run twice).
# usage: python3 -I readme_update_timing001.py <staging root README.md> <data/lst-recorder-v2-20261115/README.md>
root_p, rec_p = sys.argv[1], sys.argv[2]

s = open(root_p, encoding='utf-8').read()
assert 'timing-diagnostic-001' not in s, 'root README already updated'
lines = s.split('\n')
i = next(k for k, l in enumerate(lines) if l.startswith('- `data/lst-recorder-v2-20261115/`'))
lines.insert(i + 1, '- Same folder — `timing-diagnostic-001/` and `clock-coverage-calibration-rule-v1.md`: native pilot dq-002 (recorder 2.0.1, run by root) was a '
                    '**DATA-QUALITY FAIL** after 65 s on the slot-rate guard (4.671 slots/s against a frozen 4.0 maximum; 18 reads, all HTTP 200). A read-only replay '
                    'of recorded clock fields shows the frozen [1.5, 4.0] band is **not justified** under the official 200 ms slots: four references agree on 4.658 '
                    'slots/s, and the band trips all 325 healthy rec24 minutes. Rule v1 (per-run calibration plus an elapsed-time audit) is PROPOSED only; no run was launched.')
n = next(k for k, l in enumerate(lines) if l.startswith('python3 -I -B data/lst-recorder-v2-20261115/test_recorder_v2.py'))
lines.insert(n + 1, 'python3 -I -B data/lst-recorder-v2-20261115/timing-diagnostic-001/timing_diagnostic_001.py --root . --out /tmp/td1.json --md /tmp/td1.md   # read-only timing replay; compare with the saved JSON')
open(root_p, 'w', encoding='utf-8').write('\n'.join(lines))

t = open(rec_p, encoding='utf-8').read()
assert 'timing-diagnostic-001' not in t, 'recorder README already updated'
old = '- `runs/<run_id>/`: run outputs (`RUN.lock`, `journal-NNN.ndjson`, `checkpoints.ndjson`, `STOPPED.json`). None exist yet.'
assert t.count(old) == 1
t = t.replace(old, '- `runs/<run_id>/`: run outputs (`RUN.lock`, `journal-NNN.ndjson`, `checkpoints.ndjson`, `STOPPED.json`). Only `runs/pilot-dq-002-native/` exists (see the update below).')
sec = '''## Update: 2.0.1, native pilot dq-002 and timing diagnostic 001
- `lst_recorder_v2_0_1.py`, `test_recorder_v2_0_1.py`: version 2.0.1, made by root and an independent code agent. It fixes stale send deadlines after fsync/checkpoint and hidden urllib redirects. 34/34 offline checks pass under native CPython 3.10.21 (`offline-2.0.1-preflight.json`).
- `native-route-lifetime-preflight-001.json`: root's managed foreground session (CPython 3.10.21, Darwin arm64) kept a network-free process alive for 210.037 s.
- `pilot-dq-002-native.md`, `.config.json`, `.frozen`, `runs/pilot-dq-002-native/`, `pilot-dq-002-native-result.md`, `-verifier.json`, `-independent-acceptance.json`: one live attempt. **DATA-QUALITY FAIL** after 65.118 s on `GUARD_SLOT_RATE_ANOMALY` (4.671 slots/s against the frozen 4.0 maximum); 18 reads, all HTTP 200.
- `timing-diagnostic-001/`: a read-only replay of recorded clock fields, with no data-provider request. The absolute band [1.5, 4.0] is **not justified**: four independent references agree on 4.658 slots/s under the official 200 ms slots (5.0 nominal), and the band trips all 325 healthy rec24 minutes.
- `clock-coverage-calibration-rule-v1.md`, `.json`: **PROPOSED** per-run calibration, a two-base interval guard and an elapsed-time audit. Not implemented or frozen; it authorizes no run.
- The 2.0.0 and 2.0.1 configs stay unchanged but must not be reused for collection: their absolute band trips on every healthy minute.

## Commands'''
assert t.count('## Commands') == 1
t = t.replace('## Commands', sec)
old_cmd = 'python3 -I verify_run_v2.py runs/pilot-dq-001 --out verify-pilot-dq-001.json\n'
assert t.count(old_cmd) == 1
t = t.replace(old_cmd, old_cmd + 'python3 -I -B timing-diagnostic-001/timing_diagnostic_001.py --root ../.. --out /tmp/td1.json --md /tmp/td1.md   # read-only replay\n')
open(rec_p, 'w', encoding='utf-8').write(t)
print('README files updated')
