# Gust with the BaseFold QA code over M127

This comparison uses starting rate $1/2$ at $N=2^{24}$ and $N=2^{28}$.
Both versions use $p=2^{127}-1$, quadratic extension challenges over
$X^2+1$, a
64-element systematic Walsh QA bottom code and the binary
evaluation-basis butterfly $(a,b)\mapsto(a+tb,a+2tb)$ with nonzero
twiddles over M127. [Results CSV](processed/gust_basefold_qa_m127.csv)

The first table records Gust with full re-encoding and dense query weights.

| log₂ N | PCS | Commit (s) | Open (s) | Prove (s) | Verify (ms) | Total (KiB) | Peak RSS (GiB) |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 24 | BaseFold[QA] | 0.79 | 0.61 | 1.40 | 41.65 | 2872.47 | 11.67 |
| 24 | Gust[BaseFold-QA] | 0.41 | 1.21 | 1.62 | 7.66 | 365.44 | 1.51 |
| 28 | BaseFold[QA] | 15.41 | 9.88 | 25.40 | 66.54 | 4841.41 | 180.44 |
| 28 | Gust[BaseFold-QA] | 7.98 | 18.76 | 26.74 | 13.68 | 486.95 | 24.48 |

Gust runs its own interleaved opening protocol with the S2 schedule and
distinct-column inflation. It stores coordinates in natural order and
re-encodes each new group of branches. Its verifier evaluates the queried
coordinates from the encoded terminal message by contracting one shared
child coordinate per binary level. The terminal Gust message has 256
elements and uses two additional binary levels above the 64-element QA
bottom.

Native BaseFold[QA] runs its original interleaving, folding, transcript,
query profile and terminal check. It uses the bit-reversed codeword layout.
Setup and benchmark inputs use each program's deterministic sampler. The
comparison matches the code ensemble, field, starting rate, machine and CPU
affinity. The programs sample separate public parameters and evaluation
instances. Gust uses conditional two-opening interactive accounting with
ideal setup draws. BaseFold uses the published conditional ordinary
knowledge-soundness profile with 683 and 760 queries. Each raw config
records the corresponding profile and binary fingerprint.

Both versions use physical cores 0–31 and three measured
openings after a warm-up. Prove is the per-sample sum of Commit and Open.
Public parameter setup and input generation are timed outside Prove. Gust
computes the claimed evaluation inside Open, while the native driver
evaluates its polynomial before starting the Open timer.
Each verifier reads the serialized opening with preloaded public
parameters through its native interface. Total bytes include the
commitment. RSS measures the entire process. Gust records one process per
proof, and the native driver records a process-wide peak across its warm-up
and samples. Sources and individual samples are available in the
[Gust receipts](raw/gust-basefold-qa) and
[native receipts](raw/gust-basefold-qa-native).

The Gust reports apply the superregular binary-level bound to the
evaluation-basis butterfly and the Walsh ensemble bound to the bottom
code. Each Gust stage budgets for its binary levels, including the bottom
code in the terminal stage. [24-bit size report](security/paper/basefold-qa-n24-r2-S2.json) ·
[28-bit size report](security/paper/basefold-qa-n28-r2-S2.json)

## Why Commit runs faster in Gust

At $2^{28}$ the native encoder runs 22 binary mixing levels above its
64-element QA bottom. Gust's root is formed from 16 independently encoded
lanes, each with 18 binary mixing levels above the same bottom. The four
outer layers are represented by interleaving in the committed root.

Both root oracles contain $2N$ field elements. The Gust tree places 16
elements in each leaf and the BaseFold tree places two. At $2^{28}$ this
gives $2^{25}$ and $2^{28}$ leaves, respectively. The number of internal
tree nodes shrinks with the number of leaves. Gust keeps the upper tree and
rebuilds queried subtrees during Open. BaseFold retains the full tree and
copies the input into the opening witness during Commit.

Gust's raw receipts time root encoding and tree construction individually.
The native driver supplies aggregate Commit time, so phase timings are
available for Gust only.

## Opening optimizations

Local refresh folds the existing oracle lanes and inverts the binary
butterflies for each shared child coordinate. Rank-one claim tracking uses
those child values and the generator-column factors to evaluate the
sumcheck contributions. It also contracts the three initial equality
claims over the low message bits and carries their compact tables through
the first four folds. The prover materializes those initial terms after
the first four folds, when the message is 16 times smaller.

The four-way pilot at $2^{28}$ separates the effects of local refresh and
factored claims. The main opening ablation compares the dense reference
with both optimizations enabled, using three samples and the same binary,
statement, seeds, query schedule and affinity. The report checks matching
serialized proof digests across the configurations.
[Opening ablation CSV](processed/gust_basefold_qa_open.csv)

| log₂ N | Dense Open (s) | Optimized Open (s) | Open time reduction | Optimized Commit + Open (s) | Native Commit + Open (s) |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 24 | 1.21 | 0.94 | 22.5% | 1.36 | 1.40 |
| 28 | 18.76 | 13.85 | 26.2% | 21.84 | 25.40 |

At $2^{28}$ the first refresh takes 0.39 s with local inversion and
0.73 s with re-encoding. Dense setup of the initial equality weights
takes 4.73 s, and the cached contractions take 0.34 s. The dense query
transpose takes 1.66 s, and the rank-one claim work takes 0.04 s.
The peak size of the dense weight buffer falls from 8 GiB to 4 GiB.
Whole-process peak RSS falls from 24.48 GiB to 20.48 GiB.

## Replay

Run from the Gust checkout root. The native command uses the same
`basefold_m1272_qa` executable and adjacent source shape documented in the
[paper artifact](paper.md).

```sh
python3 experiments/scripts/gust_basefold_qa.py parameters
cargo build --offline --locked --release --features m127 --bin gust \
  --target-dir experiments/.build/basefold-qa-m127
python3 experiments/scripts/paper_baselines.py --schemes basefold-qa --bits 24 28 \
  --cpus 0-31 --memory-gib 240 --run-dir experiments/raw/gust-basefold-qa-native
python3 experiments/scripts/run.py --configs experiments/configs/gust-basefold-qa.json \
  --ids basefold-qa-n24-r2-S2 basefold-qa-n28-r2-S2 \
  --binary experiments/.build/basefold-qa-m127/release/gust \
  --run-dir experiments/raw/gust-basefold-qa --cpus 0-31 --memory-gib 85 --timeout 720
python3 experiments/scripts/gust_basefold_qa.py report
```

Use the following invocations for the opening ablation. Under the same
pinned setup the root hash, statement and proof bytes match for all four
flag combinations. The original table used the pre-optimization binary
identified by the recorded digest. The `--reencode` reference below
replays its dense opening path on the current build.

```sh
cargo build --offline --locked --release --features m127 --bin gust \
  --target-dir experiments/.build/basefold-qa-open
BIN=experiments/.build/basefold-qa-open/release/gust
for MODE in reencode local factored both; do
  case "$MODE" in
    reencode) flags=(--reencode);;
    local) flags=();;
    factored) flags=(--reencode --rank-one);;
    both) flags=(--rank-one);;
  esac
  python3 experiments/scripts/run.py --configs experiments/configs/gust-basefold-qa.json \
    --ids basefold-qa-n28-r2-S2 --binary "$BIN" \
    --run-dir experiments/raw/gust-basefold-qa-open-pilot --cpus 0-31 \
    --memory-gib 85 --timeout 720 --samples 1 --no-warmup --verify-reps 3 "${flags[@]}"
done
python3 experiments/scripts/run.py --configs experiments/configs/gust-basefold-qa.json \
  --ids basefold-qa-n24-r2-S2 basefold-qa-n28-r2-S2 --binary "$BIN" \
  --run-dir experiments/raw/gust-basefold-qa-open --cpus 0-31 \
  --memory-gib 85 --timeout 720 --reencode
python3 experiments/scripts/run.py --configs experiments/configs/gust-basefold-qa.json \
  --ids basefold-qa-n24-r2-S2 basefold-qa-n28-r2-S2 --binary "$BIN" \
  --run-dir experiments/raw/gust-basefold-qa-open --cpus 0-31 \
  --memory-gib 85 --timeout 720 --rank-one
python3 experiments/scripts/basefold_qa_open.py
```
