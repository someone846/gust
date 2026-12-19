#!/usr/bin/env python3
"""Generate parameters or report the M127 Gust versus native BaseFold[QA] comparison."""

import argparse

from paper_parameters import ROOT, SCHEDULE, account, folds_for, write_json
from paper_results import fresh_baselines, fresh_gust, value
from summarize import dump

SIZES = (24, 28)
BASE = "basefold-qa"
GUST = "Gust[BaseFold-QA]"
NATIVE = "BaseFold[QA]"
GUST_RUNS = "gust-basefold-qa"
NATIVE_RUNS = "gust-basefold-qa-native"


def parameters():
    configs = []
    for bits in SIZES:
        rounds = len(folds_for(bits))
        factors = SCHEDULE[:rounds]
        weights = (0,) + (32,) * (rounds - 1)
        model = account(BASE, bits, factors, weights)
        if not model["meets_100_bits_in_stated_model"]:
            raise ValueError(f"the M127 profile at 2^{bits} does not meet the interactive budget")
        config = dict(
            id=f"{BASE}-n{bits}-r2-S2", base=BASE, domain="m127", log2_n=bits, pow=0,
            expansion="distinct-sparse", initial_rate="1/2", schedule="S2", schedule_aliases=[],
            factors=list(factors), weights=list(weights), queries=[s["query_count"] for s in model["stages"]],
            modeled_interactive_bits=model["modeled_interactive_bits"],
            meets_100_bits_in_stated_model=True,
        )
        configs.append(config)
        write_json(ROOT / "security/paper" / f"{config['id']}.json", {**config, **model})
    write_json(ROOT / "configs/gust-basefold-qa.json", configs)


def report():
    failures = []
    gust = fresh_gust(failures, groups=(GUST_RUNS,), names={BASE: GUST})
    native = dict(fresh_baselines(failures, ROOT / "raw" / NATIVE_RUNS))
    rows = []
    for bits in SIZES:
        for scheme, row in (
            (NATIVE, native["M127", NATIVE, "1/2", bits]),
            (GUST, gust["M127", GUST, "1/2", bits, "S2"]),
        ):
            if row["status"] != "verified" or row["samples"] != 3:
                raise ValueError(f"{scheme} at 2^{bits} lacks three accepted measurements")
            rows.append(dict(field="M127", bits=bits, system=scheme, initial_rate="1/2", **row))
    dump(ROOT / "processed/gust_basefold_qa_m127.csv", rows)
    table = [
        "| log₂ N | PCS | Commit (s) | Open (s) | Prove (s) | Verify (ms) | Total (KiB) | Peak RSS (GiB) |",
        "| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for row in rows:
        metrics = [value(row, k) / 1000 for k in ("commit_ms", "open_ms", "prove_ms")]
        metrics.extend(value(row, k) for k in ("verify_32_ms", "total_kib", "rss_gib"))
        table.append("| " + " | ".join([str(row["bits"]), row["system"], *(f"{v:.2f}" for v in metrics)]) + " |")
    print("\n".join(table))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=("parameters", "report"))
    if p.parse_args().action == "parameters":
        parameters()
    else:
        report()
