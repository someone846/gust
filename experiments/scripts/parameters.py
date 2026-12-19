#!/usr/bin/env python3
"""Build the PoW-zero experiment matrix and per-challenge interactive model."""

import argparse
import json
from pathlib import Path

from distance import (
    D, FIELDS, ROUNDING_SLACK, WEIGHTS, choose_upper, first_true, johnson, lg, queries_for, split,
)

ROOT = Path(__file__).resolve().parents[1]
GOLD = FIELDS["Goldilocks"]
CHALLENGE_FIELD = GOLD**3
STAGE_SETUP_BITS = 112
OPEN_QUERY_BITS = 106
SCHEDULES = {
    "S0": (1, 1, 1, 1, 1),
    "S1": (1, 2, 4, 8, 16),
    "S2": (1, 4, 16, 64, 256),
    "S3": (1, 2, 8, 32, 128),
    "S4": (1, 4, 16, 64, 256),  # Its sixth entry is 1024; this prototype has at most five stages.
    "S5": (1, 16, 64, 256, 1024),
}


def folds_for(bits):
    return [min(4, bits - 8 - j) for j in range(0, bits - 8, 4)]


def hfc_step(n, d, arity, q=GOLD, setup_bits=STAGE_SETUP_BITS):
    """Bound one superregular mixing level for the code and its dual."""
    z = n - d
    total = arity * n
    width = (z + 128) // 128
    logq = lg(q)
    correction = total * (logq - lg(q - 1))
    bins = [
        (lo, hi, arity * (n - lo),
         arity * min(z + 1, n // 2 + max(0, hi - (d - 1))),
         choose_upper(n, min(hi, max(lo, n // 2))) + lg(hi - lo + 1))
        for lo in range(0, z + 1, width)
        for hi in [min(z, lo + width - 1)]
    ]
    log_budget = -setup_bits - 1 - lg(len(bins)) - ROUNDING_SLACK

    def certified(threshold):
        for lo, hi, slots, dimension, witnesses in bins:
            least = max(0, threshold - arity * hi)
            most = min(threshold - arity * lo, slots)
            if least > most or least > (arity - 1) * (n - lo):
                continue
            largest = min(most, max(least, slots // 2))
            if witnesses + choose_upper(slots, largest) + (dimension - threshold) * logq + correction > log_budget:
                return False
        return True

    threshold = first_true(total - d + 1, certified)
    if threshold is None or threshold >= total - d + 1:
        return d, None
    return total - threshold + 1, -setup_bits


def native_chain(bits, base):
    folds = folds_for(bits)
    if base == "rs":
        return [(2**(bits - sum(folds[:i+1])) + 1, None) for i in range(len(folds))]
    if base == "qa":
        return [qa_distance(2**(bits - sum(folds[:i+1]))) for i in range(len(folds))]
    if base != "hfc-rs":
        raise ValueError(base)
    chain = [(257, None)]
    n = 512
    for fold in reversed(folds[1:]):
        arity = 2**fold
        chain.append(hfc_step(n, chain[-1][0], arity))
        n *= arity
    return chain[::-1]


def qa_distance(k, field=GOLD, setup_bits=STAGE_SETUP_BITS):
    """Systematic Walsh ensemble A = F^-1 diag(lambda) F with independent uniform lambda."""
    q = D(field)
    logq = lg(q)
    target = D(2)**-setup_bits

    def failure(distance):
        max_weight = distance - 1
        if max_weight == 0:
            return D(0)
        delta = D(max_weight) / (2*k)
        zero_support = (k + max_weight - 1) // max_weight
        both_support = (2*k + max_weight - 1) // max_weight
        zero = (D(2)**(choose_upper(k, zero_support) - zero_support * logq + ROUNDING_SLACK)
                if zero_support <= k else D(0))
        entropy_times_logq = (
            delta * lg(q - 1) - delta * lg(delta) - (1 - delta) * lg(1 - delta)
        )
        a = D(2)**(lg(k) + 2 * entropy_times_logq - logq + ROUNDING_SLACK)
        both = a**both_support / ((1-a) * (q-1)) if a < 1 else D(1)
        return zero + both + target * ROUNDING_SLACK

    lo, hi = 1, k + 2
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if failure(mid) <= target:
            lo = mid
        else:
            hi = mid
    return lo, -setup_bits


def det_bound(bits, folds, base, schedule_id, native):
    factors = SCHEDULES[schedule_id][:len(folds)]
    stage_bits = D(OPEN_QUERY_BITS) + lg(len(folds))
    stages = []
    dim = bits
    for i, (fold, factor, (distance, base_failure)) in enumerate(zip(folds, factors, native)):
        k = 2**(dim - fold)
        n = 2 * k
        length = n * factor
        weights = WEIGHTS if factor > 1 else (0,)
        options = []
        for weight in weights:
            bound = split(n, distance, factor, weight, GOLD, STAGE_SETUP_BITS) if weight else None
            inflated = bound.distance if bound else distance
            radius, list_cap = johnson(length, inflated)
            queries = queries_for(length, radius, stage_bits)
            options.append((weight, inflated, radius, list_cap, queries, bound))
        valid = [option for option in options if option[4] is not None and option[4] <= 8192]
        if not valid:
            raise ValueError(f"no supported query count at stage {i}")
        # Spend additional parity work only when it improves the best query count by over 5%.
        best_queries = min(option[4] for option in valid)
        weight, inflated, radius, list_cap, queries, bound = next(
            option for option in valid if option[4] * 100 <= best_queries * 105
        )
        errors = []
        field = D(CHALLENGE_FIELD)
        for j in range(fold):
            degree = dim - j - 1
            evader = (D(degree) / field)**4
            errors.append({
                "fold_index": bits - dim + j, "ood_points": 4, "ood_mle_degree": degree,
                "zero_evader_error": evader,
                "beep_ood_error": (field * list_cap)**3 * evader / (radius + 1)**2,
                "beep_fold_error": D(radius + 1 + 2 * list_cap) / field,
                "beep_batch_error": D(list_cap) / field,
            })
        stages.append({
            "stage": i, "message_dimension_k": k, "native_length_n": n, "interleaving_width_t": 2**fold,
            "sigma": factor, "sparse_column_weight_w": weight, "inflated_length": length,
            "oracle_symbols": length * 2**fold, "base_distance": distance,
            "base_setup_error_log2_increment": base_failure,
            "inflated_distance": inflated, "relative_minimum_distance": D(inflated) / length,
            "johnson_radius": radius, "proximity_delta": D(radius) / length, "johnson_list_cap": list_cap,
            "query_count": queries, "query_unit": "column", "query_error": (1 - D(radius) / length)**queries,
            "sparse_setup_error_log2": bound.failure_log2 if bound else None,
            "sparse_bound_detail": bound.detail if bound else "native code",
            "ood_samples": {"oracle_binding": 2, "per_binary_fold_per_half": 4},
            "oracle_ood_collision_error": D(list_cap * (list_cap - 1) // 2) * (D(dim) / field)**2,
            "oracle_claim_batch_error": D(list_cap) / field,
            "beep_folds": errors,
        })
        dim -= fold

    eps_setup = sum((
        D(2)**power
        for stage in stages
        for power in (stage["base_setup_error_log2_increment"], stage["sparse_setup_error_log2"])
        if power is not None
    ), D(0))
    eps_commit = stages[0]["oracle_ood_collision_error"]
    eps_open = stages[0]["oracle_claim_batch_error"]
    for stage in stages:
        if stage["stage"] != 0:
            # Thm. 4.6 uses L^2, so use twice the pairwise collision coefficient plus L.
            cap = stage["johnson_list_cap"]
            dim = bits - sum(folds[:stage["stage"]])
            stage["switch_ood_error"] = D(cap**2) * (D(dim) / CHALLENGE_FIELD)**2
            eps_open += stage["switch_ood_error"] + stage["oracle_claim_batch_error"]
        eps_open += stage["query_error"] + sum(
            record[key] for record in stage["beep_folds"]
            for key in ("beep_ood_error", "beep_fold_error", "beep_batch_error")
        )
    total = eps_setup + eps_commit + 2 * eps_open
    exact_setup = all(stage["sigma"] == 1 for stage in stages) and base == "rs"
    return {
        "base": base, "domain": "gold", "base_field_order": GOLD,
        "challenge_field_order": CHALLENGE_FIELD, "log2_n": bits, "pow": 0,
        "initial_rate": "1/2", "terminal_dimension": 2**dim,
        "factors": list(factors), "weights": [stage["sparse_column_weight_w"] for stage in stages],
        "queries": [stage["query_count"] for stage in stages],
        "oracle_symbols": sum(stage["oracle_symbols"] for stage in stages),
        "sparse_parity_muladds_build": sum(
            (stage["inflated_length"] - stage["native_length_n"])
            * stage["interleaving_width_t"] * stage["sparse_column_weight_w"]
            for stage in stages
        ),
        "interactive_setup_model": ("deterministic RS" if exact_setup else
                                     "ideal independent setup samples; benchmark setup uses BLAKE3 XOF"),
        "interactive_bound_status": ("BEEP interactive oracle model" if exact_setup else
                                    "conditional BEEP model with ideal setup randomness"),
        "epsilon_setup": eps_setup, "epsilon_commit": eps_commit, "epsilon_open": eps_open,
        "epsilon_setup_plus_commit_plus_two_open": total, "modeled_interactive_bits": -lg(total),
        "meets_100_bits_in_stated_model": total <= D(2)**-100,
        "concrete_seed_distance_certificate": exact_setup,
        "fiat_shamir_rom_security_bits": None,
        "stages": stages,
    }


def write_json(path, obj):
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(obj, indent=2, default=str) + "\n")
    temp.replace(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bits", type=int, nargs="+", default=[14, 16, 18, 20, 22, 24, 26, 28])
    parser.add_argument("--base", nargs="+", choices=["rs", "hfc-rs", "qa"], default=["rs", "hfc-rs"])
    parser.add_argument("--out", type=Path, default=ROOT / "configs/gust.json")
    args = parser.parse_args()
    configs = []
    for base in args.base:
        for bits in args.bits:
            if bits not in range(14, 29, 2):
                parser.error("sizes must be even integers between 14 and 28")
            folds = folds_for(bits)
            native = native_chain(bits, base)
            seen = {}
            for label, full in SCHEDULES.items():
                actual = full[:len(folds)]
                if actual in seen:
                    seen[actual]["schedule_aliases"].append(label)
                    continue
                report = det_bound(bits, folds, base, label, native)
                config_id = f"{base}-n{bits}-{label}"
                write_json(ROOT / "security" / f"{config_id}.json", report)
                config = {
                    "id": config_id, "schedule": label, "schedule_aliases": [],
                    **{name: report[name] for name in (
                        "base", "domain", "log2_n", "pow", "factors", "weights", "queries",
                        "modeled_interactive_bits", "interactive_bound_status",
                        "meets_100_bits_in_stated_model", "oracle_symbols", "sparse_parity_muladds_build",
                    )},
                }
                configs.append(config)
                seen[actual] = config
    write_json(args.out, configs)


if __name__ == "__main__":
    main()
