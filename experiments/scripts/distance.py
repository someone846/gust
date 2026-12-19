#!/usr/bin/env python3
"""Finite-length setup-ensemble bounds for independently sampled sparse columns."""

import csv
from dataclasses import dataclass
from decimal import Decimal, ROUND_CEILING, getcontext
from functools import lru_cache
from math import isqrt
from pathlib import Path

getcontext().prec = 45
D = Decimal
LN2 = D(2).ln()
FIELDS = {"Goldilocks": 2**64 - 2**32 + 1, "M127": 2**127 - 1, "F2^128": 2**128}
WEIGHTS = (4, 8, 12, 16, 20, 24, 32)
FACTORS = (2, 4, 16, 64, 256, 1024)
LENGTHS = (256, 1024, 4096, 16384)
ROUNDING_SLACK = D("1e-24")


@lru_cache(maxsize=32768)
def lg(x):
    return D(x).ln() / LN2


@lru_cache(maxsize=131072)
def choose_upper(n, k):
    """n H_2(k/n), an upper bound on log2(binomial(n, k))."""
    if not 0 <= k <= n:
        raise ValueError((n, k))
    if k == 0 or k == n:
        return D(0)
    return n * lg(n) - k * lg(k) - (n - k) * lg(n - k) + ROUNDING_SLACK


def first_true(hi, accepts):
    """First positive integer in the certified suffix, or None."""
    if hi < 1 or not accepts(hi):
        return None
    lo = 0
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if accepts(mid):
            hi = mid
        else:
            lo = mid
    return hi


@dataclass(frozen=True)
class Bound:
    distance: int
    failure_log2: Decimal | None
    detail: str


def direct(n, k, d, sigma, w, q, budget):
    m = (sigma - 1) * n
    z = n - d
    probability = (D(z) / n)**w + (1 - (D(z) / n)**w) / q
    log_probability = lg(probability)
    threshold = first_true(m, lambda j: k * lg(q) + choose_upper(m, j)
                           + j * log_probability <= -budget - ROUNDING_SLACK)
    if threshold is None:
        return Bound(d, None, "the direct bound gives no improvement over the native prefix")
    return Bound(max(d, d + m - threshold + 1), D(-budget), f"parity_zeros<{threshold}")


@lru_cache(maxsize=32768)
def miss_threshold(n, z, m, w, budget):
    if z == 0:
        return 1
    log_p = w * (lg(z) - lg(n))
    return first_true(m, lambda u: choose_upper(n, z) + choose_upper(m, u)
                      + u * log_p <= -budget - ROUNDING_SLACK)


@lru_cache(maxsize=16384)
def split(n, d, sigma, w, q, budget):
    m = (sigma - 1) * n
    length = n + m
    z = n - d
    u = miss_threshold(n, z, m, w, budget + 1)
    v = first_true(length - z - 1, lambda r: choose_upper(length, z + 1 + r)
                   - r * lg(q) <= -budget - 1 - ROUNDING_SLACK)
    if u is None or v is None or length - z - u - v + 1 <= d:
        return Bound(d, None, "the split bound gives no improvement over the native prefix")
    return Bound(length - z - u - v + 1, D(-budget), f"support_misses<{u};extra_zeros<{v}")


def shortened(n, k, d, sigma, w, q, budget):
    """MDS shortening profile: any a zero positions leave dimension max(k-a, 0)."""
    if d != n - k + 1:
        return None
    m = (sigma - 1) * n
    z = n - d
    step = (z + 16) // 16
    max_zeros = 0
    for lo in range(0, z + 1, step):
        hi = min(z, lo + step - 1)
        # Union over at most 16 support-size bins and two events per bin.
        u = miss_threshold(n, hi, m, w, budget + 5)
        miss_cap = m if u is None else u - 1
        witness_count = choose_upper(n, min(hi, max(lo, n // 2))) + lg(hi - lo + 1)
        r = first_true(
            m,
            lambda r: witness_count + choose_upper(m, r)
            + (k - lo) * lg(q) - lg(q - 1) - r * lg(q)
            <= -budget - 5 - ROUNDING_SLACK,
        )
        cancellation_cap = m if r is None else r - 1
        max_zeros = max(max_zeros, hi + min(m, miss_cap + cancellation_cap))
    distance = n + m - max_zeros
    if distance <= d:
        return Bound(d, None, "the shortened bound gives no improvement over the native prefix")
    return Bound(distance, D(-budget), "16 bins and projective MDS shortening")


def johnson(length, distance):
    # Choose an integral radius at least 2^-14 below the Johnson threshold.
    h = 2**14
    square = h*h*(length - distance)*length
    root = isqrt(square)
    radius = max(0, ((h - 1)*length - root - (root*root < square)) // h)
    denominator = (length - radius)**2 - (length - distance)*length
    return radius, (length*length + denominator - 1) // denominator


def queries_for(length, radius, target):
    if not radius:
        return None
    gain = -lg(1 - D(radius) / length)
    return int((D(target) / (gain - ROUNDING_SLACK)).to_integral_value(rounding=ROUND_CEILING))


def run(output):
    rows = []
    for field, q in FIELDS.items():
        for n in LENGTHS:
            k = n // 2
            d = n - k + 1
            for sigma in FACTORS:
                length = n * sigma
                for name, method in (("direct", direct), ("support_split", None),
                                     ("shortened_mds", shortened)):
                    group = []
                    for w in range(1, 33):
                        bound = (split(n, d, sigma, w, q, 112) if method is None
                                 else method(n, k, d, sigma, w, q, 112))
                        if w not in WEIGHTS and bound.distance * 2 < length:
                            continue
                        radius, cap = johnson(length, bound.distance)
                        group.append({
                            "field": field, "q": q, "base_family": "MDS Reed-Solomon",
                            "n": n, "k": k, "base_distance": d, "sigma": sigma, "w": w,
                            "bound": name, "setup_budget_bits": 112,
                            "setup_failure_log2": bound.failure_log2,
                            "inflated_length": length, "certified_distance": bound.distance,
                            "relative_distance": bound.distance / length,
                            "johnson_radius": radius, "proximity": radius / length, "list_cap": cap,
                            "query_miss_target_bits": 106, "queries": queries_for(length, radius, 106),
                            "status": "prefix_only" if bound.failure_log2 is None else "certified_ensemble",
                            "detail": bound.detail,
                        })
                    min_weight = next((r["w"] for r in group if r["certified_distance"] * 2 >= length), None)
                    for row in group:
                        if row["w"] in WEIGHTS:
                            rows.append(dict(row, min_w_for_relative_distance_half=min_weight))
    output.parent.mkdir(parents=True, exist_ok=True)
    temp = output.with_suffix(".tmp")
    with temp.open("w") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    temp.replace(output)


if __name__ == "__main__":
    run(Path(__file__).resolve().parents[1] / "processed/distance_bounds.csv")
