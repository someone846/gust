#!/usr/bin/env python3
"""Summarize accepted replay samples and check paired MLE and wire accounting."""
import argparse
import csv
import hashlib
import math
from collections import defaultdict
from pathlib import Path
from statistics import median


def read(path):
    with path.open() as f:
        return list(csv.DictReader(f))


def one(path):
    rows = read(path)
    assert len(rows) == 1, path
    return rows[0]


def write(path, rows):
    if rows:
        with path.open("w") as f:
            writer = csv.DictWriter(f, fieldnames=rows[0].keys())
            writer.writeheader()
            writer.writerows(rows)


def f(row, col):
    return float(row[col])


def samples(root):
    statements = defaultdict(dict)
    for p in sorted((root/"main").glob("k*/*/*/*/run.csv")):
        home = p.parent
        variant, mode = home.name, home.parent.name
        if variant != "qapcs" and not (home/"replay.csv").exists():
            continue
        r = one(p)
        raw_prof = read(home/("verify.csv" if variant == "qapcs" else "replay.csv"))
        times = sorted(f(t,"verify_ms") for t in raw_prof)
        bits, sample = int(r["bits"]), int(r["sample"])
        if variant == "qapcs":
            leaves, path = int(r["leaf_bytes"]), int(r["auth_bytes"])
            fixed = int(r["folded_bytes"]) + int(r["commit_bytes"])
            queries = int(r["queries"])
            assert int(r["value_high"]) == 0
            value = int(r["value0"])
            binding, scans, fold, adjoint, weights, pow_ms, refresh, roots, opening, layouts = [""]*10
            table = (int(r["row_len"]) * int(r["field_wire_bytes"]))
            digest = hashlib.sha256((home/"proof.bin").read_bytes()).hexdigest()
        else:
            layers = read(home/"layers.csv")
            merkle = read(home/"merkle.csv")
            folds = read(home/"fold.csv")
            value_row = one(home/"statement.csv")
            assert value_row["point_kind"] == "base"
            assert value_row["value1"] == value_row["value2"] == "0"
            value = int(value_row["value0"])
            leaves = sum(int(z["leaf_bytes"]) for z in layers)
            path = sum(int(z["path_bytes"]) for z in layers)
            fixed = sum(int(z["protocol_bytes"]) for z in layers)
            queries = sum(int(z["queries"]) for z in layers)
            table = int(layers[0]["transform_table_bytes"])
            binding = sum(f(z,"binding_ms") for z in merkle)
            scans = sum(f(z,"scan_ms") for z in folds)
            fold = sum(f(z,"message_fold_ms") for z in folds)
            adjoint = sum(f(z,"transpose_ms") for z in layers)
            weights = sum(sum(f(z,c) for c in (
                "initial_weights_ms","fold_and_fingerprint_weights_ms","switch_query_weights_ms"
            )) for z in folds)
            pow_ms = sum(f(z,"pow_ms") for z in merkle)
            refresh = sum(f(z,"next_refresh_ms") for z in merkle)
            roots = sum(f(z,"root_ms") for z in layers)
            opening = sum(f(z,"opening_ms") for z in merkle)
            layouts = sum(f(z,"layout_ms") for z in layers)
            digest = hashlib.sha256((home/"instance.bin").read_bytes()).hexdigest()
        total = int(r["total_bytes"])
        assert total == leaves+path+fixed, (p,total,leaves,path,fixed)
        statements[bits,sample][variant,mode] = value
        row = dict(
            domain=r["domain"], bits=bits, sample=sample, mode=mode, variant=variant,
            pow=r["pow"], threads=r["threads"], queries=queries,
            commit_ms=f(r,"commit_ms"), open_ms=f(r,"open_ms"),
            prover_ms=f(r,"commit_ms")+f(r,"open_ms"),
            serialize_ms=r.get("serialize_ms",""), verify_reps=len(times),
            verify_median_ms=median(times), verify_p95_ms=times[math.ceil(.95*len(times))-1],
            bytes=total, commitment_bytes=r["commit_bytes"], opening_bytes=r["proof_bytes"],
            leaves_bytes=leaves, paths_bytes=path, other_bytes=fixed, rss_kib=r["rss_kib"],
            setup_ms=float(r["setup_ms"])+float(r.get("trim_ms",0)), table_bytes=table,
            initial_encoding_ms=r.get("encoding_ms",""), refresh_ms=refresh, layout_ms=layouts,
            transpose_ms=adjoint, roots_ms=roots, binding_ms=binding, fused_scan_ms=scans,
            message_fold_ms=fold, weight_updates_ms=weights, pow_ms=pow_ms, paths_ms=opening,
            opening_point_value=value, sha256=digest,
        )
        yield row,times
    for k,data in statements.items():
        assert len(set(data.values())) == 1, (k,data)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("root", type=Path, nargs="?", default=Path("results-base-codes"))
    args = p.parse_args()
    records = list(samples(args.root))
    write(args.root/"samples.csv",[row for row,_ in records])
    groups, times = defaultdict(list), defaultdict(list)
    by_sample = {}
    for row,replays in records:
        key = row["bits"],row["mode"],row["variant"]
        groups[key].append(row)
        times[key] += replays
        by_sample[row["bits"],row["sample"],row["mode"],row["variant"]] = row
    aggregate = []
    for key,rows in sorted(groups.items()):
        bits,mode,variant = key
        replays = sorted(times[key])
        result = dict(bits=bits,mode=mode,variant=variant,proofs=len(rows),
                      verify_replays=len(replays), verify_ms=median(replays),
                      verify_p95_ms=replays[math.ceil(len(replays)*.95)-1])
        for name in ("commit_ms","open_ms","prover_ms","verify_median_ms","bytes","queries",
                     "leaves_bytes","paths_bytes","other_bytes","rss_kib","setup_ms","table_bytes",
                     "initial_encoding_ms","refresh_ms","layout_ms","transpose_ms","roots_ms",
                     "binding_ms","fused_scan_ms","message_fold_ms","weight_updates_ms","pow_ms","paths_ms"):
            result[name] = median(float(r[name]) for r in rows) if rows[0][name] != "" else ""
        aggregate.append(result)
    write(args.root/"summary.csv",aggregate)

    comparisons = [
        ("qa","target","qapcs","native"),
        ("qa","target","qa-fixed","target"),
        ("hfc-reencode","target","hfc-local","target"),
        ("hfc-reencode","fixed","hfc-local","fixed"),
        ("rs","target","rs-direct","target"),
    ]
    paired = []
    for bits,sample in sorted({k[:2] for k in by_sample}):
        for exp,em,control,cm in comparisons:
            a = by_sample.get((bits,sample,em,exp))
            b = by_sample.get((bits,sample,cm,control))
            if not a or not b:
                continue
            if (exp, control) == ("hfc-reencode", "hfc-local"):
                assert a["sha256"] == b["sha256"], (bits,sample,em)
            row = dict(bits=bits,sample=sample,variant=exp,mode=em,control=control,control_mode=cm)
            for m in ("prover_ms","verify_median_ms","bytes","queries","leaves_bytes","paths_bytes","other_bytes"):
                row[m+"_delta"] = a[m]-b[m]
                row[m+"_ratio"] = a[m]/b[m]
            if a["pow_ms"] != "" and b["pow_ms"] != "":
                row["prover_without_pow_delta_ms"] = (a["prover_ms"]-a["pow_ms"])-(b["prover_ms"]-b["pow_ms"])
            else:
                row["prover_without_pow_delta_ms"] = ""
            paired.append(row)
    write(args.root/"paired.csv",paired)
    bounds = {(int(r["bits"]),r["variant"],int(r["round"])): r for r in read(args.root/"distances.csv")}
    rounds = []
    for row,_ in records:
        if row["variant"] == "qapcs":
            continue
        home = args.root/"main"/f'k{row["bits"]}'/str(row["sample"])/row["mode"]/row["variant"]
        layers = read(home/"layers.csv")
        paths = read(home/"merkle.csv")
        for layer,path in zip(layers,paths,strict=True):
            i = int(layer["round"])
            bound = bounds[row["bits"],row["variant"],i]
            for measured,modeled in (("native_n","n"),("k","k"),("L","L"),("t","t"),("n","leaves")):
                assert layer[measured] == bound[modeled], (home,i,measured)
            assert layer["queries"] == bound["target_queries" if row["mode"] == "target" else "legacy_queries"]
            rounds.append(dict(bits=row["bits"],sample=row["sample"],mode=row["mode"],variant=row["variant"],
                round=i,n=bound["n"],k=bound["k"],d=bound["d"],L=bound["L"],t=bound["t"],
                leaves=bound["leaves"],d_expanded=bound["d_expanded"],johnson_radius=bound["johnson_radius"],
                queries=layer["queries"],unique=path["unique"],auth_nodes=path["auth_nodes"],
                leaf_bytes=layer["leaf_bytes"],path_bytes=layer["path_bytes"],protocol_bytes=layer["protocol_bytes"],
                pow_attempts=path["attempts"]))
    write(args.root/"rounds.csv",rounds)



if __name__ == "__main__":
    main()
