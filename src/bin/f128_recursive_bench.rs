use gust::binary128::{F128, recursive_commit, recursive_open, recursive_verify};
use std::{env, time::Instant};

fn main() {
    let bits: usize = env::args().nth(1).expect("log2 message size").parse().expect("bits");
    assert!(bits <= 28, "message size is limited to 2^28");
    let n = 1usize << bits;
    let message: Vec<_> = (0..n).map(|i| F128::new(i as u64 ^ 0x9e3779b97f4a7c15, (i as u64).rotate_left(17))).collect();
    let point: Vec<_> = (0..bits).map(|i| F128::new((i + 11) as u64, (i * 7 + 3) as u64)).collect();
    let start = Instant::now();
    let (commitment, _) = recursive_commit(&message).expect("commit");
    let commit_ms = start.elapsed().as_secs_f64() * 1000.0;
    let start = Instant::now();
    let opening = recursive_open(&message, &commitment, &point).expect("open");
    let open_ms = start.elapsed().as_secs_f64() * 1000.0;
    let start = Instant::now();
    let verified = recursive_verify(&commitment, &point, &opening);
    let verify_ms = start.elapsed().as_secs_f64() * 1000.0;
    let proof_bytes = std::mem::size_of_val(&opening) + opening.witnesses.iter().flatten().map(|w| (w.left_path.len() + w.right_path.len() + w.child_path.len()) * 32 + 32).sum::<usize>();
    println!("bits={bits},commit_ms={commit_ms:.3},open_ms={open_ms:.3},verify_ms={verify_ms:.3},proof_bytes={proof_bytes},verified={verified}");
}
