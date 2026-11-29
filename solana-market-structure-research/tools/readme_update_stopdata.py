import sys
# Narrow README edit for the 005b STOP-DATA closure, recorder v2 and Midnight 002 addendum A (refuses to run twice).
# usage: python3 -I readme_update_stopdata.py <README.md>
p = sys.argv[1]
s = open(p, encoding='utf-8').read()
assert 'stop-data-report-005b.md' not in s, 'already updated'
lines = s.split('\n')
i = next(k for k, l in enumerate(lines) if l.startswith('- `data/sol-lst-discount-state-20261115/`'))
lines.insert(i + 1, '- Same folder — `stop-data-report-005b.md`: rec24 was **closed STOP-DATA** at 2026-11-15T18:01:03Z (reason DATA_GATE_IRRECOVERABLE_005B_COVERAGE). '
                    'The Mac slept from 09:33Z to about 16:10Z, and the frozen 005b data gate became irrecoverable. A metadata-only audit '
                    '(`stop_data_audit_005b.py`, no bodies or prices) gives a best possible 216/284 quote pairs against 256 needed, 1,051/1,420 state samples against 1,349, '
                    'and a 35-minute quote gap. All 25 segments (1,974 contiguous records) were flushed, exported and verified on the Mac. No outcome was computed, '
                    'and the LST mechanism remains untested. Later checkpoints only re-verify this; never run original 005 or any 005b/005c analysis for decisions.')
j = next(k for k, l in enumerate(lines) if l.startswith('- `data/morpho-midnight-maturity-liquidation-20261115/`'))
k2 = j + 1
while k2 < len(lines) and lines[k2].startswith('- Same folder — Midnight'): k2 += 1
lines.insert(k2, '- Same folder — `probe-002-addendum-a.md`: scope qualifications for probe 002. The two Nov 27 borrowers are not liquidatable now and may repay. The ≈ $0.003 is a '
                 'third-party L2 + L1 cost that holds only if no operator fee applied, and it is not our cost. Take/netting needs whole-block, transaction-order reconciliation. '
                 'No maturity schedule or larger census was started.')
k3 = next(k for k, l in enumerate(lines) if l.startswith('- `data/shared-coinbase-SOL-USD-1h/`'))
lines.insert(k3, '- `data/lst-recorder-v2-20261115/`: **file-backed recorder v2**. It writes a durable append-only, hash-chained journal; counts expected against observed samples '
                 'with explicit misses; and has clock, suspend and slot guards, request spacing, caps and fail-closed stops. Its offline checks pass (22/22 mocked tests under the Mac VM '
                 'Python 3.10.12, plus a localhost real-clock integration). Pilot dq-001 was **NOT RUN, exact DATA GATE**: this session has no native host that keeps a process '
                 'alive for 10 minutes, because the desktop VM ends every process when its command call ends. 0 public reads were made.')
m = next(k for k, l in enumerate(lines) if l.startswith('# after 2026-11-16T05:18:29Z:'))
lines.insert(m, '# rec24 is closed STOP-DATA (2026-11-15T18:01:03Z): the two final 005b lines below are NOT to be run for decisions.')
n = next(k for k, l in enumerate(lines) if l.startswith('python3 -I data/morpho-midnight-maturity-liquidation-20261115/decode_probe_002.py'))
lines.insert(n + 1, 'python3 -I data/sol-lst-discount-state-20261115/stop_data_audit_005b.py data/sol-lst-discount-state-20261115 rec24-20261115T0518Z --now-ms 1794765663153 --terminal   # metadata-only STOP-DATA audit')
lines.insert(n + 2, 'python3 -I -B data/lst-recorder-v2-20261115/test_recorder_v2.py /tmp/v2test   # offline mocked recorder v2 tests (scratch outside this folder)')
open(p, 'w', encoding='utf-8').write('\n'.join(lines))
print('README updated', len(lines), 'lines')
