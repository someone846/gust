# Characteristic-two audit status

The F128 backend uses characteristic two, so integer embeddings and prime-field interpolation cannot be reused unchanged.

## Completed primitives

- `0 + 1 = 1`, while the bit pattern `F128::new(2, 0)` is the polynomial element `X`, not the integer embedding of 2.
- Transcript challenges are sampled as 128 raw bits because every bit string is a valid field element. The domain-separated implementation is `binary128::BinaryTranscript`.
- Quadratic sumcheck messages use coefficients and interpolation at three pairwise-distinct points. The test points `0`, `1`, and `X` avoid the invalid prime-field choice `0`, `1`, `2`.
- Additive RS transpose uses the characteristic-two butterfly formula
  `(u,v) -> (u+v, gamma*(u+v)+v)`.
- Serialization is canonical little-endian `(lo, hi)` and is tested independently of the prime-field wire format.

## Remaining protocol work

The legacy Gust transcript, wire format, scan logic, and PCS verifier still have `const C: u64` prime-field parameters and extension-field layouts. A complete F128 integration must parameterize these components over a field trait, replace all prime modulus checks, and route BEEP/sumcheck through the coefficient-based quadratic primitive. Until that refactor is complete, the F128 codeword commitment adapter is the only end-to-end F128 commitment path and the main PCS comparison remains unreported.

## Field abstraction milestone

`src/field_backend.rs` now provides a statically dispatched `FieldBackend` interface with implementations for F128 and the existing Goldilocks/M127 backends. It covers arithmetic, inversion, cardinality metadata and canonical 16-byte conversion. The legacy PCS has not been switched to this interface yet, so this is an adapter boundary rather than a completed protocol refactor.
