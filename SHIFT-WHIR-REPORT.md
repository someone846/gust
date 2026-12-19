# SHIFT-RS、SHIFT-HFC 与 WHIR 的同批配对结果

| log₂ K | 方案 | Commit (s) | Open (s) | Prover (s) | Verify 中位 / P95 (ms) | 总证明 (B) |
|---:|---|---:|---:|---:|---:|---:|
| 24 | SHIFT-RS 稀疏膨胀 | 0.275 | 1.260 | 1.539 | 3.483 / 3.559 | 170,592 |
| 24 | SHIFT-HFC local | 0.255 | 1.211 | 1.460 | 1.337 / 1.385 | 179,200 |
| 24 | WHIR | 0.638 | 2.382 | 3.020 | 1.454 / 1.474 | 187,144 |
| 24 | SHIFT-RS 直接低码率 | 0.276 | 2.373 | 2.644 | 1.449 / 1.463 | 162,176 |
| 26 | SHIFT-RS 稀疏膨胀 | 1.438 | 4.079 | 5.501 | 4.424 / 4.516 | 196,216 |
| 26 | SHIFT-HFC local | 1.067 | 3.946 | 5.005 | 1.774 / 1.876 | 211,320 |
| 26 | WHIR | 2.420 | 9.470 | 11.943 | 1.588 / 1.612 | 205,072 |
| 26 | SHIFT-RS 直接低码率 | 1.443 | 9.148 | 10.592 | 1.569 / 1.605 | 187,480 |

| log₂ K | 方案 | WHIR Prover / 本方案 | 本方案 Verify / WHIR | 证明相比 WHIR |
|---:|---|---:|---:|---:|
| 24 | SHIFT-RS 稀疏膨胀 | 1.96× | 2.39× | -8.8% |
| 24 | SHIFT-HFC local | 2.07× | 0.92× | -4.2% |
| 24 | SHIFT-RS 直接低码率 | 1.14× | 1.00× | -13.3% |
| 26 | SHIFT-RS 稀疏膨胀 | 2.17× | 2.79× | -4.3% |
| 26 | SHIFT-HFC local | 2.39× | 1.12× | +3.0% |
| 26 | SHIFT-RS 直接低码率 | 1.13× | 0.99× | -8.6% |

- $2^{24}$ 的稀疏膨胀 RS 相对 HFC 的 Prover 延迟为 1.05×，Verify 延迟为 2.60×，证明少 8,608 B。
- $2^{26}$ 的稀疏膨胀 RS 相对 HFC 的 Prover 延迟为 1.10×，Verify 延迟为 2.49×，证明少 15,104 B。

稀疏膨胀 RS 验证历史查询时会把稀疏列展开，再逐坐标求 RS 值。HFC 复用逐层权重收缩，直接低码率 RS 则每次查询只求一个 RS 坐标。后者的 prover 需要生成完整低码率码字。

## 口径与参数

本轮重新运行四个配置。SHIFT-HFC 使用 local unmixing。SHIFT-RS 的主配置使用固定码率 RS 加稀疏膨胀，直接低码率 RS 作为同批对照。所有方案按同一输入生成器、同一消息和同一个三次扩域开放点配对，逐字节核对声称值。测试采用 Goldilocks、初始码率 1/2、BLAKE3 Merkle 与 100 位目标安全参数。

三个 SHIFT 配置的目标查询调度如下。误差模型见 [基码报告](BASE-CODE-REPORT.md) 和 [距离与查询计算](results-base-codes/schedules.csv)。SHIFT 每批固定 PoW20，WHIR 使用原生自适应调度，实配最高难度约 19.66 位。两边各自的安全估算和 PoW 工作量有差异。

| log₂ K | SHIFT-HFC local | SHIFT-RS 稀疏膨胀 | SHIFT-RS 直接低码率 |
|---:|---|---|---|
| 24 | 185/40/25/19 | 169/39/25/19 | 169/34/21/17 |
| 26 | 191/41/26/19/18 | 169/39/25/19/17 | 169/34/22/17/16 |

同一规模下所有 Prover 绑定同一个 NUMA 节点的 32 个物理核，使用相同的 3 个样本，样本内随机排列方案。Prover 为 Commit + Open，含求值和 PoW 搜索，序列化单列。Verifier 绑定该节点一个物理核。每份实际落盘证明在独立进程预热 5 次，再计 30 次。完整 Verify 计入解析、认证、代数检查和 EOF，磁盘读取与公开参数准备另计。总证明字节包含承诺，排除公开点、声称值与本地文件包头。硬件和 WHIR 版本见 [环境记录](results-shift-whir/environment.txt)。

## 复现

从 `hypershift/` 执行。上游 checkout 的准备方法见 [WHIR 对照环境](compare-whir/README.md)。

```sh
cargo build --offline --locked --release
cargo build --offline --locked --release --manifest-path compare-whir/Cargo.toml
python3 scripts/compare_rs_whir.py run --with-hfc --bits 24 & k24_job=$!
python3 scripts/compare_rs_whir.py run --with-hfc --bits 26 & k26_job=$!
wait "$k24_job" && wait "$k26_job"
python3 scripts/compare_rs_whir.py summarize --with-hfc
```

[原始运行汇总](results-shift-whir/raw-runs.csv) · [中位数与 P95](results-shift-whir/summary.csv) · [逐份证明回放数据](results-shift-whir/)
