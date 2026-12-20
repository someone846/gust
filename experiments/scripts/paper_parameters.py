#!/usr/bin/env python3
"""Account for the manuscript's distinct-column setup and measured Gust profiles."""

from functools import lru_cache
import json
from math import isqrt, prod

from distance import Bound, D, FIELDS, ROUNDING_SLACK, choose_upper, first_true, lg, queries_for
from parameters import GOLD, OPEN_QUERY_BITS, ROOT, STAGE_SETUP_BITS, folds_for, hfc_step, native_chain, qa_distance, write_json

SIZES = (20, 22, 24, 26, 28, 30)
BASES = ("rs", "hfc-rs", "hfc")
SCHEDULE = (1, 4, 16, 64, 256, 1024)


@lru_cache(maxsize=None)
def distinct_distance(n, d, sigma, w, q):
    """Section 4 bound III with the support-miss union over padded zero sets."""
    m = (sigma - 1) * n
    z = n - d
    budget = -STAGE_SETUP_BITS - 1 - ROUNDING_SLACK
    if z < w:
        a = 1
    else:
        log_miss = lg(D(prod(range(z-w+1, z+1))) / prod(range(n-w+1, n+1)))
        a = first_true(m, lambda t: choose_upper(n, z) + choose_upper(m, t)
                       + t * log_miss <= budget) or m + 1
    support_count = min(D(n), lg(z + 1) + choose_upper(n, min(z, n // 2)))
    b = first_true(m, lambda t: 1 + support_count
                   + choose_upper(m, min(z + t, m // 2)) - t * lg(q) <= budget) or m + 1
    dist = d + m - a - b + 2
    if dist <= d:
        return Bound(d, None, "native prefix")
    return Bound(dist, D(-STAGE_SETUP_BITS), f"shortened code, a={a}, b={b}")


def johnson(length, distance):
    z = length - distance
    square = length * (z + 1)
    root = isqrt(square)
    a = root + (root * root < square)
    return length - a, length * (a - z) // (a*a - length*z)


@lru_cache(maxsize=None)
def native(bits, base):
    if base == "basefold-qa":
        q = FIELDS["M127"]
        dimensions = [bits - sum(folds_for(bits)[:i+1]) for i in range(len(folds_for(bits)))]
        # A Gust stage accounts for at most four binary-level events.
        level_bits = STAGE_SETUP_BITS + 2
        # Conditioning the 64 Walsh eigenvalues to be nonzero costs less than a factor two.
        d, _ = qa_distance(64, q, level_bits + 1)
        distances = {6: d}
        for logk in range(7, dimensions[0] + 1):
            d, _ = hfc_step(2**logk, d, 2, q, level_bits)
            distances[logk] = d
        return [(distances[logk], -STAGE_SETUP_BITS) for logk in dimensions]
    if base not in ("hfc", "hfc-qa"):
        return native_chain(bits, base)
    q = FIELDS["M127"]
    if base == "hfc-qa":
        d, _ = qa_distance(256, q, STAGE_SETUP_BITS + 1)
        chain = [(d, -STAGE_SETUP_BITS)]
        n = 512
        for fold in reversed(folds_for(bits)[1:]):
            arity = 2**fold
            chain.append(hfc_step(n, chain[-1][0], arity, q, STAGE_SETUP_BITS))
            n *= arity
        return chain[::-1]
    k = 256
    zeros = first_true(2*k, lambda s: choose_upper(2*k, s) + (k-s)*lg(q) - lg(q-1)
                       <= -STAGE_SETUP_BITS - 1 - ROUNDING_SLACK)
    assert zeros is not None
    chain = [(2*k - zeros + 1, -STAGE_SETUP_BITS)]
    n = 2*k
    for fold in reversed(folds_for(bits)[1:]):
        arity = 2**fold
        chain.append(hfc_step(n, chain[-1][0], arity, q))
        n *= arity
    return chain[::-1]


def opening_errors(stages, *, include_queries=True):
    yield stages[0]["claim_batch_error"]
    for stage in stages:
        if stage["stage"]:
            yield stage["ood_error"]
            yield stage["claim_batch_error"]
        if include_queries:
            yield stage["query_error"]
        for fold in stage["beep"]:
            yield fold["ood_error"]
            yield fold["fold_error"]
            yield fold["batch_error"]


def account(base, bits, factors, weights, *, single_target=None):
    folds = folds_for(bits)
    root_extension = factors[0] != 1
    m127 = base in ("hfc", "hfc-qa", "basefold-qa")
    q = FIELDS["M127"] if m127 else GOLD
    extension_degree = 2 if m127 else 3
    field = D(q**extension_degree)
    target = D(OPEN_QUERY_BITS) + lg(len(folds))
    stages = []
    dim = bits
    for i, (fold, sigma, w, (d, base_error)) in enumerate(zip(folds, factors, weights, native(bits, base), strict=True)):
        k = 2**(dim-fold)
        n = 2*k
        length = n * sigma
        inflated = distinct_distance(n, d, sigma, w, q) if w else Bound(d, None, "native code")
        radius, cap = johnson(length, inflated.distance)
        count = queries_for(length, radius, target)
        assert 0 < radius < inflated.distance and 1 <= cap <= length and 1 <= count <= 8192
        rounds = []
        for j in range(fold):
            degree = dim-j-1
            rounds.append({
                "fold_index": bits-dim+j, "zero_evader_points": 4, "degree": degree,
                "ood_error": D(cap**3 * degree**4) / (field * (radius+1)**2),
                "fold_error": D(radius+1+2*cap) / field,
                "batch_error": D(cap) / field,
            })
        stages.append({
            "stage": i, "k": k, "native_length": n, "width": 2**fold, "sigma": sigma, "weight": w,
            "inflated_length": length, "oracle_symbols": length*2**fold, "base_distance": d,
            "inflated_distance": inflated.distance, "distance_bound": inflated.detail,
            "base_setup_log2_increment": base_error, "inflation_setup_log2": inflated.failure_log2,
            "johnson_radius": radius, "proximity": D(radius)/length, "johnson_list_cap": cap,
            "query_count": count, "query_error": (1-D(radius)/length)**count,
            "ood_points": 2, "ood_degree": dim,
            "ood_error": D(cap*(cap-1)//2) * (D(dim)/field)**2,
            "claim_batch_error": D(cap)/field, "beep": rounds,
        })
        dim -= fold
    eps_setup = sum((D(2)**p for s in stages for p in
                    (s["base_setup_log2_increment"], s["inflation_setup_log2"]) if p is not None), D(0))
    eps_commit = stages[0]["ood_error"]
    if single_target is not None:
        non_query = sum(opening_errors(stages, include_queries=False))
        available = D(2)**-single_target - eps_setup - eps_commit - non_query
        if available <= 0:
            raise ValueError(f"{base} N=2^{bits}: non-query terms exceed the target")
        target = -lg(available / (2 * len(stages)))
        for stage in stages:
            stage["query_count"] = queries_for(stage["inflated_length"], stage["johnson_radius"], target)
            if not 1 <= stage["query_count"] <= 8192:
                raise ValueError(f"{base} N=2^{bits}: query count outside the executable's range")
            stage["query_error"] = (1 - stage["proximity"]) ** stage["query_count"]
    opening = list(opening_errors(stages))
    eps_open = sum(opening)
    two_open = eps_setup + eps_commit + 2*eps_open
    single_open = eps_setup + eps_commit + eps_open
    audited_error = two_open if single_target is None else single_open
    return {
        "base_field_order": q, "challenge_field_order": q**extension_degree,
        "terminal_dimension": 2**dim, "construction_scope": (
            "conditional root-inflated extension" if root_extension else
            "canonical uninflated root, finite-length S2/S0 schedule"),
        "setup_model": ("deterministic RS" if base == "rs" and not any(weights) else
                        "ideal independent draws for seed-derived public code parameters"),
        "epsilon_setup": eps_setup, "epsilon_commit": eps_commit, "epsilon_open": eps_open,
        "epsilon_single_open": single_open,
        "epsilon_two_open": two_open, "maximum_challenge_error": max(eps_commit, *opening),
        "modeled_interactive_bits": -lg(audited_error),
        "meets_100_bits_in_stated_model": audited_error <= D(2)**-100,
        "fiat_shamir_rom_security_bits": None, "stages": stages,
    }


def main():
    configs = []
    reports = ROOT / "security/paper"
    reports.mkdir(exist_ok=True)
    previous = {(x["base"], x["log2_n"], x["initial_rate"]): x
                for x in json.loads((ROOT / "configs/pcs-refresh.json").read_text())}
    for base in (*BASES, "qa"):
        for bits in SIZES:
            rounds = len(folds_for(bits))
            trials = [("S2", "1/2")]
            if base != "qa":
                trials.append(("S2", "1/4"))
            if base == "qa" or bits in (24, 28):
                trials.append(("S0", "1/2"))
            for schedule, rate in trials:
                if schedule == "S0":
                    factors, weights = (1,)*rounds, (0,)*rounds
                elif base == "qa":
                    factors, weights = SCHEDULE[:rounds], (0,) + (32,) * (rounds - 1)
                else:
                    original = previous[base, bits, rate]
                    factors, weights = original["factors"], original["weights"]
                model = account(base, bits, factors, weights)
                case = f"{base}-n{bits}-r{rate[-1]}-{schedule}"
                config = {
                    "id": case, "schedule": schedule, "schedule_aliases": [], "base": base,
                    "domain": "m127" if base == "hfc" else "gold", "log2_n": bits, "initial_rate": rate,
                    "pow": 0, "expansion": "distinct-sparse", "factors": list(factors), "weights": list(weights),
                    "queries": [s["query_count"] for s in model["stages"]],
                    "oracle_symbols": sum(s["oracle_symbols"] for s in model["stages"]),
                    "sparse_parity_muladds_build": sum((s["inflated_length"]-s["native_length"])*s["width"]*s["weight"]
                                                       for s in model["stages"]),
                    **{k: model[k] for k in ("meets_100_bits_in_stated_model", "modeled_interactive_bits")},
                }
                configs.append(config)
                write_json(reports / f"{case}.json", {**config, **model})
    write_json(ROOT / "configs/paper.json", configs)
    print(f"{len(configs)} profiles, {sum(x['meets_100_bits_in_stated_model'] for x in configs)} meeting the conditional interactive target")


if __name__ == "__main__":
    main()
