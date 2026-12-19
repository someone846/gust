#!/usr/bin/env python3
"""Run verified non-RS M127 baseline profiles absent from the archive."""

import argparse
import json
from pathlib import Path

from run import ROOT, fingerprint, parse_cpus, read_rows, run_process, write_json

WORKSPACE = ROOT.parent.parent
ARCHIVE = WORKSPACE / "quasar-usenix-artifact/data/raw/pcs_m127_raw.csv"
BINARY = ROOT / ".build/pcs-refresh-m127-baselines/target/release/gust-m127-baselines"


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--bits", nargs="+", type=int, default=[20, 22, 24, 26, 28, 30])
    p.add_argument("--schemes", nargs="+", choices=["basefold", "qapcs"], default=["qapcs", "basefold"])
    p.add_argument("--rates", nargs="+", type=int, choices=[2, 4], default=[2, 4])
    p.add_argument("--cpus", default="64-95")
    p.add_argument("--memory-gib", type=int, default=200)
    p.add_argument("--timeout", type=int, default=1000)
    p.add_argument("--run-dir", type=Path, default=ROOT / "raw/pcs-refresh-m127-baselines")
    p.add_argument("--binary", type=Path, default=BINARY)
    args = p.parse_args()
    cpus = parse_cpus(args.cpus)
    queries = {int(r["log_n"]): int(r["basefold_queries"]) for r in read_rows(ARCHIVE)
               if r["scheme"] == "BaseFold" and r["code_rate"] == "1/2" and r["verified"] == "True"}
    binary = args.binary.resolve()
    binary_sha256 = fingerprint(binary)
    for scheme in args.schemes:
        for bits in args.bits:
            for rate in args.rates:
                if scheme == "qapcs" and rate == 2:  # Reused from the archived observations.
                    continue
                name = f"{scheme}-n{bits}-r{rate}"
                path = args.run_dir / name
                path.mkdir(parents=True, exist_ok=True)
                result = path / "result.json"
                if result.exists():
                    print(f"{name} {json.loads(result.read_text())['status']} (saved)", flush=True)
                    continue
                measured = 1 if bits >= 28 else 3
                warmups = int(bits < 28)
                rss = path / "rss-kib.txt"
                command = ["/usr/bin/time", "-f", "%M", "-o", rss, binary, scheme, bits, len(cpus),
                           measured + warmups, rate, queries[bits] if scheme == "basefold" else 0]
                log = path / "run.log"
                status = run_process(command, cpus, log, args.timeout, args.memory_gib * 2**30)
                status.update(scheme=scheme, bits=bits, initial_rate=f"1/{rate}", cpus=cpus,
                              samples=measured, warmups=warmups, rlimit_as_gib=args.memory_gib,
                              binary_sha256=binary_sha256)
                if status["status"] == "ok":
                    runs = [json.loads(line[7:]) for line in log.read_text().splitlines()
                            if line.startswith("RESULT ")]
                    if len(runs) == measured + warmups and all(row["verified"] for row in runs):
                        write_json(path / "metrics.json", {
                            "rows": runs[warmups:], "process_hwm_kib": int(rss.read_text().strip()),
                        })
                    else:
                        status["status"] = "accounting_failure"
                write_json(result, status)
                print(f"{name} {status['status']}", flush=True)


if __name__ == "__main__":
    main()
