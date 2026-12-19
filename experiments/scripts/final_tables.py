#!/usr/bin/env python3
"""Render the manuscript and appendix from verified final measurements."""

from final_results import ORDER, OUT
from final_parameters import PAIRS
from run import ROOT, read_rows

HEAD = {
    "commit_ms": ("Commit (s)", 1000), "open_ms": ("Open (s)", 1000),
    "prover_ms": ("Prover (s)", 1000), "verify_ms": ("Verify (ms)", 1),
    "total_kib": ("Proof (KiB)", 1), "rss_gib": ("RSS (GiB)", 1), "query_count": ("Queries", 1),
}
PERFORMANCE = ("commit_ms", "open_ms", "prover_ms", "verify_ms", "total_kib")


def available(row):
    return row.get("status") == "verified" and int(row["samples"]) >= 3


def num(row, metric):
    return float(row[metric if metric == "query_count" else metric + "_median"])


def cell(row, metric):
    if not available(row):
        return "--"
    value = num(row, metric)/HEAD[metric][1]
    return f"{value:.0f}" if metric == "query_count" else f"{value:.2f}"


def tabular(leading, metrics, rows, caption, label):
    alignment = "l"*len(leading) + "r"*len(metrics)
    labels = [*leading, *(HEAD[metric][0] for metric in metrics)]
    lines = [
        r"\begin{table}[t]", r"\centering", r"\small", r"\setlength{\tabcolsep}{3.4pt}",
        rf"\caption{{{caption}}}", rf"\label{{tab:{label}}}",
        r"\sbox{0}{%", rf"\begin{{tabular}}{{@{{}}{alignment}@{{}}}}",
        r"\toprule", " & ".join(labels) + r" \\", r"\midrule",
    ]
    lines += [" & ".join(row) + r" \\" for row in rows]
    lines += [r"\bottomrule", r"\end{tabular}%", "}",
              r"\ifdim\wd0>\linewidth\resizebox{\linewidth}{!}{\usebox{0}}\else\usebox{0}\fi",
              r"\end{table}", ""]
    return "\n".join(lines)


def perf_table(index, field, bits_set, rate, *, appendix=False):
    metrics = (*PERFORMANCE, "rss_gib") if appendix else PERFORMANCE
    quarter = rate == "1/4"
    rows = []
    unsupported = missing = False
    for bits in bits_set:
        for scheme in ORDER[field]:
            row = index[field, scheme, rate, bits]
            name = scheme
            if row["equal_security_comparable"] == "False" and row["status"] != "unsupported":
                name += r"$^\dagger$"
            if row["status"] == "unsupported":
                name += r"$^\ddagger$"
                unsupported = True
            elif not available(row):
                name += r"$^*$"
                missing = True
            prefix = [name] if quarter else [rf"$2^{{{bits}}}$", name]
            rows.append(prefix + [cell(row, m) for m in metrics])
    field_tex = "Goldilocks" if field == "Goldilocks" else "$M_{127}$"
    notes = [r"$^\dagger$ native conditional BaseFold parameters."]
    if unsupported:
        notes.append(r"$^\ddagger$ unsupported at this starting rate.")
    if missing:
        notes.append(r"$^*$ fewer than three verified measurements.")
    caption = f"{field_tex} PCS performance at starting rate ${rate}$. " + " ".join(notes)
    label = f"gust-final-{'app' if appendix else 'main'}-{field.lower()}-r{rate[-1]}"
    return tabular(("PCS",) if quarter else ("$k$", "PCS"), metrics, rows, caption, label)


def pair_table(rows, generic=False):
    grouped = {(r["scheme"], int(r["log2_n"]), r["schedule"]): r for r in rows}
    systems = ("Gust[QA]",) if generic else ("Gust[RS]", "Gust[HFCRS]", "Gust[HFC]", "Gust[BaseFold]")
    metrics = ("query_count", "commit_ms", "open_ms", "verify_ms", "total_kib") if generic else (
        "query_count", "open_ms", "verify_ms", "total_kib")
    entries = []
    for system in systems:
        for bits in PAIRS:
            left, right = (grouped[system, bits, schedule] for schedule in ("S0", "S2"))
            cells = [cell(left, m) + r"$\to$" + cell(right, m) for m in metrics]
            entries.append(([str(bits)] if generic else [system, str(bits)]) + cells)
    caption = ("Generic Gust[QA] with independently encoded layers over Goldilocks."
               if generic else "Effect of rate shifting for the foldable Gust instances.")
    if any("--" in entry for row in entries for entry in row):
        caption += " Dashes indicate fewer than three verified measurements."
    caption += r" Each cell reads fixed rate $\to$ rate shifting. Starting rate $1/2$."
    return tabular((r"$\log_2 N$",) if generic else ("Gust instance", r"$\log_2 N$"),
                   metrics, entries, caption, "gust-final-qa" if generic else "gust-final-rate")


def baseline_paragraph(index, field, baseline, gust):
    n = max((bits for bits in PAIRS
             if all(available(index[field, name, "1/2", bits]) for name in (baseline, gust))), default=0)
    if not n:
        return ""
    base, current = (index[field, name, "1/2", n] for name in (baseline, gust))
    def ratio(metric):
        a, b = num(base, metric), num(current, metric)
        factor = max(a,b)/min(a,b)
        direction = ("lower" if b < a else "higher") if metric != "total_kib" else ("smaller" if b < a else "larger")
        return rf"\({factor:.2f}\times\) {direction}" if factor >= 1.06 else "similar"
    description = (f"At $N=2^{{{n}}}$, {gust} has {ratio('commit_ms')} commitment time, "
                   f"{ratio('open_ms')} opening time, and {ratio('verify_ms')} verification latency relative to {baseline}. "
                   f"Its proof size is {ratio('total_kib')}.")
    if baseline.startswith("BaseFold"):
        description += " This comparison uses BaseFold's native conditional configuration."
    elif baseline in ("Quasar", "Brakedown"):
        description += " The baseline uses native base-field challenges."
    return rf"\paragraph{{{baseline}.}} {description}"


def optimization_paragraph(rows):
    data = {(int(r["log2_n"]), r["mode"]): r for r in rows}
    complete = []
    for n in (24, 28):
        dense, optimized = (data[n, mode] for mode in (
            "Full re-encoding + dense claims", "Local decomposition + separable claims"))
        if available(dense) and available(optimized) and int(optimized["byte_identical_paired_proofs"]) == 3:
            complete.append((n, dense, optimized))
    if not complete:
        return ""
    parts = [
        f"$2^{{{n}}}$ ({cell(a,'open_ms')} to {cell(b,'open_ms')} s, "
        + rf"\({num(a,'open_ms')/num(b,'open_ms'):.2f}\times\))"
        for n, a, b in complete
    ]
    n, dense, optimized = complete[-1]
    return (
        r"\paragraph{Local decomposition and separable claims.} "
        "With the same BaseFold-style code, queries, and inputs, the optimized opening improves at "
        + " and ".join(parts) + ". "
        + f"At $N=2^{{{n}}}$, process peak RSS changes from {cell(dense,'rss_gib')} to "
        + f"{cell(optimized,'rss_gib')} GiB. The initial weight construction changes from "
        + f"{num(dense,'initial_weights_ms')/1000:.2f} to {num(optimized,'initial_weights_ms')/1000:.2f} s. "
        + "The prover replaces dense transposition with factored updates and refreshes oracles with local inverses. "
        + "Each paired execution produces identical serialized proof bytes."
    )


def rate_paragraph(rows, generic=False):
    pairs = {(r["scheme"], int(r["log2_n"]), r["schedule"]):r for r in rows}
    observations = []
    for scheme in dict.fromkeys(r["scheme"] for r in rows):
        left, right = (pairs[scheme,28,s] for s in ("S0","S2"))
        if available(left) and available(right):
            observations.append((scheme, left, right))
    if not observations:
        return ""
    if generic:
        _, left, right = observations[0]
        return (
            "Independent QA encoders use the same rate schedule. At $N=2^{28}$ this changes "
            f"the query count from {cell(left,'query_count')} to {cell(right,'query_count')} and the proof from "
            f"{cell(left,'total_kib')} to {cell(right,'total_kib')} KiB. The generic verifier evaluates "
            "generator columns directly and its latency remains dominated by the column arithmetic."
        )
    detail = ", ".join(rf"{name} by \({num(left,'query_count')/num(right,'query_count'):.2f}\times\)"
                       for name, left, right in observations)
    lo = min(num(left,"total_kib")/num(right,"total_kib") for _,left,right in observations)
    hi = max(num(left,"total_kib")/num(right,"total_kib") for _,left,right in observations)
    slower = [name for name, left,right in observations if num(right,"open_ms") > num(left,"open_ms")*1.05]
    open_text = (" Opening time grows for " + ", ".join(slower)
                 + ", where the prover builds longer low-rate oracles.") if slower else ""
    return (
        "We compare equal inputs and independently calibrate consistency queries at each stage. "
        "The fixed-rate run uses no inflation. "
        f"At $N=2^{{28}}$, rate shifting reduces column queries for {detail}. "
        rf"The corresponding proof-size reductions are \({lo:.2f}\times\) to \({hi:.2f}\times\)."
        + open_text
    )


def findings(results, index, paired, generic, ablation):
    successful = [r for r in results if available(r)]
    lines = [
        "# Gust 的最终实验",
        "",
        f"主对比和附录共 {len(results)} 个配置，{len(successful)} 个配置有三份通过验证的正式样本。",
        "验证口径、统计误差的范围和空值原因见运行账本。[性能数据](processed/main_results.csv) · "
        "[安全性参数](security/security_comparison.csv) · [覆盖情况](processed/coverage.csv)",
        "",
        "## 半码率，规模 2²⁸",
        "",
        "| 域 | PCS | Commit (s) | Open (s) | Prover (s) | Verify (ms) | Proof (KiB) |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for field, schemes in ORDER.items():
        for scheme in schemes:
            row = index[field, scheme, "1/2", 28]
            if available(row):
                name = scheme + ("（原生安全口径）" if row["equal_security_comparable"] == "False" else "")
                lines.append("| " + " | ".join([field, name, *(cell(row, m) for m in PERFORMANCE)]) + " |")
    lines += ["", "## 码率迁移", ""]
    groups = {(r["scheme"], int(r["log2_n"]), r["schedule"]): r for r in paired + generic}
    for scheme in dict.fromkeys(r["scheme"] for r in paired + generic):
        left, right = (groups[scheme,28,s] for s in ("S0","S2"))
        if available(left) and available(right):
            lines.append(f"- {scheme} 的查询数从 {cell(left,'query_count')} 降至 {cell(right,'query_count')}，"
                         f"证明从 {cell(left,'total_kib')} 降至 {cell(right,'total_kib')} KiB，"
                         f"Open 从 {cell(left,'open_ms')} 变为 {cell(right,'open_ms')} 秒。")
    lines += ["", "[成对码率迁移数据](processed/rate_shifting.csv) · [非折叠 QA 数据](processed/non_foldable.csv)",
              "", "## BaseFold 型 Gust 的开证明优化", ""]
    profiles = {(int(r["log2_n"]), r["mode"]): r for r in ablation}
    for n in (24,28):
        dense, optimized = (profiles[n, mode] for mode in (
            "Full re-encoding + dense claims", "Local decomposition + separable claims"))
        if available(dense) and available(optimized):
            lines.append(f"- 规模 2^{n} 的 Open 从 {cell(dense,'open_ms')} 降至 {cell(optimized,'open_ms')} 秒，"
                         f"峰值 RSS 从 {cell(dense,'rss_gib')} 降至 {cell(optimized,'rss_gib')} GiB，"
                         f"{optimized['byte_identical_paired_proofs']} 对证明逐字节相同。")
    lines += [
        "",
        "在 2²⁸，Gust 把 16 路编码合在一次列承诺中，每路进行 18 层二元混合。"
        "原生 BaseFold 对完整向量执行 22 层。两者根 oracle 都含 2N 个域元素。"
        "Gust 每个叶节点存 16 个元素，原生 BaseFold 每个叶节点存 2 个元素。"
        "这使 Gust 的根树叶节点少八倍。Gust 在 Open 时重建被查询的子树，"
        "将部分树计算从 Commit 移到了 Open。原生 BaseFold 的分阶段计时只有聚合 Commit，"
        "因此无法单独量出两项因素各自的加速比例。",
        "",
        "[优化消融和 profiling](processed/foldable_ablation.csv) · [此前的实现分析](gust-basefold-qa-m127.md)",
        "",
        "## 实验边界",
        "",
        "- 原生 BaseFold 两种基码继续使用条件式普通知识可靠性参数。四分之一码率的 BaseFold[QA]、"
        "Brakedown 和 Quasar 受原生码形状限制。Brakedown 和 Quasar 使用 M127 基域挑战。",
        "- Goldilocks 非折叠 QA 的 20、24、28 位配对样本通过复用审计。"
        "旧版 22、26 位数据和 30 位未完成记录已保留。",
        "",
        "[失败与重试](processed/failure_log.csv) · [此前实验的结论](findings_prior.md)",
    ]
    (ROOT / "findings.md").write_text("\n".join(lines) + "\n")


def main():
    results = read_rows(OUT / "main_results.csv")
    index = {(r["field"],r["scheme"],r["initial_rate"],int(r["log2_n"])): r for r in results}
    paired, generic, ablation = (read_rows(OUT / file) for file in (
        "rate_shifting.csv", "non_foldable.csv", "foldable_ablation.csv"))
    setup = r"""\section{Evaluation}
\label{sec:evaluation}
\subsection{Experimental Setup}
We benchmark on 32 physical cores of one NUMA node of an AMD EPYC 9754 server, with a fixed CPU affinity and first-touch allocation. Each profile has an independent warm-up and at least three verified measurements. We report medians. Prover time is computed as Commit plus Open within each sample. Open includes serialization. Verify times in-memory parsing and verification of an opening with public setup and the evaluation statement fixed. The proof size includes the serialized commitment. The artifact contains ranges, IQRs, one-thread verification where available, and execution receipts.

We target a total single-opening interactive error of at most $2^{-100}$ and disable grinding. We account for code setup, commitment binding, and all opening rounds. Table entries marked $^\dagger$ use BaseFold's native conditional knowledge-soundness parameters. The artifact records the separate Fiat--Shamir assumptions. Gust and WHIR share the base-field input sampler and Goldilocks challenge basis. HyperFold and BaseFold use their native extension representations. Brakedown and Quasar sample challenges in $M_{127}$ itself.

\subsection{Gust Performance}
The starting rate is $1/2$ for all main comparisons. Gust commits to the interleaved native code. Its proof-size improvement comes from opening sparse samples of comparison oracles whose rates decrease as the message shrinks.
"""
    chunks = [setup, *(perf_table(index, field, PAIRS, "1/2") for field in ORDER)]
    for field, base, gust in (
        ("Goldilocks", "WHIR", "Gust[RS]"), ("Goldilocks", "BaseFold[RS]", "Gust[RS]"),
        ("Goldilocks", "HyperFold[RS]", "Gust[HFCRS]"), ("M127", "BaseFold[QA]", "Gust[BaseFold]"),
        ("M127", "HyperFold[QA]", "Gust[HFC]"), ("M127", "Brakedown", "Gust[HFC]"),
        ("M127", "Quasar", "Gust[BaseFold]"),
    ):
        chunks.append(baseline_paragraph(index, field, base, gust))
    chunks += [optimization_paragraph(ablation), r"\subsection{Effect of Rate Shifting}",
               rate_paragraph(paired), pair_table(paired), rate_paragraph(generic, True), pair_table(generic, True)]
    (ROOT / "Gust_Section7_Final.tex").write_text("\n\n".join(x for x in chunks if x) + "\n")
    appendix = [
        r"\section{Additional Evaluation Results}",
        r"\subsection{Starting rate $1/2$}",
        *(perf_table(index, field, (24,26,28), "1/2", appendix=True) for field in ORDER),
        r"\subsection{Starting rate $1/4$}",
        r"All instances in the following tables use $N=2^{28}$. The quarter-rate Gust configurations use inflation at the commitment stage.",
        *(perf_table(index, field, (28,), "1/4", appendix=True) for field in ORDER),
    ]
    (ROOT / "Gust_Experimental_Appendix_Final.tex").write_text("\n\n".join(appendix) + "\n")
    findings(results, index, paired, generic, ablation)


if __name__ == "__main__":
    main()
