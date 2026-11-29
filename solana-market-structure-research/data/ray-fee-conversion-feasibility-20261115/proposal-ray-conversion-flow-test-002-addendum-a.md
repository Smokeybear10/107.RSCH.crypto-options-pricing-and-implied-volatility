# Proposal 002 addendum A — not ready to freeze; NOT STARTED (proposal file unchanged)

Review findings, accepted:
1. **Double counting in STOP-ECON.** "USDC-paid amounts plus RAY at the hourly quote" counts the same purchases twice. The acquired RAY output must be valued once.
2. **Invalid impact bound.** Scaling linearly from one $1k and one $10k quote snapshot is not a valid market-impact bound:
   - routes and depth change over time;
   - impact is not linear in size.

   A valid economic gate needs a pre-specified cost and impact measurement at the flow's own sizes, with its distribution over time. That has not been designed.
3. **Under-specified design:**
   - three day blocks are too few for a day-block bootstrap;
   - the training and warm-up period is not defined;
   - no single primary horizon is named, which leaves 30/60/180-minute multiplicity;
   - the paper entry rule is not specified: signal threshold, timing relative to local receipt, and sizing within cash and inventory limits.
4. **Disclosure.** The proposal says "Its sha256 is recorded in research-sources". That was not true when it was written. It is recorded now, together with this addendum and the status NOT READY TO FREEZE.
5. **Consequence.** Proposal 002 must not be frozen or started, and nothing is running. Pilot 002's 12-minute window is not a decisive economic rejection either (pilot 002 addendum A).
