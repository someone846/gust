//! Exact rate-shifting trace for the F128 AddRS reference PCS.
//!
//! Each recursive fold halves the message and re-encodes it at the next
//! public AddRS domain. The verifier recomputes every stage, so the trace is
//! suitable for differential testing of the later succinct implementation.

use super::{AdditiveRsCode, F128};
use blake3::Hasher;

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct RateShiftSchedule {
    pub domains: Vec<u8>,
}

impl RateShiftSchedule {
    pub fn new(domains: Vec<usize>) -> Option<Self> {
        if domains.is_empty() || domains.iter().any(|&d| d == 0 || d > 31) {
            return None;
        }
        Some(Self {
            domains: domains.into_iter().map(|d| d as u8).collect(),
        })
    }

    fn validate(&self, message_len: usize) -> bool {
        if self.domains.is_empty() || self.domains.len() > message_len.trailing_zeros() as usize + 1
        {
            return false;
        }
        let mut len = message_len;
        for &domain in &self.domains {
            if (1usize << domain) < len {
                return false;
            }
            len >>= 1;
        }
        true
    }
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct RateShiftCommitment {
    pub roots: Vec<[u8; 32]>,
    pub chain_root: [u8; 32],
    pub message_log: u8,
    pub schedule: RateShiftSchedule,
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct RateShiftOpening {
    pub message: Vec<F128>,
    pub stage_messages: Vec<Vec<F128>>,
    pub eval_folds: Vec<Vec<F128>>,
    pub roots: Vec<[u8; 32]>,
    pub value: F128,
}

fn hash_codeword(values: &[F128]) -> [u8; 32] {
    let mut h = Hasher::new();
    h.update(b"Gust/F128/AddRS/rate-stage/v1");
    h.update(&(values.len() as u64).to_le_bytes());
    for value in values {
        h.update(&value.to_le_bytes());
    }
    *h.finalize().as_bytes()
}

fn chain(previous: [u8; 32], root: [u8; 32], stage: usize) -> [u8; 32] {
    let mut h = Hasher::new();
    h.update(b"Gust/F128/AddRS/rate-chain/v1");
    h.update(&(stage as u64).to_le_bytes());
    h.update(&previous);
    h.update(&root);
    *h.finalize().as_bytes()
}

fn stage_challenge(root: [u8; 32], stage: usize) -> F128 {
    let mut h = Hasher::new();
    h.update(b"Gust/F128/AddRS/rate-challenge/v1");
    h.update(&(stage as u64).to_le_bytes());
    h.update(&root);
    let mut bytes = [0u8; 16];
    bytes.copy_from_slice(&h.finalize().as_bytes()[..16]);
    F128::from_le_bytes(bytes)
}

fn fold(values: &[F128], z: F128) -> Vec<F128> {
    let half = values.len() / 2;
    (0..half)
        .map(|i| values[2 * i] + z * (values[2 * i] + values[2 * i + 1]))
        .collect()
}

pub fn commit_rate_shifted(
    message: Vec<F128>,
    schedule: RateShiftSchedule,
) -> Option<(RateShiftCommitment, Vec<F128>)> {
    if message.is_empty() || !message.len().is_power_of_two() || !schedule.validate(message.len()) {
        return None;
    }
    let mut current = message.clone();
    let mut roots = Vec::with_capacity(schedule.domains.len());
    let mut previous = [0u8; 32];
    for (stage, &domain) in schedule.domains.iter().enumerate() {
        let code = AdditiveRsCode::new(domain as usize, current.len());
        let root = hash_codeword(&code.encode(&current));
        roots.push(root);
        previous = chain(previous, root, stage);
        if stage + 1 < schedule.domains.len() {
            current = fold(&current, stage_challenge(root, stage));
        }
    }
    let commitment = RateShiftCommitment {
        roots,
        chain_root: previous,
        message_log: message.len().trailing_zeros() as u8,
        schedule,
    };
    Some((commitment, message))
}

pub fn open_rate_shifted(
    message: Vec<F128>,
    point: &[F128],
    schedule: &RateShiftSchedule,
) -> Option<RateShiftOpening> {
    if message.len() != (1usize << point.len())
        || schedule.domains.len() != point.len() + 1
        || !schedule.validate(message.len())
    {
        return None;
    }
    let mut stage_current = message.clone();
    let mut stage_messages = Vec::with_capacity(point.len());
    let mut roots = Vec::with_capacity(schedule.domains.len());
    for (stage, &domain) in schedule.domains.iter().enumerate() {
        let code = AdditiveRsCode::new(domain as usize, stage_current.len());
        let root = hash_codeword(&code.encode(&stage_current));
        roots.push(root);
        if stage < point.len() {
            stage_current = fold(&stage_current, stage_challenge(root, stage));
            stage_messages.push(stage_current.clone());
        }
    }
    let mut eval_current = message.clone();
    let mut eval_folds = Vec::with_capacity(point.len());
    for &z in point {
        eval_current = fold(&eval_current, z);
        eval_folds.push(eval_current.clone());
    }
    Some(RateShiftOpening {
        message,
        stage_messages,
        eval_folds,
        roots,
        value: eval_current[0],
    })
}

pub fn verify_rate_shifted(
    commitment: &RateShiftCommitment,
    point: &[F128],
    opening: &RateShiftOpening,
) -> bool {
    if point.len() + 1 != commitment.schedule.domains.len()
        || opening.message.len() != (1usize << point.len())
        || opening.roots != commitment.roots
        || opening.stage_messages.len() != point.len()
        || opening.eval_folds.len() != point.len()
    {
        return false;
    }
    let mut stage_current = opening.message.clone();
    let mut previous = [0u8; 32];
    for (stage, &domain) in commitment.schedule.domains.iter().enumerate() {
        let code = AdditiveRsCode::new(domain as usize, stage_current.len());
        let root = hash_codeword(&code.encode(&stage_current));
        if root != commitment.roots[stage] {
            return false;
        }
        previous = chain(previous, root, stage);
        if stage < point.len() {
            let next = fold(&stage_current, stage_challenge(root, stage));
            if next != opening.stage_messages[stage] {
                return false;
            }
            stage_current = next;
        }
    }
    let mut eval_current = opening.message.clone();
    for (&z, claimed) in point.iter().zip(&opening.eval_folds) {
        let next = fold(&eval_current, z);
        if next != *claimed {
            return false;
        }
        eval_current = next;
    }
    previous == commitment.chain_root && eval_current.len() == 1 && eval_current[0] == opening.value
}

#[cfg(test)]
mod tests {
    use super::*;

    fn sample(i: usize) -> F128 {
        F128::new(
            (i as u64).wrapping_mul(0xD6E8FEB86659FD93),
            (i as u64).rotate_left(29),
        )
    }

    #[test]
    fn rate_shifted_trace_is_exact_and_tamper_evident() {
        let message = (0..64).map(sample).collect::<Vec<_>>();
        let point = (0..6).map(|i| sample(i + 77)).collect::<Vec<_>>();
        let schedule = RateShiftSchedule::new(vec![8, 7, 6, 5, 4, 3, 2]).unwrap();
        let (commitment, _) = commit_rate_shifted(message.clone(), schedule.clone()).unwrap();
        let opening = open_rate_shifted(message, &point, &schedule).unwrap();
        assert!(verify_rate_shifted(&commitment, &point, &opening));
        let mut bad = opening.clone();
        bad.roots[2][0] ^= 1;
        assert!(!verify_rate_shifted(&commitment, &point, &bad));
        let mut bad = opening.clone();
        bad.eval_folds[1][0].lo ^= 1;
        assert!(!verify_rate_shifted(&commitment, &point, &bad));
        let mut bad = commitment.clone();
        bad.chain_root[0] ^= 1;
        assert!(!verify_rate_shifted(&bad, &point, &opening));
    }
}
