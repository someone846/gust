//! Transform-based native codes. The high message bits select a branch;
//! the low bits index coefficients (RS) or group elements (QA).
use crate::pcs::VerifyClock;
use crate::{BaseCode, E, Params, basefold_qa, field::*, params::hash_domain};
use rayon::prelude::*;
use std::{sync::OnceLock, time::Duration};

pub(crate) enum Plan {
    Hfc,
    HfcQa([Base; 256]),
    Rs(OnceLock<Vec<Base>>),
    Qa(Vec<Vec<Base>>),
    BasefoldQa(basefold_qa::Plan),
}

impl Plan {
    pub fn new<const C: u64>(pp: &Params<C>) -> Self {
        match pp.config.base {
            BaseCode::Hfc | BaseCode::HfcRs => Self::Hfc,
            BaseCode::HfcQa => {
                let mut hash = hash_domain::<C>(33);
                hash.update(&pp.seed);
                let mut xof = Xof::new(hash.finalize_xof());
                let scale = pow::<C>(256, modulus::<C>() - 2);
                let spectrum = std::array::from_fn(|_| mul::<C>(sample::<C>(&mut xof, true), scale));
                Self::HfcQa(spectrum)
            }
            BaseCode::Rs => Self::Rs(OnceLock::new()),
            BaseCode::BasefoldQa => Self::BasefoldQa(basefold_qa::Plan::new::<C>(
                pp.seed,
                pp.profile.native(0).ilog2() as usize,
            )),
            BaseCode::Qa => Self::Qa(
                (0..pp.profile.rounds())
                    .map(|i| {
                        let mut h = hash_domain::<C>(8);
                        h.update(&pp.seed).update(&[i as u8]);
                        h.update(&(pp.profile.native(i) as u64 / 2).to_le_bytes());
                        let mut xof = Xof::new(h.finalize_xof());
                        (0..pp.profile.native(i) / 2)
                            .map(|_| sample::<C>(&mut xof, false))
                            .collect()
                    })
                    .collect(),
            ),
        }
    }

    pub fn bytes(&self) -> usize {
        match self {
            Self::Hfc => 0,
            Self::HfcQa(_) => 256 * BASE_BYTES,
            Self::Rs(roots) => roots.get().map_or(0, |roots| roots.capacity() * BASE_BYTES),
            Self::Qa(tables) => tables.iter().map(|t| t.capacity() * BASE_BYTES).sum(),
            Self::BasefoldQa(plan) => plan.bytes(),
        }
    }
}

fn rs_length<const C: u64>(pp: &Params<C>) -> usize {
    (0..pp.profile.rounds())
        .map(|i| pp.native(i))
        .max()
        .unwrap()
}

pub(crate) fn powers<const C: u64>(root: Base, count: usize) -> Vec<Base> {
    let mut current = 1;
    (0..count)
        .map(|_| {
            let next = current;
            current = mul::<C>(current, root);
            next
        })
        .collect()
}

fn encoder_roots<'a, const C: u64>(pp: &Params<C>, roots: &'a OnceLock<Vec<Base>>) -> &'a [Base] {
    roots.get_or_init(|| {
        let n = rs_length(pp);
        powers::<C>(rs_root::<C>(n), n / 2)
    })
}

pub(crate) fn prepare_encoder<const C: u64>(pp: &Params<C>) {
    match &pp.transform {
        Plan::Rs(roots) => {
            encoder_roots(pp, roots);
        }
        Plan::BasefoldQa(plan) => plan.prepare_encoder::<C>(),
        Plan::Hfc | Plan::HfcQa(_) | Plan::Qa(_) => {}
    }
}

pub(crate) fn rs_root<const C: u64>(n: usize) -> Base {
    pow::<C>(7, (modulus::<C>() - 1) / n as Base)
}

pub(crate) trait Symbol<const C: u64>: Copy + Send + Sync {
    const ZERO: Self;
    fn plus(self, other: Self) -> Self;
    fn minus(self, other: Self) -> Self;
    fn times(self, factor: Base) -> Self;
}

impl<const C: u64> Symbol<C> for Base {
    const ZERO: Self = 0;
    fn plus(self, other: Self) -> Self {
        add::<C>(self, other)
    }
    fn minus(self, other: Self) -> Self {
        sub::<C>(self, other)
    }
    fn times(self, factor: Base) -> Self {
        mul::<C>(self, factor)
    }
}

impl<const C: u64> Symbol<C> for E {
    const ZERO: Self = E::ZERO;
    fn plus(self, other: Self) -> Self {
        self.add::<C>(other)
    }
    fn minus(self, other: Self) -> Self {
        self.sub::<C>(other)
    }
    fn times(self, factor: Base) -> Self {
        self.scale::<C>(factor)
    }
}

fn butterflies<const C: u64, T: Symbol<C>>(
    values: &mut [T],
    parallel: bool,
    roots: Option<&[Base]>,
) {
    for stage in 0..values.len().ilog2() {
        let half = 1 << stage;
        let stride = roots.map_or(0, |r| r.len() / half);
        let pair = |j: usize, a: &mut T, b: &mut T| {
            let right = if let Some(r) = roots {
                b.times(r[j * stride])
            } else {
                *b
            };
            let left = *a;
            *a = left.plus(right);
            *b = left.minus(right);
        };
        let block = |block: &mut [T]| {
            let (lo, hi) = block.split_at_mut(half);
            if parallel && half >= 16384 {
                lo.par_iter_mut()
                    .zip(hi.par_iter_mut())
                    .enumerate()
                    .with_min_len(4096)
                    .for_each(|(j, (a, b))| pair(j, a, b));
            } else {
                for (j, (a, b)) in lo.iter_mut().zip(hi).enumerate() {
                    pair(j, a, b);
                }
            }
        };
        if parallel && values.len() >= 32768 {
            values
                .par_chunks_mut(2 * half)
                .with_min_len((4096 / half).max(1))
                .for_each(block);
        } else {
            values.chunks_exact_mut(2 * half).for_each(block);
        }
    }
}

pub(crate) fn qa_parity<const C: u64, T: Symbol<C>>(
    spectrum: &[Base],
    values: &mut [T],
    parallel: bool,
) {
    butterflies::<C, T>(values, parallel, None);
    if parallel && values.len() >= 32768 {
        values
            .par_iter_mut()
            .zip(spectrum)
            .for_each(|(x, &a)| *x = x.times(a));
    } else {
        for (x, &a) in values.iter_mut().zip(spectrum) {
            *x = x.times(a);
        }
    }
    butterflies::<C, T>(values, parallel, None);
}

pub(crate) fn dft<const C: u64, T: Symbol<C>>(
    roots: &[Base],
    input: &[T],
    len: usize,
    parallel: bool,
) -> Vec<T> {
    let shift = usize::BITS - len.ilog2();
    let at = |j: usize| {
        input
            .get(j.reverse_bits() >> shift)
            .copied()
            .unwrap_or(T::ZERO)
    };
    let mut values: Vec<_> = if parallel && len >= 32768 {
        (0..len).into_par_iter().map(at).collect()
    } else {
        (0..len).map(at).collect()
    };
    butterflies::<C, T>(&mut values, parallel, Some(roots));
    values
}

pub(crate) fn encode<const C: u64, T: Symbol<C>>(
    pp: &Params<C>,
    layer: usize,
    input: &[T],
    parallel: bool,
) -> Vec<T> {
    debug_assert_eq!(input.len() * 2, pp.profile.native(layer));
    match &pp.transform {
        Plan::Rs(roots) => dft::<C, T>(encoder_roots(pp, roots), input, pp.native(layer), parallel),
        Plan::Qa(spectra) => {
            let mut out = Vec::with_capacity(input.len() * 2);
            out.extend_from_slice(input);
            out.extend_from_slice(input);
            qa_parity::<C, T>(&spectra[layer], &mut out[input.len()..], parallel);
            out
        }
        Plan::BasefoldQa(plan) => plan.encode::<C, T>(input, parallel),
        Plan::Hfc | Plan::HfcQa(_) => unreachable!(),
    }
}

pub(crate) fn transpose<const C: u64>(pp: &Params<C>, layer: usize, rows: &[(usize, E)]) -> Vec<E> {
    let mut input = vec![E::ZERO; pp.native(layer)];
    for &(j, w) in rows {
        input[j] = input[j].add::<C>(w);
    }
    let k = pp.profile.native(layer) / 2;
    match &pp.transform {
        Plan::Rs(roots) => {
            let mut out = dft::<C, E>(encoder_roots(pp, roots), &input, input.len(), true);
            out.truncate(k);
            out
        }
        Plan::Qa(spectra) => {
            let (msg, parity) = input.split_at_mut(k);
            qa_parity::<C, E>(&spectra[layer], parity, true);
            msg.par_iter_mut()
                .zip(parity)
                .for_each(|(a, b)| *a = a.add::<C>(*b));
            input.truncate(k);
            input
        }
        Plan::BasefoldQa(plan) => plan.transpose::<C>(input),
        Plan::Hfc => unreachable!(),
        Plan::HfcQa(spectrum) => {
            let (msg, parity) = input.split_at_mut(k);
            qa_parity::<C, E>(spectrum, parity, true);
            msg.par_iter_mut()
                .zip(parity)
                .for_each(|(a, b)| *a = a.add::<C>(*b));
            input.truncate(k);
            input
        }
    }
}

pub(crate) fn horner<const C: u64>(coefficients: &[E], x: Base) -> E {
    coefficients
        .iter()
        .rev()
        .fold(E::ZERO, |a, &b| a.scale::<C>(x).add::<C>(b))
}

pub(crate) fn rs_fold<const C: u64>(mut out: E, betas: &[Vec<E>], mut monomial: Base) -> E {
    for beta in betas.iter().rev() {
        out = out.mul::<C>(horner::<C>(beta, monomial));
        monomial = pow::<C>(monomial, beta.len() as Base);
    }
    out
}

pub(crate) fn lift<const C: u64>(y: &[E], betas: &[Vec<E>]) -> Vec<E> {
    let mut current = y.to_vec();
    for beta in betas.iter().rev() {
        current = beta
            .iter()
            .flat_map(|&b| current.iter().map(move |&x| b.mul::<C>(x)))
            .collect();
    }
    current
}

#[derive(Clone, Debug, Default)]
pub struct RightExtensionMetrics {
    pub expand_and_dedup: Duration,
    pub native_evaluate: Duration,
    pub refill: Duration,
    pub native_requests: usize,
    pub unique_native: usize,
    pub terminal_evaluate: Duration,
    pub fold_factors: Duration,
    pub terminal_cosets: usize,
    pub fft_cosets: usize,
    pub sparse_points: usize,
    pub shared_factor_cosets: usize,
}

/// Evaluate the old generator against the tensor lift of the final message.
/// QA uses a full Walsh transform per historical layer, inside single-thread Verify.
pub(crate) fn right_extension<const C: u64>(
    pp: &Params<C>,
    tail: &[E],
    betas: &[Vec<E>],
    queries: &[&[usize]],
    metrics: &mut [RightExtensionMetrics],
    rs: Option<&crate::rs_verify::Evaluator<'_, C>>,
) -> Vec<Vec<E>> {
    let basefold_qa_tail = match &pp.transform {
        Plan::BasefoldQa(plan) => Some(plan.encode::<C, E>(tail, false)),
        _ => None,
    };
    queries
        .iter()
        .enumerate()
        .map(|(i, q)| {
            let metric = &mut metrics[i];
            let start = VerifyClock::now();
            let n = pp.native(i);
            let rows: Vec<_> = q
                .iter()
                .map(|&j| {
                    if j < n {
                        vec![(j, 1)]
                    } else {
                        pp.edges(i, j - n)[..pp.degree(i)].to_vec()
                    }
                })
                .collect();
            let mut coordinates: Vec<_> = rows.iter().flatten().map(|&(j, _)| j).collect();
            metric.native_requests = coordinates.len();
            coordinates.sort_unstable();
            coordinates.dedup();
            metric.unique_native = coordinates.len();
            metric.expand_and_dedup = start.elapsed();
            let start = VerifyClock::now();
            let at = match pp.config.base {
                BaseCode::Rs => {
                    if let Some(rs) = rs {
                        rs.evaluate(i, n, &coordinates, metric)
                    } else {
                        let root = rs_root::<C>(n);
                        metric.sparse_points = coordinates.len();
                        coordinates
                            .iter()
                            .map(|&j| {
                                let start = VerifyClock::now();
                                let x = pow::<C>(root, j as Base);
                                let terminal = horner::<C>(tail, x);
                                metric.terminal_evaluate += start.elapsed();
                                let start = VerifyClock::now();
                                let value = rs_fold::<C>(
                                    terminal,
                                    &betas[i..],
                                    pow::<C>(x, tail.len() as Base),
                                );
                                metric.fold_factors += start.elapsed();
                                value
                            })
                            .collect()
                    }
                }
                BaseCode::Qa => {
                    let msg = lift::<C>(tail, &betas[i..]);
                    let codeword = encode::<C, E>(pp, i, &msg, false);
                    coordinates.iter().map(|&j| codeword[j]).collect()
                }
                BaseCode::BasefoldQa => {
                    let Plan::BasefoldQa(plan) = &pp.transform else {
                        unreachable!()
                    };
                    let tail = basefold_qa_tail.as_ref().unwrap();
                    coordinates
                        .iter()
                        .map(|&j| plan.lifted_coordinate::<C>(tail, &betas[i..], n, j))
                        .collect()
                }
                BaseCode::HfcQa => {
                    let Plan::HfcQa(spectrum) = &pp.transform else { unreachable!() };
                    let msg = lift::<C>(tail, &betas[i..]);
                    let mut parity = msg.clone();
                    qa_parity::<C, E>(spectrum, &mut parity, false);
                    coordinates.iter().map(|&j| {
                        if j < 256 { msg[j] } else { parity[j - 256] }
                    }).collect()
                }
                BaseCode::Hfc | BaseCode::HfcRs => unreachable!(),
            };
            metric.native_evaluate = start.elapsed();
            let start = VerifyClock::now();
            let values = rows
                .iter()
                .map(|r| {
                    r.iter().fold(E::ZERO, |sum, &(j, c)| {
                        sum.add::<C>(at[coordinates.binary_search(&j).unwrap()].scale::<C>(c))
                    })
                })
                .collect();
            metric.refill = start.elapsed();
            values
        })
        .collect()
}
