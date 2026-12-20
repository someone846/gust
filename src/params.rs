use crate::{Result, field::*};
use blake3::Hasher;
use rayon::prelude::*;
use std::sync::{Arc, OnceLock, atomic::AtomicBool};

type BottomMatrix = Arc<[[Base; 256]]>;
static RS_BOTTOM: OnceLock<(BottomMatrix, BottomMatrix)> = OnceLock::new();

pub const ID: &[u8; 17] = b"HyperShift/PCS/v1";
pub const SEED: [u8; 32] = [
    0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25,
    26, 27, 28, 29, 30, 31,
];

pub fn prefix<const C: u64>(tag: u8) -> [u8; 19] {
    let mut out = [0; 19];
    out[..17].copy_from_slice(ID);
    out[17..].copy_from_slice(&[
        if cfg!(feature = "m127") {
            3
        } else if C == P64 {
            1
        } else {
            2
        },
        tag,
    ]);
    out
}

pub fn hash_domain<const C: u64>(tag: u8) -> Hasher {
    let mut h = Hasher::new();
    h.update(&prefix::<C>(tag));
    h
}

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub struct Profile {
    pub bits: u8,
    pub pow: u8,
}

impl Profile {
    pub fn rounds(self) -> usize {
        (self.bits as usize - 8).div_ceil(4)
    }
    pub fn folds_through(self, layer: usize) -> usize {
        (4 * (layer + 1)).min(self.bits as usize - 8)
    }
    pub fn fold_range(self, layer: usize) -> std::ops::Range<usize> {
        4 * layer..self.folds_through(layer)
    }
    pub fn arity(self, layer: usize) -> usize {
        1 << self.fold_range(layer).len()
    }
    pub fn leaf_words(self, layer: usize) -> usize {
        self.arity(layer) * if layer == 0 { 1 } else { EXT_DEGREE }
    }
    pub fn native(self, layer: usize) -> usize {
        1 << (self.bits as usize + 1 - self.folds_through(layer))
    }
    pub fn factor(self, layer: usize) -> usize {
        [1, 16, 128, 512, 1024, 1024][layer]
    }
    pub fn degree(self, layer: usize) -> usize {
        [0, 12, 12, 16, 16, 16][layer]
    }
    pub fn leaves(self, layer: usize) -> usize {
        self.native(layer) * self.factor(layer)
    }
    pub fn queries(self, layer: usize) -> usize {
        let first = if self.bits == 26 { 184 } else { 180 };
        [first, 39, 25, 19, 17, 17][layer]
    }
}

pub(crate) const MAX_WEIGHT: usize = 32;
pub type Edges = [(usize, Base); MAX_WEIGHT];

/// One factor and sparse-column weight per authenticated oracle, starting at the root.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct InflationSchedule {
    pub factors: [u16; 6],
    pub weights: [u8; 6],
}

impl InflationSchedule {
    pub(crate) fn encode(self, slots: usize) -> Vec<u8> {
        let mut bytes = Vec::with_capacity(3 * slots);
        for factor in &self.factors[..slots] {
            bytes.extend(factor.to_le_bytes());
        }
        bytes.extend(&self.weights[..slots]);
        bytes
    }

    pub(crate) fn decode(bytes: &[u8], slots: usize) -> Self {
        let mut schedule = Self {
            factors: [1; 6],
            weights: [0; 6],
        };
        for (factor, bytes) in schedule
            .factors
            .iter_mut()
            .zip(bytes[..2 * slots].chunks_exact(2))
        {
            *factor = u16::from_le_bytes(bytes.try_into().unwrap());
        }
        schedule.weights[..slots].copy_from_slice(&bytes[2 * slots..]);
        schedule
    }

    fn valid(self, rounds: usize) -> bool {
        self.factors[0] <= 2
            && self.factors.into_iter().zip(self.weights).enumerate().all(
                |(i, (factor, weight))| {
                    factor.is_power_of_two()
                        && factor <= 1024
                        && ((factor == 1 && weight == 0)
                            || (factor > 1
                                && i < rounds
                                && (1..=MAX_WEIGHT as u8).contains(&weight)))
                },
            )
    }
}

#[derive(Clone, Copy, Debug, Default, PartialEq, Eq, clap::ValueEnum)]
#[repr(u8)]
pub enum BaseCode {
    #[default]
    Hfc,
    Rs,
    Qa,
    HfcRs,
    BasefoldQa = 4,
    /// HFC with a Walsh QA bottom code over the M127 base field.
    HfcQa = 5,
}

impl BaseCode {
    pub fn is_hfc(self) -> bool {
        matches!(self, Self::Hfc | Self::HfcRs | Self::HfcQa)
    }

    pub fn has_local_mixing(self) -> bool {
        self.is_hfc() || self == Self::BasefoldQa
    }
}

#[derive(Clone, Copy, Debug, Default, PartialEq, Eq, clap::ValueEnum)]
#[repr(u8)]
pub enum Expansion {
    #[default]
    Sparse,
    Fixed,
    DirectRs,
    DistinctSparse,
}

#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub struct CodeConfig {
    pub base: BaseCode,
    pub expansion: Expansion,
    // Zero selects the historical count for that round.
    pub queries: [u16; 6],
}

impl CodeConfig {
    pub(crate) fn encode(self, slots: usize) -> Vec<u8> {
        let mut bytes = vec![self.base as u8, self.expansion as u8];
        for count in &self.queries[..slots] {
            bytes.extend(count.to_le_bytes());
        }
        bytes
    }

    pub(crate) fn decode(bytes: &[u8]) -> Result<Self> {
        let base = match bytes[0] {
            0 => BaseCode::Hfc,
            1 => BaseCode::Rs,
            2 => BaseCode::Qa,
            3 => BaseCode::HfcRs,
            4 => BaseCode::HfcQa,
            5 => BaseCode::BasefoldQa,
            _ => return Err("invalid base code"),
        };
        let expansion = match bytes[1] {
            0 => Expansion::Sparse,
            1 => Expansion::Fixed,
            2 => Expansion::DirectRs,
            3 => Expansion::DistinctSparse,
            _ => return Err("invalid expansion"),
        };
        let mut queries = [0; 6];
        for (count, bytes) in queries.iter_mut().zip(bytes[2..].chunks_exact(2)) {
            *count = u16::from_le_bytes(bytes.try_into().unwrap());
        }
        Ok(Self {
            base,
            expansion,
            queries,
        })
    }
}

pub struct Params<const C: u64> {
    pub(crate) profile: Profile,
    pub(crate) seed: [u8; 32],
    pub(crate) r: BottomMatrix,
    pub(crate) rt: BottomMatrix,
    pub(crate) h: [[Base; 16]; 16],
    hinv: [[Base; 16]; 16],
    hinv4: [[Base; 16]; 16],
    pub(crate) config: CodeConfig,
    pub(crate) inflation: Option<InflationSchedule>,
    pub(crate) transform: crate::base_kernel::Plan,
    sparse_tables: Option<Vec<Vec<(usize, Base)>>>,
    verifier_bottom: [OnceLock<Box<[OnceLock<[Base; 16]>]>>; 2],
    pub(crate) verifier_cache_ready: AtomicBool,
}

impl<const C: u64> Params<C> {
    pub fn setup(profile: Profile, seed: [u8; 32]) -> Result<Self> {
        Self::setup_with_code(profile, seed, CodeConfig::default())
    }

    pub fn setup_with_code(profile: Profile, seed: [u8; 32], config: CodeConfig) -> Result<Self> {
        Self::setup_with_schedule(profile, seed, config, None)
    }

    pub fn setup_with_schedule(
        profile: Profile,
        seed: [u8; 32],
        config: CodeConfig,
        inflation: Option<InflationSchedule>,
    ) -> Result<Self> {
        let pp = Self::setup_for_verification(profile, seed, config, inflation)?;
        crate::base_kernel::prepare_encoder(&pp);
        Ok(pp)
    }

    pub(crate) fn setup_for_verification(
        profile: Profile,
        seed: [u8; 32],
        config: CodeConfig,
        inflation: Option<InflationSchedule>,
    ) -> Result<Self> {
        #[cfg(feature = "m127")]
        let supported_field =
            C == M127 && matches!(config.base, BaseCode::Hfc | BaseCode::HfcQa | BaseCode::BasefoldQa);
        #[cfg(not(feature = "m127"))]
        let supported_field = [P64, GOLD].contains(&C) && config.base != BaseCode::BasefoldQa;
        if !supported_field
            || !(12..=30).contains(&profile.bits)
            || !profile.bits.is_multiple_of(2)
            || profile.pow > 24
            || (profile.bits == 30 && inflation.is_none())
        {
            return Err("unsupported profile");
        }
        if !irreducible::<C>() {
            return Err("reducible extension modulus");
        }
        if (matches!(config.base, BaseCode::Rs | BaseCode::HfcRs) && C != GOLD)
            || (config.expansion == Expansion::DirectRs && config.base != BaseCode::Rs)
            || config.queries.iter().any(|&q| q > 8192)
            || config.queries[profile.rounds()..].iter().any(|&q| q != 0)
            || (config.expansion == Expansion::DistinctSparse && inflation.is_none())
            || inflation.is_some_and(|schedule| {
                !matches!(
                    config.expansion,
                    Expansion::Sparse | Expansion::DistinctSparse
                ) || !schedule.valid(profile.rounds())
            })
        {
            return Err("unsupported base code configuration");
        }
        let h = std::array::from_fn(|a| {
            std::array::from_fn(|b| pow::<C>((a + b + 1) as Base, modulus::<C>() - 2))
        });
        let hinv = Self::invert(h, 16)?;
        let hinv4 = if profile.bits % 4 == 2 {
            Self::invert(h, 4)?
        } else {
            hinv
        };
        let (r, rt) = match config.base {
            // This bottom code has fixed evaluation points and is used only in Goldilocks.
            BaseCode::HfcRs => RS_BOTTOM
                .get_or_init(|| {
                    let r = rs_bottom::<GOLD>();
                    let rt = transpose_bottom(&r);
                    (r.into(), rt)
                })
                .clone(),
            BaseCode::Hfc => {
                let r: Vec<_> = (0..256)
                    .map(|j| {
                        let mut xof = Self::derive(&seed, 1, 0, j);
                        std::array::from_fn(|_| sample::<C>(&mut xof, false))
                    })
                    .collect();
                let rt = transpose_bottom(&r);
                (r.into(), rt)
            }
            BaseCode::Rs | BaseCode::Qa | BaseCode::HfcQa | BaseCode::BasefoldQa => {
                (Arc::from([]), Arc::from([]))
            }
        };
        let mut pp = Self {
            profile,
            seed,
            r,
            rt,
            h,
            hinv,
            hinv4,
            config,
            inflation,
            transform: crate::base_kernel::Plan::Hfc,
            sparse_tables: None,
            verifier_bottom: Default::default(),
            verifier_cache_ready: AtomicBool::new(false),
        };
        pp.transform = crate::base_kernel::Plan::new(&pp);
        Ok(pp)
    }

    fn invert(h: [[Base; 16]; 16], n: usize) -> Result<[[Base; 16]; 16]> {
        let mut matrix = h;
        let mut inverse = std::array::from_fn(|a| std::array::from_fn(|b| Base::from(a == b)));
        for k in 0..n {
            let pivot = (k..n)
                .find(|&j| matrix[j][k] != 0)
                .ok_or("singular Cauchy matrix")?;
            matrix.swap(k, pivot);
            inverse.swap(k, pivot);
            let inv = pow::<C>(matrix[k][k], modulus::<C>() - 2);
            for j in 0..n {
                matrix[k][j] = mul::<C>(matrix[k][j], inv);
                inverse[k][j] = mul::<C>(inverse[k][j], inv);
            }
            for i in (0..n).filter(|&i| i != k) {
                let factor = matrix[i][k];
                for j in 0..n {
                    matrix[i][j] = sub::<C>(matrix[i][j], mul::<C>(matrix[k][j], factor));
                    inverse[i][j] = sub::<C>(inverse[i][j], mul::<C>(inverse[k][j], factor));
                }
            }
        }
        Ok(inverse)
    }

    pub(crate) fn inverse_mixing(&self, arity: usize) -> &[[Base; 16]; 16] {
        if arity == 4 { &self.hinv4 } else { &self.hinv }
    }

    pub fn profile(&self) -> Profile {
        self.profile
    }

    pub fn config(&self) -> CodeConfig {
        self.config
    }

    pub fn transform_table_bytes(&self) -> usize {
        self.transform.bytes()
    }

    pub fn materialized_bytes(&self) -> usize {
        std::mem::size_of::<Self>()
            + (self.r.len() + self.rt.len()) * std::mem::size_of::<[Base; 256]>()
            + self.transform.bytes()
            + self.sparse_table_bytes()
            + self.verifier_cache_bytes()
    }

    pub fn verifier_cache_bytes(&self) -> usize {
        self.verifier_bottom
            .iter()
            .filter_map(OnceLock::get)
            .map(|rows| std::mem::size_of_val(rows.as_ref()))
            .sum()
    }

    pub fn sparse_table_bytes(&self) -> usize {
        self.sparse_tables.as_ref().map_or(0, |table| {
            table.capacity() * std::mem::size_of::<Vec<(usize, Base)>>()
                + table
                    .iter()
                    .map(|stage| stage.capacity() * std::mem::size_of::<(usize, Base)>())
                    .sum::<usize>()
        })
    }

    pub fn precompute_sparse_tables(&mut self) {
        if self.sparse_tables.is_some() {
            return;
        }
        self.sparse_tables = Some(
            (0..self.profile.rounds())
                .map(|layer| {
                    let degree = self.degree(layer);
                    if degree == 0 {
                        return Vec::new();
                    }
                    let parity_columns = self.leaves(layer) - self.native(layer);
                    let mut data = vec![(0, 0); degree * parity_columns];
                    data.par_chunks_mut(degree)
                        .enumerate()
                        .for_each(|(column, edges)| {
                            edges.copy_from_slice(&self.derive_edges(layer, column)[..degree]);
                        });
                    data
                })
                .collect(),
        );
    }

    pub fn parameter_descriptor_bytes(&self) -> usize {
        // Domain (modulus), size, PoW setting, and public seed.
        let base = BASE_BYTES + 2 + self.seed.len();
        let slots = self.profile.rounds().max(5);
        match self.inflation {
            Some(_) => base + 2 + 5 * slots,
            None if self.config != CodeConfig::default() => base + 2 + 2 * slots,
            None => base,
        }
    }

    pub fn native(&self, layer: usize) -> usize {
        if self.config.expansion == Expansion::DirectRs {
            self.profile.leaves(layer)
        } else {
            self.profile.native(layer)
        }
    }

    pub fn leaves(&self, layer: usize) -> usize {
        self.native(layer) * self.factor(layer)
    }

    pub fn factor(&self, layer: usize) -> usize {
        if let Some(schedule) = self.inflation {
            return schedule.factors[layer].into();
        }
        if self.config.expansion == Expansion::Sparse {
            self.profile.factor(layer)
        } else {
            1
        }
    }

    pub fn degree(&self, layer: usize) -> usize {
        if let Some(schedule) = self.inflation {
            return schedule.weights[layer].into();
        }
        if self.factor(layer) > 1 {
            self.profile.degree(layer)
        } else {
            0
        }
    }

    pub fn queries(&self, layer: usize) -> usize {
        match self.config.queries[layer] {
            0 => self.profile.queries(layer),
            n => n.into(),
        }
    }

    fn derive(seed: &[u8; 32], tag: u8, layer: usize, row: usize) -> Xof {
        let mut bytes = [0; 60];
        bytes[..19].copy_from_slice(&prefix::<C>(tag));
        bytes[19..51].copy_from_slice(seed);
        bytes[51] = layer as u8;
        bytes[52..].copy_from_slice(&(row as u64).to_le_bytes());
        let mut h = Hasher::new();
        h.update(&bytes);
        Xof::new(h.finalize_xof())
    }

    pub(crate) fn diagonals(&self, layer: usize, row: usize) -> [Base; 16] {
        self.diagonal_prefix(layer, row, 16)
    }

    fn diagonal_prefix(&self, layer: usize, row: usize, arity: usize) -> [Base; 16] {
        let mut xof = Self::derive(&self.seed, 2, layer, row);
        let mut out = [0; 16];
        out[0] = 1;
        out[1..arity].fill_with(|| sample::<C>(&mut xof, true));
        out
    }

    // The two deepest sets of parent coordinates have at most 512 and 8192
    // rows. Keep their seed-derived diagonals across verifications with the same Params.
    pub(crate) fn verifier_diagonals(
        &self,
        layer: usize,
        row: usize,
        arity: usize,
        cache_bottom: bool,
    ) -> [Base; 16] {
        let depth = self.profile.rounds() - layer - 2;
        if !cache_bottom || depth >= self.verifier_bottom.len() {
            return self.diagonal_prefix(layer, row, arity);
        }
        let rows = self.verifier_bottom[depth].get_or_init(|| {
            (0..self.native(layer + 1))
                .map(|_| OnceLock::new())
                .collect()
        });
        *rows[row].get_or_init(|| self.diagonal_prefix(layer, row, arity))
    }

    pub(crate) fn edges(&self, layer: usize, parity_row: usize) -> Edges {
        if let Some(table) = &self.sparse_tables {
            let degree = self.degree(layer);
            let mut edges = [(0, 0); MAX_WEIGHT];
            edges[..degree].copy_from_slice(&table[layer][parity_row * degree..][..degree]);
            return edges;
        }
        self.derive_edges(layer, parity_row)
    }

    fn derive_edges(&self, layer: usize, parity_row: usize) -> Edges {
        let distinct = self.config.expansion == Expansion::DistinctSparse;
        let tag = if distinct { 30 } else { 3 };
        let mut xof = Self::derive(&self.seed, tag, layer, parity_row);
        let mask = self.native(layer) - 1;
        let mut edges = [(0, 0); MAX_WEIGHT];
        for i in 0..self.degree(layer) {
            let mut parent = xof.word() as usize & mask;
            while distinct && edges[..i].iter().any(|&(previous, _)| previous == parent) {
                parent = xof.word() as usize & mask;
            }
            edges[i] = (parent, sample::<C>(&mut xof, false));
        }
        edges
    }
}

fn transpose_bottom(r: &[[Base; 256]]) -> BottomMatrix {
    (0..256).map(|a| std::array::from_fn(|j| r[j][a])).collect()
}

/// Systematic RS on points 0 through 511, with the message given at 0 through 255.
fn rs_bottom<const C: u64>() -> Vec<[Base; 256]> {
    let mut factorial = [1; 512];
    let mut inverse_factorial = [1; 512];
    for i in 1..512 {
        factorial[i] = mul::<C>(factorial[i - 1], i as Base);
    }
    inverse_factorial[511] = pow::<C>(factorial[511], modulus::<C>() - 2);
    for i in (1..512).rev() {
        inverse_factorial[i - 1] = mul::<C>(inverse_factorial[i], i as Base);
    }
    let inverse: [Base; 512] = std::array::from_fn(|i| {
        if i == 0 {
            0
        } else {
            mul::<C>(factorial[i - 1], inverse_factorial[i])
        }
    });
    // The Lagrange denominator at i is (-1)^(255-i) i! (255-i)!.
    let reciprocal_denominator: [Base; 256] = std::array::from_fn(|i| {
        let product = mul::<C>(inverse_factorial[i], inverse_factorial[255 - i]);
        if (255 - i).is_multiple_of(2) {
            product
        } else {
            sub::<C>(0, product)
        }
    });
    (256..512)
        .map(|point| {
            let numerator = mul::<C>(factorial[point], inverse_factorial[point - 256]);
            std::array::from_fn(|i| {
                mul::<C>(
                    numerator,
                    mul::<C>(inverse[point - i], reciprocal_denominator[i]),
                )
            })
        })
        .collect()
}
