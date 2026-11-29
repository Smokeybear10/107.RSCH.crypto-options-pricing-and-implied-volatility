#!/usr/bin/env python3
"""Convert p006-export-001.json (compact arrays from the browser run) into the layout p006_check.py 'trades' mode reads.
usage: python3 -B -I adapt_export.py p006-export-001.json p006-export-001.adapted.json
then:  python3 -B -I ../p006_check.py trades p006-export-001.adapted.json --out py-recheck-001.json"""
import json, sys
E = json.load(open(sys.argv[1]))
R = {'trades': [dict(zip(E['cols'], row)) for row in E['trades']], 'trade_prices': E['trade_prices'], 'baseline_trades': E['baseline_trades'],
     'benchmark': E['benchmark'], 'training': E['training']}
for t in R['trades']:
    for k in ('i', 'e', 'x', 'month', 'hod'): t[k] = int(t[k])
json.dump(R, open(sys.argv[2], 'w'))
