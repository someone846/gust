use hyperfold_pcs::{
    benchmark_trial::run_trial,
    field_m127::{M127Quad, Mersenne127},
    params::{BaseCodeKind, BaseFieldKind, CERTIFIED_CONFIGS},
};
use p3_field::extension::CubicTrinomialExtensionField;
use p3_goldilocks::Goldilocks;

fn main() -> Result<(), Box<dyn std::error::Error + Send + Sync>> {
    let arguments: Vec<_> = std::env::args().skip(1).collect();
    let [variant, bits, measured] = arguments.as_slice() else {
        return Err("expected rs-goldilocks|qa-m127 LOG_N SAMPLES".into());
    };
    let bits: usize = bits.parse()?;
    let measured: usize = measured.parse()?;
    let (field, backend) = match variant.as_str() {
        "rs-goldilocks" => (BaseFieldKind::Goldilocks, BaseCodeKind::Rs),
        "qa-m127" => (BaseFieldKind::M127, BaseCodeKind::Qa),
        _ => return Err("unknown variant".into()),
    };
    let config = CERTIFIED_CONFIGS
        .iter()
        .find(|c| c.mu == bits && c.base_field == field && c.backend == backend && c.r == 2 && c.c == 2)
        .copied()
        .ok_or("missing native configuration")?;
    let pool = rayon::ThreadPoolBuilder::new().num_threads(1).build()?;
    pool.install(|| {
        for sample in 0..=measured {
            let trial = match field {
                BaseFieldKind::Goldilocks => run_trial::<
                    Goldilocks,
                    CubicTrinomialExtensionField<Goldilocks>,
                >(config)?,
                BaseFieldKind::M127 => run_trial::<Mersenne127, M127Quad>(config)?,
            };
            println!(
                "RESULT {{\"sample\":{sample},\"threads\":1,\"queries\":{},\"setup_ms\":{:.6},\"commit_ms\":{:.6},\"open_ms\":{:.6},\"verify_ms\":{:.6},\"commitment_bytes\":{},\"proof_bytes\":{},\"verified\":true}}",
                config.num_queries,
                trial.setup,
                trial.commit,
                trial.open,
                trial.verify,
                trial.commitment_bytes,
                trial.eval_proof_bytes,
            );
        }
        Ok(())
    })
}
