mod base_kernel;
mod basefold_qa;
pub mod binary128;
mod code;
pub mod field;
pub mod field_backend;
mod history;
mod merkle;
mod merkle_batch;
pub mod params;
mod pcs;
mod rank_one;
mod rs_verify;
mod scan;
mod simd;
mod transcript;
mod wire;
pub use field::{E, GOLD, P64};
pub use history::BottomTable;
pub use params::{BaseCode, CodeConfig, Expansion, InflationSchedule, Params, Profile};
pub use pcs::{
    Commitment, Metrics, Opening, Options, Prover, Verification, VerificationAudit, VerifyBackend,
    commit, open, open_rank_one, peak_rss_kib, verify, verify_audited, verify_with_backend,
};
pub use wire::{read_instance, write_instance};
pub type Result<T> = std::result::Result<T, &'static str>;

#[cfg(all(test, not(feature = "m127")))]
mod tests;
