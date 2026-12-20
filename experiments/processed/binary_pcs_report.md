# F128 binary-field PCS artifact

This directory is an audit of the accepted F128 runs already present in the checkout. It does not manufacture a Gust result. The Gust source now contains an isolated F128 arithmetic and Additive-RS backend, including a verified codeword commitment adapter. The recursive Gust PCS transcript is still not enabled over F_{2^{128}}, so all four Gust main rows and both rate-shifting rows remain `unsupported` in the performance table. The FRI-Binius and Flock rows are native-driver performance measurements and were verified by their own drivers.

## Scope

- Field `F2^128`, with the native binary representation used by each implementation.
- Message sizes `2^22`, `2^24`, `2^26`, and `2^28` extension-field elements.
- Initial rate `1/2`, zero grinding, 32 prover threads.
- The native baseline receipts use 32-core verification. Neither baseline driver emits a pinned 1-core verification measurement. Empty 1-core cells are deliberate.
- Three samples and a warm-up are retained for the baseline cohorts. Proof binaries are excluded from the committed artifact. `binary_raw_samples.csv` contains their SHA-256 digests and receipt paths.

## Main performance rows

The values below are directly derived from `processed/pcs_refresh_results.csv`. Times are seconds except verification, which is milliseconds. The baseline proof and RSS values are actual accepted samples.

| log2 N | scheme | Commit | Open | Prove | Verify 1-core | Verify 32-core | Proof KiB | RSS GiB | status |
|---:|---|---:|---:|---:|---:|---:|---:|---:|---|
| 22 | Gust[AddRS] | — | — | — | — | — | — | — | unsupported |
| 22 | FRI-Binius | 0.569 | 0.914 | 1.483 | — | 6.856 | 395.75 | 0.982 | verified performance |
| 22 | Flock Ligerito | 0.039 | 0.029 | 0.068 | — | 2.211 | 520.91 | 0.318 | verified performance |
| 24 | Gust[AddRS] | — | — | — | — | — | — | — | unsupported |
| 24 | FRI-Binius | 2.308 | 3.794 | 6.101 | — | 8.407 | 492.81 | 4.018 | verified performance |
| 24 | Flock Ligerito | 0.156 | 0.089 | 0.245 | — | 2.217 | 597.13 | 1.337 | verified performance |
| 26 | Gust[AddRS] | — | — | — | — | — | — | — | unsupported |
| 26 | FRI-Binius | 10.890 | 14.999 | 25.884 | — | 9.488 | 579.25 | 16.173 | verified performance |
| 26 | Flock Ligerito | 0.533 | 0.325 | 0.859 | — | 3.954 | 658.49 | 5.375 | verified performance |
| 28 | Gust[AddRS] | — | — | — | — | — | — | — | unsupported |
| 28 | FRI-Binius | 51.977 | 59.959 | 111.936 | — | 11.208 | 691.91 | 64.769 | verified performance |
| 28 | Flock Ligerito | 2.443 | 1.301 | 3.743 | — | 3.429 | 747.62 | 21.548 | verified performance |

`equal_security_comparable=false` for every row. FRI-Binius records its native FRI query-security target, without a complete PCS or Fiat–Shamir certificate in this artifact. Flock records its native F128 Ligerito level bounds with grinding disabled, without a full PCS union bound. The security scopes are not interchangeable.

## Rate shifting and attribution

`binary_rate_shifting.csv` contains the requested fixed-rate → progressive rate-shifting cells. They remain unavailable because the recursive Gust F128 transcript and its security ledger are not yet enabled. The new backend microbenchmark is in `processed/binary_arithmetic_benchmarks.csv`; it is a backend measurement and is not substituted for PCS timings. The four breakdown CSVs preserve the aggregate baseline Commit/Open/Verify and commitment/opening byte observations where the native drivers expose them.

## Historical FRI-Binius size discrepancy

The accepted half-rate F128 cohort in this checkout reports `691.90625 KiB` at \(2^{28}\), from a 708,480-byte serialized proof envelope. The requested `3265 KiB` value has no result receipt, source revision, parameter file, or serialization record in this workspace. It must not be copied into a new table. The discrepancy remains unresolved and is logged in `binary_failure_log.csv`. The paper should use the receipt-backed 691.90625 KiB value only when it also states the native security and verification-boundary limitations above.

## Additional baselines

Blaze (`plonkish_basefold`) and Binary BaseFold / Plonky3 are excluded from the formal table. No verified driver in this checkout demonstrates all of the required properties together: F128-valued multilinear input, arbitrary single-point opening, initial rate 1/2, a checkable 100-bit PCS error ledger, and actual proof verification. Their exclusion is recorded in `binary_coverage.csv` and `binary_failure_log.csv`.

## Reproduction

```bash
python3 experiments/scripts/build_binary_paper_artifact.py
```

The source cohort is under `experiments/raw/pcs-refresh-binius-r2/` and `experiments/raw/pcs-refresh-flock-r2/`. The script reads only accepted rows, emits explicit unavailable records, and records binary revisions and proof hashes in `binary_raw_samples.csv`. The FRI-Binius source revision is `47675e19c86c0fb676f75437073a77af8e337938`. The Flock source revision is `16a0e7a21db1d8d4f905cb9ecb2c593eb6cf7312`.

## F128 reference protocol

The source now includes `GustF128Commitment`, `GustF128Opening`, and `GustF128Prover` in `src/binary128/gust_pcs.rs`. This path performs an exact AddRS commitment, canonical serialization, multilinear fold-trace verification, and rejection of altered values, messages, fold states, and commitment roots. Its proof carries the recovered message and recomputes the AddRS codeword, so it is a correctness reference rather than a succinct rate-shifted PCS measurement. The recursive PCS rows above remain unavailable until the existing verifier is migrated to `FieldBackend`.

## Native F128 reference measurements

The exact reference path was run once per size with `RUSTFLAGS='-C target-cpu=native'` on the AMD EPYC host. All four rows verified successfully. These rows are deliberately separate from the succinct PCS comparison because the proof carries the full message and fold trace.

| log2 N | Commit (s) | Open (s) | Verify (s) | Proof KiB | RSS GiB |
|---:|---:|---:|---:|---:|---:|
| 22 | 0.957 | 0.130 | 1.048 | 131072.19 | 0.600 |
| 24 | 4.181 | 0.510 | 4.571 | 524288.21 | 2.397 |
| 26 | 18.689 | 2.079 | 20.294 | 2097152.22 | 9.522 |
| 28 | 82.954 | 8.373 | 89.157 | 8388608.24 | 38.021 |
