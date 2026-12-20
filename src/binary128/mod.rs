//! Binary-field backend for Gust's F_{2^128} experiments.
//!
//! The representation is the GHASH polynomial basis used by Flock and
//! Binius: `lo` stores x^0..x^63 and `hi` stores x^64..x^127, reduced by
//! x^128 + x^7 + x^2 + x + 1. This module is intentionally separate from the
//! prime-field protocol backend until the protocol field abstraction is fully
//! generalized.

pub mod gf2_128;
pub use gf2_128::{
    DeferredMulAccumulator, F128, F256Unreduced, dot_deferred, ghash_reduce, mul_by_x,
};

pub mod additive_ntt;
pub mod commitment;
pub mod gust_pcs;
pub mod protocol;
pub mod rate_shift;
pub mod recursive_pcs;
pub mod linear_sumcheck;
pub use recursive_pcs::{Commitment as RecursiveCommitment, Opening as RecursiveOpening,
    Witness as RecursiveWitness, commit as recursive_commit, open as recursive_open,
    verify as recursive_verify};
pub use additive_ntt::{AdditiveNttF128, AdditiveRsCode};
pub use commitment::{BinaryAddRsCommitment, BinaryCommitment, BinaryOpening};
pub use gust_pcs::{
    GustF128Commitment, GustF128Opening, GustF128Prover, commit as gust_commit,
    verify as gust_verify,
};
pub use protocol::{BinaryTranscript, Quadratic};
pub use rate_shift::{
    RateShiftCommitment, RateShiftOpening, RateShiftSchedule, commit_rate_shifted,
    open_rate_shifted, verify_rate_shifted,
};
