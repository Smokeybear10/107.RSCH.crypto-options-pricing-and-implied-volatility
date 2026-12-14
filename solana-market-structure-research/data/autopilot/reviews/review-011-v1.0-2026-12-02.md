**Verdict: REPAIR REQUIRED**

# Review of protocol 011 v1.0 (JitoSOL DEX gap), frozen 2026-12-02T17:28:54Z

Independent and adversarial. Frozen list sha256 `cdb98d78e55decff4e5f6c19c223e47951afb8a471c9d8f4869977a75991f983`. No market data was requested or looked up. Every demonstration uses synthetic worlds through the protocol's own fake HTTP layer, or a server on 127.0.0.1. Scripts and logs are in `demos/` beside this file.

The trading rules, criteria, decision rule and custody gate do what the document says. F1 to F4 of the candidate 1 review are repaired as they were stated. The repair is needed because gate B still fails open in two ways, and each turns a world with **zero true gap** into SUPPORTED with every gate passing:
- **F1 (new).** Nothing checks the level of the fair value. The gate tolerates a 2% error while the effect under test is 0.25%.
- **F2 (new).** An hour in which one used pool trades alone takes its price from that pool, with no limit on how many such hours set trades.

F3 is a deadline the document says is enforced and is not. Nothing has been captured, so a new version costs only a re-freeze, but the 2026-12-10 deadline applies to it too.

I have no evidence that Kobe is wrong or that these pools have wrong lone hours. The findings are about what the gates would let through.

## 1. Reproduction

| Item | Result |
|---|---|
| Frozen list | Its sha256 equals the pin. All 14 listed files match, as do the hashes in `protocol-011.frozen.json` and §13. |
| CPython 3.13.5 | 1009 checks, 0 failed, 54 worlds, cases digest `8dd29d5f08fc1b5befdc5193666497c4aa5348b75b6cec378adcf80c06af4e5a` |
| CPython 3.12.14 | 1009 checks, 0 failed, same digest |
| CPython 3.11.16 | 1009 checks, 0 failed, same digest |
| Frozen digest | All three equal it, and the `cases` objects are equal, not only their digest. |
| Mutation record | 103 of 103 caught, no survivors. Its input hashes equal the frozen files. I did not re-run all 103; see §2 (F4) for the ones I did. |
| Plan | `capture-plan-011.json` equals `make_plan(inputs pools)`, 24 requests. |

## 2. The earlier findings F1 to F4

| Earlier finding | Status | How I checked |
|---|---|---|
| **F1.** One wrong or thin pool gives SUPPORTED | **Repaired as stated.** A residual channel remains: F2 below. | `demo_f1_f2.py`. Inverted thin pool: unused, NOT SUPPORTED. Thin pool 3% under, and 30% active and 3% under in bursts: INCOMPLETE. 60% active and 3% under in bursts, with pool 1 always trading: NOT SUPPORTED. Always active and inverted: INCOMPLETE. |
| **F2.** One-sided prints in fee pools | **Repaired.** | Same script. 40 one-sided episodes of 8 h at the 5 bp cap and at 1 bp, both legs: no SUPPORTED. The frozen pools all charge 1 bp, so a print is at most about 2 bp off. |
| **F3.** Pool probe outside the frozen set | **Repaired.** | Both probes and both records are in the list. P2 states its endpoint and order. Its candle requests returned 2026-06-14 21:00 to 23:00 and 2026-11-14 00:00 to 02:00 only, with 0 candles inside the window. P3 requested no candle. |
| **F4.** Capture paths never executed | **Repaired.** | The fixtures now run the real `_http` and `_preflight` on loopback, every cap, the retry budget and a SIGTERM. All 14 earlier survivors have a mutant in the frozen set. I re-ran those 14 and all were caught (`demo_f4_mutants.py`). |

## 3. Doc against code

I read `protocol-011.md` and `p011.py` line by line. These match:
- **Signals** (p011.py:517-522), inclusive, at t + 1 h, r_lo for D and r_hi for P.
- **Entry** (525-536): first priced hour in [t+1, t+6], before T1, committed. A missed signal does not block.
- **Gains, lock, cooldown** (537-551): D next signal at or after e + 73 h, P at or after e + 24 h. The stress case re-costs the same trades.
- **Criteria** (590-607), annualization (580-587), bootstrap indices 250 and 9749, halves by entry hour, top-3 drop.
- **Decision precedence** (610-618).
- **Gate A** (278-365), every bullet of §7.
- **Gate B** (622-670), every bullet of §7.

Mismatches:
- §4, "A thin or bursty pool never sets a price", is false (F2).
- §3, "A later run fails closed", is false for about a week (F3).
- §3, "up to 3 retries after … a network error", does not hold for a body cut short of its Content-Length (F4).

**Look-ahead.** I found none that favours a result. D uses only snapshots dated at or before the hour. P uses a later snapshot, which is at or above the exact rate, so it raises the threshold and lowers every gain. "Used pools" is decided from the whole window, which an operator could not know, but it cannot pick a favourable price.

**Pool provenance** (`check_records.py`, which decodes the P3 bytes independently).
- From P2's raw fields, exactly three pools meet the token, date and reserve rules: `Hp53…`, `ERgp…`, `2uoK…`, in that order.
- The fee bytes give Orca `fee_rate` 100 / 1e6 (tick spacing 1 = fee tier 1, so not adaptive), Meteora DAMM v1 100 / 1,000,000, and Raydium `trade_fee_rate` 100 / 1e6 with the dynamic-fee bytes zero. Each is 0.01%.
- Discriminators and mints are right. Pools and fees equal `protocol-011-inputs.json` exactly.

**The change of fee source after P2** is disclosed fairly. It changed the outcome from "one pool, cannot run" to "three pools, can run", and §2 says so. The candidates are fixed by P2's other rules, none was rejected on fee, and no window price was known. I see no way it favours a positive result. Three pools are safer than two.

## 4. Findings

### F1 (High, fail-open gate). The level of the fair value is never checked

**Where.** p011.py:65 and 661 (`POOL_ORIENT_MAX = 0.02`), 628-630 (only a drop between snapshots is tested). protocol-011.md §7, "Orientation" and "Kobe".

**What.** Every signal and every gain is a DEX price divided by one Kobe ratio. The pools are checked against each other to 20 bp, but against Kobe only to 200 bp. θ is 25 bp. A constant error in Kobe, or a feed that stops moving, reads as a permanent gap, and the drop test cannot see either.

**Demonstration** (`demo_fair_value_level.py`, `demo_sensitivity.py`, `demo_level_threshold.py`). Closes follow the true ratio with no gap. Gates A and B pass in every row.

| Kobe answer | D | P |
|---|---|---|
| correct | NOT SUPPORTED | NOT SUPPORTED |
| 20 bp low | NOT SUPPORTED | **SUPPORTED**, n = 45 |
| 30 bp low | NOT SUPPORTED | **SUPPORTED**, n = 133, mean +0.186%, stress +12.0%/yr |
| 150 bp low | NOT SUPPORTED | **SUPPORTED**, n = 146 |
| 40 bp high | **SUPPORTED**, n = 50, mean +0.175%, stress +0.8%/yr | NOT SUPPORTED |
| stuck at one value | NOT SUPPORTED | **SUPPORTED**, n = 146, mean +0.72% |

**Plausibility.** Low to moderate. Kobe is Jito's own feed, and §2 says protocol 009 read it. But nothing in the frozen folder compares its level with the chain, and "None of these computed a discount". A ratio net of the 0.1% fee would be only 10 bp off; a wrong definition or a stalled feed would be more.

**Can it change a decision?** Yes: false SUPPORTED on either leg.

**Minimal repair.** Either one, or both:
1. **Level gate.** INCOMPLETE when |median over hours of (raw median / r_lo − 1)| > 10 bp. `demo_repair.py` shows it stops the rows at −20, ±40 bp and the stuck feed, and keeps the genuine-edge worlds SUPPORTED. My first draft used 20 bp and that is **too loose**: errors of 18 to 20 bp still give SUPPORTED. At 10 bp and below no P trade appeared in three seeds. These thresholds come from the fixtures' noise level, not from real data. The cost is that a real discount of more than 10 bp lasting over half the window becomes INCOMPLETE, which must be disclosed.
2. **Independent check.** Add one keyless read of the stake-pool account (total lamports and pool token supply) to the capture, and require it to agree with the bracketing Kobe snapshots within a few bp. It carries no DEX price. It validates the definition, though only at the capture date.

### F2 (Medium-High, fail-open gate; doc/code mismatch). A pool trading alone sets the price, and such hours count as covered

**Where.** p011.py:491-492 (`out[t] = cs[0]`), 643-646 (coverage counts any used pool). protocol-011.md §4, "With one: that price" and "A thin or bursty pool never sets a price".

**What.** The median of three and the less favourable of two protect against one wrong pool. With one pool trading there is no protection. The per-pool gates are medians over all its hours, so a pool that is right most of the time passes while wrong in bursts. The signal and the committed entry can both fall in the same lone burst.

**Demonstration** (`demo_f1_f2.py`, `demo_sensitivity.py`). True gap zero. Both gates pass in every row. In the first three, all pools are used, coverage is at least 0.998, orientation is about 3 bp and agreement about 0.4 bp. Pools 1 and 2 are silent while pool 3 is wrong.

| Lone wrong hours | Error | Result |
|---|---|---|
| 26 × 6 h (4.3% of hours) | 3% under | **D SUPPORTED**, n = 26 |
| 26 × 2 h (1.4%) | 3% under | **D SUPPORTED**, n = 26 |
| 16 × 2 h (0.9%) | 3% under | **D SUPPORTED**, n = 16 |
| 26 × 2 h | 0.5% under | **D SUPPORTED**, n = 26, mean +0.29% |
| 26 × 2 h | 0.4% over | **P SUPPORTED**, n = 26, mean +0.27% |
| control: pool 1 keeps trading | 3% under | NOT SUPPORTED |

**Plausibility.** Low for these pools if the $4.0M Orca pool trades every hour. It needs two silent pools and a wrong third for two hours running, at least 15 times. GeckoTerminal missing one DEX's trades for a stretch would supply the silence. P2 saw candles for the Raydium pool only, so the silence rate of the other two is unknown.

**Can it change a decision?** Yes, as shown. The rule is disclosed; its consequence is not, and §4 denies it.

**Minimal repair.** An hour needs at least two used pools to have a price, and coverage counts those hours. `demo_repair.py`: the 26 × 2 h world becomes NOT SUPPORTED with coverage 0.962, and the genuine-edge worlds are unchanged. The unit test `leg_prices one pool` and the reference engine must change with it. If one-pool hours must stay, at least gate on how many trades have a lone signal or entry.

### F3 (Medium-Low, custody; doc/code mismatch). The capture deadline is not enforced, and a late run does not fail closed

**Where.** protocol-011.md §3: "It must run by 2026-12-10 … A later run fails closed, either by gate B or by coverage." No date check exists in `capture_011.py` or in gate A. Coverage (p011.py:62, 645) tolerates 182 missing hours anywhere, including all at the start.

**Scenario.** The free history stops reaching T0, and GeckoTerminal returns shorter pages rather than an error. A run can then lose up to the first 7.6 days and still pass. Annualization still uses 152 days.

**Demonstration** (`demo_late_capture.py`). With the first 182 hours missing, both gates pass (coverage 0.9501); at 183 gate B fails. In a world with one bad early trade, the full capture gives D **NOT SUPPORTED** (n = 17, fails C2 and C5) and the late one gives D **SUPPORTED** (n = 16). P2 got HTTP 401 for a `before_timestamp` older than the horizon. How a page that only reaches past it behaves is unknown.

**Can it change a decision?** Yes, but only if the procedure is broken or the horizon is shorter than assumed.

**Minimal repair.**
- `capture_011.py` refuses after 2026-12-10T23:59:59Z.
- Gate A checks the record's `utc` and the receipts' times against the same limit.
- Gate B requires a price in the first and last day of the window, or a coverage floor per week.

### F4 (Low, capture tool; fails closed). A body cut short of its Content-Length is saved as a success and not retried

**Where.** capture_011.py:71-72, 258, 269. `HTTPResponse.read(amt)` returns the short data without an exception when the connection closes early. A chunked body does raise.

**Demonstration** (`demo_truncated_body.py`, loopback). Declared 32042 bytes, received 20000: status 200, error None, one attempt. `run()` reports COMPLETED with 24 of 24 ok, so the tool would exit 0. Gate B then says "body is not JSON". The same cut in a chunked answer gives IncompleteRead and is retried.

**Can it change a decision?** Not to a false result, because cut JSON cannot parse. It can spend the only capture on a transient fault, with exit 0.

**Minimal repair.** When Content-Length is present and the length differs, return a network error so the normal retry applies. Add the loopback case.

## 5. Economic design

- **Random noise does not manufacture a result.** `demo_noise.py`: 27 zero-gap worlds with 5% or 20% of closes off by 1% or 3% at random, at three activity levels. No leg was SUPPORTED, and every mean gain was negative. The committed next-hour fill does its job. What can manufacture a result is a *persistent* error, which is F1 and F2.
- **Costs.** 10 bp on top of 2f looks adequate for $1k to $10k against $1.2M to $4.0M pools at a 1 bp fee. This is a judgement; no depth was measured.
- **72 h lock.** Enough for one epoch of about two days plus a margin. The mass-unstake case is disclosed and has a descriptive variant.
- **Closes as fills.** They are last trades, not quotes. At a 1 bp fee the side error is small. A close can be a tiny trade; the median of three and the less favourable of two handle that, a lone hour does not (F2).
- **D benchmark.** Fair, and slightly strict. It needs about 9 bp a trade at n = 15 with the fixtures' staking rate, and about 19 bp at 6% a year (`demo_small.py`).
- **1%/yr hurdle.** Weak for P alone (2.8 bp a trade at n = 15). C5 is the real guard, at about 15 bp a trade at base cost. The document says this.
- **n < 15 rule.** Sensible. Nothing is claimed from it. Three large winners among 12 trades now give NOT SUPPORTED.

## 6. Notes

- **N1. Thresholds are tested only far from their values.** `demo_mutants.py` ran 17 more mutants; 15 survived. The frozen code is right in each place, so none changes a decision today.
  - **Gate thresholds (4):** a used pool at 35% activity instead of 50%, agreement at 75 bp instead of 20, orientation at 20% instead of 2%, coverage at 81% instead of 95%. Add worlds just inside and just outside each limit.
  - **Gate logic (2):** agreement measured against unused pools too, and a missing benchmark replaced by 1.0.
  - **Custody (6):** whether the list names the inputs and plan, the listed capture hash, the list hash in the record, the per-file hashes in the record, the receipt index, and the capture tool's own-hash refusal. Most look redundant with another check, as the frozen `EXCLUDED` list says of `own_sha_ignored`, but these are not listed there.
  - **Other (3):** the week length of the block interval, the `cost_0` variant (both descriptive), and SIGHUP handling.
- **N2. Two checks cannot fail.** test_p011.py:751 (`… is False or True`) and 1061 (`… or True`). They are counted in the 1009.
- **N3. Exit 3 after a signal is checked by searching the source text** (test_p011.py:1121-1123), not by running it.
- **N4. One capture, no stated path after a failed one.** Four 429s on one request, or one 403, make the study INCOMPLETE for good. This is fail-closed, but §9 should say whether a capture that failed before any analysis may be followed by a new version.
- **N5. Pages reach before T0 when hours are missing.** At 55% activity the last page reaches about 33 days before T0 (`demo_paging.py`), past the free history. If GeckoTerminal answers with an error, gate B fails. With every hour traded, the pages cover the window with a 352-hour overlap and no gap. Duplicates are merged. If `before_timestamp` meant the candle's end, only the last hour would be lost.
- **N6. Attention.** §5 says the operator "is not watching every hour" to justify P's cooldown, but both legs assume a fill one hour after a signal at any time of day. The 3 h delay variant is descriptive only.
- **N7. Tax.** The question is about a US account, and every trade is a taxable disposal, while holding JitoSOL defers. §10 does not mention it. At $10 to $100 a year it matters.
- **N8. Disclosed fail-closed formats** are as §7 says (`demo_small.py`). The Kobe and GeckoTerminal examples in the brief parse, as numbers or strings.
- **N9. P2's pool-list answer held current prices and 24 h changes.** They were received and not kept, and they are from after the window. §2 lists only what was kept.
- **N10. The fee during the window is unknown,** as §10 says. The spare bytes before the Meteora fee fields do not read as an update time, so the record cannot settle it.
- **N11. "Hours beyond ±θ" in §8** uses the executable prices, not the raw median named just before it.
- **N12. Privacy and safety of the capture tool.** It sends a fixed User-Agent, `Accept`, and dates. No cookie, key or name. Proxy credentials go only to the proxy. The record has relative paths only. Only ids, statuses, sizes and hashes are printed. The frozen folder holds no personal name, e-mail or home path. Spacing is 4 GeckoTerminal calls a minute, below the keyless limit.

## 7. What I ran, and limits

- **Network.** All runs used the fake HTTP layer or 127.0.0.1, which I confirmed by reading the paths. No network block enforced it. My first two fixture commands wrapped the run in a macOS network sandbox, tried one connection to a reserved test address to prove the block worked, and deleted work folders. They were denied permission and never executed. I then ran the plain command from the brief.
- **Disk.** `runs/w313`, `runs/w312` and `runs/w311` (about 77 MB each) are still there, because the command that deleted them was denied. They are safe to delete.
- **Not checked.** Real GeckoTerminal or Kobe behaviour, Jito's current fee and lock terms, pool depth, and the 1.3 bp per epoch figure in §10.

## 8. Demonstrations (`demos/`)

| Script | Shows |
|---|---|
| `harness.py` | runs a world through the real capture tool (fake HTTP) and the real analysis |
| `check_records.py` | digests, mutation record, independent decode of P2 and P3 |
| `demo_f1_f2.py` | the earlier F1 and F2 replayed; the lone-pool channel (F2) |
| `demo_fair_value_level.py`, `demo_sensitivity.py`, `demo_level_threshold.py` | F1, and the smallest errors that flip a decision |
| `demo_repair.py` | repairs of F1 and F2 in a review-only copy, `repair_copy/` |
| `demo_late_capture.py` | F3 |
| `demo_truncated_body.py` | F4, on loopback |
| `demo_noise.py` | random last-trade noise gives no SUPPORTED |
| `demo_paging.py`, `demo_small.py` | paging, formats, hurdle arithmetic |
| `demo_mutants.py`, `demo_f4_mutants.py` | extra mutants; the 14 earlier survivors |
