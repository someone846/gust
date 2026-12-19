#!/usr/bin/env python3
"""Generate the manuscript sections, tables, readable results and vector figures."""

from paper_figures import write_figures
from paper_results import FIELDS, ROOT, collect, value

TABLES = ROOT / "tables"
PAPER = ROOT / "paper"
METRICS = ("commit_ms", "open_ms", "prove_ms", "verify_32_ms", "total_kib", "rss_gib")
HEADERS = ("Commit (s)", "Open (s)", "Prove (s)", "Verify (ms)", "Proof (KiB)", "Peak RSS (GiB)")
URL = r"https://github.com/someone846/gust/tree/experiments/pcs-paper/experiments"


def tex_cell(row, key):
    if key in ("queries", "schedule"):
        return str(row.get(key, "--"))
    v = value(row, key)
    if v is None:
        return "--"
    return f"{v/(1000 if key in METRICS[:3] else 1):,.2f}"


def table(rows, caption, label, columns, names):
    body = [r"\begin{table*}[t]", r"\centering", r"\small",
            r"\setlength{\tabcolsep}{4pt}", rf"\caption{{{caption}}}", rf"\label{{{label}}}",
            r"\begin{tabular}{lr" + "r"*len(columns) + "}", r"\hline",
            "PCS & $\\log_2 N$ & " + " & ".join(names) + r" \\", r"\hline"]
    previous = None
    for row in rows:
        if previous is not None and row["bits"] != previous:
            body.append(r"\hline")
        previous = row["bits"]
        cells = [row["system"], str(row["bits"]), *(tex_cell(row, k) for k in columns)]
        body.append(" & ".join(cells) + r" \\")
    body.extend((r"\hline", r"\end{tabular}", r"\end{table*}"))
    return "\n".join(body) + "\n"


def table_rows(main, field, rate, sizes):
    return [r for bits in sizes for r in main if r["field"] == field and r["initial_rate"] == rate
            and r["bits"] == bits and (rate == "1/2" or r["status"] == "verified")]


def delta(ablations, bits, key):
    values = []
    for code in ("Gust[RS]", "Gust[HFCRS]", "Gust[HFC]"):
        subset = {r["schedule"]: r for r in ablations if r["system"] == code and r["bits"] == bits}
        if any(r["status"] != "verified" for r in subset.values()):
            return None
        if key == "queries":
            a, b = (subset[s][key] for s in ("S0", "S2"))
        else:
            a, b = (value(subset[s], key) for s in ("S0", "S2"))
        values.append(100*(b/a-1))
    return values


def prose(main, ablations, generic):
    at28 = {(r["field"], r["system"]): r for r in main if r["bits"] == 28 and r["initial_rate"] == "1/2"}
    hfcrs = at28["Goldilocks", "Gust[HFCRS]"]
    whir = at28["Goldilocks", "WHIR"]
    gold = ""
    if all(r["status"] == "verified" for r in (hfcrs, whir)):
        ratio = value(whir, "open_ms") / value(hfcrs, "open_ms")
        gold = (f"At $N=2^{{28}}$, Gust[HFCRS] opens in {value(hfcrs, 'open_ms')/1000:.2f} s, "
                f"compared with {value(whir, 'open_ms')/1000:.2f} s for WHIR. "
                f"This is a {ratio:.1f}$\\times$ reduction in opening time. "
                f"WHIR sends {value(whir, 'total_kib'):.0f} KiB, compared with "
                f"{value(hfcrs, 'total_kib'):.0f} KiB for Gust[HFCRS].")
    hfc = at28["M127", "Gust[HFC]"]
    quasar = at28["M127", "Quasar D3"]
    hyper = at28["M127", "HyperFold[QA]"]
    m127 = ""
    if all(r["status"] == "verified" for r in (hfc, quasar, hyper)):
        m127 = (f"At $N=2^{{28}}$, Gust[HFC] verifies in {value(hfc, 'verify_32_ms'):.2f} ms "
                f"and sends {value(hfc, 'total_kib'):.0f} KiB. "
                f"HyperFold[QA] sends {value(hyper, 'total_kib')/value(hfc, 'total_kib'):.1f}"
                r"$\times$ as many bytes. "
                f"Quasar D3 completes Commit and Open in {value(quasar, 'prove_ms')/1000:.2f} s, "
                f"compared with {value(hfc, 'prove_ms')/1000:.2f} s for Gust[HFC].")
    q, p, o = (delta(ablations, 28, k) for k in ("queries", "total_kib", "open_ms"))
    shifting = ""
    if q and p and o:
        def range_text(numbers):
            lower, upper = round(min(numbers)), round(max(numbers))
            return str(lower) if lower == upper else f"{lower}--{upper}"
        shifting = (r"At $N=2^{28}$, S2 lowers the column-query count by "
                    f"{range_text([-v for v in q])}\\% and proof size by "
                    f"{range_text([-v for v in p])}\\% across the three base codes. "
                    f"Opening time changes by {range_text(o)}\\% as the prover builds the appended symbols.")
    g24 = {r["schedule"]: r for r in generic if r["bits"] == 24}
    generic_summary = ""
    if all(r["status"] == "verified" for r in g24.values()):
        red = 100*(1-value(g24["S2"], "total_kib")/value(g24["S0"], "total_kib"))
        generic_summary = (f"At $N=2^{{24}}$, S2 reduces the serialized size by {red:.0f}\\%. "
                           "Generic generator evaluation remains a substantial verifier cost.")
    return gold, m127, shifting, generic_summary


def write_tex(main, ablations, generic):
    PAPER.mkdir(exist_ok=True)
    gold, m127, shifting, qa = prose(main, ablations, generic)
    report = r"""\section{Experimental Evaluation}
\label{sec:gust-experiments}

\subsection{Experimental Setup}

We benchmark Release builds on an AMD EPYC 9754 using 32 pinned physical cores and
the system's first-touch NUMA policy. The Goldilocks experiments use cubic
challenges and the $M_{127}=2^{127}-1$ Gust, HyperFold and BaseFold experiments
use quadratic challenges. Brakedown and Quasar D3 use native $M_{127}$
challenges. We report the respective native proof verification boundaries.
Gust verification includes opening-proof decoding with preloaded public parameters,
and HyperFold times its decoded proof. Commit and Open exclude setup and input
generation. Proof size includes the serialized commitment. We report medians
of three fresh samples after a warm-up for the core sizes and use published
means for HyperFold. The artifact records repetitions at the largest size,
native randomness, CPU affinity, timing details and raw observations.

Gust uses zero proof of work and targets a two-adaptive-opening interactive
error of at most $2^{-100}$ including setup failure under the ideal sampling
model for its seed-derived public parameters. Each baseline retains its native
security model and parameters. The artifact gives interactive error accounting
and the scope of the manuscript's Fiat--Shamir analysis.

\subsection{Comparison with Existing PCS}

Figure~\ref{fig:gust-gold-scaling} compares Gust with WHIR, BaseFold and
HyperFold over Goldilocks. BaseFold[RS] uses an RS terminal code and random
explicit upper folds. Gust[HFCRS] uses local HFC mixing above a systematic RS
bottom. Both Gust configurations use the optimized verifier.
""" + gold + r"""

Figure~\ref{fig:gust-m127-scaling} compares the $M_{127}$ configurations.
BaseFold[QA] uses a Walsh QA bottom. The measured Brakedown implementation
uses an RS bottom, and Quasar D3 is the implementation with the strict-radius
query ledger. Gust[HFC] uses Cauchy mixing with a systematic dense bottom
over $M_{127}$.
""" + m127 + r"""

\begin{figure*}[t]
\centering
\includegraphics[width=\linewidth]{experiments/figures/paper-goldilocks-r2.pdf}
\caption{Goldilocks PCS scaling at starting rate $1/2$. BaseFold[RS] uses an
RS terminal code. Curves connect consecutive measured sizes.}
\label{fig:gust-gold-scaling}
\end{figure*}

\begin{figure*}[t]
\centering
\includegraphics[width=\linewidth]{experiments/figures/paper-m127-r2.pdf}
\caption{$M_{127}$ PCS scaling at starting rate $1/2$. The available
BaseFold[QA] and Quasar D3 measurements cover fewer sizes.}
\label{fig:gust-m127-scaling}
\end{figure*}

\subsection{Effect of Rate Shifting}

Table~\ref{tab:gust-rate-shifting} pairs fixed-rate S0 with progressive S2.
Each pair shares the code chain, polynomial, evaluation point, commitment,
fold geometry, implementation and two-opening error target. We recalculate
proximity parameters and query counts for each schedule.
""" + shifting + r"""

Table~\ref{tab:gust-generic-qa} repeats the experiment with a Goldilocks
non-foldable QA family using the generic encoding and transpose paths.
""" + qa + rf"""

Stage parameters, full measurements and replay commands are available in
the \href{{{URL}}}{{Gust experimental artifact}}.

\input{{experiments/tables/paper-rate-shifting.tex}}
\input{{experiments/tables/paper-generic-qa.tex}}
"""
    (PAPER / "Gust_Experimental_Evaluation.tex").write_text(report)
    appendix = r"""\section{Additional Performance Results}
\label{app:gust-additional}

Tables~\ref{tab:gust-gold-full} and \ref{tab:gust-m127-full} give the underlying
measurements at $N=2^{24},2^{26},2^{28}$ at starting rate $1/2$. Prove is the
per-sample sum of Commit and Open, summarized with the same statistic as the
component timings. Peak RSS measures the whole process. Dashes indicate
unavailable measurements.

Table~\ref{tab:gust-quarter} gives selected rate-$1/4$ results at $N=2^{28}$.
Gust uses a rate-$1/2$ base code and doubles the root codeword length.
This extends the manuscript's construction, which starts from an uninflated
root. These results describe the performance of that extension.

\input{experiments/tables/paper-gold-full.tex}
\input{experiments/tables/paper-m127-full.tex}
\input{experiments/tables/paper-quarter.tex}
"""
    (PAPER / "Gust_Additional_Results.tex").write_text(appendix)
    for field, stem in (("Goldilocks", "gold"), ("M127", "m127")):
        rows = table_rows(main, field, "1/2", (24, 26, 28))
        caption = ("Goldilocks" if field == "Goldilocks" else "$M_{127}$") + " at starting rate $1/2$."
        (TABLES / f"paper-{stem}-full.tex").write_text(table(
            rows, caption, f"tab:gust-{stem}-full", METRICS, HEADERS))
    selected = [r for field in FIELDS for r in table_rows(main, field, "1/4", (28,))]
    (TABLES / "paper-quarter.tex").write_text(table(
        selected, "Selected rate-$1/4$ measurements. The Gust rows use root inflation.",
        "tab:gust-quarter", METRICS, HEADERS))
    for rows, name, cap, metrics, titles in (
        (ablations, "rate-shifting", "Fixed-rate and progressive inflation at starting rate $1/2$.",
         ("open_ms", "verify_32_ms", "total_kib"), ("Open (s)", "Verify (ms)", "Proof (KiB)")),
        ([r for r in generic if r["bits"] in (20, 24)], "generic-qa",
         "Generic Goldilocks QA with fixed-rate and progressive inflation. The artifact records the full size grid and measurement status.",
         ("commit_ms", "open_ms", "verify_32_ms", "total_kib"),
         ("Commit (s)", "Open (s)", "Verify (ms)", "Proof (KiB)")),
    ):
        # Pair by size to keep the table's horizontal rules between sizes.
        rows = sorted(rows, key=lambda r: r["bits"])
        (TABLES / f"paper-{name}.tex").write_text(table(
            rows, cap, f"tab:gust-{name}", ("schedule", "queries", *metrics), ("Schedule", "Queries", *titles)))


def write_readable(main, ablations, generic):
    output = ["# Gust paper results", "",
              "Commit and Open are in seconds. Verify uses each native driver and is in milliseconds.",
              "Proof includes the commitment. Peak RSS is in GiB.", ""]
    for field in FIELDS:
        for rate in ("1/2", "1/4"):
            wanted = [r for bits in (20, 22, 24, 26, 28, 30) for r in main if r["bits"] == bits
                      and r["field"] == field and r["initial_rate"] == rate]
            output.extend((f"## {field}, starting rate {rate}", "",
                           "| PCS | log₂ N | Commit | Open | Prove | Verify | Proof (KiB) | Peak RSS | Source |",
                           "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |"))
            for r in wanted:
                name = r.get("data_origin") or r["status"]
                source = f"[{name}](../{r['source']})" if r.get("source") else name
                cells = [r["system"], str(r["bits"]), *[tex_cell(r, k) for k in METRICS], source]
                output.append("| " + " | ".join(cells) + " |")
            output.append("")
    for title, rows in (("Rate-shifting ablation", ablations), ("Generic non-foldable QA", generic)):
        output.extend((f"## {title}", "",
                       "| PCS | log₂ N | Schedule | Queries | Commit | Open | Verify | Proof (KiB) | Peak RSS | Paired samples |",
                       "| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"))
        for r in rows:
            cells = [r["system"], str(r["bits"]), *[tex_cell(r, k) for k in
                     ("schedule", "queries", "commit_ms", "open_ms", "verify_32_ms", "total_kib", "rss_gib")],
                     str(r.get("verified_paired_samples", ""))]
            output.append("| " + " | ".join(cells) + " |")
        output.append("")
    output.extend((r"## Single-core verification at \(2^{24}\)", "",
                   "| PCS | Field | Verify (ms) | Timing boundary |",
                   "| --- | --- | ---: | --- |"))
    for row in main:
        if row["bits"] != 24 or row["initial_rate"] != "1/2":
            continue
        if "verify_1_native_ms_median" in row:
            ms = row["verify_1_native_ms_median"]
            boundary = row["verify_1_boundary"]
        else:
            ms = value(row, "verify_1_wire_ms")
            boundary = row.get("verify_boundary", "")
        if ms is not None:
            output.append(f"| {row['system']} | {row['field']} | {ms:.2f} | {boundary} |")
    (ROOT / "processed/paper_results.md").write_text("\n".join(output) + "\n")


if __name__ == "__main__":
    main, ablations, generic, _ = collect()
    write_tex(main, ablations, generic)
    write_readable(main, ablations, generic)
    write_figures(main)
