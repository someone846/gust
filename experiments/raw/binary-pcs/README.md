# Binary PCS raw-data manifest

The accepted baseline receipts live in the existing run directories listed below. Proof binaries are intentionally not copied into this manifest directory. Their SHA-256 values are in `../processed/binary_raw_samples.csv`.

- `../pcs-refresh-binius-r2/binius-n{22,24,26,28}/`
- `../pcs-refresh-flock-r2/flock-n{22,24,26,28}/`

Each sample retains `result.json`, `metrics.json`, `run.log`, `rss-kib.txt`, the verifier receipt, and the native driver metadata. Regenerate the compact ledger with `python3 experiments/scripts/build_binary_paper_artifact.py`.
