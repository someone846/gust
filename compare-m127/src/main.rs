//! Native benchmark for random-terminal BaseFold and rate-quarter QAPCS.
use plonkish_backend::{
    pcs::{
        PolynomialCommitmentScheme,
        multilinear::{
            Basefold, BasefoldExtParams,
            qapcs::{MultilinearQAPCS, QAPCSSpec},
        },
    },
    poly::multilinear::MultilinearPolynomial,
    util::{
        arithmetic::Field,
        hash::{Blake2s, Output},
        new_fields::Mersenne127 as F,
        transcript::{FieldTranscript, InMemoryTranscript, Keccak256Transcript, Transcript},
    },
};
use rand_chacha::{ChaCha8Rng, rand_core::SeedableRng};
use std::{io::Cursor, time::Instant};

type Wire = Keccak256Transcript<Cursor<Vec<u8>>>;
#[derive(Debug)]
struct RandomTerminal;
impl BasefoldExtParams for RandomTerminal {
    fn get_reps() -> usize {
        unreachable!("explicit query count required")
    }
    fn get_rate() -> usize {
        unreachable!("explicit inverse rate required")
    }
    fn get_basecode_rounds() -> usize {
        0
    }
    fn get_rs_basecode() -> bool {
        false
    }
    fn get_code_type() -> String {
        "random_explicit".into()
    }
}
type Fold = Basefold<F, Blake2s, RandomTerminal>;

#[derive(Debug)]
struct QuarterRate;
impl QAPCSSpec for QuarterRate {
    fn inverse_rate() -> usize {
        4
    }
}
type Qa = MultilinearQAPCS<F, Blake2s, QuarterRate>;

fn measure<P>(
    bits: usize,
    samples: usize,
    setup: impl FnOnce() -> (P::ProverParam, P::VerifierParam),
) where
    P: PolynomialCommitmentScheme<
            F,
            Polynomial = MultilinearPolynomial<F>,
            CommitmentChunk = Output<Blake2s>,
        >,
{
    let ms = |start: Instant| start.elapsed().as_secs_f64() * 1e3;
    let start = Instant::now();
    let (pp, vp) = setup();
    let setup_ms = ms(start);
    let mut rng = ChaCha8Rng::from_seed([113; 32]);
    let poly = MultilinearPolynomial::<F>::rand(bits, &mut rng);
    for sample in 0..samples {
        let point: Vec<_> = (0..bits).map(|_| F::random(&mut rng)).collect();
        let value = poly.evaluate(&point);
        let start = Instant::now();
        let commitment = P::commit(&pp, &poly).unwrap();
        let commit = ms(start);
        let bind = |wire: &mut Wire| {
            <Wire as Transcript<Output<Blake2s>, F>>::common_commitments(wire, commitment.as_ref())
                .unwrap();
            wire.common_field_elements(&point).unwrap();
            wire.common_field_element(&value).unwrap();
        };
        let start = Instant::now();
        let mut wire = Wire::new(());
        bind(&mut wire);
        P::open(&pp, &poly, &commitment, &point, &value, &mut wire).unwrap();
        let proof = wire.into_proof();
        let open = ms(start);
        let start = Instant::now();
        let mut wire = Wire::from_proof((), &proof);
        bind(&mut wire);
        P::verify(&vp, &commitment, &point, &value, &mut wire).unwrap();
        let verify = ms(start);
        let commitment_bytes: usize = commitment.as_ref().iter().map(|root| root.len()).sum();
        println!(
            "RESULT {{\"sample\":{sample},\"setup_ms\":{setup_ms:.6},\"commit_ms\":{commit:.6},\"open_ms\":{open:.6},\"verify_ms\":{verify:.6},\"commitment_bytes\":{commitment_bytes},\"proof_bytes\":{},\"verified\":true}}",
            proof.len()
        );
    }
}

fn main() {
    let args: Vec<_> = std::env::args().collect();
    assert_eq!(
        args.len(),
        7,
        "expected scheme bits threads samples rate_den queries"
    );
    let bits: usize = args[2].parse().unwrap();
    let threads: usize = args[3].parse().unwrap();
    let samples: usize = args[4].parse().unwrap();
    let rate: usize = args[5].parse().unwrap();
    let queries: usize = args[6].parse().unwrap();
    rayon::ThreadPoolBuilder::new()
        .num_threads(threads)
        .build_global()
        .unwrap();
    let size = 1 << bits;
    let mut rng = ChaCha8Rng::from_seed([41; 32]);
    match args[1].as_str() {
        "basefold" => {
            assert!([2, 4].contains(&rate));
            measure::<Fold>(bits, samples, || {
                let params = Fold::setup_random_with_parameters(
                    size,
                    rate.ilog2() as usize,
                    queries,
                    0,
                    &mut rng,
                )
                .unwrap();
                let (pp, vp) = Fold::trim(&params, size, 1).unwrap();
                assert_eq!(
                    pp.benchmark_parameters(),
                    (rate.ilog2() as usize, queries, 0)
                );
                (pp, vp)
            });
        }
        "qapcs" => {
            assert_eq!(rate, 4);
            measure::<Qa>(bits, samples, || {
                let params = Qa::setup(size, 1, &mut rng).unwrap();
                assert_eq!(params.shape().codeword_len, 4 * params.shape().row_len);
                Qa::trim(&params, size, 1).unwrap()
            });
        }
        _ => panic!("unsupported scheme"),
    }
}
