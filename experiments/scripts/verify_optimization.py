#!/usr/bin/env python3
"""Replay matching proof bytes with old and new Gust verifier builds."""

import argparse
import csv
import hashlib
import json
import os
from pathlib import Path
import statistics
import subprocess

from parameters import ROOT

REPO = ROOT.parent


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_csv(path):
    with path.open(newline="") as stream:
        return list(csv.DictReader(stream))


def median(rows, field):
    return statistics.median(float(row[field]) for row in rows if field in row)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--before", type=Path, default=ROOT / ".build/verifier-optimization-before/gust")
    parser.add_argument("--after", type=Path, default=REPO / "target/release/gust")
    parser.add_argument("--profile", type=Path, default=ROOT / ".build/verifier-optimization-profile/release/gust")
    parser.add_argument("--out", type=Path, default=ROOT / "verifier-optimization")
    parser.add_argument("--cpu", type=int, default=96)
    parser.add_argument("--bits", nargs="+", type=int, default=[20, 24, 26, 28])
    parser.add_argument("--reps", type=int, default=25)
    args = parser.parse_args()
    if args.cpu not in os.sched_getaffinity(0) or args.reps < 3:
        parser.error("select one available CPU and at least three timing repetitions")
    args.out.mkdir()
    (args.out / "environment.json").write_text(json.dumps({
        "cpu": args.cpu, "threads": 1, "repetitions": args.reps,
        "binary_sha256": {name: digest(getattr(args, name)) for name in ("before", "after", "profile")},
    }, indent=2) + "\n")
    summaries = []

    def run(proof, base, bits, schedule, seed, name, binary, backend, boundary, reps, audit):
        out = args.out / "raw" / base / str(bits) / schedule / str(seed) / boundary / name
        out.mkdir(parents=True)
        argv = ["taskset", "-c", str(args.cpu), "/usr/bin/time", "-f", "%M", "-o", str(out / "rss.txt"),
                str(binary.resolve()), "verify", str(proof), "--threads", "1", "--reps", str(reps),
                "--samples", str(out / "timings.csv")]
        if backend:
            argv.extend(("--backend", backend))
        if boundary == "container":
            argv.append("--include-container-parse")
        if audit:
            argv.extend(("--audit", str(out / "audit.csv")))
        with (out / "run.log").open("w") as log:
            subprocess.run(argv, stdout=log, stderr=subprocess.STDOUT, check=True)
        rows = read_csv(out / "timings.csv")
        meta = read_csv(out / "timings.meta.csv")[0]
        stat = {"base": base, "bits": bits, "schedule": schedule, "sample": seed, "boundary": boundary,
                "mode": name, "proof_sha256": digest(proof), "proof_bytes": meta["proof_bytes"],
                "verify_median_ms": median(rows, "verify_ms"),
                "verify_min_ms": min(float(row["verify_ms"]) for row in rows),
                "verify_max_ms": max(float(row["verify_ms"]) for row in rows),
                "first_verify_ms": meta["first_verify_ms"], "envelope_ms": meta["envelope_ms"],
                "process_rss_kib": (out / "rss.txt").read_text().strip(),
                "verifier_cache_bytes": meta.get("verifier_cache_bytes", 0)}
        for key in ("history_ms", "right_native_ms", "rs_terminal_ms", "rs_factors_ms"):
            stat[key] = median(rows, key) if key in rows[0] else ""
        summaries.append(stat)
        return out

    for base in ("rs", "hfc-rs"):
        hot_modes = (
            [("before", args.before, None), ("horner", args.after, "rs-horner"),
             ("lookup", args.after, "rs-lookup"), ("coset", args.after, "rs-coset"), ("after", args.after, None)]
            if base == "rs" else
            [("before", args.before, None), ("uncached", args.after, "ab-uncached"), ("after", args.after, None)]
        )
        for bits in args.bits:
            for schedule in ("S0", "S2"):
                for seed in (1, 2, 3):
                    proof = (ROOT / "raw/clean" / f"{base}-n{bits}-{schedule}"
                             / f"sample-{seed}/attempt-001/instance.bin")
                    modes = hot_modes[seed - 1:] + hot_modes[:seed - 1]
                    hot = [run(proof, base, bits, schedule, seed, name, binary, backend, "proof", args.reps, True)
                           for name, binary, backend in modes]
                    for filename in ("audit.queries.csv", "audit.claim.csv"):
                        reference = (hot[0] / filename).read_bytes()
                        assert all((case / filename).read_bytes() == reference for case in hot)
                    tree_keys = ("root", "sibling_stream", "indices")
                    trees = [[tuple(tree[key] for key in tree_keys) for tree in read_csv(case / "audit.trees.csv")]
                             for case in hot]
                    assert all(tree == trees[0] for tree in trees)
                    if bits == max(args.bits) and schedule == "S2":
                        for name, binary, backend in hot_modes:
                            if name in ("before", "after"):
                                run(proof, base, bits, schedule, seed, name, binary, backend, "container", 5, False)
                            if name != "before":
                                run(proof, base, bits, schedule, seed, name, args.profile, backend, "profile", 15, True)
                    print(f"{base} n{bits} {schedule} sample {seed}", flush=True)
    with (args.out / "samples.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=summaries[0])
        writer.writeheader()
        writer.writerows(summaries)


if __name__ == "__main__":
    main()
