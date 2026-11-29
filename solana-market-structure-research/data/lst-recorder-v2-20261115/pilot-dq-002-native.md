# Pilot dq-002-native: prospective recording-quality test

This is the one authorized live recording-quality attempt. Pilot dq-001 made no public requests and remains NOT RUN under its original host gate. The failed rec24 window remains STOP-DATA. No LST signal, return, discount target or trading profit is tested here.

## Preconditions and route

The old rec24 instance is terminal, stopped at 2026-11-15T18:01:03Z. Its 25 compressed/raw segment hashes and 1,974 contiguous records were independently verified. No other v2 run may be unfinished.

Use the existing native Darwin 25.6.0 arm64 runner and CPython3.10.21 at `/Users/thomasou/.local/share/uv/python/cpython-3.10.21-macos-aarch64-none/bin/python3.10`. The root execution tool supports a managed foreground session, unlike Claude's separate 180-second one-shot bridge. A network-free process-lifetime preflight must demonstrate survival beyond180seconds before launch. No detach/nohup, power changes, caffeinate, new account, API key, permission or package installation.

Version2.0.1 is saved under new filenames. Original001 code, tests, protocol, config and freeze remain unchanged. Before any live request, freeze the new code/config/protocol/tests and unchanged verifier by full SHA256. The changes address stale scheduling after checkpoint/fsync work, a final pre-send deadline/wall check, hidden automatic HTTP redirects, and holding the guarded process through the full600second schedule. Offline regression checks must pass before launch.

## Frozen schedule and limits

The source endpoints, universe, fixed request sizes,52planned requests, offsets, deadlines, required sample fractions, spacing and all caps are copied unchanged from pilot-dq-001.config.json. Only version, run label and purpose change. The new config is pilot-dq-002-native.config.json; run ID is pilot-dq-002-native.

- One600second process window; no extra requests after scheduled tasks complete.
- At most60public reads and5,000,000received bytes; study at most100,000,000bytes; at least5,000,000,000bytes free.
- Global start spacing at least1010ms; Jupiter at least3010ms; GeckoTerminal at least4010ms.
- HTTP redirects are not followed. Any redirect, non200, fetch/TLS/proxy/RPC error, invalid required sample, timing guard or cap stops the run. No retry, resume, split run or automatic replacement.
- Same four anonymous public sources only: PublicNode Solana RPC, Jupiter lite quotes, Coinbase SOL-USD ticker and GeckoTerminal pool trades. Only the frozen read-only RPC methods are allowed. No credentials or.env.

## Evidence and acceptance

The recorder journals and fsyncs locally during collection; browser memory or a linked Claude session is unnecessary. Keep every raw receipt, miss, guard, checkpoint, sequence/hash-chain entry and STOPPED.json. Do not repair a failed journal or run.

DATA-QUALITY PASS requires all of the following:

1. STOPPED.json reason COMPLETED; full600seconds observed; every expected scheduled sample is valid, no guard or miss.
2. The unchanged verify_run_v2.py validates hashes, sequence, units, caps, spacing and final metrics. Exit0alone is insufficient.
3. An independent receipt audit recomputes each task deadline from offset, occurrence, period and first-leg tolerance/later-leg deadline. Every send must be on time, and no send may occur at or after600seconds.
4. Every intended host/method matches the frozen public read allowlist, with no redirects or uncounted hops.
5. All raw artifacts and acceptance reports are retained with full hashes.

A stopped, crashed, incomplete or unavailable route is DATA-QUALITY FAIL/DATA GATE with its exact reason. Do not relax a rule after observing it. Actual elapsed time and byte/request counts are reported.

A PASS certifies only this short run's transport, presence/shape checks, timing and durability on this route. It does not establish full semantic feed coverage, protocol/deployment equivalence, executable fills, source licensing rights, any LST mechanism, alpha or income. Another signal test needs its own prospective hypothesis, power and execution/capital plan.
