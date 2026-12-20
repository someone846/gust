//! F128 arithmetic and AddRS microbenchmark.
//! Run with `cargo run --release --bin f128_microbench -- 16 20`.

use gust::binary128::{AdditiveRsCode, F128, dot_deferred};
use std::env;
use std::time::Instant;

fn sample(i: usize) -> F128 {
    F128::new(
        (i as u64).wrapping_mul(0x9E3779B97F4A7C15),
        (i as u64).rotate_left(17),
    )
}

fn median(mut values: Vec<u128>) -> u128 {
    values.sort_unstable();
    values[values.len() / 2]
}

fn main() {
    let logs = env::args()
        .skip(1)
        .map(|x| x.parse::<usize>().expect("log size"))
        .collect::<Vec<_>>();
    let logs = if logs.is_empty() {
        vec![12, 16, 20]
    } else {
        logs
    };
    let backend = if cfg!(target_feature = "pclmulqdq") {
        "pclmul-karatsuba-barrett"
    } else {
        "portable-reference"
    };
    println!("kind,log_n,median_ns,bytes,backend");
    for log_n in logs {
        assert!(log_n <= 24, "keep the microbenchmark bounded");
        let n = 1usize << log_n;
        let a = (0..n).map(sample).collect::<Vec<_>>();
        let b = (0..n).map(|i| sample(i + 991)).collect::<Vec<_>>();
        let mut direct_times = Vec::new();
        let mut deferred_times = Vec::new();
        for _ in 0..5 {
            let start = Instant::now();
            let mut acc = F128::ZERO;
            for (&x, &y) in a.iter().zip(&b) {
                acc += x * y;
            }
            std::hint::black_box(acc);
            direct_times.push(start.elapsed().as_nanos());
            let start = Instant::now();
            std::hint::black_box(dot_deferred(&a, &b));
            deferred_times.push(start.elapsed().as_nanos());
        }
        println!(
            "dot_direct,{log_n},{},{},{backend}",
            median(direct_times),
            n * 32
        );
        println!(
            "dot_deferred,{log_n},{},{},{backend}",
            median(deferred_times),
            n * 32
        );

        let message_len = n / 2;
        let code = AdditiveRsCode::new(log_n, message_len);
        let message = (0..message_len).map(sample).collect::<Vec<_>>();
        let mut encode_times = Vec::new();
        let mut transpose_times = Vec::new();
        let mut encode_parallel_times = Vec::new();
        let mut transpose_parallel_times = Vec::new();
        for _ in 0..3 {
            let start = Instant::now();
            let evals = code.encode(&message);
            std::hint::black_box(&evals);
            encode_times.push(start.elapsed().as_nanos());
            let start = Instant::now();
            let weights = (0..n).map(|i| sample(i + 123)).collect::<Vec<_>>();
            std::hint::black_box(code.transpose(&weights));
            transpose_times.push(start.elapsed().as_nanos());
            let start = Instant::now();
            std::hint::black_box(code.encode_parallel(&message));
            encode_parallel_times.push(start.elapsed().as_nanos());
            let start = Instant::now();
            std::hint::black_box(code.transpose_parallel(&weights));
            transpose_parallel_times.push(start.elapsed().as_nanos());
        }
        println!(
            "addrs_encode,{log_n},{},{},{backend}",
            median(encode_times),
            n * 16
        );
        println!(
            "addrs_transpose,{log_n},{},{},{backend}",
            median(transpose_times),
            n * 16
        );
        println!(
            "addrs_encode_parallel,{log_n},{},{},{backend}",
            median(encode_parallel_times),
            n * 16
        );
        println!(
            "addrs_transpose_parallel,{log_n},{},{},{backend}",
            median(transpose_parallel_times),
            n * 16
        );
    }
}
