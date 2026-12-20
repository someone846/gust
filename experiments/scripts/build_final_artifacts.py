#!/usr/bin/env python3
"""Build final paper artifacts only from accepted local measurements."""
from __future__ import annotations
import csv, json, statistics
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "processed"

def read(path):
    with path.open(newline="") as f: return list(csv.DictReader(f))

def write(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows: return
    fields = list(dict.fromkeys(k for r in rows for k in r))
    with path.open("w", newline="") as f:
        w=csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader(); w.writerows(rows)

def num(x):
    try: return float(x)
    except (TypeError, ValueError): return None

def main_results():
    rows=[]
    for r in read(OUT/"main_results_v2.csv"):
        if r.get("status") != "verified": continue
        rows.append({
            "scheme":r["scheme"], "field":r["field"], "log2_n":r["log2_n"],
            "initial_rate":r["initial_rate"], "schedule":r["schedule"], "status":"verified",
            "samples":r["samples"], "commit_ms":r.get("commit_ms_median",""),
            "open_ms":r.get("open_ms_median",""), "prove_ms":r.get("prover_ms_median",""),
            "verify_1_ms":r.get("verify_1_ms_median",""), "verify_32_ms":r.get("verify_ms_median",""),
            "proof_kib":r.get("total_kib_median",""), "rss_gib":r.get("rss_gib_median",""),
            "commitment_bytes":r.get("commitment_bytes_median",""),
            "opening_bytes":r.get("proof_bytes_median",""),
            "security_scope":"Gust final-v2 ledger", "security_comparable":"partial",
            "source":r.get("source",""), "reason":"fresh accepted Gust measurement"
        })
    for r in read(OUT/"pcs_refresh_results.csv"):
        if r.get("status") != "verified" or r.get("bits") not in {"22","24","26","28"}: continue
        rows.append({
            "scheme":r["system"], "field":r["field"], "log2_n":r["bits"],
            "initial_rate":r["initial_rate"], "schedule":"native", "status":"verified",
            "samples":r["samples"], "commit_ms":r.get("commit_ms_median",""),
            "open_ms":r.get("open_ms_median",""), "prove_ms":r.get("prove_ms_median",""),
            "verify_1_ms":r.get("verify_1_wire_ms_median",""), "verify_32_ms":r.get("verify_32_wire_ms_median",""),
            "proof_kib":r.get("total_kib_median",""), "rss_gib":r.get("rss_gib_median",""),
            "commitment_bytes":r.get("commit_bytes_median",""), "opening_bytes":r.get("proof_bytes_median",""),
            "security_scope":r.get("security_scope","native baseline scope"),
            "security_comparable":"false", "source":r.get("source",""),
            "reason":"native accepted baseline, security scope retained"
        })
    write(OUT/"main_results_final.csv", rows)

def rate_shifting():
    rows=[]
    for r in read(OUT/"rate_shifting_v2.csv"):
        rows.append({**r,"source":"processed/rate_shifting_v2.csv","accepted":"true" if r.get("fixed_status")==r.get("shift_status")=="verified" else "false"})
    write(OUT/"rate_shifting_final.csv", rows)

def verifier_ablation():
    raw=read(ROOT/"verifier-optimization/samples.csv")
    groups=defaultdict(list)
    for r in raw:
        if r.get("boundary") != "proof": continue
        groups[(r["base"],r["bits"],r["schedule"],r["mode"])].append(r)
    out=[]
    for (base,bits,schedule,mode), rows in sorted(groups.items()):
        vals=[float(r["verify_median_ms"]) for r in rows]
        out.append({"scheme":"Gust[RS]" if base=="rs" else "Gust[HFCRS]","log2_n":bits,"schedule":schedule,
                    "mode":mode,"samples":len(vals),"verify_ms_median":statistics.median(vals),
                    "verify_ms_min":min(vals),"verify_ms_max":max(vals),
                    "history_ms_median":statistics.median(float(r.get("history_ms") or 0) for r in rows),
                    "right_native_ms_median":statistics.median(float(r.get("right_native_ms") or 0) for r in rows),
                    "rs_terminal_ms_median":statistics.median(float(r.get("rs_terminal_ms") or 0) for r in rows),
                    "rs_factors_ms_median":statistics.median(float(r.get("rs_factors_ms") or 0) for r in rows),
                    "source":"verifier-optimization/samples.csv","status":"verified"})
    write(OUT/"verifier_ablation_final.csv", out)
    # Old/new controlled comparison available in the replay cohort.
    reg=[]
    for r in out:
        if r["mode"] not in ("before","after"): continue
        reg.append({"scheme":r["scheme"],"log2_n":r["log2_n"],"schedule":r["schedule"],"implementation":r["mode"],
                    "verify_ms_median":r["verify_ms_median"],"samples":r["samples"],
                    "source":r["source"],"status":"verified","security_parameters":"same serialized proof"})
    write(OUT/"verifier_regression.csv", reg)

def prover_ablation():
    rows=[]
    for path in (OUT/"hfcqa_ablation.csv", OUT/"foldable_ablation.csv"):
        if not path.exists(): continue
        for r in read(path):
            rows.append({"scheme":r.get("scheme",r.get("base","")),"log2_n":r.get("log2_n",r.get("bits","")),
                         "schedule":r.get("schedule", ""),"mode":r.get("mode",r.get("id","")),
                         "status":r.get("status",""),"samples":r.get("samples",""),
                         "open_ms":r.get("open_ms_median",r.get("open_ms","")),
                         "verify_ms":r.get("verify_ms_median",r.get("verify_ms","")),
                         "refresh_ms":r.get("refresh_ms_median",""),"transpose_ms":r.get("transpose_ms_median",""),
                         "rank_one_ms":r.get("rank_one_ms_median",""),"source":path.name})
    write(OUT/"prover_ablation_final.csv", rows)

def security():
    rows=[]
    for p in sorted((ROOT/"security/final-v2").glob("*.json")):
        d=json.loads(p.read_text()); rows.append({"scheme":p.stem.split("-n")[0],"id":p.stem,
          "field":"M127" if "hfc-qa" in p.stem or "basefold-qa" in p.stem else "Goldilocks",
          "target_bits":100,"interactive_bits":d.get("modeled_interactive_bits",""),
          "single_open_error":d.get("epsilon_single_open",""),"two_open_error":d.get("epsilon_two_open",""),
          "rom_security_bits":d.get("fiat_shamir_rom_security_bits",""),"meets_target":d.get("meets_100_bits_in_stated_model",""),
          "status":"ledger","source":str(p.relative_to(ROOT))})
    for r in read(OUT/"binary_security_comparison.csv"):
        rows.append({"scheme":r.get("scheme",""),"id":"binary-native","field":"F2^128","target_bits":r.get("target_bits","100"),
                     "interactive_bits":"","single_open_error":"","two_open_error":"","rom_security_bits":"",
                     "meets_target":"false","status":r.get("status",""),"source":r.get("source",""),"reason":r.get("reason","")})
    write(OUT/"security_comparison_final.csv", rows)

def coverage_failures():
    cov=[]
    for r in read(OUT/"coverage_v2.csv"):
        cov.append({**r,"source_table":"coverage_v2.csv"})
    for r in read(OUT/"binary_coverage.csv"):
        cov.append({**r,"source_table":"binary_coverage.csv"})
    write(OUT/"coverage_final.csv", cov)
    fails=[]
    for p in (OUT/"failure_log_v2.csv", OUT/"binary_failure_log.csv"):
        if p.exists(): fails.extend({**r,"source_table":p.name} for r in read(p))
    write(OUT/"failure_log_final.csv", fails)

def main():
    main_results(); rate_shifting(); verifier_ablation(); prover_ablation(); security(); coverage_failures()
    print("final artifacts generated")
if __name__ == "__main__": main()
