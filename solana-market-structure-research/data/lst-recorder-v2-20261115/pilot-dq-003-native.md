# Native dq003: one frozen data-quality attempt

Approved by root after independent code review and native CPython 3.10.21 mock checks (64/64; 76 runs; no skips). This is transport/timing/receipt data quality only. No alpha, income or executable-fill inference is permitted.

Use recorder 2.1.1 with pilot-dq-003-native.config.json and run ID pilot-dq-003-native. The exact rule v2, addendum A and proposed-r2 schedule are retained. Only the config status changes. All old versions/proposals and failures remain unchanged.

Limits: at most 8 preflight and 52 scheduled reads, 60 total; preflight <=120s, collection600s, total<=720s; 5MB total response bytes,100kB preflight; minimum5GB free, maximum100MB study. Four anonymous public HTTPS origins only, read-only methods. One bounded alternate historical point per unavailable getBlockTime point as defined in rule v2. No retry/resume/backfill/replacement after termination.

Execution: root managed foreground process on the existing native Mac route. A parent subprocess timeout of720s from child creation kills only its own child if necessary; preserve incomplete journal/markers and classify timeout as DATA-QUALITY FAIL. Do not close-crashed or repair raw evidence automatically. No detach, caffeinate, power/security/account/access changes, paid/keyed APIs or financial actions. A supervisor cannot guarantee immediate termination of uninterruptible kernel I/O; report any overrun rather than declare a pass.

Acceptance requires the full proposed-r2 criteria AND verify_native_pilot_v1.py accepted=true. The standalone 2.1.1 verifier has a known stream-dispatch interpretation gap; root's auditor derives stream from the scheduled label, requires equality to the recorded stream, and checks hosts/read methods, HTTP statuses, headers and spacing before relying on the pinned verifier's body-shape checks. Mock normal fixture passes the combined audit; a rechained wrong-stream fixture which fools the standalone verifier fails it. Do not claim the standalone verifier is exhaustive.

The inherited window-end rule is max(wall elapsed,monotonic elapsed)>=600s with the frozen clock-divergence guards. Calibration tolerances are design fit on exposed rec24 data, not holdout validation. Native suspend detection remains unobserved. Total budget also applies to STOPPED finalization; any incomplete run, nonzero overrun, failed check, problem, guard or missing sample fails.

Official target re-read on freeze day: https://solana.com/upgrades/reduced-slot-times still states200ms, final step epoch1053 on2026-10-09; nominal target is an operating assumption, not a proven physical limit. No constants retuned. No README or living inventory file is pinned.
