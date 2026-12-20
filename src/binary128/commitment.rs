//! Merkle commitment adapter for the F128 AddRS codeword.
//!
//! This layer deliberately exposes the codeword commitment boundary only. It
//! is used to validate F128 encoding, openings, serialization and tampering
//! rejection before the characteristic-two recursive Gust transcript is
//! enabled. It does not silently reuse prime-field transcript arithmetic.

use super::{AdditiveRsCode, F128};

pub type Digest = [u8; 32];

fn element_bytes(value: F128) -> [u8; 16] {
    let mut out = [0u8; 16];
    out[..8].copy_from_slice(&value.lo.to_le_bytes());
    out[8..].copy_from_slice(&value.hi.to_le_bytes());
    out
}

fn leaf(value: F128, index: usize) -> Digest {
    let mut bytes = [0u8; 4 + 8 + 16];
    bytes[..4].copy_from_slice(b"G128");
    bytes[4..12].copy_from_slice(&(index as u64).to_le_bytes());
    bytes[12..].copy_from_slice(&element_bytes(value));
    *blake3::hash(&bytes).as_bytes()
}

fn node(left: Digest, right: Digest) -> Digest {
    let mut bytes = [0u8; 4 + 32 + 32];
    bytes[..4].copy_from_slice(b"N128");
    bytes[4..36].copy_from_slice(&left);
    bytes[36..].copy_from_slice(&right);
    *blake3::hash(&bytes).as_bytes()
}

fn root(values: &[F128]) -> Digest {
    assert!(!values.is_empty() && values.len().is_power_of_two());
    let mut level = values
        .iter()
        .enumerate()
        .map(|(i, &v)| leaf(v, i))
        .collect::<Vec<_>>();
    while level.len() > 1 {
        level = level
            .chunks_exact(2)
            .map(|pair| node(pair[0], pair[1]))
            .collect();
    }
    level[0]
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct BinaryCommitment {
    pub root: Digest,
    pub log_domain_size: u8,
    pub message_len: u64,
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct BinaryOpening {
    pub index: u64,
    pub value: F128,
    pub siblings: Vec<Digest>,
}

impl BinaryOpening {
    pub fn tamper_value(&mut self) {
        self.value.lo ^= 1;
    }
    pub fn tamper_path(&mut self) {
        if let Some(first) = self.siblings.first_mut() {
            first[0] ^= 1;
        }
    }
}

#[derive(Clone, Debug)]
pub struct BinaryAddRsCommitment {
    code: AdditiveRsCode,
    evaluations: Vec<F128>,
    commitment: BinaryCommitment,
}

impl BinaryAddRsCommitment {
    pub fn commit(message: &[F128], log_domain_size: usize) -> Self {
        let code = AdditiveRsCode::new(log_domain_size, message.len());
        let evaluations = code.encode(message);
        let commitment = BinaryCommitment {
            root: root(&evaluations),
            log_domain_size: log_domain_size as u8,
            message_len: message.len() as u64,
        };
        Self {
            code,
            evaluations,
            commitment,
        }
    }

    pub fn commitment(&self) -> &BinaryCommitment {
        &self.commitment
    }

    pub fn open(&self, index: usize) -> BinaryOpening {
        assert!(index < self.evaluations.len());
        let mut level = self
            .evaluations
            .iter()
            .enumerate()
            .map(|(i, &v)| leaf(v, i))
            .collect::<Vec<_>>();
        let mut cursor = index;
        let mut siblings = Vec::with_capacity(self.commitment.log_domain_size as usize);
        while level.len() > 1 {
            siblings.push(level[cursor ^ 1]);
            level = level
                .chunks_exact(2)
                .map(|pair| node(pair[0], pair[1]))
                .collect();
            cursor >>= 1;
        }
        BinaryOpening {
            index: index as u64,
            value: self.evaluations[index],
            siblings,
        }
    }

    pub fn verify(commitment: &BinaryCommitment, opening: &BinaryOpening) -> bool {
        let n = 1usize
            .checked_shl(commitment.log_domain_size as u32)
            .unwrap_or(0);
        if n == 0
            || opening.index as usize >= n
            || opening.siblings.len() != commitment.log_domain_size as usize
        {
            return false;
        }
        let mut current = leaf(opening.value, opening.index as usize);
        let mut index = opening.index as usize;
        for sibling in &opening.siblings {
            current = if index & 1 == 0 {
                node(current, *sibling)
            } else {
                node(*sibling, current)
            };
            index >>= 1;
        }
        current == commitment.root
    }

    pub fn evaluations(&self) -> &[F128] {
        &self.evaluations
    }
    pub fn code(&self) -> &AdditiveRsCode {
        &self.code
    }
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
    fn honest_opening_and_tampering_rejection() {
        let message = (0..32).map(sample).collect::<Vec<_>>();
        let pcs = BinaryAddRsCommitment::commit(&message, 7);
        let opening = pcs.open(73);
        assert!(BinaryAddRsCommitment::verify(pcs.commitment(), &opening));

        let mut bad_value = opening.clone();
        bad_value.tamper_value();
        assert!(!BinaryAddRsCommitment::verify(pcs.commitment(), &bad_value));

        let mut bad_path = opening;
        bad_path.tamper_path();
        assert!(!BinaryAddRsCommitment::verify(pcs.commitment(), &bad_path));
    }
}
