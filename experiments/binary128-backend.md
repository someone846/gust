# Gust F128 backend progress

This checkout now contains an isolated F128 arithmetic and Additive Reed--Solomon backend under `src/binary128/`. It is the first integration stage for Gust's characteristic-two implementation. The existing Goldilocks and M127 protocol paths are unchanged.

## Representation and provenance

- Field: `F_2[X]/(X^128 + X^7 + X^2 + X + 1)` in the GHASH polynomial basis.
- Layout: `lo` contains coefficients `X^0..X^63`, `hi` contains `X^64..X^127`, matching Flock and Binius.
- Reference revision: Flock `16a0e7a21db1d8d4f905cb9ecb2c593eb6cf7312`.
- Imported source: `crates/flock-core/src/field/gf2_128.rs` and its portable implementation. Copyright and SPDX notices remain in the copied source.
- The Additive NTT follows Flock's LCH neighbors-last convention. The Gust copy is a self-contained scalar reference so it does not depend on Flock runtime hooks. It exposes forward, inverse, interleaved, transpose, and an exact direct parent decomposition.

## Implemented and tested

- GHASH multiplication, inversion, squaring, high-bit reduction, canonical serialization.
- `mul_unreduced`, `F256Unreduced`, a deferred-reduction accumulator, and deferred dot products.
- Additive NTT round trips and interleaved encoding.
- Additive RS encoder and exact transpose identity.
- Direct parent-to-child decomposition differential test.
- F128 codeword Merkle commitment adapter with honest opening and value/path tampering rejection.
- Microbenchmark driver `f128_microbench` and raw output in `raw/f128-backend/microbench.csv`.

The current measured scalar backend on the experiment host showed deferred dot products slightly faster than reducing every product for the tested lengths. These numbers are backend microbenchmarks, not PCS timings.

## Boundary that remains

The F128 module now includes an exact end-to-end `GustF128Commitment` / `GustF128Opening` reference path with serialization and tampering rejection. Its proof carries the recovered message and the verifier recomputes the AddRS codeword, so it is functionally complete but not yet the succinct recursive rate-shifted PCS. The optimized recursive Gust transcript still uses the existing prime-field `const C` arithmetic in `src/pcs.rs`, `src/history.rs`, `src/transcript.rs`, and `src/wire.rs`. In particular, a full integration still requires a field-typed protocol refactor, characteristic-two sumcheck and transcript audit, F128 rate-shifting security ledger, and end-to-end recursive Commit/Open/Verify measurements. No F128 main PCS result is synthesized from the backend tests.

## Reproduction

```bash
cargo test --offline --locked --lib binary128 --target-dir experiments/.build/test-f128
cargo run --offline --locked --release --bin f128_microbench \
  --target-dir experiments/.build/f128-bench -- 12 14 16
```

The F128 reference path also exposes `RateShiftSchedule`, `commit_rate_shifted`, `open_rate_shifted`, and `verify_rate_shifted`. Each stage derives a characteristic-two challenge from the prior AddRS root, folds the message, re-encodes at the next public domain, and binds all stage roots through a chain hash. The verifier recomputes every stage and rejects altered stage roots or folds. This is the differential reference for the future succinct rate-shifting verifier.

With `RUSTFLAGS='-C target-cpu=native'`, the AMD EPYC host activates the copied PCLMULQDQ Karatsuba/Barrett backend. The native differential suite exercises all x86 variants and the deferred wide-product kernels. Native measurements are recorded separately in `raw/f128-backend/microbench-native.csv` and `processed/binary_arithmetic_benchmarks.csv`.
