//! Historical RS evaluations in the existing high-bit coefficient layout.
use crate::base_kernel::{RightExtensionMetrics, dft, powers, rs_fold, rs_root};
use crate::field::{Base, mul, sub};
use crate::{E, Params, pcs::VerifyClock, simd::Kernel};

#[derive(Clone, Copy, PartialEq, Eq)]
pub(crate) enum Mode {
    Lookup,
    Coset,
    Batched,
}

/// Resolve natural-order subgroup points with at most four small tables.
struct Domain {
    length: usize,
    digits: Vec<Vec<Base>>,
}

impl Domain {
    fn new<const C: u64>(length: usize) -> Self {
        let bits = length.ilog2();
        let digits = (0..bits)
            .step_by(8)
            .map(|shift| powers::<C>(rs_root::<C>(length >> shift), 1 << (bits - shift).min(8)))
            .collect();
        Self { length, digits }
    }

    fn point<const C: u64>(&self, length: usize, index: usize) -> Base {
        let mut index = (index & (length - 1)) * (self.length / length);
        let mut out = self.digits[0][index & 255];
        index >>= 8;
        for digit in &self.digits[1..] {
            if index == 0 {
                break;
            }
            out = mul::<C>(out, digit[index & 255]);
            index >>= 8;
        }
        out
    }
}

pub(crate) struct Evaluator<'a, const C: u64> {
    tail: &'a [E],
    betas: &'a [Vec<E>],
    alphas: &'a [Vec<E>],
    kernel: Kernel,
    mode: Mode,
    domain: Domain,
    fft_roots: Vec<Base>,
}

impl<'a, const C: u64> Evaluator<'a, C> {
    pub(crate) fn new(
        pp: &Params<C>,
        tail: &'a [E],
        betas: &'a [Vec<E>],
        alphas: &'a [Vec<E>],
        kernel: Kernel,
        mode: Mode,
    ) -> Self {
        let max_length = (0..pp.profile.rounds())
            .map(|i| pp.native(i))
            .max()
            .unwrap();
        Self {
            tail,
            betas,
            alphas,
            kernel,
            mode,
            domain: Domain::new::<C>(max_length),
            fft_roots: powers::<C>(rs_root::<C>(tail.len()), tail.len() / 2),
        }
    }

    pub(crate) fn evaluate(
        &self,
        layer: usize,
        n: usize,
        coordinates: &[usize],
        metrics: &mut RightExtensionMetrics,
    ) -> Vec<E> {
        if coordinates.is_empty() {
            return Vec::new();
        }

        let start = VerifyClock::now();
        let size = self.tail.len();
        let cosets = n / size;
        let residue = |slot: usize| coordinates[slot] & (cosets - 1);
        let mut slots: Vec<_> = (0..coordinates.len()).collect();
        slots.sort_unstable_by_key(|&slot| residue(slot));
        let mut values = vec![E::ZERO; slots.len()];
        let mut sparse_slots = Vec::new();
        let mut sparse_points = Vec::new();

        // A dense coset uses one twisted FFT. Sparse points from different
        // cosets share SIMD batches, including when their own coset has one point.
        for group in slots.chunk_by(|&a, &b| residue(a) == residue(b)) {
            metrics.terminal_cosets += 1;
            if group.len() >= 24 || (group.len() >= 12 && matches!(self.kernel, Kernel::Scalar)) {
                let x = self.domain.point::<C>(n, residue(group[0]));
                let twisted;
                let coefficients = if x == 1 {
                    self.tail
                } else {
                    let mut power = 1;
                    twisted = self
                        .tail
                        .iter()
                        .map(|&coefficient| {
                            let value = coefficient.scale::<C>(power);
                            power = mul::<C>(power, x);
                            value
                        })
                        .collect::<Vec<_>>();
                    &twisted
                };
                let codeword = dft::<C, E>(&self.fft_roots, coefficients, size, false);
                for &slot in group {
                    values[slot] = codeword[coordinates[slot] / cosets];
                }
                metrics.fft_cosets += 1;
            } else {
                for &slot in group {
                    sparse_slots.push(slot);
                    sparse_points.push(self.domain.point::<C>(n, coordinates[slot]));
                }
            }
        }
        metrics.sparse_points = sparse_points.len();
        let sparse_values = self
            .kernel
            .evaluate_polynomial::<C>(self.tail, &sparse_points);
        for (slot, value) in sparse_slots.into_iter().zip(sparse_values) {
            values[slot] = value;
        }
        metrics.terminal_evaluate = start.elapsed();

        let start = VerifyClock::now();
        let betas = &self.betas[layer..];
        if !betas.is_empty() {
            if self.mode == Mode::Lookup {
                for (&index, value) in coordinates.iter().zip(&mut values) {
                    *value = rs_fold::<C>(*value, betas, self.domain.point::<C>(cosets, index));
                }
            } else {
                // For j = r + b * cosets, x_j^size is identical for all b.
                // Every historical folding factor depends only on x_j^size.
                let table = (self.mode == Mode::Batched).then(|| self.factor_tables(layer, cosets));
                for group in slots.chunk_by(|&a, &b| residue(a) == residue(b)) {
                    let index = residue(group[0]);
                    let factor = if let Some(table) = &table {
                        self.factor_at(layer, index, cosets, table)
                    } else {
                        rs_fold::<C>(E::ONE, betas, self.domain.point::<C>(cosets, index))
                    };
                    for &slot in group {
                        values[slot] = values[slot].mul::<C>(factor);
                    }
                    metrics.shared_factor_cosets += 1;
                }
            }
        }
        metrics.fold_factors = start.elapsed();
        values
    }

    fn factor_tables(&self, layer: usize, mut period: usize) -> Vec<Vec<E>> {
        self.betas[layer..]
            .iter()
            .rev()
            .map(|beta| {
                let table = if period <= 512 {
                    let roots = powers::<C>(rs_root::<C>(period), period / 2);
                    dft::<C, E>(&roots, beta, period, false)
                } else {
                    Vec::new()
                };
                period /= beta.len();
                table
            })
            .collect()
    }

    fn factor_at(&self, layer: usize, index: usize, mut period: usize, tables: &[Vec<E>]) -> E {
        let mut factor = E::ONE;
        for (alphas, table) in self.alphas[layer..].iter().rev().zip(tables) {
            let r = index & (period - 1);
            let value = if let Some(&value) = table.get(r) {
                value
            } else {
                // The transcript folds the high bit first. The last challenge
                // therefore contributes the monomial of degree one.
                let mut x = self.domain.point::<C>(period, r);
                let mut value = E::ONE;
                for &alpha in alphas.iter().rev() {
                    value = value.mul::<C>(E::ONE.add::<C>(alpha.scale::<C>(sub::<C>(x, 1))));
                    x = mul::<C>(x, x);
                }
                value
            };
            factor = factor.mul::<C>(value);
            period >>= alphas.len();
        }
        factor
    }
}
