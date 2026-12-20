use crate::{E, Params, base_kernel, field::*, simd::Kernel};
use rayon::prelude::*;
use std::time::{Duration, Instant};

pub enum Word {
    Base(Vec<Base>),
    Ext(Vec<Base>),
}

impl Word {
    pub fn bytes(&self) -> usize {
        match self {
            Self::Base(v) | Self::Ext(v) => v.capacity() * BASE_BYTES,
        }
    }
}

// Initial bottom encodings are grouped by the remaining message branch prefix.
// The outermost 16 branches are interleaved in the SIMD lanes throughout.
pub fn initial<const C: u64>(pp: &Params<C>, msg: &[Base], kernel: Kernel) -> Word {
    Word::Base(hfc_interleaved(pp, 0, msg, kernel))
}

fn hfc_interleaved<const C: u64>(
    pp: &Params<C>,
    start: usize,
    msg: &[Base],
    kernel: Kernel,
) -> Vec<Base> {
    let outer = pp.profile.arity(start);
    let blocks = msg.len() / outer / 256;
    let branch = msg.len() / outer;
    let mut word = vec![0; msg.len() * 2];
    word.par_chunks_mut(512 * outer)
        .enumerate()
        .for_each(|(j, out)| {
            for a in 0..outer {
                let input: &[Base; 256] = msg[a * branch + j * 256..][..256].try_into().unwrap();
                let qa_parity = match &pp.transform {
                    base_kernel::Plan::HfcQa(spectrum) => {
                        let mut values = input.to_vec();
                        base_kernel::qa_parity::<C, Base>(spectrum, &mut values, false);
                        Some(values)
                    }
                    _ => None,
                };
                for k in 0..256 {
                    out[k * outer + a] = input[k];
                    out[(256 + k) * outer + a] = qa_parity
                        .as_ref()
                        .map_or_else(|| kernel.dot::<C>(input, &pp.r[k]), |v| v[k]);
                }
            }
        });
    let mut n = 512;
    let mut groups = blocks;
    for layer in (start..pp.profile.rounds() - 1).rev() {
        let arity = pp.profile.arity(layer + 1);
        let block_words = arity * outer;
        groups /= arity;
        let mut next = vec![0; word.len()];
        let step = n * outer;
        next.par_chunks_mut(block_words * 128)
            .enumerate()
            .for_each(|(block, output)| {
                for (j, chunk) in output.chunks_exact_mut(block_words).enumerate() {
                    let id = block * 128 + j;
                    let (group, k) = (id / n, id % n);
                    let d = pp.diagonals(layer, k);
                    for (b, lane) in chunk.chunks_exact_mut(outer).enumerate() {
                        let edges = std::array::from_fn::<_, 16, _>(|a| {
                            (
                                (group * arity + a) * step + k * outer,
                                mul::<C>(d[a], pp.h[a][b]),
                            )
                        });
                        debug_assert_eq!(outer, 16);
                        kernel.row::<C, 16>(lane.try_into().unwrap(), &word, &edges[..arity]);
                    }
                }
            });
        word = next;
        n *= arity;
    }
    debug_assert_eq!(groups, 1);
    word
}

pub fn encode_base<const C: u64>(
    pp: &Params<C>,
    input: &[Base],
    kernel: Kernel,
) -> (Word, Duration) {
    if pp.config.base.is_hfc() {
        return (initial(pp, input, kernel), Duration::ZERO);
    }
    let arity = pp.profile.arity(0);
    let size = input.len() / arity;
    let branches: Vec<_> = input
        .par_chunks(size)
        .map(|msg| base_kernel::encode(pp, 0, msg, true))
        .collect();
    let start = Instant::now();
    let mut out = vec![0; pp.native(0) * arity];
    out.par_chunks_mut(arity).enumerate().for_each(|(j, leaf)| {
        for (v, b) in leaf.iter_mut().zip(&branches) {
            *v = b[j];
        }
    });
    (Word::Base(out), start.elapsed())
}

pub fn reencode<const C: u64>(
    pp: &Params<C>,
    layer: usize,
    input: &[E],
    kernel: Kernel,
) -> (Word, Duration) {
    let arity = pp.profile.arity(layer);
    let mut layout = Duration::ZERO;
    if pp.config.base.is_hfc() {
        let planes: Vec<_> = (0..EXT_DEGREE)
            .map(|plane| {
                let start = Instant::now();
                let input: Vec<_> = input.par_iter().map(|v| v.0[plane]).collect();
                layout += start.elapsed();
                hfc_interleaved(pp, layer, &input, kernel)
            })
            .collect();
        let start = Instant::now();
        let mut out = vec![0; pp.native(layer) * arity * EXT_DEGREE];
        out.par_chunks_mut(EXT_DEGREE)
            .enumerate()
            .for_each(|(j, e)| {
                for (x, p) in e.iter_mut().zip(&planes) {
                    *x = p[j];
                }
            });
        return (Word::Ext(out), layout + start.elapsed());
    }
    let branches: Vec<_> = input
        .par_chunks(input.len() / arity)
        .map(|msg| base_kernel::encode(pp, layer, msg, true))
        .collect();
    let start = Instant::now();
    let mut out = vec![0; pp.native(layer) * arity * EXT_DEGREE];
    out.par_chunks_mut(EXT_DEGREE * arity)
        .enumerate()
        .for_each(|(j, leaf)| {
            for (e, b) in leaf.chunks_exact_mut(EXT_DEGREE).zip(&branches) {
                e.copy_from_slice(&b[j].0);
            }
        });
    (Word::Ext(out), start.elapsed())
}

pub fn leaves_batch<const C: u64>(
    pp: &Params<C>,
    layer: usize,
    word: &Word,
    start: usize,
    count: usize,
    kernel: Kernel,
    push: impl FnMut(usize, &[Base]),
) {
    if let Word::Base(base) = word {
        sparse_leaves::<C, 16>(pp, layer, base, start..start + count, kernel, push);
        return;
    }
    let Word::Ext(ext) = word else { unreachable!() };
    if pp.profile.arity(layer) == 4 {
        sparse_leaves::<C, { 4 * EXT_DEGREE }>(pp, layer, ext, start..start + count, kernel, push);
    } else {
        sparse_leaves::<C, { 16 * EXT_DEGREE }>(pp, layer, ext, start..start + count, kernel, push);
    }
}

fn sparse_leaves<const C: u64, const N: usize>(
    pp: &Params<C>,
    layer: usize,
    ext: &[Base],
    range: std::ops::Range<usize>,
    kernel: Kernel,
    mut push: impl FnMut(usize, &[Base]),
) {
    let (start, end) = (range.start, range.end);
    let native = pp.native(layer);
    for j in start..end.min(native) {
        push(j, &ext[j * N..(j + 1) * N]);
    }
    let degree = pp.degree(layer);
    // 1,024 graph rows per batch independent of the Merkle subtree height.
    let mut graph = Vec::with_capacity(1024);
    for begin in (start.max(native)..end).step_by(1024) {
        let stop = (begin + 1024).min(end);
        graph.clear();
        graph.extend((begin..stop).map(|j| pp.edges(layer, j - native)));
        for (k, edges) in graph.iter().enumerate() {
            #[cfg(target_arch = "x86_64")]
            if let Some(next) = graph.get(k + 1) {
                for &(j, _) in &next[..degree] {
                    let row = &ext[j * N..(j + 1) * N];
                    for offset in (0..N).step_by(8) {
                        unsafe {
                            std::arch::x86_64::_mm_prefetch::<{ std::arch::x86_64::_MM_HINT_T0 }>(
                                row.as_ptr().add(offset).cast(),
                            )
                        };
                    }
                }
            }
            let edges = edges[..degree].iter().map(|&(j, a)| (j * N, a));
            let mut scaled = [(0, 0); crate::params::MAX_WEIGHT];
            scaled[..degree]
                .iter_mut()
                .zip(edges)
                .for_each(|(o, x)| *o = x);
            let mut row = [0; N];
            kernel.row::<C, N>(&mut row, ext, &scaled[..degree]);
            push(begin + k, &row);
        }
    }
}

pub fn fold_leaf<const C: u64>(row: &[Base], beta: &[E]) -> E {
    if row.len() == beta.len() {
        row.iter()
            .zip(beta)
            .fold(E::ZERO, |s, (&a, &b)| s.add::<C>(b.scale::<C>(a)))
    } else {
        row.chunks_exact(EXT_DEGREE)
            .zip(beta)
            .fold(E::ZERO, |s, (a, &b)| {
                s.add::<C>(b.mul::<C>(E(a.try_into().unwrap())))
            })
    }
}

pub fn refresh<const C: u64>(pp: &Params<C>, layer: usize, old: &Word, beta: &[E]) -> Word {
    let arity = pp.profile.arity(layer);
    if let base_kernel::Plan::BasefoldQa(plan) = &pp.transform {
        return plan.refresh::<C>(old, beta, arity, pp.native(layer));
    }
    let width = EXT_DEGREE * arity;
    let old_width = pp.profile.leaf_words(layer - 1);
    let hinv = pp.inverse_mixing(arity);
    let mut next = vec![0; pp.native(layer) * width];
    const BATCH: usize = 256;
    next.par_chunks_mut(width * BATCH)
        .enumerate()
        .for_each(|(block, out)| {
            let mut d: Vec<_> = (0..out.len() / width)
                .map(|i| pp.diagonals(layer - 1, block * BATCH + i))
                .collect();
            // Montgomery's batch trick, with nonzero inputs from Setup.
            let mut prefixes = Vec::with_capacity(d.len() * 16);
            let mut accum = 1;
            for ds in &d {
                for &x in ds {
                    prefixes.push(accum);
                    accum = mul::<C>(accum, x);
                }
            }
            accum = pow::<C>(accum, modulus::<C>() - 2);
            for (x, prev) in d.iter_mut().flatten().rev().zip(prefixes.into_iter().rev()) {
                let inv = mul::<C>(accum, prev);
                accum = mul::<C>(accum, *x);
                *x = inv;
            }
            for (i, (out, d)) in out.chunks_exact_mut(width).zip(d).enumerate() {
                let k = block * BATCH + i;
                let mut mixed = [E::ZERO; 16];
                for (b, v) in mixed[..arity].iter_mut().enumerate() {
                    *v = match old {
                        Word::Base(v) => fold_leaf::<C>(&v[(k * arity + b) * 16..][..16], beta),
                        Word::Ext(v) => {
                            fold_leaf::<C>(&v[(k * arity + b) * old_width..][..old_width], beta)
                        }
                    };
                }
                for (a, o) in out.chunks_exact_mut(EXT_DEGREE).enumerate() {
                    let v = mixed[..arity]
                        .iter()
                        .enumerate()
                        .fold(E::ZERO, |s, (b, &x)| s.add::<C>(x.scale::<C>(hinv[b][a])));
                    o.copy_from_slice(&v.scale::<C>(d[a]).0);
                }
            }
        });
    Word::Ext(next)
}

pub fn expand_queries<const C: u64>(
    pp: &Params<C>,
    layer: usize,
    query: &[usize],
    weights: &[E],
) -> Vec<(usize, E)> {
    let n = pp.native(layer);
    let mut rows = Vec::new();
    for (&j, &w) in query.iter().zip(weights) {
        if j < n {
            rows.push((j, w));
        } else {
            let edges = pp.edges(layer, j - n);
            rows.extend(
                edges[..pp.degree(layer)]
                    .iter()
                    .map(|&(k, c)| (k, w.scale::<C>(c))),
            );
        }
    }
    rows
}

// Apply the transpose of the native generator to weighted query rows.
// A branch shares its parents' coordinates, so only occupied rows descend.
pub fn adjoint<const C: u64>(
    pp: &Params<C>,
    layer: usize,
    mut rows: Vec<(usize, E)>,
    kernel: Kernel,
) -> Vec<E> {
    if !pp.config.base.is_hfc() {
        return base_kernel::transpose(pp, layer, &rows);
    }
    rows.sort_unstable_by_key(|r| r.0);
    let mut merged: Vec<(usize, E)> = Vec::new();
    for (j, w) in rows {
        if let Some((k, v)) = merged.last_mut()
            && j == *k
        {
            *v = v.add::<C>(w);
        } else {
            merged.push((j, w));
        }
    }
    let mut out = vec![E::ZERO; pp.native(layer) / 2];
    adjoint_into(pp, layer, &merged, kernel, &mut out);
    out
}

fn adjoint_into<const C: u64>(
    pp: &Params<C>,
    layer: usize,
    rows: &[(usize, E)],
    kernel: Kernel,
    out: &mut [E],
) {
    if out.len() == 256 {
        let mut parity = [[0; 256]; EXT_DEGREE];
        for &(j, w) in rows {
            if j < 256 {
                out[j] = w;
            } else {
                for (p, x) in parity.iter_mut().zip(w.0) {
                    p[j - 256] = x;
                }
            }
        }
        if rows.last().is_some_and(|r| r.0 >= 256) {
            for (v, r) in out.iter_mut().zip(pp.rt.iter()) {
                *v = v.add::<C>(kernel.dot3::<C>(&parity, r));
            }
        }
        return;
    }
    let arity = pp.profile.arity(layer + 1);
    let mut next: [Vec<(usize, E)>; 16] = std::array::from_fn(|_| Vec::with_capacity(rows.len()));
    for entries in rows.chunk_by(|a, b| a.0 / arity == b.0 / arity) {
        let k = entries[0].0 / arity;
        let d = pp.diagonals(layer, k);
        for (a, buf) in next[..arity].iter_mut().enumerate() {
            let mut w = E::ZERO;
            for &(j, c) in entries {
                w = w.add::<C>(c.scale::<C>(pp.h[a][j % arity]));
            }
            buf.push((k, w.scale::<C>(d[a])));
        }
    }
    let len = out.len() / arity;
    let work =
        |(out, rows): (&mut [E], Vec<(usize, E)>)| adjoint_into(pp, layer + 1, &rows, kernel, out);
    if out.len() >= 65536 {
        out.par_chunks_mut(len)
            .zip(next.into_par_iter().take(arity))
            .for_each(work);
    } else {
        out.chunks_mut(len).zip(next).for_each(work);
    }
}

const CACHE_SIZE: usize = 4096;
struct Cache {
    keys: Vec<u32>,
    values: Vec<E>,
}
impl Cache {
    fn new() -> Self {
        Self {
            keys: vec![u32::MAX; CACHE_SIZE],
            values: vec![E::ZERO; CACHE_SIZE],
        }
    }
    fn slot(&self, key: u32) -> usize {
        let start = (key.wrapping_mul(0x9e37_79b9) >> 20) as usize;
        let mut s = start;
        while self.keys[s] != u32::MAX && self.keys[s] != key {
            s = (s + 1) & (CACHE_SIZE - 1);
            if s == start {
                // Experimental query schedules can fill this fixed-size cache.
                break;
            }
        }
        s
    }
}

pub fn encode_tail<const C: u64>(pp: &Params<C>, y: &[E], kernel: Kernel) -> [E; 512] {
    let mut base = [E::ZERO; 512];
    base[..256].copy_from_slice(y);
    if let base_kernel::Plan::HfcQa(spectrum) = &pp.transform {
        let mut parity = y.to_vec();
        base_kernel::qa_parity::<C, E>(spectrum, &mut parity, true);
        base[256..].copy_from_slice(&parity);
        return base;
    }
    let planes = std::array::from_fn(|i| std::array::from_fn(|j| y[j].0[i]));
    for (out, r) in base[256..].iter_mut().zip(pp.r.iter()) {
        *out = kernel.dot3::<C>(&planes, r);
    }
    base
}

pub struct Tail<'a, const C: u64> {
    pp: &'a Params<C>,
    base: [E; 512],
    beta_h: Vec<[[E; 16]; 16]>,
    cache: Vec<Cache>,
    memoized: bool,
}

impl<'a, const C: u64> Tail<'a, C> {
    pub fn new(pp: &'a Params<C>, base: [E; 512], betas: &[Vec<E>]) -> Self {
        let beta_h = betas
            .iter()
            .map(|beta| {
                std::array::from_fn(|b| {
                    std::array::from_fn(|a| {
                        beta.get(a)
                            .copied()
                            .unwrap_or(E::ZERO)
                            .scale::<C>(pp.h[a][b])
                    })
                })
            })
            .collect();
        Self {
            pp,
            base,
            beta_h,
            cache: (0..betas.len()).map(|_| Cache::new()).collect(),
            memoized: true,
        }
    }

    pub fn independent(mut self) -> Self {
        self.memoized = false;
        self.cache.clear();
        self
    }

    fn native(&mut self, i: usize, j: usize) -> E {
        if i == self.beta_h.len() {
            return self.base[j];
        }
        let slot = self.memoized.then(|| self.cache[i].slot(j as u32));
        if let Some(slot) = slot
            && self.cache[i].keys[slot] == j as u32
        {
            return self.cache[i].values[slot];
        }
        let arity = self.pp.profile.arity(i + 1);
        let d = self.pp.diagonals(i, j / arity);
        let f = self.beta_h[i][j % arity][..arity]
            .iter()
            .zip(d)
            .fold(E::ZERO, |s, (&x, c)| s.add::<C>(x.scale::<C>(c)));
        let val = f.mul::<C>(self.native(i + 1, j / arity));
        if let Some(slot) = slot {
            self.cache[i].keys[slot] = j as u32;
            self.cache[i].values[slot] = val;
        }
        val
    }
    pub fn query(&mut self, i: usize, j: usize) -> E {
        let n = self.pp.profile.native(i);
        if j < n {
            return self.native(i, j);
        }
        let edges = self.pp.edges(i, j - n);
        edges[..self.pp.degree(i)]
            .iter()
            .fold(E::ZERO, |s, &(j, c)| {
                s.add::<C>(self.native(i, j).scale::<C>(c))
            })
    }
}
