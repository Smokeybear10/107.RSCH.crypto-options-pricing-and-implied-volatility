**REPAIR REQUIRED**

# Independent review of Protocol 009 v1.2 ("SOL staked carry")

Reviewer: a fresh agent doing an adversarial review before any real outcome is computed. I did not write the protocol. I read the frozen folder `/home/claude/work/p009v12_final` (through a byte-identical copy), the v1.1 review and its demonstration scripts, and the v1.0 review. I read nothing else of the author's. All copies, scripts and outputs are in `/home/claude/work/review009v12`. I sent no request to any data host and read no real data. For public formats I read three documentation pages: Coinbase's Derivatives API reference (instruments, funding rate) and Jito's stake-pool API page. I also ran two web searches: the nano SOL launch (5 SOL, first session 2025-08-18) and the JitoSOL launch (2022-10-31).

Every demonstration runs synthetic worlds from the frozen generator (`test_p009.py`) through the real `capture_009.py` (on the frozen fake network and clock) and the real `p009.py analyze`, or calls the frozen pure functions directly. Synthetic numbers show how the rules behave. They say nothing about real SOL carry.

The review prompt's step 2 names `protocol-009-v1.1.md`. That file is not in the frozen folder, so I read `protocol-009-v1.2.md` against `p009.py`.

**Why REPAIR REQUIRED.** Two new defects can change the decision, and each is shown end to end:
- **F1 (custody hole, fail-open gate A).** `analyze` never checks that the `--inputs` manifest is the frozen one. A second manifest next to the frozen one can re-pin the on-disk SOL candles or Binance funding to edited files. Gate A still passes with the true record pin and list pin. The frozen `liquidation` world goes from **NOT SUPPORTED** to **PROVISIONALLY SUPPORTED**.
- **F2 (fail-open under correlated loss).** Missing US hours are paid zero funding. v1.2 bounds how many hours may be missing, but not what they would have paid. Phase 2 can complete with 38 of 441 session dates answering HTTP 500 (8.7% of hours; capture exit 3). If those are the negative-funding days, a world that is **NOT SUPPORTED** with complete data becomes **PROVISIONALLY SUPPORTED**.

Every v1.1 finding F1–F8 is repaired, apart from F7, which is partial (F3 below), and the v1.1 demonstrations now behave correctly (§2). The F2 repair, the new sign/unit check, holds on the venue's published formula: across 22 cases, 8×, 12×, 24×, 100× and sign-flipped series never pass, and the correct unit passes in 19. The other three fail closed (N4; `premium_venue_v12.py`). The F5 repair, signal blocking, held in 70 + 54 real double-signal trials. The remaining items are lower severity (F3 and the notes).

## 1. Reproduction

| Item | Result |
|---|---|
| `sha256sum -c protocol-009-v1.2.sha256` (copy of the frozen folder) | all 10 files OK |
| sha256 of the list file | `1e504514e32a523241b938317c46dce30b8ff72082b9b4a0055ded4cab9297a3`, as expected |
| Consistency of §13, `frozen.json` `files_sha256`, `CAPTURE_SHA256` in `p009.py` and `plan_sha256` in the inputs | consistent: `p009.py` 7cee730c…, `capture_009.py` 4120d8cc…, plan ba1c62aa…, inputs 68bd53ec… |
| End of the review | frozen folder unchanged; list re-checked OK |
| CPython 3.13.18: `python3.13 -B -I test_p009.py --protocol-dir <copy> --work <new> --out <json>` | 580/580 pass, 126 s, cases digest `cd2938facf41789f329f7cc56d630ec125f945ef0bd4a22389a02bab11885eaf` |
| CPython 3.12.3 | 580/580 pass, 150 s, same digest |
| CPython 3.11.18 | 580/580 pass, 133 s, same digest |
| Frozen record (`synthetic-tests-009-v1.2-001.json`, `frozen.json` `fixtures`) | same digest; 580 checks; 73 worlds; same `p009`/`capture` sha256 |

Outputs are in `fx/` (`fx_3.13.json`, `fx_3.12.json`, `fx_3.11.json`, each with a `.log`).

One operational slip: my first 3.11 launch went to a background subshell started in the wrong working directory. Its output redirect pointed at a relative folder that did not exist there, so it failed before running and wrote nothing. I re-ran it with absolute paths.

I did not run `mutate_p009.py` in full. I scored 7 mutants of my own with its `score()` function (§6).

**Demonstration scripts** (all in `/home/claude/work/review009v12/demos/`; each writes the JSON named next to it):

| Script | What it shows | Output |
|---|---|---|
| `harness.py` | shared helpers: the frozen generator, fake network and analysis from the copy | – |
| `inputs_swap.py` | new F1: a second inputs manifest passes gate A and flips the decision | `inputs_swap.json` |
| `missing_days_bias.py` | new F2: failed session dates are paid zero and flip C8/C9 | `missing_days_bias.json` |
| `premium_venue_v12.py` | v1.1 F2 repair: the v1.2 sign/unit check on the venue formula, with tick rounding, negative stretches, closed hours, outliers and a funding-instant bias; units ×1, −1, 2, 0.5, 8, 12, 24, 100 | `premium_venue_v12.json` |
| `rerun_v11_worlds.py` | the v1.1 reviewer's F1/F2/F3/F4 worlds re-run on v1.2, plus 30 recovered timeouts | `rerun_v11_worlds.json` |
| `v11_reruns/` | the v1.1 `tie_explore.py`, `premium_venue_formula.py` and `double_signal.py` run unchanged against v1.2 | `*_on_v12.json` |
| `signal_race.py` | F5 repair: a second signal inside the handler window, and 70 real double-SIGHUP trials 0–160 µs apart | `signal_race.json` |
| `phase2_setup_interrupt.py` | N3: a stop before `run_phase`'s `try:` loses Phase-2 STOPPED and fails gate A | `phase2_setup_interrupt.json` |
| `gateA_crash_v12.py` | v1.1 N1 re-check: a numeric `files_sha256` still crashes `analyze` | `gateA_crash_v12.json` |
| `proxy_port.py` | N1: for a proxy without a port, urllib connects to :443 and the preflight to :80 (no connection is made) | `proxy_port.json` |
| `reviewer_mutants_v12.py` | §6: 7 reviewer mutants scored by the frozen `mutate_p009.score` | `reviewer_mutants_v12.json`, `_batch2.json`, `.log` |

## 2. The v1.1 findings and their repairs

| v1.1 finding | Repair in v1.2 | Judgement |
|---|---|---|
| F1 truncated Phase 2 passes | Phase-2 COMPLETED and a receipt per request; ≥ 80% per month; no run > 72 h (p009.py:1179-1220) | **Complete** for truncation. Re-run: complete → NOT SUPPORTED; a 3.6 s/GET gateway now completes within the 3,600 s cap → NOT SUPPORTED; 8.5 s/GET → TIME_CAP → INCOMPLETE (US); Ctrl-C at 412 → INCOMPLETE (US). The residual zero-fill of missing hours inside a completed Phase 2 is new F2. |
| F2 sign/unit check fails under smoothing and noise | daily means; var(y)/cov(x, y) with \|corr\| ≥ 0.5; level ratio with t ≥ 5; no binning (p009.py:525-582) | **Complete.** On the v1.1 venue-formula grid (`premium_venue_formula.py`, unchanged) the correct unit passes 15/15, and 8×/12×/24× fail 45/45. On v1.1 the correct unit passed 9/15, and 8×, 12× and 24× passed 8, 6 and 2 of 15. Unrelated and sign-flipped tick-rounded rates: 18/18 rejected. The v1.1 full-pipeline world gives NOT SUPPORTED at 1× and INCOMPLETE at 12× (previously INCOMPLETE and PROVISIONALLY SUPPORTED). Residuals in N4. |
| F3 the 5.60% fallback decides | every criterion evaluated at 5.60% and 0%; a criterion that differs is unresolved (p009.py:1003-1006, 1249-1258) | **Complete.** Re-run: the v1.1 world now gives INCOMPLETE (cash series not retrieved: C8, C9), not NOT SUPPORTED. The bound argument is sound by monotonicity (each criterion is monotone in every month's cash), except N8. |
| F4 cap vs retry budget; FRED last | Phase-1 cap 4,000 s; Phase 2 3,600 s; FRED and instruments first; exit 3 | **Complete.** Re-run: 8 and 30 recovered 60 s timeouts both COMPLETED, exit 0. N6 (caps are between requests) is minor. |
| F5 second signal loses the record | signals blocked in the handler and around every write; atomic writes | **Complete.** The v1.1 `double_signal.py`, run unchanged on v1.2: 54/54 trials kept the record and STOPPED (SIGHUP, SIGINT and SIGTERM; one signal or two 0, 1, 3, 10 or 30 ms apart). On v1.1, 16 of 54 failed. `signal_race.py`: a second signal inside the handler's pre-mask window is coalesced (CPython runs the nested handler before the mask, so only one exception escapes); 70 real double-SIGHUP trials 0–160 µs apart lost nothing. A residual window *before* the handlers' `try:` remains (N3). |
| F6 §2 overstated C5/C6 blindness | §2, §11, `QUALIFICATION` restated; band table | **Complete**, the table checked: 13.0/30.4, 16.0/28.0, 7.4. Small residual in N9. |
| F7 venue margin unused | US $10k replays at 35% and at `short_initial_margin` if in (0, 1); C9 stays at 25% | **Partial.** The public API reference types `short_initial_margin` as int32 (example 5000), so the venue replay will probably be silently `None` on real data (new F3). |
| F8 claimed tests missing; 13/14 mutants survived | tests added; mutants added | **Complete.** The frozen record shows 130/130 caught. 13 of the 14 v1.1 mutants are present (`premium_band_accepts_x12` as `premium_beta_band_13`). The 14th, `premium_spread_unchecked`, targeted a rule v1.2 removed, so "all 14" is slightly loose (N10). New survivors are in §6. |
| N1 malformed custody files crash | tamper worlds for a stray list line, `tools_sha256` as a list, READY without requests | **Mostly complete.** A numeric or boolean `files_sha256` still crashes at p009.py:707 (`len(5)`; N2). It fails closed. |
| N2 step-wise ratio drop | running maximum (p009.py:797-800), unit test, mutant | **Complete.** |
| N3 kline rows | §6.B states it | **Complete.** The same unstated rule applies to every row of the SOL CSV (N5). |
| N4 bad US entries | §6.US lists them | **Complete.** |
| N5 unreadable candidate | no instrument (p009.py:472-474), world, unit test, mutant | **Complete.** |
| N6 preflight proxy | `getproxies()`, `proxy_bypass()`, schemeless proxies as http:// | **Mostly complete.** A proxy without a port: the preflight uses :80, urllib uses :443 (N1). |
| N7 TLS cannot see HTTP refusals | stated in §9 (a Jito refusal is exit 1, final) | **Complete** (accepted risk). |
| N8 closed terminal | `say()` swallows OSError; shasum instruction | **Complete.** |
| N9 as-of date | §3 defines the entry's date as the instant it is known | **Complete.** |
| N10 funding notional / basis | §11, `QUALIFICATION` | **Complete.** |
| N11 first printed pin | §9 | **Complete.** |
| N12 pre-window Phase-2 dates | §6.US says up to about 31; caps sized for them | **Complete.** |
| N13 FRED BODY_TOO_LARGE | §3 lists "a body cut at the size cap" | **Complete.** |
| N14 costs | §4 | **Complete.** |
| N15 machine paths | paths replaced by `<work>`/`<protocol>`; no absolute paths in the result JSONs | **Complete.** |

## 3. New findings (ranked by severity)

### F1 (High; custody hole, fail-open gate A; can change the decision). The inputs manifest is never verified, so the on-disk inputs can be re-pinned

**Where.**
- p009.py:1057-1061: `analyze` reads `cfg_path` from `--inputs` and derives `pdir` from it.
- p009.py:666-692: `stage_a` checks the list against the files the list names, and every on-disk input against the pins *in that manifest*.
- p009.py:1063: `inputs_config_sha256` is recorded in `results.json`, but nothing compares it with the frozen hash.
- md:136-140 (§6.A "Every on-disk input matches its pin").

**What.**
- The frozen list pins `protocol-009-v1.2-inputs.json` by name. But `analyze` never requires that `--inputs` be that file, or that its hash equal the list entry.
- `check_list` only checks the files the list names. An extra file in the folder, or a byte-identical copy of the folder elsewhere, passes it.
- The record pin and the list pin protect the capture and the frozen folder, not the choice of manifest. The record's `p009.py` hash is compared with the running file, which is the frozen one.
- §9's byte-for-byte comparison of two runs cannot see a swap made the same way twice.

**Demonstration** (`inputs_swap.py`). The frozen `liquidation` world (a 1.7× wick on 2024-03-15 13:00), captured normally. A copy of the SOL CSV with that wick flattened is saved under a new name, and a manifest pinning it is written:

| `--inputs` | Gate A | Liquidations | Decision |
|---|---|---|---|
| the frozen manifest | pass | 1 | **NOT SUPPORTED** |
| the frozen manifest edited in place | **fail** (frozen list) | – | INCOMPLETE (A) |
| `protocol-009-v1.2-inputs-alt.json` in the frozen folder | **pass** | 0 | **PROVISIONALLY SUPPORTED** |
| `my-inputs.json` in a copy of the frozen folder | **pass** | 0 | **PROVISIONALLY SUPPORTED** |

The same works for the 60 Binance funding files with their NUL-joined digest, and for the provenance and encoded files. The plan and the capture directory cannot usefully be swapped, because the receipts and the chat record pin still bind them. The on-disk primary inputs can.

**Can it change the decision?** Yes, any way the swapped data dictates. The frozen command line in §9 names the right manifest, so this needs a deliberate file. But so does every `tamper_*` world, and this is the only one that passes.

**Minimal repair.**
- In `stage_a`, require that `os.path.basename(cfg_path)` is `protocol-009-v1.2-inputs.json` and that `sha_file(cfg_path)` equals that file's line in the verified list. Alternatively, embed the manifest's sha256 in `p009.py` as `CAPTURE_SHA256` is.
- Add a `tamper_inputs_second_manifest` world.

### F2 (Medium–High; fail-open under correlated loss; can change the decision). Missing US hours are paid zero funding; the gate bounds their number, not their effect

**Where.**
- p009.py:1184-1188: only 200 bodies are parsed, so a non-200 receipt is a missing day.
- p009.py:1191-1220: coverage ≥ 0.90, months ≥ 0.80, runs ≤ 72 h, bad entries ≤ 1%.
- p009.py:887-890: the engine pays nothing for an hour not in `fund_c`.
- md:175-182 (§6.US), md:297 (exit 3: "the analysis then decides as §8 says").

**What.**
- The F1 repair (v1.1) requires Phase 2 to complete. But a completed Phase 2 may still hold:
  - non-200 receipts (a 500 after the retry);
  - 200 bodies with no events;
  - up to 1% bad entries.
- Their hours count as missing and are paid **zero**. Up to 10% of the window's hours (20% of any month) can be filled with zero in runs of up to 72 h.
- If the lost hours are random, this biases US funding toward zero, which is conservative when funding is positive.
- If the loss correlates with the funding, it is not conservative. The v1.1 review's own F1 scenario argued exactly that a squeezed perp's gateway is the likeliest to fail. Then the zero replaces negative funding and C8/C9 pass on payments that were never observed.

**Demonstration** (`missing_days_bias.py`).
- US funding is 6e-6/h, but −4e-5/h on the session dates whose YYYYMMDD is divisible by 11 (about one day in 11, never adjacent).
- In (b), those dates return 500 twice.

| Capture | Exit | Phase 2 | Coverage | Min month | Longest gap | US S1 excess | Decision |
|---|---|---|---|---|---|---|---|
| (a) complete | 0 | COMPLETED, 441/441 | 1.000 | 1.00 | 0 h | 0.31%/yr; C8, C9 false | **NOT SUPPORTED** |
| (b) 38 dates return 500 | 3 | COMPLETED, 441/441 (38 non-200) | 0.913 | 0.90 | 24 h | 2.20%/yr; C8, C9 true | **PROVISIONALLY SUPPORTED** |

**Can it change the decision?** Yes: NOT SUPPORTED becomes PROVISIONALLY SUPPORTED with every v1.2 US rule satisfied.

**Minimal repair** (either is enough):
- **Two-bound fill, like the cash rule.** Evaluate C8 and C9 also with every missing in-window hour filled at a frozen low bound (for example the window's 1st-percentile observed hourly rate, or −|max observed|) and at a high bound. A criterion that differs is unresolved: "US venue unverified: missing hours decide".
- **Or** require every Phase-2 receipt for a session date inside the window to be a 200 JSON array. Keep the coverage tolerance only for hours the venue did not publish.

Add a world like (b).

### F3 (Low–Medium; partial F7 repair; economic). The venue-margin replay will probably be silently empty, and C9 keeps a lenient 25% maintenance

**Where.**
- p009.py:1240-1247: the venue variant runs only when `0 < short_initial_margin < 1`.
- md:120, md:324 (§4, §11).
- The fixture uses `'0.4'` (test_p009.py:144).

**What.**
- Coinbase's public Derivatives API reference for `POST /rest/instruments` types `short_initial_margin` as **int32**, with example **5000**. It does not document a fraction.
- If the live field follows that type, the (0, 1) rule discards it. `integer_contracts_usd_10000_maintenance_venue_initial` is then `None`, with no problem raised.
- The raw value is still copied into `selected`, so it is "reported", but not used.
- C9 stays at 25% maintenance. That is not conservative against the captured venue figure: at 35% maintenance a 7.4% rally from the 0.45 floor liquidates, against 16.0% at 25%.

**Can it change the decision?** Not on the frozen path, since the variants are descriptive. It weakens what PROVISIONALLY SUPPORTED says about a $10k US account, and the F7 repair does less than §4 and §12 claim.

**Minimal repair.**
- Pre-register how an integer `short_initial_margin` is read: USD per contract, divided by the contract notional at the prior settlement (the instrument record carries `prior_settlement_price` and `contract_size`). Or say plainly that the venue replay is skipped for a non-fraction.
- Make C9 use max(25%, the venue figure) when it is readable.

## 4. Notes

- **N1 (capture_009.py:113; `proxy_port.py`).** For an https request through a proxy given without a port (`HTTPS_PROXY=http://proxy`, or schemeless), urllib connects to **proxy:443** (`HTTPSConnection`'s default port). `_preflight` connects to **proxy:80**. With a port, both agree.
  - With a portless proxy, the preflight can pass while every request fails. FRED first, then 10 consecutive Jito failures give exit 1, which is final for v1.2.
  - It can also refuse while urllib would work (recoverable).
  - Rare, since proxies normally carry a port. Use `u.port or 443`, or refuse a portless proxy. No test pins it: the `preflight_proxy_port_443` mutant survives.
- **N2 (p009.py:707; `gateA_crash_v12.py`).** A record whose `files_sha256` is a number or a boolean crashes `analyze` with `TypeError: object of type 'int' has no len()`, so no `results.json` is written. A string or a list gates correctly. It fails closed, but §6.A promises "a problem, never a crash".
- **N3 (capture_009.py:216-221 and 313-319; `phase2_setup_interrupt.py`).** Two short windows sit outside the `try:` blocks:
  - A stop between `os.makedirs(cap)` and main's `try:` leaves an empty capture directory with no record. v1.2 is then dead, because the directory exists.
  - A stop between `run_phase`'s `os.makedirs(raw)` / `open(receipts)` and its `try:` leaves that phase without STOPPED.json. Because Phase-2 custody problems are added to **gate A**, the frozen `neg_funding` world goes from NOT SUPPORTED (Ctrl-C at the first Phase-2 GET) to **INCOMPLETE (data gate: A)**. That contradicts §6.US ("a stop for any reason leaves the US venue unresolved").

  Each window is microseconds, so the probability is negligible. The fix is trivial: create inside the `try:`, or block signals over the setup. Consider also making Phase-2 custody gaps a US-gate problem rather than a gate-A problem.
- **N4 (p009.py:566-572; `premium_venue_v12.py`).** The sign/unit check is sound on the venue formula, with three residuals, all fail-closed or by design:
  - (a) A snapshot bias at the funding instant fails the level check on a correct series when the mean premium is small: 0.5 bp below the TWAP on a 1 bp mean gives a ratio of 2.3. That is INCOMPLETE even though the regression passes at 0.98.
  - (b) 1% of snapshots off by 100 bp makes the series unverifiable.
  - (c) ×2 and ×0.5 pass in about a quarter of cases, at the edges of the band.

  None turns a wrong-sign or wrong-unit series into a pass. The check verifies the rate's formula, not who pays: the payment sign (−1 × rate × quantity × multiplier × mark) is taken from the US500 filing. §11 should say so.
- **N5 (p009.py:271-299; md:155).** `parse_sol` validates every row of the SOL file, 2021-12 .. 2026-11-15 and not only the window: OHLC consistency and strictly increasing hours. One bad row anywhere gates B permanently. §6.B states this rule for klines (v1.1 N3) but not for the SOL file. Either state it or validate only the candles used.
- **N6 (capture_009.py:223).** The 4,000 s and 3,600 s caps are checked between requests. A single response that trickles in under the per-read 60 s/30 s timeout can run past them. §9 says "≤ 4,000 s in total". Minor, since the capture is attended.
- **N7 (md:294-297).** After a signal, the tool exits through the uncaught KeyboardInterrupt: status −2/130 in `signal_race.py`, not 0/1/3. §9 should list it, because the operator reads the exit code.
- **N8 (p009.py:81; md:68, 230).** The two-bound argument needs 5.60% to be an upper bound on every month's cash. The protocol calls it "near the window's peak", not the maximum. If DGS3MO stood above 5.60% for part of 2023, a criterion could in principle be true at the constant 5.60% and false at the true path. I did not look at the series. Use a bound clearly above any plausible value (for example 6.0%), or state 5.60% as the window maximum if it is.
- **N9 (md:35-52, 327; `QUALIFICATION`).** §2 should also say that the US-window rows are largely computable from exposed data:
  - C9's zero-liquidation half and the non-funding parts of C8 (staking, price path, costs, cash) follow from the exposed candles and margin rule.
  - Only the US funding level is unseen.

  "Whose funding no one has seen" is unverifiable for a venue that publishes live funding on its site and its keyless API. "Not inspected for this study" is the honest form.
- **N10 (md:317).** "All 14 of the v1.1 reviewer's" mutants: 13 are present. The 14th (`premium_spread_unchecked`) targeted a rule v1.2 removed.
- **N11 (external formats; md:67-70).**
  - Coinbase's reference lists API-key headers for `POST /rest/instruments` but sets `security: []` on the operation. A 401 would leave the US venue unresolved (exit 3).
  - It also says unknown body properties are rejected. The planned `{}` has none.
  - Jito's page documents no earliest date. JitoSOL launched on 2022-10-31, so an entry at or before T0 − 5 days is likely but not documented. If Kobe's history starts after 2022-12-01 00:00, gate B fails permanently.
  - Both are accepted one-shot risks; they belong in §9's list.
- **N12 (test gaps).** No fixture has a blank FRED value (`,` with nothing after it). The current `fredgraph.csv` uses blanks for missing days; the code handles them (p009.py:436), but the `fred_blank_not_missing` mutant survives. Similarly unpinned are a leading or trailing US gap with Phase 2 COMPLETED, the level-check t threshold, JSON-object US bodies, the `DATE,DGS3MO` header and a portless proxy (§6).

## 5. Economic design (judgement)

- **Costs.** 25 bps per side on both legs is about right in total. It is high for the perp leg: nano contracts carry per-contract fees, on the order of a few bps of a roughly $1,000 contract. It is low for a retail JitoSOL leg (a spot taker fee plus a swap). §4 says so. The 62 bps stress (C4) is useful. Fixed transfer fees are disclosed.
- **Margin policy.** Daily-only rebalancing on hourly highs, no intraday top-up, and idle margin cash all lean toward a fail. Instant movement of cash between the JitoSOL wallet and the FCM is a lean toward a pass; it is disclosed only as "withdrawal delays". The 25% maintenance has no venue source, and the captured venue figure is probably unusable as coded (F3).
- **Benchmark.** DGS3MO/365 compounded daily, used from D + 1, slightly favours cash and is conservative. The two-bound fallback is sound apart from N8.
- **Binance funding as the primary premium with a US check.**
  - The primary criteria C1–C4 and C7 follow almost entirely from public facts. Binance's interest term alone is about 11%/yr on 62.5% of equity, plus about 7% staking on the same share. §2 says so.
  - C5/C6 are computable from exposed candles.
  - The decision therefore rests on C8/C9, and C8 is informative. The venue's filing has no interest term, so US funding is roughly the premium alone. C8 then needs, very roughly, ≥ 3%/yr of funding on the short notional to clear 2% over bills.
  - That is a genuine test. It is fragile to F2 (missing hours) and has low power (about 14 months, no interval; disclosed).
- **Hurdle.** 2%/yr for C2/C8 is reasonable. C9 ≥ 0 is a weak complement, made weaker by 25% maintenance (F3).
- **Tilt.** Toward a pass: F1 (custody), F2 (zero-filled hours under correlated loss), C9 at 25% (F3), pre-tax (disclosed). Toward a fail or INCOMPLETE: the fallback bounds, N3, N4(a), daily-only rebalancing, idle margin. Nothing in the primary is stacked. Its outcome is mostly known from public and exposed data, as §2 now says honestly.
- **§2** is honest and much improved. Add N9.
- **§11** is adequate on live checks and the later window. It should add:
  - that missing US hours are paid zero (F2), until repaired;
  - the venue margin's unit (F3);
  - that the payment sign is assumed from the US500 filing (N4);
  - the manifest check (F1), until repaired.

## 6. Fixtures and mutation design

**Reviewer mutants** (`reviewer_mutants_v12.py`). Each is scored by the frozen `mutate_p009.score`: unit tests, then every fixture group until a check fails. The capture mutant runs the capture, HTTP and signal tests.

| Mutant | Rule it removes | Result |
|---|---|---|
| `us_trailing_gap_ignored` (p009.py:1193-1196) | a missing run at the **end** of the US window counts toward the 72 h rule | **survives** |
| `us_leading_gap_ignored` | a missing run at the **start** of the US window counts | **survives** |
| `cde_object_body_not_bad` (p009.py:500-502) | a JSON non-array US body (for example `{"message":…}` with 200) is a bad entry | **survives** (only a non-JSON body is unit-tested) |
| `fred_DATE_header_rejected` (p009.py:416) | the `DATE,DGS3MO` header is accepted | **survives** (no world uses it) |
| `fred_blank_not_missing` (p009.py:436) | a blank FRED value is a missing day, not a bad row | **survives**. With it, a real CSV that marks holidays with blanks would fail gate B permanently. |
| `preflight_proxy_port_443` (capture_009.py:113) | the preflight's default proxy port | **survives** (N1: the frozen value is the wrong one) |
| `premium_level_t_50` | level check informative at t ≥ 5 (raised to 50) | caught, but only by a harness error: the unit test indexes a `None` level ratio |

The trailing-gap survivor matters. With Phase 2 COMPLETED and empty arrays for the last three session dates, only the 72 h rule stands between a zero-filled tail and the result: October is still 90% covered and the window 99%. No fixture exercises it, because `us_tail_truncated` is also caught by the completion rule.

**Untested behaviours that matter:**
- a second inputs manifest (F1);
- failed or empty Phase-2 session dates inside a COMPLETED Phase 2 that clear every coverage rule (F2): every US fault world either fails a coverage rule or loses hours at random;
- a non-fraction `short_initial_margin` (F3): the fixture's `'0.4'` is the only format exercised;
- a gap at the start or end of the US window with Phase 2 COMPLETED;
- FRED blank values and the `DATE` header;
- a portless proxy;
- a numeric `files_sha256`;
- a stop before a `try:` (N3).

The reference engine is independent in code but shares the document's conventions (spot notional, staking-first order). A common misreading of §4 would therefore survive, as in any self-reference.

## 7. Checked and found correct

- **Hourly order.** Staking, then the open check, then the high check (or the mark), then funding strictly inside the window (p009.py:862-890). At 00:00 the mark comes before any trade, then the rebalance. Funding at 00:00 is paid on the pre-rebalance Q and belongs to the month ending there.
- **Liquidation.**
  - At the open when M < 25%·Q·P_prev, at P_prev.
  - Otherwise at (M + Q·P_prev)/((1 + mm)·Q), which lies in [P_prev, H].
  - A 1% penalty plus the perp cost on Q·P_liq; Q = 0; no funding while unhedged; rehedge at the next 00:00.
  - Equity stays positive under |rate| ≤ 1%.
- **Rebalancing.** Strict band inequalities and the 2% drift rule. The integer rule: nearest count of J·R versus Q, at least one contract. Costs on |ΔL| and |ΔQ|·P; M = E − L2 − cost. Entry and exit costs as documented. No reachable division by zero.
- **Months and cash.** The first month starts from capital before costs; the last ends at the exit equity. Π(1 + DGS3MO/36500), with the value dated D used from D + 1. Staleness ≤ 7 days. x = Ec/Ea − Π. The FRED fallback trigger matches §3: non-200, missing receipt, size cap, wrong first line, BOM stripped.
- **Statistics.** All match §7:
  - mulberry32 seed 9009, blocks of 6, ceil(n/6) starts, wrap, truncate, indices 250/9749;
  - halves 23/24, the top-3 drop, the sample sd;
  - the drawdown on daily marks plus the exit equity.
- **Criteria C1–C9 and the decision precedence** match §8 exactly. Under the fallback, `merge_cash_bounds` keeps only criteria equal at 5.60% and 0%. A false-at-both criterion outranks unresolved ones, and both causes are named.
- **The US window start** is max(first, 2025-08-01) + 2 days, then the next month start. The month count and the hours strictly inside the window are as documented. Monthly coverage excludes the u0 hour. The 72 h run counts the window edges, and the bad-entry definition matches §6.US.
- **Instrument rule.** JSON `true` or "true"; `\bsol(ana)?\b`; size 5; earliest date; a tie or an unreadable candidate means none. The plan2 date range, the 500 cap and URL quoting are correct. Coinbase's reference confirms these field names and types: `is_perp` boolean, `contract_unit`, `contract_size` number, `first_trading_session_date` as a date, `funding_interval_minutes` integer. Public reports give the nano SOL perp-style launch as 2025-08-18 at 5 SOL, expiring December 2030, so the expected window is 2025-09 .. 2026-10 (14 months).
- **Gate A.**
  - The list lines, both pins, the input pins (given the manifest; see F1) and the plan pin.
  - The record's protocol, tool hashes as an object, and list hash.
  - Listing against disk, ignoring `.DS_Store` and `._*`.
  - Receipts against the plan (id, method, URL, request-body sha256) and against their bodies, for both phases; STOPPED reads; plan2 reproduction; READY with a readable list.
  - Apart from F1, I found no way for a tampered capture to pass with the chat pin.
- **Gate B.** Jito is validated only in [T0 − 5 d, T1], with as-of, staleness and the running-maximum rule. Binance is validated only in-window, with the 8 h 05 min gap rule including the edges. Klines: the CHECKSUM's first token, ms and µs timestamps, an optional header, every row parses, close and high used, and a candle missing from both sources gates.
- **Formats.** Matched against the public docs:
  - Jito `{"ratios":[{"data","date":"…Z"}]}`;
  - Coinbase `GET /rest/funding-rate?symbol&trading_session_date`, an array of `{symbol, funding_rate (string), future_mark_price, spot_mark_price, fair_value_price, event_time}`;
  - FRED `observation_date,DGS3MO` with "." or blank;
  - Binance `calc_time,funding_interval_hours,last_funding_rate`.
- **Capture tool.**
  - It refuses before any request (exit 2) on Python < 3.10, a list mismatch, a non-frozen running copy, an existing directory, or a failed preflight. Nothing is created.
  - The preflight sends no HTTP request to the hosts: SNI, plus a CONNECT carrying only the proxy's own credentials to the proxy. It follows `getproxies()`/`proxy_bypass()`, apart from N1.
  - No redirects; one retry on 429, 5xx or a network error within the budgets, after Retry-After clamped to [5, 60] s.
  - Spacing before every attempt; byte, time and consecutive-failure stops; exit codes 0/1/3 as documented.
  - A fixed User-Agent with no personal data.
  - Atomic STOPPED, plan2 and record; signal blocking from the first signal (`signal_race.py`: 70/70; `v11_reruns/double_signal_on_v12.json`: 54/54).
- **Reproducibility.** Identical digests on 3.11, 3.12 and 3.13. The analysis is deterministic apart from `run-info.json`, and `results.json` carries no machine path.

Sources consulted (documentation and news only, no data host): [Coinbase Derivatives API: instruments](https://docs.cdp.coinbase.com/api-reference/derivatives-api/rest-api/instruments/get-instrument-details.md), [Coinbase Derivatives API: historical funding rates](https://docs.cdp.coinbase.com/api-reference/derivatives-api/rest-api/funding-rate/get-historical-funding-rates.md), [Jito stake pool API](https://www.jito.network/docs/jitosol/jitosol-liquid-staking/for-developers/stake-pool-api/), [Invezz: nano XRP and SOL futures launch on August 18 (2025-07-30)](https://invezz.com/news/2025/07/30/coinbase-to-launch-nano-xrp-and-solana-futures-on-august-18/), [Jito blog: Introducing JitoSOL (2022-10-31)](https://www.jito.network/blog/introducing-jitosol-solanas-1st-mev-powered-staking-derivative/).
