#!/usr/bin/env python3
"""Check proof accounting, security targets, matched statements and artifact integrity."""

from decimal import Decimal
import json
from pathlib import Path
from random import Random
import struct
from xml.etree import ElementTree

from distance import direct, shortened, split
from parameters import ROOT, write_json
from run import read_rows


def tiny_distance():
    # A [4,2,3] RS code over GF(17); tabulate all projective messages, then all eight parity coordinates.
    q = 17
    words = [[(a + b*x) % q for x in range(4)]
             for a, b in [(1, b) for b in range(q)] + [(0, 1)]]
    n, k, d, sigma, w = 4, 2, 3, 3, 4
    bound = {
        "direct": direct(n, k, d, sigma, w, q, 8).distance,
        "support_split": split(n, d, sigma, w, q, 8).distance,
        "shortened_mds": shortened(n, k, d, sigma, w, q, 8).distance,
    }
    samples = []
    for seed in range(32):
        rng = Random(seed)
        edges = [[(rng.randrange(n), rng.randrange(q)) for _ in range(w)]
                 for _ in range((sigma-1)*n)]
        codewords = [
            y + [sum(y[index] * weight for index, weight in column) % q for column in edges]
            for y in words
        ]
        minimum = min(sum(v != 0 for v in y) for y in codewords)
        assert minimum >= d
        samples.append({"seed": seed, "exact_minimum_distance": minimum})
    return {"q": q, "n": n, "k": k, "sigma": sigma, "w": w,
            "setup_failure_budget_bits": 8, "certified_ensemble_distance": bound,
            "samples": samples}


def main():
    profiles = []
    for config_file in (ROOT / "configs").glob("*.json"):
        for config in json.loads(config_file.read_text()):
            report = json.loads((ROOT / "security" / f"{config['id']}.json").read_text())
            setup = Decimal(report["epsilon_setup"])
            commit = Decimal(report["epsilon_commit"])
            opening = Decimal(report["epsilon_open"])
            total = Decimal(report["epsilon_setup_plus_commit_plus_two_open"])
            assert abs(setup + commit + 2 * opening - total) <= total * Decimal("1e-24")
            assert report["pow"] == 0 and report["initial_rate"] == "1/2"
            assert report["fiat_shamir_rom_security_bits"] is None
            assert total <= Decimal(2)**-100 and report["meets_100_bits_in_stated_model"]
            assert sum(r["oracle_symbols"] for r in report["stages"]) == report["oracle_symbols"]
            profiles.append(config["id"])
    matched_whir = []
    for path in sorted((ROOT / "raw/baselines").glob("whir-n*/sample-*/claimed-value.bin")):
        bits = path.parent.parent.name.split("-n")[1]
        sample = path.parent.name
        attempts = list((ROOT / f"raw/clean/rs-n{bits}-S2/{sample}").glob("attempt-*/statement.csv"))
        if not attempts:
            continue
        statement = read_rows(attempts[0])[0]
        whir_claim = struct.unpack("<QQQ", path.read_bytes())
        assert whir_claim == tuple(int(statement[f"value{j}"]) for j in range(3)), path
        matched_whir.append(f"n{bits}/{sample}")
    for svg in (ROOT / "figures").glob("*.svg"):
        ElementTree.parse(svg)
    write_json(ROOT / "raw/tiny-distance-enumeration.json", tiny_distance())
    sample_counts = {}
    for path in (ROOT / "raw").glob("*-samples.jsonl"):
        sample_counts[path.name] = sum(1 for _ in path.open())
    write_json(ROOT / "logs/validation.json", {
        "gust_profiles_checked": len(profiles), "matched_whir_evaluations": matched_whir,
        "benchmark_sample_counts_including_warmups_where_recorded": sample_counts,
        "distance_rows": len(read_rows(ROOT / "processed/distance_bounds.csv")),
        "svg_files_valid_xml": len(list((ROOT / "figures").glob("*.svg"))),
        "paired_initial_commitments_and_optimization_proofs": "checked by summarize.py",
    })


if __name__ == "__main__":
    main()
