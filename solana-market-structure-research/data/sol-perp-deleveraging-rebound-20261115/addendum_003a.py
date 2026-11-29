#!/usr/bin/env python3
"""Addendum 003a: corrections to the framing of results-003 plus a cash-constrained account replay.
Recomputes from local files via analysis_003.run() (no rule changes): zero-cost interval, gross mean without
the 5 best trades, and accounts that start with real cash ($1k or $10k), pay costs, and cannot enter when
available cash is below the required notional plus costs. Standard library only."""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import analysis_003 as A

def boot_gross(tr):
    for t in tr: t['g0'] = t['gross']
    return A.mboot(tr, 'g0')

def cash_account(tr, start, notional, cost):
    cash, taken, skipped, peak, dd = float(start), 0, 0, float(start), 0.0
    for t in tr:
        need = notional * (1 + cost)
        if cash < need:
            skipped += 1; continue
        cash += notional * ((1 + t['gross']) * (1 - cost) - (1 + cost))
        taken += 1; peak = max(peak, cash); dd = min(dd, cash - peak)
    return {'start': start, 'notional': notional, 'cost_per_side': cost, 'entries_taken': taken, 'entries_blocked_by_cash': skipped,
            'end_cash': round(cash, 2), 'return_pct': round((cash / start - 1) * 100, 2), 'max_drawdown': round(dd, 2)}

def all_in(tr, start, cost):
    cash = float(start)
    for t in tr:
        cash *= (1 + t['gross']) * (1 - cost) / (1 + cost)
    return {'start': start, 'sizing': 'all available cash each trade', 'cost_per_side': cost, 'end_cash': round(cash, 2), 'return_pct': round((cash / start - 1) * 100, 2)}

if __name__ == '__main__':
    study = sys.argv[1] if len(sys.argv) > 1 else os.path.dirname(os.path.abspath(__file__))
    out, tr, b1 = A.run(study)
    g = [t['gross'] for t in tr]
    ci0 = boot_gross(tr)
    res = {'zero_cost_mean_bps': A.bps(A.mean(g)), 'zero_cost_ci_bps': [A.bps(ci0['lo']), A.bps(ci0['hi'])],
           'zero_cost_without5best_bps': A.bps(A.mean(sorted(g)[:-5])),
           'oi_increment_vs_price_only_gross_bps': A.bps(A.mean(g) - A.mean([t['gross'] for t in b1])),
           'cash_accounts': [cash_account(tr, 1000, 1000, 0.004), cash_account(tr, 10000, 10000, 0.004), cash_account(tr, 10000, 1000, 0.004),
                             cash_account(tr, 1000, 1000, 0.009), cash_account(tr, 10000, 10000, 0.009)],
           'all_in_accounts': [all_in(tr, 1000, 0.004), all_in(tr, 1000, 0.0)]}
    print(json.dumps(res, indent=1))
