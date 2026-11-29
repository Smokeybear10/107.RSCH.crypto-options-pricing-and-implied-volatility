#!/usr/bin/env python3
"""Read-only fixed-field comparison; optional --out creates a new report."""
import argparse, hashlib, json, math, re, sys
from pathlib import Path
DIGEST = "0942f5a2dce444e7742ee80b6212cb1d016e4e5df5e13a44edbc51d028a906ae"
COLS = ["i","e","x","month","p_bps","a_bps","rc_bps","rk_bps","e_bps","m1_bps","m24_bps","b1_bps","b24_bps","hod"]
def read(p: Path) -> object: return json.loads(p.read_text())
def sha(p: Path) -> str: return hashlib.sha256(p.read_bytes()).hexdigest()
def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--study-dir", type=Path, default=Path(__file__).resolve().parents[1])
    ap.add_argument("--replay-dir", type=Path, default=Path(__file__).resolve().parent)
    ap.add_argument("--out", type=Path)
    a = ap.parse_args(); s, r = a.study_dir.resolve(), a.replay_dir.resolve()
    bad, groups = [], {}
    def check(g, p, ok, x=None, y=None):
        t = groups.setdefault(g, {"checks":0,"mismatches":0}); t["checks"] += 1
        if not ok:
            t["mismatches"] += 1; bad.append({"group":g,"path":p,"reference":x,"actual":y})
    def cmp(g, p, x, y):
        if isinstance(x, dict):
            check(g,p+".type",isinstance(y,dict),"dict",type(y).__name__)
            if not isinstance(y,dict): return
            check(g,p+".keys",set(x)==set(y),sorted(x),sorted(y))
            for k in x.keys() & y.keys(): cmp(g,p+"."+k,x[k],y[k])
        elif isinstance(x,list):
            check(g,p+".type",isinstance(y,list),"list",type(y).__name__)
            if not isinstance(y,list): return
            check(g,p+".length",len(x)==len(y),len(x),len(y))
            for i,(v,w) in enumerate(zip(x,y)): cmp(g,f"{p}[{i}]",v,w)
        elif isinstance(x,bool): check(g,p,type(y) is bool and x==y,x,y)
        elif isinstance(x,int): check(g,p,type(y) in (int,float) and math.isfinite(y) and x==y,x,y)
        elif isinstance(x,float):
            ok = type(y) in (int,float) and math.isfinite(x) and math.isfinite(y)
            check(g,p,ok and abs(x-y)<=1e-6*max(1,abs(x)),x,y)
        else: check(g,p,type(x) is type(y) and x==y,x,y)
    verified, opened = False, False
    try:
        audit, schema = read(r/"input-audit.json"), read(r/"aligned-hourly.schema.json")
        for k,v in {"canonical_input_digest":DIGEST,"expected_input_digest":DIGEST,"canonical_input_digest_matches":True,"matched_bodies":119,"total_body_bytes":2741031,"parser_problems":[],"zip_crc_all_pass":True,"network_fetch_calls":0,"original_per_request_times_restored":False}.items(): cmp("input_identity",k,v,audit[k])
        for k,v in {"header":["i","C","B","U","X"],"rows":12432,"canonical_input_digest":DIGEST}.items(): cmp("input_identity","schema."+k,v,schema[k])
        csv = (r/"aligned-hourly.csv").read_bytes(); header,data = csv.split(b"\n",1)
        cmp("input_identity","CSV_header","i,C,B,U,X",header.decode())
        cmp("input_identity","CSV_digest",DIGEST,hashlib.sha256(data).hexdigest())
        cmp("input_identity","CSV_rows",12432,len(data.splitlines()))
        cmp("input_identity","CSV_sha",schema["complete_csv_sha256"],hashlib.sha256(csv).hexdigest())
        pins = []
        for line in (s/"protocol-006.frozen").read_text().splitlines():
            m = re.fullmatch(r"([0-9a-f]{64})  (.+)",line)
            if m:
                pins.append({"file":m[2],"sha256":m[1]}); cmp("input_identity",m[2],m[1],sha(s/m[2]))
        cmp("input_identity","pin_count",8,len(pins))
        cmp("input_identity","source_pins",sorted(pins,key=lambda x:x["file"]),sorted(audit["original_source_pins"],key=lambda x:x["file"]))
        cmp("input_identity","freeze",sha(s/"protocol-006.frozen"),audit["original_freeze_sha256"])
        cmp("input_identity","body_indices",list(range(119)),sorted(x["i"] for x in audit["files"]))
        verified = not bad
        if verified:
            opened = True
            js, py = read(r/"js-full.json"), read(r/"python-hourly-full.json")
            ex, saved, res = read(s/"run/p006-export-001.json"), read(s/"run/js-stats-001.json"), read(s/"results-006.json")
            cmp("JS_identity","digest",DIGEST,js["digest"])
            cmp("JS_identity","version","006-frozen-1",js["version"])
            cmp("selected_trades","columns",COLS,ex["cols"])
            for i,t in enumerate(js["trades"]): cmp("selected_trades",f"row[{i}].keys",sorted(COLS),sorted(t))
            cmp("selected_trades","all14_fields",ex["trades"],[[t.get(k) for k in ex["cols"]] for t in js["trades"]])
            cmp("trade_prices","all_signal_entry_exit_prices",ex["trade_prices"],js["trade_prices"])
            cmp("baseline_tables","all_ordered_tables",ex["baseline_trades"],js["baseline_trades"])
            for name,ref in (("export",ex),("results",res)):
                cmp("training",name,ref["training"],js["training"])
                cmp("benchmark",name,ref["benchmark"],{k:js["benchmark"].get(k) for k in ref["benchmark"]})
            cmp("benchmark","full_keys",sorted(set(ex["benchmark"])|set(res["benchmark"])),sorted(js["benchmark"]))
            for name,ref in (("js_stats",saved),("results",res)):
                for k in ("stats","criteria","decision"): cmp("original_reports",name+"."+k,ref[k],js[k])
                cmp("all_cash_fields",name,ref["cash" if name=="js_stats" else "cash_conditional_pnl"],js["cash"])
            old,g = res["gates"],js["gates"]
            for name,k in (("G1","G1_all_200"),("G2","G2_alignment_crc_no_conflicts")): cmp("data_gates",name,old[k],g[name]["pass"])
            cmp("data_gates","parse_problems",[],g["G2"]["problems"])
            cmp("data_gates","parse_problem_count",0,g["G2"]["n_problems"])
            discard = {k:old["G2_discarded_outside_grid_unread"].get(k,0) for k in ("C","B","U","X")}
            cmp("data_gates","discarded",discard,g["G2"]["discarded_outside_grid"])
            cmp("data_gates","eval",old["G3_eval_defined"],[g["G3"]["eval_defined"],g["G3"]["eval_hours"]])
            cmp("data_gates","train",old["G3_train_defined"],[g["G3"]["train_defined"],g["G3"]["train_hours"]])
            cmp("data_gates","stablecoin",old["G4_usdt_in_range"],[g["G4"]["u_present"]-g["G4"]["u_out_of_range"],g["G4"]["u_present"]])
            cmp("data_gates","bad_prints",old["G5_abs_p_over_300bps"],[g["G5"]["abs_p_over_300bps"],g["G5"]["hours_cbu"]])
            cmp("data_gates","prior_capture",old["G6_coinbase_sol_usd_hash_matches_local_capture"],[js["G6"]["matches"],js["G6"]["compared"]])
            cmp("data_gates","prior_capture_mismatches",[],js["G6"]["mismatched_k"])
            for name in ("G3","G4","G5"): cmp("data_gates",name,True,g[name]["pass"])
            cmp("data_gates","all_pass",old["all_pass"],g["pass"])
            cmp("data_gates","rows_original",{k:12432-old["missing_hours_in_grid"][k]+discard[k] for k in discard},js["rows_per_series"])
            cmp("data_gates","rows_input_audit",audit["rows_per_series"],js["rows_per_series"])
            manifest = read(s/"protocol-006-manifest.json")["requests"]
            cmp("ZIP_metadata","ordered_ids",[x["id"] for x in manifest if x["source"]=="binance"],[x["id"] for x in js["zip"]])
            for i,z in enumerate(js["zip"]): cmp("ZIP_metadata",f"crc[{i}]",True,z["crc_ok"])
            for period in ("train","eval"):
                for oldkey,k in (("premium_q01_05_25_50_75_95_99","p_q_bps"),("abnormal_premium_q01_05_25_50_75_95_99","a_q_bps"),("share_premium_positive","share_p_positive")):
                    cmp("signal_descriptives",period+"."+k,res["signal_side_descriptives_bps"][oldkey][period],js["describe"][period][k])
            cmp("Python_hourly","top_keys",sorted(["gates","counts","training","benchmark","stats","criteria","decision","cash","trade_i"]),sorted(py))
            trainkeys = ["n_a","tau_bps","a_median_bps","a_robust_scale_bps","q95_m24_bps","q95_b24_bps"]
            cmp("Python_hourly","training",{k:ex["training"][k] for k in trainkeys},py["training"])
            cmp("Python_hourly","benchmark",{k:ex["benchmark"][k] for k in ("n_hours","beta")},py["benchmark"])
            cmp("Python_hourly","ordered_trade_indices",[t[0] for t in ex["trades"]],py["trade_i"])
            cmp("Python_hourly","gates",{k:True for k in ("G3","G4","G5")},py["gates"])
            good,total = old["G4_usdt_in_range"]; large,cbu = old["G5_abs_p_over_300bps"]
            cmp("Python_hourly","counts",{"u_present":total,"u_out":total-good,"cbu":cbu,"big_p":large,"usable":cbu-large},py["counts"])
            flat = {k:v for k,v in saved["stats"].items() if k not in ("delay","B1_momentum","B2_btc")}
            for k,outer,inner in (("delay_mean_netS1_bps","delay","mean_netS1_bps"),("delay_n","delay","n_trades"),("B1_mean_rc_bps","B1_momentum","mean_rc_bps"),("B1_n","B1_momentum","n_trades"),("B2_mean_rc_bps","B2_btc","mean_rc_bps"),("B2_n","B2_btc","n_trades")): flat[k]=saved["stats"][outer][inner]
            cmp("Python_hourly","all_available_stats",flat,py["stats"])
            for k in ("criteria","decision","cash"): cmp("Python_hourly",k,saved[k],py[k])
            cmp("frozen_compare","zero_mismatches",["0"],re.findall(r"^mismatches:\s*(\d+)\s*$",(r/"frozen-compare.txt").read_text(),re.MULTILINE))
    except (OSError,ValueError,KeyError,TypeError,IndexError) as error:
        check("artifact_error",type(error).__name__,False,"complete artifacts with expected schema",str(error))
    names = ["input-audit.json","aligned-hourly.schema.json","aligned-hourly.csv","js-full.json","python-hourly-full.json","frozen-compare.txt","replay-plan.json"]
    refs = ["protocol-006.frozen","run/p006-export-001.json","run/js-stats-001.json","results-006.json"]
    report = {"accepted":verified and opened and not bad,"input_identity_verified_before_outcomes":verified,"outcome_outputs_opened":opened,"scope":"Offline replay on recovered original inputs; not a new statistical trial","tolerance":"abs(reference-replay)<=1e-6*max(1,abs(reference)); booleans/counts/indices/strings/keys/lengths exact","groups":groups,"mismatch_count":len(bad),"mismatches":bad,"artifact_sha256":{n:sha(r/n) for n in names if (r/n).is_file()},"original_reference_sha256":{n:sha(s/n) for n in refs if (s/n).is_file()},"comparator_sha256":sha(Path(__file__)),"coverage":{"JS":"All14 selected fields, selected prices, ordered baseline/delay tables, all training/benchmark fields, all saved statistics/criteria/cash, data gates and core signal descriptives","Python_hourly":"All available training/benchmark fields, ordered primary trade indices, all available statistics/criteria/cash and gate counts","Python_output_limits":"Unchanged hourly output omits full trades, baseline tables, HOD vectors, n_m24 and n_b24; frozen JS replay checks these against original exports"},"limitations":["Original per-request timestamps and historical availability remain unrestored","Post-hoc USDT descriptives are not produced by frozen P6.run and are not regenerated","Replay equality does not validate executable fills, alpha or income"],"network_requests":0}
    encoded = json.dumps(report,indent=2,sort_keys=True,allow_nan=False)+"\n"
    if a.out:
        with a.out.open("x") as handle: handle.write(encoded)
    print(encoded,end="")
    return 0 if report["accepted"] else 1
if __name__=="__main__": sys.exit(main())
