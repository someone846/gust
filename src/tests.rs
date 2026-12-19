use crate::{
    E, GOLD, Metrics, Options, P64, Params, Profile,
    code::{self, Word},
    commit,
    field::*,
    merkle::{self, Tree},
    open,
    params::SEED,
    pcs,
    scan::{Message, Scan},
    simd::Kernel,
    transcript::*,
    verify,
};
use rayon::ThreadPoolBuilder;

fn randomness<const C: u64>(tag: &str) -> impl FnMut() -> E {
    let mut h = blake3::Hasher::new();
    h.update(tag.as_bytes());
    let mut reader = Xof::new(h.finalize_xof());
    move || extension::<C>(&mut reader)
}

fn direct_weight<const C: u64>(point: &[E], j: usize) -> E {
    point.iter().enumerate().fold(E::ONE, |w, (a, &z)| {
        let t = if j >> (point.len() - 1 - a) & 1 == 1 {
            z
        } else {
            E::ONE.sub::<C>(z)
        };
        w.mul::<C>(t)
    })
}

pub fn check_scan<const C: u64>(msg: &Message, w: &[E], z: &[Vec<E>], s: Scan, mu: E, alpha: E) {
    let n = w.len() / 2;
    let mut h = [E::ZERO; 3];
    let mut a = [E::ZERO; 4];
    let mut b = [E::ZERO; 4];
    let mut restricted = E::ZERO;
    for j in 0..n {
        let f0 = msg.get(j);
        let f1 = msg.get(j + n);
        let df = f1.sub::<C>(f0);
        let dw = w[j + n].sub::<C>(w[j]);
        h[0] = h[0].add::<C>(f0.mul::<C>(w[j]));
        h[1] = h[1].add::<C>(df.mul::<C>(w[j])).add::<C>(f0.mul::<C>(dw));
        h[2] = h[2].add::<C>(df.mul::<C>(dw));
        restricted = restricted.add::<C>(
            f0.at::<C>(f1, alpha)
                .mul::<C>(w[j].at::<C>(w[j + n], alpha)),
        );
        for i in 0..4 {
            let q = direct_weight::<C>(&z[i], j);
            a[i] = a[i].add::<C>(q.mul::<C>(f0));
            b[i] = b[i].add::<C>(q.mul::<C>(f1));
        }
    }
    assert_eq!((a, b, h[0], h[2]), (s.a, s.b, s.h0, s.h2));
    assert_eq!(h[1], mu.sub::<C>(s.h0.add::<C>(s.h0)).sub::<C>(s.h2));
    assert_eq!(
        restricted,
        h[0].add::<C>(alpha.mul::<C>(h[1].add::<C>(alpha.mul::<C>(h[2]))))
    );
    let folded = msg.fold::<C>(alpha);
    for j in 0..n {
        assert_eq!(
            folded.get(j),
            msg.get(j)
                .mul::<C>(E::ONE.sub::<C>(alpha))
                .add::<C>(msg.get(j + n).mul::<C>(alpha))
        );
    }
}

fn reference_native<const C: u64>(pp: &Params<C>, i: usize, msg: &[E]) -> Vec<E> {
    if msg.len() == 256 {
        return msg
            .iter()
            .copied()
            .chain(pp.r.iter().map(|col| {
                col.iter()
                    .zip(msg)
                    .fold(E::ZERO, |s, (&g, &f)| s.add::<C>(f.scale::<C>(g)))
            }))
            .collect();
    }
    let arity = pp.profile.arity(i + 1);
    let children: Vec<_> = msg
        .chunks_exact(msg.len() / arity)
        .map(|f| reference_native(pp, i + 1, f))
        .collect();
    (0..msg.len() * 2)
        .map(|j| {
            let d = pp.diagonals(i, j / arity);
            (0..arity).fold(E::ZERO, |s, a| {
                s.add::<C>(
                    children[a][j / arity]
                        .scale::<C>(d[a])
                        .scale::<C>(pp.h[a][j % arity]),
                )
            })
        })
        .collect()
}

pub fn check_refresh<const C: u64>(
    pp: &Params<C>,
    i: usize,
    msg: &Message,
    word: &Word,
    k: Kernel,
) {
    let arity = pp.profile.arity(i);
    let ref_words: Vec<_> = (0..arity)
        .map(|a| {
            let n = msg.len() / arity;
            reference_native(
                pp,
                i,
                &(a * n..(a + 1) * n).map(|j| msg.get(j)).collect::<Vec<_>>(),
            )
        })
        .collect();
    code::leaves_batch(pp, i, word, 0, pp.leaves(i), k, |j, leaf| {
        for (a, word) in ref_words.iter().enumerate() {
            let expect = if j < word.len() {
                word[j]
            } else {
                let edges = pp.edges(i, j - word.len());
                edges[..pp.degree(i)]
                    .iter()
                    .fold(E::ZERO, |s, &(k, v)| s.add::<C>(word[k].scale::<C>(v)))
            };
            assert_eq!(E(leaf[3 * a..3 * a + 3].try_into().unwrap()), expect);
        }
    });
}

fn end_to_end<const C: u64>(bits: u8) {
    let profile = Profile { bits, pow: 8 };
    let pp = Params::<C>::setup(profile, SEED).unwrap();
    let mut rng = randomness::<C>("nonzero random test message");
    let msg: Vec<_> = (0..1 << profile.bits).map(|_| rng().0[0].max(1)).collect();
    let z: Vec<_> = (0..profile.bits).map(|_| rng()).collect();
    let mut m = Metrics::default();
    let Word::Base(encoded) = code::initial(&pp, &msg, Kernel::select(false)) else {
        unreachable!()
    };
    for a in 0..16 {
        let branch_len = msg.len() / 16;
        let branch: Vec<_> = msg[a * branch_len..(a + 1) * branch_len]
            .iter()
            .copied()
            .map(E::base)
            .collect();
        let direct = reference_native(&pp, 0, &branch);
        for (j, value) in direct.into_iter().enumerate() {
            assert_eq!(value, E::base(encoded[16 * j + a]));
        }
    }
    let (c, p) = commit(
        &pp,
        msg.clone(),
        Options {
            height: 8,
            ..Options::default()
        },
        &mut m,
    )
    .unwrap();
    let opened = open(&pp, p, &z, &mut m).unwrap();
    // Check the normal entry point as well as every explicit backend.
    let expected = msg.iter().enumerate().fold(E::ZERO, |s, (j, &a)| {
        s.add::<C>(direct_weight::<C>(&z, j).scale::<C>(a))
    });
    assert_eq!(opened.value, expected);
    let bytes = opened.to_bytes();
    verify(&pp, &c, &z, expected, &bytes).unwrap();
    use crate::{BottomTable, VerifyBackend, verify_audited, verify_with_backend};
    let table = BottomTable::new(&pp);
    let variants = [
        VerifyBackend::A,
        VerifyBackend::B,
        VerifyBackend::Ab,
        VerifyBackend::AbTable,
    ];
    let verify_bytes = |c: &crate::Commitment, v, bytes: &[u8]| {
        let baseline = verify_with_backend(&pp, c, &z, v, bytes, VerifyBackend::Baseline, None);
        for backend in variants {
            assert_eq!(
                baseline.is_ok(),
                verify_with_backend(&pp, c, &z, v, bytes, backend, Some(&table)).is_ok(),
                "{backend:?}"
            );
        }
        baseline
    };
    let baseline = verify_audited(&pp, &c, &z, expected, &bytes, VerifyBackend::Baseline, None)
        .unwrap()
        .audit
        .unwrap();
    for backend in variants {
        let audit = verify_audited(&pp, &c, &z, expected, &bytes, backend, Some(&table))
            .unwrap()
            .audit
            .unwrap();
        assert_eq!(audit.queries, baseline.queries);
        assert_eq!(audit.history_sum, baseline.history_sum);
        assert_eq!(
            (audit.final_sum, audit.claim),
            (baseline.final_sum, baseline.claim)
        );
        for (old, new) in baseline.trees.iter().zip(audit.trees) {
            assert_eq!(
                (
                    old.root,
                    old.unique.as_slice(),
                    old.sibling_stream,
                    &old.metrics.batches
                ),
                (
                    new.root,
                    new.unique.as_slice(),
                    new.sibling_stream,
                    &new.metrics.batches
                )
            );
        }
    }
    let wrong_pp = Params::<C>::setup(profile, [8; 32]).unwrap();
    assert!(
        verify_with_backend(
            &wrong_pp,
            &c,
            &z,
            expected,
            &bytes,
            VerifyBackend::AbTable,
            Some(&table)
        )
        .is_err()
    );
    verify_bytes(&c, expected, &bytes).unwrap();
    pcs::verify_with_kernel(&pp, &c, &z, expected, &bytes, Kernel::Scalar).unwrap();

    let mut m2 = Metrics::default();
    let (c2, p) = commit(
        &pp,
        msg,
        Options {
            height: 0,
            fused: false,
            scalar: true,
            reencode: false,
        },
        &mut m2,
    )
    .unwrap();
    let opened2 = open(&pp, p, &z, &mut m2).unwrap();
    assert_eq!(c, c2);
    assert_eq!(bytes, opened2.to_bytes());
    assert_eq!(m2.scan_passes, 5 * m.scan_passes);

    let nonce = 4 * 10 * 24 + 32 + 48;
    let leaf = nonce + 8;
    let auth = leaf + m.paths[0].unique * 128;
    let tail = auth + 32 * m.paths[0].auth_nodes + profile.fold_range(1).len() * 10 * 24;
    let sparse = baseline.trees[1]
        .unique
        .iter()
        .position(|&q| q >= profile.native(1))
        .unwrap();
    let sparse_leaf = tail + 256 * 24 + 8 + sparse * profile.leaf_words(1) * 8;
    assert!(m.paths[0].unique < profile.queries(0));
    assert_eq!(m.paths[1].rebuilt_leaves, m.paths[1].hit * 256);
    assert!(verify_bytes(&c, expected.add::<C>(E::ONE), &bytes).is_err());
    let mut damaged = c.clone();
    damaged.root[0] ^= 1;
    assert!(verify_bytes(&damaged, expected, &bytes).is_err());
    let mut damaged = c.clone();
    damaged.binding[0] = damaged.binding[0].add::<C>(E::ONE);
    assert!(verify_bytes(&damaged, expected, &bytes).is_err());
    for (label, k) in [
        ("fingerprint", 0),
        ("h0", 8 * 24),
        ("h2", 9 * 24),
        ("new root", 4 * 10 * 24),
        ("nonce", nonce),
        ("leaf", leaf),
        ("auth", auth),
        ("tail", tail),
        ("sparse parity leaf", sparse_leaf),
        ("second tree fold answer", auth + 32 * m.paths[0].auth_nodes),
    ] {
        let mut b = bytes.clone();
        b[k] ^= 1;
        assert!(verify_bytes(&c, expected, &b).is_err(), "{label}");
    }
    for k in [0, leaf, tail] {
        let mut b = bytes.clone();
        b[k..k + 8].copy_from_slice(&modulus::<C>().to_le_bytes());
        assert!(verify_bytes(&c, expected, &b).is_err());
    }
    assert!(verify_bytes(&c, expected, &bytes[..bytes.len() - 1]).is_err());
    let mut b = bytes.clone();
    b.push(0);
    assert!(verify_bytes(&c, expected, &b).is_err());
}

#[test]
fn complete_reference_and_tampering() {
    ThreadPoolBuilder::new()
        .num_threads(4)
        .build()
        .unwrap()
        .install(|| {
            end_to_end::<P64>(16);
            end_to_end::<P64>(14);
            end_to_end::<GOLD>(16);
            end_to_end::<GOLD>(14);
        });
}

fn kernels<const C: u64>() {
    assert!(irreducible::<C>());
    let mut rng = randomness::<C>("algebra consistency");
    for _ in 0..1000 {
        let [a, b, c] = rng().0;
        let p = modulus::<C>() as u128;
        assert_eq!(mul::<C>(a, b), ((a as u128 * b as u128) % p) as u64);
        assert_eq!(add::<C>(a, c), ((a as u128 + c as u128) % p) as u64);
        assert_eq!(sub::<C>(a, c), ((a as u128 + p - c as u128) % p) as u64);
    }
    let ps = [modulus::<C>() - 1; 256];
    let y = [ps, ps.map(|u| u - 1), ps.map(|u| u - 2)];
    let k = Kernel::select(false);
    assert_eq!(k.dot3::<C>(&y, &ps), Kernel::Scalar.dot3::<C>(&y, &ps));
    for degree in [12, 16, 256] {
        let input: Vec<_> = (0..degree * 48 / 3).flat_map(|_| rng().0).collect();
        let edges: Vec<_> = (0..degree).map(|j| (j * 48, rng().0[0])).collect();
        let mut a = [0; 48];
        let mut b = [0; 48];
        Kernel::Scalar.row::<C, 48>(&mut a, &input, &edges);
        k.row::<C, 48>(&mut b, &input, &edges);
        assert_eq!(a, b);
    }
}

#[test]
fn field_and_simd() {
    kernels::<P64>();
    kernels::<GOLD>();
}

#[test]
fn grouped_openings_with_duplicates() {
    let pp = Params::<P64>::setup(Profile { bits: 12, pow: 0 }, SEED).unwrap();
    let mut rng = randomness::<P64>("grouped openings");
    let raw = Word::Base((0..512 * 16).map(|_| rng().0[0]).collect());
    let positions = [3, 3, 4, 6, 257, 257, 511];
    let unique = merkle::dedup(&positions);
    let full = Tree::build(&pp, 0, &raw, 0, Kernel::Scalar);
    let (a, _) = full.open(&pp, 0, &raw, &unique, Kernel::Scalar);
    for height in [1, 4, 8, 9, 10, 12] {
        let t = Tree::build(&pp, 0, &raw, height, Kernel::Scalar);
        let (b, m) = t.open(&pp, 0, &raw, &unique, Kernel::Scalar);
        assert_eq!(full.root(), t.root());
        assert_eq!(
            (a.leaves.as_slice(), a.nodes.as_slice()),
            (b.leaves.as_slice(), b.nodes.as_slice())
        );
        assert_eq!(m.unique, 5);
        merkle::check::<P64>(pp.profile(), 0, &unique, &b, &t.root()).unwrap();
        let layout = merkle::BatchLayout::new(512, &unique);
        assert_eq!(layout.siblings, b.nodes.len());
        for simd in [false, crate::merkle_batch::available()] {
            let mut stats = merkle::AuthMetrics::default();
            let root = merkle::check_batch::<P64>(
                16,
                0,
                &layout,
                &b,
                &full.root(),
                simd,
                Some(&mut stats),
            )
            .unwrap();
            assert_eq!(root, full.root());
            assert_eq!(
                stats.batches.iter().sum::<usize>(),
                unique.len() + b.nodes.len() - 1
            );
        }
    }
    let mut tr = Transcript::new(&pp);
    tr.bytes(ROOT, 0, &full.root());
    let g = tr.draw(QUERY_BATCH, 0, 3 + positions.len());
    assert_ne!(g[3], g[4]);
}

fn reference_query_weights<const C: u64>(bits: u8) {
    let pp = Params::<C>::setup(Profile { bits, pow: 8 }, SEED).unwrap();
    let mut rng = randomness::<C>("direct query inner products");
    let y: Vec<_> = (0..256).map(|_| rng()).collect();
    let beta = vec![eq_table::<C>(
        &(0..pp.profile.fold_range(1).len())
            .map(|_| rng())
            .collect::<Vec<_>>(),
    )];
    let qs0 = [
        0,
        1,
        1,
        2,
        pp.profile.native(0) - 1,
        5,
        4,
        18,
        19,
        20,
        31,
        32,
    ];
    let qs1 = [0, 1, 513, 514, 514, 530, 802, 8191];
    let qs = [qs0.as_slice(), qs1.as_slice()];
    let summed = beta[0]
        .iter()
        .flat_map(|&b| y.iter().map(move |x| x.mul::<C>(b)))
        .collect::<Vec<_>>();
    let ref0 = reference_native(&pp, 0, &summed);
    let ref1 = reference_native(&pp, 1, &y);
    let expected: Vec<Vec<_>> = [ref0, ref1]
        .into_iter()
        .zip(qs)
        .enumerate()
        .map(|(i, (code, qs))| {
            qs.iter()
                .map(|&j| {
                    if j < code.len() {
                        code[j]
                    } else {
                        let row = pp.edges(i, j - code.len());
                        row[..pp.profile.degree(i)]
                            .iter()
                            .fold(E::ZERO, |s, &(j, c)| s.add::<C>(code[j].scale::<C>(c)))
                    }
                })
                .collect()
        })
        .collect();
    let table = crate::BottomTable::new(&pp);
    for kernel in [Kernel::Scalar, Kernel::select(false)] {
        let base = code::encode_tail(&pp, &y, kernel);
        for table in [None, Some(&table)] {
            assert_eq!(
                crate::history::grouped(&pp, &base, &beta, &qs, kernel, table, false, None),
                expected
            );
        }
    }
}

#[test]
fn historical_rows_against_direct_encoder() {
    reference_query_weights::<P64>(14);
    reference_query_weights::<P64>(16);
    reference_query_weights::<GOLD>(14);
    reference_query_weights::<GOLD>(16);
}

#[test]
fn base_kernel_matrices_and_right_extension() {
    use crate::{BaseCode, CodeConfig, Expansion, GOLD, base_kernel, field::pow};
    const C: u64 = GOLD;
    let profile = Profile { bits: 14, pow: 0 };
    for (base, expansion) in [
        (BaseCode::Qa, Expansion::Sparse),
        (BaseCode::Rs, Expansion::Sparse),
        (BaseCode::Rs, Expansion::DirectRs),
    ] {
        let pp = Params::<C>::setup_with_code(
            profile,
            SEED,
            CodeConfig {
                base,
                expansion,
                queries: [0; 6],
            },
        )
        .unwrap();
        let layer = 1;
        let k = 256;
        let n = pp.native(layer);
        let y: Vec<_> = (0..k)
            .map(|j| E([j as u64 + 1, j as u64 * 3 + 2, (j ^ 5) as u64]))
            .collect();
        let root = base_kernel::rs_root::<C>(n);
        assert_eq!(pow::<C>(root, n as u64), 1);
        assert_ne!(pow::<C>(root, (n / 2) as u64), 1);
        // QA matrix entries are the explicit character sums of the group
        // convolution. Construct one row at a time to include low-rate RS.
        let parity = if let base_kernel::Plan::Qa(tables) = &pp.transform {
            (0..k)
                .map(|x: usize| {
                    tables[layer].iter().enumerate().fold(0, |sum, (c, &w)| {
                        if (c & x).count_ones() & 1 == 0 {
                            crate::field::add::<C>(sum, w)
                        } else {
                            crate::field::sub::<C>(sum, w)
                        }
                    })
                })
                .collect::<Vec<_>>()
        } else {
            Vec::new()
        };
        let generator = |j: usize| {
            if base == BaseCode::Qa {
                (0..k)
                    .map(|a| {
                        if j < k {
                            u64::from(a == j)
                        } else {
                            parity[(j - k) ^ a]
                        }
                    })
                    .collect::<Vec<_>>()
            } else {
                let x = pow::<C>(root, j as u64);
                let mut power = 1;
                (0..k)
                    .map(|_| {
                        let current = power;
                        power = crate::field::mul::<C>(current, x);
                        current
                    })
                    .collect()
            }
        };
        let actual = base_kernel::encode::<C, E>(&pp, layer, &y, false);
        for (j, got) in actual.iter().enumerate() {
            let expected = y
                .iter()
                .zip(generator(j))
                .fold(E::ZERO, |sum, (&m, c)| sum.add::<C>(m.scale::<C>(c)));
            assert_eq!(expected, *got);
        }
        let positions = [0, n - 1, k / 2, n / 2, n - 1, n / 2 + 1];
        let rows: Vec<_> = positions
            .iter()
            .enumerate()
            .map(|(a, &j)| (j, E([a as u64 + 2, 8, 6])))
            .collect();
        let mut expected_transpose = vec![E::ZERO; k];
        for &(j, weight) in &rows {
            let g = generator(j);
            let expected = y
                .iter()
                .zip(&g)
                .fold(E::ZERO, |sum, (&m, &c)| sum.add::<C>(m.scale::<C>(c)));
            assert_eq!(expected, actual[j]);
            for (out, c) in expected_transpose.iter_mut().zip(g) {
                *out = out.add::<C>(weight.scale::<C>(c));
            }
        }
        let transposed = base_kernel::transpose(&pp, layer, &rows);
        assert_eq!(transposed, expected_transpose);
        let lhs = rows
            .iter()
            .fold(E::ZERO, |s, &(j, w)| s.add::<C>(w.mul::<C>(actual[j])));
        let rhs = y
            .iter()
            .zip(&transposed)
            .fold(E::ZERO, |s, (&m, &w)| s.add::<C>(w.mul::<C>(m)));
        assert_eq!(lhs, rhs);
        let beta = vec![vec![E([1, 2, 3]), E([2, 3, 4]), E([4, 3, 2]), E([3, 2, 1])]];
        let queries = [0, 23, pp.native(0) - 1, 0, 409, 1];
        let tail_queries = [0, pp.leaves(1) - 1, pp.leaves(1) - 1, n - 1];
        let checked = base_kernel::right_extension(
            &pp,
            &y,
            &beta,
            &[&queries, &tail_queries],
            &mut std::array::from_fn::<_, 5, _>(|_| Default::default()),
            None,
        );
        let top_k = 4 * k;
        let top_n = pp.native(0);
        let root = base_kernel::rs_root::<C>(top_n);
        for (sample, j) in queries.into_iter().enumerate() {
            let mut expected = E::ZERO;
            for a in 0..top_k {
                let m = y[a % k].mul::<C>(beta[0][a / k]);
                let g = if let base_kernel::Plan::Qa(tables) = &pp.transform {
                    if j < top_k {
                        u64::from(j == a)
                    } else {
                        tables[0].iter().enumerate().fold(0, |s, (l, &c)| {
                            if (l & ((j - top_k) ^ a)).count_ones() & 1 == 0 {
                                crate::field::add::<C>(s, c)
                            } else {
                                crate::field::sub::<C>(s, c)
                            }
                        })
                    }
                } else {
                    pow::<C>(root, (a * j) as u64)
                };
                expected = expected.add::<C>(m.scale::<C>(g));
            }
            assert_eq!(checked[0][sample], expected);
        }
        for (sample, j) in tail_queries.into_iter().enumerate() {
            let expected = if j < n {
                actual[j]
            } else {
                pp.edges(1, j - n)[..pp.degree(1)]
                    .iter()
                    .fold(E::ZERO, |s, &(i, c)| s.add::<C>(actual[i].scale::<C>(c)))
            };
            assert_eq!(checked[1][sample], expected);
        }
    }
}

#[test]
fn base_code_end_to_end_and_legacy_refresh() {
    use crate::{BaseCode, CodeConfig, Expansion, GOLD, read_instance, write_instance};
    const C: u64 = GOLD;
    let profile = Profile { bits: 14, pow: 0 };
    let message: Vec<_> = (0..1 << profile.bits)
        .map(|j| {
            (j as u64).wrapping_mul(0x94625f1d2fd46c23) % (crate::field::modulus::<C>() - 1) + 1
        })
        .collect();
    let point: Vec<_> = (0..profile.bits as u64)
        .map(|i| E([i + 1, 2 * i + 3, 4 * i + 5]))
        .collect();
    let mut legacy = None;
    let expected = message.iter().enumerate().fold(E::ZERO, |s, (j, &m)| {
        s.add::<C>(direct_weight::<C>(&point, j).scale::<C>(m))
    });
    for (base, expansion, reencode) in [
        (BaseCode::Hfc, Expansion::Sparse, false),
        (BaseCode::Hfc, Expansion::Sparse, true),
        (BaseCode::Qa, Expansion::Sparse, true),
        (BaseCode::Qa, Expansion::Fixed, true),
        (BaseCode::Rs, Expansion::Sparse, true),
        (BaseCode::Rs, Expansion::DirectRs, true),
    ] {
        let cfg = CodeConfig {
            base,
            expansion,
            queries: if base == BaseCode::Hfc {
                [0; 6]
            } else {
                [64, 256, 0, 0, 0, 0]
            },
        };
        let pp = Params::<C>::setup_with_code(profile, SEED, cfg).unwrap();
        let mut metrics = Metrics::default();
        let (comm, prover) = commit(
            &pp,
            message.clone(),
            Options {
                reencode,
                height: 6,
                ..Options::default()
            },
            &mut metrics,
        )
        .unwrap();
        let proof = open(&pp, prover, &point, &mut metrics).unwrap();
        assert_eq!(proof.value, expected);
        let bytes = proof.to_bytes();
        if base == BaseCode::Hfc {
            let actual = (comm.to_bytes(), bytes.clone());
            if reencode {
                assert_eq!(legacy.as_ref().unwrap(), &actual);
            } else {
                legacy = Some(actual);
            }
        }
        verify(&pp, &comm, &point, proof.value, &bytes).unwrap();
        assert!(verify(&pp, &comm, &point, proof.value, &bytes[..bytes.len() - 1]).is_err());
        let mut extra = bytes.clone();
        extra.push(1);
        assert!(verify(&pp, &comm, &point, proof.value, &extra).is_err());
        assert!(verify(&pp, &comm, &point, proof.value.add::<C>(E::ONE), &bytes).is_err());
        let path =
            std::env::temp_dir().join(format!("hypershift-base-code-{}.bin", std::process::id()));
        write_instance(&path, &pp, &comm, &point, proof.value, &bytes).unwrap();
        let disk = std::fs::read(&path).unwrap();
        std::fs::remove_file(&path).unwrap();
        let instance = read_instance::<C>(&disk).unwrap();
        assert_eq!(instance.pp.config(), cfg);
        verify(
            &instance.pp,
            &instance.commitment,
            &instance.point,
            instance.value,
            &instance.proof,
        )
        .unwrap();
        if base != BaseCode::Hfc {
            let other = Params::<C>::setup(profile, SEED).unwrap();
            assert!(verify(&other, &comm, &point, proof.value, &bytes).is_err());
        }
    }
}

#[test]
fn scheduled_hfcrs_openings_and_legacy_equivalence() {
    use crate::{
        BaseCode, CodeConfig, InflationSchedule, VerifyBackend, open_rank_one, read_instance,
        verify_with_backend, write_instance,
    };
    const C: u64 = crate::GOLD;
    let profile = Profile { bits: 14, pow: 0 };
    let cfg = CodeConfig {
        base: BaseCode::HfcRs,
        queries: [40, 30, 0, 0, 0, 0],
        ..Default::default()
    };
    let fixed = InflationSchedule {
        factors: [1; 6],
        weights: [0; 6],
    };
    let inflated = InflationSchedule {
        factors: [1, 4, 1, 1, 1, 1],
        weights: [0, 32, 0, 0, 0, 0],
    };
    let message: Vec<u64> = (0..1 << profile.bits).map(|i| i * i + 3 * i + 2).collect();
    let point: Vec<E> = (0..u64::from(profile.bits))
        .map(|i| E([i + 1, i + 5, i + 13]))
        .collect();
    for seed in [SEED, [0x79; 32]] {
        let mut fixed_commitment = None;
        let mut local_proof = None;
        for (schedule, reencode, rank_one) in [
            (fixed, false, false),
            (inflated, false, false),
            (inflated, true, false),
            (inflated, false, true),
            (inflated, true, true),
        ] {
            let mut pp =
                Params::<C>::setup_with_schedule(profile, seed, cfg, Some(schedule)).unwrap();
            if reencode && rank_one {
                pp.precompute_sparse_tables();
                assert!(pp.sparse_table_bytes() > 0);
            }
            let y: Vec<_> = (0..256).map(|i| E::base(i * i + 3 * i + 2)).collect();
            let encoded = crate::code::encode_tail(&pp, &y, Kernel::select(false));
            for (i, value) in encoded.into_iter().enumerate() {
                let i = i as u64;
                assert_eq!(value, E::base(i * i + 3 * i + 2));
            }
            let mut metrics = Metrics::default();
            let (commitment, state) = commit(
                &pp,
                message.clone(),
                Options {
                    reencode,
                    height: 6,
                    ..Default::default()
                },
                &mut metrics,
            )
            .unwrap();
            assert_eq!(
                &commitment,
                fixed_commitment.get_or_insert(commitment.clone())
            );
            let opening = if rank_one {
                open_rank_one(&pp, state, &point, &mut metrics)
            } else {
                open(&pp, state, &point, &mut metrics)
            }
            .unwrap();
            let bytes = opening.to_bytes();
            if schedule == inflated {
                if reencode || rank_one {
                    assert_eq!(local_proof.as_ref(), Some(&bytes));
                } else {
                    local_proof = Some(bytes.clone());
                }
            }
            verify(&pp, &commitment, &point, opening.value, &bytes).unwrap();
            assert_eq!(pp.verifier_cache_bytes(), 0);
            verify(&pp, &commitment, &point, opening.value, &bytes).unwrap();
            assert!(pp.verifier_cache_bytes() > 0);
            for backend in [
                VerifyBackend::DenseColumns,
                VerifyBackend::IndependentColumns,
            ] {
                verify_with_backend(
                    &pp,
                    &commitment,
                    &point,
                    opening.value,
                    &bytes,
                    backend,
                    None,
                )
                .unwrap();
            }
            assert!(
                verify(
                    &pp,
                    &commitment,
                    &point,
                    opening.value.add::<C>(E::ONE),
                    &bytes
                )
                .is_err()
            );
            let mut corrupt = bytes.clone();
            *corrupt.last_mut().unwrap() ^= 1;
            assert!(verify(&pp, &commitment, &point, opening.value, &corrupt).is_err());
            let path =
                std::env::temp_dir().join(format!("gust-schedule-{}.bin", std::process::id()));
            write_instance(&path, &pp, &commitment, &point, opening.value, &bytes).unwrap();
            let disk = std::fs::read(&path).unwrap();
            std::fs::remove_file(&path).unwrap();
            let loaded = read_instance::<C>(&disk).unwrap();
            assert_eq!(loaded.pp.inflation, Some(schedule));
            verify(
                &loaded.pp,
                &loaded.commitment,
                &loaded.point,
                loaded.value,
                &loaded.proof,
            )
            .unwrap();
        }
    }
    let invalid = InflationSchedule {
        factors: [1, 3, 1, 1, 1, 1],
        weights: [0, 4, 0, 0, 0, 0],
    };
    assert!(Params::<C>::setup_with_schedule(profile, SEED, cfg, Some(invalid)).is_err());
}

#[test]
fn rs_verifier_uses_high_bit_coefficient_layout() {
    use crate::{BaseCode, CodeConfig, Expansion, GOLD, base_kernel, field::eq_table, rs_verify};
    const C: u64 = GOLD;
    let tail: Vec<_> = (0..256)
        .map(|i| {
            let p = crate::field::modulus::<C>();
            E([p - 1 - i, 7 + 3 * i, p - 17 - 5 * i])
        })
        .collect();
    let mut saw_sparse_points = false;
    for (bits, expansion) in [
        (12, Expansion::Fixed),
        (18, Expansion::Sparse),
        (20, Expansion::DirectRs),
    ] {
        let profile = Profile { bits, pow: 0 };
        let pp = Params::<C>::setup_with_code(
            profile,
            SEED,
            CodeConfig {
                base: BaseCode::Rs,
                expansion,
                queries: [0; 6],
            },
        )
        .unwrap();
        let mut rng = randomness::<C>("rs verifier folding order");
        let alphas: Vec<Vec<E>> = (1..profile.rounds())
            .map(|i| profile.fold_range(i).map(|_| rng()).collect())
            .collect();
        let betas: Vec<_> = alphas.iter().map(|a| eq_table::<C>(a)).collect();
        for layer in 0..profile.rounds() {
            let n = pp.native(layer);
            // One dense coset and sparse points spread over the natural domain.
            let mut coordinates: Vec<_> = (0..36).map(|j| j * (n / 256)).collect();
            coordinates.extend((0..89).map(|j| (17 + 253 * j) % n));
            coordinates.push(n - 1);
            coordinates.sort_unstable();
            coordinates.dedup();
            let root = base_kernel::rs_root::<C>(n);
            let lifted = base_kernel::lift::<C>(&tail, &betas[layer..]);
            let expected: Vec<_> = coordinates
                .iter()
                .map(|&j| base_kernel::horner::<C>(&lifted, crate::field::pow::<C>(root, j as u64)))
                .collect();
            for kernel in [Kernel::Scalar, Kernel::select(false)] {
                for mode in [
                    rs_verify::Mode::Lookup,
                    rs_verify::Mode::Coset,
                    rs_verify::Mode::Batched,
                ] {
                    let evaluator =
                        rs_verify::Evaluator::new(&pp, &tail, &betas, &alphas, kernel, mode);
                    let mut metrics = base_kernel::RightExtensionMetrics::default();
                    assert_eq!(
                        evaluator.evaluate(layer, n, &coordinates, &mut metrics),
                        expected
                    );
                    assert!(metrics.fft_cosets > 0);
                    saw_sparse_points |= metrics.sparse_points > 0;
                }
            }
        }
    }
    assert!(saw_sparse_points);
}
