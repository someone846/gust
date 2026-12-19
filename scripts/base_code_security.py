#!/usr/bin/env python3
"""Goldilocks target-security parameter accounting for the base-code experiment.

Distance is an ensemble bound, assuming ideal independent random coins.
The PoW line follows the existing classical trial-budget model.
"""
import argparse
import csv
from dataclasses import replace
from decimal import Decimal, localcontext
from math import isqrt
from pathlib import Path

from matched_security import (
    DEGREES, FACTORS, P, Round, error_terms, lg, log_choose, native_threshold,
)

VARIANTS = {
    "hfc-local": ("hfc", "sparse", False),
    "hfc-reencode": ("hfc", "sparse", True),
    "rs": ("rs", "sparse", True),
    "qa": ("qa", "sparse", True),
    "qa-fixed": ("qa", "fixed", True),
    "rs-direct": ("rs", "direct-rs", True),
}

QA_TARGET = Decimal(103)
SPARSE_COMPONENT_BITS = 126


def qa_failure(delta, k):
    """Li et al. Cor. 3.21 with conditioning for a systematic first block."""
    p = Decimal(P)
    gp = 1 - delta * lg(P - 1) / lg(P)
    gp += (delta * lg(delta) + (1-delta) * lg(1-delta)) / lg(P)
    epsilon = gp - (1 + lg(k)/lg(P))/2
    if epsilon <= 0:
        return Decimal(1)
    a = p ** (-2 * epsilon)
    ceiling = lambda x: int(x.to_integral_value(rounding="ROUND_CEILING"))
    b1 = k/p**2 + a**ceiling(1/(2*delta)) / ((1-a)*(p-1))
    b2 = 2*k/p + a**ceiling(1/delta) / ((1-a)*(p-1))
    return min(Decimal(1), min(b1, b2) / ((1-1/p)**k))


def qa_distance(k):
    n = 2*k
    lo, hi = 1, k+2
    target = Decimal(2)**(-QA_TARGET)
    while hi-lo > 1:
        mid = (lo+hi)//2
        if qa_failure(Decimal(mid)/n, k) <= target:
            lo = mid
        else:
            hi = mid
    return lo, qa_failure(Decimal(lo)/n, k)


def crossing(upper, good):
    if not good(upper):
        return None
    lo = 0
    while upper-lo > 1:
        mid = (upper+lo)//2
        if good(mid):
            upper = mid
        else:
            lo = mid
    return upper


def inflate(n, d, factor, degree):
    """The two finite-length terms from '校验如何提高距离'."""
    if factor == 1:
        return d, 0, 0, Decimal(0)
    z = n-d
    m = (factor-1)*n
    zs = lg(z)-lg(n)

    def first(u):
        return log_choose(n,z) + log_choose(m,u) + degree*u*zs

    def second(w):
        return log_choose(factor*n,z+1+w) - lg(P)*w

    u = crossing(m, lambda x: first(x) <= -SPARSE_COMPONENT_BITS)
    # z+1+w must be at most the inflated length.
    w = crossing(min(n, factor*n-z-1), lambda x: second(x) <= -SPARSE_COMPONENT_BITS)
    if u is None or w is None or z+u+w >= factor*n-d:
        return d, 0, 0, Decimal(0)
    return factor*n-(z+u+w), u, w, Decimal(2)**first(u) + Decimal(2)**second(w)


def configs(bits, variant, pow_bits):
    base, expansion, _ = VARIANTS[variant]
    folds = [min(4,bits-8-j) for j in range(0,bits-8,4)]
    legacy = [184 if bits == 26 else 180, 39, 25, 19, 17]
    n, z = 512, 266
    hfc = [(n-z, Decimal(2)**-128)]
    if base == "hfc":
        for arity in reversed([1 << a for a in folds[1:]]):
            z = native_threshold(n,z+1,arity)-1
            n *= arity
            hfc.append((n-z, hfc[-1][1] + Decimal(2)**-128))
        hfc.reverse()

    done = 0
    for i, f in enumerate(folds):
        done += f
        k = 1 << (bits-done)
        n = 2*k * (FACTORS[i] if expansion == "direct-rs" else 1)
        factor = FACTORS[i] if expansion == "sparse" else 1
        t = DEGREES[i] if factor > 1 else 0
        if base == "rs":
            d, fail = n-k+1, Decimal(0)
        elif base == "qa":
            d, fail = qa_distance(k)
        else:
            d, fail = hfc[i]
        dist, u, w, sparsefail = inflate(n,d,factor,t)
        N = n*factor
        z = N-dist
        h = 2**18
        v = h*h*z*N
        root = isqrt(v)
        radius = ((h-1)*N-root-(root*root < v))//h
        denom = (N-radius)**2-z*N
        cap = (N*N + denom-1)//denom
        # At most 2^-102 total query misses after PoW, allocated uniformly.
        gain = -lg(1 - Decimal(radius)/N)
        queries = int(((102+lg(len(folds))-pow_bits)/gain).to_integral_value(rounding="ROUND_CEILING"))
        yield Round(N,z,radius,cap,queries,f), legacy[i], (n,k,d,factor,t,dist,u,w,fail,sparsefail)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--bits", nargs="+", type=int, default=[14,20,24,26,28])
    parser.add_argument("--pow", type=int, default=20)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    with localcontext() as context, (args.out/"distances.csv").open("w") as df, (args.out/"schedules.csv").open("w") as sf:
        context.prec = 45
        distances = csv.writer(df)
        schedules = csv.writer(sf)
        distances.writerow("variant,bits,round,n,k,d,L,t,leaves,d_expanded,support_u,cancellation_w,base_failure_log2,sparse_failure_log2,johnson_radius,list_cap,legacy_queries,target_queries".split(","))
        schedules.writerow("variant,bits,pow,fixed_queries,target_queries,fixed_modeled_bits,target_modeled_bits,base_failure_log2,sparse_failure_log2".split(","))
        for bits in args.bits:
            for variant in VARIANTS:
                data = list(configs(bits,variant,args.pow))
                base_fail = sparse_fail = Decimal(0)
                for i,(r, legacy, (n,k,d,L,t,dist,u,w,fail,sparsefail)) in enumerate(data):
                    distances.writerow([variant,bits,i,n,k,d,L,t,r.leaves,dist,u,w,
                                        f"{lg(fail):.9f}",f"{lg(sparsefail):.9f}",r.radius,r.list_size,legacy,r.queries])
                    base_fail += fail
                    sparse_fail += sparsefail
                def total(rounds):
                    q, nonq = error_terms(bits,rounds)
                    return -lg(q/2**args.pow + nonq + base_fail + sparse_fail)
                fixed = [replace(r,queries=q) for r,q,_ in data]
                target = [r for r,_,_ in data]
                counts = lambda rs: ",".join(str(r.queries) for r in rs)
                schedules.writerow([variant,bits,args.pow,counts(fixed),counts(target),
                                    f"{total(fixed):.9f}", f"{total(target):.9f}",
                                    f"{lg(base_fail):.9f}", f"{lg(sparse_fail):.9f}"])
                assert total(target) >= 100, (bits, variant, total(target))


if __name__ == "__main__":
    main()
