#!/usr/bin/env python3
"""Generate standalone vector figures from measured CSVs and analytical bounds."""

from collections import defaultdict
from html import escape
from math import log10
from pathlib import Path

from parameters import ROOT
from run import read_rows

OUT = ROOT / "figures"
COLORS = ("#2454a6", "#b34d25", "#168479", "#865ba7", "#99841f", "#ad4072")
FAMILY = {"rs": "Gust[RS]", "hfc-rs": "Gust[HFCRS]"}


def chart(filename, title, xlabel, ylabel, series, *, log_y=False, point_labels=False, connect=True):
    series = [(label, points) for label, points in series if points]
    if not series:
        return
    W, H = 760, 450
    x0, x1, y0, y1 = 90, 722, 63, 350
    y_transform = log10 if log_y else lambda v: v
    xs = [x for _, points in series for x, _, *_ in points]
    ys = [y_transform(y) for _, points in series for _, y, *_ in points]
    xa, xb = min(xs), max(xs)
    ya, yb = min(ys), max(ys)
    xpad = .05 * (xb - xa or max(1, xa))
    ypad = .08 * (yb - ya or max(1, abs(ya)))
    limits = xa - xpad, xb + xpad, ya - ypad, yb + ypad
    a, b, c, d = limits
    def X(x):
        return x0 + (x - a) / (b - a) * (x1 - x0)
    def Y(y):
        return y1 - (y_transform(y) - c) / (d - c) * (y1 - y0)
    def txt(x, y, string, css="", extra=""):
        return f'<text x="{x:.2f}" y="{y:.2f}" class="{css}" {extra}>{escape(str(string))}</text>'
    def fmt(v):
        return f"{v:.3g}"
    lines = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" role="img">',
        f"<title>{escape(title)}</title>",
        '<style>text{font:14px Arial,sans-serif;fill:#263246}.head{font-size:20px;font-weight:700}'
        '.tick{font-size:12px;fill:#45566a}.label{font-size:13px;font-weight:600}'
        '.grid{stroke:#dce3eb;stroke-width:1}.axis{stroke:#475973;stroke-width:1.2}</style>',
        f'<rect width="{W}" height="{H}" fill="white"/>', txt(x0, 34, title, "head"),
    ]
    for i in range(5):
        transformed = ya + (yb - ya) * i / 4
        v = 10**transformed if log_y else transformed
        y = Y(v)
        lines.extend((f'<line class="grid" x1="{x0}" y1="{y:.2f}" x2="{x1}" y2="{y:.2f}"/>',
                      txt(x0 - 10, y + 4, fmt(v), "tick", 'text-anchor="end"')))
    unique_x = sorted(set(xs))
    ticks = unique_x if len(unique_x) <= 8 else [xa + (xb - xa)*i/5 for i in range(6)]
    for v in ticks:
        x = X(v)
        lines.extend((f'<line class="grid" x1="{x:.2f}" y1="{y0}" x2="{x:.2f}" y2="{y1}"/>',
                      txt(x, y1 + 20, fmt(v), "tick", 'text-anchor="middle"')))
    lines.extend((f'<path d="M{x0} {y0} V{y1} H{x1}" class="axis" fill="none"/>',
                  txt((x0+x1)/2, y1+44, xlabel, "label", 'text-anchor="middle"'),
                  txt(20, (y0+y1)/2, ylabel, "label",
                      f'text-anchor="middle" transform="rotate(-90 20 {(y0+y1)/2})"')))
    for j, (label, points) in enumerate(series):
        color = COLORS[j % len(COLORS)]
        points = sorted(points)
        coords = [(X(x), Y(y)) for x, y, *_ in points]
        if (connect or label == "Pareto frontier") and len(coords) > 1:
            poly = " ".join(f"{x:.2f},{y:.2f}" for x, y in coords)
            lines.append(f'<polyline points="{poly}" fill="none" stroke="{color}" stroke-width="2"/>')
        for ((x, y), point) in zip(coords, points):
            lines.append(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="4" fill="{color}"/>')
            if point_labels and len(point) > 2:
                lines.append(txt(x+6, y-6, point[2], "tick"))
        lx, ly = (95 + (j % 3)*215, 414 + 21*(j//3))
        lines.append(f'<circle cx="{lx}" cy="{ly-4}" r="4" fill="{color}"/>')
        lines.append(txt(lx+11, ly, label, "tick"))
    lines.append("</svg>")
    (OUT / filename).write_text("\n".join(lines) + "\n")


def main():
    schedules = [r for r in read_rows(ROOT / "processed/inflation_schedules.csv") if r["coverage"] == "complete"]
    stages = [r for r in read_rows(ROOT / "processed/stages.csv")
              if r["suite"] == "clean" and r["variant"] in ("V1", "native") and r["sample"] == "sample-1"]
    distances = read_rows(ROOT / "processed/distance_bounds.csv")
    ablation = read_rows(ROOT / "processed/foldable_ablation.csv")
    foldable = [r for r in ablation
                if r["suite"] == "ablation" and r["coverage"] == "complete"]
    verifier = [r for r in read_rows(ROOT / "processed/verifier_breakdown.csv") if int(r["samples"]) >= 3]
    for base, family in FAMILY.items():
        stage = [r for r in stages if r["base"] == base and r["bits"] == "24"]
        choices = [r for r in schedules if r["base"] == base]
        chart(f"fig01-{base}-distance.svg", f"{family} · certified distance and proximity at 2²⁴",
              "Oracle stage", "Relative fraction", [
                  (f"{schedule} {label}", [(int(r["stage"]), float(r[key])) for r in stage if r["schedule"] == schedule])
                  for schedule in ("S0", "S2")
                  for key, label in (("relative_distance", "distance"), ("delta", "proximity"))
              ])
        chart(f"fig02-{base}-queries.svg", f"{family} · column sampling at 2²⁴", "Oracle stage", "Column draws", [
            (schedule, [(int(r["stage"]), int(r["queries"])) for r in stage if r["schedule"] == schedule])
            for schedule in ("S0", "S2")
        ])
        for metric, label in (("total_kib_median", "Total proof (KiB)"), ("prove_ms_median", "Prove (ms)"),
                              ("verify_1_wire_ms_median", "Single-thread verification (ms)")):
            chart(f"fig03-{base}-{metric.removesuffix('_median')}.svg", f"{family} · rate shifting", "log₂ N", label, [
                (schedule, [(int(r["bits"]), float(r[metric])) for r in choices
                            if r["schedule"] == schedule and r["bits"] in ("20", "24", "28")])
                for schedule in ("S0", "S2")
            ], log_y=metric == "prove_ms_median")
        for index, metric, label, pareto in (
            (4, "open_ms_median", "Open (ms)", "pareto_open_proof"),
            (5, "verify_1_wire_ms_median", "Single-thread verification (ms)", "pareto_verify_proof"),
        ):
            chart(f"fig{index:02}-{base}-pareto.svg", f"{family} · {label} vs. proof size at 2²⁴",
                  "Total proof (KiB)", label, [
                ("All measured schedules", [(float(r["total_kib_median"]), float(r[metric]), r["schedule"])
                                             for r in choices if r["bits"] == "24"]),
                ("Pareto frontier", [(float(r["total_kib_median"]), float(r[metric]))
                                     for r in choices if r["bits"] == "24" and r[pareto] == "True"]),
            ], point_labels=True, connect=False)
        chart(f"fig06-{base}-oracles.svg", f"{family} · oracle size at 2²⁴", "Oracle stage", "Field symbols", [
            (schedule, [(int(r["stage"]), int(r["oracle_symbols"])) for r in stage if r["schedule"] == schedule])
            for schedule in ("S0", "S1", "S2", "S3", "S5")
        ], log_y=True)
    for field in ("Goldilocks", "M127", "F2^128"):
        field_file = field.replace("^", "-")
        selected = [r for r in distances if r["field"] == field and r["n"] == "1024"]
        names = {"direct": "Direct", "support_split": "Support split", "shortened_mds": "MDS shortening"}
        chart(f"fig07-{field_file}-dist-v-weight.svg", f"{field} · distance at n = 1024 and σ = 16",
              "Sparse column weight", "Certified relative distance", [
                  (label, [(int(r["w"]), float(r["relative_distance"])) for r in selected
                           if r["bound"] == bound and r["sigma"] == "16"])
                  for bound, label in names.items()
              ])
        chart(f"fig08-{field_file}-dist-v-sigma.svg", f"{field} · distance at n = 1024 and w = 16",
              "log₂ inflation factor", "Certified relative distance", [
                  (label, [(int(r["sigma"]).bit_length() - 1, float(r["relative_distance"])) for r in selected
                           if r["bound"] == bound and r["w"] == "16"])
                  for bound, label in names.items()
              ])
    for no, normalizer, label in ((9, lambda n: 1, "Open (ms)"), (10, lambda n: 2**n / 1e6, "Open (ns/coefficient)")):
        chart(f"fig{no:02}-foldable-scaling.svg", "Gust[HFCRS] · local decomposition and rank-one tracking",
              "log₂ N", label, [
                  (variant, [(int(r["bits"]), float(r["open_ms_median"]) / normalizer(int(r["bits"])))
                             for r in foldable if r["variant"] == variant])
                  for variant in ("V0", "V1", "V2", "V3")
              ], log_y=no == 9)
    chart("fig11-foldable-components.svg", "Gust[HFCRS] · opening components at 2²⁴",
          "Optimization variant number", "Wall time (ms)", [
              (label, [(int(r["variant"][1:]), float(r[key])) for r in foldable if r["bits"] == "24"])
              for key, label in (
                  ("refresh_ms_median", "Base-code refresh"), ("transpose_ms_median", "Dense transpose"),
                  ("rank_one_ms_median", "Rank-one tracking"), ("beep_fused_scan_ms_median", "Fused BEEP scan"),
                  ("open_merkle_tree_ms_median", "Merkle and sparse build"),
                  ("dense_equality_work_ms_median", "Dense equality weights"),
              )
          ], connect=False)
    chart("fig11-profile-merkletree.svg", "Gust[HFCRS] · profiled Merkle worker time at 2²⁴",
          "Optimization variant number", "Sum of worker times (ms)", [
              (label, [(int(r["variant"][1:]), float(r[key])) for r in ablation
                       if r["suite"] == "prover-profile" and r["bits"] == "24" and r["coverage"] == "complete"])
              for key, label in (
                  ("open_sparse_worker_ms_median", "Sparse parity generation"),
                  ("open_hash_worker_ms_median", "Leaf and subtree hashing"),
              )
          ], connect=False)
    chart("fig14-verifier-components.svg", "Gust[HFCRS] · batched verifier profile",
          "log₂ N", "Wall time (ms)", [
              (label, [(int(r["log2_n"]), float(r[key])) for r in verifier if r["profile"] == "True" and r["backend"] == "ab"])
              for key, label in (
                  ("fs_ms_median", "Fiat–Shamir"), ("merkle_ms_median", "Merkle authentication"),
                  ("history_ms_median", "Generator history"), ("scalar_ms_median", "Scalar protocol work"),
                  ("tail_inner_product_ms_median", "Terminal inner product"),
              )
          ])
    names = {"dense-columns": "Dense columns", "independent-columns": "Independent", "ab": "Batched"}
    chart("fig15-verifier-generator.svg", "Gust[HFCRS] · verifier generator evaluation",
          "log₂ N", "Single-thread verification (ms)", [
              (label, [(int(r["log2_n"]), float(r["verify_ms_median"])) for r in verifier
                       if r["profile"] == "False" and r["threads"] == "1" and r["backend"] == key])
              for key, label in names.items()
          ], log_y=True)
    chart("fig16-verifier-threads.svg", "Gust[HFCRS] · verifier thread scaling at 2²⁴",
          "Verifier threads", "Verification (ms)", [
              (label, [(int(r["threads"]), float(r["verify_ms_median"])) for r in verifier
                       if r["profile"] == "False" and r["log2_n"] == "24" and r["backend"] == key])
              for key, label in names.items()
          ], log_y=True)


if __name__ == "__main__":
    main()
