#!/usr/bin/env python3
"""Generate the four-size final Gust/HFCQA security profiles."""

import json
from pathlib import Path

from paper_parameters import D, ROOT, SCHEDULE, account, folds_for, lg, write_json

SIZES = (22, 24, 26, 28)
BASES = ("rs", "hfc-rs", "hfc-qa", "basefold-qa", "qa")
REPORTS = ROOT / "security/final-v2"


def main():
    REPORTS.mkdir(exist_ok=True)
    configs = []
    for base in BASES:
        for bits in SIZES:
            rounds = len(folds_for(bits))
            for schedule in ("S0", "S2"):
                factors = (1,) * rounds if schedule == "S0" else SCHEDULE[:rounds]
                weights = (0,) * rounds if schedule == "S0" else (0,) + (32,) * (rounds - 1)
                model_base = "qa" if base == "qa" else base
                model = account(model_base, bits, factors, weights, single_target=100)
                case = f"{base}-n{bits}-r2-{schedule}"
                config = {
                    "id": case, "base": base, "schedule": schedule, "schedule_aliases": [],
                    "log2_n": bits, "initial_rate": "1/2",
                    "domain": "m127" if base in ("hfc-qa", "basefold-qa") else "gold",
                    "pow": 0, "expansion": "distinct-sparse", "factors": list(factors),
                    "weights": list(weights), "queries": [s["query_count"] for s in model["stages"]],
                    "meets_100_bits_in_stated_model": model["epsilon_single_open"] <= D(2) ** -100,
                    "modeled_interactive_bits": -lg(model["epsilon_single_open"]),
                    "construction_scope": model["construction_scope"],
                    "bottom_code": "QA" if base in ("hfc-qa", "basefold-qa", "qa") else base,
                }
                if not config["meets_100_bits_in_stated_model"]:
                    raise ValueError(f"security target failed for {case}")
                write_json(REPORTS / f"{case}.json", {**model, **config, "target_single_open_bits": 100})
                configs.append(config)
    write_json(ROOT / "configs/final-v2.json", configs)
    print(f"{len(configs)} four-size profiles written")


if __name__ == "__main__":
    main()
