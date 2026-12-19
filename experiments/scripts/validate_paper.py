#!/usr/bin/env python3
"""Verify the paper tables against raw receipts and cross-check finite bounds."""

from decimal import Decimal as D
from fractions import Fraction
import argparse
import json
from math import comb
import re

from paper_results import FIELDS, ROOT, SIZES, collect, value
from run import read_rows


def parameter_checks():
    profiles = json.loads((ROOT / "configs/paper.json").read_text())
    exact = set()
    for config in profiles:
        model = json.loads((ROOT / "security/paper" / f"{config['id']}.json").read_text())
        stages = model["stages"]
        assert model["challenge_field_order"] == model["base_field_order"] ** (2 if config["domain"] == "m127" else 3)
        assert len(stages) == len(config["queries"])
        assert D(model["epsilon_two_open"]) <= D(2)**-100
        assert sum(D(s["query_error"]) for s in stages) < D(2)**-106
        assert model["fiat_shamir_rom_security_bits"] is None
        assert config["factors"][0] == int(config["initial_rate"][-1]) // 2
        assert config["expansion"] == "distinct-sparse"
        for s in stages:
            n, d, m, q = (s["native_length"], s["base_distance"],
                          s["inflated_length"] - s["native_length"], model["base_field_order"])
            weight = s["weight"]
            assert s["inflated_length"] == n*s["sigma"]
            assert n == 2*s["k"]
            assert 1 <= s["johnson_radius"] < s["inflated_distance"] <= n+m
            assert 1 <= s["johnson_list_cap"] <= n+m
            assert s["query_count"] == config["queries"][s["stage"]]
            thresholds = re.fullmatch(r"shortened code, a=(\d+), b=(\d+)", s["distance_bound"])
            if thresholds and n <= 8192 and m <= 65536:
                z = n - d
                a, b = map(int, thresholds.groups())
                key = (n, d, m, q, weight, a, b)
                if key in exact:
                    continue
                exact.add(key)
                hit_miss = Fraction(comb(z, weight), comb(n, weight))
                miss = comb(n, z) * comb(m, a) * hit_miss**a if a <= m else 0
                supports = min(2**n, (z+1)*comb(n, min(z, n//2)))
                cancel = Fraction(2 * supports * comb(m, min(z+b, m//2)), q**b) if b <= m else 0
                assert miss + cancel <= Fraction(1, 2**112)
                assert s["inflated_distance"] == d+m-a-b+2
    return len(profiles), len(exact)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--qa-bits", type=int, nargs="+", choices=SIZES, default=SIZES,
                        help="QA sizes required to have complete paired measurements")
    args = parser.parse_args()
    profiles, exact = parameter_checks()
    main, ablations, generic, _ = collect()
    for rows, name in ((main, "paper_results"), (ablations, "paper_rate_shifting"), (generic, "paper_generic_qa")):
        csv_rows = read_rows(ROOT / "processed" / f"{name}.csv")
        assert len(rows) == len(csv_rows)
        for row, csv_row in zip(rows, csv_rows, strict=True):
            for key, observation in row.items():
                assert csv_row[key] == str(observation), (name, key, row)
            if row["status"] != "verified":
                continue
            for key in ("commit_ms", "open_ms", "prove_ms", "verify_32_ms", "total_bytes"):
                assert value(row, key) > 0, (name, key, row)
    for row in main:
        if row["bits"] in (24, 26, 28) and row["initial_rate"] == "1/2":
            assert row["status"] == "verified", row
        if row["system"].startswith("Gust"):
            assert row["status"] == "verified" and row["data_origin"] == "paper measurement", row
    assert {(r["bits"], r["schedule"]) for r in generic} == {
        (bits, schedule) for bits in SIZES for schedule in ("S0", "S2")
    }
    required_qa = [row for row in generic if row["bits"] in args.qa_bits]
    for row in ablations + required_qa:
        samples = 2 if row["bits"] == 30 else 3
        assert row["verified_paired_samples"] == samples and row["samples"] == samples, row
    for field in FIELDS:
        for rate in (2, 4):
            prefix = ROOT / "figures" / f"paper-{field.lower()}-r{rate}"
            assert prefix.with_suffix(".pdf").read_bytes().startswith(b"%PDF-")
            assert b"<svg" in prefix.with_suffix(".svg").read_bytes()
    assert len(main) == sum(map(len, FIELDS.values())) * len(SIZES) * 2
    print(f"Validated {profiles} profiles, {exact} distance bounds in exact arithmetic, "
          f"{len(main)} scaling cells, {len(ablations)+len(required_qa)} complete ablation cells and four figure pairs")


if __name__ == "__main__":
    main()
