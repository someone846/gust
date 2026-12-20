# Gust experimental evaluation

The final evaluation consists of the [main paper section](Gust_Section7_Final.tex), [appendix](Gust_Experimental_Appendix_Final.tex), [security audit](security/README.md), [findings](findings.md), and [coverage ledger](processed/coverage.csv).

| Dataset | Scope |
| --- | --- |
| [Performance](processed/main_results_v2.csv) | Half rate at log sizes 20, 24, 26 and 28, plus quarter rate at 28 |
| [Rate shifting](processed/rate_shifting_v2.csv) | Matched fixed-rate and progressively inflated folds for four Gust codes |
| [Nonfoldable QA](processed/non_foldable_v2.csv) | Six audited prior runs using independent QA encoders on Goldilocks |
| [Opening optimization](processed/hfcqa_ablation.csv) | Dense versus factored, with equality of paired proof bytes checked |
| [Security](processed/security_comparison_v2.csv) | Per-profile statistical errors and native model differences |
| [Failure log](processed/failure_log_v2.csv) | Final attempts and archived failures |

## Reproduce the final results

Use the neighboring native checkouts listed in [the environment manifest](configs/final-environment.json). The manifest gives repository base revisions and adapter source fingerprints. Some of the supplied native artifacts use benchmark overlays. Replaying their timings requires the supplied versions of those overlays and the recorded compiler settings. The per-run logs specify the actual executable, arguments, resource limit, seed information and binary SHA256.

```bash
cargo build --offline --locked --release --bin gust --target-dir experiments/.build/final-gold
cargo build --offline --locked --release --features m127 --bin gust --target-dir experiments/.build/final-m127
cargo build --offline --locked --release --manifest-path compare-whir/Cargo.toml
cargo build --offline --locked --release --manifest-path compare-hyperfold/Cargo.toml \
  --bin final --target-dir experiments/.build/paper-hyperfold
RUSTC_BOOTSTRAP=1 cargo build --offline --locked --release \
  --manifest-path compare-basefold/Cargo.toml --target-dir experiments/.build/basefold
python3 experiments/scripts/final_parameters.py
python3 experiments/scripts/final_baseline_parameters.py

bash experiments/scripts/final_gust.sh main
flock /tmp/gust-cpus-64-95.lock python3 experiments/scripts/paper_baselines.py \
  --schemes quasar-d3 brakedown basefold-rs basefold-qa --bits 20 24 28 26 \
  --cpus 64-95 --run-dir experiments/raw/final-native --memory-gib 360 --timeout 1800 \
  --retry-failed --quasar-parameters experiments/security/final/quasar_parameters.json
python3 experiments/scripts/final_native_wire.py --schemes whir hyperfold-rs hyperfold-qa basefold-rs
bash experiments/scripts/final_gust.sh fixed
bash experiments/scripts/final_gust.sh optimization
bash experiments/scripts/final_gust.sh appendix

python3 experiments/scripts/final_results.py --strict
python3 experiments/scripts/final_tables.py
```

The four native executables launched from neighboring worktrees are located by `paper_baselines.py`. Build the supplied snapshots with these commands before running the native benchmarks. The Quasar helper accepts a replacement executable through `--quasar-bin`.

```bash
RUSTC_BOOTSTRAP=plonkish_backend RUSTFLAGS='-C target-cpu=native' \
  cargo build --release --locked --manifest-path ../plonkish_basefold/plonkish/Cargo.toml \
  -p plonkish_backend --example basefold_gold3_mixed --example basefold_m1272_qa
RUSTC_BOOTSTRAP=plonkish_backend RUSTFLAGS='-C target-cpu=native' \
  cargo build --release --locked --manifest-path ../results/shepherding/revision/plonkish/Cargo.toml \
  -p benchmark --example pcs_compare
cargo build --release --locked --manifest-path \
  ../results/shepherding/revision/d3/source/plonkish/Cargo.toml -p qa-gpu-overlay --bin quasar_d3
```

The last two Python commands rebuild the shipped tables from the committed ledgers and execution logs. This replay runs without the neighboring worktrees.

In published execution receipts, `$WORKSPACE` is the parent directory of the Gust checkout. The LaTeX sections use `booktabs` and `graphicx`.

Gust and WHIR share sample seeds and the Goldilocks point when the base field matches. Native HyperFold uses fixed seeds `[27;32]`, `[28;32]`, and `[42;32]` for the input, point and setup. The native half-rate BaseFold examples use ChaCha8 seed 2025 for the setup and measurement sequence. Quasar uses its native input seed `0x515541534152` and a recorded setup seed. Brakedown uses input seed `[113;32]` and native OS entropy for random setup. The coverage ledger lists missing executions and their status.

Gust Open adds measured serialization to the protocol time for each proof. HyperFold also charges its opening-only state transition. The WHIR framing length is included in its measured wire byte count. Verify excludes disk I/O and setup. WHIR and BaseFold parse the commitment as part of their native transcript. Gust, HyperFold, Brakedown and Quasar receive a fixed commitment. Native half-rate BaseFold and Quasar share setup within their cohort. Their setup time and process RSS are cohort observations. Allocations use Linux first touch under the same CPU pinning. A peak exceeding one node's capacity uses memory beyond that node. Empty metric fields identify measurements unavailable at the corresponding native boundary, including single-thread verification and wire component accounting for some drivers. The raw directory preserves configuration, command, proof-verification receipt and binary hash. Gust instance paths and SHA256 hashes are in their result JSON, and the files can be regenerated with the stored command. The receipt similarly records the omitted WHIR proof hash.

The [prior comparison](pcs-refresh.md), [earlier paper artifact](paper.md), and [BaseFold opening pilot](gust-basefold-qa-m127.md) remain separate. Their CSVs are kept for provenance. Goldilocks QA at 22 and 26 bits has verified legacy pairs. Its 30-bit history contains one accepted inflated run and an incomplete fixed-rate configuration.

## Earlier experiments

This directory contains new runs of the Gust prototype. See the [Phase 0 implementation and machine audit](phase0.md), [findings](findings.md), [security derivations](security/README.md), and [suggested paper structure](evaluation-outline.md).

The [verifier optimization replay](verifier-optimization.md) measures the updated RS and HFC-RS paths on the original proofs.

The [paper experiment artifact](paper.md) contains the final Goldilocks and M127 figures, manuscript sections, paired rate-shifting measurements, and per-stage security reports.

The [PCS comparison refresh](pcs-refresh.md) covers starting rates 1/2 and 1/4 and sizes from \(2^{20}\) to \(2^{30}\). Its [main CSV](processed/pcs_refresh_results.csv), [readable tables](processed/pcs_refresh_tables.md), and [coverage ledger](processed/pcs_refresh_coverage.csv) include the non-RS M127 comparison. The [prior comparison](processed/main_results_prior.csv) remains available with the original ablations.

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
