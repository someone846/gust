#!/usr/bin/env python3
"""Snapshot the numeric baseline records used by the paper."""

from pathlib import Path
import json

from run import REPO, ROOT, fingerprint, read_rows, write_json
from summarize import dump


def main():
    home = REPO.parent
    output = ROOT / "raw/paper-archives"
    output.mkdir(exist_ok=True)
    tables = {
        "hyperfold": home / "hyperfold-latest/results/hyperfold.csv",
        "basefold": home / "hyperfold-latest/results/basefold.csv",
        "brakedown": home / "quasar-usenix-artifact/data/raw/pcs_m127_raw.csv",
        "quasar-d3": home / "quasar-usenix-artifact/data/raw/quasar_d3.csv",
    }
    sizes = {"20", "22", "24", "26", "28", "30"}
    for name in ("hyperfold", "basefold"):
        rows = [r for r in read_rows(tables[name]) if r["k"] in sizes and r["variant"] in
                {"rs-goldilocks", "qa-m127"} and (name != "hyperfold" or r["r"] == "2")]
        dump(output / f"{name}.csv", rows)
    raw = read_rows(tables["brakedown"])
    rows = [r for r in raw if r["scheme"] == "Brakedown" and r["device"] == "CPU"
            and r["field"] == "Mersenne127" and r["code_rate"] == "1/2"
            and r["status"] == "completed" and r["verified"] == "True"]
    columns = ("run_id", "sample", "log_n", "git_commit", "threads", "security_bits", "security_model",
               "setup_ms", "commit_ms", "open_ms", "verify_ms", "total_proof_bytes", "peak_rss_kib",
               "row_log", "column_queries", "code_distance", "verified")
    dump(output / "brakedown.csv", [{k: r[k] for k in columns} for r in rows])
    dump(output / "quasar-d3.csv", [r for r in read_rows(tables["quasar-d3"]) if r["verified"] == "true"])
    d3 = home / "results/shepherding"
    params = d3 / "security/quasar_d3_parameters.json"
    write_json(output / "quasar-d3-parameters.json", json.loads(params.read_text()))
    run_manifest = json.loads((d3 / "logs/d3/main-table-runs.json").read_text())
    archived = [{k: r[k] for k in ("log2_N", "run_id", "binary_sha256", "ledger_sha256", "source_commit",
                                   "cpus", "threads", "peak_rss_kib", "verified_samples")}
                for r in run_manifest.values() if r["status"] == "completed"]
    write_json(output / "quasar-d3-provenance.json", archived)
    commits = {
        "hyperfold": "de2eacefd3d39c38ad9f478aa09602e99240a944",
        "basefold": "9bd2d12d07382154dbcd4f6adba88c4376fec8ec",
        "brakedown": sorted({r["git_commit"] for r in rows}),
        "quasar-d3": (d3 / "revision/d3/source-commit.txt").read_text().strip(),
    }
    write_json(output / "provenance.json", {name: {
        "archive_path": str(path.relative_to(home)), "archive_sha256": fingerprint(path),
        "source_commit": commits[name],
    } for name, path in tables.items()})


if __name__ == "__main__":
    main()
