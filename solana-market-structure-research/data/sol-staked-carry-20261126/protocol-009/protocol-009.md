# Protocol 009: SOL staked carry (pre-registered measurement of a paid premium)

**Status.** Frozen 2026-11-26T04:34:09Z before any outcome data for this protocol was read. The Jito ratio history, the T-bill series and the Coinbase Derivatives instrument list and funding history have not been retrieved. The Binance funding files and the SOL hourly candles are already on the Mac from earlier studies (see §2). Paths are relative to `$HOME/sol-research-staging-20261115/data`. The operator is named by role.

## 1. Question
Does a delta-neutral SOL carry position earn more than cash for a US $1k–$10k account, after retail costs, without being liquidated? The position holds staked SOL (JitoSOL) and shorts the same quantity of SOL in a perpetual future.

**Who pays.** Stakers receive network inflation plus MEV tips, which dilute non-stakers. JitoSOL accrues them through its redemption ratio. When leveraged longs push a perp above its index, they pay funding to shorts.

**What the holder bears.** Funding can turn negative. A fast rally forces margin top-ups or liquidation. JitoSOL can trade below redemption in stress. The holder also carries venue, custody and smart-contract risk, and US venues may pay different funding than offshore ones.

This is a known trade, not a discovery. The test asks whether it survives retail frictions at a venue the account can use.

## 2. Exposure, stated before any result
- SOL prices were used by protocols 001–008.
- Binance USD-M SOLUSDT funding was used by protocol 002 and by the earlier funding-increment study.
- The average funding level of SOL perps is public knowledge.
- Codex's 2026-11-08 SOL staking-carry feasibility note looked at current Coinbase dated-futures quotes only. No historical carry outcome was computed.
- Jito exchange rates may have been seen in Codex's Jito redemption study.

Any positive result is therefore a provisional measurement of a premium, not alpha (§11).

## 3. Data (all public, keyless; no account, key or personal data)
| Series | Source | Use | Status |
|---|---|---|---|
| SOL/USD hourly OHLC | `shared-coinbase-SOL-USD-1h/coinbase-SOL-USD-1h-2021-12-01_2026-11-15.csv` (Coinbase Exchange) | Marks, hourly high for the liquidation check, funding notional | On disk, pinned (sha256 `5e41eccf…`) |
| Binance SOLUSDT funding | `sol-funding-settlement-rebound-20261115/raw/decoded/SOLUSDT-fundingRate-YYYY-MM.csv` (60 files) | Primary premium (rate per settlement) | On disk; each file pinned, plus the NUL-joined digest `4fae2d11…`, the encoded file and `provenance-002.json` |
| JitoSOL/SOL ratio | Jito `kobe` API `POST /api/v1/jitosol_sol_ratio`, 99 windows of 15 days (2022-10-17 .. 2026-11-02) | Staking accrual (R) | Captured by `capture_009.py` |
| 3-month T-bill | FRED `fredgraph.csv?id=DTB3` (2022-09-01 .. 2026-11-01) | Cash benchmark. If it is not retrieved as the DTB3 CSV (a non-200 status, or a body that is not that CSV), cash is the constant **5.30% a year**: near the window's peak, so it overstates cash on almost every day and makes passing harder | Captured |
| Coinbase Derivatives instruments | `POST https://api.exchange.fairx.net/rest/instruments` (empty filter) | Selects the US SOL perp | Captured |
| Coinbase Derivatives funding | `GET /rest/funding-rate?symbol=…&trading_session_date=…`, one per session date | US-venue premium (hourly rate) | Captured in Phase 2 |

## 4. Position and accounting (`simulate` in `p009.py`)
**State.** J JitoSOL, a short of Q SOL, and margin cash M at the perp venue.
- Equity is E = J·R·P + M, where R is the as-of ratio (SOL per JitoSOL) and P is the close of the SOL hourly candle ending at that instant.
- Margin cash earns nothing.

**Entry, at the window start.**
- L = E/(1 + 0.5), J = L/(R·P), Q = L/P.
- M = E − L − costs: the short starts with margin of 50% of its notional.

**Every hour (t−1h → t), in this order:**
1. **Staking.** Staking accrues through R.
2. **Liquidation check.** If the short is open and the hour's high H (at least the previous close) would take M below 15% of Q·H, the short is closed at the breach price P_liq = (M + Q·P_prev)/(1.15·Q). If M is already below 15% at the previous close, it closes at that close.
   - The holder pays a 1% penalty plus the perp cost on Q·P_liq, and Q becomes 0.
   - Otherwise the short is marked: M −= Q·(P − P_prev).
3. **Funding.** Each funding event at an instant strictly inside the window pays rate·Q·P to the short (a negative rate is paid by the short).

**Every 00:00 UTC.**
- The equity mark is recorded before any trade.
- The position is rebalanced to the 50% target when any of these holds:
  - the short was liquidated;
  - M/(Q·P) is below 0.30 or above 0.80;
  - |Q − J·R|/(J·R) > 2%.
- Rebalance costs are the JitoSOL-leg cost on |ΔL| plus the perp cost on |ΔQ|·P.

**Exit at the window end.** Both legs are closed at their costs.

**Costs per side, as a fraction of traded notional:**

| Scenario | JitoSOL leg | Perp leg |
|---|---|---|
| S0 | 0 | 0 |
| S1 (base) | 10 bps | 10 bps |
| S3 (stress) | 62 bps | 62 bps |

S1 matches the earlier execution-route snapshot (Binance.US fee plus book, and a Jupiter swap). S3 is the Kraken $2.5k-tier taker fee plus 2 bps, as in earlier protocols. The 1% liquidation penalty applies in all scenarios.

**Variants (descriptive, not decision criteria):**
- Funding-only: R fixed at 1, so the long leg is spot SOL instead of JitoSOL.
- In the US window: the same engine with Binance funding instead, and integer replays with 5-SOL contracts (at least one) for $1,000 and $10,000 accounts.

**Component identity.** Staking + funding − costs − penalties + hedge/price residual = E_exit − capital. The residual is the plug and is reported.

## 5. Windows
- **Primary.** 2022-12-01 00:00 UTC to 2026-11-01 00:00 UTC: 47 calendar months, Binance funding.
- **US.** From the first month start at or after (the selected instrument's first trading session date + 2 days) to 2026-11-01, using Coinbase Derivatives funding. For a mid-August 2025 launch this is 2025-09 .. 2026-10, 14 months. The US window lies inside the primary period: it checks the venue a US account can use, not a new period.
- **Monthly returns.**
  - r_m = E(end)/E(start) − 1. The first month starts from the capital before entry costs; the last month ends at the exit equity.
  - Cash is Π(1 + DTB3/100/365) over the month's days, using the DTB3 rate as of each 00:00 UTC (or the 5.30% fallback of §3; `results.json` names the source).
  - Excess is x_m = (1 + r_m) − (1 + cash_m).

## 6. Gates
**A. Provenance and custody.** All of these must hold:
- the frozen list `protocol-009.sha256` matches;
- every on-disk input matches its pin;
- the capture plan matches its pin;
- the capture record is protocol 009 and names the frozen `capture_009.py` (its sha256 is embedded in `p009.py`) and this `p009.py`;
- the record names the frozen list, lists exactly the files in `capture-009/` and every hash matches;
- every receipt matches its plan request (id, method, URL, request-body sha256) and its saved body;
- `STOPPED.json` read counts match the receipts;
- the frozen `plan2()` rule reproduces the saved Phase-2 plan.

**B. Primary series.** All of these must hold:
- every Jito ratio request returned 200;
- SOL candles missing in the window ≤ 0.5% of hours (a missing candle carries the previous close, with high = close);
- a Jito ratio observation at or before every hour; at every 00:00 UTC it is at most 5 days old, within [1, 2], and never falls by more than 0.1%;
- when the T-bill CSV was retrieved: every row readable, values within [0, 20], and an observation at most 7 days old for every day. A retrieved CSV with a bad row gates; only a missing or non-CSV body uses the fallback;
- no Binance funding gap longer than 8 h 05 min inside the window (window edges included);
- Binance settlements within 60 s of an hour;
- no conflicting duplicates.

**US. The US-venue window.**
- **Instrument selection.** From the instrument list, the candidates are those with `is_perp` true, `contract_unit` naming SOL or Solana, and `contract_size` 5. The earliest `first_trading_session_date` wins, and a tie means no instrument.
- **Phase 2 requests.** Session dates run from max(first session, 2025-08-01) to min(last session, 2026-11-01), at most 500.
- **The gate requires:**
  - `funding_interval_minutes` = 60;
  - at least 9 full months;
  - hourly funding events covering at least 95% of the hours strictly inside the US window;
  - each event on the hour (±60 s) and with |rate| ≤ 1%;
  - no conflicting duplicates.

## 7. Statistics (S1 unless stated)
- **Mean monthly excess.** Annualized as 12 × the mean, and reported with the sample sd.
- **Bootstrap.** Circular block bootstrap of the mean: blocks of 3 months, 10,000 replicates, mulberry32 seed 9009. The 95% interval is sorted[floor(q·(R−1)+0.5)] for q = 0.025 and 0.975.
- **Robustness.**
  - Halves: the first floor(n/2) months and the rest.
  - The mean without the 3 best months.
- **Risk and activity.**
  - Maximum drawdown of the daily equity marks.
  - Liquidations and rebalances.
- **Breakdown.** The equity change by component, as a share of capital.
- Every number is reported for S0, S1, S3, the funding-only variant, the US window, and the US-window comparison and integer replays.

## 8. Criteria and decision
| Criterion | Requirement |
|---|---|
| C1 | Mean monthly excess > 0 and its 95% interval lower bound > 0 |
| C2 | 12 × mean monthly excess ≥ 2.0% a year (a margin for the operational, custody and venue risks the backtest omits) |
| C3 | Mean excess > 0 in both halves |
| C4 | S3 (62 bps per side) mean excess > 0 |
| C5 | Zero liquidations (S1, primary) |
| C6 | Maximum daily-mark drawdown ≥ −10% |
| C7 | Mean excess without the 3 best months > 0 |
| C8 | US window (Coinbase Derivatives funding, S1): mean monthly excess > 0. It is evaluated only when the US gate passes; otherwise it is unresolved |

**Decision.**
- If gate A or B fails: **INCOMPLETE (data gate)**.
- Else, if any of C1–C8 is false: **NOT SUPPORTED**.
- Else, if C8 is unresolved: **INCOMPLETE (US venue unverified)**.
- Else: **PROVISIONALLY SUPPORTED** (a paid carry premium under retail frictions, not alpha).

## 9. Capture (operator, native, attended, once)
`python -B -I $PROTO/capture_009.py --data-root $D`, run in Terminal on the Mac. The sandboxes cannot reach these hosts.

**Before any request, it refuses (exit 2) if:**
- any file of the frozen list differs; or
- `capture-009/` already exists. A capture is never repeated or overwritten.

**Phase 1: 101 requests.**
- 99 Jito ratio windows, the FRED CSV and the instrument list.
- At least 1.1 s apart, 60 s timeout, bodies ≤ 20 MB, ≤ 40 MB in total, ≤ 420 s.
- Phase 1 stops after 10 consecutive failures.

**`plan2`.** Applies the frozen rule.

**Phase 2: one funding GET per session date.**
- At least 0.6 s apart, 30 s timeout, bodies ≤ 2 MB, ≤ 60 MB in total, ≤ 1,500 s.
- Phase 2 stops after 20 consecutive failures.

**Every request:**
- no redirect is followed;
- at most one retry, after 5 s, on a 429, a 5xx or a network error;
- the retry budget is 10 in Phase 1 and 40 in Phase 2;
- every final body is saved with a receipt.

**The capture record.**
- It is written once on every exit after Phase 1 starts, including after Ctrl-C.
- It lists every file's sha256, the tool and list hashes, and the phase statuses.
- Its sha256 is printed. The operator pastes it into the chat, and root writes it to `autopilot/runs.ndjson`.
- Before any result is reported, the `capture_record.sha256` quoted in `results.json` must equal that pin.

**Exit codes.**
- 0: every Jito ratio window was captured. The T-bill CSV and the US venue may still be missing or partial.
- 1: a Jito ratio window is missing. A FRED failure does not stop the capture.

A stage that gates is final for v1.0. Repairs are new versions.

**Analysis.** `python -B -I $PROTO/p009.py analyze --data-root $D --inputs $PROTO/protocol-009-inputs.json --out <new dir>`. It is run twice, and the two runs are compared byte for byte, except `run-info.json`.

## 10. Fixtures and mutation sensitivity
- `test_p009.py`: 149 checks, all pass on container CPython 3.13.18, CPython 3.12.3, CPython 3.11.18 with the identical cases digest `b4f1fed94a937b7fe1ccb42e7268ecdbdacb37c94be5aa6226eb8e7caadbaa92`.
  - 26 synthetic worlds are built over the real windows, each with its own pins: binance_gap, cash_stale, formats, fred_bad_rows, fred_blocked, fred_html, instrument_ambiguous, instrument_none, liquidation, liquidation_mid, neg_funding, no_funding_drift, pass, ratio_drop, ratio_stale, sol_missing, tamper_body, tamper_body_and_record, tamper_inputs_manifest, tamper_plan2, tamper_record_tools, thin_carry, us_coverage, us_instruments_403, us_negative, us_short.
  - Each world is captured by the real `capture_009.py` against a fake HTTP layer and clock, then analyzed by `p009.py`.
  - The primary S1 and S3 months, the statistics, the funding-only variant, the US window, the US Binance comparison and the integer replays are recomputed by an independent reference engine in the test file and agree to 1e-9 relative.
  - Capture-tool tests: one retry after a 500, a persistent primary failure, a 3xx not retried, Ctrl-C (the record is still written), refusal of an existing capture or a list mismatch, consecutive-failure stop, retry budget, spacing, time and byte caps, an oversized body, record completeness.
  - Loopback-only tests of the real `_http()`: a 301 is not followed, a 200 body is returned, the body cap holds, a 500 is returned with its body.
  - The generator uses + − × ÷ only, so the cases digest is platform-independent.
- `mutate_p009.py`: 43/43 mutants caught (30 of `p009.py`, 13 of `capture_009.py`): 40 by failed checks, 3 by a harness error. Each p009 mutant runs the worlds in groups until a check fails.
- Fixtures exercise the rules, not power: no synthetic result says anything about real SOL carry.

## 11. What a result means
- **NOT SUPPORTED or INCOMPLETE.** Reported with every number, and nothing in 009 is retuned. That includes the margin target and band, the costs, the hurdle, the windows, the venue rule and the thresholds.
- **PROVISIONALLY SUPPORTED.** This is the strongest possible outcome here. It is a measured premium net of modelled frictions, and it still needs, before any capital:
  - live checks on the US venue in the operator's account: eligibility in the operator's state, actual fees, margin requirements, funding and fills;
  - a separately frozen, genuinely unused later window (for example 2026-11-01 .. 2027-04-30) on the US venue.
- **Not modelled:** venue-specific margin rules, auto-deleveraging, funding caps, withdrawal delays, a JitoSOL market discount beyond the leg cost, smart-contract, custody and counterparty risk.
- **Not alpha.** It is compensation for bearing those risks.

## 12. Files
| File | sha256 |
|---|---|
| `p009.py` | `74d87724857da173a292950ef0be8296a357fa2e4446372e6325f1afbf053a6a` |
| `capture_009.py` | `7ed90a3fdc21f83d59a5418b8987e9ab02397919e769e281b2d57a72de639da2` |
| `capture-plan-009.json` | `57c35766a12fd552133b04c888e4a5e5156a1939b0baeb04ac54345136033f04` |
| `protocol-009-inputs.json` | `abf43ccadbf47abc9c8d56d437f3fc106c00b0ea803a9b8dc2b6e07152196a86` |
| `test_p009.py` | `d4ad80a3c9f107927875ca9c019e7bf8b805670618c7c4b8628cc7856d329b60` |
| `mutate_p009.py` | `6b75fb0ce18ce5851bd0d03400b79ddf64873ec5acc65a563c14279064ce689d` |
| `synthetic-tests-009-001.json` | `9391f449c750e17cb59b12b1f028576e0de06f7365b73a4e67f4fa39acea26fd` |
| `mutation-sensitivity-009-001.json` | `d5b5db4fd260a755b8a3b1680b05c31dcca81e0cb08a4ea461fd490dcec64b24` |

`protocol-009.frozen.json` records these hashes, and `protocol-009.sha256` lists every file of this folder, including this document.

