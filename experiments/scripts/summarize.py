#!/usr/bin/env python3
"""Aggregate accepted samples with medians, ranges and IQRs; retain failed attempts."""

from collections import defaultdict
import csv
import json
from statistics import median, quantiles
from pathlib import Path

from parameters import ROOT, write_json
from run import read_rows

OUT = ROOT / "processed"


def dump(path, rows, empty_header=("status",)):
    fields = list(dict.fromkeys(key for row in rows for key in row)) if rows else empty_header
    temp = path.with_suffix(".tmp")
    with temp.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fields)
        writer.writeheader()
        writer.writerows(rows)
    temp.replace(path)


def jsonl(path, rows):
    temp = path.with_suffix(".tmp")
    with temp.open("w") as stream:
        for row in rows:
            stream.write(json.dumps(row) + "\n")
    temp.replace(path)


def distribution(rows, keys):
    out = {}
    for key in keys:
        values = [float(row[key]) for row in rows if row.get(key) not in ("", None)]
        if values:
            q1, _, q3 = quantiles(values, n=4, method="inclusive") if len(values) > 1 else [values[0]] * 3
            out.update({
                f"{key}_median": median(values), f"{key}_min": min(values),
                f"{key}_max": max(values), f"{key}_iqr": q3 - q1,
            })
    return out


def frontier(rows, keys, row):
    return not any(
        all(other[key] <= row[key] for key in keys) and any(other[key] < row[key] for key in keys)
        for other in rows
    )


def gust_records():
    raw = []
    layers = []
    failures = []
    roots = defaultdict(set)
    equivalents = defaultdict(set)
    for folder in ("clean", "smoke", "ablation", "prover-profile", "setup", "non-foldable"):
        for config_file in sorted((ROOT / "raw" / folder).glob("*/config.json")):
            identity = json.loads(config_file.read_text())
            config = identity["config"]
            security = json.loads((ROOT / "security" / f"{config['id']}.json").read_text())
            variant = ("V2" if identity["reencode"] else "V3") if identity.get("rank_one") else (
                "V0" if identity["reencode"] else "V1")
            if config["base"] != "hfc-rs":
                variant = "native"
            accepted = set()
            for path in sorted(config_file.parent.glob("*/attempt-*/result.json")):
                base_dir = path.parent
                sample = path.parent.parent.name
                result = json.loads(path.read_text())
                status = result["status"]
                if status != "ok":
                    failures.append({
                        "family": "gust", "suite": folder, "config": config_file.parent.name,
                        "sample": sample, "status": status, "path": str(path.relative_to(ROOT)),
                    })
                    continue
                if sample in accepted:
                    raise ValueError(f"duplicate accepted trial {config_file.parent}/{sample}")
                accepted.add(sample)
                run = read_rows(base_dir / "run.csv")[0]
                setup = read_rows(base_dir / "setup.csv")[0]
                layer_rows = read_rows(base_dir / "layers.csv")
                merkle_rows = read_rows(base_dir / "merkle.csv")
                fold_rows = read_rows(base_dir / "fold.csv")
                row = {
                    "system": {"rs": "Gust[RS]", "hfc-rs": "Gust[HFCRS]", "qa": "Gust[QA]"}[config["base"]],
                    "field": "Goldilocks", "base": config["base"], "suite": folder, "config": config["id"],
                    "sample": sample, "setup_seed_hex": result["setup_seed_hex"], "bits": config["log2_n"],
                    "schedule": config["schedule"],
                    "schedule_aliases": ",".join(config["schedule_aliases"]),
                    "variant": variant, "cpu_affinity": ",".join(map(str, identity["cpus"])),
                    "threads": len(identity["cpus"]), "pow": int(run["pow"]),
                    "initial_rate": security["initial_rate"], "terminal_dimension": security["terminal_dimension"],
                    "setup_ms": float(run["setup_ms"]), "commit_ms": float(run["commit_ms"]),
                    "open_ms": float(run["open_ms"]),
                    "prove_ms": float(run["commit_ms"]) + float(run["open_ms"]),
                    "commit_bytes": int(run["commit_bytes"]), "proof_bytes": int(run["proof_bytes"]),
                    "total_bytes": int(run["total_bytes"]), "total_kib": int(run["total_bytes"]) / 1024,
                    "rss_gib": int(run["rss_kib"]) / 2**20,
                    "retained_commit_state_bytes": int(run["commit_state_bytes"]),
                    "initial_dense_weight_bytes": int(run["dense_weight_bytes"]),
                    "public_parameter_descriptor_bytes": int(setup["public_parameter_descriptor_bytes"]),
                    "public_parameter_materialized_bytes": int(setup["public_parameter_materialized_bytes"]),
                    "setup_hwm_mib": int(setup["setup_phase_hwm_kib"]) / 1024,
                    "sparse_setup_table_bytes": int(setup["sparse_table_bytes"]),
                    "base_setup_ms": float(setup.get("base_setup_ms", run["setup_ms"])),
                    "sparse_table_setup_ms": float(setup.get("sparse_table_setup_ms", 0)),
                    "setup_mode": "precomputed" if identity.get("precompute_sparse") else "seeded on demand",
                    "tree_count": len(layer_rows), "query_unit": "column",
                    "requested_queries": sum(int(m["queries"]) for m in merkle_rows),
                    "unique_queries": sum(int(m["unique"]) for m in merkle_rows),
                    "merkle_auth_hashes": sum(int(m["auth_nodes"]) for m in merkle_rows),
                    "merkle_recomputed_hashes": sum(int(m["recomputed_hashes"]) for m in merkle_rows),
                    "base_field_elements": int(layer_rows[0]["leaf_bytes"]) // 8,
                    "challenge_field_elements": sum(int(layer["leaf_bytes"]) // 24 for layer in layer_rows[1:])
                    + 10 * (config["log2_n"] - 8) + 2 * len(layer_rows) + security["terminal_dimension"],
                    "oracle_symbols": config["oracle_symbols"],
                    "sparse_parity_muladds_build": config["sparse_parity_muladds_build"],
                    "security_scope": config["interactive_bound_status"],
                    "modeled_interactive_bits": float(config["modeled_interactive_bits"]),
                    "concrete_seed_distance_certificate": security["concrete_seed_distance_certificate"],
                    "wire_commitment_sha256": result["commitment_sha256"],
                    "instance_sha256": result["instance_sha256"],
                    "path": str(base_dir.relative_to(ROOT)),
                    "beep_fused_scan_ms": sum(float(fold["scan_ms"]) for fold in fold_rows),
                    "initial_dense_weights_ms": sum(float(fold["initial_weights_ms"]) for fold in fold_rows),
                    "dense_weight_fold_ms": sum(float(fold["fold_and_fingerprint_weights_ms"]) for fold in fold_rows),
                    "message_fold_ms": sum(float(fold["message_fold_ms"]) for fold in fold_rows),
                    "merkle_opening_ms": sum(float(tree["opening_ms"]) for tree in merkle_rows),
                    "transpose_ms": sum(float(layer["transpose_ms"]) for layer in layer_rows),
                    "rank_one_ms": sum(float(layer.get("rank_one_ms", 0)) for layer in layer_rows),
                    "refresh_ms": sum(float(layer["kernel_or_local_ms"]) + float(layer["layout_ms"])
                                      for layer in layer_rows[1:]),
                    "open_merkle_tree_ms": sum(float(layer["root_ms"]) for layer in layer_rows[1:]),
                    "open_sparse_worker_ms": sum(float(layer["root_sparse_worker_ms"]) for layer in layer_rows[1:]),
                    "open_hash_worker_ms": sum(float(layer["root_hash_worker_ms"]) for layer in layer_rows[1:]),
                }
                row["dense_equality_work_ms"] = row["initial_dense_weights_ms"] + row["dense_weight_fold_ms"]
                for filename in base_dir.glob("verify-*-*.csv"):
                    if filename.name.endswith(".meta.csv"):
                        continue
                    _, threads, boundary = filename.stem.split("-")
                    row[f"verify_{threads}_{boundary}_ms"] = median(float(r["verify_ms"]) for r in read_rows(filename))
                raw.append(row)
                roots[(config["base"], config["log2_n"], sample)].add(row["wire_commitment_sha256"])
                equivalents[(config["id"], sample)].add(row["instance_sha256"])
                for stage, observed, observed_merkle in zip(security["stages"], layer_rows, merkle_rows):
                    layers.append({
                        "suite": folder, "config": config["id"], "variant": variant, "sample": sample,
                        "base": config["base"], "bits": config["log2_n"], "schedule": config["schedule"],
                        "stage": stage["stage"], "n": stage["native_length_n"], "k": stage["message_dimension_k"],
                        "t": stage["interleaving_width_t"], "sigma": stage["sigma"], "w": stage["sparse_column_weight_w"],
                        "relative_distance": stage["relative_minimum_distance"], "delta": stage["proximity_delta"],
                        "queries": stage["query_count"], "unique_queries": observed_merkle["unique"],
                        "oracle_symbols": stage["oracle_symbols"], "leaf_bytes": observed["leaf_bytes"],
                        "path_bytes": observed["path_bytes"],
                    })
    assert all(len(group) == 1 for group in roots.values()), "unmatched initial commitments"
    assert all(len(group) == 1 for group in equivalents.values()), "variant changed proof bytes"
    return raw, layers, failures


GUST_METRICS = (
    "setup_ms", "commit_ms", "open_ms", "prove_ms", "verify_1_wire_ms", "verify_32_wire_ms",
    "verify_1_container_ms", "verify_32_container_ms", "commit_bytes", "proof_bytes", "total_bytes",
    "total_kib", "rss_gib", "public_parameter_descriptor_bytes", "public_parameter_materialized_bytes",
    "retained_commit_state_bytes", "initial_dense_weight_bytes", "merkle_recomputed_hashes",
    "setup_hwm_mib", "sparse_setup_table_bytes", "tree_count", "requested_queries", "unique_queries",
    "base_setup_ms", "sparse_table_setup_ms",
    "merkle_auth_hashes", "base_field_elements", "challenge_field_elements",
    "beep_fused_scan_ms", "transpose_ms", "rank_one_ms", "refresh_ms", "open_merkle_tree_ms",
    "initial_dense_weights_ms", "dense_weight_fold_ms", "dense_equality_work_ms",
    "message_fold_ms", "merkle_opening_ms",
    "open_sparse_worker_ms", "open_hash_worker_ms",
)


def aggregate_gust(raw):
    groups = defaultdict(list)
    for row in raw:
        if row["sample"].startswith("sample-"):
            groups[(row["suite"], row["config"], row["variant"], row["setup_mode"])].append(row)
    results = []
    for (suite, config, variant, setup_mode), rows in sorted(groups.items()):
        first = rows[0]
        results.append({
            **{key: first[key] for key in (
                "system", "field", "bits", "base", "schedule", "schedule_aliases", "threads", "pow",
                "initial_rate", "terminal_dimension", "query_unit", "oracle_symbols", "sparse_parity_muladds_build",
                "security_scope", "modeled_interactive_bits", "concrete_seed_distance_certificate",
            )},
            "suite": suite, "config": config, "variant": variant, "setup_mode": setup_mode, "samples": len(rows),
            "coverage": "complete" if len(rows) >= 3 else "fewer_than_three",
            **distribution(rows, GUST_METRICS),
        })
    return results


def baseline_results():
    raw = []
    failures = []
    paths = [path for suite in (
        "baselines", "baselines-resource-retry", "baselines-n28-retry", "baselines-binius-single",
        "baselines-basefold-single",
    )
             for path in sorted((ROOT / "raw" / suite).glob("*/*/result.json"))]
    for path in paths:
        data = json.loads(path.read_text())
        if data["status"] != "ok":
            failures.append({"family": "baseline", "config": path.parent.parent.name,
                             "sample": path.parent.name, "status": data["status"],
                             "path": str(path.relative_to(ROOT))})
            continue
        metrics = json.loads((path.parent / "metrics.json").read_text())
        if path.parent.name.startswith("sample-"):
            raw.append(metrics)
    by_profile = defaultdict(list)
    for row in raw:
        by_profile[row["baseline"], row["log2_n"]].append(row)
    summaries = []
    for (baseline, bits), group in sorted(by_profile.items()):
        systems = {
            "whir": ("WHIR", "Goldilocks", "row"),
            "hyperfold-rs": ("HyperFold[RS]", "Goldilocks", "through-path"),
            "hyperfold-qa": ("HyperFold[QA]", "M127", "through-path"),
            "binius": ("FRI-Binius", "F2^128", "FRI native"),
            "basefold": ("BaseFold", "M127", "through-path"),
            "flock": ("Flock Ligerito", "F2^128", "row"),
        }
        system, field, query_unit = systems[baseline]
        metrics = []
        for row in group:
            metrics.append({
                **row, "prove_ms": float(row["commit_ms"]) + float(row["open_ms"]),
                "total_kib": float(row["total_bytes"]) / 1024,
                "rss_gib": int(row["process_hwm_kib"]) / 2**20,
            })
        summaries.append({
            "system": system, "field": field, "bits": bits, "query_unit": query_unit,
            "initial_rate": "1/2", "samples": len(group),
            "coverage": "complete" if len(group) >= 3 else "fewer_than_three",
            "security_scope": group[0]["security_scope"],
            "build_scope": group[0]["build_scope"], "equal_security_comparison": False,
            **distribution(metrics, (
                "setup_ms", "commit_ms", "open_ms", "prove_ms", "verify_1_ms", "verify_32_ms",
                "verify_1_parsed_ms", "verify_32_parsed_ms",
                "commit_bytes", "proof_bytes", "total_bytes", "total_kib", "rss_gib", "native_rbr_bits",
                "row_queries", "queries", "oracle_trees", "terminal_input_dimension",
                "terminal_output_dimension",
            )),
        })
    return raw, summaries, failures


def baseline_security_reports(raw):
    reports = {}
    for row in raw:
        key = f"{row['baseline']}-n{row['log2_n']}"
        if key in reports:
            continue
        native = row.get("actual_security", {})
        reports[key] = {
            "scope": row["security_scope"], "same_full_two_opening_definition": False,
            "fiat_shamir_rom_bits": None, "full_two_opening_bits": None,
            "native_rbr_bits": row.get("native_rbr_bits"), "native_security_parameters": native,
            "native_query_count": row.get("row_queries") or row.get("queries"),
            "terminal_input_dimension": row.get("terminal_input_dimension"),
            "terminal_output_dimension": row.get("terminal_output_dimension"),
            "native_target_bits": row.get("security_bits"),
            "build_scope": row["build_scope"],
        }
    write_json(ROOT / "security/baselines.json", reports)


def verifier_results():
    raw = []
    failures = []
    transcripts = defaultdict(set)
    for path in sorted((ROOT / "raw/verifier").glob("*/*/*/*/result.json")):
        run = json.loads(path.read_text())
        if run["status"] != "ok":
            failures.append({"family": "verifier", "config": path.parent.name,
                             "sample": path.parent.parent.name, "status": run["status"],
                             "path": str(path.relative_to(ROOT))})
            continue
        transcripts[run["log2_n"], run["sample"]].add(run["proof_sha256"])
        times = read_rows(path.with_name("timings.csv"))
        row = {**run, "path": str(path.parent.relative_to(ROOT)),
               "rss_mib": int(path.with_name("rss-kib.txt").read_text().strip()) / 1024}
        for key in times[0]:
            if key != "repetition":
                row[key] = median(float(t[key]) for t in times)
        history = path.with_name("audit.history.csv")
        if history.exists():
            hist = read_rows(history)
            if hist:
                row["direct_terms"] = sum(int(line["direct"]) for line in hist)
                row["unique_indices"] = sum(int(line["unique"]) for line in hist)
                row["active_indices_by_stage"] = ",".join(line["unique"] for line in hist)
                row["sparse_expansion_ms"] = sum(float(line["expand_ms"]) for line in hist)
        row.pop("argv", None)
        raw.append(row)
    assert all(len(hashes) == 1 for hashes in transcripts.values()), "verifier paths used different proofs"
    profiles = defaultdict(list)
    keys = ("log2_n", "backend", "threads", "profile")
    for row in raw:
        profiles[tuple(row[key] for key in keys)].append(row)
    stats = [
        {**dict(zip(keys, profile)), "samples": len(rows), **distribution(rows, (
            "verify_ms", "decode_ms", "fs_ms", "pow_ms", "query_layout_ms", "merkle_ms", "scalar_ms",
            "bottom_encode_ms", "history_ms", "tail_inner_product_ms", "rss_mib",
            "direct_terms", "unique_indices", "sparse_expansion_ms",
        ))}
        for profile, rows in sorted(profiles.items())
    ]
    return raw, stats, failures


def latex(rows):
    ns = [r for r in rows if r["bits"] in (20, 24, 28) and r["coverage"] == "complete"]
    def cell(row, key, precision=2):
        return f"{row[key]:.{precision}f}" if key in row else r"\textemdash"
    heading = "{\\small\\setlength{\\tabcolsep}{4pt}\\begin{tabular}{@{}llrrrr@{}}\n\\hline\nField & Scheme & $\\log_2 N$ & Prove (ms) & Verify (ms) & Total (KiB) \\\\\n\\hline\n"
    body = "".join(
        f"{row['field'] if row['field'] != 'F2^128' else '$F_{2^{128}}$'} & {row['system']} & {row['bits']} & "
        f"{cell(row, 'prove_ms_median')} & "
        f"{cell(row, 'verify_32_wire_ms_median' if 'config' in row else 'verify_32_ms_median')} & "
        f"{cell(row, 'total_kib_median')} \\\\\n"
        for row in sorted(ns, key=lambda row: (row["field"], row["bits"], row["system"]))
    )
    (ROOT / "tables/main-results-prior.tex").write_text(
        "% Native verification boundaries and security scopes differ; see main_results_prior.csv.\n"
        + heading + body + "\\hline\n\\end{tabular}}\n")
    distance = [r for r in read_rows(OUT / "distance_bounds.csv") if r["n"] == "1024" and r["w"] == "16" and r["sigma"] == "16"]
    names = {"direct": "Direct", "support_split": "Support split", "shortened_mds": "MDS shortening"}
    table = "\\begin{tabular}{llrrr}\n\\hline\nField & Bound & $d/(\\sigma n)$ & $\\delta$ & Queries \\\\\n\\hline\n"
    for r in distance:
        field = r["field"] if r["field"] != "F2^128" else r"$\mathbb F_{2^{128}}$"
        table += (f"{field} & {names[r['bound']]} & {float(r['relative_distance']):.4f} & "
                  f"{float(r['proximity']):.4f} & {r['queries']} \\\\\n")
    (ROOT / "tables/distance-bounds.tex").write_text(table + "\\hline\n\\end{tabular}\n")


def main():
    raw, layers, failures = gust_records()
    aggregates = aggregate_gust(raw)
    clean = [r for r in aggregates if r["suite"] == "clean" and
             r["variant"] in ("V1", "native") and r["bits"] >= 20]
    for row in clean:
        peers = [r for r in clean if r["bits"] == row["bits"] and r["base"] == row["base"] and r["samples"] >= 3]
        for tag, keys in (
            ("open_proof", ("open_ms_median", "total_kib_median")),
            ("verify_proof", ("verify_1_wire_ms_median", "total_kib_median")),
            ("three_objectives", ("open_ms_median", "verify_1_wire_ms_median", "total_kib_median")),
        ):
            row[f"pareto_{tag}"] = row["samples"] >= 3 and frontier(peers, keys, row)
    baseline_raw, baselines, baseline_failures = baseline_results()
    verifier_raw, verifier_stats, verifier_failures = verifier_results()
    optimized = [r for r in aggregates if r["suite"] == "clean" and r["variant"] == "V3"
                 and r["schedule"] == "S2" and r["coverage"] == "complete"]
    optimized_ids = {r["config"] for r in optimized}
    primary = [r for r in clean if r["schedule"] == "S2" and r["config"] not in optimized_ids]
    primary += optimized + baselines
    baseline_security_reports(baseline_raw)
    dump(OUT / "main_results_prior.csv", primary)
    dump(OUT / "inflation_schedules.csv", clean)
    dump(OUT / "rate_shifting_prior.csv", [r for r in clean if r["schedule"] in ("S0", "S2") and r["bits"] in (20, 24, 28)])
    dump(OUT / "stages.csv", layers)
    dump(OUT / "foldable_ablation_prior.csv", [r for r in aggregates if r["suite"] in ("ablation", "prover-profile")])
    dump(OUT / "non_foldable_prior.csv", [r for r in aggregates if r["base"] == "qa"])
    dump(OUT / "verifier_breakdown.csv", verifier_stats)
    dump(OUT / "failure_log_prior.csv", failures + baseline_failures + verifier_failures)
    dump(OUT / "folding_width.csv", [{
        "config": r["config"], "base": r["base"], "bits": r["bits"], "schedule": r["schedule"],
        "supported_widths_by_stage": ",".join(str(s["interleaving_width_t"]) for s in
                       json.loads((ROOT / "security" / f"{r['config']}.json").read_text())["stages"]),
        **{k: r[k] for k in ("tree_count_median", "oracle_symbols", "requested_queries_median", "total_kib_median",
                            "open_ms_median", "verify_1_wire_ms_median", "rss_gib_median")},
        "status": "native_geometry_only",
    } for r in clean if r["bits"] in (24, 26, 28) and r["schedule"] in ("S1", "S2", "S5")])
    dump(OUT / "setup_memory.csv", [{
        "config": r["config"], "base": r["base"], "bits": r["bits"], "setup_mode": r["setup_mode"],
        **{k: v for k, v in r.items() if k.startswith(("setup_", "base_setup_", "sparse_", "public_parameter_", "rss_", "open_"))},
        **{f"amortized_setup_ms_{n}_uses": r["setup_ms_median"] / n for n in (1, 10, 100, 1000)},
        **{f"open_plus_amortized_setup_ms_{n}_uses": r["open_ms_median"] + r["setup_ms_median"] / n
           for n in (1, 10, 100, 1000)},
    } for r in aggregates if r["suite"] == "setup"])
    jsonl(ROOT / "raw/gust-samples.jsonl", raw)
    jsonl(ROOT / "raw/baseline-samples.jsonl", baseline_raw)
    jsonl(ROOT / "raw/verifier-samples.jsonl", verifier_raw)
    latex(primary)
    from pcs_refresh import summarize_refresh
    summarize_refresh()


if __name__ == "__main__":
    main()
