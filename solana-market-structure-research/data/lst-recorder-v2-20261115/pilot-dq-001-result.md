# Pilot dq-001: NOT RUN (exact DATA GATE)

## Gate
- **No native host.** Nothing available from this session can keep a process alive for 10 minutes without relying on the linked session.
- **Evidence:** the native-host check in `pilot-dq-001-native-host-check.json`.
  - This session's shell on the Mac is the Claude desktop Linux VM. It runs every command in a fresh one-shot cgroup (`coworkd/oneshot-<uuid>`) and ends all of its processes when the call returns, at most 180 s later.
  - A detached heartbeat process wrote 2 lines and then stopped. Calls made 15 s and longer afterwards found no further lines and no process.
  - A 10-minute file-backed run here would therefore need a chain of linked-session calls, with gaps between them. That is the dependence recorder v2 exists to remove.
- **Reads made:** none (0 of the 60 allowed). Network egress from the VM to the four public hosts was not tested. No account, key, paid API or browser fallback was added.
- **Not done:** the frozen 10-minute design (`pilot-dq-001.frozen`) was not shortened, chained or relaunched.

## What did pass before the gate
- **rec24:** verified stopped. Final state reached; 25/25 segments and 1,974 contiguous records verified on the Mac and acknowledged.
- **Offline guard checks:**
  - 22/22 mocked tests (`test_recorder_v2.py`) under the Mac VM's Python 3.10.12, and under Python 3.10.20, 3.11 and 3.13 in the cloud workspace;
  - the real-clock, real-urllib localhost integration (`integration_localhost_v2.py`): a clean run COMPLETED with a verifier PASS, and a 429 stopped it after exactly 6 requests with no retry.
- **Staging mount:** O_EXCL create and refusal, append + fsync, directory fsync and `flock` mutual exclusion all work (`fs-probe-001/`).

## What this does not show
- No data-quality evidence on real public endpoints. Nothing about any LST hypothesis.

## Route that would remove the gate (not taken; needs Thomas's direction)
- Run the same frozen command as a foreground process on a host that keeps it alive, for example a Terminal window on the Mac itself:
  `cd ~/sol-research-staging-20261115/data/lst-recorder-v2-20261115 && python3 -I -B lst_recorder_v2.py --config pilot-dq-001.config.json --study-dir . --run-id pilot-dq-001`
- Then verify the run with `verify_run_v2.py`. The Mac's own `python3` version is untested here; the recorder needs 3.10 or later.
