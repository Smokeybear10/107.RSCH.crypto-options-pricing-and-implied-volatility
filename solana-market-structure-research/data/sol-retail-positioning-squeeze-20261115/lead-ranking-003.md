# Lead ranking 003 (after leads 1–3 failed)

## Suggested candidates, checked first and rejected for missing history (not tested)

- **RAY fee accrual and inventories → protocol conversion demand 30–180 minutes ahead.** Pool-level protocol-fee accrual is account state, and no approved no-cost route has its history. PublicNode serves current state, and its signature index for the CLMM collector `projjosVCPQH49d5em7VYS7fJZzaqKixqKtus7yk416` covered only about 11.5 hours in two 1,000-signature pages (about 170 transactions an hour). Helius has the history, but its billing tier is unverified, so it is out of bounds. The earlier study (research-sources `ray_protocol_buyback`) also found collection-to-purchase delays of 2–10 seconds (0 of 24 at least 30 seconds) and small purchases (median 3.85 RAY). Without past pool-fee state there is no historical 30–180-minute forecast to test, and a forward capture would need days. Nothing was fabricated.
- **LST discount dynamics conditional on reserve coverage, time-to-epoch and net sales.** GeckoTerminal's free API lists JitoSOL/SOL pools, but hourly OHLCV before 2025 returned HTTP 401. Jito's public stats API gives daily aggregates (such as MEV rewards), not reserve coverage or signed flows. Stake-pool reserve balances are current state only. No reachable source has historical net LST sales. Time-to-epoch alone would reduce to an epoch-timing effect, which is excluded. Not tested.

## Three feasible, mechanism-led hypotheses, ranked

| Rank | Hypothesis | Who pays | Data (no cost) | Main risk |
|---|---|---|---|---|
| 1 | **Retail positioning squeeze**: when Binance SOLUSDT's global account long/short ratio is extremely low against its own trailing 30 days (accounts crowded short), SOL rises over the next 48 h | Crowded perp shorts covering (squeezes, forced buy-backs, funding pressure) | Binance daily metrics already downloaded and checksum-verified for lead 3: `count_long_short_ratio` is present in all 1,796 files; 5,790 rows are empty (mostly Jan 2022) | A popular sentiment gauge may be priced in; it may just mirror recent drops or low funding (both are explicit baselines) |
| 2 | US-flow premium: Coinbase SOL-USD versus Binance SOLUSDT (USDT-adjusted) predicts SOL returns | Impatient US buyers facing cross-venue frictions | Binance spot archive and Coinbase USDT-USD | Sign ambiguous ahead of time (persistence or reversion) |
| 3 | On-chain fee and MEV revenue surges (Trillium per epoch) predict next-epoch SOL returns | Speculative on-chain demand buying SOL for fees | Trillium epoch API | Weak payer story; possibly already priced |

Selected: hypothesis 1, as protocol 004. It differs from lead 3, which used open-interest change in crash hours with a 12 h hold. This one uses the level of the position-count imbalance with a 48 h hold, and it has to beat a recent-drop baseline by an economically meaningful margin.

Prior exposure: the metrics files were downloaded for lead 3, but only open interest was analysed. Before freezing, the long/short column was checked for presence and emptiness only (no outcomes). Coinbase prices and Binance funding were used in leads 1–3. So this is a retrospective test, not a holdout.
