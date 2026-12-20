# Final experiment security audit

The [comparison ledger](security_comparison.csv) uses a bound of `2^-100` for one multilinear evaluation opening in an interactive model with a binding oracle. The `equal_security_comparable` flag refers to this statistical endpoint. Code setup, challenge-field basis, list radius, extraction statement and compilation can differ. Every benchmark has zero grinding. Merkle binding, hash/XOF assumptions and Fiat–Shamir compilation have separate scope. The profile ledger lists the measured hashes and digest sizes. Gust Section 6 accounts for compilation using separate query-budget-dependent ROM terms. The performance experiments do not instantiate those budgets.

In the Gust classical ROM theorem, `q_pin`, `q_init`, and each `q_r` scale their corresponding interactive challenge errors, and setup is charged once. The separate Merkle term is `(3 q_M (q_M-1)/2 + q_M (ell q_C+1)) * 2^-kappa`, for `q_M` distinct Merkle queries, `ell` root slots, `q_C` challenge prefixes, and a `kappa`-bit Merkle digest. A concrete compilation claim requires budgets for these queries. The native baseline profiles retain their own compilation assumptions.

## Gust

The new M127 HFC profile is named HFCQA. Its bottom code is the systematic
256-symbol Walsh QA transform with an independent nonzero spectrum. The
finite-length distance report starts from the QA ensemble bound at the
512-symbol bottom and applies the HFC superregular mixing induction above it.
Its verifier evaluates the QA bottom once and reuses shared parent columns
through the grouped history path.

The [per-profile ledgers](final/) follow the supplied manuscript Sections 4–6. For each native chain, the ledger gives the finite-length distance bound, the setup failure contribution, the inflated distance, integral Johnson proximity radius and list cap. RS has a deterministic MDS bound. HFC and HFC-RS use the superregular local mixing bounds below. The HFC bottom over M127 is a random dense systematic generator. The BaseFold-style path has a length-128 Walsh-spectrum QA bottom conditioned on nonzero eigenvalues and binary superregular mixing above it. A union bound charges the distinct binary levels used by each Gust stage. Nonfoldable QA samples each layer independently. The code ensemble and challenge analysis use ideal draws and the runtime expands its setup from public seeds.

The final profile uses distinct sample positions per sparse column. With `z=n-d` native zeros, a fixed support is missed with probability `binom(z,w)/binom(n,w)`. The support union uses padded zero sets of size `z`. Cancellation is bounded by the shortened-code argument in Section 4 (bound III). If the certificate does not improve the guaranteed distance, the deterministic prefix bound is used. The retained legacy analysis below covers earlier samplers.

Each reported total is `epsilon_setup + epsilon_commit + epsilon_open`. The ledger charges both commitment-time OOD points, the initial claim batching, Shift consistency queries and their OOD and batching errors, four zero-evader OOD points per binary BEEP step with the folding and batching errors, and the terminal consistency check. The Shift list cap belongs to the newly committed column oracle. Its query error belongs to the old oracle. The terminal inner-product check itself is exact. Each adjusted profile assigns half of the remaining budget after nonquery terms to the query errors with equal stage allocations. The implementation computes integer query counts and sums all errors. It also records a separate two-opening bound. The audited QA replay retains its historical counts and recomputes the total with those counts.

The half-rate configurations use an uninflated root. Quarter-rate Gust benchmarks use the code `[G | GP]` from the root onward. Their opening accounting applies the commitment-pinning and batching proof to the top inflated generator with its own distance and Johnson cap, conditional on the same setup model. The comparison ledger identifies this extension. All fixed-rate configurations set every inflation factor to one.

## Native baseline scopes

| Scheme | Certificate and executable profile |
| --- | --- |
| WHIR | Johnson regime, one evaluation, one vector, folding factor four, no grinding. The audited native RBR minimum is above 110 bits at every measured shape. The ledger rounds its per-event exponent down to 109 and uses `4 log2(N) + 4 rounds + 16` events. This allows a separate contribution for the query, combination, proximity gaps and sumcheck terms even where the implementation reports the largest term. RS setup is deterministic. |
| HyperFold | Compiled native configuration with binary folding. The artifact certificate supplies exact rational QA setup, HFC setup, algebra and query contributions. The replay verifies their exact sum and checks the compiled query count and rate against the certificate. |
| BaseFold | Native conditional ordinary knowledge soundness, with gamma equal to `2^-24` and a `2^-102` query budget. Half-rate counts are from the native artifact. The quarter-rate RS driver supports a length-256 RS bottom and has its own binary mixing distance and native query ledger. The full recursive total is marked unmodeled, and its timings remain under their native scope. The native QA bottom requires length twice its dimension. |
| Brakedown | Calibrated native M127 oracle profile. The audited distance result, both sampled proximity/evaluation terms, field term and additive sampling term are separate in the ledger. The rate-half code and row shape are checked against the native driver. |
| Quasar | Native degree-one M127 strict-radius oracle profile. The ledger includes QA and RFC setup, per-stage algebraic events, QA samples without replacement and RFC paths. The ledger supplies the observed row geometry and both independent query counts. The available QA/RFC proofs and driver use half-rate components. |

Gust and matched WHIR use Goldilocks in the cubic basis `X^3-7`. HyperFold uses its native cubic `X^3-X-1`, and BaseFold uses `X^3+3`. The quadratic M127 implementations use `X^2+1`. Brakedown and Quasar use M127 itself, of order `2^127-1`. The ledger counts native query units, including RFC paths and Gust column openings.

## Earlier analysis and exact replay

The remaining sections describe the first experiment suites, which used a sampler with replacement and a different security budget. [Paper-era reports](paper/) describe the move to sampling distinct positions. The final figures draw exclusively on [the final ledgers](final/).

## Finite-length distance bounds

Write `n, k, d` for native length, dimension and minimum distance, `z=n-d`, `m=(sigma-1)n`, and `q` for the base field cardinality. Each added parity column makes `w` independent draws with replacement and has independent uniform weights. For a fixed nonzero codeword with at most `z` native zeros, a parity column is zero with probability at most `p0=(z/n)^w+(1-(z/n)^w)/q`. The code and its extension to the challenge field have the same minimum distance, since any extension-field word decomposes into base-field components and the support includes the support of any nonzero component.

1. **Direct.** Union bound over fewer than `q^k` nonzero words and over subsets of `j` parity columns gives `q^k * binom(m,j) * p0^j`. Excluding that event yields distance at least `d+m-j+1`.
2. **Support split.** The probability that any set of `z` native zeros contains all draws of `u` parity columns is at most `binom(n,z) * binom(m,u) * (z/n)^(w*u)`. Condition on a sampled graph satisfying this support bound. For a witness containing `a` native zero positions and `r` cancelling non-miss columns, fixing the native positions leaves at most `q^(z+1-a)` words because any `z+1` coordinates determine a native word. Each active parity equation holds with probability `1/q`. Union over choices of `a+r=z+1+v` positions gives `binom(n+m,z+1+v)/q^v`. Except for these two events the distance is at least `n+m-z-u-v+1`.
3. **Shortened MDS refinement.** For each bin of possible native zero counts `[a,b]`, analyze support misses at `b`. The exact MDS shortening dimension at any `a` fixed zero positions is `k-a`. Count projective words using `q^(k-a)/(q-1)`, and bound the number of native zero-set witnesses by the bin length times its largest binomial coefficient. Separately bound the maximum number of active cancellations in that bin. Take the worst total zero count across intervals. This implementation uses 16 bins for the requested lengths. The binning can make this bound looser than the support split in some regimes.

All three calculations use the same total `2^-112` setup budget. Each separately falls back to the certified native-prefix distance when the random bound gives no improvement. Query counts in the distance-only CSV target one miss event at `2^-106`. The minimum weight column reports the smallest tested integer weight in `1..=32` certifying relative distance at least one half. An empty cell means the target was unattained in that range. No sampled minimum weights are used as distance certificates. MDS Reed–Solomon with distinct evaluation points is used across all three cardinalities for the analytical comparison. This was an independent pre-manuscript derivation.

`raw/tiny-distance-enumeration.json` separately records exact enumeration of all projective messages for 32 sparse setups over GF(17). This small correctness check is outside the production-field sweep.

For `N=σn`, `r` is an integral radius at least `2^-14` below the Johnson bound. The list cap used is `ceil(N²/((N-r)²-(N-d)N))`. Log-domain combinations use the entropy upper bound and 45-digit decimal arithmetic. The threshold checks include a numerical slack. Setup probabilities are allocated before varying weights, schedules or runtime input seeds.

## HFC-RS distance induction

The systematic bottom RS code evaluates degree-255 polynomials at the 512 distinct points `0..511`. The code and its dual are MDS with distance 257. A high-arity level first scales each branch by an independent nonzero diagonal coefficient, fixes the leading coefficient to 1, and applies a Cauchy matrix. The inverse transpose is also totally nonsingular. The dual therefore has the same analysis, with inverse diagonals and the inverse transpose matrix.

For a native child code of length `n`, the `a` positions where all lanes vanish impose at least `min(a,d_dual-1)` independent constraints. Distance also gives shortened dimension at most `z+1-a`. On each active position, `r` zero outputs give `r` independent linear equations in the random diagonal entries when at least one nonzero output is possible. If the fixed diagonal entry is active, total nonsingularity forces `r` to be strictly smaller than the number of active inputs, so the remaining random entries still have rank `r`. The probability is at most `(q-1)^(-r)`. The calculator unions over all-zero positions, shortened messages, and output-zero witnesses. It bins possible all-zero counts using monotone upper bounds and spends at most `2^-113` for each of the code and its dual per level. Its report charges each distinct HFC setup level once.

## Goldilocks QA distance ensemble

The generic QA path chooses a new systematic Walsh-spectrum code `x ↦ (x,F^-1 diag(lambda) F x)` at each size. For a spectral support set `S` of size `s`, the corresponding ideal has dimension `s` and is invariant under all group translations. A nonzero word in this ideal with spectral support `S` has weight at least `k/s`. Its translates span the ideal, so there are `s` spanning translates whose supports cover every position. The same lower bound applies to any nonzero output supported inside `S`. A bad word of target distance `d` thus requires at least `ceil(k/(d-1))` zero eigenvalues if its parity is zero, or at least `ceil(2k/(d-1))` spectral positions when both halves are nonzero.

For a fixed exact nonempty input support of size `s`, its random parity is uniform over that ideal. The number of low-weight pairs in the product of the ideal with itself is at most `q^(2s H_q((d-1)/(2k)))`. To see this, average the entropy bound over all translations of an information set in each half and use concavity at the average relative Hamming weight. Projectivization divides the count by `q-1`. After a union bound over spectral supports, the geometric tail uses `a=k*q^(2H_q-1)`. The zero-parity case uses the probability that any support of the minimum required size consists of zero eigenvalues. The reports apply these bounds to the independently sampled code ensemble. As with the sparse matrices, the actual XOF seed is not a per-seed distance certificate.
