# Paper tables

- **main-results.tex** gives the selected Release measurements at $2^{20}$, $2^{24}$, and $2^{28}$. The Verify column uses a 32-thread budget. Gust verifies serialized proof bytes after decoding public inputs. HyperFold uses decoded proof objects, Flock's column uses its decoded-object path, and the transcript parsers for WHIR, BaseFold and FRI-Binius retain their native timing boundaries. The security scopes are reported per configuration in `../security/baselines.json` and `../security/`.
- **distance-bounds.tex** gives the analytical `n=1024, sigma=16, w=16` slice. The list-decoding radius is the stated integer Johnson radius. The query counts target one miss event in the analytical model. The distance column uses an ensemble lower bound.

The main table groups same-field measurements for context. Each baseline retains its own native soundness definition and terminal geometry. Use `../processed/main_results.csv` for the full size grid, uncertainty summaries, field-element and Merkle accounting, and setup metadata.
