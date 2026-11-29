# Protocol 009 v1.1: SOL staked carry (pre-registered measurement of a paid premium)

**Status.** Frozen 2026-11-26T07:39:23Z before any outcome data for this protocol was read. v1.1 repairs v1.0 after its independent review (`autopilot/reviews/review-009-v1.0-2026-11-26.md`, REPAIR REQUIRED); v1.0 (`protocol-009/`, list `599b47ae…`) is preserved unchanged and was never run. The Jito ratio history, the Binance kline fills, the Treasury series and the Coinbase Derivatives instrument list and funding history have not been retrieved. The Binance funding files and the SOL hourly candles are on the Mac from earlier studies (§2). Paths are relative to `$HOME/sol-research-staging-20261115/data`. The operator is named by role.

## 1. Question
Does a delta-neutral SOL carry position earn more than cash for a US account of about $10,000, after retail costs, without being liquidated? The position holds staked SOL (JitoSOL) and shorts the same quantity of SOL in a perpetual future. A $1,000 account is reported but not claimed: one 5-SOL contract cannot hedge it cleanly (§4).

**Who pays.** Stakers receive network inflation plus MEV tips, which dilute non-stakers; JitoSOL accrues them through its redemption ratio. When leveraged longs push a perp above its index, they pay funding to shorts.

**What the holder bears.** Funding can turn negative. A fast rally forces margin top-ups or liquidation. JitoSOL can trade below redemption in stress. Venue, custody and smart-contract risk. US venues may pay different funding than offshore ones.

This is a known trade, not a discovery. The test asks whether it survives retail frictions at a venue the account can use.

## 2. Exposure, stated before any result
- SOL prices were used by protocols 001–008. Binance USD-M SOLUSDT funding was used by protocol 002 and the earlier funding-increment study.
- **Much of the primary evidence follows from public facts.** Binance USD-M funding includes a fixed interest term (0.01% per 8 h whenever the premium is small, about 11% a year); JitoSOL publishes its APY; the Treasury path is public. Unless liquidations or long negative-funding stretches intervene, C1, C2, C4, and probably C3 and C7, are close to known in advance.
- **The informative parts are C5 and C6** (liquidation and drawdown under the frozen margin policy, on the hourly highs) **and C8 and C9** (the US venue a US account can use). The margin policy was set from general knowledge of crypto volatility; SOL's largest rallies were not inspected for this study.
- Codex's 2026-11-08 staking-carry note looked at current Coinbase dated-futures quotes only. Jito exchange rates may have been seen in Codex's Jito redemption study.
- The 15 missing Coinbase candles inside the window were counted (hour stamps only, no prices) to plan their fill (§3).

Any positive result is therefore a provisional measurement of a premium, not alpha (§11).

## 3. Data (all public, keyless; no account, key or personal data)
| Series | Source | Use | Status |
|---|---|---|---|
| SOL/USD hourly OHLC | `shared-coinbase-SOL-USD-1h/coinbase-SOL-USD-1h-2021-12-01_2026-11-15.csv` (Coinbase Exchange) | Marks, the hourly high for the liquidation check, funding notional | On disk, pinned (`5e41eccf…`) |
| Fill for missing candles | Binance SOLUSDT spot 1h klines, `data.binance.vision/data/spot/monthly/klines/SOLUSDT/1h/SOLUSDT-1h-{2023-03,2025-10,2026-05}.zip` with their `.CHECKSUM` files | Close and high for the 15 Coinbase candles missing in the window (2023-03-04 17–21h, 2025-10-25 16–20h, 2026-05-08 02–06h UTC starts); USDT taken as USD | Captured; each zip must match its published sha256 |
| Binance SOLUSDT funding | `sol-funding-settlement-rebound-20261115/raw/decoded/SOLUSDT-fundingRate-YYYY-MM.csv` (60 files) | Primary premium (rate per settlement; positive = longs pay shorts) | On disk; each file pinned, plus the NUL-joined digest `4fae2d11…`, the encoded file and `provenance-002.json` |
| JitoSOL/SOL ratio | Jito `kobe` API `POST /api/v1/jitosol_sol_ratio`, 99 windows of up to 15 days (2022-10-17 .. 2026-11-02) | Staking accrual (R) | Captured |
| 3-month Treasury | FRED `fredgraph.csv?id=DGS3MO` (2022-09-01 .. 2026-11-01), investment-yield basis | Cash benchmark. If the CSV is not retrieved as that CSV (a non-200 status, a missing receipt, or a first line that is not `observation_date,DGS3MO` or `DATE,DGS3MO` after removing quotes and spaces), cash is the constant **5.60% a year**: near the window's peak, so it overstates cash on almost every day and makes passing harder | Captured |
| Coinbase Derivatives instruments | `POST https://api.exchange.fairx.net/rest/instruments` (empty filter) | Selects the US SOL perp | Captured |
| Coinbase Derivatives funding | `GET /rest/funding-rate?symbol=…&trading_session_date=…`, one per session date | US-venue premium. The venue's filing defines the hourly rate as a smoothed TWAP of (future mark − spot mark)/spot mark/24, paid by longs when positive (rate × quantity × multiplier × future mark × −1 for a long). The captured `future_mark_price` and `spot_mark_price` are used to verify sign and unit (§6) | Captured in Phase 2 |

## 4. Position and accounting (`simulate` in `p009.py`)
**State.** J JitoSOL, a short of Q SOL, and margin cash M at the perp venue. Equity is E = J·R·P + M, where R is the as-of ratio and P is the close of the SOL hourly candle ending at that instant. Margin cash earns nothing.

**Entry, at the window start.** L = E/(1 + 0.60), J = L/(R·P), Q = L/P, M = E − L − costs: the short starts with margin of 60% of its notional.

**Every hour (t−1h → t), in this order:**
1. **Staking.** Staking accrues through R.
2. **Liquidation check.** If the short is open:
   - if M is already below 25% of Q·P_prev, the short closes at P_prev;
   - else if the hour's high H (at least P_prev) would take M below 25% of Q·H, it closes at the breach price P_liq = (M + Q·P_prev)/(1.25·Q);
   - on a liquidation the holder pays a 1% penalty plus the perp cost on Q·P_liq, Q becomes 0, and the long stays unhedged until the next 00:00 UTC (up to 23 h);
   - otherwise the short is marked: M −= Q·(P − P_prev).
3. **Funding.** Each funding event at an instant strictly inside the window pays rate·Q·P to the short (a negative rate is paid by the short).

**Every 00:00 UTC.** The equity mark is recorded before any trade. The position is rebalanced to the 60% target when the short was liquidated, when M/(Q·P) is below 0.45 or above 0.90, or when |Q − J·R|/(J·R) > 2% (integer-contract replays: when the nearest whole-contract count for J·R differs from Q). Rebalance costs are the JitoSOL-leg cost on |ΔL| plus the perp cost on |ΔQ|·P.

**Exit at the window end.** Both legs are closed at their costs.

**Costs per side, as a fraction of traded notional.** S0: 0. **S1 (base): 25 bps on each leg** (a retail mix of maker and taker fees at $0–$10k tiers). S3 (stress): 62 bps on each leg (the Kraken $2.5k-tier taker fee plus 2 bps). Fixed transfer and withdrawal fees are not modelled. The 1% liquidation penalty applies in all scenarios.

**Maintenance.** 25% of the short notional. This is an assumption: the venue or the broker may require more. 15% and 35% are reported as descriptive variants.

**Variants (descriptive, not decision criteria):** funding-only (R fixed at 1, spot SOL instead of JitoSOL); maintenance 15% and 35%; in the US window, the same engine with Binance funding instead; integer replays with 5-SOL contracts (at least one) for $1,000 and $10,000 (the $10,000 replay is criterion C9).

**Components.** Staking, the long leg's price change, the short's marks, funding, costs and liquidation penalties are attributed directly, and they sum exactly to the equity change; the identity error is reported.

## 5. Windows
- **Primary.** 2022-12-01 00:00 UTC to 2026-11-01 00:00 UTC: 47 calendar months, Binance funding.
- **US.** From the first month start at or after max(the selected instrument's first trading session date, 2025-08-01) + 2 days, to 2026-11-01, using Coinbase Derivatives funding. For a mid-August 2025 launch this is 2025-09 .. 2026-10, 14 months. The US window lies inside the primary period: it checks the venue a US account can use, not a new period.
- **Monthly returns.** r_m = E(end)/E(start) − 1 (the first month starts from the capital before entry costs; the last ends at the exit equity). Cash is Π(1 + DGS3MO/100/365) over the month's days; the value dated D is used from D + 1 day 00:00 UTC (published after D), as of each 00:00 UTC (or the 5.60% fallback; `results.json` names the source). Excess is x_m = (1 + r_m) − (1 + cash_m).

## 6. Gates
**A. Provenance and custody.** All must hold:
- `p009.py analyze` is given two pins on the command line, the capture-record sha256 pasted in the chat and the frozen-list sha256; both must match;
- the frozen list `protocol-009-v1.1.sha256` matches; every on-disk input matches its pin; the capture plan matches its pin;
- the capture record is protocol `009 v1.1`, names the frozen `capture_009.py` (its sha256 is embedded in `p009.py`) and this `p009.py`, and names the frozen list;
- the record lists exactly the files in `capture-009-v1.1/` (Finder's `.DS_Store` and `._*` files are ignored) and every hash matches;
- every receipt matches its plan request (id, method, URL, request-body sha256) and its saved body; `STOPPED.json` read counts match the receipts;
- the frozen `plan2()` rule reproduces the saved Phase-2 plan;
- unreadable JSON in the record, `STOPPED.json`, receipts or plan is a problem, never a crash.

**B. Primary series.** All must hold:
- every Jito ratio window and every kline zip and CHECKSUM returned 200;
- every Coinbase candle in the window exists, or is filled from a kline whose zip matches its published CHECKSUM (no carry-forward);
- Jito entries dated inside [T0 − 5 days, T1] are readable, within [1, 2], with no conflicting duplicates (entries dated outside are ignored; an entry with an unreadable date is a problem); an observation at or before every hour, at most 5 days old at every 00:00 UTC, never falling by more than 0.1%;
- when the Treasury CSV was retrieved: every row readable, values within [0, 20], and a published value at most 7 days old for every day;
- Binance settlements strictly inside the window: rate readable with |rate| ≤ 1%, interval > 0, within 60 s of an hour, no conflicting duplicates, and no gap longer than 8 h 05 min (window edges included); rows outside the window are ignored except that an unreadable `calc_time` anywhere is a problem.

**US. The US-venue window.**
- **Instrument selection.** Candidates have `is_perp` true (JSON true or the string "true"), `contract_unit` naming SOL or Solana, and `contract_size` 5. The earliest `first_trading_session_date` (date part) wins; a tie means no instrument.
- **Phase 2 requests.** Session dates from max(first session, 2025-08-01) to min(last session, 2026-11-01), at most 500.
- **The gate requires:**
  - `funding_interval_minutes` = 60;
  - at least 9 full months;
  - hourly funding events covering at least 90% of the hours strictly inside the US window;
  - bad entries inside the window (unreadable, another symbol, off the hour by more than 60 s, or |rate| > 1%) at most 1% of the window's hours; they count as missing hours;
  - no conflicting duplicates;
  - **sign and unit check:** at least 1,000 in-window events carry both marks; sorted by (premium/24, rate) into 5 equal-count bins, the OLS slope of the bins' mean rate on their mean premium/24 lies in [0.25, 4], the top bin's mean rate exceeds the bottom bin's, and the bins' premium/24 spread is at least 1e-6; and |mean rate| × 8760 ≤ 1. A flipped sign gives a negative slope; percent units give about 100; a 12-hour cumulative figure gives about 12.

## 7. Statistics (S1 unless stated)
- **Mean monthly excess,** annualized as 12 × the mean, with the sample sd.
- **Bootstrap.** Circular block bootstrap of the mean: blocks of 6 months, 10,000 replicates, mulberry32 seed 9009; the 95% interval is sorted[floor(q·(R−1)+0.5)] for q = 0.025 and 0.975.
- **Robustness.** Halves (the first floor(n/2) months and the rest); the mean without the 3 best months.
- **Risk.** Maximum drawdown of the daily 00:00 equity marks followed by the exit equity; liquidations; rebalances.
- **Breakdown.** Components as a share of capital, with the identity error.
- Every number is reported for S0, S1, S3, the funding-only and maintenance variants, the US window (S1, S3), the US-window Binance comparison and the integer replays.

## 8. Criteria and decision
| Criterion | Requirement |
|---|---|
| C1 | Mean monthly excess > 0 and its 95% interval lower bound > 0 |
| C2 | 12 × mean monthly excess ≥ 2.0% a year (a margin for the operational, custody and venue risks the backtest omits) |
| C3 | Mean excess > 0 in both halves |
| C4 | S3 (62 bps per side) mean excess > 0 |
| C5 | Zero liquidations (S1, primary) |
| C6 | Maximum drawdown ≥ −10% |
| C7 | Mean excess without the 3 best months > 0 |
| C8 | US window (Coinbase Derivatives funding, S1): 12 × mean monthly excess ≥ 2.0% a year **and** the funding component ≥ 0. Low power (about 14 months); unresolved when the US gate fails |
| C9 | US window, $10,000 with whole 5-SOL contracts (S1): 12 × mean monthly excess ≥ 0 and zero liquidations; unresolved when the US gate fails |

**Decision.**
- If gate A or B fails: **INCOMPLETE (data gate)**.
- Else, if any of C1–C9 is false: **NOT SUPPORTED** (this outranks an unresolved C8/C9).
- Else, if C8 or C9 is unresolved: **INCOMPLETE (US venue unverified)**.
- Else: **PROVISIONALLY SUPPORTED** (a paid carry premium under retail frictions, not alpha).

## 9. Capture (operator, native, attended, once)
`"$PY" -B -I $PROTO/capture_009.py --data-root $D`, run in Terminal on the Mac with the quant-platform venv's CPython 3.13 (any Python ≥ 3.10 is accepted). The sandboxes cannot reach these hosts. The capture exceeds the autopilot's default pull limits (at most 20 GETs, 5 MB and 120 s, no retries), so it runs only attended, with the operator's approval in that session, never from a scheduled run. Do not open `capture-009-v1.1/` in Finder until the analysis has run (Finder files are ignored anyway).

**Before any request, it refuses (exit 2) if:** the Python is older than 3.10; any file of the frozen list differs; the running `capture_009.py` is not the listed one (run the copy in `protocol-009-v1.1/`); `capture-009-v1.1/` already exists (a capture is never repeated or overwritten); or the **TLS preflight** fails (a TLS handshake with each of the four hosts, no HTTP request; nothing is created).

**Phase 1: 107 requests.** 99 Jito ratio windows, the 3 kline zips and their 3 CHECKSUM files, the FRED CSV and the instrument list. At least 1.1 s apart, 60 s timeout, bodies ≤ 20 MB, ≤ 60 MB in total, ≤ 600 s; stops after 10 consecutive failures; retry budget 30.

**`plan2`.** The frozen rule.

**Phase 2: one funding GET per session date.** At least 0.6 s apart, 30 s timeout, bodies ≤ 2 MB, ≤ 60 MB in total, ≤ 1,500 s; stops after 20 consecutive failures; retry budget 40.

**Every request:** no redirect is followed; at most one retry on a 429, a 5xx or a network error, after `Retry-After` (between 5 and 60 s) or 5 s; every final body is saved with a receipt. `STOPPED.json` counts the receipt lines.

**The capture record** is written once on every exit after `capture-009-v1.1/` is created, including Ctrl-C, SIGTERM and SIGHUP (closing the Terminal window); not after SIGKILL or power loss. It lists every file's sha256, the tool and list hashes, the phase statuses and the preflight. Its sha256 is printed; the operator pastes it into the chat, root records it in `autopilot/runs.ndjson`, and it is passed to `analyze` as `--record-pin`.

**Exit codes.** 0: every Jito window and kline file was captured (the Treasury CSV and the US venue may still be missing or partial). 1: a Jito window or kline file is missing. A stage that gates is final for v1.1; repairs are new versions.

**Analysis.** `"$PY" -B -I $PROTO/p009.py analyze --data-root $D --inputs $PROTO/protocol-009-v1.1-inputs.json --out <new dir> --record-pin <chat pin> --list-pin <list sha256>`, run twice; the two runs are compared byte for byte except `run-info.json`.

## 10. Fixtures and mutation sensitivity
- `test_p009.py`: 402 checks, all pass on container CPython 3.13.18, CPython 3.12.3, CPython 3.11.18 with the identical cases digest `a7f4143d442784dde6a758a7ac5a8287bec87f600255024961208ac2c091cecb` (the digest covers every number, decision and problem list, and excludes capture timestamps and pins).
- **54 synthetic worlds** over the real windows, each with its own pins: `binance_gap`, `binance_offhour_in_window`, `binance_out_of_window_bad`, `calm_drift`, `cash_stale`, `ds_store`, `early_instrument`, `fill_spike`, `first_late_august`, `formats`, `fred_bad_rows`, `fred_blocked`, `fred_html`, `instrument_ambiguous`, `instrument_none`, `interval_480`, `kline_checksum_bad`, `kobe_prelaunch_null`, `kobe_window_failed`, `last_session_early`, `liquidation`, `liquidation_mid`, `neg_funding`, `no_funding_drift`, `pass`, `precedence`, `ratio_drop`, `ratio_out_of_range`, `ratio_stale`, `sol_missing`, `tamper_body`, `tamper_body_and_record`, `tamper_extra_file`, `tamper_inputs_manifest`, `tamper_plan2`, `tamper_receipt_request_body`, `tamper_receipt_url`, `tamper_record_tools`, `tamper_stopped_reads`, `thin_carry`, `us_bad_few`, `us_bad_many`, `us_coverage`, `us_dup_conflict`, `us_instruments_403`, `us_low_funding`, `us_negative`, `us_no_marks`, `us_offhour_few`, `us_percent`, `us_short`, `us_sign_flip`, `wrong_list_pin`, `wrong_record_pin`.
  - Each world is captured by the real `capture_009.py` against a fake HTTP layer, clock and preflight, then analyzed by `p009.py` with the record and list pins.
  - The `tamper_*`, `wrong_*_pin` and `ds_store` worlds edit a finished capture (a body, the Phase-2 plan, the record's tool hashes, a body with a matching record, a receipt URL, a receipt request-body hash, the STOPPED read counts, an extra file, the inputs manifest, the pins, a Finder file) and must gate, except `ds_store`, which must not.
  - The primary S1 and S3 months, statistics, funding-only and maintenance variants, the US window, the US Binance comparison and the integer replays are recomputed by an independent reference engine in the test file and agree to 1e-9 relative.
- **Unit tests** of the pure functions: each criterion C1–C9 true, false and unresolved; decision precedence (a false criterion outranks an unresolved US venue; gates outrank both); the premium check (sign flip, percent units, 12-hour cumulative, too few marks, too little spread); klines in ms and µs; the cash publication lag; engine edges including a breach at the open.
- **Capture tests:** the preflight refuses before anything is created; the self-hash refusal; an existing capture or a list mismatch is refused; one retry after a 500, honouring `Retry-After`; a 3xx is not retried; Ctrl-C still writes the record; a kline or Jito failure gives exit 1; a FRED failure does not; consecutive-failure stop, retry budgets, spacing, time and byte caps; record completeness.
- **Signal tests:** a real subprocess receives SIGTERM and SIGHUP mid-capture and writes the record.
- **HTTP tests** (loopback only) of the real `_http()`: a 301 is not followed, a 200 body is returned, the body cap holds, a 500 is returned with its body, and the User-Agent carries no e-mail address.
- `mutate_p009.py`: **85/85 mutants caught** (64 of `p009.py`, 21 of `capture_009.py`, including the reviewer's): 81 by failed checks, 4 by a harness error. Each p009 mutant runs the unit tests and then the worlds in groups until a check fails; each capture mutant runs the capture, HTTP and signal tests.
- The generator uses + − × ÷ only, so the cases digest is platform-independent.
- Fixtures exercise the rules, not power: no synthetic result says anything about real SOL carry.

## 11. What a result means
- **NOT SUPPORTED or INCOMPLETE:** reported with every number; nothing in 009 is retuned (margin target, band and maintenance, costs, hurdle, windows, venue rule, thresholds).
- **PROVISIONALLY SUPPORTED** is the strongest possible outcome: a measured premium net of modelled frictions, for an account of about $10,000. Before any capital it still needs live checks on the US venue in the operator's account (eligibility in the operator's state, actual fees, the broker's margin and maintenance, funding and fills), and a separately frozen, genuinely unused later window (for example 2026-11-01 .. 2027-04-30) on the US venue.
- **Not modelled:** venue- or broker-specific margin beyond the 15/25/35% variants, auto-deleveraging, funding caps, withdrawal delays, fixed transfer fees (material at $1,000), a JitoSOL market discount beyond the leg cost, smart-contract, custody and counterparty risk, and **taxes** (staking rewards are ordinary income; US futures are taxed 60/40; Treasury interest is exempt from state income tax). The comparison is pre-tax, which favours the carry for a US filer.
- **Not alpha.** It is compensation for bearing those risks.

## 12. Changes from v1.0 (answering the review)
| Review | Repair in v1.1 |
|---|---|
| F1 missing candle hides a liquidation | Missing Coinbase candles are filled from checksum-verified Binance klines; a candle missing from both gates (no carry-forward) |
| F2 US funding sign and unit unchecked | Binned slope check of rate on premium/24 from the captured marks, plus |mean rate| × 8760 ≤ 1 (§6) |
| F3 C8 had no hurdle | C8 requires ≥ 2%/yr and a non-negative funding component; new C9 for the $10,000 whole-contract replay |
| F4 early listing could never pass | The US window starts no earlier than 2025-08-01 + 2 days |
| F5 one-shot fragility | TLS preflight before anything is created; self-hash refusal; SIGTERM/SIGHUP write the record; Retry-After; Phase-1 retry budget 30; Finder files ignored; STOPPED counts receipt lines |
| F6 undocumented or out-of-window gate rules | Validation limited to the data the engine uses; US bad entries absorbed up to 1%; every rule listed in §6 |
| F7 fixtures blind to decision bugs | Criteria and decision are pure functions with per-criterion and precedence unit tests; new worlds for each US-gate rule, early/late listings, fills, a calm-price world where only the 2% hedge-drift rule rebalances, tampering of receipts (URL and request body), STOPPED and listing, pins; the reviewer's mutants added |
| F8 economic design | Maintenance 25% (target 60%, band 0.45–0.90) with 15/35% variants; base cost 25 bps; DGS3MO with a one-day publication lag; 6-month bootstrap blocks; claim restricted to about $10,000; §2 and §11 expanded (public-fact content, taxes, transfer fees, overlap) |
| N1–N15 | Docstrings fixed; FRED fallback trigger documented (including a missing receipt and quoted headers); empty-series gate messages; drawdown definition stated; publication lag; malformed JSON gated; pins passed to `analyze`; integer drift rule and the unhedged interval documented; US coverage 0.90; date-with-time, dashed symbols and string "true" accepted; dead constants removed |

## 13. Files
| File | sha256 |
|---|---|
| `p009.py` | `45a248af701fad99f6bd211076d3a2d17ffbed406de0186cb1bbe7adb9f5d2ab` |
| `capture_009.py` | `8e5ce4cb8b841c41efb089f99cc5ff80148d03bf9715ec7f336db1846e5d79d7` |
| `capture-plan-009.json` | `4274148af66fb3cacf1949cb7c7e19d7c2190cd364a55a92d6ab0f6feec5a7bd` |
| `protocol-009-v1.1-inputs.json` | `4a30f988346700b065a875dbd33e917a16553b78eafff11b9cdce9f4159a982a` |
| `test_p009.py` | `33c22241e68fe3f944c87487cc2d974fd089bb899fd29aad52e475793370e943` |
| `mutate_p009.py` | `6a88faa7a574f711817ae1c4fa13a3167adefe894b819ce4c470b1b7119ffc24` |
| `synthetic-tests-009-v1.1-001.json` | `f36c14161dfd10732daf5d3949088d969bb469b74c5c821e5f98edfeb4c21a34` |
| `mutation-sensitivity-009-v1.1-001.json` | `96657ba03d33902cdb0651029bb0c5cc2c4ef7c155f8df1928a082e62ca49a5e` |

`protocol-009-v1.1.frozen.json` records these hashes, and `protocol-009-v1.1.sha256` lists every file of this folder, including this document. Its sha256 is the `--list-pin`.

