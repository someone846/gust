# Gust paper experiments

[Readable results](processed/paper_results.md) · [Scaling CSV](processed/paper_results.csv) · [Coverage](processed/paper_coverage.csv) · [Failed attempts](processed/paper_failed_attempts.csv) · [Rate shifting](processed/paper_rate_shifting.csv) · [Generic QA](processed/paper_generic_qa.csv)

[Main manuscript section](paper/Gust_Experimental_Evaluation.tex) · [Additional results](paper/Gust_Additional_Results.tex) · [Tables](tables) · [PDF and SVG figures](figures) · [Profile configuration](configs/paper.json) · [Stage-by-stage security reports](security/paper)

## Protocol and code reconciliation

| Manuscript | Implementation and accounting |
| --- | --- |
| Section 4, inflated code | `DistinctSparse` samples a uniformly ordered set of distinct native positions per appended column under the ideal XOF sampling model. Each coefficient is sampled over the whole base field. The configuration byte identifies the opening mode. When the root is inflated, the commit transcript also binds the sampler. The previous with-replacement expansion remains decodable through its original configuration. |
| Section 4, finite-length distance | `paper_parameters.py` uses bound III with the hypergeometric miss probability. Padding native zero sets to size \(n-D\) allows the miss union to use \(\binom{n}{n-D}\) sets. The shortened-code cancellation count uses the support count and the weight-dependent threshold in the manuscript. The native prefix supplies a lower bound when the amplification estimate gives a smaller value. |
| Section 5, Shift and BEEP | The measured transcript fixes the new interleaved oracle and answers its two OOD points before sampling the previous oracle's consistency positions. The carried IP claim, OOD claims and coordinate claims are batched with independent coefficients in the interactive model. Each binary BEEP step has four points with an evaluation on each half. Its quadratic is serialized as the constant and quadratic coefficients. The linear coefficient is determined by the claimed sum. Position sampling is with replacement, and opening deduplication preserves coefficient multiplicity. |
| Sections 5 and 6, IP recursion | The verifier records the same IP claim using equality terms and sparse generator contributions. It absorbs the 256-element terminal message before the final queries, checks the terminal IP and compares authenticated folded coordinates with its encoding. High-bit message folding gives the implemented coordinate ordering. |
| Section 6, OOD binding | Two commitment OOD answers are fixed after the root and before the open transcript. The root code configuration is bound before commitment OOD sampling. The later-stage schedule is bound when opening starts, so a fixed root can be reused across the paired schedules. The initial combination uses three fresh coefficients for the requested evaluation and the two commitment evaluations. A fixed nonzero discrepancy has probability at most \(1/|\mathbb E|\) of satisfying the combined equation in the interactive model, including when the opening claim is the only discrepancy. |
| Section 6, foldable code operations | HFC and HFCRS use width-16 and width-4 Cauchy mixing with seed-derived diagonal scalings. HFCRS uses a systematic RS bottom and HFC uses a seed-derived systematic dense bottom. Local refresh and rank-one tracking use the exact child generator decomposition. The manuscript's Pascal-QA family is a separate example. The measured RS prover uses the generic re-encoding and transpose paths, with an FFT-based base code. |
| Section 6, batched generator evaluation | The optimized HFC verifier groups expanded native columns by parent and contracts shared child-column values before mixing. RS uses its high-bit coefficient layout, shares folding factors within subgroup cosets, and evaluates the terminal polynomial with twisted FFTs for dense cosets or SIMD batches for sparse cosets. See the verifier audit for the historical dense, independent and batched comparisons. |
| Section 6, root rate | All primary half-rate instances commit directly to a base code of native rate \(1/2\). The quarter-rate Gust instances retain that base code and use root factor 2. They are an extension of the manuscript construction, whose root factor is 1. The quarter-rate reports use the inflated top distance and column list cap and show the resulting bound conditional on the analogous inflated-root binding model. The appendix presents their measured performance with an explicit scope label. |

[Verifier audit](verifier-optimization.md) · [Earlier refresh](pcs-refresh.md) · [Earlier distance models](security/README.md)

## Parameter accounting

The integer Johnson radius is computed as \(T=M-\lceil\sqrt{M(M-D+1)}\rceil\) for certified distance lower bound \(D\). List caps use \(\lfloor M(a-z)/(a^2-Mz)\rfloor\) with \(a=M-T\) and \(z=M-D\). The manuscript's extension and interleaving argument preserves the distance bound for every BEEP lane count. The model sums the two-point pinning error, initial batch, Shift OOD, query and batch errors, the BEEP three-error vectors, and the terminal query error. A per-stage setup failure budget of \(2^{-112}\) applies to each random base-code level and each inflated layer with a nontrivial distance certificate. The total query budget across the stages of one opening is \(2^{-106}\).

The M127 HFC bottom uses the random systematic ensemble. For a fixed set of \(s\) zero positions with \(a\) systematic positions, at most \((q^{k-a}-1)/(q-1)\) projective messages survive the systematic constraints. Each then meets the \(s-a\) specified parity constraints with probability \(q^{-(s-a)}\). Thus a bound on the probability of a codeword with at least \(s\) zeros is \(\binom{2k}{s}q^{k-s}/(q-1)\). The dual has the same distribution after coordinate permutation and sign and transpose operations. The calculator applies half of the bottom setup budget to each code. Higher levels use the HFC distance induction for the code and the dual. The Goldilocks HFCRS bottom has exact distance 257 and the Goldilocks RS distances use the MDS formula. The generic Goldilocks QA experiment uses the previously documented independent Walsh-spectrum ensemble bound.

The reports record the maximum individual challenge error, single-opening error, and \(\epsilon_{\mathrm{setup}}+\epsilon_{\mathrm{commit}}+2\epsilon_{\mathrm{open}}\). Combinatorial bounds use entropy upper bounds with 45-digit decimal evaluation and numerical slack. The certified distances bound ideal setup failure probabilities. The benchmark derives the code parameters from a public BLAKE3 seed, so the reports are conditional on the ideal independent-draw model. They provide no direct minimum-distance calculation for a concrete seed. The manuscript's ROM ledger also requires the distinct Merkle and challenge-prefix budgets, including the contribution from the shared query log. This artifact sets no ROM bit level. The three errors and the native baseline models are recorded separately.

## Measurements and provenance

- The machine is an AMD EPYC 9754 with 503 GiB of RAM and four NUMA nodes. Each fresh process uses one node's 32 physical cores, default first-touch policy and separate affinity recorded in its config. Separate lanes can overlap in wall time. Compilation uses Rust 1.95.0 with Release thin LTO for Gust. Goldilocks uses cubic transcript challenges and the native runtime SIMD path. M127 uses quadratic challenges and scalar field arithmetic.
- The core Gust cases use three individual proof samples after a process warm-up. Goldilocks and M127 use the same deterministic sample and setup seeds within each S0/S2 pair. Generation and both verification timing boundaries must succeed. The aggregation checks equality of the commitment digest, setup seed, input seed and evaluated statement across paired samples. Quarter-rate and largest-case repetitions are listed in the numeric CSV.
- Commit and Open exclude public setup and input generation. Gust includes the requested evaluation in Open. Native drivers differ in whether they evaluate the statement outside Open or include proof writing. Proof bytes are the actual serialized commitment plus proof. Peak RSS is a whole-process measurement. BaseFold and D3 report the process peak across the warm-up and measured proofs, while Gust and the independent Brakedown processes provide per-process samples.
- Gust's primary Verify times proof parsing and verification with preloaded public parameters, after one verification warms the parameter object. The CSV also retains pinned single-core and in-memory container decode timings. WHIR, BaseFold, Brakedown and Quasar D3 use their proof transcript boundaries. HyperFold reports verification on a decoded proof, as published. The supplemental native one-core runs at (2^{24}) are linked separately from the 32-core comparison.
- Goldilocks WHIR reuses verified same-sampler Goldilocks-cubic PoW-zero runs. It uses native single-opening Johnson RBR parameters. HyperFold reuses the published arity-two means and interactive IOP and commitment-binding parameters. The archives record its native proof lengths. The published HyperFold table supplies no peak RSS.
- BaseFold uses the actual Goldilocks RS bottom with explicit upper folds and the M127 systematic QA bottom, both with terminal dimension 64. It uses its published conditional ordinary knowledge-soundness profile, with \(\gamma=2^{-24}\) and a query budget of \(2^{-102}\). The legacy random-terminal BaseFold runs remain in the earlier refresh. The native driver does not expose a comparable PoW parameter.
- Brakedown uses an audited native starting rate \(1/2\), the RS bottom of its recursive linear code and native M127 challenges. Its archive and local driver agree on the row length, rate, columns and one proximity projection. The driver uses seed \([113;32]\) for the polynomial and evaluation points and OS-random setup. It provides the native interactive PCS oracle/RBR profile. The retained driver is identified by its digest and by the archive's source reference.
- Quasar D3 is the native CPU protocol with a QA stage and random-foldable tail at rate \(1/2\). We use the supplied strict-radius parameter ledger and retain both query counts. No matching D3 ledger is present at \(2^{20}\) or \(2^{30}\). QAPCS and QAFold remain separate in the earlier refresh. ERA remains an archived supplementary comparison with its own supported rate and bottom-code profile.
- Source references, byte-level binary fingerprints, exact argument lists and memory limits are in the recorded fresh and archived run metadata. Some baseline source snapshots contain local changes relative to their source references. This repository carries numeric extracts, provenance and replay commands. Exact recompilation of those baselines requires the corresponding source snapshots.
- The D3 upstream artifact reports Rust nightly 2026-08-10 with target-CPU optimization. Toolchain versions are unavailable for some precompiled baseline binaries.
- Published logs use `$WORKSPACE` for the parent directory of the Gust checkout and the adjacent baseline folders, and `$BENCHMARK_HOME` for other host-specific home-directory paths.

[Archive provenance](raw/paper-archives/provenance.json) · [Native raw runs](raw/paper-native) · [Gust raw runs](raw/paper-gust) · [CPU and compiler record](configs/paper-environment.json)

The generic Goldilocks Gust[QA] matrix is configured to pair S0 and S2 at each
even \(\log_2 N\) from 20 through 30, at starting rate \(1/2\). S2 uses distinct-column
inflation with weight 32 at each inflated layer. The supplemental runs use
three timed verification calls per proof at each recorded timing boundary.
The \(2^{30}\) plan uses two measured proofs and the CLI's small warm-up.
It uses separate 32-core NUMA nodes, with S0 pinned to CPUs 32–63 and S2
pinned to CPUs 96–127.
The paper table shows \(2^{20}\) and \(2^{24}\).
[Full QA CSV](processed/paper_generic_qa.csv) · [QA results](processed/paper_results.md#generic-non-foldable-qa)

At \(2^{30}\), the BaseFold[RS] and BaseFold[QA] processes failed allocations
under both the 300 GiB and isolated 430 GiB address-space limits. Both
isolated attempts reached approximately 416 GiB peak RSS before the failed
allocation. The scaling figures end at their last accepted measurements.
[RS retry](raw/paper-native/basefold-rs-n30/attempt-002/result.json) · [QA retry](raw/paper-native/basefold-qa-n30/attempt-002/result.json)

## Reproduce

From the repository root, generate the parameters and build the two Gust binaries.

```bash
python3 experiments/scripts/paper_parameters.py
cargo build --offline --locked --release --bin gust --target-dir experiments/.build/paper-gold
cargo build --offline --locked --release --features m127 --bin gust --target-dir experiments/.build/paper-m127

python3 experiments/scripts/run_paper_gust.py --base rs hfc-rs --cpus 64-95
python3 experiments/scripts/run_paper_gust.py --base qa --bits 20 24 --cpus 64-95
python3 experiments/scripts/run_paper_gust.py --base qa --bits 22 26 28 --cpus 64-95 --verify-reps 3
python3 experiments/scripts/run_paper_gust.py --base qa --bits 30 --schedules S0 --cpus 32-63 --verify-reps 3
python3 experiments/scripts/run_paper_gust.py --base qa --bits 30 --schedules S2 --cpus 96-127 --verify-reps 3
python3 experiments/scripts/run_paper_gust.py --base hfc --cpus 96-127
python3 experiments/scripts/run_paper_gust.py --base hfc rs hfc-rs --rate 1/4 \
  --bits 20 22 24 26 28 --cpus 32-63
python3 experiments/scripts/run_paper_gust.py --base rs hfc-rs --rate 1/4 \
  --bits 30 --cpus 64-95 --large-samples 1
python3 experiments/scripts/run_paper_gust.py --base hfc --rate 1/4 \
  --bits 30 --cpus 0-31 --large-samples 1
```

For the native baselines, `--sources` points to the directory containing the adjacent checkout and artifact folders. The BaseFold examples and Brakedown driver are compiled in their respective `plonkish` workspaces. Use the dependency and toolchain versions of the upstream snapshots.

```bash
RUSTC_BOOTSTRAP=plonkish_backend RUSTFLAGS='-C target-cpu=native' \
  cargo build --release --locked --manifest-path ../plonkish_basefold/plonkish/Cargo.toml \
  -p plonkish_backend --example basefold_gold3_mixed --example basefold_m1272_qa
RUSTC_BOOTSTRAP=plonkish_backend RUSTFLAGS='-C target-cpu=native' \
  cargo build --release --locked --manifest-path ../results/shepherding/revision/plonkish/Cargo.toml \
  -p benchmark --example pcs_compare
cargo build --release --locked --manifest-path compare-whir/Cargo.toml
RUSTFLAGS='-C target-cpu=native' \
  cargo build --release --locked --manifest-path ../hyperfold-latest/Cargo.toml --bin bench
RUSTFLAGS='-C target-cpu=native' \
  cargo build --release --locked --manifest-path \
  ../results/shepherding/revision/d3/source/plonkish/Cargo.toml -p qa-gpu-overlay --bin quasar_d3
RUSTFLAGS='-C target-cpu=native' \
  cargo build --release --locked --manifest-path compare-hyperfold/Cargo.toml \
  --target-dir experiments/.build/paper-hyperfold
```

Quasar D3 uses the native `bin/quasar_d3` from the D3 revision snapshot. Pass `--quasar-bin` to select a rebuilt executable. The run record identifies its source commit and binary digest. The prior WHIR arguments and other baseline builds are recorded in the comparison refresh. The scripts resume the recorded cases. To change settings, use a separate run directory or the lower-level Gust runner.

```bash
python3 experiments/scripts/paper_baselines.py --schemes basefold-rs basefold-qa \
  --bits 24 26 28 --cpus 0-31
python3 experiments/scripts/paper_baselines.py --schemes quasar-d3 --bits 24 26 28 \
  --cpus 32-63 --memory-gib 65
python3 experiments/scripts/paper_baselines.py --schemes brakedown --bits 24 26 28 \
  --cpus 32-63 --memory-gib 85
python3 experiments/scripts/paper_baselines.py --schemes basefold-qa basefold-rs --bits 30 \
  --cpus 0-31 --memory-gib 300 --samples 1 --timeout 900
python3 experiments/scripts/paper_baselines.py --schemes basefold-rs basefold-qa --bits 30 \
  --cpus 0-31 --memory-gib 430 --samples 1 --timeout 900 --retry-failed
```

The one-core supplement uses the same native profiles at (2^{24}) under
`--bits 24 --run-dir experiments/raw/paper-single`. The recorded configs
give the single CPU and memory limit for each scheme, including the two
HyperFold API replays.

The shipped raw data and archive snapshots suffice for regeneration. `pdftocairo` converts the generated vector PDFs to SVG. Use `graphicx` and `hyperref` in the enclosing manuscript and compile from the checkout root.

```bash
python3 experiments/scripts/paper_results.py
python3 experiments/scripts/generate_paper.py
python3 experiments/scripts/validate_paper.py
```

To validate the QA results through \(2^{28}\), pass
`--qa-bits 20 22 24 26 28` to the validation script.
