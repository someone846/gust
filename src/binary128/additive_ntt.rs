//! Portable additive Reed--Solomon encoder over F_{2^128}.
//!
//! This is the scalar neighbors-last LCH transform used as the correctness
//! reference for the F128 Gust backend. It shares the same basis and twiddle
//! convention as Flock's `AdditiveNttF128`, while avoiding protocol-specific
//! runtime hooks so it can be tested independently in Gust.

use super::F128;

fn generate_evals_from_subspace(basis: &[F128]) -> Vec<Vec<F128>> {
    let l = basis.len();
    assert!(l > 0);
    let mut evals = Vec::with_capacity(l);
    evals.push(basis.to_vec());
    for i in 1..l {
        let prev = &evals[i - 1];
        let mut row = Vec::with_capacity(l - i);
        for k in 1..prev.len() {
            row.push(prev[k] * (prev[k] + prev[0]));
        }
        evals.push(row);
    }
    for row in &mut evals {
        let inv = row[0].inv();
        for value in row {
            *value *= inv;
        }
    }
    evals
}

fn build_twiddles(evals: &[Vec<F128>]) -> Vec<F128> {
    let log_d = evals.len();
    let mut twiddles = Vec::with_capacity((1usize << log_d) - 1);
    for layer in 0..log_d {
        let row = &evals[log_d - layer - 1];
        let start = twiddles.len();
        twiddles.push(F128::ZERO);
        for (bit, value) in row[1..].iter().enumerate() {
            let half = 1usize << bit;
            for block in 0..half {
                twiddles.push(twiddles[start + block] + *value);
            }
        }
    }
    twiddles
}

#[derive(Clone, Debug)]
pub struct AdditiveNttF128 {
    evals: Vec<Vec<F128>>,
    twiddles: Vec<F128>,
}

impl AdditiveNttF128 {
    pub fn new(basis: &[F128]) -> Self {
        assert!(!basis.is_empty() && basis.len() <= 64);
        let evals = generate_evals_from_subspace(basis);
        let twiddles = build_twiddles(&evals);
        Self { evals, twiddles }
    }

    pub fn standard(dim: usize) -> Self {
        assert!((1..=64).contains(&dim));
        let basis = (0..dim)
            .map(|i| F128::new(1u64 << i, 0))
            .collect::<Vec<_>>();
        Self::new(&basis)
    }

    pub fn log_domain_size(&self) -> usize {
        self.evals.len()
    }
    pub fn domain_size(&self) -> usize {
        1usize << self.log_domain_size()
    }

    #[inline]
    pub fn twiddle(&self, layer: usize, block: usize) -> F128 {
        self.twiddles[(1usize << layer) - 1 + block]
    }

    pub fn forward_transform(&self, data: &mut [F128]) {
        let log_d = data.len().ilog2() as usize;
        assert_eq!(1usize << log_d, data.len());
        assert!(log_d <= self.log_domain_size());
        for layer in 0..log_d {
            let blocks = 1usize << layer;
            let half = 1usize << (log_d - layer - 1);
            for block in 0..blocks {
                let t = self.twiddle(layer, block);
                let start = block << (log_d - layer);
                for idx0 in start..start + half {
                    let idx1 = idx0 + half;
                    let v = data[idx1];
                    let u = data[idx0] + v * t;
                    data[idx0] = u;
                    data[idx1] = v + u;
                }
            }
        }
    }

    /// Rayon-parallel forward transform. Blocks at each layer are disjoint, so
    /// the parallel path is algebraically identical to `forward_transform`.
    pub fn forward_transform_parallel(&self, data: &mut [F128]) {
        use rayon::prelude::*;
        let log_d = data.len().ilog2() as usize;
        assert_eq!(1usize << log_d, data.len());
        assert!(log_d <= self.log_domain_size());
        for layer in 0..log_d {
            let blocks = 1usize << layer;
            let block_size = 1usize << (log_d - layer);
            let half = block_size / 2;
            data.par_chunks_mut(block_size)
                .enumerate()
                .take(blocks)
                .for_each(|(block, chunk)| {
                    let t = self.twiddle(layer, block);
                    for i in 0..half {
                        let v = chunk[half + i];
                        let u = chunk[i] + v * t;
                        chunk[i] = u;
                        chunk[half + i] = v + u;
                    }
                });
        }
    }

    pub fn forward_transform_interleaved(&self, data: &mut [F128], num_ntts: usize) {
        assert!(num_ntts > 0 && num_ntts.is_power_of_two());
        assert_eq!(data.len() % num_ntts, 0);
        let n = data.len() / num_ntts;
        let log_d = n.ilog2() as usize;
        assert_eq!(1usize << log_d, n);
        assert!(log_d <= self.log_domain_size());
        for layer in 0..log_d {
            let blocks = 1usize << layer;
            let half = 1usize << (log_d - layer - 1);
            let block_stride = (half << 1) * num_ntts;
            for block in 0..blocks {
                let t = self.twiddle(layer, block);
                let start = block * block_stride;
                for row in 0..half {
                    let top = start + row * num_ntts;
                    let bot = top + half * num_ntts;
                    for lane in 0..num_ntts {
                        let v = data[bot + lane];
                        let u = data[top + lane] + v * t;
                        data[top + lane] = u;
                        data[bot + lane] = v + u;
                    }
                }
            }
        }
    }

    /// Rayon-parallel interleaved transform over disjoint position blocks.
    pub fn forward_transform_interleaved_parallel(&self, data: &mut [F128], num_ntts: usize) {
        use rayon::prelude::*;
        assert!(num_ntts > 0 && num_ntts.is_power_of_two());
        assert_eq!(data.len() % num_ntts, 0);
        let n = data.len() / num_ntts;
        let log_d = n.ilog2() as usize;
        assert_eq!(1usize << log_d, n);
        assert!(log_d <= self.log_domain_size());
        for layer in 0..log_d {
            let blocks = 1usize << layer;
            let half = 1usize << (log_d - layer - 1);
            let block_stride = (half << 1) * num_ntts;
            data.par_chunks_mut(block_stride)
                .enumerate()
                .take(blocks)
                .for_each(|(block, chunk)| {
                    let t = self.twiddle(layer, block);
                    for row in 0..half {
                        let top = row * num_ntts;
                        let bot = top + half * num_ntts;
                        for lane in 0..num_ntts {
                            let v = chunk[bot + lane];
                            let u = chunk[top + lane] + v * t;
                            chunk[top + lane] = u;
                            chunk[bot + lane] = v + u;
                        }
                    }
                });
        }
    }

    pub fn inverse_transform(&self, data: &mut [F128]) {
        let log_d = data.len().ilog2() as usize;
        assert_eq!(1usize << log_d, data.len());
        assert!(log_d <= self.log_domain_size());
        for layer in (0..log_d).rev() {
            let blocks = 1usize << layer;
            let half = 1usize << (log_d - layer - 1);
            for block in 0..blocks {
                let t = self.twiddle(layer, block);
                let start = block << (log_d - layer);
                for idx0 in start..start + half {
                    let idx1 = idx0 + half;
                    let u = data[idx0];
                    let v = data[idx1] + u;
                    data[idx1] = v;
                    data[idx0] = u + v * t;
                }
            }
        }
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
    fn forward_inverse_roundtrip() {
        for log_n in 1..=10 {
            let n = 1usize << log_n;
            let ntt = AdditiveNttF128::standard(log_n);
            let mut values = (0..n).map(sample).collect::<Vec<_>>();
            let original = values.clone();
            ntt.forward_transform(&mut values);
            ntt.inverse_transform(&mut values);
            assert_eq!(values, original, "log_n={log_n}");
        }
    }

    #[test]
    fn additive_rs_transpose_is_adjoint() {
        let code = AdditiveRsCode::new(7, 32);
        let message = (0..32).map(sample).collect::<Vec<_>>();
        let evals = code.encode(&message);
        let weights = (0..128).map(|i| sample(i + 91)).collect::<Vec<_>>();
        let lhs = message
            .iter()
            .zip(code.transpose(&weights).iter())
            .fold(F128::ZERO, |acc, (&a, &b)| acc + a * b);
        let rhs = evals
            .iter()
            .zip(weights.iter())
            .fold(F128::ZERO, |acc, (&a, &b)| acc + a * b);
        assert_eq!(lhs, rhs);
    }

    #[test]
    fn additive_rs_parent_decomposition_matches_rows() {
        let child = AdditiveRsCode::new(5, 16);
        for width in [4usize, 8, 16] {
            let parent_ntt = AdditiveNttF128::standard(5 + width.trailing_zeros() as usize);
            let coeff_len = 32 * width;
            let coeffs = (0..coeff_len).map(sample).collect::<Vec<_>>();
            let mut parent = coeffs.clone();
            parent_ntt.forward_transform(&mut parent);
            let rows = child.decompose_parent(&parent, width);
            for (row, out) in rows.iter().enumerate() {
                let mut expected = coeffs[row * 32..(row + 1) * 32].to_vec();
                child.ntt.forward_transform(&mut expected);
                assert_eq!(out, &expected, "width={width}, row={row}");
            }
        }
    }

    #[test]
    fn interleaved_matches_lane_transforms() {
        let ntt = AdditiveNttF128::standard(8);
        let n = 1usize << 7;
        let lanes = 4;
        let mut interleaved = (0..n * lanes).map(sample).collect::<Vec<_>>();
        let mut expected = interleaved.clone();
        ntt.forward_transform_interleaved(&mut interleaved, lanes);
        for lane in 0..lanes {
            let mut lane_data = (0..n)
                .map(|i| expected[i * lanes + lane])
                .collect::<Vec<_>>();
            ntt.forward_transform(&mut lane_data);
            for i in 0..n {
                expected[i * lanes + lane] = lane_data[i];
            }
        }
        assert_eq!(interleaved, expected);
    }
    #[test]
    fn parallel_transforms_match_scalar() {
        let ntt = AdditiveNttF128::standard(10);
        let mut scalar = (0..1024).map(sample).collect::<Vec<_>>();
        let mut parallel = scalar.clone();
        ntt.forward_transform(&mut scalar);
        ntt.forward_transform_parallel(&mut parallel);
        assert_eq!(scalar, parallel);

        let lanes = 4;
        let mut scalar_i = (0..1024 * lanes).map(sample).collect::<Vec<_>>();
        let mut parallel_i = scalar_i.clone();
        ntt.forward_transform_interleaved(&mut scalar_i, lanes);
        ntt.forward_transform_interleaved_parallel(&mut parallel_i, lanes);
        assert_eq!(scalar_i, parallel_i);

        let code = AdditiveRsCode::new(10, 256);
        let message = (0..256).map(sample).collect::<Vec<_>>();
        assert_eq!(code.encode(&message), code.encode_parallel(&message));
        let weights = (0..1024).map(sample).collect::<Vec<_>>();
        assert_eq!(code.transpose(&weights), code.transpose_parallel(&weights));
    }
}

/// Additive RS code in the LCH coefficient basis.
///
/// `log_dimension` is the log of the evaluation-domain length. `encode`
/// zero-pads a message to the domain and applies the additive FFT. The
/// transpose map is the exact adjoint of this encoder under the standard
/// coefficient/evaluation inner product and is used by verifier claim updates.
#[derive(Clone, Debug)]
pub struct AdditiveRsCode {
    ntt: AdditiveNttF128,
    message_len: usize,
}

impl AdditiveRsCode {
    pub fn new(log_domain_size: usize, message_len: usize) -> Self {
        assert!((1..=64).contains(&log_domain_size));
        assert!(message_len > 0 && message_len <= (1usize << log_domain_size));
        Self {
            ntt: AdditiveNttF128::standard(log_domain_size),
            message_len,
        }
    }

    pub fn domain_size(&self) -> usize {
        self.ntt.domain_size()
    }
    pub fn message_len(&self) -> usize {
        self.message_len
    }

    pub fn encode(&self, message: &[F128]) -> Vec<F128> {
        assert_eq!(message.len(), self.message_len);
        let mut coeffs = vec![F128::ZERO; self.domain_size()];
        coeffs[..message.len()].copy_from_slice(message);
        self.ntt.forward_transform(&mut coeffs);
        coeffs
    }

    /// Parallel encoder using the same twiddles and layout as `encode`.
    pub fn encode_parallel(&self, message: &[F128]) -> Vec<F128> {
        assert_eq!(message.len(), self.message_len);
        let mut coeffs = vec![F128::ZERO; self.domain_size()];
        coeffs[..message.len()].copy_from_slice(message);
        self.ntt.forward_transform_parallel(&mut coeffs);
        coeffs
    }

    /// Apply the transpose of the additive FFT to an evaluation weight.
    /// This is the verifier-side encoding transpose, with no matrix materialization.
    pub fn transpose(&self, weights: &[F128]) -> Vec<F128> {
        assert_eq!(weights.len(), self.domain_size());
        let mut out = weights.to_vec();
        let log_d = self.ntt.log_domain_size();
        for layer in (0..log_d).rev() {
            let blocks = 1usize << layer;
            let half = 1usize << (log_d - layer - 1);
            for block in 0..blocks {
                let t = self.ntt.twiddle(layer, block);
                let start = block << (log_d - layer);
                for idx0 in start..start + half {
                    let idx1 = idx0 + half;
                    let a = out[idx0];
                    let b = out[idx1];
                    // A = [[1,t],[1,1+t]], so A^T[a,b]=[a+b,t*a+(1+t)b].
                    out[idx0] = a + b;
                    out[idx1] = t * a + b + t * b;
                }
            }
        }
        out
    }

    /// Parallel transpose of the additive FFT.
    pub fn transpose_parallel(&self, weights: &[F128]) -> Vec<F128> {
        use rayon::prelude::*;
        assert_eq!(weights.len(), self.domain_size());
        let mut out = weights.to_vec();
        let log_d = self.ntt.log_domain_size();
        for layer in (0..log_d).rev() {
            let blocks = 1usize << layer;
            let block_size = 1usize << (log_d - layer);
            let half = block_size / 2;
            out.par_chunks_mut(block_size)
                .enumerate()
                .take(blocks)
                .for_each(|(block, chunk)| {
                    let t = self.ntt.twiddle(layer, block);
                    for i in 0..half {
                        let a = chunk[i];
                        let b = chunk[half + i];
                        chunk[i] = a + b;
                        chunk[half + i] = t * a + b + t * b;
                    }
                });
        }
        out
    }

    /// Transpose several evaluation weight vectors in one interleaved buffer.
    /// The layout is `num_ntts` contiguous vectors of length `domain_size`.
    pub fn transpose_interleaved(&self, data: &mut [F128], num_ntts: usize) {
        assert!(num_ntts > 0 && data.len() == self.domain_size() * num_ntts);
        let log_d = self.ntt.log_domain_size();
        for layer in (0..log_d).rev() {
            let blocks = 1usize << layer;
            let half = 1usize << (log_d - layer - 1);
            for block in 0..blocks {
                let t = self.ntt.twiddle(layer, block);
                let start = block << (log_d - layer);
                for idx0 in start..start + half {
                    let idx1 = idx0 + half;
                    for lane in 0..num_ntts {
                        let a = data[lane * self.domain_size() + idx0];
                        let b = data[lane * self.domain_size() + idx1];
                        data[lane * self.domain_size() + idx0] = a + b;
                        data[lane * self.domain_size() + idx1] = t * a + b + t * b;
                    }
                }
            }
        }
    }

    /// Exact parent-to-child decomposition used when a local fold matrix is
    /// unavailable. It is linear and preserves the additive-RS semantics.
    pub fn decompose_parent(&self, parent_codeword: &[F128], width: usize) -> Vec<Vec<F128>> {
        assert!(width > 0 && width.is_power_of_two());
        assert_eq!(parent_codeword.len(), self.domain_size() * width);
        let parent_log = self.ntt.log_domain_size() + width.trailing_zeros() as usize;
        let parent_ntt = AdditiveNttF128::standard(parent_log);
        let mut coeffs = parent_codeword.to_vec();
        parent_ntt.inverse_transform(&mut coeffs);
        let child_n = self.domain_size();
        (0..width)
            .map(|row| {
                let mut child = coeffs[row * child_n..(row + 1) * child_n].to_vec();
                self.ntt.forward_transform(&mut child);
                child
            })
            .collect()
    }
}
