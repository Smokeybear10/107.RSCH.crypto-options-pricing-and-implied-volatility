# 008 on real data, run 001: the 008-M v1.4 capture and the 008-O v1.2 outcome

**Decision under the frozen 008-O v1.2 rule: INCOMPLETE (minimum event count not met).** No edge is claimed. INCOMPLETE is not SUPPORTED. The 008-M v1.4 stage is final for this capture (pre-pull rule R1): no re-pull, no re-validation and no retune.

Written 2026-11-26T03:29:42 UTC by the interactive session after pre-pull rules R8 steps 1-5. Every number below is copied by code from `results.json` and the files it names. Paths are relative to `$HOME/sol-research-staging-20261115/data`. The operator is named by role.

## Chain of custody
- **Pull (R8 step 1).** The operator ran the frozen `protocol-008M-v1.4/run_008m_v14.py` natively on the Mac (list `protocol-008M-v1.4.sha256` = `2f35c2d3ed06f107c2f7015f3a2305982bce1bea0bf2d726e140000d261f9800`). The User-Agent was read with `read -r` and exported, never typed inline (R4). The run was not interrupted (R5).
  - phase1: {"bytes": 65423, "elapsed_s": 1.968191, "no_retry": true, "reads": 2, "reason": "COMPLETED", "tool": "capture-008m-1.3"}
  - phase2: {"bytes": 571655, "elapsed_s": 7.322115, "no_retry": true, "reads": 7, "reason": "COMPLETED", "tool": "capture-008m-1.3"}
  - Phase-2 plan status: `PHASE2_PLAN_READY`, results_canonical_sha256 `b997de74b616ecb6994699e3bbe2c47b00733a9e590836d99f3701db977bcf94`.
  - Metadata: `METADATA_ACCEPTED_ASSUMED_LAG_SCREEN_ONLY`, results_canonical_sha256 `1cb589bf7b69c1e44156243ad4e79e2f4fcde09f71da48452df375b8a59bfb84`, stopped_at `metadata`.
- **Pin (R6).** Capture record `protocol-008M-v1.4/capture-record-008M.json` sha256 `445891880989ab1c97b61183a29f82f941f5abe7f415242e376504460bf40ae1`, printed by the runner, pasted into the chat by the operator and written to `autopilot/runs.ndjson`. The file matches. Record: protocol `008M v1.4`, tools {"capture_008m.py": "2758a57bbc94d32d0991fa7241b77ceee5568e3ba710ac49a95a5292b74bd23e", "p008m.py": "a77716f6ee404eeed70eca7469f2ee83d6be3aca176dbf9074e3ed390440879a", "run_008m_v14.py": "ee850132e5f437cbdd6f3080cb14a27ea132c3bf8601960dc0ca3207ef18ad4c"}.
- **R2 co-filing check.** `N1_NOT_APPLICABLE` (version `check-cofiled-008m-1.0`): 7 fetched CIKs, 81 accession rows, 0 listed rows. Output `protocol-008M-v1.4/check-cofiled-008M-001.json` sha256 `fabc86b5a26cdee2b68df021d65ab7b6ffa8a7d9598603bb1ea77e55a46b4567`; pre-pull list `9fdbd74c76fea367aa24a92e8d80f4d1007c331aa064927052cf71f161c6ccb5`.
- **R3.** Not applicable: the stage was accepted.
- **R4 privacy scan.** The e-mail local part, its domain and each name word, case-insensitive, over the run directories, the output directories, the capture record and the R2 output: 0 hits in 19 files, and 0 hits in any `headers` field of `receipts.ndjson`.
- **008-O v1.2 (R8 step 5).** Frozen list `protocol-008O-v1.2.sha256` = `197b74521290810e2fde27183d67f18a4ef97fc47e1698d1d3ba9b880260646c`. Two runs of `p008o.py` on the Mac Linux VM (CPython 3.10.12 aarch64), into `sol-treasury-raise-flow-20261115/outcome-008O-v1.2-001/run-1` and `run-2`. Every output file is byte-identical except `run-info.json` (wall clock). results_canonical_sha256 `1c32f98b5a5004a884f521734be1a71b9ba50993f8b9374cb92642cf0535bed9`. `results.json` quotes the pinned capture record (gates.B.event_counts.capture_record.sha256).

## Decision criteria (C1 is checked first)
| criterion | value | rule | this run |
|---|---|---|---|
| C1_minimum_events | False | scheduled trades >= 15, companies >= 5, entry months >= 6 | 5 trades, 5 companies, 4 months |
| C2_incremental_excess | False | mean excess e > 0 and its 95% CI low > 0 | mean +7.60%, CI low -6.18% |
| C3_economic_S1 | False | mean net return at 10 bps/side > 0 and its CI low > 0 | mean +9.94%, CI low -4.54% |
| C4_beats_drift | True | mean raw 14-day r > max(0, drift) | r +10.16%, drift -0.70% |
| C5_beats_asof_same_issuer_comparator | False | primary minus comparator > 0 and its CI low > 0 | difference +11.34%, CI low -2.28% |
| C6_both_halves | False | each half >= 5 trades and mean e > 0 in both | n 2 / 3, mean e +10.63% / +5.57% |
| C7_delayed_entry_net_S1 | True | entry one day later: mean net at 10 bps/side > 0 | +10.98% |
| C8_not_top3_driven | False | mean e without the 3 largest trades > 0 | -3.75% |
| C9_not_one_issuer | False | without the top issuer (>= 5 trades left): mean e > 0 and CI low > 0 | mean n/a (top issuer 0001805526, 1 trade) |

Resolution flags: {"benchmark": true, "comparator": true, "delay": true, "drift": true, "primary": true}. Attrition: {"delayed_unresolved": 0, "delayed_unresolved_list": [], "forecast_undefined": 0, "forecast_undefined_list": [], "primary_unresolved": 0, "primary_unresolved_list": [], "scheduled": 5}.

## Events
- Resolved primary decision days in the evaluation window (2025-01-02 to 2026-10-30): 8, from 2025-04-08 to 2025-09-16: 2025-04-08, 2025-06-03, 2025-08-05, 2025-08-26, 2025-09-03, 2025-09-09, 2025-09-12, 2025-09-16.
- Non-overlapping 14-day holds leave 5 scheduled trades (2.738006 a year) over 667 evaluation decision days.
- Counts and denominators, as `results.json` reports them (gates.B.event_counts without the record):
```json
{
 "comparator_candidates": 21,
 "excluded": {
  "comparator_other_issuer_untimed": 5,
  "comparator_same_issuer_not_eligible": {
   "INELIGIBLE_NO_EARLIER_RESOLVED_PRIMARY": 2,
   "UNRESOLVED_AVAILABILITY": 39
  },
  "primary_not_traded_by_availability": {
   "UNRESOLVED_TIMEZONE_READING_DEPENDENT": 6
  }
 },
 "metadata_counts": {
  "availability_by_role": {
   "COMPARATOR_NO_EARLIER_PRIMARY_UNTIMED": {
    "NOT_TIMED_OUT_OF_PHASE2_SCOPE": 5
   },
   "COMPARATOR_SAME_ISSUER_CANDIDATE": {
    "REGULAR_WINDOW_READING_ROBUST_ASSUMED_LAG": 23,
    "UNRESOLVED_TIMEZONE_READING_DEPENDENT": 39
   },
   "PRIMARY_PROXY_3_02": {
    "REGULAR_WINDOW_READING_ROBUST_ASSUMED_LAG": 8,
    "UNRESOLVED_TIMEZONE_READING_DEPENDENT": 6
   }
  },
  "comparator_asof": {
   "ELIGIBLE_ASOF": 21,
   "INELIGIBLE_NO_EARLIER_RESOLVED_PRIMARY": 2,
   "UNRESOLVED_AVAILABILITY": 39
  },
  "resolved_primary_accessions": 8,
  "resolved_primary_decision_days": 8,
  "resolved_primary_issuers_min_cik": 6
 },
 "metadata_denominators": {
  "COMPARATOR_NO_EARLIER_PRIMARY_UNTIMED": {
   "acceptance_parseable": {
    "": 5
   },
   "accessions": 5,
   "availability": {
    "NOT_TIMED_OUT_OF_PHASE2_SCOPE": 5
   },
   "issuers_min_cik": 5,
   "public_availability": {
    "UNKNOWN": 5
   },
   "sources_consistent": {
    "": 5
   },
   "submissions": {
    "UNTIMED": 5
   },
   "timing_basis": {
    "": 5
   }
  },
  "COMPARATOR_SAME_ISSUER_CANDIDATE": {
   "acceptance_parseable": {
    "1": 62
   },
   "accessions": 62,
   "asof_comparator": {
    "ELIGIBLE_ASOF": 21,
    "INELIGIBLE_NO_EARLIER_RESOLVED_PRIMARY": 2,
    "UNRESOLVED_AVAILABILITY": 39
   },
   "availability": {
    "REGULAR_WINDOW_READING_ROBUST_ASSUMED_LAG": 23,
    "UNRESOLVED_TIMEZONE_READING_DEPENDENT": 39
   },
   "issuers_min_cik": 6,
   "public_availability": {
    "ASSUMED_LAG_UNVERIFIED": 23,
    "UNKNOWN": 39
   },
   "sources_consistent": {
    "1": 62
   },
   "submissions": {
    "FOUND": 62
   },
   "timing_basis": {
    "READING_DEPENDENT": 39,
    "READING_ROBUST": 23
   }
  },
  "PRIMARY_PROXY_3_02": {
   "acceptance_parseable": {
    "1": 14
   },
   "accessions": 14,
   "availability": {
    "REGULAR_WINDOW_READING_ROBUST_ASSUMED_LAG": 8,
    "UNRESOLVED_TIMEZONE_READING_DEPENDENT": 6
   },
   "decision_days": 8,
   "financing": {
    "UNVERIFIED": 14
   },
   "issuers_min_cik": 7,
   "public_availability": {
    "ASSUMED_LAG_UNVERIFIED": 8,
    "UNKNOWN": 6
   },
   "sources_consistent": {
    "1": 14
   },
   "submissions": {
    "FOUND": 14
   },
   "timing_basis": {
    "READING_DEPENDENT": 6,
    "READING_ROBUST": 8
   }
  },
  "accessions_in_window": 81,
  "efts_documents": 104,
  "excluded_other_form_documents": 1,
  "excluded_outside_window_documents": 0
 },
 "metadata_results_canonical_sha256": "1cb589bf7b69c1e44156243ad4e79e2f4fcde09f71da48452df375b8a59bfb84",
 "metadata_status": "METADATA_ACCEPTED_ASSUMED_LAG_SCREEN_ONLY",
 "primary_candidates": 8,
 "primary_issuers": 6
}
```

## Statistics (14-day SOL returns from the decision close; e = r minus the expanding-OLS momentum forecast)
Headline: mean r +10.16% (sd +12.31%); mean e +7.60%, month-bootstrap 95% CI -6.18% to +27.44%; mean net S1 +9.94%, CI -4.54% to +28.00%; primary minus comparator +11.34%, CI -2.28% to +27.34%; drift -0.70% over 667 labelled days; mean e without the top 3 trades -3.75%; break-even cost +4.72% per side.

All statistics (rounded to 6 decimals; exact values in `results.json`):
```json
{
 "attrition": {
  "delayed_unresolved": 0,
  "delayed_unresolved_list": [],
  "forecast_undefined": 0,
  "forecast_undefined_list": [],
  "primary_unresolved": 0,
  "primary_unresolved_list": [],
  "scheduled": 5
 },
 "breakeven_cost_per_side": 0.047219,
 "ci_e": {
  "dropped_no_trade": 105,
  "hi95": 0.274431,
  "kept": 9895,
  "lo95": -0.061833
 },
 "ci_e_without_top_issuer": {
  "hi95": null,
  "lo95": null
 },
 "ci_minus_comparator": {
  "dropped_missing_side": 106,
  "hi95": 0.273445,
  "kept": 9894,
  "lo95": -0.022801
 },
 "ci_net_S1": {
  "dropped_no_trade": 105,
  "hi95": 0.27996,
  "kept": 9895,
  "lo95": -0.045382
 },
 "ci_r": {
  "dropped_no_trade": 105,
  "hi95": 0.282523,
  "kept": 9895,
  "lo95": -0.04347
 },
 "comparator": {
  "mean_e": -0.040885,
  "mean_r": -0.011846,
  "n_scheduled": 10,
  "rule": "008-M v1.4 ELIGIBLE_ASOF same-issuer non-3.02 phrase-matched 8-Ks deciding on days with no resolved primary decision in the preceding 14 days (that day included); C5 needs >= 10 scheduled, all resolved; cannot separate attention from capital; no unresolved primary (reading-dependent, adjusted, late, outside hours, missing, outside coverage, not found, not fetched, conflict) blocks a comparator day, and a comparator hold can overlap later primaries; C5 compares raw 14-day r",
  "signal_days_eval": 20,
  "unresolved": []
 },
 "cost_grid_mean_net": {
  "0": 0.101575,
  "10": 0.099373,
  "100": 0.079654,
  "20": 0.097174,
  "40": 0.09278,
  "5": 0.100474,
  "62": 0.087958
 },
 "delay_mean_net_S1": 0.10979,
 "delay_mean_r": 0.112013,
 "drift": {
  "feature_valid_eval_days": 667,
  "labelled_days": 667,
  "mean_r": -0.007025,
  "rule": "mean 14-day r over labelled feature-valid evaluation days if >= 99% are labelled",
  "unlabelled_days": 0
 },
 "eval_decision_days": 667,
 "events_note": "non-overlapping scheduled trades; not proven independent (filings cluster in time and by issuer)",
 "mean_e": 0.075961,
 "mean_e_half1": 0.106299,
 "mean_e_half2": 0.055736,
 "mean_e_without_top3": -0.037508,
 "mean_e_without_top_issuer": null,
 "mean_net_S1": 0.099373,
 "mean_net_S3": 0.087958,
 "mean_r": 0.101575,
 "minus_comparator": 0.113421,
 "n_companies": 5,
 "n_entry_months": 4,
 "n_half1": 2,
 "n_half2": 3,
 "n_scheduled": 5,
 "scheduled_per_year": 2.738006,
 "sd_r": 0.123123,
 "signal_days_eval": 8,
 "top_issuer_cik": "0001805526",
 "top_issuer_trades": 1
}
```
Benchmark and bootstrap:
```json
{
 "benchmark": {
  "beta_first": [
   0.037642,
   0.182641,
   -0.028171
  ],
  "beta_last": [
   0.021313,
   0.143839,
   -0.024023
  ],
  "eval_days_undefined_by_reason": {
   "insufficient_history": 0,
   "not_feature_valid": 0,
   "singular": 0
  },
  "eval_days_with_yhat": 667,
  "label": "14-day SOL return",
  "min_rows": 300,
  "pivot_rel_tol": 0.0,
  "refit": "every evaluation decision, rows j <= T-15",
  "regressors": [
   "const",
   "sol_mom7",
   "btc_mom7"
  ],
  "rows_first_eval": 955,
  "rows_last_eval": 1621
 },
 "bootstrap": {
  "interval": "sorted[floor(q*(R-1)+0.5)], q = 0.025, 0.975",
  "limitation": "clusters are calendar months; dependence across months and issuers is not captured",
  "months": [
   "2025-01",
   "2025-02",
   "2025-03",
   "2025-04",
   "2025-05",
   "2025-06",
   "2025-07",
   "2025-08",
   "2025-09",
   "2025-10",
   "2025-11",
   "2025-12",
   "2026-01",
   "2026-02",
   "2026-03",
   "2026-04",
   "2026-05",
   "2026-06",
   "2026-07",
   "2026-08",
   "2026-09",
   "2026-10"
  ],
  "prng": "mulberry32",
  "reps": 10000,
  "same_draws_every_statistic": true,
  "seed": 8008,
  "unit": "calendar month of the decision day"
 }
}
```

## Trades
| strategy | decision day | issuer CIK | r14 | forecast | e | r14, entry one day later |
|---|---|---|---|---|---|---|
| primary | 2025-04-08 | 0001805526 | +28.25% | +0.81% | +27.44% | +41.43% |
| primary | 2025-06-03 | 0002022308 | -4.35% | +1.84% | -6.18% | -4.69% |
| primary | 2025-08-05 | 0001621221 | +9.31% | +2.19% | +7.12% | +9.49% |
| primary | 2025-08-26 | 0001737995 | +14.44% | +3.53% | +10.92% | +10.58% |
| primary | 2025-09-09 | 0000038264 | +3.12% | +4.44% | -1.32% | -0.81% |
| comparator | 2025-07-09 | 0001805526 | +34.69% | +3.51% | +31.18% | +22.50% |
| comparator | 2025-07-23 | 0002022308 | -20.38% | +7.04% | -27.42% | -12.13% |
| comparator | 2025-09-30 | 0001610853 | -0.92% | +2.93% | -3.85% | -1.70% |
| comparator | 2025-11-14 | 0001805526 | -1.58% | +2.17% | -3.75% | -2.34% |
| comparator | 2026-03-20 | 0000038264 | -11.40% | +2.56% | -13.96% | -10.87% |
| comparator | 2026-06-02 | 0001737995 | -8.42% | +1.44% | -9.85% | -1.93% |
| comparator | 2026-06-17 | 0000038264 | +0.30% | +3.78% | -3.48% | +6.99% |
| comparator | 2026-09-09 | 0001805526 | +14.50% | +2.66% | +11.85% | +14.01% |
| comparator | 2026-09-29 | 0001805526 | -12.88% | +2.29% | -15.17% | -9.73% |
| comparator | 2026-10-14 | 0001805526 | -5.77% | +0.67% | -6.44% | -2.41% |

## Finite-cash replay ($1,000 and $10,000 accounts)
S0 no cost; S1 10 bps per side; S2 Kraken taker tier by traded volume plus 2.1 bps book; S3 62 bps per side. Five round trips are not evidence; this replay only shows what the frozen schedule would have done.

| set | cost | $1k final | $1k return | $1k max drawdown (daily marks) | $10k final | $10k return | round trips | mean cost per side, bps ($1k / $10k) | exposure |
|---|---|---|---|---|---|---|---|---|---|
| primary | S0 | 1582.68 | +58.27% | -11.51% | 15826.83 | +58.27% | 5 | 0.0 / 0.0 | 0.1028 |
| primary | S1 | 1566.93 | +56.69% | -11.53% | 15669.27 | +56.69% | 5 | 10.0 / 10.0 | 0.1028 |
| primary | S2_kraken_dynamic | 1466.28 | +46.63% | -13.52% | 15025.55 | +50.26% | 5 | 76.1 / 51.8 | 0.1028 |
| primary | S3 | 1487.25 | +48.72% | -12.81% | 14872.49 | +48.72% | 5 | 62.0 / 62.0 | 0.1028 |
| primary_delay | S0 | 1618.91 | +61.89% | -14.01% | 16189.10 | +61.89% | 5 | 0.0 / 0.0 | 0.1028 |
| primary_delay | S1 | 1602.79 | +60.28% | -14.10% | 16027.93 | +60.28% | 5 | 10.0 / 10.0 | 0.1028 |
| primary_delay | S2_kraken_dynamic | 1502.86 | +50.29% | -14.55% | 15374.11 | +53.74% | 5 | 74.1 / 51.5 | 0.1028 |
| primary_delay | S3 | 1521.29 | +52.13% | -14.55% | 15212.92 | +52.13% | 5 | 62.0 / 62.0 | 0.1028 |
| comparator | S0 | 800.10 | -19.99% | -47.14% | 8001.00 | -19.99% | 10 | 0.0 / 0.0 | 0.2056 |
| comparator | S1 | 784.25 | -21.58% | -47.56% | 7842.49 | -21.58% | 10 | 10.0 / 10.0 | 0.2056 |
| comparator | S2_kraken_dynamic | 679.85 | -32.01% | -50.41% | 7170.89 | -28.29% | 10 | 81.1 / 54.6 | 0.2056 |
| comparator | S3 | 706.52 | -29.35% | -49.71% | 7065.20 | -29.35% | 10 | 62.0 / 62.0 | 0.2056 |
| buyhold | S0 | 416.10 | -58.39% | -75.79% | 4160.96 | -58.39% | 1 | 0.0 / 0.0 | 0.9985 |
| buyhold | S1 | 415.26 | -58.47% | -75.79% | 4152.65 | -58.47% | 1 | 10.0 / 10.0 | 0.9985 |
| buyhold | S2_kraken_dynamic | 409.29 | -59.07% | -75.79% | 4092.92 | -59.07% | 1 | 82.1 / 82.1 | 0.9985 |
| buyhold | S3 | 410.95 | -58.90% | -75.79% | 4109.53 | -58.90% | 1 | 62.0 / 62.0 | 0.9985 |

Cost grid, final value of $1,000 (bps per side -> USD):
```json
{
 "buyhold": {
  "0": 416.096415,
  "10": 415.264638,
  "100": 407.816096,
  "20": 414.433694,
  "40": 412.774301,
  "5": 415.680423,
  "62": 410.952814
 },
 "comparator": {
  "0": 800.100296,
  "10": 784.2494,
  "100": 654.407583,
  "20": 768.697125,
  "40": 738.467181,
  "5": 792.137184,
  "62": 706.519705
 },
 "primary": {
  "0": 1582.682713,
  "10": 1566.926917,
  "100": 1431.349876,
  "20": 1551.312427,
  "40": 1520.502865,
  "5": 1574.787081,
  "62": 1487.249333
 },
 "primary_delay": {
  "0": 1618.909852,
  "10": 1602.79341,
  "100": 1464.113051,
  "20": 1586.82151,
  "40": 1555.306726,
  "5": 1610.833491,
  "62": 1521.29203
 }
}
```
Gates:
```json
{
 "A": {
  "A1_evidence": {
   "pass": true,
   "problems": []
  },
  "A2_metadata_008M": {
   "pass": true,
   "problems": []
  },
  "A3_sol_capture": {
   "pass": true,
   "problems": []
  },
  "A4_btc_capture": {
   "pass": true,
   "problems": []
  },
  "pass": true
 },
 "B": {
  "B0_metadata_reproduced_and_accepted": {
   "data_gate": [],
   "n_problems": 0,
   "pass": true,
   "problems": []
  },
  "B1_schema_parse": {
   "btc_included_days": 1659,
   "n_problems": 0,
   "pass": true,
   "problems": [],
   "sol_hours": 43427,
   "sol_rows": 43427
  },
  "B6_sol_fix_coverage": {
   "days": 1659,
   "entry_fix_days": 1659,
   "feature_fix_days": 1659,
   "pass": true
  },
  "B7_btc_close_coverage": {
   "days": 1659,
   "days_with_close": 1659,
   "pass": true
  }
 },
 "C": {
  "C_eval_valid": {
   "days": 667,
   "pass": true,
   "valid": 667
  }
 }
}
```

## Corrections quoted with this result (pre-pull rule R7)

> ## R7. Corrections to quote with any 008-O result
> The review found these frozen statements untrue as written. Any 008-O report quotes these corrections next to `results.json`:
> 
> - **008-M v1.4 md §3a condition 4, and 008-O v1.2 `QUALIFICATION`** ("can only fail closed"; "a primary outside its own coverage is never traded and blocks no comparator day"): false when an accession carries two or more fetched CIKs. R2 decides whether this capture is affected.
> - **008-M v1.4 md §3c** ("If that is false, the stage gates"): not for exempt rows, and not once the disagreeing copy is outside a body's coverage.
> - **008-M v1.4 md §5:**
>   - the capture record is not written after Ctrl-C or a signal;
>   - encoded or cut echoes of the User-Agent, and the headers of failed responses, can reach disk;
>   - `received_bytes` is 0 after a privacy stop;
>   - spaced brackets are accepted in the User-Agent;
>   - exit 1 also follows an accepted stage without a resolved primary;
>   - exit 2 does not show whether a record was written.
> - **008-M v1.4 md §7:** one v1.3 check was renamed and now expects the v1.4 plan name.
> - **008-O v1.2 md** (fixtures): the replay recomputes everything from the momentum features onward, but takes the features themselves from the outputs (review N7).

How they bear on this capture: R2 gave `N1_NOT_APPLICABLE` (no accession row carries two or more of the 7 fetched CIKs), so the false "can only fail closed" statement does not reach this result. No privacy stop occurred, the run was not interrupted and the capture record was written. The R4 scan found no echo of the User-Agent.

## What the frozen rules say next
- C1 is checked first, so the decision is INCOMPLETE. C2, C3, C5, C6, C8 and C9 are also false (C4 and C7 true): had C1 been met, the frozen rule would give NOT SUPPORTED. The 95% intervals for e, for the net S1 return and for primary minus comparator all include zero, and without the 3 largest trades the mean excess is -3.75%.
- The 8 resolved primaries decided between 2025-04-08 and 2025-09-16; none decided after that inside the window. At 2.74 scheduled trades a year, reaching 15 would take years, this project runs no forward collector, and any later window must be separately frozen and genuinely unused.
- 008 therefore ends as INCOMPLETE for this capture. Nothing in it may be retuned: not admitting the 6 reading-dependent primaries, nor changing the hold, the timing reading, the window, the comparator rule or the thresholds.
- Next under `autopilot/WORKFLOW.md`: one economically distinct Solana mechanism, pre-registered with fixtures under the same rules.
