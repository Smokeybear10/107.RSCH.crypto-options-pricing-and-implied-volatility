#!/usr/bin/env python3
"""Independent raw-close static-fee ledger and exported-schedule review. No engine import or network."""
import csv
import datetime as dt
import hashlib
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RUN = ROOT / "run-007a-v1.1-001"
OUT = Path(__file__).resolve().parent
UTC = dt.timezone.utc
DAY = dt.timedelta(days=1)
COSTS = {"S0":0.0,"S1":0.001,"S3":0.0062}

def read_csv(path: Path) -> list[dict]:
    with path.open() as f: return list(csv.DictReader(f))

def sha(path: Path) -> str: return hashlib.sha256(path.read_bytes()).hexdigest()
def day(value: str) -> dt.date: return dt.date.fromisoformat(value)
def timestamp(value: dt.date, hour: int = 0) -> int:
    return int(dt.datetime.combine(value,dt.time(hour),UTC).timestamp())
def instant(value: str) -> int:
    return int(dt.datetime.fromisoformat(value.replace("Z","+00:00")).timestamp())
def mean(values: list[float]) -> float | None:
    return math.fsum(values)/len(values) if values else None

def main() -> None:
    result=json.loads((RUN/"results.json").read_text())
    cfgpath=ROOT/"protocol-007a-v1.1/protocol-007a-v1.1-inputs.json"
    cfg=json.loads(cfgpath.read_text())
    rawpath=ROOT.parent/cfg["sol"]["path"]
    if sha(rawpath)!=cfg["sol"]["sha256"]: raise ValueError("Raw SOL hash differs from frozen input")
    rawrows=read_csv(rawpath)
    if len(rawrows)!=cfg["sol"]["rows"]: raise ValueError("Raw SOL row count differs")
    prices={int(row["hour_start_unix"]):float(row["close"]) for row in rawrows}
    if len(prices)!=len(rawrows): raise ValueError("Duplicate raw SOL hour")
    decisions,trades,equity=(read_csv(RUN/name) for name in ("decisions.csv","trades.csv","equity_daily.csv"))
    first,last=map(day,result["calendar"]["eval_decisions"])
    table_last=day(result["calendar"]["Z_table_last_day"])
    days=[first+n*DAY for n in range((table_last-first).days+1)]
    byday={day(row["day"]):row for row in decisions}
    eqday={day(row["day"]):row for row in equity}
    checks,mismatches,details=0,[],{}
    def check(name,reference,actual):
        nonlocal checks
        checks+=1
        if isinstance(reference,float):
            ok=isinstance(actual,(int,float)) and math.isfinite(reference) and math.isfinite(actual) and math.isclose(reference,actual,rel_tol=1e-10,abs_tol=1e-8)
        else: ok=type(reference) is type(actual) and reference==actual
        if not ok: mismatches.append({"check":name,"reference":reference,"actual":actual})
    def fix(d): return prices.get(timestamp(d))
    def ret(a,z): return fix(z)/fix(a)-1.0
    schedules={}
    for strategy in ("primary","solmom","btcmom"):
        selected=[day(row["day"]) for row in decisions if row["phase"]=="eval" and row["sched_"+strategy]=="1"]
        schedules[strategy]=[(d,d+7*DAY) for d in selected]
        exported=[row for row in trades if row["strategy"]==strategy]
        check(strategy+".decision_days",[d.isoformat() for d in selected],[row["decision_day"] for row in exported])
        previous=None
        for n,(entry,exit) in enumerate(schedules[strategy]):
            if previous is not None: check(f"{strategy}[{n}].nonoverlap",True,entry>=previous)
            previous=exit
            row=exported[n]
            check(f"{strategy}[{n}].status","resolved",row["status"])
            check(f"{strategy}[{n}].entry_instant",timestamp(entry,1),instant(row["entry_utc"]))
            check(f"{strategy}[{n}].exit_instant",timestamp(exit,1),instant(row["exit_utc"]))
            check(f"{strategy}[{n}].entry_raw",fix(entry),float(row["entry_price"]))
            check(f"{strategy}[{n}].exit_raw",fix(exit),float(row["exit_price"]))
            check(f"{strategy}[{n}].return",ret(entry,exit),float(row["r7"]))
            if strategy=="primary":
                check(f"delay[{n}].entry_instant",timestamp(entry+DAY,1),instant(row["delay_entry_utc"]))
                check(f"delay[{n}].exit_instant",timestamp(exit+DAY,1),instant(row["delay_exit_utc"]))
                check(f"delay[{n}].entry_raw",fix(entry+DAY),float(row["delay_entry_price"]))
                check(f"delay[{n}].exit_raw",fix(exit+DAY),float(row["delay_exit_price"]))
                check(f"delay[{n}].return",ret(entry+DAY,exit+DAY),float(row["r7_delay"]))
        values=[ret(a,z) for a,z in schedules[strategy]]
        sigs=sum(row["sig_"+strategy]=="1" for row in decisions if row["phase"]=="eval")
        target=result["stats"] if strategy=="primary" else result["stats"]["baseline_"+strategy]
        check(strategy+".n_scheduled",target["n_scheduled"],len(selected))
        check(strategy+".signal_days",target["signal_days_eval"],sigs)
        check(strategy+".mean_r",target["mean_r"],mean(values))
        if strategy=="primary":
            for scenario,cost in COSTS.items():
                if scenario!="S0": check("primary.mean_net_"+scenario,target["mean_net_"+scenario],mean([(1-cost)**2*(1+r)-1 for r in values]))
        else:
            forecasts=[byday[d]["yhat"] for d in selected]
            excess=mean([v-float(f) for v,f in zip(values,forecasts)]) if values and all(f!="" for f in forecasts) else None
            check(strategy+".mean_e_given_exported_forecasts",target["mean_e"],excess)
        details[strategy]={"scheduled":len(selected),"signal_days":sigs,"mean_r":mean(values)}
    schedules["primary_delay"]=[(a+DAY,z+DAY) for a,z in schedules["primary"]]
    schedules["buyhold"]=[(first,last+7*DAY)]
    check("delay.mean_r",result["stats"]["delay_mean_r"],mean([ret(a,z) for a,z in schedules["primary_delay"]]))
    check("delay.mean_net_S1",result["stats"]["delay_mean_net_S1"],mean([(1-COSTS["S1"])**2*(1+ret(a,z))-1 for a,z in schedules["primary_delay"]]))
    eligible=[day(row["day"]) for row in decisions if row["phase"]=="eval" and row["feature_valid"]=="1"]
    labelled=[d for d in eligible if fix(d) is not None and fix(d+7*DAY) is not None]
    drift=result["stats"]["drift"]
    check("drift.feature_valid_days",drift["feature_valid_eval_days"],len(eligible))
    check("drift.labelled_days",drift["labelled_days"],len(labelled))
    drift_mean=mean([ret(d,d+7*DAY) for d in labelled])
    check("drift.mean_r",drift["mean_r"],drift_mean)
    rivals=[0.0,drift_mean]+[v["mean_r"] for k,v in details.items() if k!="primary" and v["scheduled"]]
    check("C4_from_raw_returns",result["criteria"]["C4_beats_drift_and_momentum_rules"],all(details["primary"]["mean_r"]>v for v in rivals))
    summaries={}
    for strategy,legs in schedules.items():
        for n,((a,z),(a2,z2)) in enumerate(zip(legs,legs[1:])): check(f"{strategy}.nonoverlap[{n}]",True,a2>=z)
        entries={a:z for a,z in legs}
        check(strategy+".unique_entries",len(legs),len(entries))
        for scen,cost in COSTS.items():
            for initial in (1000,10000):
                cash=float(initial);qty=None;exit_day=None
                close_peak=float(initial);close_dd=0.0
                notionals=[];marks={};nexit=0;nentry=0
                for d in days:
                    if qty is not None and d==exit_day:
                        gross=qty*fix(d);notionals.append(gross);cash=gross*(1-cost)
                        qty=None;exit_day=None;nexit+=1
                        close_peak=max(close_peak,cash);close_dd=min(close_dd,cash/close_peak-1)
                    if d in entries:
                        check(f"{strategy}.{scen}.{initial}.{d}.flat",None,qty)
                        notionals.append(cash);qty=cash*(1-cost)/fix(d);cash=0.0;exit_day=entries[d];nentry+=1
                    marks[d]=cash if qty is None else (None if fix(d) is None else qty*fix(d))
                check(f"{strategy}.{scen}.{initial}.closed",None,qty)
                check(f"{strategy}.{scen}.{initial}.entries",len(legs),nentry)
                check(f"{strategy}.{scen}.{initial}.exits",len(legs),nexit)
                peak=float(initial);dd=0.0
                for d,value in marks.items():
                    if value is not None: peak=max(peak,value);dd=min(dd,value/peak-1)
                    col=f"{strategy}.{scen}.{initial}";saved=eqday[d][col]
                    check(col+".mark."+d.isoformat(),None if saved=="" else float(saved),value)
                values={"final":cash,"total_return":cash/initial-1,"max_drawdown_daily_marks":dd,"max_drawdown_trade_closes":close_dd,"round_trips":len(legs),"traded_notional":math.fsum(notionals),"mean_cost_per_side_bps":cost*1e4 if legs else None,"exposure_fraction":sum((z-a).days for a,z in legs)/(table_last-first).days,"round_trips_per_year":len(legs)/(((last-first).days+1)/365.25)}
                target=result["cash"][strategy][scen]["usd_"+str(initial)]
                check(f"{strategy}.{scen}.{initial}.fields",sorted(target),sorted(values))
                for key,value in values.items(): check(f"{strategy}.{scen}.{initial}.{key}",target[key],value)
                summaries[f"{strategy}.{scen}.{initial}"]=values
    report={"accepted":not mismatches,"checks":checks,"mismatch_count":len(mismatches),"mismatches":mismatches,"scope":"Independent raw-SOL-close replay conditional on exported causal schedules; no engine import/execution or network","tolerance":"Float rel_tol=1e-10, abs_tol=1e-8; dates/counts/nonoverlap exact","schedule_counts":{k:len(v) for k,v in schedules.items()},"baseline_and_primary_means":details,"drift_mean_r":drift_mean,"cash_static_scenarios":summaries,"reported_decision":result["decision"],"limitations":["Feature construction and signal truth audited separately by root; exported schedules are cross-checked against trade records","Baseline excess arithmetic uses exported matured forecasts; OLS is not refitted here","S2 dynamic tiers are outside this static S0/S1/S3 review","Available daily last-trade marks do not establish intraday executable drawdown","Current-vintage retrospective replay does not establish point-in-time tradability or alpha"],"source_sha256":{"raw_SOL":sha(rawpath),"inputs_config":sha(cfgpath),**{f:sha(RUN/f) for f in ("results.json","decisions.csv","trades.csv","equity_daily.csv")}},"script_sha256":sha(Path(__file__)),"network_requests":0}
    path=OUT/"cash-review.json"
    with path.open("x") as f:
        json.dump(report,f,indent=2,sort_keys=True,allow_nan=False);f.write("\n")
    print(json.dumps({"accepted":report["accepted"],"checks":checks,"mismatch_count":len(mismatches),"first_mismatches":mismatches[:5],"schedule_counts":report["schedule_counts"],"primary_static_final":{scen:summaries[f"primary.{scen}.1000"]["final"] for scen in COSTS},"report":str(path)},sort_keys=True))
if __name__=="__main__": main()
