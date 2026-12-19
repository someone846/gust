#!/usr/bin/env python3
"""Reconcile final proofs, per-sample timings, paired comparisons and audit ledgers."""

import argparse
import json
from statistics import median

from distance import D, lg
from final_parameters import FOLDABLE, PAIRS, REPORTS, SIZES, TARGET
from run import ROOT, read_rows
from summarize import distribution, dump

NAMES = {
    "rs": "Gust[RS]", "hfc-rs": "Gust[HFCRS]", "hfc": "Gust[HFC]", "basefold-qa": "BaseFold[QA]",
    "qa": "Gust[QA]", "whir": "WHIR", "basefold-rs": "BaseFold[RS]",
    "hyperfold-rs": "HyperFold[RS]", "hyperfold-qa": "HyperFold[QA]",
    "quasar-d3": "Quasar", "brakedown": "Brakedown",
}
ORDER = {
    "Goldilocks": ("Gust[RS]", "Gust[HFCRS]", "WHIR", "BaseFold[RS]", "HyperFold[RS]"),
    "M127": ("Gust[HFC]", "Gust[BaseFold]", "BaseFold[QA]", "HyperFold[QA]", "Brakedown", "Quasar"),
}
METRICS = (
    "setup_ms", "commit_ms", "open_ms", "prover_ms", "verify_ms", "verify_1_ms", "verify_decoded_ms",
    "commitment_bytes", "proof_bytes", "total_bytes", "total_kib", "rss_gib", "unique_columns",
    "auth_hashes", "base_elements", "extension_elements", "serialize_ms", "refresh_ms",
    "first_refresh_ms", "initial_weights_ms", "transpose_ms", "rank_one_ms", "open_roots_ms",
    "commit_encoding_ms", "commit_root_ms", "dense_weight_gib",
)
OUT = ROOT / "processed"


def load(path):
    return json.loads(path.read_text())


def rel(path):
    return str(path.relative_to(ROOT))


def timing(path):
    rows = read_rows(path)
    if not rows:
        raise ValueError(f"Empty verifier receipt: {path}")
    return median(float(row["verify_ms"]) for row in rows)


def aggregate(samples, metadata):
    for row in samples:
        row["total_bytes"] = int(row["commitment_bytes"]) + int(row["proof_bytes"])
        row["total_kib"] = row["total_bytes"] / 1024
        row["prover_ms"] = float(row["commit_ms"]) + float(row["open_ms"])
        row["rss_gib"] = int(row["rss_kib"]) / 2**20
    return metadata | {
        "status": "verified" if len(samples) >= 3 else "partial",
        "samples": len(samples), "verified": True, "statistic": "median",
    } | distribution(samples, METRICS)


def gust_record(config):
    report_path = REPORTS / f"{config['id']}.json"
    report = load(report_path)
    code = report["base"]
    field = "M127" if report["domain"] == "m127" else "Goldilocks"
    setup, total = D(report["epsilon_setup"]), D(report["epsilon_single_open"])
    validate = setup + D(report["epsilon_commit"]) + D(report["epsilon_open"])
    if not total <= D(2)**-TARGET or abs(total-validate) > D("1e-70"):
        raise ValueError(f"Unreconciled Gust ledger {config['id']}")
    stages = report["stages"]
    terminal = stages[-1]["k"]
    initial = stages[0]["width"]
    folding = f"interleaving {initial}; widths " + ",".join(str(s["width"]) for s in stages) + f"; terminal {terminal}"
    return dict(
        id=config["id"], scheme="Gust[BaseFold]" if code == "basefold-qa" else NAMES[code],
        field=field, log2_n=config["log2_n"], initial_rate=config["initial_rate"], schedule=config["schedule"],
        challenge_field="M127 quadratic, X^2+1" if field == "M127" else "Goldilocks cubic, X^3-7",
        security_model="single opening, interactive binding/oracle, " + report["construction_scope"],
        target_bits=TARGET, achieved_bits=str(-lg(total)), setup_failure=str(setup),
        protocol_failure=str(D(report["epsilon_commit"]) + D(report["epsilon_open"])),
        total_failure=str(total), pow_bits=0, hash_function="BLAKE3", digest_bytes=32,
        query_count=sum(report["queries"]), folding_parameters=folding,
        equal_security_comparable=True, parameter_source=rel(report_path),
        theorem_reference="Gust Sections 4–6, finite distance bound III, Shift/BEEP and PCS composition",
        stage_rates=",".join(f"{s['k']}/{s['inflated_length']}" for s in stages),
        stage_distance_bounds=",".join(str(s["inflated_distance"]) for s in stages),
        stage_base_distance_bounds=",".join(str(s["base_distance"]) for s in stages),
        stage_queries=",".join(str(s["query_count"]) for s in stages),
        inflation_factors=",".join(str(s["sigma"]) for s in stages),
        sparse_weights=",".join(str(s["weight"]) for s in stages),
    )


def gust_measurements(config, security, failures, *, reencode=False):
    base = config["base"]
    archived = base == "qa"
    folder = "paper-gust" if archived else "final-gust"
    variant = "-reencode" if reencode else "-rank-one" if base in ("hfc", "hfc-rs", "basefold-qa") else ""
    directory = ROOT / "raw" / folder / (config["id"] + variant)
    spec_path = directory / "config.json"
    metadata = security | {"source": rel(directory), "status": "unavailable", "samples": 0}
    proofs = {}
    if not spec_path.exists():
        return metadata, proofs
    spec = load(spec_path)
    for key in ("id", "domain", "base", "log2_n", "initial_rate", "pow", "queries", "factors", "weights", "expansion"):
        if spec["config"][key] != config[key]:
            raise ValueError(f"{config['id']} execution does not match {key}")
    if spec["cpus"] != list(range(64, 96)) or spec["reencode"] != reencode:
        raise ValueError(f"{config['id']} unexpected measurement geometry")
    if spec.get("rank_one", False) != (variant == "-rank-one"):
        raise ValueError(f"{config['id']} unexpected optimization configuration")
    warmup = False
    samples = {}
    fails = []
    for path in sorted(directory.glob("*/attempt-*/result.json")):
        result = load(path)
        label = path.parents[1].name
        if result["status"] != "ok":
            fails.append(result["status"])
            failures.append(dict(profile=config["id"], sample=label, status=result["status"], source=rel(path)))
            continue
        if not all(result["verification"][f"verify-{threads}-wire"]["status"] == "ok" for threads in (1, 32)):
            raise ValueError(f"Required independent wire verification failed: {path}")
        if label.startswith("warmup"):
            warmup = True
            continue
        if label in samples:
            raise ValueError(f"Duplicate independent sample at {path}")
        trial = path.parent
        row, = read_rows(trial / "run.csv")
        layer, merkle, fold = (read_rows(trial / f"{kind}.csv") for kind in ("layers", "merkle", "fold"))
        if [int(x["queries"]) for x in layer] != config["queries"] or [int(x["L"]) for x in layer] != config["factors"]:
            raise ValueError(f"Observed geometry differs from the ledger: {path}")
        if archived and any(x["refresh_mode"] != "reencode" for x in layer):
            raise ValueError(f"Generic QA did not use independent re-encoding: {path}")
        commit, opening, total = (int(row[k]) for k in ("commit_bytes", "proof_bytes", "total_bytes"))
        bb, eb = (16, 32) if config["domain"] == "m127" else (8, 24)
        base_elems = int(layer[0]["leaf_bytes"]) // bb
        ext_elems = sum(int(x["leaf_bytes"]) for x in layer[1:]) // eb + 10*(config["log2_n"]-8) + 2*len(layer) + 256
        auth = sum(int(x["auth_nodes"]) for x in merkle)
        if total != commit + opening or total != bb*base_elems + eb*ext_elems + 32*(auth+len(layer)) + 8*len(layer):
            raise ValueError(f"Proof components do not reconcile: {path}")
        proofs[label] = {
            "fixed": (result["commitment_sha256"], result["setup_seed_hex"], row["sample"],
                      (trial / "statement.csv").read_text()),
            "instance": result["instance_sha256"],
        }
        samples[label] = {
            **row, "commitment_bytes": commit, "open_ms": float(row["open_ms"]) + float(row["serialize_ms"]),
            "verify_ms": timing(trial / "verify-32-wire.csv"), "verify_1_ms": timing(trial / "verify-1-wire.csv"),
            "unique_columns": sum(int(x["unique"]) for x in merkle), "auth_hashes": auth,
            "base_elements": base_elems, "extension_elements": ext_elems,
            "refresh_ms": sum(float(x["next_refresh_ms"]) for x in merkle),
            "first_refresh_ms": merkle[0]["next_refresh_ms"], "initial_weights_ms": fold[0]["initial_weights_ms"],
            "open_roots_ms": sum(float(x["next_root_ms"]) for x in merkle),
            "transpose_ms": sum(float(x["transpose_ms"]) for x in layer),
            "rank_one_ms": sum(float(x["rank_one_ms"]) for x in layer),
            "commit_encoding_ms": row["encoding_ms"], "commit_root_ms": row["initial_root_ms"],
            "dense_weight_gib": int(row["dense_weight_bytes"])/2**30,
        }
    if not samples:
        return metadata | {"status": "failed" if fails else "unavailable", "reason": "; ".join(fails)}, proofs
    if not warmup:
        raise ValueError(f"No independently verified warmup for {directory}")
    return aggregate(list(samples.values()), metadata | {
        "data_origin": "validated prior measurement" if archived else "fresh measurement",
        "verify_boundary": "opening wire with fixed public parameters",
        "threads": 32, "affinity": "64–95", "binary_sha256": spec["binary_sha256"],
    }), proofs


def native_measurements(security, failures):
    name = security["native_scheme"]
    key = security["id"]
    directory = ROOT / "raw/final-native" / key
    if (security["initial_rate"] == "1/2" and name in ("basefold-rs", "basefold-qa", "brakedown", "quasar-d3")):
        directory = directory.with_name(key.removesuffix("-r2"))
    metadata = security | {"source": rel(directory), "status": security.get("availability", "unavailable"), "samples": 0}
    if metadata["status"] == "unsupported":
        return metadata
    attempts = sorted(directory.glob("attempt-*/result.json"))
    for path in attempts:
        result = load(path)
        if result["status"] != "ok":
            failures.append(dict(profile=key, status=result["status"], source=rel(path)))
            metadata = metadata | {"status": "failed", "reason": result["status"]}
            continue
        spec = load(path.with_name("config.json"))
        if spec["cpus"] != list(range(64, 96)):
            raise ValueError(f"Profile outside the final affinity: {path}")
        rows = []
        for observed in result["samples"]:
            row = dict(observed)
            if str(row["verified"]).lower() != "true":
                raise ValueError(f"Rejected proof in {path}")
            if name == "quasar-d3":
                row.update(commitment_bytes=32, proof_bytes=row["opening_bytes"])
                queries = int(row["qa_queries"]) + int(row["rfc_queries"])
            elif name == "brakedown":
                queries = int(row["qa_queries"])
                height = int(row["row_log"])
                base_elems = (1 + int(row["projections"])) * (1 << height) + queries * (1 << (security["log2_n"] - height))
                auth = queries * (height + 1)
                if int(row["proof_bytes"]) != 16*base_elems + 32*auth:
                    raise ValueError(f"Brakedown wire accounting differs from driver receipt: {path}")
                row.update(base_elements=base_elems, extension_elements=0, auth_hashes=auth)
            else:
                queries = int(row["queries"])
                if name.startswith("basefold") and "commitment_bytes" not in row:
                    row.update(commitment_bytes=32, proof_bytes=int(row["proof_bytes"])-32)
            if queries != security["query_count"]:
                raise ValueError(f"Query count disagrees with the security audit: {path}")
            row["rss_kib"] = row.get("rss_kib") or result["rss_kib"]
            rows.append(row)
        boundary = {
            "whir": "native transcript wire includes commitment parsing",
            "brakedown": "opening transcript with fixed commitment",
            "quasar-d3": "opening transcript with fixed commitment and metadata",
            "hyperfold-rs": "strict postcard opening decode plus verification; decoded-object also recorded",
            "hyperfold-qa": "strict postcard opening decode plus verification; decoded-object also recorded",
        }.get(name, "native transcript wire includes commitment parsing")
        cohort_setup = name == "quasar-d3" or (name.startswith("basefold") and security["initial_rate"] == "1/2")
        return aggregate(rows, metadata | {
            "source": rel(path.parent), "data_origin": "fresh measurement", "verify_boundary": boundary,
            "threads": 32, "affinity": "64–95", "binary_sha256": spec["binary_sha256"],
            "source_commit": spec["source_commit"],
            "setup_scope": "single setup and RSS per cohort" if cohort_setup else "fresh setup per trial",
        })
    return metadata


def pair(left, right, what):
    common = left.keys() & right.keys()
    for sample in common:
        if left[sample][what] != right[sample][what]:
            raise ValueError(f"Paired proofs disagree on {what} in {sample}")
    return len(common)


def matched_gold_statements(native, gust):
    if native["status"] != "verified":
        return 0
    attempt = ROOT / native["source"]
    matched = 0
    for label, proof in gust.items():
        sample = attempt / label
        field_bytes = sample / "claimed-value.bin"
        statement = sample / "statement.csv"
        if field_bytes.exists():
            wire = field_bytes.read_bytes()
            if len(wire) != 24:
                raise ValueError(f"Unexpected Goldilocks cubic value length: {sample}")
            coordinates = [int.from_bytes(wire[i:i+8], "little") for i in range(0, len(wire), 8)]
            dump(statement, [dict(zip(("value0", "value1", "value2"), coordinates, strict=True))])
        actual, = read_rows(statement)
        expected = proof["fixed"][-1].splitlines()[1].split(",")[1:]
        if list(actual.values()) != expected:
            raise ValueError(f"Matched Goldilocks claims differ: {sample}")
        matched += 1
    return matched


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--strict", action="store_true", help="require complete coverage of supported profiles")
    args = parser.parse_args()
    failures = []
    proofs, results = {}, {}
    configs = load(ROOT / "configs/final.json")
    gust_audits = [gust_record(c) for c in configs]
    for config, audit in zip(configs, gust_audits, strict=True):
        id = config["id"]
        results[id], proofs[id] = gust_measurements(config, audit, failures)
    paired, generic, ablation = [], [], []
    for base in (*FOLDABLE, "qa"):
        for bits in PAIRS:
            fixed, shifted = (f"{base}-n{bits}-r2-{schedule}" for schedule in ("S0", "S2"))
            count = pair(proofs[fixed], proofs[shifted], "fixed")
            group = generic if base == "qa" else paired
            for id in (fixed, shifted):
                group.append(results[id] | {"paired_samples": count})
    for bits in (24, 28):
        id = f"basefold-qa-n{bits}-r2-S2"
        config = next(c for c in configs if c["id"] == id)
        dense, dense_proofs = gust_measurements(config, results[id], failures, reencode=True)
        count = pair(proofs[id], dense_proofs, "instance")
        for mode, row in (("Full re-encoding + dense claims", dense), ("Local decomposition + separable claims", results[id])):
            ablation.append(row | {"mode": mode, "byte_identical_paired_proofs": count})

    native = [row | {"native_scheme": row["scheme"], "scheme": NAMES[row["scheme"]]}
              for row in load(REPORTS / "native_profiles.json")]
    main = [result for result in results.values() if result["schedule"] == "S2" and result["scheme"] != "Gust[QA]"]
    for audit in native:
        row = native_measurements(audit, failures)
        if audit["native_scheme"] == "whir":
            bits, rate = audit["log2_n"], audit["initial_rate"][-1]
            row["matched_gust_statements"] = matched_gold_statements(row, proofs[f"rs-n{bits}-r{rate}-S2"])
        main.append(row)
    main.sort(key=lambda r: (r["initial_rate"], r["field"], r["log2_n"], ORDER[r["field"]].index(r["scheme"])))
    coverage = []
    for scope, rows in (("performance", main), ("rate shifting", paired), ("nonfoldable", generic), ("opening optimization", ablation)):
        for row in rows:
            coverage.append({k: row.get(k, "") for k in (
                "scheme", "field", "initial_rate", "log2_n", "schedule", "mode", "status", "data_origin",
                "samples", "equal_security_comparable", "verify_boundary", "reason", "source",
            )} | {"experiment": scope})
    for old in ("paper_failed_attempts.csv", "failure_log_prior.csv"):
        for record in read_rows(OUT / old):
            failures.append(record | {"legacy_ledger": f"processed/{old}"})
    for filename, rows in (
        ("main_results.csv", main), ("rate_shifting.csv", paired), ("non_foldable.csv", generic),
        ("foldable_ablation.csv", ablation), ("coverage.csv", coverage), ("failure_log.csv", failures),
        ("security_comparison.csv", gust_audits + native),
    ):
        dump(OUT / filename, rows)
    dump(ROOT / "security/security_comparison.csv", gust_audits + native)
    print(f"{sum(r['status']=='verified' for r in main)}/{len(main)} primary/appendix profiles with three verified samples.")
    print(f"{sum(r['status']=='verified' for r in paired)}/24 paired foldable cases; "
          f"{sum(r['status']=='verified' for r in generic)}/6 nonfoldable cases; "
          f"{sum(r['status']=='verified' for r in ablation)}/4 optimization cases.")
    if args.strict:
        required = [r for r in main + paired + generic + ablation if r["status"] != "unsupported"]
        incomplete = [r["id"] for r in required if r["status"] != "verified" or r["samples"] != 3]
        incomplete.extend(r["id"] for r in paired + generic if r["paired_samples"] != 3)
        incomplete.extend(r["id"] for r in ablation if r["byte_identical_paired_proofs"] != 3)
        incomplete.extend(r["id"] for r in main
                          if r["scheme"] == "WHIR" and r["matched_gust_statements"] != 3)
        if incomplete:
            raise SystemExit("Incomplete supported profiles: " + ", ".join(dict.fromkeys(incomplete)))
        print("All supported profiles, paired measurements, and proof identities reconciled.")


if __name__ == "__main__":
    main()
