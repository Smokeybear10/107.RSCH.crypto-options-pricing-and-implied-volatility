# LST recorder v2: data-quality pilot dq-001 (frozen before any pilot request)

## What this is
- One 10-minute **data-quality** run of the file-backed recorder `lst_recorder_v2.py` (version 2.0.0).
- It is **not** a signal, alpha or 24-hour test. It cannot rescue or replace the failed 005b window, which is closed as STOP-DATA. No LST outcome is computed.
- **Preconditions,** all required before launch:
  - rec24 is verified stopped (final state, every segment exported and verified on the Mac);
  - the offline mocked tests pass under the Mac's Python;
  - ≥ 5 GB is free;
  - the study folder is < 100 MB.

## Why a new recorder
- rec24 kept its data in browser memory and needed a linked Claude session to export it. While the Mac slept, its timers stopped, scheduled samples silently disappeared, and nothing failed closed.
- v2 differs in three ways:
  - **Durable writes:** every receipt is written to disk on the Mac (append-only, fsync, hash chain) as it is collected.
  - **Explicit misses:** it counts expected scheduled samples against observed ones and records every miss explicitly.
  - **Fail closed:** it stops as soon as a stop rule fires or coverage can no longer be met.

## Route and access
- **Process:** a plain Python 3 standard-library process in the Mac's Linux VM, the shell that reaches the connected staging folder. The pilot may also launch detached.
- **Requests:** HTTPS GET/POST only, to the same four public, no-key sources rec24 used:
  - PublicNode Solana RPC;
  - Jupiter lite quote API;
  - the Coinbase SOL-USD ticker;
  - GeckoTerminal pool trades.
- **Not used:** no account, key, paid quota, wallet, signature or order.
- **Native route unavailable.** If this route is not available under the existing no-cost access (for example, the VM's egress proxy refuses a host), the run stops at the first failure with an exact **DATA GATE** reason. Nothing is added: no account or paid API.

## Frozen schedule (relative to process start t0; `pilot-dq-001.config.json`)

| Series | Times | Requests | Deadline |
|---|---|---|---|
| state | t0 + 5 s + 60 s·k, k = 0..9 | `getMultipleAccounts` (9 accounts), then `getEpochInfo` | start within 15 s of due; epoch within 20 s |
| quotes | t0 + 20 s and t0 + 320 s | Coinbase ticker, then 12 Jupiter quotes: 3 LSTs × buy/sell × $1k/$10k | ticker within 30 s; legs within 90 s of the cycle |
| dex | t0 + 60 s | GeckoTerminal trades, 5 pools | within 60 s |
| clock | t0 + 450 s | `getBlockTime` of the last valid state slot | within 60 s |

- **Request count:** 52 planned.
- **Quote sizes** are fixed numbers copied from rec24's configuration record. No price is read or used.

## Bounds and stop rules (enforced in code)
- **Caps:**
  - ≤ 60 requests;
  - ≤ 5,000,000 bytes received (each read is limited so the total cannot exceed it);
  - ≤ 600 s wall time;
  - ≥ 5,000,000,000 bytes free on the volume;
  - study folder ≤ 100,000,000 bytes.
- **Spacing:** ≥ 1,010 ms between any two request starts, so ≤ 1 request/s. Per stream: Jupiter ≥ 3,010 ms, GeckoTerminal ≥ 4,010 ms, RPC and Coinbase ≥ 1,010 ms.
- **Stop at once on:**
  - HTTP 429 or any non-200 status;
  - a fetch, TLS or proxy error;
  - a JSON-RPC error or an unparseable body;
  - any cap;
  - any clock guard: a stall > 5 s; monotonic-versus-wall divergence > 2 s; boot-versus-monotonic divergence > 2 s (suspend); a server Date offset jump > 5 s; a Solana slot rate outside 1.5–4.0 slots/s; any clock going backward;
  - unrecoverable coverage. Required fractions: state 95%, ticker 100%, DEX 100%, clock 100%, $1k and $10k pairs 90%. With these counts any missed or invalid sample is unrecoverable.
- **No retry,** no automatic restart, no backfill. The process exits when it stops. A second start is refused, whether it reuses the run directory or `RUN.lock` (both created exclusively and never removed), runs while another run is unfinished, or runs while another process holds the study advisory lock.

## Outputs
- **Run files,** in `runs/pilot-dq-001/`:
  - `RUN.lock`;
  - `journal-000.ndjson`: every receipt with send/receive wall, monotonic and boot times, lateness, status, headers, size, body sha256, body, slot and validity; plus every miss, guard and checkpoint;
  - `checkpoints.ndjson`;
  - `STOPPED.json`: reason, counts, and the sha256 and size of each file.
- **Verification:** `verify_run_v2.py` checks every line, the chain and the hashes, and recomputes:
  - expected versus observed counts per unit;
  - spacing, caps and guards;
  - server-time offsets and slot rates.

## Labels
- **DATA-QUALITY PASS:** stop reason COMPLETED, every expected sample observed valid, no guard event, caps and spacing held, journal intact.
- **DATA-QUALITY FAIL (reasons):** anything else.
- **DATA GATE (reason):** the native public route is unavailable under existing no-cost access.

A PASS says only that this recorder collected a complete 10-minute schedule durably on this machine. It does not validate any LST hypothesis.
