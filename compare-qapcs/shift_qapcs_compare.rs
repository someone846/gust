//! Paired benchmark using the upstream QA-PCS implementation and wire format.
//! The runner installs this as an extra example in the upstream backend crate.
use plonkish_backend::{
    pcs::{
        PolynomialCommitmentScheme,
        multilinear::qapcs::{MultilinearQAPCS, QAPCSSpecRateHalf100, qapcs_open_full},
    },
    poly::{Polynomial, multilinear::MultilinearPolynomial},
    util::{
        arithmetic::{PrimeField, inner_product},
        goldilocksMont::GoldilocksMont,
        hash::{Blake2s, Output},
        new_fields::Mersenne127,
        transcript::{Blake2sTranscript, InMemoryTranscript, TranscriptWrite},
    },
};
use rand_chacha::{ChaCha8Rng, rand_core::SeedableRng};
use rayon::{ThreadPoolBuilder, prelude::*};
use serde::{Serialize, de::DeserializeOwned};
use std::{
    env,
    fmt::Write,
    fs,
    io::Cursor,
    path::Path,
    time::{Duration, Instant},
};

mod benchmark_inputs {
    include!(env!("SHIFT_BENCHMARK_INPUTS"));
}

type Pcs<F> = MultilinearQAPCS<F, Blake2s, QAPCSSpecRateHalf100>;
type Transcript = Blake2sTranscript<Cursor<Vec<u8>>>;

fn ms(d: Duration) -> f64 {
    1000.0 * d.as_secs_f64()
}

fn peak_rss() -> usize {
    fs::read_to_string("/proc/self/status")
        .unwrap()
        .lines()
        .find_map(|s| s.strip_prefix("VmHWM:"))
        .unwrap()
        .split_whitespace()
        .next()
        .unwrap()
        .parse()
        .unwrap()
}

fn run<F: PrimeField + Serialize + DeserializeOwned>(
    field: &str,
    bits: u8,
    sample: u64,
    threads: usize,
    reps: usize,
    out: &Path,
) {
    let pool = ThreadPoolBuilder::new()
        .num_threads(threads)
        .build()
        .unwrap();
    let verifier = ThreadPoolBuilder::new().num_threads(1).build().unwrap();
    if let Ok(cpu) = env::var("SHIFT_QAPCS_VERIFY_CPU") {
        verifier.install(|| {
            let task = fs::read_link("/proc/thread-self").unwrap();
            let tid = task.file_name().unwrap();
            assert!(
                std::process::Command::new("taskset")
                    .args(["-pc", &cpu])
                    .arg(tid)
                    .output()
                    .unwrap()
                    .status
                    .success()
            );
        });
    }
    let gold_modulus = 18446744069414584321;
    let n = 1usize << bits;
    let mut rng = ChaCha8Rng::from_seed(std::array::from_fn(|i| i as u8));
    let start = Instant::now();
    let params = Pcs::<F>::setup(n, 1, &mut rng).unwrap();
    let setup = start.elapsed();
    let start = Instant::now();
    let (pp, vp) = Pcs::<F>::trim(&params, n, 1).unwrap();
    let trim = start.elapsed();
    drop(params);
    let shape = pp.shape();
    let evals = pool.install(|| {
        (0..n)
            .into_par_iter()
            .map(|j| F::from(benchmark_inputs::message(j, sample, gold_modulus)))
            .collect::<Vec<_>>()
    });
    let poly = MultilinearPolynomial::new(evals);
    // QA-PCS orders variables from low to high bits. SHIFT uses high to low.
    let point: Vec<_> = benchmark_inputs::point(bits, sample, gold_modulus)
        .iter()
        .rev()
        .map(|c| F::from(c[0]))
        .collect();
    let start = Instant::now();
    let comm = pool.install(|| Pcs::<F>::commit(&pp, &poly)).unwrap();
    let commit = start.elapsed();
    let root = *comm.root();
    let start = Instant::now();
    let value = pool.install(|| {
        let (columns, rows) = point.split_at(shape.row_log_size);
        let col = MultilinearPolynomial::<F>::eq_xy(columns).into_evals();
        let row = MultilinearPolynomial::<F>::eq_xy(rows).into_evals();
        poly.evals()
            .par_chunks_exact(col.len())
            .zip(row)
            .map(|(m, w)| inner_product(m, &col) * w)
            .reduce(|| F::ZERO, |a, b| a + b)
    });
    let claim = start.elapsed();

    let mut transcript = Transcript::new(());
    let start = Instant::now();
    <Transcript as TranscriptWrite<Output<Blake2s>, F>>::write_commitment(&mut transcript, &root)
        .unwrap();
    pool.install(|| qapcs_open_full(&pp, &poly, &comm, &point, &value, &mut transcript))
        .unwrap();
    let open = start.elapsed();
    let proof = transcript.into_proof();
    drop(comm);
    drop(poly);

    fs::create_dir_all(out).unwrap();
    let path = out.join("proof.bin");
    fs::write(&path, proof).unwrap();
    let proof = fs::read(path).unwrap();
    let width = F::Repr::default().as_ref().len();
    let repetitions = if shape.num_rows > 1 {
        shape.num_proximity_testing
    } else {
        0
    };
    let folded_bytes = width * shape.row_len * (1 + repetitions);
    let leaf_bytes = width * shape.num_rows * shape.num_column_opening;
    let auth_bytes = 32 * shape.num_column_opening * shape.codeword_len.ilog2() as usize;
    let expected_bytes = 32 + folded_bytes + leaf_bytes + auth_bytes;
    let verify = || {
        verifier.install(|| {
            assert_eq!(proof.len(), expected_bytes);
            let mut tr = Transcript::from_proof((), &proof);
            let public = Pcs::<F>::read_commitment(&vp, &mut tr).unwrap();
            assert_eq!(public.root(), &root);
            Pcs::<F>::verify(&vp, &public, &point, &value, &mut tr).unwrap();
        })
    };
    for _ in 0..5 {
        verify();
    }
    let mut times = Vec::with_capacity(reps);
    let mut raw = String::from("repetition,verify_ms\n");
    for j in 0..reps {
        let start = Instant::now();
        verify();
        let t = ms(start.elapsed());
        times.push(t);
        writeln!(raw, "{j},{t:.6}").unwrap();
    }
    times.sort_unstable_by(f64::total_cmp);
    let median = (times[(reps - 1) / 2] + times[reps / 2]) / 2.0;
    let p95 = times[(reps * 95).div_ceil(100) - 1];
    let repr = value.to_repr();
    let value_low = u64::from_le_bytes(repr.as_ref()[..8].try_into().unwrap());
    let value_high = u64::from_le_bytes(repr.as_ref()[8..16].try_into().unwrap());
    fs::write(out.join("verify.csv"), raw).unwrap();
    let mut result = String::from(
        "domain,bits,sample,threads,verify_reps,pow,field_wire_bytes,rows,row_len,codeword_len,delta,queries,proximity_reps,commit_bytes,proof_bytes,total_bytes,leaf_bytes,auth_bytes,folded_bytes,setup_ms,trim_ms,claim_ms,commit_ms,open_ms,verify_median_ms,verify_p95_ms,rss_kib,value0,value_high\n",
    );
    writeln!(result, "{field},{bits},{sample},{threads},{reps},0,{width},{},{},{},{:.9},{},{repetitions},32,{},{},{leaf_bytes},{auth_bytes},{folded_bytes},{:.6},{:.6},{:.6},{:.6},{:.6},{median:.6},{p95:.6},{},{value_low},{value_high}",
        shape.num_rows, shape.row_len, shape.codeword_len, shape.delta, shape.num_column_opening,
        proof.len()-32, proof.len(), ms(setup), ms(trim), ms(claim), ms(commit),
        ms(claim+open), peak_rss()).unwrap();
    fs::write(out.join("run.csv"), &result).unwrap();
    eprintln!(
        "{field} 2^{bits} sample={sample}: Commit {:.3} ms, Open {:.3} ms, Verify {median:.3} ms, {} B",
        ms(commit),
        ms(claim + open),
        proof.len()
    );
}

fn main() {
    let args: Vec<_> = env::args().skip(1).collect();
    assert_eq!(
        args.len(),
        6,
        "usage: shift_qapcs_compare gold|m127 bits sample threads verify_reps output"
    );
    let bits = args[1].parse().unwrap();
    let sample = args[2].parse().unwrap();
    let threads = args[3].parse().unwrap();
    let reps = args[4].parse().unwrap();
    let out = Path::new(&args[5]);
    assert!(reps > 0 && threads > 0);
    match args[0].as_str() {
        "gold" => run::<GoldilocksMont>("gold", bits, sample, threads, reps, out),
        "m127" => run::<Mersenne127>("m127", bits, sample, threads, reps, out),
        _ => panic!("unknown field"),
    }
}
