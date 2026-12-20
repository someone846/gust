//! Query-based recursive F128 multilinear PCS.
//!
//! The commitment contains only Merkle roots.  An opening contains one root
//! per fold and a fixed number of Fiat--Shamir selected local witnesses.  The
//! verifier never receives or reconstructs the complete message.

use super::{BinaryAddRsCommitment, BinaryCommitment, BinaryOpening, F128};
use super::linear_sumcheck::{Proof as SumcheckProof, prove as prove_sumcheck, verify as verify_sumcheck};
use blake3::Hasher;

pub type Digest = [u8; 32];
const QUERIES: usize = 16;

fn hash(tag: &[u8], bytes: &[u8]) -> Digest { let mut h = Hasher::new(); h.update(tag); h.update(bytes); *h.finalize().as_bytes() }
fn elem(v: F128) -> [u8; 16] { v.to_le_bytes() }
fn leaf(i: usize, v: F128) -> Digest { let mut b = Vec::with_capacity(24); b.extend_from_slice(&(i as u64).to_le_bytes()); b.extend_from_slice(&elem(v)); hash(b"GUST-F128-RLEAF", &b) }
fn node(a: Digest, b: Digest) -> Digest { let mut x = [0u8; 64]; x[..32].copy_from_slice(&a); x[32..].copy_from_slice(&b); hash(b"GUST-F128-RNODE", &x) }

fn tree(values: &[F128]) -> (Digest, Vec<Vec<Digest>>) {
    assert!(!values.is_empty() && values.len().is_power_of_two());
    let mut level: Vec<_> = values.iter().enumerate().map(|(i, &v)| leaf(i, v)).collect();
    let mut levels = Vec::new();
    while level.len() > 1 { levels.push(level.clone()); level = level.chunks_exact(2).map(|p| node(p[0], p[1])).collect(); }
    (level[0], levels)
}
fn path(levels: &[Vec<Digest>], mut i: usize) -> Vec<Digest> { let mut p=Vec::with_capacity(levels.len()); for l in levels { p.push(l[i^1]); i >>= 1; } p }
fn check(root: Digest, i: usize, v: F128, siblings: &[Digest]) -> bool { let mut h=leaf(i,v); let mut j=i; for &s in siblings { h=if j&1==0 {node(h,s)} else {node(s,h)}; j>>=1; } h==root }
fn challenge(root: Digest, round: usize, n: usize) -> Vec<usize> { let mut out=Vec::with_capacity(QUERIES); for q in 0..QUERIES { let mut b=Vec::new(); b.extend_from_slice(&root); b.extend_from_slice(&(round as u64).to_le_bytes()); b.extend_from_slice(&(q as u64).to_le_bytes()); let d=hash(b"GUST-F128-RQUERY",&b); out.push((u64::from_le_bytes(d[..8].try_into().unwrap()) as usize)%n); } out }
fn generator_columns(code: &super::AdditiveRsCode, message_len: usize, indices: &[usize]) -> Vec<Vec<F128>> {
    let domain = code.domain_size();
    let mut weights = vec![F128::ZERO; domain * indices.len()];
    for (lane, &index) in indices.iter().enumerate() { weights[lane * domain + index] = F128::ONE; }
    code.transpose_interleaved(&mut weights, indices.len());
    (0..indices.len()).map(|lane| weights[lane * domain..lane * domain + message_len].to_vec()).collect()
}
fn mle_eval(mut values: Vec<F128>, point: &[F128]) -> Option<F128> {
    if values.len() != 1usize.checked_shl(point.len() as u32)? { return None; }
    for &z in point { let h=values.len()/2; for i in 0..h { values[i]=values[2*i]+z*(values[2*i]+values[2*i+1]); } values.truncate(h); }
    Some(values[0])
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Commitment { pub root: Digest, pub log_message: u8, pub codeword: BinaryCommitment }
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Witness { pub left: F128, pub right: F128, pub left_path: Vec<Digest>, pub right_path: Vec<Digest>, pub child_path: Vec<Digest> }
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct ParityClaim { pub opening: BinaryOpening, pub sumcheck: SumcheckProof }
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Opening { pub value: F128, pub roots: Vec<Digest>, pub witnesses: Vec<Vec<Witness>>, pub codeword_queries: Vec<ParityClaim> }

pub fn commit(message: &[F128]) -> Option<(Commitment, Vec<Vec<F128>>)> {
    if message.is_empty() || !message.len().is_power_of_two() { return None; }
    let (root, _) = tree(message);
    let code = BinaryAddRsCommitment::commit(message, message.len().trailing_zeros() as usize + 1);
    Some((Commitment {root, log_message:message.len().trailing_zeros() as u8, codeword:code.commitment().clone()}, Vec::new()))
}

pub fn open(message: &[F128], commitment: &Commitment, point: &[F128]) -> Option<Opening> {
    if message.len() != 1usize.checked_shl(commitment.log_message as u32)? { return None; }
    if point.len() != commitment.log_message as usize { return None; }
    let mut vectors=Vec::new(); vectors.push(message.to_vec()); let mut cur=message.to_vec();
    while cur.len()>1 { let z=point[vectors.len()-1]; cur=(0..cur.len()/2).map(|i| cur[2*i]+z*(cur[2*i]+cur[2*i+1])).collect(); vectors.push(cur.clone()); }
    let mut roots=Vec::new(); let mut witnesses=Vec::new();
    for r in 0..vectors.len()-1 { let (child, child_levels)=tree(&vectors[r+1]); roots.push(child); let (_, levels)=tree(&vectors[r]); let mut ws=Vec::new(); for i in challenge(if r==0 {commitment.root} else {roots[r-1]},r,vectors[r+1].len()) { ws.push(Witness {left:vectors[r][2*i],right:vectors[r][2*i+1],left_path:path(&levels,2*i),right_path:path(&levels,2*i+1),child_path:path(&child_levels,i)}); } witnesses.push(ws); }
    let code = BinaryAddRsCommitment::commit(message, commitment.codeword.log_domain_size as usize);
    let mut codeword_queries = Vec::new();
    let indices = challenge(commitment.codeword.root, 0, code.evaluations().len());
    let columns = generator_columns(code.code(), message.len(), &indices);
    for (i, coeff) in indices.into_iter().zip(columns) {
        let opening = code.open(i);
        let (_, sumcheck) = prove_sumcheck(&coeff, message, point)?;
        codeword_queries.push(ParityClaim { opening, sumcheck });
    }
    Some(Opening {value:cur[0], roots, witnesses, codeword_queries})
}

pub fn verify(c: &Commitment, point: &[F128], opening: &Opening) -> bool {
    if opening.witnesses.len()!=c.log_message as usize || opening.roots.len()!=opening.witnesses.len() || opening.codeword_queries.len()!=QUERIES { return false; }
    if point.len() != c.log_message as usize { return false; }
    let code = super::AdditiveRsCode::new(c.codeword.log_domain_size as usize, 1usize << c.log_message);
    let indices: Vec<_> = opening.codeword_queries.iter().map(|q| q.opening.index as usize).collect();
    let columns = generator_columns(&code, 1usize << c.log_message, &indices);
    for (q, coeff) in opening.codeword_queries.iter().zip(columns) {
        if !BinaryAddRsCommitment::verify(&c.codeword, &q.opening) { return false; }
        if !verify_sumcheck(q.opening.value, &q.sumcheck, point)
            || q.sumcheck.coeff_at_challenge != mle_eval(coeff, point).unwrap()
            || q.sumcheck.message_at_challenge != opening.value { return false; }
    }
    let mut parent=c.root;
    for r in 0..opening.witnesses.len() { let child=opening.roots[r]; let n=1usize << (c.log_message as usize-r-1); let z=point[r]; for (q,w) in opening.witnesses[r].iter().enumerate() { let i=challenge(parent,r,n)[q]; let folded=w.left+z*(w.left+w.right); if !check(parent,2*i,w.left,w.left_path.as_slice()) || !check(parent,2*i+1,w.right,w.right_path.as_slice()) || !check(child,i,folded,w.child_path.as_slice()) { return false; } } parent=child; }
    leaf(0, opening.value) == parent
}

#[cfg(test)]
mod tests { use super::*; #[test] fn generator_columns_match_encoding() { let code=super::super::AdditiveRsCode::new(6,32); let cols=generator_columns(&code,32,&[0,7,31,63]); for (q,&i) in [0usize,7,31,63].iter().enumerate() { for j in 0..32 { let mut b=vec![F128::ZERO;32]; b[j]=F128::ONE; assert_eq!(cols[q][j],code.encode(&b)[i]); } } } #[test] fn recursive_opening_is_succinct_and_tamper_evident() { let m=(0..256).map(|i|F128::new(i as u64,(i*3) as u64)).collect::<Vec<_>>(); let p=(0..8).map(|i|F128::new(i as u64+3,0)).collect::<Vec<_>>(); let (c,_)=commit(&m).unwrap(); let o=open(&m,&c,&p).unwrap(); assert!(o.witnesses.iter().all(|w|w.len()==QUERIES)); assert!(verify(&c,&p,&o)); let mut bad=o.clone(); bad.witnesses[0][0].left.lo^=1; assert!(!verify(&c,&p,&bad)); } }
