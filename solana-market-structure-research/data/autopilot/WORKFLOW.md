# Solana research autopilot (Claude scheduled task)

Status: playbook only. Creating the recurring scheduled task from chat was refused by the safety check on 2026-11-21. If Thomas creates the task himself, its runs follow this file.

Owner: Thomas Ou. Project: "Solana market-structure research". It is crypto-only, Solana preferred, and separate from his equities research.

Goal: find a strategy with credible evidence of an edge, or reach a defensible failure. The strategy must suit a US $1k–$10k account and must not depend on a subsecond speed race. Never claim alpha without passing frozen gates. A defensible failure beats a false positive.

## Where things are
- **Data root:** `/Users/thomasou/Local Files/Projects/Research/sol-research-staging-20261115/data` (study folders live here; moved from `/Users/thomasou/sol-research-staging-20261115/` in late 2026-11). Current context for any session: `CLAUDE.md` at the research root.
- **Inventory:** `/Users/thomasou/.codex/context/research-sources.json`, under `research_state.parallel_studies.*`. The 008 study is `sol_treasury_raise_flow`, including its key `protocol_008M`; later studies have their own keys.
- **Current study (2026-12-02):** `sol-jitosol-dex-gap-20261201/` (011; Queue item 4). The 008 layout below is kept as history: `sol-treasury-raise-flow-20261115/`.
  - `protocol-008*` is the original 008, frozen and never run on real data.
  - `protocol-008M/` is v1.0, frozen and verified.
  - `protocol-008M-v1.1/` and `protocol-008M-v1.1-capture/` are frozen and kept. The independent review found REPAIR REQUIRED (narrow), so they are superseded for execution.
  - `protocol-008M-v1.2/` and `protocol-008O/` (008-O v1.0) are frozen and kept. Their independent review found REPAIR REQUIRED (minor), so they are superseded for execution.
  - `protocol-008M-v1.3/` and `protocol-008O-v1.1/` are frozen and kept. Their review passed with notes (`autopilot/reviews/review-008M-v1.3-008O-v1.1-2026-11-21.md`), and v1.4 / v1.2 answer those notes, so they are superseded for execution.
  - `protocol-008M-v1.4/` is the current metadata stage. It is frozen and verified, and includes its capture tool and runner.
  - `protocol-008O-v1.2/` is the current pre-registered outcome stage. It is frozen and verified. Its review with 008-M v1.4 passed with notes (`autopilot/reviews/review-008M-v1.4-008O-v1.2-2026-11-22.md`).
  - `prepull-rules-008M-v1.4-001/` holds the binding rules R1–R8 for the pull and the 008-O run, written before any SEC request, with the co-filing check `check_cofiled_008m.py` (R2).
  - Handoff checks (VM replays, real-input dry runs): `handoff-*/`.
  - Root reviews: `root-*.json`. Independent reviews: `autopilot/reviews/`.
- **Run log:** `autopilot/runs.ndjson` (append-only, one JSON line per run).
- **Lock:** `autopilot/LOCK` (files cannot be deleted: write `held <UTC>` / `released <UTC>`).

## Each run: ONE bounded step, about 45 minutes at most, then stop
1. Check the lock. If `LOCK` says `held` and the time is under 3 hours old, append a `skip` line and exit. Otherwise write `held <UTC>`.
2. Read the last 5 run lines, the queue below, and the inventory entries for `sol_treasury_raise_flow`.
3. SEC check (offline only).
   - Scheduled or unattended runs never send any request to SEC/EDGAR and never declare Thomas's name or email anywhere.
   - They may run the TLS-only preflight (`preflight()` in `protocol-008M-v1.4/capture_008m.py`, which sends no HTTP request) for `efts.sec.gov` and `data.sec.gov`. If both are reachable, record that and say so in the summary.
   - The pull itself (`protocol-008M-v1.4/run_008m_v14.py`) runs only in a session Thomas is attending, with his approval in that session. The User-Agent goes in the `SEC_UA` environment variable as one line (a name and one bare e-mail address) and is never written to a file.
   - The runner prints `capture_record_sha256` at the end. Record it in `runs.ndjson` at once; it is the pin outside the operator's folder.
4. Otherwise, do the first open item in the Queue.
5. Record the run.
   - Append `{"utc","did","result","files","next"}` to `runs.ndjson`, and tick or edit the Queue.
   - Change the inventory only with a narrow new or versioned key, and keep it round-trip exact:
     - serialize with `json.dumps(d, indent=2, ensure_ascii=True) + "\n"`;
     - check the sha256 before writing;
     - confirm afterwards that nothing else changed.
6. Write `released <UTC>` to `LOCK`.
7. End with 2–4 short lines. Send a push-worthy message only for a real result, a new blocker, or a decision Thomas must make.

## Hard rules
- No orders, trades, signatures or transfers, and no money movement of any kind.
- No account, login, agreement, permission, billing or settings changes.
- No paid or keyed APIs.
- No messages, emails or posts to anyone.
- No git commits or pushes. No deletions.
- Never edit earlier frozen artifacts. New versioned files only. Keep all work inside `/Users/thomasou/sol-research-staging-20261115`.
- No background or forward collectors.
- Any new network data pull needs a frozen request manifest:
  - at most 20 GETs, 5 MB and 120 s;
  - at least 1.1 s between request starts;
  - no retries and no redirects;
  - log its receipts.
- Never compute real outcomes, returns or PnL for a hypothesis until three things are done:
  - its protocol, code and inputs are frozen with sha256;
  - synthetic fixtures pass;
  - an independent reviewer has checked it. The reviewer is a fresh agent that did not write it and writes its review to `autopilot/reviews/`.
- No retuning after seeing outcomes. No sign flips, threshold or horizon sweeps of failed studies.
- SOL and BTC prices already on disk have been inspected, so any positive result is provisional.
- Keep these old results as they are: 007a's NOT SUPPORTED, rec24's terminal data gate, and the earlier Hylo, Orca and Jito failures. Do not relabel them.

## Known blockers
- **SEC hosts.** `efts.sec.gov` and `data.sec.gov` are refused by both the cloud proxy and the Mac Linux-VM proxy: "host not allowlisted" (rechecked 2026-11-22 02:36 UTC with the TLS-only preflight). Only Thomas can unblock this: Settings → Capabilities → turn on Allow network egress and add `efts.sec.gov` and `data.sec.gov` under Additional allowed domains (on an organization plan, an admin does this in Organization settings → Capabilities). Alternatively he or Codex can run the one command natively on the Mac. See `research-sources.json` `protocol_008M.capture.next`. Update 2026-11-26 UTC: the egress setting is not visible on Thomas's plan, so the route is the native run on the Mac. Step 1, the frozen fixtures under the Mac's own CPython 3.13.5, passed (82/82 and 38/38; `sol-treasury-raise-flow-20261115/handoff-008M-v1.4-native-001/`). Step 2, `run_008m_v14.py` in his Terminal with the User-Agent read by `read -r SEC_UA` (R4), is pending. Done for 008 on 2026-11-26 UTC: the operator ran step 2 natively (see Done).

## Queue (top = next)
1. [DONE 2026-11-27] Protocol 009 v1.6, SOL staked carry -> **NOT SUPPORTED** (`sol-staked-carry-20261126/outcome-009-v1.6-001/REPORT-009-v1.6-001.md`). C1-C5 and C7 false, C6 true, C8/C9 unresolved (US instrument list HTTP 401). Final: no v1.7 after data; nothing in 009 is retuned.
2. [DONE 2026-11-27: `NO-EDGE-SUMMARY-2026-11-27.md`; Thomas asked for the research on GitHub (107 repo, subfolder)] 009 failed: write the honest "no edge found" summary of all screened mechanisms (Thomas's stated preference over a false claim) and ask Thomas before starting anything new.

3. [DATA GATE 2026-12-01: CDE funding history needs auth (HTTP 401); no keyless US history] US-venue SOL carry (chosen by Thomas 2026-11-29): feasibility probe `data/sol-us-carry-feasibility-20261129/probe-010-P1/` (status and schema only); if a keyless US perp funding history exists, pre-register protocol 010 as a new frozen study; else record the data gate.
4. [DONE 2026-12-14] JitoSOL DEX gap (011) -> **NOT SUPPORTED, both legs** (`sol-jitosol-dex-gap-20261201/outcome-011-001/REPORT-011-v1.2-001.md`). v1.2 (list `8ecb350b…`) captured once 2026-12-14, pin `74f44764…`; 0 trades at θ = 25 bp; the DEX price stayed within about 13 bp of fair value. Final: never retune or re-capture. History of v1.0/v1.1/P4 in runs.ndjson. Next: operator decision; nothing new starts without it.
## Done
- 2026-12-14: Protocol 011 v1.2 captured once (pin `74f44764…`, 25/25 HTTP 200, pre-check PASSED) and analyzed twice (digest `2f3a2364…`) -> D and P NOT SUPPORTED: 0 trades; price / fair − 1 within −12.8..+0.4 bp in 98% of hours. Report in `outcome-011-001/`.
- 2026-12-14: Fresh-agent review of protocol 011 v1.2 -> PASS WITH NOTES. F1 (Low-Medium): Kobe errors of 5-9 bp favouring P pass the gates; reporting rule fixed before the capture (P SUPPORTED with mean_g_stress < 7 bp is called fragile). F2 (Low, fails closed). No data captured.
- 2026-12-14: Protocol 011 v1.2 frozen, list `8ecb350b…`: window start 2026-07-01 (inside the free history), deadline 2026-12-17T23:00Z, v1.1 review F1 and N3 repaired, dry run built in as the capture's pre-check. 1443 checks, one digest on four interpreters, 168/168 mutants. No data captured.
- 2026-12-02: Fresh-agent review of protocol 011 v1.1 -> PASS WITH NOTES (F1 Low, fails closed). Dry run 011-P4 written and tested offline (84 checks on CPython 3.13, 3.11, 3.10). Not run.
- 2026-12-02: Protocol 011 v1.1 frozen, list `7ba38b4f…`: chain read of the stake pool and rise limits on Kobe (F1), two pools per priced hour (F2), enforced deadline (F3), retry of cut bodies and RPC errors (F4). 1322 checks, one digest on four interpreters, 151/151 mutants. No data captured.
- 2026-12-02: Protocol 011 v1.0 frozen, list `cdb98d78…` (1009 checks, one digest on four interpreters, 103/103 mutants). Fresh-agent review -> REPAIR REQUIRED: F1 fair-value level unchecked, F2 a lone pool sets the price, F3 deadline not enforced, F4 truncated body not retried. F1 and F2 reproduced separately. No data captured.
- 2026-12-02: Probe 011-P3 run once, attended -> SELECTED. Record `57bb9bd1…`. Orca `Hp53XEtt…`, Meteora DAMM v1 `ERgpKaq5…`, Raydium `2uoKbPEi…`, fee 0.01% each, read from the chain. 8 reads, all HTTP 200; no price byte requested.
- 2026-12-02: Probe 011-P3 written (fees of the 3 candidate pools from the chain by byte range, no price bytes). Offline test passes on CPython 3.13, 3.12, 3.11, 3.10 and 3.9. Not run.
- 2026-12-02: Probe 011-P2 run once, attended. Record `cfd6f2ac…`. 1 pool qualifies (raydium-clmm 0.01%), at least 2 needed; an Orca and a Meteora pool fail only because their names carry no fee tier. No window candle requested or returned; no price kept.
- 2026-11-27: 009 on real data -> NOT SUPPORTED. Capture pin `6ddfeee0…` (Phase 1 complete, US instruments HTTP 401, no Phase 2). Two byte-identical native runs (`a95c8540…`). S1 -0.56%/yr excess over T-bills (CI includes 0), S3 -3.20%/yr, 4 liquidations, drawdown -8.58%; gross carry +25.6% of capital over 47 months, costs and liquidations -10.7%, T-bills +20.0%. Report `REPORT-009-v1.6-001.md` (sha256 `0cf20d92…`). No edge is claimed.
- 2026-11-26: Protocol 009 v1.5 and v1.6 frozen (lists `58051185…`, `93dda52b…`). v1.5 review: REPAIR REQUIRED (one fail-closed rule, kept and disclosed in v1.6). v1.6 review: PASS WITH NOTES (no fail-open gate, custody hole or decision-rule mismatch). v1.6: 1102 fixture checks identical on three interpreters, 186/186 mutants. Pre-capture rules written. No outcome data read.
- 2026-11-26: Protocol 009 review cycle: v1.0-v1.4 each REPAIR REQUIRED by a fresh-agent review; v1.1-v1.4 frozen as repairs (lists `f953967c…`, `1e504514…`, `82fc9ce4…`, `aeed76d4…`) and copied here with sha256 read-back. v1.4: 825 fixture checks identical on three interpreters, 165/165 mutants caught; its review found no fail-open gate or custody hole, only fail-closed rules (F1-F3). No outcome data read.
- 2026-11-26: Protocol 009 (SOL staked carry) pre-registered and frozen, list `599b47ae…`. Fixtures 149 checks (cases digest `b4f1fed94a937b7f`, identical on container 3.13/3.12/3.11 and Mac-VM 3.10, `handoff-009-001/`); mutants 43/43 caught. No outcome data read; every data host is refused by both sandbox proxies, so the capture is a native operator run.
- 2026-11-26: 008 on real data (pre-pull rules R8 steps 1-6) -> INCOMPLETE (minimum event count not met). Report: `sol-treasury-raise-flow-20261115/outcome-008O-v1.2-001/REPORT-008O-v1.2-001.md` (sha256 `850aa2b5f6ac9298`).
  - Pull: the operator ran the frozen `run_008m_v14.py` natively on the Mac. Phase 1 2 reads, Phase 2 7 reads, no retry; `METADATA_ACCEPTED_ASSUMED_LAG_SCREEN_ONLY`. Capture record `445891880989ab1c` pinned in the chat and `runs.ndjson` (R6). R2 `N1_NOT_APPLICABLE`; R4 scan 0 hits in 19 files.
  - 008-O v1.2, two byte-identical runs (results `1c32f98b5a5004a8`): 8 resolved primary days, 5 scheduled trades (C1 needs 15), 5 companies, 4 entry months (C1 needs 6). Mean 14-day excess over the momentum forecast +7.60% (month-bootstrap 95% CI -6.18% to +27.44%); -3.75% without the top 3 trades. C2, C3, C5, C6, C8 and C9 false; C4 and C7 true. No edge is claimed, and nothing in 008 may be retuned.
- 2026-11-22: Independent review of 008-M v1.4 + 008-O v1.2 → PASS WITH NOTES (`autopilot/reviews/review-008M-v1.4-008O-v1.2-2026-11-22.md`). Every frozen result reproduced on three interpreters; F2–F4, F7 and F8 fixed, F5 and F6 except after Ctrl-C.
  - N1: the fail-closed guarantee, and 008-O's `QUALIFICATION`, are false when an accession carries two or more fetched CIKs (co-filed primary issuers). N2–N8 are smaller (an untested gate detail, encoded User-Agent echoes, Ctrl-C, a coverage edge case, shell history, test gaps, wording).
  - Answered without changing any frozen file by the binding pre-pull rules `prepull-rules-008M-v1.4-001/` (R1–R8). Its co-filing check `check_cofiled_008m.py` passes 8 synthetic worlds and catches 5 mutants, identically on container 3.13, 3.12 and 3.11 and on Mac-VM 3.10.
- 2026-11-22: 008-M v1.4 and 008-O v1.2 built and frozen. These are repairs only, answering the v1.3 review (F1–F8).
  - 008-M v1.4: stage-wide body-agreement gate and §3a condition 4 (F1); a bare-address User-Agent, case-insensitive needles in headers, body and error text, and no failed body saved (F2); never-known fixtures (F3); runner checks the frozen list, records the tool hashes and writes the capture record on every exit after Phase 1, and Phase 1 preflights both hosts (F5, F6); clock-checked send and crash-free failures (F7). Fixtures: 82 checks / 100 cases, identical on container 3.13, 3.12 and 3.11 and on Mac-VM 3.10; capture and runner tests 38/38; 28/28 validator mutants and 33/33 capture-tool and runner mutants caught. The real-input dry run stops at `DATA_GATE_PHASE1_NOT_RETRIEVED`.
  - 008-O v1.2: the record must name the pinned list and the frozen tools and have stopped at the metadata step (F6); `QUALIFICATION` states condition 4 (F1); exact replay of the schedule and the forecast, all exclusion maps, a co-filed comparator case (F4). Fixtures: 42 checks (41 without NumPy), identical on four runtimes; the 33 v1.1 cases unchanged; replay 70,518 values, 0 mismatches; 32/32 mutants caught. The real-input dry run gives DATA GATE (A2).
- 2026-11-21: Independent review of 008-M v1.3 + 008-O v1.1 → PASS WITH NOTES. Every frozen result reproduced on three interpreters and the VM, and R1–R8 are fixed (Note C partly).
  - Residual risks: F1, a rare fail-open when a primary drops out of its own recent response and co-registrant bodies conflict; F2, gaps in the privacy stop; F5, no capture record after a Phase-2 refusal.
  - Test gaps: F3 and F4.
- 2026-11-21: 008-M v1.3 and 008-O v1.1 built and frozen. These are repairs only, answering the v1.2 review (R1–R8, Notes A–E).
  - 008-M v1.3: known-date ordering (R1), ASCII item tokens (R4), privacy stop (R5), watchdog with no late send (R6), bounded acceptance years (R8), capture record (Note C). Fixtures: 76 checks, identical on container 3.13, 3.12 and 3.11 and on Mac-VM 3.10; capture tests 19/19; 24/24 mutants caught. The real-input dry run stops at `DATA_GATE_PHASE1_NOT_RETRIEVED`.
  - 008-O v1.1: denominators from the re-run plus a self-digest (R2); independent replay, issuer-concentrated and few-comparator cases (R3); CIK-component issuers (R7); the capture record required and checked (Note C). Fixtures: 36 checks (35 without NumPy); the 24 v1.0 world cases are unchanged; 22/22 mutants caught. The real-input dry run gives DATA GATE.
- 2026-11-21: Independent review of 008-M v1.2 + 008-O → REPAIR REQUIRED (minor). Every frozen result reproduced; the main finding was R1, a filing-date-ordered watch list.
- 2026-11-21: Independent review of 008-M v1.1 → REPAIR REQUIRED (narrow), in `autopilot/reviews/review-008M-v1.1-2026-11-21.md`. The major finding was F1, a look-ahead through the whole-window fetch set.
- 2026-11-21: 008-M v1.2 built and frozen.
  - It answers F1–F6, N2, N3 and N5.
  - Fixtures: 67 checks, identical on container 3.13, 3.12 and 3.11 and on Mac-VM 3.10.
  - 21/21 mutants caught.
  - The real-input dry run stops at `DATA_GATE_PHASE1_NOT_RETRIEVED`.
- 2026-11-21: 008-O pre-registered and frozen.
  - Fixtures: 28 checks, identical on the same four runtimes.
  - 12/12 mutants caught.
  - The real-input dry run gives DATA GATE because the metadata outputs are absent.
