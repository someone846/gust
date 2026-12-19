# Gust verifier optimization

## Historical evaluations

Gust[HFCRS] uses the interleaved HFC generator above its RS bottom. For arity \(t\), a group of columns \(tk+b\) shares the parent value at \(k\). The verifier expands sparse queries, deduplicates the native columns, evaluates each needed parent once, and applies the Cauchy mixing and diagonal coefficients to obtain the children. Its bottom codeword has 512 entries.

Gust[RS] stores the coefficient blocks contiguously, with the branch index in the high bits. One lifted polynomial is \(\sum_a X^{a k_{i+1}}\beta_a P_{i+1}(X)\). Repeated lifting gives the terminal polynomial evaluated at \(x_j\), multiplied by factors that depend on \(x_j^{256}\). With \(x_j=\omega_n^j\), the indices \(j\bmod(n/256)\) identify the groups that share these factors. Replacing the terminal argument with \(x_j^t\) would require the low-bit-interleaved coefficient layout. The implemented grouping preserves the proof format and the meaning of every query.

Dense cosets evaluate the terminal polynomial with a twisted 256-point FFT. Sparse points across cosets use eight-point SIMD batches with block Horner evaluation on AVX-512 IFMA, with scalar Horner for the fallback. Periods of up to 512 get small FFT tables for the folding factors. Larger periods use a product of binary factors in transcript bit order. Root lookup uses small tables indexed by base-256 digits of the point index.

Both verifiers apply a round's common claim-batching multiplier after summing its weighted query evaluations. HFC contracts only the required diagonal prefix and lazily caches rows of the two deepest transitions on reused `Params`, starting after a successful verification. For the measured Goldilocks profiles the maximum allocation is 1,183,744 bytes per `Params`. The fixed HFC-RS bottom generator and its transpose are shared within the process. The generator uses one field inversion and factorial recurrences to construct its Lagrange coefficients. Legacy HFC's seed-derived bottom remains tied to its parameters. The RS verifier avoids materializing the full prover twiddle table during proof loading. The prover prepares that table during Setup.

## Measurement

The replay uses the same 48 Goldilocks proofs from `raw/clean` across S0 and S2 at \(2^{20},2^{24},2^{26},2^{28}\). Each setting uses three existing proofs and a single pinned AMD EPYC 9754 core, logical CPU 96. For each proof the driver takes the median of 25 verification calls after a first call. Each table cell aggregates the three per-proof medians. Container timings use five verification calls per proof and include in-memory envelope decoding and parameter reconstruction. The driver records initial envelope loading and first verification separately. Both timing boundaries exclude file I/O. GNU time records whole-process peak RSS.

The driver checks byte-for-byte equality of the audited historical query values and final claims across verifier backends. It also matches Merkle roots, queried indices and sibling digest streams. Per-stage audit files contain the expanded and deduplicated native column counts, terminal and shared-factor coset counts, and the sparse and FFT work split. Profile timings come from a separate Release build with `verify-profile`. The reference Horner profile uses per-point timers to split root lookup plus terminal evaluation from folding work.

## Results

For S2 at \(2^{28}\), elapsed times are in ms and container process peak RSS is in KiB.

| Code | Reused parameters before → after | Container before → after | First load + verify before → after | Container peak RSS before → after |
| --- | ---: | ---: | ---: | ---: |
| Gust[RS] | 8.949 → 3.014 | 139.722 → 3.089 | 133.024 → 3.561 | 267,984 → 2,048 |
| Gust[HFCRS] | 2.999 → 2.427 | 4.977 → 2.947 | 5.292 → 4.759 | 4,096 → 4,096 |

The first-load column sums initial envelope decoding and the first verification for each proof before taking the median. In container mode the old RS process retained the initial decoded instance and temporarily built a second full twiddle table on each repetition. The repeated HFC-RS container path reuses the process-wide fixed generator and constructs fresh per-instance parameters.

| RS backend, S2 at \(2^{28}\) | Reused parameters (ms) | Profile terminal (ms) | Profile fold factors (ms) |
| --- | ---: | ---: | ---: |
| `rs-horner`, per-point Horner | 8.773 | 6.397 | 1.232 |
| `rs-lookup`, terminal FFT and SIMD | 3.568 | 1.082 | 1.117 |
| `rs-coset`, also share folding factors | 3.392 | 1.075 | 0.935 |
| `ab`, also use small factor tables and binary factorization | 3.014 | 1.075 | 0.544 |

At \(2^{28}\) S2, `ab-uncached` took 2.807 ms for HFC-RS with reused parameters. Adding the seed-derived diagonal cache brought that to 2.427 ms. Profiled history evaluation took 1.613 ms without the cache and 1.272 ms with it. Across both schedules and all four sizes, speedup with reused parameters was 1.85–3.34× for RS and 1.17–1.24× for HFC-RS.

In the first RS S2 proof at \(2^{28}\), layer 1 expanded to 1,296 native requests and 1,295 unique points. Its folding factors were evaluated once for each of 1,215 cosets. Layer 3 had 511 unique points in 32 cosets and used one FFT and 486 sparse evaluations. The last layer's 296 unique points used two FFTs. [Per-layer counts and timing](verifier-optimization/raw/rs/28/S2/1/profile/after/audit.right-extension.csv). [All timing and memory samples](verifier-optimization/samples.csv).

## Reproduce

Run from the Rust checkout root. The driver defaults to the preserved pre-change binary at `experiments/.build/verifier-optimization-before/gust`. Use an unused `--out` directory for each replay. [Binary digests and affinity](verifier-optimization/environment.json).

```bash
cargo build --offline --locked --release --bin gust
cargo build --offline --locked --release --bin gust --features verify-profile \
  --target-dir experiments/.build/verifier-optimization-profile
python3 experiments/scripts/verify_optimization.py --out experiments/verifier-optimization-repro
```
