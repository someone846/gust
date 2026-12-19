#!/usr/bin/env python3
"""Summarize matched Gust[BaseFold-QA] opening runs and check proof identity."""

from collections import defaultdict
import json

from pcs_refresh import rel, timing
from run import ROOT, read_rows
from summarize import distribution, dump

MODES = {
    "-reencode": "reencode",
    "": "local-refresh",
    "-reencode-rank-one": "reencode-factored",
    "-rank-one": "local-refresh-factored",
}


def collect(group, expected):
    rows = []
    proofs = defaultdict(set)
    owners = defaultdict(set)
    for spec in sorted(group.glob("*/config.json")):
        cfg = json.loads(spec.read_text())
        profile = cfg["config"]
        bits = profile["log2_n"]
        mode = MODES[spec.parent.name.removeprefix(profile["id"])]
        source = rel(spec.parent)
        samples = []
        for receipt in sorted(spec.parent.glob("sample-*/attempt-*/result.json")):
            r = json.loads(receipt.read_text())
            if r["status"] != "ok":
                continue
            sample = receipt.parents[1].name
            proofs[bits, sample].add(r["instance_sha256"])
            owners[bits, sample].add(mode)
            trial = receipt.parent
            run, = read_rows(trial / "run.csv")
            layers = read_rows(trial / "layers.csv")
            fold = read_rows(trial / "fold.csv")
            merkle = read_rows(trial / "merkle.csv")
            samples.append(dict(
                setup_ms=run["setup_ms"], commit_ms=run["commit_ms"], open_ms=run["open_ms"],
                prove_ms=float(run["commit_ms"]) + float(run["open_ms"]),
                verify_ms=timing(trial / "verify-32-wire.csv"),
                total_kib=int(run["total_bytes"])/1024, rss_gib=int(run["rss_kib"])/2**20,
                dense_weight_gib=int(run["dense_weight_bytes"])/2**30,
                initial_weights_ms=fold[0]["initial_weights_ms"],
                refresh_ms=sum(float(row["next_refresh_ms"]) for row in merkle),
                first_refresh_ms=merkle[0]["next_refresh_ms"],
                transpose_ms=sum(float(row["transpose_ms"]) for row in layers),
                rank_one_ms=sum(float(row["rank_one_ms"]) for row in layers),
                open_roots_ms=sum(float(row["next_root_ms"]) for row in merkle),
                commit_encoding_ms=run["encoding_ms"], commit_root_ms=run["initial_root_ms"],
            ))
        if len(samples) != expected:
            raise ValueError(f"{source} has {len(samples)} accepted samples, expected {expected}")
        rows.append(dict(cohort=group.name, bits=bits, mode=mode, samples=len(samples), source=source,
                         binary_sha256=cfg["binary_sha256"], **distribution(samples, tuple(samples[0]))))
    counts = defaultdict(int)
    for row in rows:
        counts[row["bits"]] += 1
    if not rows or any(len(hashes) != 1 or len(owners[key]) != counts[key[0]]
                       for key, hashes in proofs.items()):
        raise ValueError(f"mismatched configurations, inputs or proof bytes in {group}")
    return rows


def main():
    pilot = collect(ROOT / "raw/gust-basefold-qa-open-pilot", 1)
    final = collect(ROOT / "raw/gust-basefold-qa-open", 3)
    assert {r["bits"] for r in pilot} == {28} and len(pilot) == 4
    assert {r["bits"] for r in final} == {24, 28} and len(final) == 4
    dump(ROOT / "processed/gust_basefold_qa_open.csv", pilot + final)
    for r in pilot + final:
        print(r["cohort"], r["bits"], r["mode"],
              *(f"{r[k+'_median']:.3f}" for k in (
                  "open_ms", "first_refresh_ms", "refresh_ms", "transpose_ms",
                  "rank_one_ms", "initial_weights_ms", "dense_weight_gib")))


if __name__ == "__main__":
    main()
