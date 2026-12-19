#!/usr/bin/env python3
"""Replay the final Gust cohorts with a common physical-core selection."""

import argparse
import json
from pathlib import Path
import subprocess
import sys

from parameters import ROOT


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", nargs="+", choices=("rs", "hfc-rs", "hfc", "qa"), required=True)
    parser.add_argument("--bits", nargs="+", type=int, default=(20, 22, 24, 26, 28, 30))
    parser.add_argument("--rate", choices=("1/2", "1/4"), default="1/2")
    parser.add_argument("--schedules", nargs="+", choices=("S0", "S2"), default=("S0", "S2"))
    parser.add_argument("--cpus", default="64-95")
    parser.add_argument("--gold", type=Path, default=ROOT / ".build/paper-gold/release/gust")
    parser.add_argument("--m127", type=Path, default=ROOT / ".build/paper-m127/release/gust")
    parser.add_argument("--large-samples", type=int, default=2)
    parser.add_argument("--verify-reps", type=int, default=10)
    args = parser.parse_args()
    configs = ROOT / "configs/paper.json"
    selected = [p for p in json.loads(configs.read_text()) if p["base"] in args.base
                and p["log2_n"] in args.bits and p["initial_rate"] == args.rate
                and p["schedule"] in args.schedules]
    for big in (False, True):
        for base in args.base:
            ids = [p["id"] for p in selected if p["base"] == base and (p["log2_n"] == 30) == big]
            if not ids:
                continue
            output = "paper-gust" + ("-n30" if big else "") + ("-r4" if args.rate == "1/4" else "")
            call = [sys.executable, str(ROOT / "scripts/run.py"), "--configs", str(configs),
                    "--binary", str(args.m127 if base == "hfc" else args.gold),
                    "--run-dir", str(ROOT / "raw" / output), "--cpus", args.cpus,
                    "--timeout", "1800" if big else "720", "--memory-gib", "185" if big else "85",
                    "--samples", str(args.large_samples) if big else "3",
                    "--verify-reps", str(args.verify_reps), "--ids", *ids]
            if big:
                call.append("--no-warmup")
            if base in ("hfc", "hfc-rs"):
                call.append("--rank-one")
            subprocess.run(call, check=True)


if __name__ == "__main__":
    main()
