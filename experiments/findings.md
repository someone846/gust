# Gust 的最终实验

主对比和附录共 55 个配置，37 个配置有三份通过验证的正式样本。
验证口径、统计误差的范围和空值原因见运行账本。[性能数据](processed/main_results.csv) · [安全性参数](security/security_comparison.csv) · [覆盖情况](processed/coverage.csv)

## 半码率，规模 2²⁸

| 域 | PCS | Commit (s) | Open (s) | Prover (s) | Verify (ms) | Proof (KiB) |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Goldilocks | Gust[RS] | 6.62 | 12.25 | 18.87 | 2.97 | 294.74 |
| Goldilocks | Gust[HFCRS] | 4.44 | 10.36 | 14.85 | 2.44 | 305.24 |
| Goldilocks | WHIR | 10.02 | 40.37 | 50.34 | 3.02 | 305.31 |
| Goldilocks | BaseFold[RS]（原生安全口径） | 9.68 | 9.46 | 19.36 | 123.18 | 7537.56 |
| Goldilocks | HyperFold[RS] | 6.36 | 9.29 | 15.68 | 68.76 | 5012.91 |
| M127 | Gust[HFC] | 32.00 | 14.91 | 46.95 | 4.61 | 350.13 |
| M127 | Gust[BaseFold] | 8.02 | 14.25 | 22.25 | 12.69 | 465.32 |
| M127 | BaseFold[QA]（原生安全口径） | 16.47 | 10.26 | 27.04 | 71.92 | 4841.41 |
| M127 | Brakedown | 21.75 | 0.76 | 22.55 | 1324.72 | 34237.78 |
| M127 | Quasar | 6.85 | 1.51 | 8.34 | 63.15 | 4733.33 |

## 码率迁移

- Gust[RS] 的查询数从 1037 降至 390，证明从 609.52 降至 294.74 KiB，Open 从 11.15 变为 12.25 秒。
- Gust[QA] 的查询数从 2683 降至 812，证明从 1417.59 降至 543.05 KiB，Open 从 10.75 变为 12.70 秒。

[成对码率迁移数据](processed/rate_shifting.csv) · [非折叠 QA 数据](processed/non_foldable.csv)

## BaseFold 型 Gust 的开证明优化


在 2²⁸，Gust 把 16 路编码合在一次列承诺中，每路进行 18 层二元混合。原生 BaseFold 对完整向量执行 22 层。两者根 oracle 都含 2N 个域元素。Gust 每个叶节点存 16 个元素，原生 BaseFold 每个叶节点存 2 个元素。这使 Gust 的根树叶节点少八倍。Gust 在 Open 时重建被查询的子树，将部分树计算从 Commit 移到了 Open。原生 BaseFold 的分阶段计时只有聚合 Commit，因此无法单独量出两项因素各自的加速比例。

[优化消融和 profiling](processed/foldable_ablation.csv) · [此前的实现分析](gust-basefold-qa-m127.md)

## 实验边界

- 原生 BaseFold 两种基码继续使用条件式普通知识可靠性参数。四分之一码率的 BaseFold[QA]、Brakedown 和 Quasar 受原生码形状限制。Brakedown 和 Quasar 使用 M127 基域挑战。
- Goldilocks 非折叠 QA 的 20、24、28 位配对样本通过复用审计。旧版 22、26 位数据和 30 位未完成记录已保留。

[失败与重试](processed/failure_log.csv) · [此前实验的结论](findings_prior.md)
