# Phase 0 audit and execution plan

The source checkout in this workspace is at `2512cf717adbaec0473a222735c36d8f66ce1e46`, plus local edits and the new Gust work. The available manuscript checkout at `a636913` is titled *HyperFold: Field-Agnostic Multilinear Polynomial Commitments from High-Arity Foldable Codes*. No Gust draft with Sections 4–6 was available in the workspace or the supplied attachment. The concordance below is against the available Rust sources and BEEP construction. Final section-by-section validation requires the Gust draft.

| Construction component | Status |
| --- | --- |
| Inflated codes and rate-shifting IOR | Implemented as systematic sparse parity over a native chain, with explicit per-stage factors, weights and query budgets. |
| BEEP batching and IP-to-IP reduction | Binary fold with four fingerprints per half, quadratic sumcheck and five batching coefficients. Code switch checks old-oracle generator values and batches them into the next inner-product claim. |
| Commit-time OOD | Two MLE fingerprints at each root. The scheduled container binds opening parameters after the initial fingerprint, so matched schedules reuse the same full commitment. |
| Local decomposition | HFC reuses a child codeword via inverse Cauchy mixing and inverse diagonal scales. A systematic RS bottom now distinguishes Gust[HFCRS] from legacy HFC. |
| Rank-one generator-column tracking | Optional HFC prover path using short lane weights paired with the committed native oracle. All four HFC optimization combinations produce identical proof bytes on paired tests and measured transcripts. |
| Batched verifier generator evaluation | HFC bottom-up batch, plus independent evaluation and dense traversal of the same columns. Merkle batch policy is held fixed for these three verifier paths. |
| Supported Gust field regimes | Goldilocks with cubic challenges for RS, HFCRS and generic QA. Legacy p64 is also present. Gust M127 and binary extension arithmetic are absent. |
| Folding widths | Native macro-oracle arity 16, with a final arity 4 when two bits remain above the terminal dimension. The runnable profile has no width sweep at fixed size. |
| Setup and memory | Seed-derived sparse columns and an optional in-memory materialization of their identical edges. The persisted public descriptor stays seed-based. |

Hardware is an AMD EPYC 9754, 128 physical cores, 256 logical CPUs, four NUMA nodes and about 503 GiB total RAM. Initial available memory was 487 GiB. Main runs use CPUs 64–95, 32 distinct physical cores in NUMA node 2 with default first-touch memory policy. The ablation and verifier runs use CPUs 96–127, NUMA node 3. Process isolation applies a 24 GiB virtual-address-space cap. The file system had about 39 GiB free at the start. Baseline revisions, dirty input state, toolchains and source fingerprints are in [environment.txt](logs/environment.txt) and [source.sha256](logs/source.sha256). Rust 1.95 Release uses thin LTO, one codegen unit and runtime IFMA52 selection. The optional profiler is a separate Release build.

The initial Release suite passed seven tests. The extended suite passed eight tests, including independent seed cases, rejection of changed claims, truncated or corrupted oracle openings, scheduled proof round-trip, native RS checks, all prover variants and both additional verifier paths. The golden initial commitment and serialized proof digests are also checked across paired measurements. [Correctness log](logs/correctness-final.log).

## Execution order

1. Establish the available domains, protocol paths, field cardinalities, distance inputs, timing boundaries and small-size proof correctness.
2. Calculate the full finite-length sweep and build the per-stage parameter matrix. Scan all distinct schedules at `2^20` and `2^24`. Use S0, S2 and S5 for large-scale timing and fixed/progressive comparisons. Keep S2 as the balanced main-experiment profile.
3. Compare the four HFC-RS openings. Use the same proof for dense, independent and batched verifier replays. Run available baseline wrappers in their native security scopes.
4. Capture supported native folding geometries. Measure seed-only and materialized setup in separate processes. Run moderate-size generic QA with its independently derived distance ensemble.

All formal Gust cases target at least 100 bits for the full two-opening interactive sum in their declared setup model, with PoW zero and initial rate one half. Actual baseline security remains native to each harness. No old performance values enter the runner, schedule choice, or result tables.

The 24 GiB cap is a run setting. The 48 GiB BaseFold retry and 72 GiB large baseline retries use the same physical-core mask, run sequentially and keep the original 24 GiB attempts alongside them. The final BaseFold retry at `2^28` budgets 112 GiB virtual address space based on its measured `2^26` peak and uses one trial per process.
