#!/usr/bin/env python3
"""Build the auditable F128 paper artifact from accepted local runs.

This script never synthesizes a missing measurement. Missing Gust F128 runs,
1-core native-baseline verification, and phase profiles are emitted as explicit
unavailable rows with a reason.
"""
from __future__ import annotations
import csv, hashlib, json
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parents[1]
PROCESSED = ROOT / "processed"
RAW = ROOT / "raw"
SIZES = (22, 24, 26, 28)
SCHEMES = ("Gust[AddRS]", "FRI-Binius", "Flock Ligerito")


def read(path):
    with path.open(newline="") as f:
        return list(csv.DictReader(f))


def first_json(path):
    for p in sorted(path.glob("sample-*/result.json")):
        try:
            obj = json.loads(p.read_text())
        except Exception:
            continue
        if obj.get("status") == "ok":
            return p, obj
    return None, {}


def write(name, fields, rows):
    path = PROCESSED / name
    with path.open("w", newline="") as f:
        out = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        out.writeheader()
        out.writerows(rows)


def source_rows():
    rows = {}
    for r in read(PROCESSED / "pcs_refresh_results.csv"):
        if r.get("field") == "F2^128" and r.get("initial_rate") == "1/2" and int(r["bits"]) in SIZES:
            rows[(r["system"], int(r["bits"]))] = r
    return rows


def f(v):
    return "" if v in (None, "") else f"{float(v):.9g}"


def main():
    src = source_rows()
    main_fields = ["log2_n","scheme","field","initial_rate","security_model","target_bits","achieved_bits",
      "setup_failure","interactive_error","grinding_bits","equal_security_comparable","commit_s","open_s",
      "prove_s","verify_1_core_ms","verify_32_core_ms","proof_kib","rss_gib","commitment_bytes","opening_bytes",
      "samples","status","verify_boundary","source","revision","binary_sha256","reason"]
    main_rows = []
    for n in SIZES:
        for scheme in SCHEMES:
            r = src.get((scheme, n))
            if r is None:
                main_rows.append(dict(log2_n=n, scheme=scheme, field="F2^128", initial_rate="1/2",
                  security_model="unavailable", target_bits=100, equal_security_comparable="false",
                  status="unsupported", verify_boundary="", source="", reason="Gust has no F128 AddRS backend in this checkout"))
                continue
            folder = RAW / ("pcs-refresh-binius-r2" if scheme == "FRI-Binius" else "pcs-refresh-flock-r2") / f"{"binius" if scheme == "FRI-Binius" else "flock"}-n{n}"
            _, obj = first_json(folder)
            scope = r.get("security_scope", "")
            main_rows.append({
              "log2_n": n, "scheme": scheme, "field": "F2^128", "initial_rate": "1/2",
              "security_model": scope, "target_bits": 100, "achieved_bits": "",
              "setup_failure": "", "interactive_error": "", "grinding_bits": 0,
              "equal_security_comparable": "false", "commit_s": f(float(r["commit_ms_median"])/1000),
              "open_s": f(float(r["open_ms_median"])/1000), "prove_s": f(float(r["prove_ms_median"])/1000),
              "verify_1_core_ms": "", "verify_32_core_ms": f(r.get("verify_32_ms_median")),
              "proof_kib": f(r.get("total_kib_median")), "rss_gib": f(r.get("rss_gib_median")),
              "commitment_bytes": f(r.get("commit_bytes_median")), "opening_bytes": f(r.get("proof_bytes_median")),
              "samples": r.get("samples"), "status": r.get("status"),
              "verify_boundary": r.get("verify_boundary"), "source": r.get("source"),
              "revision": "binius:47675e19c86c0fb676f75437073a77af8e337938" if scheme == "FRI-Binius" else "flock:16a0e7a21db1d8d4f905cb9ecb2c593eb6cf7312",
              "binary_sha256": obj.get("binary_sha256", ""),
              "reason": "Native baseline security scope is not a complete single-opening PCS certificate"
            })
    write("binary_main_results.csv", main_fields, main_rows)

    rate_fields = ["log2_n","scheme","comparison","field","initial_rate","target_bits","security_model",
      "queries","open_s","verify_1_core_ms","verify_32_core_ms","proof_kib","commit_s","commitment_bytes",
      "status","equal_security_comparable","source","reason"]
    rate_rows = []
    for n in SIZES:
        for mode in ("fixed_rate", "rate_shifting"):
            rate_rows.append(dict(log2_n=n, scheme="Gust[AddRS]", comparison=mode, field="F2^128", initial_rate="1/2",
              target_bits=100, security_model="unavailable", status="unsupported", equal_security_comparable="false",
              reason="F128 AddRS implementation and verified opening are absent"))
    write("binary_rate_shifting.csv", rate_fields, rate_rows)

    phases = ["initial AddRS encoding","commitment Merkle tree","base-code refresh / local decomposition",
      "sparse parity generation","BEEP / sumcheck","claim-weight initialization and updates",
      "rank-one tracking / transpose","opening Merkle trees","Merkle authentication proof generation",
      "proof serialization"]
    bd_fields = ["log2_n","scheme","phase","time_ms","status","source","reason"]
    prover = []
    for n in (24, 28):
        for scheme in SCHEMES:
            r = src.get((scheme,n))
            if r:
                prover += [dict(log2_n=n, scheme=scheme, phase="Commit", time_ms=f(float(r["commit_ms_median"])), status="measured", source=r["source"], reason="native aggregate")]
                prover += [dict(log2_n=n, scheme=scheme, phase="Open", time_ms=f(float(r["open_ms_median"])), status="measured", source=r["source"], reason="native aggregate")]
            for phase in phases:
                if phase not in ("Commit", "Open"):
                    prover.append(dict(log2_n=n, scheme=scheme, phase=phase, status="unavailable", reason="driver does not export this phase"))
    write("binary_prover_breakdown.csv", bd_fields, prover)

    ver_phases = ["Transcript parsing","Merkle verification","folded oracle evaluation","generator-column evaluation",
      "sparse parity-column reconstruction","claim evaluation","terminal encoding and checks"]
    verifier=[]
    for n in (24,28):
        for scheme in SCHEMES:
            r=src.get((scheme,n))
            if r:
                verifier.append(dict(log2_n=n,scheme=scheme,phase="Verify 32-core native",time_ms=f(r.get("verify_32_ms_median")),status="measured",source=r["source"],reason=r.get("verify_boundary","")))
            verifier.append(dict(log2_n=n,scheme=scheme,phase="Verify 1-core",status="unavailable",reason="native driver exposes no pinned 1-core verification"))
            for phase in ver_phases:
                verifier.append(dict(log2_n=n,scheme=scheme,phase=phase,status="unavailable",reason="driver does not export this phase"))
    write("binary_verifier_breakdown.csv", bd_fields, verifier)

    proof_fields=["log2_n","scheme","component","bytes","status","source","reason"]
    proof=[]
    components=["Oracle roots","Field elements transmitted by queries","Merkle authentication hashes","Sumcheck messages","OOD evaluations","Terminal message","Other serialization overhead"]
    for n in (24,28):
        for scheme in SCHEMES:
            r=src.get((scheme,n))
            if r:
                proof += [dict(log2_n=n,scheme=scheme,component="Commitment",bytes=f(r.get("commit_bytes_median")),status="measured",source=r["source"]),dict(log2_n=n,scheme=scheme,component="Opening proof",bytes=f(r.get("proof_bytes_median")),status="measured",source=r["source"])]
            for c in components:
                proof.append(dict(log2_n=n,scheme=scheme,component=c,status="unavailable",reason="native output does not expose a verified component byte ledger"))
    write("binary_proof_breakdown.csv", proof_fields, proof)

    sec_fields=["scheme","field","log2_n","initial_rate","security_model","target_bits","achieved_bits","setup_failure","interactive_error","grinding_bits","equal_security_comparable","status","source","reason"]
    sec=[]
    for n in SIZES:
        for scheme in SCHEMES:
            r=src.get((scheme,n))
            if r:
                sec.append(dict(scheme=scheme,field="F2^128",log2_n=n,initial_rate="1/2",security_model=r.get("security_scope"),target_bits=100,achieved_bits="",setup_failure="",interactive_error="",grinding_bits=0,equal_security_comparable="false",status="verified_performance_only",source=r.get("source"),reason="native soundness scope does not certify complete PCS single-opening error"))
            else:
                sec.append(dict(scheme=scheme,field="F2^128",log2_n=n,initial_rate="1/2",security_model="unavailable",target_bits=100,grinding_bits=0,equal_security_comparable="false",status="unsupported",reason="no verified F128 implementation"))
    write("binary_security_comparison.csv",sec_fields,sec)

    cov_fields=["scheme","field","initial_rate","log2_n","status","samples","verified","equal_security_comparable","source","reason"]
    cov=[]
    for n in SIZES:
      for scheme in SCHEMES:
        r=src.get((scheme,n))
        cov.append(dict(scheme=scheme,field="F2^128",initial_rate="1/2",log2_n=n,status="verified" if r else "unsupported",samples=r.get("samples",0) if r else 0,verified="true" if r else "false",equal_security_comparable="false",source=r.get("source","") if r else "",reason="native sample verified" if r else "Gust F128 AddRS is not implemented"))
      for scheme,reason in [("Blaze","audited source supports a different input/PCS shape and no compatible F128 benchmark was found"),("Binary BaseFold / Plonky3","no verified driver for the requested F128 multilinear opening")]:
        cov.append(dict(scheme=scheme,field="F2^128",initial_rate="1/2",log2_n=n,status="not_included",samples=0,verified="false",equal_security_comparable="false",reason=reason))
    write("binary_coverage.csv",cov_fields,cov)

    fail_fields=["scope","scheme","log2_n","status","source","reason"]
    fails=[]
    for n in SIZES:
      fails.append(dict(scope="main",scheme="Gust[AddRS]",log2_n=n,status="unsupported",reason="Gust checkout has no F128 field/base-code implementation or verified AddRS path"))
      for scheme in ("FRI-Binius","Flock Ligerito"):
        fails.append(dict(scope="verify_1_core",scheme=scheme,log2_n=n,status="unavailable",source=src[(scheme,n)]["source"],reason="native benchmark driver reports 32-core verification only"))
    fails += [dict(scope="profiling",scheme=s,log2_n=n,status="unavailable",reason="no F128 phase instrumentation in accepted driver" ) for s in SCHEMES for n in (24,28)]
    fails += [dict(scope="baseline survey",scheme="Blaze",status="not_included",reason="no compatible F128 multilinear PCS benchmark verified"),dict(scope="baseline survey",scheme="Binary BaseFold / Plonky3",status="not_included",reason="no compatible F128 multilinear PCS benchmark verified")]
    fails.append(dict(scope="historical discrepancy",scheme="FRI-Binius",log2_n=28,status="unresolved",reason="this checkout contains 691.906 KiB, not the 3265 KiB value in the request. The latter has no source receipt in this workspace."))
    write("binary_failure_log.csv",fail_fields,fails)

    # Compact raw sample ledger and checksums, intentionally excluding proof binaries.
    raw_fields=["scheme","log2_n","sample","status","elapsed_s","rss_kib","binary_sha256","source","proof_sha256","verify_receipt"]
    proof_manifest = {}
    manifest_path = ROOT / "raw/binary-pcs/proof-sha256.csv"
    if manifest_path.exists():
        proof_manifest = {(r["scheme"], r["log2_n"], r["sample"]): r["proof_sha256"] for r in read(manifest_path)}
    raw=[]
    for n in SIZES:
      for scheme,short in (("FRI-Binius","binius"),("Flock Ligerito","flock")):
        folder=RAW/("pcs-refresh-binius-r2" if short=="binius" else "pcs-refresh-flock-r2")/f"{short}-n{n}"
        for p in sorted(folder.glob("sample-*/result.json")):
          obj=json.loads(p.read_text()); sample=p.parent.name
          proof=p.parent/"proof.bin"
          raw.append(dict(scheme=scheme,log2_n=n,sample=sample,status=obj.get("status"),elapsed_s=obj.get("elapsed_s"),rss_kib=(p.parent/"rss-kib.txt").read_text().strip() if (p.parent/"rss-kib.txt").exists() else "",binary_sha256=obj.get("binary_sha256"),source=str(p.relative_to(ROOT)),proof_sha256=hashlib.sha256(proof.read_bytes()).hexdigest() if proof.exists() else proof_manifest.get((scheme, str(n), sample), ""),verify_receipt=str((p.parent/"verify.csv").relative_to(ROOT)) if (p.parent/"verify.csv").exists() else ""))
    write("binary_raw_samples.csv",raw_fields,raw)

    (ROOT/"configs/binary-pcs-paper.json").write_text(json.dumps({
      "field":"F2^128","message_elements":"2^22,2^24,2^26,2^28","initial_rate":"1/2","target_bits":100,"grinding_bits":0,
      "prover_threads":32,"verifier_threads":[1,32],"warmup":1,"formal_samples":3,"input_and_point_seed":"recorded in native result receipts",
      "accepted_schemes":["Gust[AddRS]","FRI-Binius","Flock Ligerito"],"equal_security_comparable":False,
      "note":"Only baseline performance rows are populated. Gust F128 and 1-core baseline verification are explicit unavailable entries."}, indent=2)+"\n")

if __name__ == "__main__": main()
