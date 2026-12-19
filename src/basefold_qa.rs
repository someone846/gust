//! BaseFold's evaluation-basis butterflies above a 64-symbol Walsh QA bottom.
use crate::{
    E,
    base_kernel::{Symbol, qa_parity},
    code::{Word, fold_leaf},
    field::*,
    params::hash_domain,
};
use rayon::prelude::*;
use std::sync::OnceLock;

const BOTTOM_K: usize = 64;
const FIRST_BUTTERFLY: usize = (2 * BOTTOM_K).ilog2() as usize;

pub(crate) struct Plan {
    seed: [u8; 32],
    spectrum: [Base; BOTTOM_K],
    twiddles: Box<[OnceLock<Vec<Base>>]>,
}

impl Plan {
    pub fn new<const C: u64>(seed: [u8; 32], levels: usize) -> Self {
        let mut hash = hash_domain::<C>(31);
        hash.update(&seed);
        let mut xof = Xof::new(hash.finalize_xof());
        let scale = pow::<C>(BOTTOM_K as Base, modulus::<C>() - 2);
        let spectrum = std::array::from_fn(|_| mul::<C>(sample::<C>(&mut xof, true), scale));
        let twiddles = (0..levels).map(|_| OnceLock::new()).collect();
        Self {
            seed,
            spectrum,
            twiddles,
        }
    }

    pub fn bytes(&self) -> usize {
        (BOTTOM_K
            + self
                .twiddles
                .iter()
                .filter_map(OnceLock::get)
                .map(Vec::capacity)
                .sum::<usize>())
            * BASE_BYTES
    }

    pub fn prepare_encoder<const C: u64>(&self) {
        for level in FIRST_BUTTERFLY..self.twiddles.len() {
            self.weights::<C>(level, true);
        }
    }

    fn derive_twiddle<const C: u64>(&self, level: usize, position: usize) -> Base {
        let mut hash = hash_domain::<C>(32);
        hash.update(&self.seed)
            .update(&[level as u8])
            .update(&(position as u64).to_le_bytes());
        sample::<C>(&mut Xof::new(hash.finalize_xof()), true)
    }

    fn twiddle<const C: u64>(&self, level: usize, position: usize) -> Base {
        self.twiddles[level].get().map_or_else(
            || self.derive_twiddle::<C>(level, position),
            |table| table[position],
        )
    }

    fn weights<const C: u64>(&self, level: usize, parallel: bool) -> &[Base] {
        self.twiddles[level].get_or_init(|| {
            let indices = 0..1 << level;
            let sample = |position| self.derive_twiddle::<C>(level, position);
            if parallel && indices.len() >= 32768 {
                indices
                    .into_par_iter()
                    .with_min_len(4096)
                    .map(sample)
                    .collect()
            } else {
                indices.map(sample).collect()
            }
        })
    }

    pub fn encode<const C: u64, T: Symbol<C>>(&self, input: &[T], parallel: bool) -> Vec<T> {
        let mut word = vec![T::ZERO; 2 * input.len()];
        let bottom = |(dest, source): (&mut [T], &[T])| {
            let (msg, parity) = dest.split_at_mut(BOTTOM_K);
            msg.copy_from_slice(source);
            parity.copy_from_slice(source);
            qa_parity::<C, T>(&self.spectrum, parity, false);
        };
        if parallel && input.len() >= 32768 {
            word.par_chunks_exact_mut(2 * BOTTOM_K)
                .zip(input.par_chunks_exact(BOTTOM_K))
                .with_min_len(32)
                .for_each(bottom);
        } else {
            word.chunks_exact_mut(2 * BOTTOM_K)
                .zip(input.chunks_exact(BOTTOM_K))
                .for_each(bottom);
        }
        for level in FIRST_BUTTERFLY..word.len().ilog2() as usize {
            mix::<C, T, false>(&mut word, self.weights::<C>(level, parallel), parallel);
        }
        word
    }

    pub fn transpose<const C: u64>(&self, mut input: Vec<E>) -> Vec<E> {
        for level in (FIRST_BUTTERFLY..input.len().ilog2() as usize).rev() {
            mix::<C, E, true>(&mut input, self.weights::<C>(level, true), true);
        }
        let mut result = vec![E::ZERO; input.len() / 2];
        result
            .par_chunks_exact_mut(BOTTOM_K)
            .zip(input.par_chunks_exact_mut(2 * BOTTOM_K))
            .with_min_len(32)
            .for_each(|(dest, word)| {
                let (msg, parity) = word.split_at_mut(BOTTOM_K);
                qa_parity::<C, E>(&self.spectrum, parity, false);
                for ((out, &a), &b) in dest.iter_mut().zip(msg.iter()).zip(parity.iter()) {
                    *out = a.add::<C>(b);
                }
            });
        result
    }

    fn output_twiddle<const C: u64>(&self, half: usize, coordinate: usize) -> Base {
        let t = self.twiddle::<C>(half.ilog2() as usize, coordinate & (half - 1));
        if coordinate & half == 0 {
            t
        } else {
            add::<C>(t, t)
        }
    }

    pub fn column_factors<const C: u64>(
        &self,
        child_length: usize,
        arity: usize,
        coordinate: usize,
    ) -> (usize, [Base; 16]) {
        let mut factors = [0; 16];
        factors[0] = 1;
        for level in 0..arity.ilog2() {
            let half = 1 << level;
            let t = self.output_twiddle::<C>(child_length * half, coordinate);
            for j in 0..half {
                factors[half + j] = mul::<C>(factors[j], t);
            }
        }
        (coordinate & (child_length - 1), factors)
    }

    // Fold the existing leaf lanes, then recover the child encodings by
    // applying (x, y) -> (2x - y, (y - x)/t) to their native coordinates.
    pub fn refresh<const C: u64>(
        &self,
        old: &Word,
        beta: &[E],
        arity: usize,
        child_length: usize,
    ) -> Word {
        let (source, old_width) = match old {
            Word::Base(word) => (word, beta.len()),
            Word::Ext(word) => (word, beta.len() * EXT_DEGREE),
        };
        let levels: Vec<_> = (0..arity.ilog2())
            .rev()
            .map(|level| self.weights::<C>(child_length.ilog2() as usize + level as usize, true))
            .collect();
        let width = arity * EXT_DEGREE;
        let batch = 128;
        let mut result = vec![0; child_length * width];
        result
            .par_chunks_exact_mut(width * batch)
            .enumerate()
            .for_each_init(
                || {
                    (
                        Vec::with_capacity(batch * (arity - 1)),
                        Vec::with_capacity(batch * (arity - 1)),
                    )
                },
                |(inverses, prefixes), (block, output)| {
                    let start = block * batch;
                    inverses.clear();
                    for coordinate in start..start + batch {
                        for (level, table) in levels.iter().enumerate() {
                            let half = arity >> (level + 1);
                            inverses
                                .extend((0..half).map(|j| table[j * child_length + coordinate]));
                        }
                    }
                    batch_invert::<C>(inverses, prefixes);
                    let mut inverses = inverses.iter();
                    for (j, row) in output.chunks_exact_mut(width).enumerate() {
                        let coordinate = start + j;
                        let mut group = [E::ZERO; 16];
                        for (lane, value) in group[..arity].iter_mut().enumerate() {
                            let start = (coordinate + lane * child_length) * old_width;
                            *value = fold_leaf::<C>(&source[start..start + old_width], beta);
                        }
                        for level in 0..levels.len() {
                            let half = arity >> (level + 1);
                            for index in 0..half {
                                let inverse = *inverses.next().unwrap();
                                for chunk in group[..arity].chunks_exact_mut(2 * half) {
                                    let x = chunk[index];
                                    let delta = chunk[half + index].sub::<C>(x);
                                    chunk[index] = x.sub::<C>(delta);
                                    chunk[half + index] = delta.scale::<C>(inverse);
                                }
                            }
                        }
                        for (value, lane) in group.iter().zip(row.chunks_exact_mut(EXT_DEGREE)) {
                            lane.copy_from_slice(&value.0);
                        }
                    }
                },
            );
        Word::Ext(result)
    }

    // A queried symbol descends to one terminal coordinate. Each group
    // of binary steps contracts the corresponding high-bit folding weight.
    pub fn lifted_coordinate<const C: u64>(
        &self,
        terminal: &[E],
        betas: &[Vec<E>],
        mut length: usize,
        coordinate: usize,
    ) -> E {
        let mut scale = E::ONE;
        for beta in betas {
            let mut weights = [E::ZERO; 16];
            weights[..beta.len()].copy_from_slice(beta);
            let mut width = beta.len();
            while width > 1 {
                width /= 2;
                length /= 2;
                let t = self.output_twiddle::<C>(length, coordinate);
                for j in 0..width {
                    weights[j] = weights[j].add::<C>(weights[j + width].scale::<C>(t));
                }
            }
            scale = scale.mul::<C>(weights[0]);
        }
        debug_assert_eq!(length, terminal.len());
        scale.mul::<C>(terminal[coordinate & (length - 1)])
    }
}

fn batch_invert<const C: u64>(values: &mut [Base], prefixes: &mut Vec<Base>) {
    prefixes.clear();
    let mut product = 1;
    for &value in values.iter() {
        prefixes.push(product);
        product = mul::<C>(product, value);
    }
    let mut product_inverse = pow::<C>(product, modulus::<C>() - 2);
    for (value, &prefix) in values.iter_mut().zip(prefixes.iter()).rev() {
        let inverse = mul::<C>(product_inverse, prefix);
        product_inverse = mul::<C>(product_inverse, *value);
        *value = inverse;
    }
}

fn mix<const C: u64, T: Symbol<C>, const TRANSPOSE: bool>(
    values: &mut [T],
    twiddles: &[Base],
    parallel: bool,
) {
    let half = twiddles.len();
    let butterfly = |lo: &mut [T], hi: &mut [T], twiddles: &[Base]| {
        for ((left, right), &t) in lo.iter_mut().zip(hi).zip(twiddles) {
            if TRANSPOSE {
                let sum = left.plus(*right);
                *right = sum.plus(*right).times(t);
                *left = sum;
            } else {
                let y = right.times(t);
                *left = left.plus(y);
                *right = left.plus(y);
            }
        }
    };
    let block = |values: &mut [T]| {
        let (lo, hi) = values.split_at_mut(half);
        if parallel && half >= 16384 {
            lo.par_chunks_mut(4096)
                .zip(hi.par_chunks_mut(4096))
                .zip(twiddles.par_chunks(4096))
                .for_each(|((lo, hi), t)| butterfly(lo, hi, t));
        } else {
            butterfly(lo, hi, twiddles);
        }
    };
    if parallel && values.len() >= 32768 {
        values
            .par_chunks_exact_mut(2 * half)
            .with_min_len((4096 / half).max(1))
            .for_each(block);
    } else {
        values.chunks_exact_mut(2 * half).for_each(block);
    }
}

#[cfg(all(test, feature = "m127"))]
mod tests {
    use super::*;
    use crate::base_kernel::lift;
    use crate::{
        BaseCode, CodeConfig, Expansion, InflationSchedule, Metrics, Options, Params, Profile,
        commit, open, open_rank_one, verify,
    };

    #[test]
    fn basefold_qa_butterflies_transpose_and_sparse_evaluation_agree() {
        let plan = Plan::new::<M127>([27; 32], 12);
        let low: Vec<_> = (0..64).map(|i| E([i + 1, 3 * i + 7])).collect();
        let high: Vec<_> = (0..64).map(|i| E([5 * i + 2, i + 11])).collect();
        let a = plan.encode::<M127, E>(&low, false);
        let b = plan.encode::<M127, E>(&high, false);
        let mixed = plan.encode::<M127, E>(&[low.clone(), high].concat(), false);
        for j in 0..a.len() {
            let y = b[j].scale::<M127>(plan.twiddle::<M127>(7, j));
            assert_eq!(mixed[j], a[j].add::<M127>(y));
            assert_eq!(mixed[128 + j], mixed[j].add::<M127>(y));
        }

        let betas = vec![
            (0..4).map(|i| E([i + 2, 2 * i + 1])).collect(),
            (0..2).map(|i| E([i + 5, 3 * i + 7])).collect(),
        ];
        let input = lift::<M127>(&low, &betas);
        let dense = plan.encode::<M127, E>(&input, false);
        for (j, &expected) in dense.iter().enumerate() {
            assert_eq!(
                plan.lifted_coordinate::<M127>(&a, &betas, dense.len(), j),
                expected
            );
        }
        let weights: Vec<_> = (0..dense.len()).map(|i| E([i as Base + 3, 2])).collect();
        let dot = |a: &[E], b: &[E]| {
            a.iter()
                .zip(b)
                .fold(E::ZERO, |acc, (&a, &b)| acc.add::<M127>(a.mul::<M127>(b)))
        };
        assert_eq!(
            dot(&dense, &weights),
            dot(&input, &plan.transpose::<M127>(weights)),
        );
    }

    #[test]
    fn local_refresh_and_factored_claims_preserve_the_opening() {
        let pool = rayon::ThreadPoolBuilder::new()
            .num_threads(4)
            .build()
            .unwrap();
        pool.install(|| {
            let profile = Profile { bits: 18, pow: 0 };
            let config = CodeConfig {
                base: BaseCode::BasefoldQa,
                expansion: Expansion::DistinctSparse,
                queries: [32, 24, 20, 0, 0, 0],
            };
            let schedule = InflationSchedule {
                factors: [1, 4, 4, 1, 1, 1],
                weights: [0, 8, 8, 0, 0, 0],
            };
            let pp = Params::<M127>::setup_with_schedule(profile, [19; 32], config, Some(schedule))
                .unwrap();
            let message: Vec<_> = (0..1 << profile.bits)
                .map(|i| Base::from(i as u64) + (1 << 90))
                .collect();
            let point: Vec<_> = (0..profile.bits)
                .map(|i| E([Base::from(i) + 5, Base::from(i) + 7]))
                .collect();
            let mut reference = None;
            for (reencode, rank_one) in [(true, false), (false, false), (true, true), (false, true)]
            {
                let mut metrics = Metrics::default();
                let options = Options {
                    reencode,
                    ..Options::default()
                };
                let (commitment, state) =
                    commit(&pp, message.clone(), options, &mut metrics).unwrap();
                let proof = if rank_one {
                    open_rank_one(&pp, state, &point, &mut metrics)
                } else {
                    open(&pp, state, &point, &mut metrics)
                }
                .unwrap();
                let bytes = proof.to_bytes();
                verify(&pp, &commitment, &point, proof.value, &bytes).unwrap();
                assert_eq!(reference.get_or_insert_with(|| bytes.clone()), &bytes);
            }
        });
    }
}
