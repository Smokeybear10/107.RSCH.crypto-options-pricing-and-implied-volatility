# Dry run 011-P4: the fair-value requests of protocol 011 v1.1, without any DEX request

**Why.** The review of v1.1 (`data/autopilot/reviews/review-011-v1.1-2026-12-02.md`, PASS WITH NOTES) recommends it. The capture runs once, and three things about it rest on source code or on synthetic data only:
- One missing Kobe snapshot can fail the 7-day rise check on good data (finding F1).
- The last Kobe window lies in the future (note N2).
- An unusable answer with HTTP 200 is not retried (note N3).

**What it does.** It loads the frozen `capture_011.py` and `p011.py` (list `7ba38b4f…`) and sends the first 14 requests of the frozen plan through the frozen code: 13 to Jito Kobe, 2 s apart, and 1 read of Jito's stake-pool account. The answers go through the frozen gate B.
- It sends nothing to GeckoTerminal, so it receives no DEX price and learns nothing about the gap.
- It does not create or touch the capture folder. The one capture stays unused.
- Kobe's ratio is the stake pool's own value. Protocol 009 already read it up to 2026-11-02.

**What it reports:**
- for each request: status, tries, size, and the number and dates of the snapshots;
- gaps of more than 30 h between snapshots, and the age of the last one;
- the fit between Kobe and the chain, and the smallest and largest rise over 7 days;
- the stake pool's current fees. The study assumes 0.1% for unstaking and none for depositing SOL.

The raw answers stay in `run-001/answers/` on this Mac.

**What happens next** (written before the run):
- **READY:** the capture runs from the frozen v1.1, with the operator's approval.
- **NOT_READY only because a rise is undefined** (`is None`) while the fair value is complete: a v1.2 that allows 49 h instead of 48 h in that one check, as the review proposes, and nothing else. It would state that the change was made after seeing Kobe inside the window.
- **NOT_READY for any other reason:** stop, and the operator decides.
- **The fees differ from the assumed ones:** stop, and the operator decides.

**Run (attended, once):**
```
cd "$HOME/Local Files/Projects/Research/sol-research-staging-20261115/data/sol-jitosol-dex-gap-20261201/probe-011-P4" && shasum -a 256 -c probe-011-P4.sha256 && "$(uv python find --offline 3.13)" -B -I dry_run_011_p4.py run-001
```
The Mac's own `python3` is 3.9, and the capture tool needs 3.10 or later. The capture will use the same interpreter as this run.

**Testing.** `test_dry_run_011_p4.py` runs it offline with the frozen test's synthetic answers. It covers a healthy feed, wrong, stuck and missing Kobe data, wrong accounts, bad answers for the future window, the fee reader, and the refusals. It checks that only the two fair-value hosts are ever called and that the capture folder is never created. The fee reader was also checked on two published accounts of another SPL stake pool.
