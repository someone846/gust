#!/usr/bin/env python3
"""Run and retain checked native BaseFold, Brakedown and Quasar D3 measurements."""

import argparse
import fcntl
from hashlib import sha256
import json
from pathlib import Path
import subprocess

from run import REPO, ROOT, fingerprint, parse_cpus, read_rows, run_process, write_json

KINDS = ("basefold-rs", "basefold-qa", "brakedown", "quasar-d3", "hyperfold-rs", "hyperfold-qa")


def revision(repo):
    return subprocess.check_output(["git", "-C", repo, "rev-parse", "HEAD"], text=True).strip()


def settings(args):
    work = args.sources
    basefold = work / "plonkish_basefold"
    shepherding = work / "results/shepherding"
    plonkish = shepherding / "revision/plonkish"
    archive = work / "quasar-usenix-artifact/data/raw/pcs_m127_raw.csv"
    params = args.quasar_parameters or shepherding / "security/quasar_d3_parameters.json"
    for name in args.schemes:
        if name.startswith("basefold"):
            variant = "rs-goldilocks" if name.endswith("-rs") else "qa-m127"
            example = "basefold_gold3_mixed" if name.endswith("-rs") else "basefold_m1272_qa"
            source = basefold / f"plonkish/plonkish_backend/examples/{example}.rs"
            table = work / "hyperfold-latest/results/basefold.csv"
            parameters = {int(row["k"]): [row["queries"]] for row in read_rows(table)
                          if row["variant"] == variant and row["queries"]}
            yield (name, basefold / f"plonkish/target/release/examples/{example}", revision(basefold),
                   fingerprint(source), parameters)
        elif name == "brakedown":
            matched = [r for r in read_rows(archive) if r["scheme"] == "Brakedown"
                       and r["device"] == "CPU" and r["code_rate"] == "1/2" and r["verified"] == "True"]
            parameters = {int(r["log_n"]): [r["row_log"], r["column_queries"], "1", r["code_distance"]]
                          for r in matched}
            commit, = {r["git_commit"] for r in matched}
            source = plonkish / "benchmark/examples/pcs_compare.rs"
            yield (name, plonkish / "target/release/examples/pcs_compare", commit,
                   fingerprint(source), parameters)
        elif name == "quasar-d3":
            d3 = shepherding / "revision/d3"
            parameters = {r["log2_N"]: [r["N1"].bit_length()-1, r["t"], r["q"]]
                          for r in json.loads(params.read_text())}
            binary = args.quasar_bin or d3 / "bin/quasar_d3"
            yield name, binary, (d3 / "source-commit.txt").read_text().strip(), fingerprint(params), parameters
        else:
            variant = "rs-goldilocks" if name.endswith("-rs") else "qa-m127"
            parameters = {int(r["k"]): [variant, r["queries"]]
                          for r in read_rows(ROOT / "raw/paper-archives/hyperfold.csv")
                          if r["variant"] == variant and r["r"] == "2" and r["c"] == "2"}
            binary = ROOT / ".build/paper-hyperfold/release/gust-compare-hyperfold"
            yield (name, binary, revision(work / "hyperfold-latest"),
                   fingerprint(REPO / "compare-hyperfold/src/main.rs"), parameters)


def run_case(args, cpus, name, binary, metadata, bits, profile, directory):
    directory.mkdir(parents=True, exist_ok=True)
    with (directory / ".lock").open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        previous = sorted(directory.glob("attempt-*/result.json"))
        identity = dict(scheme=name, bits=bits, cpus=cpus, profile=profile, samples=args.samples,
                        warmups=1, memory_gib=args.memory_gib, timeout_s=args.timeout)
        for path in previous:
            if json.loads(path.read_text())["status"] == "ok":
                old = json.loads(path.with_name("config.json").read_text())
                if any(old.get(k) != v for k, v in {**identity, "binary_sha256": metadata["binary_sha256"]}.items()):
                    raise ValueError(f"run settings changed for {directory}; use a different --run-dir")
                return
        if previous and not args.retry_failed:
            return
        out = directory / f"attempt-{len(previous)+1:03}"
        out.mkdir()
        write_json(out / "config.json", {**metadata, **identity})
        rss = out / "rss.kib"
        obs = out / "native.csv"
        # D3 warms up inside the native executable; others emit sample 0 as the warm-up.
        warmups = 1
        samples = args.samples + warmups
        limit = args.memory_gib * 2**30
        if name == "brakedown":
            call = [binary, "brakedown-calibrated", bits, 1, len(cpus), *profile]
            results, rows = [], []
            print(f"{name} n{bits} start", flush=True)
            for j in range(samples):
                log = out / f"native-{j}.log"
                rss = out / f"rss-{j}.kib"
                run = run_process(["/usr/bin/time", "-f", "%M", "-o", rss, *call],
                                  cpus, log, args.timeout, limit)
                results.append(run)
                if run["status"] != "ok":
                    break
                emitted = [json.loads(line.removeprefix("RESULT ")) for line in log.read_text().splitlines()
                           if line.startswith("RESULT ")]
                if len(emitted) != 1:
                    run.update(status="invalid_measurements", observed=len(emitted))
                    break
                receipt, = emitted
                if not receipt["verified"] or (receipt["row_log"], receipt["qa_queries"],
                                                receipt["projections"]) != tuple(map(int, profile[:3])):
                    run["status"] = "invalid_measurements"
                    break
                rows.append(dict(**receipt, rss_kib=int(rss.read_text()), sample=j))
            status = results[-1]["status"]
            result = {"status": status, "runs": results, "samples": rows[warmups:]}
            write_json(out / "result.json", result)
            print(f"{name} n{bits} {status}", flush=True)
            return
        if name.startswith("basefold"):
            call = [binary, bits, *profile, samples, len(cpus), "--hf-merkle"]
        elif name.startswith("hyperfold"):
            call = [binary, profile[0], bits, args.samples]
        else:
            seed = sha256(f"Gust-paper/quasar-d3/{bits}".encode()).hexdigest()
            call = [binary, bits, *profile, len(cpus), args.samples, seed, obs]
        print(f"{name} n{bits} start", flush=True)
        result = run_process(["/usr/bin/time", "-f", "%M", "-o", rss, *call], cpus, out / "native.log",
                             args.timeout, limit)
        if rss.exists() and rss.read_text().splitlines():
            result["rss_kib"] = int(rss.read_text().splitlines()[-1])
        if result["status"] == "ok":
            if name == "quasar-d3":
                emitted = read_rows(obs)
                rows = [r for r in emitted if r["warmup"] == "false"]
                valid = (sum(r["warmup"] == "true" for r in emitted) == warmups
                         and all(r["verified"] == "true" and r["setup_seed"] == seed
                                 and int(r["qa_queries"]) == profile[1] and int(r["rfc_queries"]) == profile[2]
                                 for r in emitted))
            else:
                emitted = [json.loads(line.removeprefix("RESULT ")) for line in (out/"native.log").read_text().splitlines()
                           if line.startswith("RESULT ")]
                rows = emitted[warmups:]
                expected = int(profile[-1])
                valid = all(r["verified"] is True and r["threads"] == len(cpus) and r["queries"] == expected
                            and (not name.startswith("basefold") or r["hf_merkle"] is True)
                            for r in emitted)
            if not valid or len(rows) != args.samples:
                result.update(status="invalid_measurements", observed=len(rows))
            else:
                result["samples"] = rows
        write_json(out / "result.json", result)
        print(f"{name} n{bits} {result['status']}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--schemes", nargs="+", choices=KINDS, required=True)
    parser.add_argument("--bits", nargs="+", type=int, default=(24, 26, 28))
    parser.add_argument("--cpus", default="64-95")
    parser.add_argument("--sources", type=Path, default=REPO.parent)
    parser.add_argument("--quasar-bin", type=Path)
    parser.add_argument("--quasar-parameters", type=Path)
    parser.add_argument("--run-dir", type=Path, default=ROOT / "raw/paper-native")
    parser.add_argument("--samples", type=int, default=3)
    parser.add_argument("--memory-gib", type=int, default=240)
    parser.add_argument("--timeout", type=int, default=1200)
    parser.add_argument("--retry-failed", action="store_true")
    args = parser.parse_args()
    cpus = parse_cpus(args.cpus)
    if min(args.samples, args.memory_gib, args.timeout) <= 0:
        parser.error("samples, time, and address-space limits must be positive")
    if any(s.startswith("hyperfold") for s in args.schemes) and len(cpus) != 1:
        parser.error("the supplemental HyperFold driver uses one physical core")
    for name, bin_path, commit, source_hash, profiles in settings(args):
        metadata = {"source_commit": commit, "driver_or_ledger_sha256": source_hash,
                    "source_commit_scope": "archive reference" if name == "brakedown" else "source reference",
                    "binary_sha256": fingerprint(bin_path)}
        for bits in args.bits:
            if bits not in profiles:
                print(f"{name} n{bits}: no matching native parameter profile", flush=True)
                continue
            run_case(args, cpus, name, bin_path, metadata, bits, profiles[bits], args.run_dir / f"{name}-n{bits}")


if __name__ == "__main__":
    main()
