#!/usr/bin/env python3
"""Write the experimental findings from the published summary tables."""

from pathlib import Path

from parameters import ROOT
from run import read_rows

OUT = ROOT / "processed"
NAMES = {"rs": "Gust[RS]", "hfc-rs": "Gust[HFCRS]"}


def val(row, key, precision=2):
    result = row.get(key)
    return "—" if result in ("", None) else f"{float(result):,.{precision}f}"


def arrow(fixed, progress, key, precision):
    return f"{val(fixed, key, precision)} → {val(progress, key, precision)}"


def main():
    main_rows = read_rows(OUT / "main_results_prior.csv")
    rates = read_rows(OUT / "rate_shifting_prior.csv")
    schedules = read_rows(OUT / "inflation_schedules.csv")
    distance = read_rows(OUT / "distance_bounds.csv")
    verifier = read_rows(OUT / "verifier_breakdown.csv")
    ablation = read_rows(OUT / "foldable_ablation.csv")
    setups = read_rows(OUT / "setup_memory.csv")
    nonfoldable = read_rows(OUT / "non_foldable_prior.csv")
    failures = read_rows(OUT / "failure_log.csv")
    chunks = [
        "# Gust 实验发现", "",
        "正式性能数据来自新执行的 Release 样本。Gust[RS] 和 Gust[HFCRS] 覆盖 Goldilocks 的五个主规模。"
        "有限长度分析覆盖 Goldilocks、M127 和二元扩域的真实基数。主表保留每个 baseline 的原生安全性和验证入口。",
        "", "## 不同基码在同一域中如何表现？", "",
        "| 系统 | 域 | Prove（ms） | Verify 1 核（ms） | Verify 32 核（ms） | 总证明（KiB） | 样本数 |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for row in sorted(main_rows, key=lambda r: (r["field"], r["system"])):
        if row["bits"] != "24" or row["coverage"] != "complete":
            continue
        one = row.get("verify_1_wire_ms_median") or row.get("verify_1_ms_median")
        many = row.get("verify_32_wire_ms_median") or row.get("verify_32_ms_median")
        chunks.append(
            f"| {row['system']} | {row['field']} | {val(row, 'prove_ms_median')} | "
            f"{val({'v': one}, 'v')} | {val({'v': many}, 'v')} | {val(row, 'total_kib_median')} | {row['samples']} |"
        )
    n28 = {r["system"]: r for r in main_rows if r["bits"] == "28" and r["coverage"] == "complete"}
    n28_statement = ""
    if {"Gust[HFCRS]", "Gust[RS]", "WHIR"} <= n28.keys():
        hfc, rs, whir = (n28[name] for name in ("Gust[HFCRS]", "Gust[RS]", "WHIR"))
        n28_statement = (
            f"在 $N=2^{{28}}$，Gust[HFCRS]、Gust[RS] 和 WHIR 的 Prove 中位数分别为 "
            f"{val(hfc,'prove_ms_median',1)}、{val(rs,'prove_ms_median',1)} 和 "
            f"{val(whir,'prove_ms_median',1)} ms。总证明分别为 {val(hfc,'total_kib_median',1)}、"
            f"{val(rs,'total_kib_median',1)} 和 {val(whir,'total_kib_median',1)} KiB。"
            "WHIR 在该规模发送的证明更小。"
        )
    chunks.extend([
        "",
        "表中 $N=2^{24}$。WHIR 使用相同 Goldilocks 扩域、消息、评价点、初始码率和 PoW。"
        "它报告原生单次打开的 RBR 安全性，末端形状也不同。HyperFold 的验证计时使用解码对象。"
        "BaseFold 和 FRI-Binius 保留原生验证和随机种子口径。表格的空值表示对应边界未测量。"
        "跨系统等安全性标记为 false。[主结果 CSV](processed/main_results_prior.csv)",
        "", n28_statement,
        "", "## Rate shifting 节省了什么？", "",
        "| 基码 | $\\log_2 N$ | 列查询数 | 总证明（KiB） | Open（ms） | Verify 1 核（ms） |",
        "| --- | ---: | ---: | ---: | ---: | ---: |",
    ])
    for base, name in NAMES.items():
        for size in ("20", "24", "28"):
            pair = {row["schedule"]: row for row in rates
                    if row["base"] == base and row["bits"] == size and row["coverage"] == "complete"}
            if pair.keys() < {"S0", "S2"}:
                continue
            a, b = pair["S0"], pair["S2"]
            chunks.append(f"| {name} | {size} | {arrow(a,b,'requested_queries_median',0)} | "
                          f"{arrow(a,b,'total_kib_median',1)} | {arrow(a,b,'open_ms_median',1)} | "
                          f"{arrow(a,b,'verify_1_wire_ms_median',2)} |")
    chunks.extend([
        "",
        "左侧是固定码率 S0，右侧是 progressive S2。初始承诺及 setup 种子配对一致，编码和 claim tracking 路径固定。"
        "额外 parity 生成和查询重建使 opening 变慢。RS 的验证也随稀疏列展开变慢，HFCRS 的变化较小。"
        "列抽样数、唯一叶数和认证哈希分别记账。[Rate-shifting 数据](processed/rate_shifting_prior.csv)",
        "", "## 哪些 schedule 值得保留？", "",
        "| 基码 | 规模 | 最快 Open | 最小证明 | 折中 | Open/证明 Pareto 点 |",
        "| --- | ---: | --- | --- | --- | --- |",
    ])
    for base, name in NAMES.items():
        for size in ("20", "24", "28"):
            group = [r for r in schedules if r["base"] == base and r["bits"] == size and r["coverage"] == "complete"]
            if not group:
                continue
            fast = min(group, key=lambda r: float(r["open_ms_median"]))
            small = min(group, key=lambda r: float(r["total_kib_median"]))
            balanced = next(r for r in group if r["schedule"] == "S2")
            frontier = ", ".join(r["schedule"] for r in group if r["pareto_open_proof"] == "True")
            chunks.append(f"| {name} | {size} | {fast['schedule']}（{val(fast,'open_ms_median',1)} ms） | "
                          f"{small['schedule']}（{val(small,'total_kib_median',1)} KiB） | "
                          f"S2（{val(balanced,'total_kib_median',1)} KiB） | {frontier} |")
    chunks.extend([
        "",
        "两个基码的主实验都选 S2。S5 在第一个可膨胀 stage 就使用 16 倍膨胀，"
        "第二棵树的符号数接近初始树，降低了通信但增加构树和开证明成本。"
        "S2 与 S4 在现有递归深度下完全相同，作为一个配置运行。"
        "查询分配和稀疏权重由各自距离下界重新计算。[Schedule 搜索数据](processed/inflation_schedules.csv)",
        "", "## 有限长度界的差异", "",
    ])
    examples = [r for r in distance if r["field"] == "Goldilocks" and r["n"] == "1024"
                and r["sigma"] == "16" and r["w"] == "16"]
    for x in examples:
        chunks.append(f"- {x['bound']} 的保证相对距离为 {float(x['relative_distance']):.4f}，"
                      f"查询数为 {x['queries']}。达到相对距离 1/2 的最小整数权重为 "
                      f"{x['min_w_for_relative_distance_half'] or '未达到'}。")
    chunks.extend([
        "",
        "这里使用同一 setup failure 预算和 MDS 基码。直接界对固定码字控制全部 parity 零点，再对码字数取并集。"
        "拆分界将漏命中和随机抵消分别计数，显著降低所需权重。MDS shortening 在该代表配置没有进一步降低查询数，"
        "分箱计算在其他参数上也可能给出更松的界。对大码字使用的是理论下界。"
        "[距离数据](processed/distance_bounds.csv) · [推导与假设](security/README.md)",
        "", "## Local decomposition 和 rank-one tracking", "",
        "| $\\log_2 N$ | V0 Open（ms） | V1 Open（ms） | V2 Open（ms） | V3 Open（ms） |",
        "| --- | ---: | ---: | ---: | ---: |",
    ])
    for size in ("16","18","20","22","24","26","28"):
        group = {r["variant"]: r for r in ablation if r["bits"] == size and r["coverage"] == "complete"
                 and r["suite"] == "ablation"}
        if group:
            chunks.append(f"| {size} | " + " | ".join(val(group.get(v, {}),"open_ms_median",1) for v in
                          ("V0","V1","V2","V3")) + " |")
    group = {r["variant"]: r for r in ablation if r["bits"] == "28" and r["coverage"] == "complete"
             and r["suite"] == "ablation"}
    if len(group) == 4:
        optimized = group["V3"]
        chunks.extend([
            "", f"在 $N=2^{{28}}$，V0 到 V1 的 base-code refresh 由 {val(group['V0'],'refresh_ms_median',1)} "
            f"降至 {val(group['V1'],'refresh_ms_median',1)} ms。V1 的稠密转置耗时 "
            f"{val(group['V1'],'transpose_ms_median',1)} ms，V3 的秩一跟踪耗时 "
            f"{val(group['V3'],'rank_one_ms_median',1)} ms。",
            f"V3 的融合 BEEP scan 和 Open 阶段构树分别耗时 "
            f"{val(optimized,'beep_fused_scan_ms_median',1)} 和 "
            f"{val(optimized,'open_merkle_tree_ms_median',1)} ms。两项优化后，"
            f"稠密 equality weights 的初始化和滚动更新合计耗时 "
            f"{val(optimized,'dense_equality_work_ms_median',1)} ms，是最大的已计时组件。",
        ])
    chunks.extend([
        "",
        "四条路径对同一个输入、setup 和调度的序列化 proof 完全一致。"
        "秩一跟踪把查询权重保留在 native 列和长度为折叠宽度的因子上，普通 equality weights 仍参与稠密扫描。"
        "V3 在 $2^{16}$ 和 $2^{20}$ 的 Open 中位数高于 V0。较大规模的组件节省更明显。"
        "看同一末端和全 16 路几何的 $2^{16},2^{20},2^{24},2^{28}$ 曲线。"
        "这些点反映有限规模下的归一化耗时，渐近复杂度需要从协议和编码算法证明。"
        "[消融数据](processed/foldable_ablation.csv)",
        "", "## Verifier generator evaluation", "",
        "| $\\log_2 N$ | Dense 1 核（ms） | Independent 1 核（ms） | Batched 1 核（ms） | Batched 32 核（ms） |",
        "| --- | ---: | ---: | ---: | ---: |",
    ])
    for size in ("20","24","28"):
        group = {(r["backend"], r["threads"]): r for r in verifier if r["profile"] == "False"
                 and r["log2_n"] == size and int(r["samples"]) >= 3}
        if group:
            keys = (("dense-columns","1"),("independent-columns","1"),("ab","1"),("ab","32"))
            chunks.append(f"| {size} | " + " | ".join(val(group.get(k, {}),"verify_ms_median",2) for k in keys) + " |")
    chunks.extend([
        "",
        "独立路径逐项展开不同历史列。批处理路径先去重，再自底向上共享父列计算。三种模式验证相同的 proof 并使用相同的 Merkle 后端。"
        "Dense 路径遍历所有 native 列，实际分配较大工作集。批处理路径主要是串行和 SIMD 代码，"
        "增加线程数的收益应沿实测线程曲线解释。审计保留原始展开项和每层活跃列数。"
        "[Verifier 数据](processed/verifier_breakdown.csv)",
        "", "## Setup、内存和一般线性码", "",
        "| 基码 | $\\log_2 N$ | Setup 按需 → 预生成（ms） | Open 按需 → 预生成（ms） | RSS 按需 → 预生成（GiB） |",
        "| --- | ---: | ---: | ---: | ---: |",
    ])
    for (base, bits) in sorted({(r["base"],r["bits"]) for r in setups}):
        pair = {r["setup_mode"]: r for r in setups if r["base"] == base and r["bits"] == bits}
        if pair.keys() < {"seeded on demand","precomputed"}:
            continue
        a,b = pair["seeded on demand"],pair["precomputed"]
        chunks.append(f"| {NAMES[base]} | {bits} | {arrow(a,b,'setup_ms_median',1)} | "
                      f"{arrow(a,b,'open_ms_median',1)} | {arrow(a,b,'rss_gib_median',2)} |")
    chunks.extend([
        "", "两个 Setup 模式持久化相同的公开 seed 描述符。预生成把 parity 边驻留在内存中。"
        "CSV 单列报告 setup 阶段峰值、运行峰值、物化参数大小和复用 1、10、100、1000 次的摊销成本。"
        "[Setup 数据](processed/setup_memory.csv)", "",
    ])
    qa = [r for r in nonfoldable if r["suite"] == "non-foldable" and r["coverage"] == "complete"]
    for r in qa:
        chunks.append(f"- Goldilocks generic QA 在 $N=2^{{{r['bits']}}}$、{r['schedule']} 的"
                      f"总证明为 {val(r,'total_kib_median',1)} KiB，Open 为 {val(r,'open_ms_median',1)} ms，"
                      f"1 核 Verify 为 {val(r,'verify_1_wire_ms_median',1)} ms。")
    chunks.extend([
        "", "QA 在每一层使用独立的 Walsh 谱码和通用编码与转置。距离来源是可证的理想 setup 码族下界。"
        "该结果提供 Goldilocks 上的非折叠实例，M127 Gust[HFCQA] 仍缺实现。"
        "[Generic QA 数据](processed/non_foldable_prior.csv)",
        "", "## 范围和失败记录", "",
        "- Gust 的 M127 BaseFold、M127 HFCQA 和二元域 AddRS 绑定尚未实现。"
        "这些域的实测数据来自独立 baseline。Flock 使用 rate-1/2 UDR 配置并关闭两类 PoW，"
        "其安全性列保留 Flock 的原生逐层误差口径。 [覆盖表](processed/coverage_prior.csv)",
        "- 原型只支持实际宏轮宽度 16，最后阶段在剩余两比特时采用宽度 4。"
        "已保存这些配置的几何和时间，固定规模的宽度对照与 Figure 12–13 暂缺。 [Folding width 数据](processed/folding_width.csv)",
        "- Gust JSON 中的安全性是 BEEP 交互 oracle 模型下完整 two-adaptive-opening 错误和。"
        "随机 HFC、QA 和稀疏码的 setup 分布采用理想独立抽样假设。Fiat–Shamir ROM 保证和固定种子距离证书单独留空。",
        "- 当前工作区只有 HyperFold 草稿。Gust 第 4–6 节仍需逐条对照。实验中的三条距离界写明了独立推导与有限长度分箱选择。",
        "- 主实验使用 NUMA 节点 2，prover 消融和 verifier 重放使用 NUMA 节点 3。Setup 对照使用节点 1。"
        "计时报告给出各自 CPU 亲和性。不同套件的绝对耗时按它们的运行条件解释。",
        f"- 已记录 {len(failures)} 个正式运行失败或未完成的尝试。保留原始日志与成功样本，"
        "未运行点没有插值。[失败记录](processed/failure_log_prior.csv)",
    ])
    (ROOT / "findings.md").write_text("\n".join(chunks) + "\n")


if __name__ == "__main__":
    main()
