#!/usr/bin/env python3
"""Bind the native executables' profiles to the final single-opening audit."""

from fractions import Fraction
from math import floor
import json
import subprocess
import sys

from distance import D, lg
from final_parameters import REPORTS, SIZES, TARGET
from parameters import GOLD, hfc_step
from run import REPO, fingerprint, read_rows, write_json


def decimal(value):
    f = Fraction(str(value))
    return D(f.numerator) / D(f.denominator)


def checked(record, setup, protocol, *, total=None):
    total = setup + protocol if total is None else total
    if total > D(2)**-TARGET:
        raise ValueError(f"Full interactive budget exceeded: {record['id']}")
    return record | {
        "setup_failure": setup, "protocol_failure": protocol, "total_failure": total,
        "achieved_bits": -lg(total), "equal_security_comparable": True,
    }


def case(name, bits, rate, **kwargs):
    return dict(id=f"{name}-n{bits}-r{rate}", scheme=name, log2_n=bits,
                initial_rate=f"1/{rate}", target_bits=TARGET, pow_bits=0, digest_bytes=32, **kwargs)


def main():
    work = REPO.parent
    shepherd = work / "results/shepherding"
    sys.path.insert(0, str(shepherd / "scripts"))
    from quasar_d3_security import main_record
    from security_parameters import audited_brakedown

    REPORTS.mkdir(parents=True, exist_ok=True)
    records = []
    quasar_records = [main_record(bits) for bits in SIZES]
    write_json(REPORTS / "quasar_parameters.json", quasar_records)
    distance_path = shepherd / "security/brakedown_distance_checks.json"
    distances = json.loads(distance_path.read_text())
    for inputs in quasar_records:
        n = inputs["log2_N"]
        record = case("quasar-d3", n, 2, field="M127", challenge_field="M127 (degree 1)",
                      security_model="single opening, interactive, strict-radius native oracle",
                      hash_function="BLAKE2s Merkle / Keccak-256 challenges", query_count=inputs["t"] + inputs["q"],
                      folding_parameters=f"QA rows 256; RFC depth {inputs['folding_depth']}",
                      parameter_source="security/final/quasar_parameters.json",
                      theorem_reference="Quasar D3 strict unique-decoding ledger (QA columns, RFC paths, field and setup terms)")
        records.append(checked(record, D(inputs["setup_error"]), D(inputs["conditional_iop_error"]),
                               total=D(inputs["total_error"])))

        audit = audited_brakedown(n)
        distance = distances[f"{n}/100"]
        if distance["row_log"] != audit["row_log"] or not all(
            level[graph]["passes"] for level in distance["levels"] for graph in ("a", "b")
        ):
            raise ValueError(f"Brakedown distance/shape validation failed at {n}")
        write_json(REPORTS / f"brakedown-n{n}-r2.json", {
            **audit, "distance_certificate": distance, "certificate_sha256": fingerprint(distance_path),
        })
        record = case("brakedown", n, 2, field="M127", challenge_field="M127 (degree 1)",
                      security_model="single opening, interactive, native oracle composition",
                      hash_function="BLAKE2s Merkle / Keccak-256 challenges", query_count=audit["column_queries"],
                      folding_parameters=f"row log {audit['row_log']}; one proximity test; audited recursive code",
                      parameter_source=f"security/final/brakedown-n{n}-r2.json",
                      theorem_reference="Brakedown calibrated distance and sampled proximity/evaluation bounds")
        records.append(checked(record, audit["distance_error"], audit["statistical_error"]-audit["distance_error"],
                               total=audit["statistical_error"]))

    whir = REPO / "compare-whir/target/release/hypershift-compare-whir"
    for bits, rate in [*((n, 2) for n in SIZES), (28, 4)]:
        params = json.loads(subprocess.check_output([whir, "audit-pow0", str(bits), str(rate.bit_length()-1), "110"]))
        if not params["zero_pow"]:
            raise ValueError("WHIR selected nonzero grinding")
        # Covers each binary fold, all OOD/combination/query events (including
        # both terms when native reporting takes their maximum), and termination.
        terms = 4*bits + 4*params["rounds"] + 16
        per_term_bits = floor(params["native_rbr_bits"]) - 1
        probability = D(terms)*D(2)**-per_term_bits
        parameter = f"whir-n{bits}-r{rate}.json"
        write_json(REPORTS / parameter, {**params, "driver_sha256": fingerprint(whir),
                   "calibration_target": 110, "union_terms_upper": terms, "per_term_bits_lower": per_term_bits})
        record = case("whir", bits, rate, field="Goldilocks", challenge_field="Goldilocks cubic, X^3-7",
                      security_model="single opening, interactive, union of WHIR RBR terms",
                      hash_function="BLAKE3", query_count=sum(params["queries"]),
                      folding_parameters=f"4 initial / 4 recursive; {params['terminal_variables']} terminal variables",
                      parameter_source=f"security/final/{parameter}",
                      theorem_reference="WHIR native RBR soundness, Johnson regime; union over all protocol events")
        records.append(checked(record, D(0), probability))

    for field, name, variant, ext in (("Goldilocks", "hyperfold-rs", "RS", "Goldilocks cubic, X^3-X-1"),
                                      ("M127", "hyperfold-qa", "QA_units", "M127 quadratic, X^2+1")):
        source = work / "hyperfold-latest" / "data" / f"{field.lower()}-parameters.csv"
        table = read_rows(source)
        for bits, rate in [*((n, 2) for n in SIZES), (28, 4)]:
            matches = [r for r in table if (r["backend"], r["mu"], r["r"], r["c"],
                      r["selection_profile"], r["analysis_only"]) ==
                       (variant, str(bits), "2", str(rate), "uniform", "False")]
            if not matches:
                records.append(case(name, bits, rate, field=field, challenge_field=ext,
                                     equal_security_comparable=False, availability="unsupported",
                                     reason="No compiled certificate for this backend and starting rate."))
                continue
            row, = matches
            setup = sum(Fraction(row[f"{term}_failure_upper_exact"]) for term in ("qa", "hfc"))
            protocol = sum(Fraction(row[f"{term}_failure_upper_exact"]) for term in ("algebra", "query"))
            total = Fraction(row["total_IOP_failure_upper_exact"])
            if setup + protocol != total or total > Fraction(1, 2**TARGET) or row["query_integer_power_checked"] != "True":
                raise ValueError("HyperFold certificate does not reconcile")
            parameter = f"{name}-n{bits}-r{rate}.json"
            write_json(REPORTS / parameter, {**row, "artifact_parameter_file_sha256": fingerprint(source)})
            record = case(name, bits, rate, field=field, challenge_field=ext,
                          security_model="single opening, interactive IOP plus commitment binding",
                          hash_function="BLAKE3", query_count=int(row["queries"]),
                          folding_parameters=f"binary; terminal log {row['mu0']}; depth {row['depth']}",
                          parameter_source=f"security/final/{parameter}", theorem_reference=row["certificate_version"])
            records.append(checked(record, decimal(setup), decimal(protocol), total=decimal(total)))

    source = work / "hyperfold-latest/results/basefold.csv"
    for row in read_rows(source):
        scheme = {"rs-goldilocks": ("basefold-rs", "Goldilocks", "Goldilocks cubic, X^3+3"),
                  "qa-m127": ("basefold-qa", "M127", "M127 quadratic, X^2+1")}.get(row["variant"])
        if not scheme or int(row["k"]) not in SIZES:
            continue
        name, field, ext = scheme
        bits = int(row["k"])
        records.append(case(name, bits, 2, field=field, challenge_field=ext,
                            security_model="native conditional ordinary knowledge soundness",
                            hash_function="BLAKE3", query_count=int(row["queries"]),
                            folding_parameters="binary; terminal log 6", parameter_source="HyperFold artifact results/basefold.csv",
                            theorem_reference="BaseFold native conditional profile: double Johnson, gamma=2^-24",
                            distance=row["distance"], native_query_budget="2^-102",
                            equal_security_comparable=False, setup_failure="unmodeled", protocol_failure="unmodeled",
                            total_failure="unmodeled", achieved_bits="unmodeled"))

    # The rate-flexible RS backend still uses the native conditional BaseFold
    # query prescription. Start from the length-256 RS bottom and bound the
    # code of each binary nonzero-diagonal mixing level.
    chain = [{"log_k": 6, "n": 256, "distance": 193, "setup_log2": None}]
    for bits in range(7, 29):
        last = chain[-1]
        distance, setup = hfc_step(last["n"], last["distance"], 2, GOLD, 110)
        chain.append(dict(log_k=bits, n=last["n"]*2, distance=distance, setup_log2=setup))
    relative = D(chain[-1]["distance"]) / chain[-1]["n"]
    gamma = D(2)**-24
    johnson = lambda radius: 1 - (1 - radius * (1-gamma)).sqrt()
    delta = min(johnson(johnson(relative)), (relative + 28*gamma)/3) - D("0.000001")
    miss = 1 - delta + 28*gamma
    queries = 1 + int(102 / -lg(miss))
    write_json(REPORTS / "basefold-rs-n28-r4.json", {
        "levels": chain, "relative_distance_lower": relative, "native_radius": delta,
        "native_miss_bound": miss, "query_bound": miss**queries, "queries": queries, "gamma": gamma,
    })
    records.append(case("basefold-rs", 28, 4, field="Goldilocks", challenge_field="Goldilocks cubic, X^3+3",
                        security_model="native conditional ordinary knowledge soundness",
                        hash_function="BLAKE3", query_count=queries, folding_parameters="binary; RS [256,64] bottom",
                        parameter_source="security/final/basefold-rs-n28-r4.json",
                        theorem_reference="Native double-Johnson query profile with binary mixing distance certificate",
                        equal_security_comparable=False, setup_failure="unmodeled", protocol_failure="unmodeled",
                        total_failure="unmodeled", achieved_bits="unmodeled"))

    for name, field, reason in (
        ("basefold-qa", "M127", "Native setup requires log_rate=1 and uses a systematic length-2k QA bottom."),
        ("brakedown", "M127", "Audited code and native driver's shape certificate require length 2k."),
        ("quasar-d3", "M127", "Native QA and RFC shapes both use expansion 2, with the certificate tied to that shape."),
    ):
        records.append(case(name, 28, 4, field=field, challenge_field="native",
                            equal_security_comparable=False, availability="unsupported", reason=reason))
    write_json(REPORTS / "native_profiles.json", records)
    print(f"{len(records)} native profiles and coverage decisions audited.")


if __name__ == "__main__":
    main()
