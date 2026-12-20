#!/usr/bin/env python3
"""Run isolated, resumable Gust experiments. Each recorded attempt keeps its logs."""

import argparse
import csv
import fcntl
from hashlib import sha256
import json
import os
from pathlib import Path
import resource
import signal
import subprocess
import time

from parameters import ROOT, write_json

REPO = ROOT.parent


def parse_cpus(spec):
    cpus = []
    for piece in spec.split(","):
        first, *last = map(int, piece.split("-"))
        cpus.extend(range(first, last[0] + 1) if last else [first])
    if not cpus or len(set(cpus)) != len(cpus) or not set(cpus) <= os.sched_getaffinity(0):
        raise ValueError("the processor list must contain distinct allowed CPUs")
    def topology(cpu, key):
        return Path(f"/sys/devices/system/cpu/cpu{cpu}/topology/{key}").read_text().strip()
    physical = {(topology(cpu, "physical_package_id"), topology(cpu, "core_id")) for cpu in cpus}
    if len(physical) != len(cpus):
        raise ValueError("select at most one hardware thread from each physical core")
    return cpus


def read_rows(path):
    with path.open(newline="") as stream:
        return list(csv.DictReader(stream))


def fingerprint(path):
    return sha256(path.read_bytes()).hexdigest()


def run_process(args, cpus, output, timeout, limit):
    argv = ["taskset", "-c", ",".join(map(str, cpus)), *map(str, args)]
    def set_limit():
        resource.setrlimit(resource.RLIMIT_AS, (limit, limit))
    start = time.monotonic()
    with output.open("w") as stream:
        wait = subprocess.Popen(argv, stdout=stream, stderr=subprocess.STDOUT,
                                preexec_fn=set_limit, start_new_session=True)
        try:
            code = wait.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            os.killpg(wait.pid, signal.SIGKILL)
            wait.wait()
            return {"status": "timeout", "argv": argv, "elapsed_s": time.monotonic() - start}
    log = output.read_text(errors="replace")
    status = "ok"
    if code:
        if "allocation of" in log or "Cannot allocate memory" in log:
            status = "allocation_failure"
        elif code < 0:
            status = "terminated"
        else:
            status = "process_error"
    return {"status": status, "exit_code": code, "argv": argv, "elapsed_s": time.monotonic() - start}


def sampled_instance(args, config, cpus, key, out):
    number = int(key.split("-")[-1])
    command = [
        args.binary, "prove", "--domain", config["domain"], "--base-code", config["base"],
        "--bits", config["log2_n"], "--pow", config["pow"], "--threads", len(cpus),
        "--sample", 26012000 + number, "--setup-seed", 26012100 + number,
        "--factors", ",".join(map(str, config["factors"])),
        "--weights", ",".join(map(str, config["weights"])),
        "--query-counts", ",".join(map(str, config["queries"])),
        "--verify-reps", args.verify_reps, "--out", out,
    ]
    if "expansion" in config:
        # Security/configuration reports use the descriptive name
        # `distinct-sparse`, while the release CLI accepts `sparse`.
        expansion = {"distinct-sparse": "sparse"}.get(
            config["expansion"], config["expansion"]
        )
        command.extend(("--expansion", expansion))
    if args.reencode:
        command.append("--reencode")
    if args.rank_one:
        command.append("--rank-one")
    if args.precompute_sparse:
        command.append("--precompute-sparse")
    limit = args.memory_gib * 2**30
    generation = run_process(command, cpus, out / "prove.log", args.timeout, limit)
    record = {"status": generation["status"], "generation": generation, "verification": {}}
    if generation["status"] != "ok":
        return record
    wire = (out / "instance.bin").read_bytes()
    slots = 6 if config["log2_n"] == 30 else 5
    version = b"GUST0004" if slots == 6 else b"GUST0003"
    if not wire.startswith(version):
        raise ValueError(f"unexpected proof container in {out}")
    field_bytes, challenge_bytes = (16, 32) if config["domain"] == "m127" else (8, 24)
    seed_start = 8 + field_bytes + 2
    header = seed_start + 32 + 2 + 5 * slots
    commit = wire[header:header + 32 + 2 * challenge_bytes]
    record.update({
        "commitment_sha256": sha256(commit).hexdigest(), "root_hex": commit[:32].hex(),
        "setup_seed_hex": wire[seed_start:seed_start + 32].hex(), "instance_sha256": sha256(wire).hexdigest(),
    })
    for count in args.verifier_threads:
        for parse in ((False,) if args.wire_only else (False, True)):
            name = f"verify-{count}-" + ("container" if parse else "wire")
            command = [
                args.binary, "verify", out / "instance.bin", "--threads", count,
                "--reps", args.verify_reps, "--samples", out / f"{name}.csv",
            ]
            if parse:
                command.append("--include-container-parse")
            result = run_process(command, cpus[:count], out / f"{name}.log", args.timeout, limit)
            record["verification"][name] = result
            if result["status"] != "ok":
                record["status"] = "verification_" + result["status"]
    rows = read_rows(out / "run.csv")
    layers = read_rows(out / "layers.csv")
    rate = f"1/{int(layers[0]['n']) // int(layers[0]['k'])}"
    if (len(rows) != 1 or [int(layer["queries"]) for layer in layers] != config["queries"]
            or rate != config.get("initial_rate", "1/2")
            or len(wire) != header + challenge_bytes * (config["log2_n"] + 1) + int(rows[0]["total_bytes"])
            or sum(int(layer[key]) for layer in layers for key in (
                "leaf_bytes", "path_bytes", "protocol_bytes",
            )) != int(rows[0]["total_bytes"])):
        raise ValueError(f"proof accounting or configuration mismatch in {out}")
    return record


def execute(args, config, cpus, identity):
    suffix = "-reencode" if args.reencode else ""
    if args.rank_one:
        suffix += "-rank-one"
    if args.precompute_sparse:
        suffix += "-pregen"
    directory = args.run_dir / (config["id"] + suffix)
    directory.mkdir(parents=True, exist_ok=True)
    with (directory / ".lock").open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        spec = directory / "config.json"
        contents = {"config": config, **identity}
        if spec.exists() and json.loads(spec.read_text()) != contents:
            raise ValueError(f"run settings changed for {directory}; use a separate --run-dir")
        write_json(spec, contents)
        warmups = () if args.no_warmup else ("warmup-0",)
        for sample in (*warmups, *(f"sample-{j}" for j in range(1, args.samples + 1))):
            trial = directory / sample
            completed = sorted(trial.glob("attempt-*/result.json"))
            if any(json.loads(p.read_text())["status"] == "ok" for p in completed):
                continue
            if completed and not args.retry_failed:
                break
            trial.mkdir(exist_ok=True)
            version = 1 + len(list(trial.glob("attempt-*")))
            out = trial / f"attempt-{version:03}"
            out.mkdir()
            try:
                result = sampled_instance(args, config, cpus, sample, out)
            except (OSError, ValueError, KeyError) as error:
                result = {"status": "runner_error", "error": str(error)}
            write_json(out / "result.json", result)
            print(f"{directory.name} {sample} {result['status']}", flush=True)
            if result["status"] != "ok":
                break


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--binary", type=Path, default=REPO / "target/release/gust")
    p.add_argument("--run-dir", type=Path, default=ROOT / "raw/clean")
    p.add_argument("--configs", type=Path, default=ROOT / "configs/gust.json")
    p.add_argument("--ids", nargs="*")
    p.add_argument("--bits", type=int, nargs="+", default=[20])
    p.add_argument("--schedules", nargs="+")
    p.add_argument("--cpus", default="64-95")
    p.add_argument("--samples", type=int, default=3)
    p.add_argument("--verify-reps", type=int, default=10)
    p.add_argument("--verifier-threads", type=int, nargs="+", default=[1, 32])
    p.add_argument("--timeout", type=int, default=180)
    p.add_argument("--memory-gib", type=int, default=24)
    p.add_argument("--reencode", action="store_true")
    p.add_argument("--rank-one", action="store_true")
    p.add_argument("--precompute-sparse", action="store_true")
    p.add_argument("--retry-failed", action="store_true")
    p.add_argument("--no-warmup", action="store_true")
    p.add_argument("--wire-only", action="store_true",
                   help="verify the opening proof wire with fixed public parameters")
    p.add_argument("--allow-unmodeled", action="store_true",
                   help="run performance profiles that lack a matched interactive bound")
    args = p.parse_args()
    cpus = parse_cpus(args.cpus)
    if min(args.samples, args.verify_reps, args.timeout, args.memory_gib, *args.verifier_threads) <= 0:
        p.error("sample counts, memory, timeout, and verifier threads must be positive")
    if max(args.verifier_threads) > len(cpus):
        p.error("verifier thread count exceeds selected physical cores")
    args.binary = args.binary.resolve()
    configs = json.loads(args.configs.read_text())
    if args.ids is not None:
        selected = [config for config in configs if config["id"] in args.ids]
        if len(selected) != len(set(args.ids)):
            p.error("one or more explicit IDs are missing")
    else:
        selected = [config for config in configs if config["log2_n"] in args.bits and (
            args.schedules is None or set([config["schedule"], *config["schedule_aliases"]]) & set(args.schedules)
        )]
    identity = {
        "binary_sha256": fingerprint(args.binary), "cpus": cpus, "numa_memory_policy": "default first-touch",
        "reencode": args.reencode, "verifier_threads": args.verifier_threads,
        "verify_reps": args.verify_reps, "timeout_s": args.timeout, "rlimit_as_gib": args.memory_gib,
    }
    if args.rank_one:
        identity["rank_one"] = True
    if args.precompute_sparse:
        identity["precompute_sparse"] = True
    if args.no_warmup:
        identity["external_warmup"] = False
    if args.wire_only:
        identity["wire_only"] = True
    for config in selected:
        if args.rank_one and config["base"] not in ("hfc", "hfc-rs", "hfc-qa", "basefold-qa"):
            p.error("rank-one tracking requires local generator-column mixing")
        if not config["meets_100_bits_in_stated_model"] and not args.allow_unmodeled:
            print(f"{config['id']} skipped: insufficient modeled interactive bound", flush=True)
            continue
        execute(args, config, cpus, identity)


if __name__ == "__main__":
    main()
