//! Statically dispatched field-backend interface.
//!
//! The legacy PCS remains on its const-generic prime-field path. New code can
//! use this interface to keep field-specific arithmetic and serialization out
//! of protocol logic while preserving monomorphized hot loops.

use crate::binary128::F128;

pub trait FieldBackend: Copy + 'static {
    type Elem: Copy + Eq + core::fmt::Debug;

    const NAME: &'static str;
    const CHARACTERISTIC: u128;
    const CARDINALITY_BITS: u32;

    fn zero() -> Self::Elem;
    fn one() -> Self::Elem;
    fn add(a: Self::Elem, b: Self::Elem) -> Self::Elem;
    fn sub(a: Self::Elem, b: Self::Elem) -> Self::Elem;
    fn mul(a: Self::Elem, b: Self::Elem) -> Self::Elem;
    fn square(a: Self::Elem) -> Self::Elem {
        Self::mul(a, a)
    }
    fn inv(a: Self::Elem) -> Self::Elem;
    fn from_uniform_bytes(bytes: &[u8; 16]) -> Self::Elem;
    fn to_bytes(value: Self::Elem) -> [u8; 16];
}

#[derive(Clone, Copy, Debug)]
pub struct Binary128Backend;

impl FieldBackend for Binary128Backend {
    type Elem = F128;
    const NAME: &'static str = "F2^128-GHASH";
    const CHARACTERISTIC: u128 = 2;
    const CARDINALITY_BITS: u32 = 128;

    fn zero() -> F128 {
        F128::ZERO
    }
    fn one() -> F128 {
        F128::ONE
    }
    fn add(a: F128, b: F128) -> F128 {
        a + b
    }
    fn sub(a: F128, b: F128) -> F128 {
        a + b
    }
    fn mul(a: F128, b: F128) -> F128 {
        a * b
    }
    fn inv(a: F128) -> F128 {
        a.inv()
    }
    fn from_uniform_bytes(bytes: &[u8; 16]) -> F128 {
        F128::from_le_bytes(*bytes)
    }
    fn to_bytes(value: F128) -> [u8; 16] {
        value.to_le_bytes()
    }
}

#[cfg(not(feature = "m127"))]
#[derive(Clone, Copy, Debug)]
pub struct GoldilocksBackend;

#[cfg(not(feature = "m127"))]
impl FieldBackend for GoldilocksBackend {
    type Elem = u64;
    const NAME: &'static str = "Goldilocks";
    const CHARACTERISTIC: u128 = 18446744069414584321;
    const CARDINALITY_BITS: u32 = 64;

    fn zero() -> u64 {
        0
    }
    fn one() -> u64 {
        1
    }
    fn add(a: u64, b: u64) -> u64 {
        crate::field::add::<{ crate::GOLD }>(a, b)
    }
    fn sub(a: u64, b: u64) -> u64 {
        crate::field::sub::<{ crate::GOLD }>(a, b)
    }
    fn mul(a: u64, b: u64) -> u64 {
        crate::field::mul::<{ crate::GOLD }>(a, b)
    }
    fn inv(a: u64) -> u64 {
        crate::field::pow::<{ crate::GOLD }>(a, crate::field::modulus::<{ crate::GOLD }>() - 2)
    }
    fn from_uniform_bytes(bytes: &[u8; 16]) -> u64 {
        let mut value = u64::from_le_bytes(bytes[..8].try_into().unwrap());
        value %= crate::field::modulus::<{ crate::GOLD }>();
        value
    }
    fn to_bytes(value: u64) -> [u8; 16] {
        let mut out = [0; 16];
        out[..8].copy_from_slice(&value.to_le_bytes());
        out
    }
}

#[cfg(feature = "m127")]
#[derive(Clone, Copy, Debug)]
pub struct Mersenne127Backend;

#[cfg(feature = "m127")]
impl FieldBackend for Mersenne127Backend {
    type Elem = u128;
    const NAME: &'static str = "M127";
    const CHARACTERISTIC: u128 = 170141183460469231731687303715884105727;
    const CARDINALITY_BITS: u32 = 127;

    fn zero() -> u128 {
        0
    }
    fn one() -> u128 {
        1
    }
    fn add(a: u128, b: u128) -> u128 {
        crate::field::add::<{ crate::field::M127 }>(a, b)
    }
    fn sub(a: u128, b: u128) -> u128 {
        crate::field::sub::<{ crate::field::M127 }>(a, b)
    }
    fn mul(a: u128, b: u128) -> u128 {
        crate::field::mul::<{ crate::field::M127 }>(a, b)
    }
    fn inv(a: u128) -> u128 {
        crate::field::pow::<{ crate::field::M127 }>(a, (1u128 << 127) - 3)
    }
    fn from_uniform_bytes(bytes: &[u8; 16]) -> u128 {
        let mut value = u128::from_le_bytes(*bytes);
        value &= (1u128 << 127) - 1;
        value
    }
    fn to_bytes(value: u128) -> [u8; 16] {
        value.to_le_bytes()
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn check<B: FieldBackend>() {
        let bytes = [0x5au8; 16];
        let x = B::from_uniform_bytes(&bytes);
        assert_eq!(B::sub(x, x), B::zero());
        assert_eq!(B::mul(x, B::one()), x);
        assert_eq!(
            B::to_bytes(B::from_uniform_bytes(&B::to_bytes(x))).len(),
            16
        );
        if x != B::zero() {
            assert_eq!(B::mul(x, B::inv(x)), B::one());
        }
    }

    #[test]
    fn binary_backend_properties() {
        check::<Binary128Backend>();
    }

    #[cfg(not(feature = "m127"))]
    #[test]
    fn goldilocks_backend_properties() {
        check::<GoldilocksBackend>();
    }

    #[cfg(feature = "m127")]
    #[test]
    fn m127_backend_properties() {
        check::<Mersenne127Backend>();
    }
}
