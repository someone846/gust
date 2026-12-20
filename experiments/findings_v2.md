# Gust four-size experiment results

The new paper sizes are 2^22, 2^24, 2^26 and 2^28. These measurements use the final-v2 configurations and independent security ledgers.

## HFCQA

BaseCode::HfcQa uses 256-point Walsh QA parity over M127. Commit and extension paths reuse the fast QA Walsh transform. The HFC Cauchy recursion, local refresh, grouped history and rank-one tracking remain unchanged. M127 end-to-end tests cover commit, open, verify, wrong evaluations and tampered proofs.

All four HFCQA sizes have three formal samples for fixed rate and rate shifting. The 2^28 reference re-encoding path failed the final sumcheck check, so it is retained as a failure rather than reported as an optimization result.

## Coverage

Four-size paired data exists for Goldilocks Gust[RS], Gust[HFCRS], M127 Gust[HFCQA] and Gust[BaseFold]. Generic Gust[QA] has complete 22, 24 and 26-bit configurations. Its 28-bit formal samples remain incomplete and are shown as missing in the coverage ledger.

The native baseline four-size replay is incomplete. The v2 CSV does not present old baseline measurements as fresh data under the new security calibration. BaseFold's conditional native security scope remains separate.

## Files

- processed/main_results_v2.csv
- processed/rate_shifting_v2.csv
- processed/non_foldable_v2.csv
- processed/hfcqa_ablation.csv
- processed/security_comparison_v2.csv
- processed/coverage_v2.csv
- processed/failure_log_v2.csv
- Gust_Section7_Final.tex
- Gust_Experimental_Appendix_Final.tex
