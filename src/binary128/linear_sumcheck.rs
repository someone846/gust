//! Batched multilinear linear-claim sumcheck over F128.
//!
//! This proves `claim = sum_x coeff[x] * message[x]`.  It is the consistency
//! layer used to bind an Additive-RS parity query to the committed message.

use super::F128;

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Proof { pub rounds: Vec<[F128; 3]>, pub coeff_at_challenge: F128, pub message_at_challenge: F128 }

fn eval(c: &[F128], m: &[F128], t: F128) -> F128 {
    c.iter().zip(m).fold(F128::ZERO, |s, (&a, &b)| s + a * b)
}

pub fn prove(coeff: &[F128], message: &[F128], challenges: &[F128]) -> Option<(F128, Proof)> {
    if coeff.len() != message.len() || coeff.is_empty() || !coeff.len().is_power_of_two() { return None; }
    let claim = eval(coeff, message, F128::ZERO);
    if challenges.len() != coeff.len().trailing_zeros() as usize { return None; }
    let mut c = coeff.to_vec(); let mut m = message.to_vec(); let mut rounds = Vec::new();
    while c.len() > 1 {
        let h = c.len()/2;
        let mut p = [F128::ZERO; 3];
        let g = F128::generator();
        for i in 0..h { let c0=c[2*i]; let c1=c[2*i+1]; let m0=m[2*i]; let m1=m[2*i+1]; p[0] += c0*m0; p[1] += c1*m1; p[2] += (c0 + g*(c0+c1))*(m0 + g*(m0+m1)); }
        rounds.push(p);
        let r = challenges[rounds.len()-1];
        c = (0..h).map(|i| c[2*i] + r*(c[2*i+1]+c[2*i])).collect();
        m = (0..h).map(|i| m[2*i] + r*(m[2*i+1]+m[2*i])).collect();
    }
    Some((claim, Proof { rounds, coeff_at_challenge:c[0], message_at_challenge:m[0] }))
}

pub fn verify(claim: F128, proof: &Proof, challenges: &[F128]) -> bool {
    if proof.rounds.len() != challenges.len() { return false; }
    let mut running = claim;
    for (&r, p) in challenges.iter().zip(&proof.rounds) {
        if p[0] + p[1] != running { return false; }
        let g = F128::generator();
        let l0 = (r+F128::ONE)*(r+g) * (g.inv());
        let l1 = r*(r+g) * (F128::ONE+g).inv();
        let lg = r*(r+F128::ONE) * (g*(g+F128::ONE)).inv();
        running = l0*p[0] + l1*p[1] + lg*p[2];
    }
    running == proof.coeff_at_challenge * proof.message_at_challenge
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn honest_and_tampered_claims() {
        let c=(0..16).map(|i|F128::new(i+1,0)).collect::<Vec<_>>();
        let m=(0..16).map(|i|F128::new(i*7+3,0)).collect::<Vec<_>>();
        let z=(0..4).map(|i|F128::new(i+9,0)).collect::<Vec<_>>();
        let (claim,p)=prove(&c,&m,&z).unwrap();
        assert!(verify(claim,&p,&z));
        let mut bad=p.clone(); bad.rounds[0][0].lo^=1; assert!(!verify(claim,&bad,&z));
    }
}
