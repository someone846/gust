use hyperfold_pcs::{
    benchmark_trial::benchmark_input,
    codec,
    field_m127::{M127Quad, Mersenne127},
    matrix_h::MatrixKind,
    params::{BaseCodeKind, BaseFieldKind, CERTIFIED_CONFIGS, HyperFoldConfig},
    pcs::{HyperFoldPcs, Proof},
    sampling::SampleBase,
};
use p3_field::extension::CubicTrinomialExtensionField;
use p3_field::ExtensionField;
use p3_goldilocks::Goldilocks;
use rayon::ThreadPoolBuilder;
use std::time::Instant;

type Result<T> = std::result::Result<T, Box<dyn std::error::Error + Send + Sync>>;

fn ms(start: Instant) -> f64 {
    start.elapsed().as_secs_f64() * 1e3
}

fn run<F: SampleBase, E: ExtensionField<F>>(config: HyperFoldConfig, threads: usize) -> Result<()> {
    let pool = ThreadPoolBuilder::new().num_threads(threads).build()?;
    let single = ThreadPoolBuilder::new().num_threads(1).build()?;
    let (setup, commit, open, release, serialize, cm, point, value, proof, wire, cm_bytes, oracle, pcs) =
        pool.install(|| -> Result<_> {
            let timer = Instant::now();
            let pcs = HyperFoldPcs::<F, E>::setup_with_matrix(config, [42; 32], MatrixKind::Specialized)?;
            let setup = ms(timer);
            let (message, point, value) = benchmark_input::<F, E>(config);
            let timer = Instant::now();
            let (cm, data) = pcs.commit(message)?;
            let cm_bytes = codec::encode(&cm)?.len();
            let commit = ms(timer);
            let timer = Instant::now();
            let (oracle, witness) = data.into_parts();
            let pcs = pcs.into_opening_only()?;
            let release = ms(timer);
            let timer = Instant::now();
            let (proof, _, _) = pcs.open_once_profiled(&cm, &oracle, witness, &point, value)?;
            let open = ms(timer);
            let timer = Instant::now();
            let wire = codec::encode(&proof)?;
            Ok((setup, commit, open, release, ms(timer), cm, point, value, proof, wire, cm_bytes, oracle, pcs))
        })?;
    let verify = || -> Result<()> {
        // The caller has already received a proof of this wire length.
        let decoded: Proof<F, E> = codec::decode(&wire, wire.len())?;
        pcs.verify(&cm, &point, value, &decoded)?;
        Ok(())
    };
    let median = |pool: &rayon::ThreadPool| -> Result<f64> {
        pool.install(verify)?;
        let mut measurements = Vec::new();
        for _ in 0..3 {
            let timer = Instant::now();
            pool.install(verify)?;
            measurements.push(ms(timer));
        }
        measurements.sort_by(f64::total_cmp);
        Ok(measurements[1])
    };
    let parse32 = median(&pool)?;
    let parse1 = median(&single)?;
    let timer = Instant::now();
    pool.install(|| pcs.verify(&cm, &point, value, &proof))?;
    let decoded32 = ms(timer);
    let unique = proof.top.rows.len() + proof.inner.iter().map(|row| row.rows.len()).sum::<usize>();
    let base = proof.top.rows.iter().map(Vec::len).sum::<usize>();
    let ext = proof.inner.iter().flat_map(|row| &row.rows).map(Vec::len).sum::<usize>() +
        proof.final_table.len() + 3 * proof.rounds.iter().map(Vec::len).sum::<usize>() + 1;
    let auth = proof.top.paths.sibling_hashes.len() + proof.inner.iter().map(|row| row.paths.sibling_hashes.len()).sum::<usize>();
    std::hint::black_box(&oracle);
    println!(
        "RESULT {{\"threads\":{threads},\"queries\":{},\"setup_ms\":{setup},\"commit_ms\":{commit},\"open_ms\":{},\"open_protocol_ms\":{open},\"forward_release_ms\":{release},\"serialize_ms\":{serialize},\"verify_ms\":{parse32},\"verify_1_ms\":{parse1},\"verify_decoded_ms\":{decoded32},\"commitment_bytes\":{cm_bytes},\"proof_bytes\":{},\"unique_columns\":{unique},\"auth_hashes\":{auth},\"base_elements\":{base},\"extension_elements\":{ext},\"verified\":true}}",
        config.num_queries, open + release + serialize, wire.len()
    );
    Ok(())
}

fn main() -> Result<()> {
    let arguments: Vec<_> = std::env::args().skip(1).collect();
    let [variant, bits, rate, threads, queries] = arguments.as_slice() else {
        return Err("expected rs-goldilocks|qa-m127 LOG_N RATE_DEN THREADS QUERIES".into());
    };
    let (bits, rate, threads, queries) = (bits.parse()?, rate.parse()?, threads.parse()?, queries.parse()?);
    let (field, backend) = match variant.as_str() {
        "rs-goldilocks" => (BaseFieldKind::Goldilocks, BaseCodeKind::Rs),
        "qa-m127" => (BaseFieldKind::M127, BaseCodeKind::Qa),
        _ => return Err("unknown variant".into()),
    };
    let config = CERTIFIED_CONFIGS.iter().copied()
        .find(|c| (c.mu, c.base_field, c.backend, c.r, c.c, c.num_queries) ==
                  (bits, field, backend, 2, rate, queries))
        .ok_or("compiled parameters differ from the audit")?;
    match field {
        BaseFieldKind::Goldilocks => run::<Goldilocks, CubicTrinomialExtensionField<Goldilocks>>(config, threads),
        BaseFieldKind::M127 => run::<Mersenne127, M127Quad>(config, threads),
    }
}
