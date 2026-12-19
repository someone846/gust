//! Represent generator-column claims in the foldable basis of the current oracle.
use crate::{
    E, Params,
    base_kernel::Plan,
    code::Word,
    field::{EXT_DEGREE, mul},
    scan::Scan,
};
use std::collections::BTreeMap;

struct Column {
    index: usize,
    values: [E; 16],
    weights: [E; 16],
}

#[derive(Default)]
pub(crate) struct ClaimColumns {
    // At stage boundaries each term is a scalar times a native generator column.
    native: BTreeMap<usize, E>,
    columns: Vec<Column>,
}

impl ClaimColumns {
    pub fn prepare<const C: u64>(&mut self, pp: &Params<C>, layer: usize, word: &Word) {
        if self.native.is_empty() {
            return;
        }
        let Word::Ext(values) = word else {
            unreachable!("query claims start after the first fold")
        };
        let arity = pp.profile.arity(layer);
        self.columns.reserve(self.native.len());
        for (coordinate, weight) in std::mem::take(&mut self.native) {
            let (index, factors) = if let Plan::BasefoldQa(plan) = &pp.transform {
                plan.column_factors::<C>(pp.native(layer), arity, coordinate)
            } else {
                let (index, mixed) = (coordinate / arity, coordinate % arity);
                let diagonal = pp.diagonals(layer - 1, index);
                let factors =
                    std::array::from_fn(|lane| mul::<C>(diagonal[lane], pp.h[lane][mixed]));
                (index, factors)
            };
            let mut column = Column {
                index,
                values: [E::ZERO; 16],
                weights: [E::ZERO; 16],
            };
            let start = index * arity * EXT_DEGREE;
            for (lane, value) in values[start..start + arity * EXT_DEGREE]
                .chunks_exact(EXT_DEGREE)
                .enumerate()
            {
                column.values[lane] = E(value.try_into().unwrap());
                column.weights[lane] = weight.scale::<C>(factors[lane]);
            }
            self.columns.push(column);
        }
    }

    // Pair the two halves of the weight factor with the matching oracle lanes.
    pub fn contribute<const C: u64>(&self, half: usize, scan: &mut Scan) {
        for column in &self.columns {
            for j in 0..half {
                let (f0, f1) = (column.values[j], column.values[j + half]);
                let (w0, w1) = (column.weights[j], column.weights[j + half]);
                scan.h0 = scan.h0.add::<C>(f0.mul::<C>(w0));
                scan.h2 = scan.h2.add::<C>(f1.sub::<C>(f0).mul::<C>(w1.sub::<C>(w0)));
            }
        }
    }

    pub fn fold<const C: u64>(&mut self, half: usize, alpha: E, batch: E) {
        for column in &mut self.columns {
            for j in 0..half {
                column.values[j] = column.values[j].at::<C>(column.values[j + half], alpha);
                column.weights[j] = column.weights[j]
                    .at::<C>(column.weights[j + half], alpha)
                    .mul::<C>(batch);
            }
        }
    }

    pub fn switch<const C: u64>(&mut self, rows: Vec<(usize, E)>, previous: E) {
        for column in self.columns.drain(..) {
            let entry = self.native.entry(column.index).or_insert(E::ZERO);
            *entry = entry.add::<C>(column.weights[0].mul::<C>(previous));
        }
        for (j, weight) in rows {
            let entry = self.native.entry(j).or_insert(E::ZERO);
            *entry = entry.add::<C>(weight);
        }
        self.native.retain(|_, weight| *weight != E::ZERO);
    }

    #[cfg(any(test, debug_assertions))]
    pub fn sum<const C: u64>(&self, width: usize) -> E {
        self.columns.iter().fold(E::ZERO, |total, column| {
            (0..width).fold(total, |sum, j| {
                sum.add::<C>(column.values[j].mul::<C>(column.weights[j]))
            })
        })
    }
}
