# Gust F128 AddRS implementation audit

The audit was performed against the Gust checkout used by the binary artifact.

| requested item | finding | status |
|---|---|---|
| F128 field representation | `src/field.rs` selects the default Goldilocks implementation or the `m127` feature. There is no F128/tower/binary-extension type or serialization basis. | absent |
| AddRS base code | `BaseCode::Rs` and the direct RS path are restricted to `GOLD` in `src/params.rs`. | absent for F128 |
| additive evaluation domain and FFT | no F128 additive domain, basis, or additive FFT/NTT entry point is present. | absent |
| base/challenge field relation | only Goldilocks cubic and M127 quadratic challenge configurations are wired into the parameter selector. | absent for F128 |
| inflation factors and sparse columns | the Goldilocks parameter schedules have these values, but no F128 schedule or F128 distance ledger exists. | not applicable |
| local codeword decomposition | implemented for supported Gust paths, with tests in the existing Goldilocks/M127 cohorts. No F128 witness exists to compare with re-encoding. | untestable for F128 |
| rank-one claim tracking | implemented in supported HFC paths. No F128 AddRS invocation exists. | untestable for F128 |
| batched generator-column evaluation | no F128 AddRS driver exposes this path. | untestable for F128 |
| opening without full AddRS re-encoding | no F128 opening can be generated or verified. | untestable for F128 |
| wrong evaluation and tampered-proof checks | existing tests cover supported fields. No F128 proof exists for replay. | untestable for F128 |

The absence is also visible in the parameter guard. The supported default-field set is Goldilocks and P64, while the optional field is M127. Therefore a F128 AddRS performance or security claim cannot be made from this checkout. The binary main table records this as `unsupported` instead of extrapolating from another field.

The existing F128 baselines do not fill this gap. Their native drivers produce valid proofs and verifier receipts, but their security ledgers are protocol-native and are not a complete common single-opening PCS proof. The security comparison therefore sets `equal_security_comparable=false` for every row.
