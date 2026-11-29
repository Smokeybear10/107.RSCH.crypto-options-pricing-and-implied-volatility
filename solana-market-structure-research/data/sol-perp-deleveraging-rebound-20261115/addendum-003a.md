# Addendum 003a — corrections to results-003 (decision unchanged: NOT SUPPORTED)

- **The failure is not only about fees.** At zero cost the mean is +35.95 bps per trade, with a month-block 95% interval of [−29.97, +100.08] bps. Without the 5 best trades the gross mean is −3.96 bps. The open-interest increment over the price-only rule (+18.80 bps gross) is not established. `results-003.md` overstated fees as the reason; this addendum corrects that.
- **Fixed-notional P&L is not a cash account.** Replayed with real cash, using the same trades and no rule changes (`addendum_003a.py`, output `addendum-003a-output.json`):
  - A $1,000 account trading a fixed $1,000 cannot make even the first entry ($1,000 plus the 0.40% fee is more than its cash). The same holds for $10,000 trading $10,000. The fixed-notional totals in results-003 implicitly assumed top-ups.
  - A $10,000 account trading a fixed $1,000 (cash never binds) takes all 157 entries and ends at $9,306.23 (−6.94%; worst drawdown −$867.73).
  - Investing all available cash each time: $1,000 → $409.66 at 40 bps per side (−59.03%). At zero cost, $1,000 → $1,438.47, a result driven by a few large trades (see the first point).
- A cheaper execution route (see `../sol-execution-routes-20261115/execution-routes-001.md`) does not rescue protocol 003. Its gross-level evidence fails, and its frozen gates stay as they were.
