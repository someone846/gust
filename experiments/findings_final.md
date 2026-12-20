# Gust PCS final artifact report

This report is generated from accepted local data on the `experiments/pcs-paper` branch. Historical files are preserved. Rows marked unavailable, partial, failed, or non-comparable are not used as performance measurements.

## Implementation status

Goldilocks and M127 Gust implementations retain their existing optimized protocol paths. The F128 backend includes GHASH arithmetic, PCLMULQDQ kernels, deferred reduction, Additive RS encoding and transpose, characteristic-two transcript primitives, exact Commit/Open/Verify reference code, and a rate-shifting trace. The F128 reference proof carries the message and fold trace. It is verified and tamper-evident, but it is not the succinct recursive Gust PCS required for the formal cross-scheme table. The legacy recursive PCS modules still use the prime-field `const C` interface.

The Additive RS parent decomposition remains a correctness reference using inverse NTT plus child encoding. A constant-size local decomposition for the exact Additive RS basis has not been proven. The report therefore makes no linear-time local-refresh claim for F128.

## Native F128 reference measurements

The reference path was run with `RUSTFLAGS='-C target-cpu=native'` and one accepted sample per size. All proofs verified.

| log2 N | Commit (s) | Open (s) | Verify (s) | Proof KiB | RSS GiB |
|---:|---:|---:|---:|---:|---:|
| 22 | 0.957 | 0.130 | 1.048 | 131072.19 | 0.600 |
| 24 | 4.181 | 0.510 | 4.571 | 524288.21 | 2.397 |
| 26 | 18.689 | 2.079 | 20.294 | 2097152.22 | 9.522 |
| 28 | 82.954 | 8.373 | 89.157 | 8388608.24 | 38.021 |

These rows are in `processed/binary_reference_results.csv` and are excluded from the succinct PCS comparison because the proof is linear in the message size.

## Goldilocks verifier regression

The controlled replay in `verifier-optimization/samples.csv` uses the same serialized proof and compares the old verifier, the current verifier, and RS evaluation backends. At log2 N = 28, the current grouped path is about 3.0 ms for RS and 2.4 ms for HFCRS in the replay cohort, while the old path is about 8.9 ms and 3.0 ms respectively. The replay shows that the current implementation is not intrinsically slower on the same proof. The 4.11 ms value in the v2 main table is from a different final-v2 measurement cohort and boundary, so it cannot be attributed to a single code change without the unavailable old-parameter proof pair. RS lookup/coset paths are also retained in the ablation file.

## Accepted final artifacts

- `processed/main_results_final.csv`
- `processed/rate_shifting_final.csv`
- `processed/verifier_ablation_final.csv`
- `processed/prover_ablation_final.csv`
- `processed/verifier_regression.csv`
- `processed/binary_main_results_final.csv`
- `processed/security_comparison_final.csv`
- `processed/coverage_final.csv`
- `processed/failure_log_final.csv`

## Security scope

The Gust security ledgers target 100-bit interactive soundness in the stated finite-length model. They separately record setup, OOD, query, batching, and terminal contributions. Fiat–Shamir ROM security is not inferred from that target. Native FRI-Binius and Flock rows retain their native security scopes and are marked non-comparable where a complete PCS union bound is absent.

## Reproducibility

```bash
python3 experiments/scripts/final_v2_results.py
python3 experiments/scripts/final_v2_tables.py
python3 experiments/scripts/build_final_artifacts.py
RUSTFLAGS='-C target-cpu=native' cargo test --offline --locked --lib
RUSTFLAGS='-C target-cpu=native' cargo test --offline --locked --features m127 --lib
```
