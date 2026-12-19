# SHIFT-RS 与 WHIR 的 32 线程配对实验

## 实测结果

| log₂ K | 方案 | Commit (s) | Open (s) | Prover (s) | Verify 中位 / P95 (ms) | 总证明 (B) |
|---:|---|---:|---:|---:|---:|---:|
| 24 | WHIR | 0.638 | 2.395 | 3.034 | 1.457 / 1.476 | 187,144 |
| 24 | SHIFT-RS 稀疏膨胀 | 0.276 | 1.252 | 1.526 | 3.480 / 3.548 | 170,592 |
| 24 | SHIFT-RS 直接低码率 | 0.277 | 2.367 | 2.640 | 1.450 / 1.468 | 162,176 |
| 26 | WHIR | 2.417 | 9.422 | 11.839 | 1.582 / 1.605 | 205,072 |
| 26 | SHIFT-RS 稀疏膨胀 | 1.424 | 4.121 | 5.530 | 4.447 / 4.531 | 196,216 |
| 26 | SHIFT-RS 直接低码率 | 1.421 | 9.162 | 10.583 | 1.565 / 1.607 | 187,480 |

以下比例以同规模 WHIR 为基准，分别取组内中位数的比值。

- **SHIFT-RS 稀疏膨胀**。$2^{24}$ 的 Prover 加速 1.99×，Verify 延迟为 2.39×（+2.023 ms），证明减少 16,552 B（8.8%）。$2^{26}$ 的 Prover 加速 2.14×，Verify 延迟为 2.81×（+2.865 ms），证明减少 8,856 B（4.3%）。
- **SHIFT-RS 直接低码率**。$2^{24}$ 的 Prover 加速 1.15×，Verify 延迟为 0.99×（-0.008 ms），证明减少 24,968 B（13.3%）。$2^{26}$ 的 Prover 加速 1.12×，Verify 延迟为 0.99×（-0.017 ms），证明减少 17,592 B（8.6%）。

稀疏膨胀的验证端要先把历史稀疏列展开，再对涉及的原生 RS 坐标求值。直接低码率变体每个查询只求一个 RS 坐标，因而减少验证工作，但 prover 要生成整个低码率码字。

## 测量口径

- 两个 SHIFT-RS 变体分别使用固定 1/2 原生码率加稀疏膨胀，以及直接低码率 RS。两组使用各自按距离配置的目标查询调度。WHIR 使用当前原生协议和自己的参数器。
- 三组使用同一台 AMD EPYC 9754、同一 Goldilocks 基域与三次扩域、同一输入和单点开放。每个规模的全部 prover 绑定同一 NUMA 节点的 32 个物理核，同一样本的运行顺序随机化。开放点取完整三次扩域，复用 WHIR 的配对输入入口，三份样本统一重测。汇总脚本核对两种 SHIFT-RS 与 WHIR 声称值的 24 字节表示。
- 两个实现的初始码率为 1/2，使用 BLAKE3 Merkle，目标安全参数为 100 位。SHIFT-RS 每批固定 PoW20，WHIR 采用原生自适应难度，实配最高约 19.66 位。两者按各自模型给出目标参数，PoW 工作量和后续码率调度各自独立。
- Prover 是每笔 Commit + Open，再取 3 份证明的中位数。Open 含求值和 PoW 搜索。序列化耗时单列在 CSV。每份证明在固定单核的独立进程中预热 5 次、验证 30 次，合并 90 次取中位数和 nearest-rank P95。Verify 包含证明解析、认证、代数检查和 EOF。磁盘读取与公开参数准备另计。
- 网络证明字节为承诺与 opening proof 之和。SHIFT 承诺 80 B，WHIR 承诺 56 B。本地容器和公开声明排除在通信口径之外。WHIR checkout 版本及工作区变更见 [环境记录](results-rs-whir/environment.txt)。

## 复现命令

从 `hypershift/` 执行。外部 WHIR checkout 的准备方法见 [WHIR 对照环境](compare-whir/README.md)。

```sh
cargo build --offline --locked --release
cargo build --offline --locked --release --manifest-path compare-whir/Cargo.toml
python3 scripts/compare_rs_whir.py run --bits 24 & k24_job=$!
python3 scripts/compare_rs_whir.py run --bits 26 & k26_job=$!
wait "$k24_job" && wait "$k26_job"
python3 scripts/compare_rs_whir.py summarize
```

[原始运行汇总](results-rs-whir/raw-runs.csv) · [中位数和 P95](results-rs-whir/summary.csv) · [逐份运行和回放数据](results-rs-whir/)
