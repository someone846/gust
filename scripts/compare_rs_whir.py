#!/usr/bin/env python3
"""Pair SHIFT base-code variants with the native WHIR benchmark."""
import argparse
import csv
import math
import os
import random
import subprocess
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = ROOT / "results-rs-whir"
METHODS = ("shift-rs", "shift-rs-direct", "whir")
SHIFT_CODES = {
    "shift-hfc": ("hfc-local", "hfc", "sparse"),
    "shift-rs": ("rs", "rs", "sparse"),
    "shift-rs-direct": ("rs-direct", "rs", "direct-rs"),
}


def rows(path):
    with path.open(newline="") as stream:
        return list(csv.DictReader(stream))


def write(path, records):
    with path.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(records[0]))
        writer.writeheader()
        writer.writerows(records)


def run(bits, out, samples, order_seed, methods):
    cpus, verify_cpu = {24: ("0-31", "0"), 26: ("32-63", "32")}[bits]
    shift = ROOT / "target/release/hypershift"
    whir = ROOT / "compare-whir/target/release/hypershift-compare-whir"
    schedules = {
        row["variant"]: row["target_queries"]
        for row in rows(ROOT / "results-base-codes/schedules.csv")
        if int(row["bits"]) == bits
    }
    env = os.environ | {"RAYON_NUM_THREADS": "1"}
    rng = random.Random(order_seed)
    home = out / str(bits)
    home.mkdir(parents=True, exist_ok=True)
    with (home / "order.csv").open("w", newline="", buffering=1) as stream:
        order = csv.writer(stream)
        order.writerow(("sample", "method", "order_seed", "prover_cpus", "verify_cpu"))
        for sample in samples:
            for variant in rng.sample(methods, len(methods)):
                order.writerow((sample, variant, order_seed, cpus, verify_cpu))
                dest = home / str(sample) / variant
                dest.mkdir(parents=True, exist_ok=True)
                if variant == "whir":
                    prove = [whir, "matched", str(bits), str(sample), "32", dest]
                    verify = [whir, "matched-verify", str(bits), str(sample), dest]
                else:
                    schedule, base, expansion = SHIFT_CODES[variant]
                    prove = [shift, "prove", "--domain", "gold", "--bits", str(bits),
                             "--pow", "20", "--threads", "32", "--sample", str(sample),
                             "--base-code", base, "--expansion", expansion, "--query-counts",
                             schedules[schedule], "--verify-reps", "1", "--out", dest]
                    verify = [shift, "verify", dest/"instance.bin", "--samples", dest/"verify-pinned.csv"]
                with (dest / "run.log").open("w") as log:
                    subprocess.run(["taskset", "-c", cpus, *prove], stdout=log,
                                   stderr=subprocess.STDOUT, env=env, check=True)
                    subprocess.run(["taskset", "-c", verify_cpu, *verify], stdout=log,
                                   stderr=subprocess.STDOUT, env=env, check=True)


def summarize(out, methods):
    summary, raw = [], []
    for bits in (24, 26):
        dirs = sorted(p for p in (out / str(bits)).iterdir() if p.name.isdigit())
        by_method = {method: [] for method in methods}
        full_verify = {method: [] for method in methods}
        for sample in dirs:
            claimed = (sample/"whir"/"claimed-value.bin").read_bytes()
            assert len(claimed) == 24
            for method in methods:
                dest = sample/method
                row, = rows(dest/"run.csv")
                assert row["threads"] == "32" and int(row["sample"]) == int(sample.name)
                assert int(row["bits"]) == bits
                if method != "whir":
                    statement, = rows(dest/"statement.csv")
                    value = b"".join(int(statement[f"value{i}"]).to_bytes(8, "little") for i in range(3))
                    assert statement["point_kind"] == "extension" and value == claimed, dest
                size = {k: int(row[k]) for k in ("commit_bytes", "proof_bytes", "total_bytes", "rss_kib")}
                assert size["commit_bytes"] + size["proof_bytes"] == size["total_bytes"]
                times = [float(v["verify_ms"]) for v in rows(dest/"verify-pinned.csv")]
                assert len(times) == 30
                record = dict(bits=bits, sample=int(sample.name), method=method, threads=32,
                              commit_ms=float(row["commit_ms"]), open_ms=float(row["open_ms"]),
                              prover_ms=float(row["commit_ms"])+float(row["open_ms"]),
                              verify_ms=median(times), verify_p95_ms=sorted(times)[28],
                              verify_runs=len(times), serialize_ms=float(row["serialize_ms"]), **size)
                raw.append(record)
                by_method[method].append(record)
                full_verify[method].extend(times)
        for method, records in by_method.items():
            times = sorted(full_verify[method])
            cols = ("commit_ms","open_ms","prover_ms","serialize_ms","commit_bytes",
                    "proof_bytes","total_bytes","rss_kib")
            summary.append(dict(bits=bits, method=method, proofs=len(records), verify_runs=len(times),
                                verify_ms=median(times), verify_p95_ms=times[math.ceil(.95*len(times))-1],
                                **{k: median(r[k] for r in records) for k in cols}))
    write(out/"raw-runs.csv", raw)
    write(out/"summary.csv", summary)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("run", "summarize"))
    parser.add_argument("--out", type=Path)
    parser.add_argument("--with-hfc", action="store_true", help="also run SHIFT-HFC local unmixing")
    parser.add_argument("--bits", type=int, choices=(24, 26))
    parser.add_argument("--samples", nargs="+", type=int, default=(1, 2, 3))
    parser.add_argument("--order-seed", type=int, default=961)
    args = parser.parse_args()
    methods = ("shift-hfc", *METHODS) if args.with_hfc else METHODS
    out = args.out or (ROOT / "results-shift-whir" if args.with_hfc else DEFAULT_OUT)
    if args.mode == "summarize":
        summarize(out.resolve(), methods)
    else:
        if args.bits is None:
            parser.error("run requires --bits")
        run(args.bits, out.resolve(), args.samples, args.order_seed, methods)
