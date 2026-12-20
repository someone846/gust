//! Characteristic-two protocol primitives for the F128 Gust path.
//!
//! These primitives avoid prime-field assumptions in transcript sampling and
//! quadratic sumcheck handling. They are kept separate from the legacy
//! prime-field transcript until the full recursive PCS is field-parameterized.

use super::F128;
use blake3::Hasher;

#[derive(Clone, Debug)]
pub struct BinaryTranscript {
    state: Hasher,
}

impl BinaryTranscript {
    pub fn new(domain: &[u8]) -> Self {
        let mut state = Hasher::new();
        state.update(b"Gust/F128/transcript/v1");
        state.update(&(domain.len() as u64).to_le_bytes());
        state.update(domain);
        Self { state }
    }

    pub fn absorb(&mut self, tag: u8, round: usize, bytes: &[u8]) {
        self.state.update(&[tag]);
        self.state.update(&(round as u64).to_le_bytes());
        self.state.update(&(bytes.len() as u64).to_le_bytes());
        self.state.update(bytes);
    }

    pub fn absorb_f128(&mut self, tag: u8, round: usize, values: &[F128]) {
        let mut bytes = Vec::with_capacity(values.len() * 16);
        for value in values {
            bytes.extend_from_slice(&value.to_le_bytes());
        }
        self.absorb(tag, round, &bytes);
    }

    pub fn challenge(&mut self, tag: u8, round: usize, count: usize) -> Vec<F128> {
        self.absorb(tag, round, &(count as u64).to_le_bytes());
        let mut reader = self.state.finalize_xof();
        (0..count)
            .map(|_| {
                let mut bytes = [0u8; 16];
                reader.fill(&mut bytes);
                F128::from_le_bytes(bytes)
            })
            .collect()
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Quadratic {
    pub c0: F128,
    pub c1: F128,
    pub c2: F128,
}

impl Quadratic {
    pub const fn new(c0: F128, c1: F128, c2: F128) -> Self {
        Self { c0, c1, c2 }
    }

    #[inline]
    pub fn eval(self, x: F128) -> F128 {
        self.c0 + x * (self.c1 + x * self.c2)
    }

    #[inline]
    pub fn sum_at_zero_one(self) -> F128 {
        self.eval(F128::ZERO) + self.eval(F128::ONE)
    }

    /// Interpolate a degree-two polynomial from three distinct F128 points.
    /// Lagrange denominators use `+` because subtraction equals addition in
    /// characteristic two. The caller must provide pairwise-distinct points.
    pub fn interpolate(points: [F128; 3], values: [F128; 3]) -> Option<Self> {
        for i in 0..3 {
            for j in (i + 1)..3 {
                if points[i] == points[j] {
                    return None;
                }
            }
        }
        let mut out = [F128::ZERO; 3];
        for i in 0..3 {
            let j = (i + 1) % 3;
            let k = (i + 2) % 3;
            let denom = (points[i] + points[j]) * (points[i] + points[k]);
            let scale = values[i] * denom.inv();
            let xj = points[j];
            let xk = points[k];
            // (X+xj)(X+xk) = X² + (xj+xk)X + xj*xk.
            out[0] += scale * (xj * xk);
            out[1] += scale * (xj + xk);
            out[2] += scale;
        }
        Some(Self::new(out[0], out[1], out[2]))
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn transcript_is_deterministic_and_domain_separated() {
        let mut a = BinaryTranscript::new(b"test");
        let mut b = BinaryTranscript::new(b"test");
        a.absorb(1, 0, b"message");
        b.absorb(1, 0, b"message");
        assert_eq!(a.challenge(2, 1, 4), b.challenge(2, 1, 4));
        let mut c = BinaryTranscript::new(b"other");
        c.absorb(1, 0, b"message");
        assert_ne!(a.challenge(2, 1, 1), c.challenge(2, 1, 1));
    }

    #[test]
    fn quadratic_interpolation_uses_distinct_binary_points() {
        let p = Quadratic::new(F128::new(3, 7), F128::new(11, 13), F128::new(17, 19));
        let points = [F128::ZERO, F128::ONE, F128::generator()];
        let values = points.map(|x| p.eval(x));
        assert_eq!(Quadratic::interpolate(points, values), Some(p));
        assert_eq!(p.sum_at_zero_one(), p.eval(F128::ZERO) + p.eval(F128::ONE));
        assert!(Quadratic::interpolate([F128::ZERO; 3], values).is_none());
    }
}
