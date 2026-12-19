#!/usr/bin/env python3
"""Run independently warmed native wire measurements for WHIR and HyperFold."""

import argparse
import fcntl
import json
from pathlib import Path
from statistics import median

from final_parameters import REPORTS
from paper_baselines import revision
from run import ROOT, REPO, fingerprint, parse_cpus, read_rows, run_process, write_json


def measure(case, threads, cpus, binary, directory):
    scheme = case["scheme"]
    bits, rate = case["log2_n"], int(case["initial_rate"][-1])
    attempt = directory / f"attempt-{1+len(list(directory.glob('attempt-*'))):03}"
    attempt.mkdir()
    source_dir, driver_name = {
        "whir": ("whir", "compare-whir/src/main.rs"),
        "basefold-rs": ("plonkish_basefold", "compare-basefold/src/main.rs"),
    }.get(scheme, ("hyperfold-latest", "compare-hyperfold/src/bin/final.rs"))
    source = REPO.parent / source_dir
    driver = REPO / driver_name
    identity = {
        "scheme": scheme, "cpus": cpus, "numa_memory_policy": "default first-touch",
        "binary_sha256": fingerprint(binary), "source_commit": revision(source),
        "driver_sha256": fingerprint(driver), "profile": case,
    }
    write_json(attempt / "config.json", identity)
    runs, samples = [], []
    for sample in range(4):
        out = attempt / ("warmup-0" if not sample else f"sample-{sample}")
        out.mkdir()
        seed = 26012000 + sample
        if scheme == "whir":
            command = [binary, "final-pow0", bits, seed, threads, out, rate.bit_length()-1, 110]
        elif scheme == "basefold-rs":
            command = [binary, bits, case["query_count"], seed, threads]
        else:
            variant = "rs-goldilocks" if scheme.endswith("-rs") else "qa-m127"
            command = [binary, variant, bits, rate, threads, case["query_count"]]
        receipt = run_process(["/usr/bin/time", "-f", "%M", "-o", out / "rss.kib", *command],
                              cpus, out / "native.log", 1800, 360 * 2**30)
        runs.append(receipt)
        if receipt["status"] != "ok":
            break
        if scheme == "whir":
            row, = read_rows(out / "run.csv")
            scope, = read_rows(out / "scope.csv")
            if int(scope["row_queries"]) != case["query_count"] or int(row["max_pow"]) != 0:
                raise ValueError(f"WHIR execution does not match {case['id']}")
            measurement = dict(row, setup_ms=scope["setup_ms"], queries=scope["row_queries"],
                               verify_ms=median(float(x["verify_ms"]) for x in read_rows(out / "verify-32.csv")),
                               verify_1_ms=median(float(x["verify_ms"]) for x in read_rows(out / "verify.csv")),
                               commitment_bytes=int(row["commit_bytes"]), proof_bytes=int(scope["wire_proof_file_bytes"])
                               - int(row["commit_bytes"]), verified=True, input_seed=seed)
            measurement["open_ms"] = float(row["open_ms"]) + float(row["serialize_ms"])
            wire = out / "whir-proof.bin"
            receipt["wire_sha256"] = fingerprint(wire)
            wire.unlink()
        else:
            measurement, = [json.loads(line.removeprefix("RESULT ")) for line in (out / "native.log").read_text().splitlines()
                             if line.startswith("RESULT ")]
            if not measurement["verified"] or measurement["queries"] != case["query_count"]:
                raise ValueError(f"HyperFold execution does not match {case['id']}")
            if scheme == "basefold-rs":
                if measurement["rate_denominator"] != rate:
                    raise ValueError("BaseFold rate differs from the audit")
            else:
                measurement["input_seed"] = "message [27; 32], challenge [28; 32]"
                measurement["setup_seed"] = "[42; 32]"
        measurement["rss_kib"] = int((out / "rss.kib").read_text())
        measurement["sample"] = sample
        write_json(out / "measurement.json", measurement)
        if sample:
            samples.append(measurement)
    status = runs[-1]["status"]
    write_json(attempt / "result.json", {"status": status, "runs": runs, "samples": samples})
    print(f"{case['id']} {status}, {len(samples)} formal samples", flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--schemes", nargs="+", choices=("whir", "hyperfold-rs", "hyperfold-qa", "basefold-rs"), required=True)
    args = p.parse_args()
    directory = ROOT / "raw/final-native"
    profiles = json.loads((REPORTS / "native_profiles.json").read_text())
    cpus = parse_cpus("64-95")
    order = {20: 0, 24: 1, 28: 2, 26: 3}
    for case in sorted(profiles, key=lambda row: (row["initial_rate"], order[row["log2_n"]])):
        scheme = case["scheme"]
        if scheme not in args.schemes or case.get("availability") == "unsupported":
            continue
        if scheme == "basefold-rs" and case["initial_rate"] != "1/4":
            continue
        binary = REPO / {
            "whir": "compare-whir/target/release/hypershift-compare-whir",
            "basefold-rs": "experiments/.build/basefold/release/gust-compare-basefold",
        }.get(scheme, "experiments/.build/paper-hyperfold/release/final")
        trial = directory / case["id"]
        trial.mkdir(parents=True, exist_ok=True)
        with Path("/tmp/gust-cpus-64-95.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            if any(json.loads(result.read_text())["status"] == "ok"
                   for result in trial.glob("attempt-*/result.json")):
                continue
            print(f"{case['id']} start", flush=True)
            measure(case, len(cpus), cpus, binary, trial)


if __name__ == "__main__":
    main()
