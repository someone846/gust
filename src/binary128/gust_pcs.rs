//! A complete exact F128 Gust commitment/open/verify reference path.
//!
//! The proof intentionally carries the recovered message and recomputes the
//! AddRS codeword at verification. This gives a simple, independently tested
//! characteristic-two protocol boundary. It is a reference path for the
//! recursive verifier refactor, not the final succinct rate-shifted path.

use super::{AdditiveRsCode, BinaryTranscript, F128};
use blake3::Hasher;

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct GustF128Commitment {
    pub root: [u8; 32],
    pub binding: [F128; 2],
    pub log_message: u8,
    pub log_domain: u8,
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct GustF128Opening {
    pub message: Vec<F128>,
    pub value: F128,
    pub folds: Vec<Vec<F128>>,
}

#[derive(Clone, Debug)]
pub struct GustF128Prover {
    message: Vec<F128>,
    commitment: GustF128Commitment,
}

fn hash_codeword(values: &[F128]) -> [u8; 32] {
    let mut h = Hasher::new();
    h.update(b"Gust/F128/AddRS/codeword/v1");
    h.update(&(values.len() as u64).to_le_bytes());
    for value in values {
        h.update(&value.to_le_bytes());
    }
    *h.finalize().as_bytes()
}

fn mle(message: &[F128], point: &[F128]) -> Option<F128> {
    if message.len() != (1usize << point.len()) {
        return None;
    }
    let mut values = message.to_vec();
    for &z in point {
        let half = values.len() / 2;
        for i in 0..half {
            values[i] = values[2 * i] + z * (values[2 * i] + values[2 * i + 1]);
        }
        values.truncate(half);
    }
    Some(values[0])
}

fn binding_values(root: &[u8; 32], message: &[F128], log_message: usize) -> [F128; 2] {
    let mut tr = BinaryTranscript::new(b"Gust/F128/binding/v1");
    tr.absorb(1, 0, root);
    let points = tr.challenge(2, 0, 2 * log_message);
    [0usize, 1].map(|which| {
        let point = &points[which * log_message..(which + 1) * log_message];
        mle(message, point).expect("binding point has the message dimension")
    })
}

impl GustF128Prover {
    pub fn commitment(&self) -> &GustF128Commitment {
        &self.commitment
    }

    pub fn open(self, point: &[F128]) -> Option<GustF128Opening> {
        let mut current = self.message.clone();
        let mut folds = Vec::with_capacity(point.len());
        for &z in point {
            let half = current.len() / 2;
            if half == 0 {
                return None;
            }
            let mut next = Vec::with_capacity(half);
            for i in 0..half {
                next.push(current[2 * i] + z * (current[2 * i] + current[2 * i + 1]));
            }
            folds.push(next.clone());
            current = next;
        }
        Some(GustF128Opening {
            value: current[0],
            message: self.message,
            folds,
        })
    }
}

pub fn commit(
    message: Vec<F128>,
    log_domain: usize,
) -> Option<(GustF128Commitment, GustF128Prover)> {
    if message.is_empty()
        || !message.len().is_power_of_two()
        || log_domain < message.len().trailing_zeros() as usize
        || log_domain > 31
    {
        return None;
    }
    let log_message = message.len().trailing_zeros() as usize;
    let code = AdditiveRsCode::new(log_domain, message.len());
    let codeword = code.encode(&message);
    let root = hash_codeword(&codeword);
    let binding = binding_values(&root, &message, log_message);
    let commitment = GustF128Commitment {
        root,
        binding,
        log_message: log_message as u8,
        log_domain: log_domain as u8,
    };
    Some((
        commitment.clone(),
        GustF128Prover {
            message,
            commitment,
        },
    ))
}

pub fn verify(commitment: &GustF128Commitment, point: &[F128], opening: &GustF128Opening) -> bool {
    let log_message = commitment.log_message as usize;
    if point.len() != log_message || opening.message.len() != (1usize << log_message) {
        return false;
    }
    let code = AdditiveRsCode::new(commitment.log_domain as usize, opening.message.len());
    let codeword = code.encode(&opening.message);
    if hash_codeword(&codeword) != commitment.root {
        return false;
    }
    if binding_values(&commitment.root, &opening.message, log_message) != commitment.binding {
        return false;
    }
    if opening.folds.len() != point.len() {
        return false;
    }
    let mut current = opening.message.clone();
    for (&z, claimed) in point.iter().zip(&opening.folds) {
        let half = current.len() / 2;
        if claimed.len() != half {
            return false;
        }
        let mut next = Vec::with_capacity(half);
        for i in 0..half {
            next.push(current[2 * i] + z * (current[2 * i] + current[2 * i + 1]));
        }
        if next != *claimed {
            return false;
        }
        current = next;
    }
    current.len() == 1 && current[0] == opening.value
}

impl GustF128Commitment {
    pub fn to_bytes(&self) -> Vec<u8> {
        let mut out = Vec::with_capacity(32 + 2 * 16 + 2);
        out.extend_from_slice(b"G128");
        out.push(1);
        out.push(self.log_message);
        out.push(self.log_domain);
        out.extend_from_slice(&self.root);
        for value in self.binding {
            out.extend_from_slice(&value.to_le_bytes());
        }
        out
    }

    pub fn from_bytes(bytes: &[u8]) -> Option<Self> {
        if bytes.len() != 4 + 3 + 32 + 32 || &bytes[..4] != b"G128" || bytes[4] != 1 {
            return None;
        }
        let mut root = [0; 32];
        root.copy_from_slice(&bytes[7..39]);
        let binding = [
            F128::from_le_bytes(bytes[39..55].try_into().ok()?),
            F128::from_le_bytes(bytes[55..71].try_into().ok()?),
        ];
        Some(Self {
            root,
            binding,
            log_message: bytes[5],
            log_domain: bytes[6],
        })
    }
}

impl GustF128Opening {
    pub fn to_bytes(&self) -> Vec<u8> {
        let mut out = Vec::with_capacity(5 + 8 + 16 + 8 + self.message.len() * 16);
        out.extend_from_slice(b"GO128");
        out.extend_from_slice(&(self.message.len() as u64).to_le_bytes());
        out.extend_from_slice(&self.value.to_le_bytes());
        for value in &self.message {
            out.extend_from_slice(&value.to_le_bytes());
        }
        out.extend_from_slice(&(self.folds.len() as u64).to_le_bytes());
        for fold in &self.folds {
            out.extend_from_slice(&(fold.len() as u64).to_le_bytes());
            for value in fold {
                out.extend_from_slice(&value.to_le_bytes());
            }
        }
        out
    }

    pub fn from_bytes(bytes: &[u8]) -> Option<Self> {
        if bytes.len() < 5 + 8 + 16 || &bytes[..5] != b"GO128" {
            return None;
        }
        let n64 = u64::from_le_bytes(bytes[5..13].try_into().ok()?);
        let n = usize::try_from(n64).ok()?;
        if n == 0 || n.checked_mul(16)?.checked_add(29)? > bytes.len() {
            return None;
        }
        let value = F128::from_le_bytes(bytes[13..29].try_into().ok()?);
        let mut cursor = 29;
        let mut message = Vec::with_capacity(n);
        for _ in 0..n {
            if cursor + 16 > bytes.len() {
                return None;
            }
            message.push(F128::from_le_bytes(
                bytes[cursor..cursor + 16].try_into().ok()?,
            ));
            cursor += 16;
        }
        if cursor + 8 > bytes.len() {
            return None;
        }
        let rounds = usize::try_from(u64::from_le_bytes(
            bytes[cursor..cursor + 8].try_into().ok()?,
        ))
        .ok()?;
        if rounds > (bytes.len() - cursor - 8) / 8 {
            return None;
        }
        cursor += 8;
        let mut folds = Vec::with_capacity(rounds);
        for _ in 0..rounds {
            if cursor + 8 > bytes.len() {
                return None;
            }
            let len = usize::try_from(u64::from_le_bytes(
                bytes[cursor..cursor + 8].try_into().ok()?,
            ))
            .ok()?;
            cursor += 8;
            let payload = len.checked_mul(16)?;
            if payload > bytes.len() - cursor {
                return None;
            }
            let mut fold = Vec::with_capacity(len);
            for _ in 0..len {
                fold.push(F128::from_le_bytes(
                    bytes[cursor..cursor + 16].try_into().ok()?,
                ));
                cursor += 16;
            }
            folds.push(fold);
        }
        if cursor != bytes.len() {
            return None;
        }
        Some(Self {
            message,
            value,
            folds,
        })
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn sample(i: usize) -> F128 {
        F128::new(
            (i as u64).wrapping_mul(0x9E3779B97F4A7C15),
            (i as u64).rotate_left(17),
        )
    }

    #[test]
    fn end_to_end_and_tampering_rejection() {
        let message = (0..64).map(sample).collect::<Vec<_>>();
        let point = (0..6).map(|i| sample(i + 99)).collect::<Vec<_>>();
        let (commitment, prover) = commit(message, 8).unwrap();
        let opening = prover.open(&point).unwrap();
        assert!(verify(&commitment, &point, &opening));
        assert_eq!(
            GustF128Commitment::from_bytes(&commitment.to_bytes()),
            Some(commitment.clone())
        );
        assert_eq!(
            GustF128Opening::from_bytes(&opening.to_bytes()),
            Some(opening.clone())
        );

        let mut bad_value = opening.clone();
        bad_value.value.lo ^= 1;
        assert!(!verify(&commitment, &point, &bad_value));
        let mut bad_message = opening.clone();
        bad_message.message[3].hi ^= 1;
        assert!(!verify(&commitment, &point, &bad_message));
        let mut bad_fold = opening.clone();
        bad_fold.folds[0][0].lo ^= 1;
        assert!(!verify(&commitment, &point, &bad_fold));
        let mut bad_commitment = commitment.clone();
        bad_commitment.root[0] ^= 1;
        assert!(!verify(&bad_commitment, &point, &opening));
    }

    #[test]
    fn malformed_opening_lengths_are_rejected_without_panicking() {
        let mut header = b"GO128".to_vec();
        header.extend_from_slice(&u64::MAX.to_le_bytes());
        header.extend_from_slice(&[0u8; 16]);
        assert!(GustF128Opening::from_bytes(&header).is_none());

        let mut rounds = b"GO128".to_vec();
        rounds.extend_from_slice(&1u64.to_le_bytes());
        rounds.extend_from_slice(&[0u8; 16]);
        rounds.extend_from_slice(&u64::MAX.to_le_bytes());
        assert!(GustF128Opening::from_bytes(&rounds).is_none());
    }
}
