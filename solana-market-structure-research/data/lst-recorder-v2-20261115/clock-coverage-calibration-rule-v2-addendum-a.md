# Rule v2, addendum A: implementation corrections and source provenance (recorder and verifier 2.1.1)

## Status
- **Scope.** This addendum records implementation corrections and source verification only. It does not change any constant, budget, source, universe or schedule.
- **Preserved unchanged:** `clock-coverage-calibration-rule-v2.md` and `.json`, rule v1, recorder, verifier and tests 2.1.0, the dq-001 and dq-002 files, and the first dq-003 proposal.
- **Not yet reviewed.** 2.1.1 is offline-tested only. It is not frozen and no run is authorized. Root reviews it before any separately frozen pilot.

## Source verification (by root, reported 2026-11-15; not re-fetched by Claude in this offline job)
| Item | Primary source | Verified content |
|---|---|---|
| `getBlockTime` null | https://solana.com/docs/rpc/http/getblocktime ; https://github.com/anza-xyz/agave/blob/v3.1.8/rpc/src/rpc.rs#L1481-L1512 | `Result<Option<UnixTimestamp>>`: null means no timestamp, not zero |
| −32004 | https://github.com/anza-xyz/agave/blob/v3.1.8/rpc-client-api/src/custom_error.rs | `BlockNotAvailable` |
| −32007 | same file | slot skipped, or missing after a ledger or snapshot jump |
| −32009 | same file | slot skipped, or missing from long-term storage |
| cf-cache-status | https://developers.cloudflare.com/cache/concepts/cache-responses/ | HIT: served from cache. STALE: expired copy served because the origin was unavailable. UPDATING: expired copy served while it updates in the background. REVALIDATED: cached copy served after the origin synchronously confirmed it unchanged. |

**Consequences:**
- **Scope of the code sources.** The Agave sources do not attest PublicNode's deployed version, and they do not guarantee that an alternative point recovers.
- **The bounded alternative rule stays as frozen in v2.**
  - The original null or error receipt and the resolved alternative point are both kept.
  - At most one alternative per point, and only for `getBlockTime` with a null result or −32004, −32007 or −32009.
  - No exception for any other method or error.
- **Cache wording is corrected.** All four statuses are excluded as RPC Date clock evidence, and an RPC reply so marked stops the run.
  - They are "cached" or "served from cache", **not all "stale"**.
  - REVALIDATED may arrive without an `Age` header.
  - An absent `Age` or status does not prove freshness or state recency.
  - State recency rests on the slot checks: stale-slot ordering, the two-base interval guard and chain lag.

## Implementation corrections in 2.1.1 (root review findings on 2.1.0)
1. **A missing clock source no longer passes.**
   - In verifier 2.1.0, the problem "clock read without its state source" was recorded but did not gate PASS.
   - In 2.1.1, every semantic problem gates both PASS and DATA GATE verdicts.
   - The verifier derives the expected units, task count and schedule from the frozen config (`--config`). It requires the journal config, `RUN.lock` and `STOPPED.json` to match that config's canonical hash, and every scheduled task to have exactly one outcome.
   - It recomputes these facts from raw bodies: body bytes and sha256; each request's method, URL and body; each reply's validity, reason and slot (including stale-slot ordering); header classification; and the clock read's state source, requested slot and chain lag.
   - The recorder also refuses to send the clock read unless its source is the latest valid state receipt: `INTERNAL_CLOCK_SOURCE_MISMATCH`.
2. **A slow durable calibration no longer starts a late window.**
   - The window fit is checked again immediately after the calibration record is durable and before t0: preflight ≤ 120 s and preflight + 600 s ≤ 720 s, on both the monotonic and the wall clock. Failing it gives a DATA GATE with `when: after durable calibration`.
   - Preflight time checks use the larger of the two clocks.
   - The completed-task idle tail stops at the total cap (720 s) as well as at the window end. A sub-microsecond remainder counts as reached, so the fake clock cannot spin.
   - If the total cap has already passed when the tail is checked, for example after a slow tail checkpoint write, the run stops with `TOTAL_TIME_CAP` instead of `COMPLETED`, even when the window end has also passed.
   - `STOPPED.json` records `total_over_budget_s`.
   - The verifier also holds `STOPPED.json`, which is written after the final journal and checkpoint I/O, to the total cap. Under the 2.1.0 verifier, a mocked 150-s final checkpoint write ending at 753.18 s total still passed.

## Blocking-I/O limitation (no hard-kill guarantee)
- **Where budgets are enforced:** before each send, between phases, on every idle tick and at every checkpoint.
- **What can overrun them.** A single blocking call can overrun a budget by its own duration, and Python cannot interrupt it:
  - `fsync`, `write`, `statvfs` or the study-size walk;
  - DNS resolution or TLS setup;
  - a slowly trickled HTTP body. urllib's timeout bounds each socket operation, not the whole reply.
- **What happens then.** The overrun is detected when the call returns. The run stops at the next decision point or fails closed through deadlines and coverage. `total_over_budget_s` records it, and the verifier fails the run.
- **No hard kill.** A hard wall-clock limit needs an external supervisor, and even that cannot instantly end an uninterruptible kernel I/O wait.

## Constants
- **Unchanged.** The design-fit constants (2% agreement, −2 to +4 s lag, 25 slots or 5% allowance) were not retuned from the review fixtures, and keep their v2 origin labels.
- **Budgets unchanged:**
  - 8 preflight + 52 scheduled = 60 reads;
  - 120 + 600 ≤ 720 s;
  - 5 MB in total, of which preflight at most 100 kB;
  - at least 5 GB free; study at most 100 MB.
