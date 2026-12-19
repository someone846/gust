// Copy to crates/flock-core/examples/gust_pcs_compare.rs in the pinned Flock checkout.
use flock_core::{
    challenger::{Challenger, FsChallenger},
    field::F128,
    hash::HashKind,
    lincheck::build_eq_table,
    pcs::{
        commit::{Commitment, PcsParams, commit},
        ligerito::{LigeritoProfile, LigeritoProof, LigeritoSecurityConfig, recursive_prover_with_basis,
            recursive_verifier_with_basis_succinct},
    },
};
use rayon::{ThreadPoolBuilder, prelude::*};
use serde_json::json;
use std::{error::Error, fs, path::PathBuf, time::Instant};

fn splitmix(mut n: u64) -> u64 {
    n = (n ^ (n >> 30)).wrapping_mul(0xbf58476d1ce4e5b9);
    n = (n ^ (n >> 27)).wrapping_mul(0x94d049bb133111eb);
    n ^ (n >> 31)
}

fn symbol(index: u64, seed: u64) -> F128 {
    F128::new(splitmix(index ^ seed), splitmix(index ^ seed.rotate_left(23)))
}

fn main() -> Result<(), Box<dyn Error>> {
    let args: Vec<_> = std::env::args().collect();
    if !(5..=6).contains(&args.len()) {
        return Err("usage: gust_pcs_compare LOG2 SEED THREADS OUT [2|4]".into());
    }
    let bits: usize = args[1].parse()?;
    let seed: u64 = args[2].parse()?;
    let threads: usize = args[3].parse()?;
    let out = PathBuf::from(&args[4]);
    fs::create_dir_all(&out)?;
    let pool = ThreadPoolBuilder::new().num_threads(threads).build()?;

    let start = Instant::now();
    let profile = match args.get(5).map(String::as_str).unwrap_or("2") {
        "2" => LigeritoProfile::Secure,
        "4" => LigeritoProfile::Slim,
        _ => return Err("use inverse rate 2 or 4".into()),
    };
    let native = LigeritoSecurityConfig::derive_profile(bits + 7, profile)?;
    let (mut prover, mut verifier) = native.to_prover_verifier_configs()?;
    // PoW-zero comparison: preserve the rate, ladder and queries, and report
    // the remaining unground native proximity, query and OOD errors separately.
    for (query, fold) in [(&mut prover.grinding_bits, &mut prover.fold_grinding_bits),
                          (&mut verifier.grinding_bits, &mut verifier.fold_grinding_bits)] {
        query.fill(0);
        fold.fill(0);
    }
    let params = PcsParams {
        m: bits + 7, log_inv_rate: native.levels[0].log_inv_rate, log_batch_size: native.initial_k,
        profile, merkle_hash: prover.merkle_hash,
    };
    let setup_ms = start.elapsed().as_secs_f64() * 1000.0;
    let stages: Vec<_> = native.levels.iter().map(|level| {
        let (proximity, query) = level.paper_predicted_bits();
        json!({
            "log_inv_rate": level.log_inv_rate, "log_msg_cols": level.log_msg_cols,
            "log_num_interleaved": level.log_num_interleaved, "queries": level.queries,
            "query_grinding_bits": 0, "fold_grinding_bits": 0, "ood_samples": level.ood_samples,
            "proximity_error_bits": proximity, "query_error_bits": query,
            "ood_error_bits": level.paper_predicted_ood_bits(),
        })
    }).collect();
    let minimum_rbr = native.levels.iter().map(|level| {
        let (proximity, query) = level.paper_predicted_bits();
        proximity.min(query).min(level.paper_predicted_ood_bits().unwrap_or(f64::INFINITY))
    }).fold(f64::INFINITY, f64::min);
    let poly: Vec<_> = pool.install(|| (0..1u64 << bits).into_par_iter()
        .map(|i| symbol(i, seed)).collect());
    let point: Vec<_> = (0..bits as u64).map(|i| symbol(i, seed ^ 0x2675_aab4_f5f3_5ed1)).collect();

    let start = Instant::now();
    let (commitment, witness) = pool.install(|| commit(&poly, &params));
    let commit_ms = start.elapsed().as_secs_f64() * 1000.0;
    let start = Instant::now();
    let (value, proof) = pool.install(|| {
        let basis = build_eq_table(&point);
        let value = poly.par_iter().zip(basis.par_iter()).map(|(&a, &b)| a*b)
            .reduce(|| F128::ZERO, |a, b| a + b);
        let mut channel = FsChallenger::with_hash(b"gust-experiments/flock-ligerito", HashKind::Sha256);
        channel.observe_f128_slice(&point);
        let proof = recursive_prover_with_basis(
            &prover, poly, basis, value, &witness.codeword, &witness.merkle_tree, &mut channel,
        );
        (value, proof)
    });
    let open_ms = start.elapsed().as_secs_f64() * 1000.0;
    drop(witness);

    let commitment_bytes = bincode::serialize(&commitment)?;
    let proof_bytes = bincode::serialize(&proof)?;
    fs::write(out.join("commitment.bin"), &commitment_bytes)?;
    fs::write(out.join("proof.bin"), &proof_bytes)?;
    let verify = |commitment: &Commitment, proof: &LigeritoProof| {
        let mut channel = FsChallenger::with_hash(b"gust-experiments/flock-ligerito", HashKind::Sha256);
        channel.observe_f128_slice(&point);
        recursive_verifier_with_basis_succinct(
            &verifier, proof, bits, value, &commitment.root,
            |ris, tail| {
                let prefix = ris.iter().zip(&point).fold(F128::ONE, |acc, (&x, &z)| {
                    acc * (F128::ONE + x + z)
                });
                build_eq_table(&point[bits - tail..]).into_iter().map(|v| v * prefix).collect()
            },
            &mut channel,
        )
    };
    let mut times = String::from("threads,parsing,repetition,verify_ms\n");
    for threads in [1, threads] {
        let pool = ThreadPoolBuilder::new().num_threads(threads).build()?;
        for parsing in [false, true] {
            for rep in 0..10 {
                let elapsed = pool.install(|| {
                    let start = Instant::now();
                    let accepted = if parsing {
                        let commitment = bincode::deserialize::<Commitment>(&commitment_bytes).unwrap();
                        let proof = bincode::deserialize::<LigeritoProof>(&proof_bytes).unwrap();
                        verify(&commitment, &proof)
                    } else {
                        verify(&commitment, &proof)
                    };
                    assert!(accepted, "Flock rejected its proof");
                    start.elapsed().as_secs_f64() * 1000.0
                });
                if rep >= 3 {
                    times.push_str(&format!("{threads},{parsing},{rep},{elapsed:.6}\n"));
                }
            }
        }
    }
    fs::write(out.join("verify.csv"), times)?;
    let data = json!({
        "setup_ms": setup_ms, "commit_ms": commit_ms, "open_ms": open_ms,
        "commit_bytes": commitment_bytes.len(), "proof_bytes": proof_bytes.len(),
        "total_bytes": commitment_bytes.len() + proof_bytes.len(),
        "terminal_input_dimension": 1usize << native.final_block.yr_log_n,
        "oracle_trees": native.levels.len(), "native_rbr_bits": minimum_rbr,
        "row_queries": prover.queries.iter().sum::<usize>(), "max_pow": 0,
        "actual_security": stages,
    });
    fs::write(out.join("flock.json"), serde_json::to_vec_pretty(&data)?)?;
    Ok(())
}
