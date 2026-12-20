#!/usr/bin/env python3
"""Collect the four-size final-v2 Gust measurements without importing prior cohorts."""

import csv
import json
from pathlib import Path
from statistics import median, quantiles

from final_v2_parameters import REPORTS, SIZES
from run import ROOT, read_rows
from summarize import distribution, dump

OUT = ROOT / "processed"
NAMES = {"rs":"Gust[RS]", "hfc-rs":"Gust[HFCRS]", "hfc-qa":"Gust[HFCQA]",
         "basefold-qa":"Gust[BaseFold]", "qa":"Gust[QA]"}


def timing(path):
    return median(float(row["verify_ms"]) for row in read_rows(path))


def aggregate(rows, metadata):
    for row in rows:
        row["prover_ms"] = float(row["commit_ms"]) + float(row["open_ms"])
        row["total_bytes"] = int(row["commit_bytes"]) + int(row["proof_bytes"])
        row["total_kib"] = row["total_bytes"] / 1024
        row["rss_gib"] = int(row["rss_kib"]) / 2**20
    return metadata | {"status":"verified", "samples":len(rows), "statistic":"median",
                       "verified":True} | distribution(rows, (
        "setup_ms","commit_ms","open_ms","prover_ms","verify_ms","verify_1_ms",
        "total_kib","rss_gib","unique_columns","auth_hashes","base_elements",
        "extension_elements","refresh_ms","first_refresh_ms","initial_weights_ms",
        "transpose_ms","rank_one_ms","open_roots_ms","commit_encoding_ms","commit_root_ms",
    ))


def collect(config):
    directory = ROOT / "raw/final-v2-gust" / config["id"]
    if config["base"] in ("hfc-rs","hfc-qa","basefold-qa"):
        directory = directory.with_name(directory.name + "-rank-one")
    spec_path = directory / "config.json"
    metadata = {
        "id": config["id"], "scheme": NAMES[config["base"]], "field": "M127" if config["domain"]=="m127" else "Goldilocks",
        "log2_n": config["log2_n"], "initial_rate": config["initial_rate"], "schedule": config["schedule"],
        "source": str(directory.relative_to(ROOT)), "security_report": str((REPORTS/f"{config['id']}.json").relative_to(ROOT)),
        "binary": "", "samples": 0, "status":"unavailable",
    }
    if not spec_path.exists():
        return metadata
    spec = json.loads(spec_path.read_text())
    samples = []
    for result_path in sorted(directory.glob("sample-*/attempt-*/result.json")):
        result = json.loads(result_path.read_text())
        if result["status"] != "ok":
            continue
        trial = result_path.parent
        row, = read_rows(trial/"run.csv")
        layers = read_rows(trial/"layers.csv")
        merkle = read_rows(trial/"merkle.csv")
        fold = read_rows(trial/"fold.csv")
        assert [int(x["queries"]) for x in layers] == config["queries"]
        assert len(result["verification"]) == 2
        base_bytes, ext_bytes = (16,32) if config["domain"]=="m127" else (8,24)
        base_elements = int(layers[0]["leaf_bytes"]) // base_bytes
        extension_elements = sum(int(x["leaf_bytes"]) for x in layers[1:]) // ext_bytes + 10*(config["log2_n"]-8)+2*len(layers)+256
        auth = sum(int(x["auth_nodes"]) for x in merkle)
        samples.append({
            "setup_ms":float(row["setup_ms"]), "commit_ms":float(row["commit_ms"]),
            "open_ms":float(row["open_ms"])+float(row["serialize_ms"]),
            "verify_ms":timing(trial/"verify-32-wire.csv"), "verify_1_ms":timing(trial/"verify-1-wire.csv"),
            "commit_bytes":int(row["commit_bytes"]), "proof_bytes":int(row["proof_bytes"]),
            "rss_kib":int(row["rss_kib"]), "unique_columns":sum(int(x["unique"]) for x in merkle),
            "auth_hashes":auth, "base_elements":base_elements, "extension_elements":extension_elements,
            "refresh_ms":sum(float(x["next_refresh_ms"]) for x in merkle),
            "first_refresh_ms":merkle[0]["next_refresh_ms"],
            "initial_weights_ms":fold[0]["initial_weights_ms"],
            "transpose_ms":sum(float(x["transpose_ms"]) for x in layers),
            "rank_one_ms":sum(float(x["rank_one_ms"]) for x in layers),
            "open_roots_ms":sum(float(x["next_root_ms"]) for x in merkle),
            "commit_encoding_ms":row["encoding_ms"], "commit_root_ms":row["initial_root_ms"],
            "commitment_digest":result["commitment_sha256"], "sample":row["sample"],
        })
    if len(samples) < 3:
        metadata["status"] = "partial" if samples else "unavailable"
        metadata["samples"] = len(samples)
        return metadata
    out = aggregate(samples, metadata | {"data_origin":"fresh measurement","verify_boundary":"serialized opening wire",
                                         "threads":32,"affinity":"64-95","binary_sha256":spec["binary_sha256"],
                                         "queries":sum(config["queries"]),
                                         "queries_by_stage":",".join(map(str,config["queries"]))})
    out["commitment_digests"] = ",".join(x["commitment_digest"] for x in samples)
    return out


def main():
    configs=json.loads((ROOT/"configs/final-v2.json").read_text())
    rows=[collect(config) for config in configs]
    main=[r for r in rows if r["schedule"]=="S2"]
    pairs=[]
    for base in ("rs","hfc-rs","hfc-qa","basefold-qa"):
        for bits in SIZES:
            a=next(r for r in rows if r["id"]==f"{base}-n{bits}-r2-S0")
            b=next(r for r in rows if r["id"]==f"{base}-n{bits}-r2-S2")
            pairs += [{"scheme":NAMES[base],"log2_n":bits,"metric":m,
                       "fixed_rate":a.get(m+"_median",""),"rate_shifting":b.get(m+"_median",""),
                       "fixed_status":a["status"],"shift_status":b["status"]}
                      for m in ("queries","open_ms","verify_ms","total_kib")]
    generic=[]
    for bits in SIZES:
        a=next(r for r in rows if r["id"]==f"qa-n{bits}-r2-S0")
        b=next(r for r in rows if r["id"]==f"qa-n{bits}-r2-S2")
        generic.append({"log2_n":bits,"fixed_rate":a,"rate_shifting":b})
    dump(OUT/"main_results_v2.csv", main)
    dump(OUT/"rate_shifting_v2.csv", pairs)
    dump(OUT/"non_foldable_v2.csv", generic)
    dump(OUT/"hfcqa_ablation.csv", [r for r in rows if r["id"] in (
        "hfc-qa-n24-r2-S2","hfc-qa-n28-r2-S2",
        "hfc-qa-n24-r2-S2-reencode","hfc-qa-n28-r2-S2-reencode")])
    dump(OUT/"coverage_v2.csv", rows)
    dump(ROOT/"security/security_comparison_v2.csv", [
        {**json.loads((REPORTS/f"{c['id']}.json").read_text()),"scheme":NAMES[c["base"]]} for c in configs
    ])
    print(sum(r["status"]=="verified" for r in rows),"/",len(rows),"four-size Gust profiles verified")


if __name__=="__main__":
    main()
