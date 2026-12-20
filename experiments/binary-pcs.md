# Binary-field PCS paper artifact

The requested F128 audit is collected in [processed/binary_pcs_report.md](processed/binary_pcs_report.md).

Generated tables and ledgers:

- [main results](processed/binary_main_results.csv)
- [rate shifting](processed/binary_rate_shifting.csv)
- [prover breakdown](processed/binary_prover_breakdown.csv)
- [verifier breakdown](processed/binary_verifier_breakdown.csv)
- [proof breakdown](processed/binary_proof_breakdown.csv)
- [security comparison](processed/binary_security_comparison.csv)
- [coverage](processed/binary_coverage.csv)
- [failure log](processed/binary_failure_log.csv)
- [raw sample hashes](processed/binary_raw_samples.csv)
- [LaTeX main table](tables/binary-main-results.tex)

Run `python3 experiments/scripts/build_binary_paper_artifact.py` to regenerate the derived files. The accepted data currently covers only native FRI-Binius and Flock Ligerito performance. Gust F128 AddRS, Gust rate shifting, native-baseline 1-core verification, and phase-level F128 profiling are explicitly unavailable and are never represented as zero or estimated values.
