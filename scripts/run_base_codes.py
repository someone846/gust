#!/usr/bin/env python3
"""Run SHIFT ablations with common data, and replay each proof on one core."""
import argparse
import csv
import os
import random
import subprocess
from pathlib import Path

from base_code_security import VARIANTS


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--bits", type=int, required=True)
    p.add_argument("--samples", nargs="+", type=int, default=[1, 2, 3])
    p.add_argument("--modes", nargs="+", choices=["fixed", "target"], default=["fixed", "target"])
    p.add_argument("--variants", nargs="+", choices=VARIANTS, default=list(VARIANTS))
    p.add_argument("--shift", type=Path, default=Path("target/release/hypershift"))
    p.add_argument("--qapcs", type=Path)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--schedules", type=Path, default=Path("results-base-codes/schedules.csv"))
    p.add_argument("--prover-cpus", default="24-31")
    p.add_argument("--verifier-cpu", default="24")
    p.add_argument("--threads", type=int, default=32)
    p.add_argument("--replay-reps", type=int, default=30)
    p.add_argument("--order-seed", type=int, default=808)
    args = p.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    with args.schedules.open() as f:
        schedules = {r["variant"]: r for r in csv.DictReader(f) if int(r["bits"]) == args.bits}
    env = os.environ | {"RAYON_NUM_THREADS": "1"}
    rng = random.Random(args.order_seed)
    with (args.out / "order.csv").open("w", buffering=1) as order:
        writer = csv.writer(order)
        writer.writerow(["sample", "mode", "variant", "order_seed", "prover_cpus", "replay_cpu"])
        for sample in args.samples:
            jobs = []
            for mode in args.modes:
                batch = [(mode, variant) for variant in args.variants
                         if not (mode == "fixed" and variant == "qa-fixed")]
                if mode == args.modes[-1] and args.qapcs:
                    batch.append(("native", "qapcs"))
                rng.shuffle(batch)
                jobs.extend(batch)
            for mode, variant in jobs:
                out = args.out / str(sample) / mode / variant
                writer.writerow([sample, mode, variant, args.order_seed, args.prover_cpus, args.verifier_cpu])
                pin = ["taskset", "-c", args.prover_cpus]
                if variant == "qapcs":
                    subprocess.run([*pin, args.qapcs.resolve(), "gold", str(args.bits), str(sample),
                                    str(args.threads), str(args.replay_reps), out], check=True,
                                   env=env | {"SHIFT_QAPCS_VERIFY_CPU": args.verifier_cpu})
                    continue
                base, expansion, reencode = VARIANTS[variant]
                cmd = [*pin, args.shift.resolve(), "prove", "--domain", "gold", "--bits", str(args.bits),
                       "--pow", schedules[variant]["pow"], "--threads", str(args.threads), "--sample",
                       str(sample), "--base-code", base, "--expansion", expansion, "--base-point",
                       "--verify-reps", "1", "--out", out]
                if reencode:
                    cmd.append("--reencode")
                if mode == "target":
                    cmd += ["--query-counts", schedules[variant]["target_queries"]]
                subprocess.run(cmd, check=True, env=env)
                subprocess.run(["taskset", "-c", args.verifier_cpu, args.shift.resolve(),
                                "verify", out/"instance.bin", "--samples", out/"replay.csv", "--reps", str(args.replay_reps)],
                               check=True, env=env)


if __name__ == "__main__":
    main()
