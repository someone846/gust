#!/usr/bin/env python3
"""Generate the final Gust profiles and per-stage interactive soundness ledgers."""

import json
from pathlib import Path

from paper_parameters import D, ROOT, SCHEDULE, account, folds_for, lg, write_json

FOLDABLE = ("rs", "hfc-rs", "hfc", "basefold-qa")
SIZES = (20, 24, 26, 28)
PAIRS = (20, 24, 28)
TARGET = 100
REPORTS = ROOT / "security/final"


def main():
    previous = {row["id"]: row for row in json.loads((ROOT / "configs/paper.json").read_text())}
    REPORTS.mkdir(exist_ok=True)
    configs = []
    for base in (*FOLDABLE, "qa"):
        trials = [(bits, 2, "S2") for bits in (PAIRS if base == "qa" else SIZES)]
        trials += [(bits, 2, "S0") for bits in PAIRS]
        if base != "qa":
            trials.append((28, 4, "S2"))
        for bits, rate, schedule in sorted(trials):
            case = f"{base}-n{bits}-r{rate}-{schedule}"
            geometry = folds_for(bits)
            template = previous.get(case, {})
            if schedule == "S0":
                factors, weights = (1,)*len(geometry), (0,)*len(geometry)
            elif base == "basefold-qa":
                factors = (rate//2, *SCHEDULE[1:len(geometry)])
                weights = (0 if rate == 2 else 32,) + (32,)*(len(geometry)-1)
            else:
                factors, weights = template["factors"], template["weights"]

            # The independently encoded QA runs already include stronger query counts.
            # Retain those counts so the ledger describes the observed execution.
            model = account(base, bits, factors, weights, single_target=None if base == "qa" else TARGET)
            config = {
                "id": case, "base": base, "schedule": schedule, "schedule_aliases": [],
                "log2_n": bits, "initial_rate": f"1/{rate}",
                "domain": "m127" if base in ("hfc", "basefold-qa") else "gold",
                "pow": 0, "expansion": "distinct-sparse", "factors": list(factors), "weights": list(weights),
                "queries": [s["query_count"] for s in model["stages"]],
                "meets_100_bits_in_stated_model": model["epsilon_single_open"] <= D(2)**-TARGET,
                "modeled_interactive_bits": -lg(model["epsilon_single_open"]),
            }
            if base == "qa" and template["queries"] != config["queries"]:
                raise ValueError(f"Historical QA queries do not match {case}")
            if not config["meets_100_bits_in_stated_model"]:
                raise ValueError(f"Target not met for {case}")
            write_json(REPORTS / f"{case}.json", {**model, **config, "target_single_open_bits": TARGET})
            configs.append(config)
    write_json(ROOT / "configs/final.json", configs)
    print(f"{len(configs)} Gust profiles audited at the single-opening endpoint.")


if __name__ == "__main__":
    main()
