//! Mersenne127 with quadratic challenge field in the basis 1, i, where i² = −1.
use super::Base;

pub const M127: u64 = 127;
const P: Base = (1 << 127) - 1;

pub const fn modulus<const C: u64>() -> Base {
    P
}

#[inline]
fn reduce(value: Base) -> Base {
    let folded = (value & P) + (value >> 127);
    if folded >= P { folded - P } else { folded }
}

#[inline]
pub fn add<const C: u64>(a: Base, b: Base) -> Base {
    reduce(a + b)
}

#[inline]
pub fn sub<const C: u64>(a: Base, b: Base) -> Base {
    if a >= b { a - b } else { P - (b - a) }
}

// Split the exact product into two limbs and fold bit 127 back into bit 0.
#[inline]
pub fn mul<const C: u64>(a: Base, b: Base) -> Base {
    let mask = u64::MAX as Base;
    let (a0, a1) = (a & mask, a >> 64);
    let (b0, b1) = (b & mask, b >> 64);
    let p00 = a0 * b0;
    let p01 = a0 * b1;
    let p10 = a1 * b0;
    let p11 = a1 * b1;
    let middle = (p00 >> 64) + (p01 & mask) + (p10 & mask);
    let lo = (p00 & mask) | ((middle & mask) << 64);
    let hi = p11 + (p01 >> 64) + (p10 >> 64) + (middle >> 64);
    reduce((lo & P) + ((hi << 1) | (lo >> 127)))
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::{
        BaseCode, CodeConfig, E, Expansion, InflationSchedule, Metrics, Options, Params, Profile,
        commit, open_rank_one, verify,
    };

    #[test]
    fn multiplication_matches_double_and_add() {
        let values = [0, 1, 2, 1 << 64, (1 << 126) + 41, P / 3, P - 2, P - 1];
        for a in values {
            for mut b in values {
                let product = mul::<M127>(a, b);
                let mut expected = 0;
                let mut step = a;
                while b != 0 {
                    if b & 1 != 0 {
                        expected = add::<M127>(expected, step);
                    }
                    step = add::<M127>(step, step);
                    b >>= 1;
                }
                assert_eq!(product, expected);
            }
        }
    }

    #[test]
    fn hfc_quarter_rate_opening_round_trips() {
        let profile = Profile { bits: 14, pow: 0 };
        let schedule = InflationSchedule {
            factors: [2, 4, 1, 1, 1, 1],
            weights: [12, 12, 0, 0, 0, 0],
        };
        let pp = Params::<M127>::setup_with_schedule(
            profile,
            [11; 32],
            Default::default(),
            Some(schedule),
        )
        .unwrap();
        assert_eq!(pp.leaves(0), 4 * (1 << 10));
        let message = (0..1 << profile.bits).map(|i| (1 << 126) + i).collect();
        let point = vec![E([17, 23]); profile.bits as usize];
        let mut metrics = Metrics::default();
        let (commitment, prover) = commit(&pp, message, Options::default(), &mut metrics).unwrap();
        let opening = open_rank_one(&pp, prover, &point, &mut metrics).unwrap();
        let mut bytes = opening.to_bytes();
        verify(&pp, &commitment, &point, opening.value, &bytes).unwrap();
        bytes.pop();
        assert!(verify(&pp, &commitment, &point, opening.value, &bytes).is_err());
    }

    #[test]
    fn hfcqa_fast_bottom_matches_commit_open_verify_and_rejects_tampering() {
        let profile = Profile { bits: 14, pow: 0 };
        let config = CodeConfig {
            base: BaseCode::HfcQa,
            expansion: Expansion::DistinctSparse,
            queries: [32, 24, 0, 0, 0, 0],
        };
        let schedule = InflationSchedule {
            factors: [1, 4, 1, 1, 1, 1],
            weights: [0, 8, 0, 0, 0, 0],
        };
        let pp = Params::<M127>::setup_with_schedule(profile, [23; 32], config, Some(schedule))
            .unwrap();
        let message = (0..1 << profile.bits).map(|i| (1 << 126) + i * 17).collect();
        let point = vec![E([19, 31]); profile.bits as usize];
        let mut metrics = Metrics::default();
        let (commitment, prover) =
            commit(&pp, message, Options::default(), &mut metrics).unwrap();
        let opening = open_rank_one(&pp, prover, &point, &mut metrics).unwrap();
        let mut bytes = opening.to_bytes();
        verify(&pp, &commitment, &point, opening.value, &bytes).unwrap();
        let middle = bytes.len() / 2;
        bytes[middle] ^= 1;
        assert!(verify(&pp, &commitment, &point, opening.value, &bytes).is_err());
        assert!(verify(&pp, &commitment, &point, opening.value.add::<M127>(E::ONE), &opening.to_bytes()).is_err());
    }
}
