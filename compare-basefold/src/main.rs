use plonkish_backend::{
    pcs::{multilinear::{Basefold, BasefoldExtParams}, PolynomialCommitmentScheme},
    poly::{multilinear::MultilinearPolynomial, Polynomial},
    util::{arithmetic::Field, goldilocksMont::GoldilocksMont as B, pcs_field::Gold3 as E,
           hash::HyperfoldMerkleBlake3, transcript::{Blake3Transcript, FieldTranscript, InMemoryTranscript, TranscriptWrite}},
};
use rand_chacha::{rand_core::SeedableRng, ChaCha8Rng};
use std::{io::Cursor, time::Instant};

#[path = "../../src/benchmark_inputs.rs"]
mod benchmark_inputs;
const GOLD: u64 = 0xffff_ffff_0000_0001;

#[derive(Debug)]
struct Spec;
impl BasefoldExtParams for Spec {
    fn get_reps() -> usize { unreachable!() }
    fn get_rate() -> usize { 2 }
    fn get_basecode_rounds() -> usize { 6 }
    fn get_rs_basecode() -> bool { true }
    fn get_code_type() -> String { "random_explicit".into() }
}
type P = Basefold<E, HyperfoldMerkleBlake3, Spec>;
type T = Blake3Transcript<Cursor<Vec<u8>>>;

fn ms(start: Instant) -> f64 {
    start.elapsed().as_secs_f64() * 1000.0
}

fn main() {
    let args: Vec<_> = std::env::args().skip(1).collect();
    let [bits, queries, sample, threads] = args.as_slice() else {
        panic!("expected LOG_N QUERIES INPUT_SEED THREADS");
    };
    let bits: usize = bits.parse().unwrap();
    let queries: usize = queries.parse().unwrap();
    let sample: u64 = sample.parse().unwrap();
    let threads: usize = threads.parse().unwrap();
    let pool = rayon::ThreadPoolBuilder::new().num_threads(threads).build().unwrap();
    let single = rayon::ThreadPoolBuilder::new().num_threads(1).build().unwrap();
    let (pp, proof, point, value, setup, commit, open) = pool.install(|| {
        let start = Instant::now();
        let pp = P::setup_goldilocks_cubic(1 << bits, 2, queries, 6, ChaCha8Rng::seed_from_u64(2025)).unwrap();
        let setup = ms(start);
        let poly = MultilinearPolynomial::new((0..1 << bits)
            .map(|i| B::from(benchmark_inputs::message(i, sample, GOLD))).collect());
        // BaseFold's native cubic representation differs from Gust's. Match the
        // base-field input and use BaseFold's native challenge sampler.
        let mut rng = ChaCha8Rng::seed_from_u64(sample);
        let point: Vec<_> = (0..bits).map(|_| E::random(&mut rng)).collect();
        let lifted = MultilinearPolynomial::new(poly.evals().iter().copied().map(P::embed_goldilocks).collect());
        let value = lifted.evaluate(&point);
        drop(lifted);
        let mut transcript = T::new(());
        let start = Instant::now();
        let cm = P::commit_goldilocks(&pp, &poly).unwrap();
        <T as TranscriptWrite<_, E>>::write_commitment(&mut transcript, cm.as_ref()).unwrap();
        let commit = ms(start);
        let start = Instant::now();
        <T as FieldTranscript<E>>::common_field_elements(&mut transcript, &point).unwrap();
        <T as FieldTranscript<E>>::common_field_element(&mut transcript, &value).unwrap();
        P::open_goldilocks_profiled(&pp, &poly, &cm, &point, &value, &mut transcript).unwrap();
        let proof = transcript.into_proof();
        (pp, proof, point, value, setup, commit, ms(start))
    });
    let verify = || {
        let mut reader = T::from_proof((), &proof);
        let cm = P::read_commitment(&pp.verifier, &mut reader).unwrap();
        <T as FieldTranscript<E>>::common_field_elements(&mut reader, &point).unwrap();
        <T as FieldTranscript<E>>::common_field_element(&mut reader, &value).unwrap();
        P::verify(&pp.verifier, &cm, &point, &value, &mut reader).unwrap();
    };
    let median = |pool: &rayon::ThreadPool| {
        pool.install(verify);
        let mut times: Vec<_> = (0..3).map(|_| {
            let start = Instant::now();
            pool.install(verify);
            ms(start)
        }).collect();
        times.sort_by(f64::total_cmp);
        times[1]
    };
    let verify32 = median(&pool);
    let verify1 = median(&single);
    println!("RESULT {{\"threads\":{threads},\"queries\":{queries},\"setup_ms\":{setup},\"commit_ms\":{commit},\"open_ms\":{open},\"verify_ms\":{verify32},\"verify_1_ms\":{verify1},\"commitment_bytes\":32,\"proof_bytes\":{},\"verified\":true,\"rate_denominator\":4,\"setup_seed\":2025,\"input_seed\":{sample}}}", proof.len() - 32);
}
