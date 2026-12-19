# Gust PCS comparison refresh

The [paper experiment artifact](paper.md) contains the later measurements with distinct-column inflation and the paper's final comparison cohort.

The matrix covers \(N=2^{20},2^{22},2^{24},2^{26},2^{28},2^{30}\) at starting rates \(1/2\) and \(1/4\). [Readable results](processed/pcs_refresh_tables.md) · [Numeric results](processed/pcs_refresh_results.csv) · [Coverage and provenance](processed/pcs_refresh_coverage.csv) · [LaTeX](tables/main-results.tex).

At \(2^{30}\), Goldilocks Gust[HFCRS] took 62.15 s to prove at half rate and 70.23 s at quarter rate. The corresponding verification latencies were 3.27 and 4.68 ms. Gust[RS] took 79.25 and 86.51 s to prove with 3.61 and 4.99 ms verification. WHIR took 211.38 and 451.77 s, and sent 302.2 and 208.7 KiB. At \(2^{28}\) and half rate the refreshed Goldilocks RS verification median is 3.02 ms at the 32-thread boundary, versus 8.82 ms in the prior main table. [Prior observations](processed/main_results_prior.csv).

M127 Gust[HFC] at \(2^{30}\) took 196.67 and 221.31 s to prove, with 5.74 and 8.08 ms verification and total proofs of 413.95 and 422.98 KiB at the two rates. Relative to the published HyperFold[QA] arity-2 data at that size, Gust transmitted about 9.9× fewer bytes at half rate and 5.4× fewer bytes at quarter rate. Half-rate QAPCS proved in 25.75 s and quarter-rate QAPCS in 53.87 s, with 471.61 and 623.42 ms verification. These are tradeoffs under the listed profiles and timing boundaries. [Full comparison](processed/pcs_refresh_tables.md).

## Protocols and timing

- Goldilocks uses cubic transcript challenges. Gust[RS] and Gust[HFCRS] use the optimized verifier. Gust[HFCRS] uses local refresh and rank-one claims. WHIR uses the matching message sampler, Goldilocks cubic basis, and zero PoW. HyperFold[RS] uses the published arity-2 data at each requested rate.
- M127 Gust[HFC] uses \(p=2^{127}-1\), a quadratic transcript over \(X^2+1\), the seed-derived HFC bottom matrix, and local refresh with rank-one claims. Field arithmetic uses the scalar kernel. HyperFold[QA] uses the published arity-2 data. BaseFold[QA] uses the published QA-bottom measurements where available. The new BaseFold[random] measurements use explicit random twiddles and a zero-log terminal. The matrix includes archived QAPCS and QAFold rate-half observations and a new QAPCS rate-quarter run. [HyperFold archives](../../hyperfold-latest/results) · [QAPCS and QAFold archive](../../quasar-usenix-artifact/data/raw/pcs_m127_raw.csv).
- The archive labels for Brakedown and ERA needed code checks. The M127 Brakedown archive uses a Reed–Solomon bottom case. The matched ERA driver also selects an RS bottom and restricts its calibrated run to \(2^{26}\). The alternative ERA driver path with a zero-padded bottom has a different starting-rate profile. QAFold checks that the inverse rate is 2 during setup and in its fold and generator routines. The coverage ledger lists the missing combinations for these implementations. [Brakedown encoder](../../results/shepherding/revision/plonkish/plonkish_backend/src/util/code/brakedown.rs) · [ERA driver](../../era/src/bin/pcs_compare.rs) · [QAFold](../../results/shepherding/revision/plonkish/plonkish_backend/src/pcs/multilinear/qafold.rs).
- The two binary-extension baselines use their native implementations. FRI-Binius uses its rate parameter and native FRI query profile. Flock uses Secure at half rate and Slim at quarter rate with both kinds of grinding set to zero. The unground budgets and verification parsing modes are recorded per process. Native field and profile differences affect direct comparisons.
- Prove is Commit plus Open, excluding external setup and input generation. Verify is the native 32-thread benchmark boundary used by the corresponding driver. The CSV records Gust's pinned single-thread proof verification and in-memory container verification separately, along with parsed Flock timings. Proof size includes the commitment. RSS is whole-process peak resident memory.
- Fresh Gust, WHIR, Flock, and FRI-Binius use 32 physical cores on an AMD EPYC 9754. Affinity is recorded per row and run. Fresh configurations use per-proof statistics with warm-ups omitted. The largest Gust, WHIR, and Flock cases use one measured proof per cell. Archive data preserves each source's statistic. HyperFold timings are published means. Raw observations and percentiles remain available for fresh measurements.
- The new Gust profiles with root inflation or a sixth stage, and the new M127 field build, are verified performance runs with fixed query templates. The lookup table marks only the original Goldilocks half-rate \(2^{20}\) through \(2^{28}\) profiles as covered by the previous S2 interactive model. The BaseFold[random] query count is sourced from the archived size template and recorded in each command. These choices support performance comparisons by geometry and verification boundary. An equal-security comparison would require full per-profile accounting.

For WHIR at \(2^{30}\) and rate 1/4, the 150 GiB address-space trial failed in Open. The 225 GiB retry verified. The standalone random BaseFold trials at the same size also hit their initial 190 GiB budgets. The half-rate retry used a 380 GiB budget and verified after 308.05 s of prover work with about 200 GiB peak RSS. The quarter-rate retry used a 445 GiB budget and verified after 535.98 s with 352.58 GiB peak RSS and 205.33 ms verification. This BaseFold implementation switches to compact Merkle trees at \(2^{30}\), so the \(2^{28}\) RSS is an unsuitable basis for projecting its \(2^{30}\) peak. [WHIR retry](raw/pcs-refresh-whir-r4-retry/whir-n30/sample-1/result.json) · [BaseFold half-rate retry](raw/pcs-refresh-m127-baselines-retry/basefold-n30-r2/result.json) · [BaseFold quarter-rate retry](raw/pcs-refresh-m127-baselines-retry/basefold-n30-r4/result.json).

At \(2^{30}\), FRI-Binius hit the initial 220 GiB budget at half rate. The retry used a device arena of \(6N\) field words, a 380 GiB address-space budget, and the default fold arity 4. It verified in 12.54 ms after 482.10 s of prover work. At quarter rate the default parameter selector returned `FRI(ParameterError)`. The successful retry used the library's explicit constant fold arity 5, the same 100-bit native target, and a \(7N\)-word device arena. It verified in 11.00 ms after 705.76 s of prover work. [Half-rate retry](raw/pcs-refresh-binius-r2-retry/binius-n30/sample-1/result.json) · [Quarter-rate retry](raw/pcs-refresh-binius-r4-retry/binius-n30/sample-1/result.json).

## Reproduce

Run from the Gust checkout root. The five smaller sizes use a separate process warm-up and three measured samples for Gust. The \(2^{30}\) cells use one measured sample, with the CLI's built-in small warm-up. For new output directories use different names with the same binary and parameters.

```bash
cargo build --offline --locked --release --bin gust
cargo build --offline --locked --release --bin gust --features m127 \
  --target-dir experiments/.build/pcs-refresh-m127
cargo build --offline --locked --release --manifest-path compare-whir/Cargo.toml

python3 experiments/scripts/run.py --configs experiments/configs/pcs-refresh.json \
  --ids hfc-n20-r2 hfc-n22-r2 hfc-n24-r2 hfc-n26-r2 hfc-n28-r2 \
        hfc-n20-r4 hfc-n22-r4 hfc-n24-r4 hfc-n26-r4 hfc-n28-r4 \
  --binary experiments/.build/pcs-refresh-m127/release/gust --rank-one \
  --allow-unmodeled --cpus 96-127 --memory-gib 64 --timeout 720 \
  --run-dir experiments/raw/pcs-refresh-m127-repro
python3 experiments/scripts/run.py --configs experiments/configs/pcs-refresh.json \
  --ids hfc-n30-r2 hfc-n30-r4 --binary experiments/.build/pcs-refresh-m127/release/gust \
  --rank-one --allow-unmodeled --samples 1 --no-warmup --cpus 96-127 \
  --memory-gib 160 --timeout 1800 --run-dir experiments/raw/pcs-refresh-m127-repro

RUSTC_BOOTSTRAP=plonkish_backend cargo build --offline --locked --release \
  --manifest-path compare-m127/Cargo.toml \
  --target-dir experiments/.build/pcs-refresh-m127-baselines/target
python3 experiments/scripts/pcs_refresh_m127.py --run-dir experiments/raw/pcs-refresh-m127-baselines-repro
python3 experiments/scripts/pcs_refresh.py
```

The standalone baseline build uses the adjacent `results/shepherding/revision` source and the cached Cargo dependencies. See each `config.json` and `result.json` for exact replay arguments, binary fingerprints, affinity, failures, and memory limits. The prior comparison remains in [its original numeric table](processed/main_results_prior.csv).
