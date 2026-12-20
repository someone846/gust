//! End-to-end F128 Gust reference PCS benchmark.
//!
//! This deliberately measures the exact reference path, whose proof carries
//! the message and fold trace. It must not be mixed with succinct PCS rows.

use gust::binary128::{F128, gust_commit, gust_verify};
use std::env;
use std::time::Instant;

fn sample(i: usize) -> F128 {
    F128::new(
        (i as u64).wrapping_mul(0x9E3779B97F4A7C15),
        (i as u64).rotate_left(17),
    )
}

fn rss_gib() -> f64 {
    std::fs::read_to_string("/proc/self/status")
        .ok()
        .and_then(|s| {
            s.lines()
                .find(|line| line.starts_with("VmHWM:"))?
                .split_whitespace()
                .nth(1)?
                .parse::<f64>()
                .ok()
        })
        .map(|kib| kib / 1024.0 / 1024.0)
        .unwrap_or(0.0)
}

fn main() {
    let sizes = env::args()
        .skip(1)
        .map(|x| x.parse::<usize>().expect("log2 size"))
        .collect::<Vec<_>>();
    let sizes = if sizes.is_empty() { vec![10] } else { sizes };
    println!(
        "log2_n,field,rate,commit_s,open_s,verify_s,proof_kib,commitment_bytes,rss_gib,status,reason"
    );
    for log_n in sizes {
        let n = 1usize << log_n;
        let domain = log_n + 1;
        let message = (0..n).map(sample).collect::<Vec<_>>();
        let point = (0..log_n).map(|i| sample(i + 1001)).collect::<Vec<_>>();
        let started = Instant::now();
        let Some((commitment, prover)) = gust_commit(message, domain) else {
            println!("{log_n},F2^128,1/2,,,,,,,failed,commit_rejected");
            continue;
        };
        let commit_s = started.elapsed().as_secs_f64();
        let started = Instant::now();
        let Some(opening) = prover.open(&point) else {
            println!("{log_n},F2^128,1/2,{commit_s},,,,failed,open_rejected");
            continue;
        };
        let open_s = started.elapsed().as_secs_f64();
        let proof_bytes = opening.to_bytes();
        let started = Instant::now();
        let accepted = gust_verify(&commitment, &point, &opening);
        let verify_s = started.elapsed().as_secs_f64();
        println!(
            "{log_n},F2^128,1/2,{commit_s:.6},{open_s:.6},{verify_s:.6},{:.3},{}, {:.3},{},{}",
            proof_bytes.len() as f64 / 1024.0,
            commitment.to_bytes().len(),
            rss_gib(),
            if accepted { "verified" } else { "rejected" },
            if accepted {
                ""
            } else {
                "honest proof rejected"
            }
        );
    }
}
