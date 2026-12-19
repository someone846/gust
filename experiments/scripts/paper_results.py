#!/usr/bin/env python3
"""Produce the paper's numeric tables, paired records and run coverage from raw data."""

from collections import defaultdict
from itertools import product
import json

from pcs_refresh import aggregate, gust_results as prior_gust, native_results as prior_native, rel, timing, value
from run import ROOT, read_rows
from summarize import distribution, dump

FIELDS = {
    "Goldilocks": ("Gust[RS]", "Gust[HFCRS]", "WHIR", "BaseFold[RS]", "HyperFold[RS]"),
    "M127": ("Gust[HFC]", "HyperFold[QA]", "BaseFold[QA]", "Brakedown", "Quasar D3"),
}
SIZES = (20, 22, 24, 26, 28, 30)
NAMES = {"rs": "Gust[RS]", "hfc-rs": "Gust[HFCRS]", "hfc": "Gust[HFC]", "qa": "Gust[QA]"}
BASELINES = {
    "basefold-rs": ("Goldilocks", "BaseFold[RS]"),
    "basefold-qa": ("M127", "BaseFold[QA]"),
    "brakedown": ("M127", "Brakedown"),
    "quasar-d3": ("M127", "Quasar D3"),
}
SCOPE = {
    "basefold-rs": "conditional ordinary knowledge soundness, gamma 2^-24 and query budget 2^-102",
    "basefold-qa": "conditional ordinary knowledge soundness, gamma 2^-24 and query budget 2^-102",
    "brakedown": "native interactive PCS oracle/RBR profile",
    "quasar-d3": "native strict-radius interactive IOP ledger including setup failure",
}
ARCHIVE = ROOT / "raw/paper-archives"
OUTPUT = ROOT / "processed"


def native_security_levels():
    for r in read_rows(ARCHIVE / "brakedown.csv"):
        yield ("brakedown", int(r["log_n"])), r["security_bits"]
    for r in json.loads((ARCHIVE / "quasar-d3-parameters.json").read_text()):
        yield ("quasar-d3", r["log2_N"]), r["bound_bits"]


def baseline_sample(raw, status, scheme):
    row = {**raw, "verify_32_ms": raw["verify_ms"]}
    if scheme == "quasar-d3":
        row["commit_bytes"] = 32
        row["proof_bytes"] = raw["opening_bytes"]
        row["total_bytes"] = int(raw["opening_bytes"]) + 32
    elif scheme == "brakedown":
        row["total_bytes"] = int(raw["commitment_bytes"]) + int(raw["proof_bytes"])
        row_log, queries, projections = (int(raw[k]) for k in ("row_log", "qa_queries", "projections"))
        row["base_field_elements"] = (1 + projections) * (1 << row_log) + queries * (1 << (status["bits"] - row_log))
        row["merkle_hashes"] = queries * (row_log + 1) + int(raw["commitment_bytes"]) // 32
        assert row["total_bytes"] == 16*row["base_field_elements"] + 32*row["merkle_hashes"]
    else:
        row["commit_bytes"] = 32
        row["total_bytes"] = raw["proof_bytes"]
        row["proof_bytes"] = int(raw["proof_bytes"]) - 32
    row["rss_gib"] = int(raw.get("rss_kib") or status["rss_kib"]) / 2**20
    return row


def fresh_baselines(failures, run_dir=ROOT / "raw/paper-native"):
    security_levels = dict(native_security_levels())
    for path in sorted(run_dir.glob("*/attempt-*/config.json")):
        cfg = json.loads(path.read_text())
        receipt = path.with_name("result.json")
        if not receipt.exists():
            continue
        result = json.loads(receipt.read_text())
        field, system = BASELINES[cfg["scheme"]]
        key = field, system, "1/2", cfg["bits"]
        if result["status"] != "ok":
            failures.append(dict(family=system, profile=path.parent.parent.name, status=result["status"],
                                 source=rel(receipt)))
            yield key, dict(status=result["status"], source=rel(receipt))
            continue
        assert len(result["samples"]) == cfg["samples"]
        rows = [baseline_sample(r, {**result, "bits": cfg["bits"]}, cfg["scheme"]) for r in result["samples"]]
        row = aggregate(rows, rel(path.parent), "paper measurement", "native proof transcript",
                        SCOPE[cfg["scheme"]], affinity=",".join(map(str, cfg["cpus"])))
        profile = cfg["profile"]
        counts = ({"qa_queries": profile[1], "rfc_queries": profile[2]} if cfg["scheme"] == "quasar-d3"
                  else {"queries": profile[1] if cfg["scheme"] == "brakedown" else profile[0]})
        yield key, dict(**row, **counts, threads=len(cfg["cpus"]), binary_sha256=cfg["binary_sha256"],
                        source_commit=cfg["source_commit"], native_profile=",".join(map(str, profile)),
                        native_security_bits=security_levels.get((cfg["scheme"], cfg["bits"]), ""))


def archived_baselines():
    path = ARCHIVE / "hyperfold.csv"
    for r in read_rows(path):
        field, system = {"rs-goldilocks": ("Goldilocks", "HyperFold[RS]"),
                         "qa-m127": ("M127", "HyperFold[QA]")}[r["variant"]]
        row = {**r, "total_bytes": r["proof_bytes"], "verify_32_ms": r["verify_ms"],
               "native_rbr_bits": r["total_iop_bits_lower"], "prove_ms": r["prover_ms"]}
        del row["proof_bytes"]
        yield (field, system, "1/" + r["c"], int(r["k"])), dict(queries=r["queries"], **aggregate(
            [row], rel(path), "published archive", "decoded evaluation proof", "published interactive IOP plus binding",
            statistic="mean", count=""))
    path = ARCHIVE / "basefold.csv"
    for r in read_rows(path):
        scheme = {"rs-goldilocks": "basefold-rs", "qa-m127": "basefold-qa"}[r["variant"]]
        key = (*BASELINES[scheme], "1/2", int(r["k"]))
        if not r["commit_ms"]:
            yield key, dict(status="unmeasured_in_source", source=rel(path), native_profile=r["queries"])
            continue
        row = {**r, "total_bytes": r["proof_bytes"], "commit_bytes": 32, "proof_bytes": int(r["proof_bytes"])-32,
               "verify_32_ms": r["verify_ms"],
               "rss_gib": r["peak_rss_gib"], "prove_ms": r["prover_ms"]}
        yield key, dict(**aggregate([row], rel(path), "published archive", "native proof transcript",
                                   SCOPE[scheme], count=3, affinity="0-31"),
                        native_profile=r["queries"], queries=r["queries"])
    path = ARCHIVE / "brakedown.csv"
    by_size = defaultdict(list)
    for r in read_rows(path):
        bits = int(r["log_n"])
        sample = {**r, "commitment_bytes": 32, "proof_bytes": int(r["total_proof_bytes"])-32,
                  "projections": 1, "qa_queries": r["column_queries"], "rss_kib": r["peak_rss_kib"]}
        by_size[bits].append(baseline_sample(sample, {"bits": bits}, "brakedown"))
    for bits, group in by_size.items():
        yield (*BASELINES["brakedown"], "1/2", bits), dict(**aggregate(
            group, rel(path), "audited archive", "native proof transcript", SCOPE["brakedown"], affinity="0-31"),
            queries=group[0]["column_queries"], native_security_bits=group[0]["security_bits"],
            native_profile=",".join(group[0][k] for k in ("row_log", "column_queries", "code_distance")))
    path = ARCHIVE / "quasar-d3.csv"
    by_size = defaultdict(list)
    manifests = {r["log2_N"]: r for r in json.loads((ARCHIVE / "quasar-d3-provenance.json").read_text())}
    security_levels = dict(native_security_levels())
    for r in read_rows(path):
        if r["warmup"] == "false":
            bits = int(r["log_n"])
            by_size[bits].append(baseline_sample(r, {"rss_kib": manifests[bits]["peak_rss_kib"]}, "quasar-d3"))
    for bits, group in by_size.items():
        yield (*BASELINES["quasar-d3"], "1/2", bits), dict(**aggregate(
            group, rel(path), "audited archive", "native proof transcript", SCOPE["quasar-d3"],
            affinity=manifests[bits]["cpus"]), qa_queries=group[0]["qa_queries"],
            rfc_queries=group[0]["rfc_queries"], native_security_bits=security_levels["quasar-d3", bits],
            native_profile=",".join(group[0][k] for k in
                                                                    ("log_rows", "qa_queries", "rfc_queries")))


def fresh_gust(failures, groups=("paper-gust", "paper-gust-n30", "paper-gust-r4", "paper-gust-n30-r4"),
               names=NAMES):
    pairings = defaultdict(dict)
    data = {}
    for folder in groups:
        for path in sorted((ROOT / "raw" / folder).glob("*/config.json")):
            spec = json.loads(path.read_text())
            cfg = spec["config"]
            rate, bits, schedule = cfg["initial_rate"], cfg["log2_n"], cfg["schedule"]
            field = "M127" if cfg["domain"] == "m127" else "Goldilocks"
            key = field, names[cfg["base"]], rate, bits, schedule
            samples = {}
            for receipt in sorted(path.parent.glob("*/attempt-*/result.json")):
                result = json.loads(receipt.read_text())
                label = receipt.parent.parent.name
                if result["status"] != "ok":
                    failures.append(dict(family=key[1], profile=cfg["id"], sample=label, status=result["status"],
                                         source=rel(receipt)))
                    continue
                assert label not in samples
                sample = receipt.parent
                raw, = read_rows(sample / "run.csv")
                layer = read_rows(sample / "layers.csv")
                assert [int(l["queries"]) for l in layer] == cfg["queries"]
                assert int(layer[0]["n"]) == int(rate[-1]) * int(layer[0]["k"])
                identity = (result["commitment_sha256"], result["setup_seed_hex"],
                            raw["sample"], (sample / "statement.csv").read_text())
                if label.startswith("sample-"):
                    pairings[key[:4], label][schedule] = identity
                    v32 = timing(sample / "verify-32-wire.csv")
                    base_bytes, ext_bytes = (16, 32) if field == "M127" else (8, 24)
                    base_elements = int(layer[0]["leaf_bytes"]) // base_bytes
                    ext_elements = (sum(int(l["leaf_bytes"]) for l in layer[1:]) // ext_bytes
                                    + 10*(bits-8) + 2*len(layer) + 256)
                    hashes = sum(int(l["path_bytes"]) for l in layer) // 32 + len(layer)
                    assert int(raw["total_bytes"]) == (base_bytes*base_elements + ext_bytes*ext_elements
                                                       + 32*hashes + 8*len(layer))
                    samples[label] = {
                        **raw, "verify_32_ms": v32, "verify_32_wire_ms": v32,
                        "verify_1_wire_ms": timing(sample / "verify-1-wire.csv"),
                        "verify_32_container_ms": timing(sample / "verify-32-container.csv"),
                        "verify_1_container_ms": timing(sample / "verify-1-container.csv"),
                        "rss_gib": int(raw["rss_kib"]) / 2**20,
                        "base_field_elements": base_elements, "challenge_field_elements": ext_elements,
                        "merkle_hashes": hashes,
                    }
            if samples:
                scope = ("conditional root-inflated extension" if rate == "1/4" else
                         "two-opening interactive model with setup failure, ideal setup draws")
                data[key] = {
                    **aggregate(list(samples.values()), rel(path.parent), "paper measurement",
                                "wire proof with fixed public parameters", scope,
                                affinity=",".join(map(str, spec["cpus"]))),
                    "config": cfg["id"], "modeled_interactive_bits": cfg["modeled_interactive_bits"],
                    "native_rate": "1/2", "root_factor": cfg["factors"][0],
                    "queries": sum(cfg["queries"]), "queries_by_stage": ",".join(map(str, cfg["queries"])),
                    "weights": ",".join(map(str, cfg["weights"])),
                    "security_report": f"security/paper/{cfg['id']}.json", "binary_sha256": spec["binary_sha256"],
                }
    paired = defaultdict(int)
    for (key, _), schedules in pairings.items():
        if "S0" in schedules and "S2" in schedules:
            assert schedules["S0"] == schedules["S2"], f"mismatched shared input for {key}"
            paired[key] += 1
    for key, row in data.items():
        row["verified_paired_samples"] = paired[key[:4]]
    return data


def single_thread_results(failures):
    names = {**BASELINES, "hyperfold-rs": ("Goldilocks", "HyperFold[RS]"),
             "hyperfold-qa": ("M127", "HyperFold[QA]")}
    for path in sorted((ROOT / "raw/paper-single").glob("*/attempt-*/config.json")):
        cfg = json.loads(path.read_text())
        receipt = path.with_name("result.json")
        if not receipt.exists():
            continue
        result = json.loads(receipt.read_text())
        field, system = names[cfg["scheme"]]
        if result["status"] != "ok":
            failures.append(dict(family=system, profile=path.parent.parent.name,
                                 status=result["status"], source=rel(receipt)))
            continue
        assert len(cfg["cpus"]) == 1 and len(result["samples"]) == cfg["samples"]
        timings = [{"verify_1_native_ms": r["verify_ms"]} for r in result["samples"]]
        yield (field, system, "1/2", cfg["bits"]), {
            **distribution(timings, ("verify_1_native_ms",)), "verify_1_source": rel(path.parent),
            "verify_1_samples": len(timings), "verify_1_cpu": cfg["cpus"][0],
            "verify_1_boundary": ("decoded evaluation proof" if cfg["scheme"].startswith("hyperfold")
                                  else "native proof transcript"),
        }


def collect():
    failures = []
    rows = dict(archived_baselines())
    for key, row in prior_native():
        if key[1] == "WHIR":
            rows[key] = {**row, "data_origin": "prior verified run"}
    for key, row in prior_gust():
        if key[2] == "1/4" and row["status"] == "verified":
            rows[key] = {**row, "data_origin": "prior verified run", "native_rate": "1/2", "root_factor": 2,
                         "security_scope": "prior with-replacement root inflation, fixed query profile"}
    for key, row in fresh_baselines(failures):
        if row["status"] == "verified" or rows.get(key, {}).get("status") != "verified":
            rows[key] = row
    gust = fresh_gust(failures)
    for (*coords, schedule), row in gust.items():
        key = tuple(coords)
        if schedule == "S2" and key[1] != "Gust[QA]":
            rows[key] = row
    for key, row in single_thread_results(failures):
        rows[key].update(row)
    # Preserve the unsuccessful CLI setup attempts as provenance.
    for folder in sorted((ROOT / "raw").glob("paper-gust*initial-cli-failure")):
        for path in sorted(folder.glob("*/*/attempt-*/result.json")):
            failures.append(dict(family="Gust", profile=path.parents[2].name,
                                 sample=path.parents[1].name, status=json.loads(path.read_text())["status"],
                                 source=rel(path)))
    main = []
    for field, systems in FIELDS.items():
        for system, rate, bits in product(systems, ("1/2", "1/4"), SIZES):
            row = rows.get((field, system, rate, bits))
            if row is None:
                reason = ("no native rate-quarter profile in this cohort" if rate == "1/4" else
                          "no matched D3 parameter ledger" if system == "Quasar D3" else "pending measurement")
                row = dict(status="unavailable", reason=reason)
            main.append(dict(field=field, system=system, initial_rate=rate, bits=bits,
                             threads=32, **{k: v for k, v in row.items() if k != "threads"}))
    def ablations(qa):
        sizes = SIZES if qa else (24, 28)
        for base, system in NAMES.items():
            if (base == "qa") != qa:
                continue
            field = "M127" if base == "hfc" else "Goldilocks"
            for bits in sizes:
                for schedule in ("S0", "S2"):
                    row = gust.get((field, system, "1/2", bits, schedule), {"status": "pending"})
                    yield dict(field=field, system=system, initial_rate="1/2", bits=bits, schedule=schedule, **row)
    return main, list(ablations(False)), list(ablations(True)), failures


def main():
    main, ablations, generic, failures = collect()
    dump(OUTPUT / "paper_results.csv", main)
    dump(OUTPUT / "paper_rate_shifting.csv", ablations)
    dump(OUTPUT / "paper_generic_qa.csv", generic)
    dump(OUTPUT / "paper_failed_attempts.csv", failures)
    coverage = [{k: r.get(k, "") for k in ("field", "system", "initial_rate", "bits", "status", "data_origin",
                                           "samples", "statistic", "reason", "source", "security_report")}
                for r in main]
    dump(OUTPUT / "paper_coverage.csv", coverage)
    print(f"{sum(r['status'] == 'verified' for r in main)} / {len(main)} verified scaling cells")


if __name__ == "__main__":
    main()
