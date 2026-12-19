#!/usr/bin/env python3
"""Measure available baseline entry points and preserve their native security scope."""

import argparse
import csv
from hashlib import sha256
import json
from pathlib import Path
import re

from parameters import ROOT, write_json
from run import REPO, parse_cpus, read_rows, run_process

WORKSPACE = REPO.parent
BINARIES = {
    "whir": REPO / "compare-whir/target/release/hypershift-compare-whir",
    "hyperfold-rs": WORKSPACE / "hyperfold-latest/target/release/bench",
    "hyperfold-qa": WORKSPACE / "hyperfold-latest/target/release/bench",
    "binius": WORKSPACE / "binius/target/release/examples/pcs_compare",
    "basefold": WORKSPACE / "plonkish_basefold/plonkish/target/release/examples/basefold_m127_khatam",
    "flock": ROOT / ".build/flock/target/challenge/examples/gust_pcs_compare",
}
SCOPE = {
    "whir": "native single-opening Johnson RBR; PoW zero; not a two-adaptive-opening certification",
    "hyperfold-rs": "native certified configuration and decoded-object verification; security scope differs",
    "hyperfold-qa": "native certified configuration and decoded-object verification; security scope differs",
    "binius": "native FRI query-security target 100, no full PCS or ROM certificate evaluated",
    "basefold": "native conditional interactive one-opening estimate; setup seed fixed",
    "flock": "native F128 Ligerito level bounds with both kinds of grinding zero; no full PCS union",
}


def take_metrics(case, out, log, native_trials):
    if case == "flock":
        from statistics import median
        row = json.loads((out / "flock.json").read_text())
        runs = read_rows(out / "verify.csv")
        for threads in (1, 32):
            for parsing in ("false", "true"):
                key = f"verify_{threads}" + ("_parsed_ms" if parsing == "true" else "_ms")
                row[key] = median(float(r["verify_ms"]) for r in runs
                                  if r["threads"] == str(threads) and r["parsing"] == parsing)
        assert int(row["total_bytes"]) == sum((out / f).stat().st_size for f in ("proof.bin", "commitment.bin"))
        return row
    if case == "whir":
        row = read_rows(out / "run.csv")[0] | read_rows(out / "scope.csv")[0]
        assert int(row["total_bytes"]) + 8 == (out / "whir-proof.bin").stat().st_size
        assert int(row["max_pow"]) == 0
        from statistics import median
        row["verify_1_ms"] = median(float(r["verify_ms"]) for r in read_rows(out / "verify.csv"))
        row["verify_32_ms"] = median(float(r["verify_ms"]) for r in read_rows(out / "verify-32.csv"))
        return row
    if case.startswith("hyperfold"):
        row = read_rows(out / "hyperfold.csv")[0]
        row["total_bytes"] = row["proof_size_bytes"]
        row["proof_bytes"] = row["eval_proof_bytes"]
        row["commit_bytes"] = row["commitment_bytes"]
        row["verify_32_ms"] = row["verify_ms"]
        return row
    rows = [json.loads(line.removeprefix("RESULT ")) for line in log.splitlines()
            if line.startswith("RESULT ")]
    if len(rows) != native_trials or not all(r["verified"] for r in rows):
        raise ValueError("expected verified native repetitions")
    row = rows[-1]
    row["verify_32_ms"] = row["verify_ms"]
    if case == "basefold":
        line = next(line for line in log.splitlines() if line.startswith("PARAMETERS "))
        row["actual_security"] = json.loads(line.removeprefix("PARAMETERS "))
        row["total_bytes"] = row["proof_bytes"]
        del row["proof_bytes"]
    else:
        # The commitment is a separate observed digest, not part of the transcript bytes.
        row["commit_bytes"] = 32
        row["total_bytes"] = row["proof_bytes"] + row["commit_bytes"]
    write_json(out / "native-repetitions.json", rows)
    return row


def execute(args, cpus, case, bits, sample, out):
    binary = args.basefold_binary if case == "basefold" and args.basefold_binary else BINARIES[case]
    if case == "binius" and args.binius_binary is not None:
        binary = args.binius_binary
    if not binary.is_file():
        return {"status": "missing_binary"}
    single_trial = (args.binius_single_trial and case == "binius") or (
        args.basefold_single_trial and case == "basefold")
    native_trials = 1 if single_trial else 2
    if case == "whir":
        mode = "matched-pow0-rate4" if args.rate_den == 4 else "matched-pow0"
        native = [binary, mode, bits, 26012000 + sample, len(cpus), out]
    elif case.startswith("hyperfold"):
        field, backend = ("goldilocks", "rs") if case.endswith("rs") else ("m127", "qa")
        native = [binary, "--mu", bits, "--r", 2, "--c", args.rate_den, "--fields", field,
                  "--backends", backend, "--threads", len(cpus), "--repetitions", 1,
                  "--output", out / "hyperfold.csv"]
    elif case == "flock":
        native = [binary, bits, 26012000 + sample, len(cpus), out]
        if args.rate_den == 4:
            native.append(4)
    else:
        native = [binary, bits, native_trials, len(cpus)]
        if case == "binius" and (args.rate_den == 4 or args.binius_device_arena is not None
                                 or args.binius_fold_arity is not None):
            native.append(args.rate_den)
            if args.binius_device_arena is not None or args.binius_fold_arity is not None:
                native.append(args.binius_device_arena or 8)
            if args.binius_fold_arity is not None:
                native.append(args.binius_fold_arity)
    command = ["/usr/bin/time", "-f", "%M", "-o", out / "rss-kib.txt", *native]
    process = run_process(command, cpus, out / "run.log", args.timeout, args.memory_gib * 2**30)
    process.update({
        "binary_sha256": sha256(binary.read_bytes()).hexdigest(), "scope": SCOPE[case],
        "rlimit_as_gib": args.memory_gib, "numa_memory_policy": "default first-touch",
    })
    if process["status"] == "ok":
        try:
            log = (out / "run.log").read_text()
            row = take_metrics(case, out, log, native_trials)
            row.update({
                "baseline": case, "log2_n": bits, "runner_sample": sample,
                "initial_rate": f"1/{args.rate_den}" if case != "flock" else f"1/{2**row['actual_security'][0]['log_inv_rate']}",
                "process_hwm_kib": int((out / "rss-kib.txt").read_text().strip()),
                "security_scope": SCOPE[case], "equal_security_comparison": False,
                "build_scope": ("cached Release binary; fresh timings" if case == "basefold"
                                and args.basefold_binary is None else "rebuilt Release"),
            })
            write_json(out / "metrics.json", row)
        except (OSError, ValueError, KeyError, AssertionError, StopIteration) as error:
            process.update(status="accounting_failure", error=str(error))
    return process


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", nargs="+", choices=sorted(BINARIES),
                        default=[name for name in BINARIES if name != "flock"])
    parser.add_argument("--bits", nargs="+", type=int, default=[20])
    parser.add_argument("--rate-den", type=int, choices=(2, 4), default=2)
    parser.add_argument("--cpus", default="64-95")
    parser.add_argument("--samples", type=int, default=3)
    parser.add_argument("--timeout", type=int, default=180)
    parser.add_argument("--memory-gib", type=int, default=24)
    parser.add_argument("--basefold-binary", type=Path)
    parser.add_argument("--run-dir", type=Path, default=ROOT / "raw/baselines")
    parser.add_argument("--binius-single-trial", action="store_true")
    parser.add_argument("--binius-binary", type=Path)
    parser.add_argument("--binius-device-arena", type=int)
    parser.add_argument("--binius-fold-arity", type=int)
    parser.add_argument("--basefold-single-trial", action="store_true")
    parser.add_argument("--no-warmup", action="store_true")
    parser.add_argument("--binius-warmup-log", type=Path,
                        help="reuse a verified warm-up at this size from an earlier Binius process")
    args = parser.parse_args()
    cpus = parse_cpus(args.cpus)
    if len(cpus) != 32:
        parser.error("native HyperFold runner and output schema use 32 threads")
    if args.rate_den == 4 and "basefold" in args.baseline:
        parser.error("this BaseFold driver uses a fixed half rate")
    if args.binius_device_arena is not None and args.binius_device_arena <= 0:
        parser.error("Binius device arena factor must be positive")
    if args.binius_fold_arity is not None and args.binius_fold_arity <= 0:
        parser.error("Binius fold arity must be positive")
    if args.binius_warmup_log is not None:
        if args.baseline != ["binius"] or len(args.bits) != 1 or not args.binius_single_trial:
            parser.error("warm-up reuse requires one size of Binius in single-trial mode")
        verified = [json.loads(line.removeprefix("RESULT "))
                    for line in args.binius_warmup_log.read_text().splitlines()
                    if line.startswith("RESULT ")]
        if not any(row["verified"] and row["k"] == args.bits[0] and row["threads"] == len(cpus)
                   for row in verified):
            parser.error("no verified Binius warm-up for that size and thread count")
        write_json(ROOT / "logs/binius-reused-warmup.json", {
            "log": str(args.binius_warmup_log), "verified_repetitions": verified,
        })
    for bits in args.bits:
        for case in args.baseline:
            if not 20 <= bits <= 30 or bits % 2:
                parser.error("select even primary sizes from 20 to 30")
            first = int(args.binius_warmup_log is not None or args.no_warmup)
            for sample in range(first, args.samples + 1):
                out = args.run_dir / f"{case}-n{bits}" / (
                    "warmup-0" if sample == 0 else f"sample-{sample}"
                )
                out.mkdir(parents=True, exist_ok=True)
                result_file = out / "result.json"
                if result_file.exists():
                    if json.loads(result_file.read_text())["status"] == "ok":
                        continue
                    break
                result = execute(args, cpus, case, bits, sample, out)
                write_json(result_file, result)
                print(f"{case} n{bits} sample{sample}: {result['status']}", flush=True)
                if result["status"] != "ok":
                    break


if __name__ == "__main__":
    main()
