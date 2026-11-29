# Addendum 004a — qualifications (decision unchanged)

Written 2026-11-15 after an independent replay (177 trades, 51 months, 0 mismatches; $1,000 → $853.53). Protocol 004, its gates and its decision are unchanged.

## Decision preserved
NOT SUPPORTED, 3 of 8 gates. Second chronological half −45.95 bps net per trade; without the 5 best trades −33.03 bps; month-block 95% CI of the mean [−95.15, +135.97] bps; increment over the recent-drop baseline +10.68 bps, CI [−130.65, +155.22]; $1,000 all-in cash account ends at $853.53 with a −70.99% worst drawdown.

## Mechanism qualification
`count_long_short_ratio` is Binance's ratio of the number of accounts net long to the number net short. It counts accounts. It does not measure net notional exposure, leverage, whether the accounts are retail, or whether shorts were forced to cover. The protocol's "crowded shorts covering" story is therefore an interpretation the data cannot confirm. What was tested is only the 48-hour SOL return after an extreme account-count imbalance.

## Baseline B1 mismatch (descriptive only)
Protocol 004 says baselines are "non-overlapping on their own", but defines B1 as "every window hour". The implementation computed B1 over 42,259 overlapping 48-hour windows (−2.86 bps net). That figure is a descriptive average of overlapping windows, not a non-overlapping baseline. No gate uses B1, so no gate or decision changes.

## Other limits
- The cash ledger applies proportional costs, reinvests all cash and forbids borrowing. Real fees, fills, account eligibility and losses inside a holding period are not verified.
- The test reused history already seen in leads 1–3. It is retrospective, not a holdout. Archive timestamps are not proof of when values were published.
- The 10 bps base cost came from one 6-minute snapshot of books and quotes (`execution-routes-001.md`). That is not a distribution of costs, and not a stress-cost distribution.
- A negative round trip computed from two sequential quotes is not an executable, atomic arbitrage.

## Wording correction for lead-ranking-003
RAY fee accrual and LST discount dynamics were not tested there. Missing free history is a data gate, not evidence against either mechanism.
