# Gust 实验发现

下文保留首轮实验及消融结论。最新版 PCS 主对比覆盖两种起始码率与六个规模，并加入 M127 非 RS 实验。[更新报告](pcs-refresh.md) · [主表](processed/pcs_refresh_tables.md)。

正式性能数据来自新执行的 Release 样本。Gust[RS] 和 Gust[HFCRS] 覆盖 Goldilocks 的五个主规模。有限长度分析覆盖 Goldilocks、M127 和二元扩域的真实基数。主表保留每个 baseline 的原生安全性和验证入口。

## 不同基码在同一域中如何表现？

| 系统 | 域 | Prove（ms） | Verify 1 核（ms） | Verify 32 核（ms） | 总证明（KiB） | 样本数 |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| FRI-Binius | F2^128 | 6,061.23 | — | 8.24 | 492.81 | 3 |
| Flock Ligerito | F2^128 | 239.59 | 2.20 | 2.20 | 597.13 | 3 |
| Gust[HFCRS] | Goldilocks | 946.44 | 2.03 | 1.98 | 245.72 | 5 |
| Gust[RS] | Goldilocks | 1,011.85 | 6.97 | 6.93 | 236.69 | 5 |
| HyperFold[RS] | Goldilocks | 899.34 | — | 31.19 | 2,569.46 | 3 |
| WHIR | Goldilocks | 3,060.51 | 1.77 | 3.46 | 222.77 | 3 |
| BaseFold | M127 | 3,468.64 | — | 54.16 | 10,920.41 | 3 |
| HyperFold[QA] | M127 | 1,219.31 | — | 20.64 | 1,875.65 | 3 |

表中 $N=2^{24}$。WHIR 使用相同 Goldilocks 扩域、消息、评价点、初始码率和 PoW。它报告原生单次打开的 RBR 安全性，末端形状也不同。HyperFold 的验证计时使用解码对象。BaseFold 和 FRI-Binius 保留原生验证和随机种子口径。表格的空值表示对应边界未测量。跨系统等安全性标记为 false。[首轮主结果 CSV](processed/main_results_prior.csv)

在 $N=2^{28}$，Gust[HFCRS]、Gust[RS] 和 WHIR 的 Prove 中位数分别为 14,518.3、18,615.5 和 49,304.1 ms。总证明分别为 318.1、304.0 和 278.3 KiB。WHIR 在该规模发送的证明更小。

## Rate shifting 节省了什么？

| 基码 | $\log_2 N$ | 列查询数 | 总证明（KiB） | Open（ms） | Verify 1 核（ms） |
| --- | ---: | ---: | ---: | ---: | ---: |
| Gust[RS] | 20 | 648 → 344 | 276.1 → 169.6 | 71.3 → 83.1 | 2.40 → 4.48 |
| Gust[RS] | 24 | 867 → 379 | 441.9 → 236.7 | 667.4 → 734.5 | 3.43 → 6.97 |
| Gust[RS] | 28 | 1,085 → 406 | 633.6 → 304.0 | 10,970.2 → 12,078.4 | 4.67 → 8.89 |
| Gust[HFCRS] | 20 | 670 → 357 | 284.2 → 173.3 | 79.2 → 84.0 | 1.24 → 1.17 |
| Gust[HFCRS] | 24 | 903 → 396 | 460.9 → 245.7 | 636.5 → 705.5 | 1.86 → 1.96 |
| Gust[HFCRS] | 28 | 1,138 → 426 | 667.4 → 318.1 | 9,496.5 → 10,566.9 | 2.77 → 2.92 |

左侧是固定码率 S0，右侧是 progressive S2。初始承诺及 setup 种子配对一致，编码和 claim tracking 路径固定。额外 parity 生成和查询重建使 opening 变慢。RS 的验证也随稀疏列展开变慢，HFCRS 的变化较小。列抽样数、唯一叶数和认证哈希分别记账。[Rate-shifting 数据](processed/rate_shifting.csv)

## 哪些 schedule 值得保留？

| 基码 | 规模 | 最快 Open | 最小证明 | 折中 | Open/证明 Pareto 点 |
| --- | ---: | --- | --- | --- | --- |
| Gust[RS] | 20 | S0（71.3 ms） | S5（149.4 KiB） | S2（169.6 KiB） | S0, S1, S2, S5 |
| Gust[RS] | 24 | S0（667.4 ms） | S5（206.9 KiB） | S2（236.7 KiB） | S0, S1, S2, S3, S5 |
| Gust[RS] | 28 | S0（10,970.2 ms） | S5（266.2 KiB） | S2（304.0 KiB） | S0, S2, S5 |
| Gust[HFCRS] | 20 | S0（79.2 ms） | S5（152.8 KiB） | S2（173.3 KiB） | S0, S1, S2, S5 |
| Gust[HFCRS] | 24 | S0（636.5 ms） | S5（214.0 KiB） | S2（245.7 KiB） | S0, S1, S2, S3, S5 |
| Gust[HFCRS] | 28 | S0（9,496.5 ms） | S5（277.6 KiB） | S2（318.1 KiB） | S0, S2, S5 |

两个基码的主实验都选 S2。S5 在第一个可膨胀 stage 就使用 16 倍膨胀，第二棵树的符号数接近初始树，降低了通信但增加构树和开证明成本。S2 与 S4 在现有递归深度下完全相同，作为一个配置运行。查询分配和稀疏权重由各自距离下界重新计算。[Schedule 搜索数据](processed/inflation_schedules.csv)

## 有限长度界的差异

- direct 的保证相对距离为 0.8047，查询数为 90。达到相对距离 1/2 的最小整数权重为 7。
- support_split 的保证相对距离为 0.9565，查询数为 47。达到相对距离 1/2 的最小整数权重为 3。
- shortened_mds 的保证相对距离为 0.9565，查询数为 47。达到相对距离 1/2 的最小整数权重为 3。

这里使用同一 setup failure 预算和 MDS 基码。直接界对固定码字控制全部 parity 零点，再对码字数取并集。拆分界将漏命中和随机抵消分别计数，显著降低所需权重。MDS shortening 在该代表配置没有进一步降低查询数，分箱计算在其他参数上也可能给出更松的界。对大码字使用的是理论下界。[距离数据](processed/distance_bounds.csv) · [推导与假设](security/README.md)

## Local decomposition 和 rank-one tracking

| $\log_2 N$ | V0 Open（ms） | V1 Open（ms） | V2 Open（ms） | V3 Open（ms） |
| --- | ---: | ---: | ---: | ---: |
| 16 | 19.4 | 21.8 | 25.4 | 21.0 |
| 18 | 51.7 | 42.8 | 44.7 | 38.7 |
| 20 | 88.4 | 97.6 | 86.4 | 95.6 |
| 22 | 259.1 | 240.4 | 243.3 | 223.1 |
| 24 | 785.0 | 715.4 | 744.3 | 698.5 |
| 26 | 2,906.8 | 2,728.1 | 2,762.5 | 2,621.0 |
| 28 | 11,135.2 | 10,644.9 | 10,712.1 | 10,242.9 |

在 $N=2^{28}$，V0 到 V1 的 base-code refresh 由 835.6 降至 373.1 ms。V1 的稠密转置耗时 368.0 ms，V3 的秩一跟踪耗时 16.8 ms。
V3 的融合 BEEP scan 和 Open 阶段构树分别耗时 1,588.2 和 1,148.6 ms。两项优化后，稠密 equality weights 的初始化和滚动更新合计耗时 5,481.3 ms，是最大的已计时组件。

四条路径对同一个输入、setup 和调度的序列化 proof 完全一致。秩一跟踪把查询权重保留在 native 列和长度为折叠宽度的因子上，普通 equality weights 仍参与稠密扫描。V3 在 $2^{16}$ 和 $2^{20}$ 的 Open 中位数高于 V0。较大规模的组件节省更明显。看同一末端和全 16 路几何的 $2^{16},2^{20},2^{24},2^{28}$ 曲线。这些点反映有限规模下的归一化耗时，渐近复杂度需要从协议和编码算法证明。[消融数据](processed/foldable_ablation.csv)

## Verifier generator evaluation

| $\log_2 N$ | Dense 1 核（ms） | Independent 1 核（ms） | Batched 1 核（ms） | Batched 32 核（ms） |
| --- | ---: | ---: | ---: | ---: |
| 20 | 14.82 | 1.44 | 1.20 | 1.15 |
| 24 | 253.10 | 2.53 | 2.03 | 1.99 |
| 28 | 4,079.86 | 3.81 | 2.99 | 2.91 |

独立路径逐项展开不同历史列。批处理路径先去重，再自底向上共享父列计算。三种模式验证相同的 proof 并使用相同的 Merkle 后端。Dense 路径遍历所有 native 列，实际分配较大工作集。批处理路径主要是串行和 SIMD 代码，增加线程数的收益应沿实测线程曲线解释。审计保留原始展开项和每层活跃列数。[Verifier 数据](processed/verifier_breakdown.csv)

## Setup、内存和一般线性码

| 基码 | $\log_2 N$ | Setup 按需 → 预生成（ms） | Open 按需 → 预生成（ms） | RSS 按需 → 预生成（GiB） |
| --- | ---: | ---: | ---: | ---: |
| Gust[HFCRS] | 20 | 1.7 → 3.9 | 81.0 → 89.4 | 0.06 → 0.07 |
| Gust[HFCRS] | 24 | 1.9 → 19.6 | 722.4 → 701.9 | 0.92 → 1.07 |
| Gust[HFCRS] | 26 | 1.7 → 63.5 | 2,685.2 → 2,668.5 | 3.73 → 4.38 |
| Gust[HFCRS] | 28 | 1.8 → 176.8 | 10,604.2 → 10,580.5 | 14.98 → 17.51 |
| Gust[RS] | 20 | 1.8 → 3.9 | 84.4 → 76.2 | 0.04 → 0.05 |
| Gust[RS] | 24 | 9.1 → 25.0 | 723.0 → 722.7 | 0.92 → 1.08 |
| Gust[RS] | 26 | 32.0 → 90.5 | 2,925.3 → 2,933.6 | 3.76 → 4.41 |
| Gust[RS] | 28 | 120.0 → 307.6 | 12,060.2 → 11,978.1 | 15.10 → 17.60 |

两个 Setup 模式持久化相同的公开 seed 描述符。预生成把 parity 边驻留在内存中。CSV 单列报告 setup 阶段峰值、运行峰值、物化参数大小和复用 1、10、100、1000 次的摊销成本。[Setup 数据](processed/setup_memory.csv)

- Goldilocks generic QA 在 $N=2^{20}$、S0 的总证明为 555.9 KiB，Open 为 73.9 ms，1 核 Verify 为 9.1 ms。
- Goldilocks generic QA 在 $N=2^{20}$、S2 的总证明为 285.9 KiB，Open 为 101.8 ms，1 核 Verify 为 8.7 ms。
- Goldilocks generic QA 在 $N=2^{24}$、S0 的总证明为 937.5 KiB，Open 为 656.1 ms，1 核 Verify 为 178.8 ms。
- Goldilocks generic QA 在 $N=2^{24}$、S2 的总证明为 397.1 KiB，Open 为 726.6 ms，1 核 Verify 为 178.4 ms。

QA 在每一层使用独立的 Walsh 谱码和通用编码与转置。距离来源是可证的理想 setup 码族下界。该结果提供 Goldilocks 上的非折叠实例，M127 Gust[HFCQA] 仍缺实现。[Generic QA 数据](processed/non_foldable.csv)

## 范围和失败记录

- Gust 的 M127 BaseFold、M127 HFCQA 和二元域 AddRS 绑定尚未实现。这些域的实测数据来自独立 baseline。Flock 使用 rate-1/2 UDR 配置并关闭两类 PoW，其安全性列保留 Flock 的原生逐层误差口径。 [覆盖表](processed/coverage_prior.csv)
- 原型只支持实际宏轮宽度 16，最后阶段在剩余两比特时采用宽度 4。已保存这些配置的几何和时间，固定规模的宽度对照与 Figure 12–13 暂缺。 [Folding width 数据](processed/folding_width.csv)
- Gust JSON 中的安全性是 BEEP 交互 oracle 模型下完整 two-adaptive-opening 错误和。随机 HFC、QA 和稀疏码的 setup 分布采用理想独立抽样假设。Fiat–Shamir ROM 保证和固定种子距离证书单独留空。
- 当前工作区只有 HyperFold 草稿。Gust 第 4–6 节仍需逐条对照。实验中的三条距离界写明了独立推导与有限长度分箱选择。
- 主实验使用 NUMA 节点 2，prover 消融和 verifier 重放使用 NUMA 节点 3。Setup 对照使用节点 1。计时报告给出各自 CPU 亲和性。不同套件的绝对耗时按它们的运行条件解释。
- 已记录 7 个正式运行失败或未完成的尝试。保留原始日志与成功样本，未运行点没有插值。[失败记录](processed/failure_log_prior.csv)
