# Gust experimental evaluation

This directory contains new runs of the Gust prototype. See the [Phase 0 implementation and machine audit](phase0.md), [findings](findings.md), [security derivations](security/README.md), and [suggested paper structure](evaluation-outline.md).

The [verifier optimization replay](verifier-optimization.md) measures the updated RS and HFC-RS paths on the original proofs.

The [paper experiment artifact](paper.md) contains the final Goldilocks and M127 figures, manuscript sections, paired rate-shifting measurements, and per-stage security reports.

The [PCS comparison refresh](pcs-refresh.md) covers starting rates 1/2 and 1/4 and sizes from \(2^{20}\) to \(2^{30}\). Its [main CSV](processed/main_results.csv), [readable tables](processed/pcs_refresh_tables.md), and [coverage ledger](processed/pcs_refresh_coverage.csv) include the non-RS M127 comparison. The [prior comparison](processed/main_results_prior.csv) remains available with the original ablations.

## Reproduce

Run these from the Rust repository root. Use an unused `--run-dir` when changing a build or affinity. Without a changed configuration the runner skips accepted samples. `--retry-failed` records a new attempt while preserving older logs and partial outputs. The numbered source profiles and their binary hashes are recorded in each raw directory.

```bash
cargo test --offline --locked --release -- --test-threads=4
cargo build --offline --locked --release --bin gust
python3 experiments/scripts/environment.py
python3 experiments/scripts/distance.py
python3 experiments/scripts/parameters.py
python3 experiments/scripts/run.py --bits 14 --schedules S0 S2 --cpus 96-99 \
  --verifier-threads 1 4 --verify-reps 3 --run-dir experiments/raw/smoke-repro
python3 experiments/scripts/run.py --bits 20 24 --run-dir experiments/raw/clean-repro
python3 experiments/scripts/run.py --bits 26 28 --schedules S0 S2 S5 \
  --run-dir experiments/raw/clean-repro
python3 experiments/scripts/run.py --bits 22 --schedules S2 --run-dir experiments/raw/clean-repro
```

The schedule search in `raw/clean` uses the first scheduled Release build. Its preserved local binary is `experiments/.build/main/gust`. The clean ablation, optimized main opening and verifier use the later `experiments/.build/verifier/release/gust`, the profile run uses `experiments/.build/profile/release/gust`, and the setup comparison uses `experiments/.build/setup/release/gust`. The builds share the scheduled wire format. The tables and SVGs can be rebuilt from accepted samples without building Rust again.

```bash
cargo build --offline --locked --release --bin gust --target-dir experiments/.build/verifier
cargo build --offline --locked --release --bin gust --features verify-profile \
  --target-dir experiments/.build/profile
cargo build --offline --locked --release --bin gust --target-dir experiments/.build/setup
cargo build --offline --locked --release --manifest-path compare-whir/Cargo.toml
python3 experiments/scripts/verifier.py --cpus 96-127
python3 experiments/scripts/parameters.py --base qa --bits 14 20 24 \
  --out experiments/configs/qa.json
python3 experiments/scripts/run.py --configs experiments/configs/qa.json --bits 20 24 \
  --schedules S0 S2 --run-dir experiments/raw/non-foldable-repro
python3 experiments/scripts/summarize.py
python3 experiments/scripts/figures.py
```

For Gust[HFCRS] use `--reencode` for V0, neither flag for V1, `--reencode --rank-one` for V2, and `--rank-one` for V3. The S2 configurations for all requested sizes are in `configs/gust.json`. Run all variants at the same affinity and select the same input and setup seeds. The runner derives these from sample indices. Use `--binary experiments/.build/profile/release/gust` with an independent run directory for sparse-generation and hashing instrumentation. Worker times in a profiler run sum over workers and can exceed wall time. The clean metrics for `refresh`, transpose, rank-one, fused BEEP scan and tree build use wall time. The fused BEEP scan includes fingerprints and quadratic calculation.

For setup, use the same command twice with `--binary experiments/.build/setup/release/gust` and add `--precompute-sparse` for the second run. The precomputed representation stores pairs of native indices and base-field coefficients in memory. Both workloads retain the same serialized seed descriptor. The parity table is generated as part of Setup, and `setup_phase_hwm_kib` is process peak RSS sampled immediately when Setup completes.

For baseline commands, see `scripts/baselines.py` and the saved build logs. WHIR is built from the compared checkout with the `matched-pow0` command. HyperFold uses its certified grid at `r=2, c=2`. BaseFold uses the local `basefold_m127_khatam` example. FRI-Binius uses `cargo +nightly-2025-05-20 build --offline --locked --release -p binius_core --features rayon --example pcs_compare`. The BaseFold rebuild used an isolated Cargo directory seeded from the existing registry archives and Git cache. The native runner uses separate processes, records their peak RSS with GNU time and preserves their output. WHIR shares the Gust message sampler, evaluation point, affinity, initial rate, and PoW flag. HyperFold, BaseFold and FRI-Binius retain their native seeds, statement format and verification boundaries.

The Flock Ligerito driver is `scripts/flock_pcs.rs`. Copy it to `crates/flock-core/examples/gust_pcs_compare.rs` in [the pinned Flock revision](https://github.com/Layr-Labs/flock-challenge/tree/16a0e7a21db1d8d4f905cb9ecb2c593eb6cf7312) and apply `scripts/flock-x86-build.patch`. The patch restores the fallback binding needed for x86 compilation in Flock's unrelated zerocheck code. Build with `cargo build --locked --profile challenge -p flock-core --example gust_pcs_compare`. The baseline uses F128 and the Secure UDR ladder with both query grinding and fold grinding set to zero. The driver emits its unground level bounds and separately serializes the commitment and opening with bincode. It measures both decoded-object and parsing verification.

## Reading the data

- `configs/` and `security/` hold all calculated profiles and their challenge-level accounting.
- `raw/` holds original successful and failed processes. Warm-ups are kept and excluded from summary statistics. Each Gust proof is verified in the generating run and in separate pinned verifier runs. The ignored binary proof files remain in the workspace.
- `processed/` contains grouped CSVs with median, minimum, maximum and inclusive IQR. Proof bytes are those of the actual serialized commitment and opening. Gust reports base- and extension-field elements separately. Merkle hashes count transmitted authentication digests. The file envelope and optional statement are excluded from these PCS sizes.
- Gust wire verification uses decoded public inputs and parameters, and parses the opening byte stream inside verification. Container verification also decodes the in-memory envelope and regenerates setup. File I/O is excluded. Fully decoded opening objects are unavailable in the Gust API. HyperFold times verification of its decoded object, while WHIR, FRI-Binius and BaseFold have their own transcript-parsing boundaries. The native HyperFold, FRI-Binius and BaseFold wrappers used here time the verifier under the 32-thread workload and do not expose a separately pinned verifier run.
- `tables/` and `figures/` contain LaTeX and SVG artifacts. Proof sizes use KiB, memory uses GiB unless a setup or verifier table explicitly uses MiB, and timings use ms.
- The first small-size baseline cohort overlapped another process on the same physical cores. Those runs are preserved under `raw/baselines-affinity-pilot`. The main tables use the replayed cohort. The coverage table lists Gust field support, folding limits and missing experiments. [Coverage table](processed/coverage.csv).
- The first 72 GiB FRI-Binius process at `2^28` produced a verified native proof during warm-up and timed out during its second trial. The final cohort reuses that warm-up and runs one measured proof per process with a 240-second limit. Its preserved command is in each result JSON.
