#!/usr/bin/env python3
"""Replay identical HFC-RS proofs across three generator-column backends."""

import argparse
from hashlib import sha256
import json

from parameters import ROOT, write_json
from run import parse_cpus, run_process

MODES = ("dense-columns", "independent-columns", "ab")


def find_proof(config, sample):
    for attempt in sorted((ROOT / "raw/clean" / config / f"sample-{sample}").glob("attempt-*")):
        result = attempt / "result.json"
        if result.exists() and json.loads(result.read_text())["status"] == "ok":
            return attempt / "instance.bin"
    return None


def measure(args, cpus, mode, count, bits, sample, profile, proof):
    kind = "profile" if profile else "clean"
    binary = ROOT / f".build/{'profile' if profile else 'verifier'}/release/gust"
    out = ROOT / f"raw/verifier/{kind}/n{bits}/sample-{sample}/{mode}-{count}"
    out.mkdir(parents=True, exist_ok=True)
    output = out / "result.json"
    proof_hash = sha256(proof.read_bytes()).hexdigest()
    if output.exists():
        return json.loads(output.read_text())["status"]
    command = ["/usr/bin/time", "-f", "%M", "-o", out / "rss-kib.txt", binary,
               "verify", proof, "--threads", count, "--backend", mode,
               "--samples", out / "timings.csv", "--reps", args.reps]
    if profile:
        command.extend(("--audit", out / "audit.csv"))
    result = run_process(command, cpus[:count], out / "verify.log", args.timeout, args.memory_gib * 2**30)
    result.update({
        "proof_sha256": proof_hash, "sample": sample, "backend": mode, "threads": count,
        "log2_n": bits, "profile": profile, "cpu_affinity": cpus[:count], "binary_sha256": sha256(binary.read_bytes()).hexdigest(),
    })
    write_json(output, result)
    print(f"{kind} n{bits} sample{sample} {mode} {count}: {result['status']}", flush=True)
    return result["status"]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--bits", type=int, nargs="+", default=[20, 24, 28])
    p.add_argument("--threads", type=int, nargs="+", default=[1, 4, 8, 16, 32])
    p.add_argument("--cpus", default="64-95")
    p.add_argument("--timeout", type=int, default=150)
    p.add_argument("--memory-gib", type=int, default=24)
    p.add_argument("--reps", type=int, default=5)
    args = p.parse_args()
    cpus = parse_cpus(args.cpus)
    if min(args.reps, *args.threads) <= 0 or max(args.threads) > len(cpus):
        p.error("invalid verifier thread or repetition count")
    for bits in args.bits:
        for sample in range(1, 4):
            proof = find_proof(f"hfc-rs-n{bits}-S2", sample)
            if proof is None:
                print(f"n{bits} sample{sample} missing proof", flush=True)
                continue
            for mode in MODES:
                for count in args.threads:
                    measure(args, cpus, mode, count, bits, sample, False, proof)
                measure(args, cpus, mode, 1, bits, sample, True, proof)


if __name__ == "__main__":
    main()
