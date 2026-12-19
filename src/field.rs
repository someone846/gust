use blake3::OutputReader;

#[cfg(feature = "m127")]
#[path = "field_m127.rs"]
mod m127;
#[cfg(feature = "m127")]
pub use m127::{M127, add, modulus, mul, sub};
#[cfg(feature = "m127")]
pub type Base = u128;
#[cfg(not(feature = "m127"))]
pub type Base = u64;
#[cfg(feature = "m127")]
pub const EXT_DEGREE: usize = 2;
#[cfg(not(feature = "m127"))]
pub const EXT_DEGREE: usize = 3;
pub const BASE_BYTES: usize = size_of::<Base>();
pub const EXT_BYTES: usize = EXT_DEGREE * BASE_BYTES;
pub const P64: u64 = 59;
pub const GOLD: u64 = 0xffff_ffff;
#[cfg(not(feature = "m127"))]
pub const fn modulus<const C: u64>() -> u64 {
    0u64.wrapping_sub(C)
}

#[cfg(not(feature = "m127"))]
#[inline]
pub fn add<const C: u64>(a: u64, b: u64) -> u64 {
    let (s, carry) = a.overflowing_add(b);
    if carry || s >= modulus::<C>() {
        s.wrapping_add(C)
    } else {
        s
    }
}

#[cfg(not(feature = "m127"))]
#[inline]
pub fn sub<const C: u64>(a: u64, b: u64) -> u64 {
    let (s, borrow) = a.overflowing_sub(b);
    if borrow { s.wrapping_sub(C) } else { s }
}

#[cfg(not(feature = "m127"))]
#[inline]
pub fn mul<const C: u64>(a: u64, b: u64) -> u64 {
    let prod = a as u128 * b as u128;
    let lo = prod as u64;
    let hi = (prod >> 64) as u64;
    let lo = if lo >= modulus::<C>() {
        lo.wrapping_add(C)
    } else {
        lo
    };
    if C == GOLD {
        add::<C>(sub::<C>(lo, hi >> 32), (hi as u32 as u64) * GOLD)
    } else {
        let folded = hi as u128 * C as u128;
        let l = folded as u64;
        let l = if l >= modulus::<C>() {
            l.wrapping_add(C)
        } else {
            l
        };
        add::<C>(add::<C>(lo, l), (folded >> 64) as u64 * C)
    }
}

pub fn pow<const C: u64>(mut x: Base, mut e: Base) -> Base {
    let mut a = 1;
    while e != 0 {
        if e & 1 != 0 {
            a = mul::<C>(a, x);
        }
        x = mul::<C>(x, x);
        e >>= 1;
    }
    a
}

#[repr(transparent)]
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub struct E(pub [Base; EXT_DEGREE]);

impl E {
    pub const ZERO: Self = Self([0; EXT_DEGREE]);
    pub const ONE: Self = Self::base(1);
    pub const fn base(x: Base) -> Self {
        let mut out = [0; EXT_DEGREE];
        out[0] = x;
        Self(out)
    }
    #[inline]
    pub fn add<const C: u64>(self, b: Self) -> Self {
        Self(std::array::from_fn(|i| add::<C>(self.0[i], b.0[i])))
    }
    #[inline]
    pub fn sub<const C: u64>(self, b: Self) -> Self {
        Self(std::array::from_fn(|i| sub::<C>(self.0[i], b.0[i])))
    }
    #[inline]
    pub fn scale<const C: u64>(self, b: Base) -> Self {
        Self(self.0.map(|a| mul::<C>(a, b)))
    }
    #[cfg(not(feature = "m127"))]
    #[inline]
    pub fn mul<const C: u64>(self, b: Self) -> Self {
        let [a0, a1, a2] = self.0;
        let [b0, b1, b2] = b.0;
        let c0 = mul::<C>(a0, b0);
        let c1 = add::<C>(mul::<C>(a0, b1), mul::<C>(a1, b0));
        let c2 = add::<C>(
            add::<C>(mul::<C>(a0, b2), mul::<C>(a1, b1)),
            mul::<C>(a2, b0),
        );
        let c3 = add::<C>(mul::<C>(a1, b2), mul::<C>(a2, b1));
        let c4 = mul::<C>(a2, b2);
        if C == P64 {
            Self([
                add::<C>(c0, c3),
                add::<C>(add::<C>(c1, c3), c4),
                add::<C>(c2, c4),
            ])
        } else {
            Self([
                add::<C>(c0, mul::<C>(7, c3)),
                add::<C>(c1, mul::<C>(7, c4)),
                c2,
            ])
        }
    }
    #[cfg(feature = "m127")]
    #[inline]
    pub fn mul<const C: u64>(self, b: Self) -> Self {
        let [a0, a1] = self.0;
        let [b0, b1] = b.0;
        let p0 = mul::<C>(a0, b0);
        let p1 = mul::<C>(a1, b1);
        let cross = mul::<C>(add::<C>(a0, a1), add::<C>(b0, b1));
        Self([sub::<C>(p0, p1), sub::<C>(sub::<C>(cross, p0), p1)])
    }
    pub fn pow<const C: u64>(mut self, mut n: Base) -> Self {
        let mut acc = Self::ONE;
        while n != 0 {
            if n & 1 == 1 {
                acc = acc.mul::<C>(self);
            }
            self = self.mul::<C>(self);
            n >>= 1;
        }
        acc
    }
    #[inline]
    pub fn at<const C: u64>(self, b: Self, x: Self) -> Self {
        self.add::<C>(b.sub::<C>(self).mul::<C>(x))
    }
    pub fn canonical<const C: u64>(self) -> bool {
        self.0.iter().all(|&a| a < modulus::<C>())
    }
}

pub struct Xof {
    reader: OutputReader,
    block: [u8; 64],
    offset: usize,
}

impl Xof {
    pub fn new(reader: OutputReader) -> Self {
        Self {
            reader,
            block: [0; 64],
            offset: 64,
        }
    }
    pub fn word(&mut self) -> u64 {
        if self.offset == 64 {
            self.reader.fill(&mut self.block);
            self.offset = 0;
        }
        let a = u64::from_le_bytes(self.block[self.offset..self.offset + 8].try_into().unwrap());
        self.offset += 8;
        a
    }
}

pub fn sample<const C: u64>(reader: &mut Xof, nonzero: bool) -> Base {
    loop {
        #[cfg(not(feature = "m127"))]
        let u = reader.word();
        #[cfg(feature = "m127")]
        let u = (((reader.word() as Base) << 64) | reader.word() as Base) & modulus::<C>();
        if u < modulus::<C>() && (!nonzero || u != 0) {
            return u;
        }
    }
}

pub fn extension<const C: u64>(reader: &mut Xof) -> E {
    E(std::array::from_fn(|_| sample::<C>(reader, false)))
}

// A reducible cubic has a root. Check X^(p^3) = X mod f and gcd(X^p-X,f)=1.
// Given the first check, a cubic is either irreducible or split into three
// distinct linear factors. Checking X^p != X excludes the latter.
#[cfg(not(feature = "m127"))]
pub fn irreducible<const C: u64>() -> bool {
    let x = E([0, 1, 0]);
    let p = modulus::<C>();
    let xp = x.pow::<C>(p);
    xp != x && xp.pow::<C>(p).pow::<C>(p) == x
}

#[cfg(feature = "m127")]
pub fn irreducible<const C: u64>() -> bool {
    modulus::<C>() % 4 == 3
}

pub fn eq_table<const C: u64>(point: &[E]) -> Vec<E> {
    let mut table = vec![E::ONE];
    for &z in point {
        let n = table.len();
        table.resize(2 * n, E::ZERO);
        for i in (0..n).rev() {
            let hi = table[i].mul::<C>(z);
            table[2 * i] = table[i].sub::<C>(hi);
            table[2 * i + 1] = hi;
        }
    }
    table
}
