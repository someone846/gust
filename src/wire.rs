use crate::{
    CodeConfig, Commitment, E, Params, Profile, Result,
    field::{BASE_BYTES, Base, EXT_BYTES, modulus},
    merkle::{Digest, Paths, decode_leaf},
};
use std::{fs, io, path::Path};

pub struct Reader<'a>(pub &'a [u8]);

impl<'a> Reader<'a> {
    pub fn take(&mut self, n: usize) -> Result<&'a [u8]> {
        let (a, b) = self.0.split_at_checked(n).ok_or("truncated input")?;
        self.0 = b;
        Ok(a)
    }
    pub fn elem<const C: u64>(&mut self) -> Result<E> {
        let a = self.take(EXT_BYTES)?;
        let v = E(std::array::from_fn(|i| {
            Base::from_le_bytes(a[BASE_BYTES * i..BASE_BYTES * (i + 1)].try_into().unwrap())
        }));
        if !v.canonical::<C>() {
            return Err("noncanonical extension element");
        }
        Ok(v)
    }
    pub fn elems<const C: u64, const N: usize>(&mut self) -> Result<[E; N]> {
        let mut es = [E::ZERO; N];
        for a in &mut es {
            *a = self.elem::<C>()?;
        }
        Ok(es)
    }
    pub fn digest(&mut self) -> Result<Digest> {
        Ok(self.take(32)?.try_into().unwrap())
    }
    pub fn nonce(&mut self) -> Result<u64> {
        Ok(u64::from_le_bytes(self.take(8)?.try_into().unwrap()))
    }
    pub fn paths<const C: u64>(
        &mut self,
        words: usize,
        unique: usize,
        count: usize,
    ) -> Result<Paths> {
        let width = words * BASE_BYTES;
        let leaves = (0..unique)
            .map(|_| decode_leaf::<C>(self.take(width)?))
            .collect::<Result<_>>()?;
        let nodes = (0..count).map(|_| self.digest()).collect::<Result<_>>()?;
        Ok(Paths { leaves, nodes })
    }
    pub fn finish(self) -> Result<()> {
        if self.0.is_empty() {
            Ok(())
        } else {
            Err("trailing bytes")
        }
    }
}

pub fn elems(out: &mut Vec<u8>, es: &[E]) {
    for e in es {
        for a in e.0 {
            out.extend(a.to_le_bytes());
        }
    }
}
pub fn paths(out: &mut Vec<u8>, width: usize, paths: &Paths) {
    for leaf in &paths.leaves {
        for &a in &leaf[..width] {
            out.extend(a.to_le_bytes());
        }
    }
    for node in &paths.nodes {
        out.extend(node);
    }
}

pub fn commitment(c: &Commitment) -> Vec<u8> {
    let mut out = c.root.to_vec();
    elems(&mut out, &c.binding);
    out
}
pub fn decode_commitment<const C: u64>(bytes: &[u8]) -> Result<Commitment> {
    let mut r = Reader(bytes);
    let c = Commitment {
        root: r.digest()?,
        binding: r.elems::<C, 2>()?,
    };
    r.finish()?;
    Ok(c)
}

pub struct Instance<const C: u64> {
    pub pp: Params<C>,
    pub commitment: Commitment,
    pub point: Vec<E>,
    pub value: E,
    pub proof: Vec<u8>,
}
pub fn write_instance<const C: u64>(
    path: &Path,
    pp: &Params<C>,
    c: &Commitment,
    point: &[E],
    value: E,
    proof: &[u8],
) -> io::Result<()> {
    let config = pp.config();
    let slots = pp.profile.rounds().max(5);
    let mut out = if slots == 6 {
        b"GUST0004"
    } else if pp.inflation.is_some() {
        b"GUST0003"
    } else if config == CodeConfig::default() {
        b"HSIFT001"
    } else {
        b"HSIFT002"
    }
    .to_vec();
    out.extend(modulus::<C>().to_le_bytes());
    out.extend([pp.profile.bits, pp.profile.pow]);
    out.extend(pp.seed);
    if config != CodeConfig::default() || pp.inflation.is_some() {
        out.extend(config.encode(slots));
    }
    if let Some(schedule) = pp.inflation {
        out.extend(schedule.encode(slots));
    }
    out.extend(commitment(c));
    elems(&mut out, point);
    elems(&mut out, &[value]);
    out.extend(proof);
    fs::write(path, out)
}
pub fn read_instance<const C: u64>(data: &[u8]) -> Result<Instance<C>> {
    let mut r = Reader(data);
    let version = r.take(8)?;
    let extended = version == b"GUST0004";
    let scheduled = extended || version == b"GUST0003";
    if !scheduled && version != b"HSIFT001" && version != b"HSIFT002"
        || Base::from_le_bytes(r.take(BASE_BYTES)?.try_into().unwrap()) != modulus::<C>()
    {
        return Err("wrong container version or domain");
    }
    let profile = r.take(2)?;
    if extended != (profile[0] == 30) {
        return Err("noncanonical schedule size");
    }
    let slots = if extended { 6 } else { 5 };
    let seed = r.take(32)?.try_into().unwrap();
    let config = if scheduled || version == b"HSIFT002" {
        let config = CodeConfig::decode(r.take(2 + 2 * slots)?)?;
        if !scheduled && config == CodeConfig::default() {
            return Err("noncanonical legacy config");
        }
        config
    } else {
        CodeConfig::default()
    };
    let schedule = if scheduled {
        use crate::InflationSchedule;
        Some(InflationSchedule::decode(r.take(3 * slots)?, slots))
    } else {
        None
    };
    let pp = Params::<C>::setup_for_verification(
        Profile {
            bits: profile[0],
            pow: profile[1],
        },
        seed,
        config,
        schedule,
    )?;
    let commitment = decode_commitment::<C>(r.take(32 + 2 * EXT_BYTES)?)?;
    let point = (0..pp.profile.bits)
        .map(|_| r.elem::<C>())
        .collect::<Result<_>>()?;
    let value = r.elem::<C>()?;
    Ok(Instance {
        pp,
        commitment,
        point,
        value,
        proof: r.0.to_vec(),
    })
}
