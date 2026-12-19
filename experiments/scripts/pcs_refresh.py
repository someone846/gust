#!/usr/bin/env python3
"""Refresh the PCS comparison from verified runs and compatible local archives."""

from collections import defaultdict
from itertools import product
import json
from pathlib import Path
from statistics import median

from run import ROOT, read_rows
from summarize import dump, distribution

WORKSPACE = ROOT.parent.parent
ARCHIVE = WORKSPACE / "quasar-usenix-artifact/data/raw"
HYPERFOLD = WORKSPACE / "hyperfold-latest/results"
SIZES = (20, 22, 24, 26, 28, 30)
RATES = ("1/2", "1/4")
FIELDS = {
    "Goldilocks": ("Gust[RS]", "Gust[HFCRS]", "HyperFold[RS]", "WHIR"),
    "M127": ("Gust[HFC]", "HyperFold[QA]", "BaseFold[QA]", "BaseFold[random]",
             "ERA", "Brakedown", "QAPCS", "QAFold"),
    "F2^128": ("FRI-Binius", "Flock Ligerito"),
}
BASELINE_NAMES = {"whir": ("Goldilocks", "WHIR"), "binius": ("F2^128", "FRI-Binius"),
                  "flock": ("F2^128", "Flock Ligerito")}
GUST_NAMES = {"rs": "Gust[RS]", "hfc-rs": "Gust[HFCRS]", "hfc": "Gust[HFC]"}
METRICS = ("setup_ms", "commit_ms", "open_ms", "prove_ms", "verify_32_ms", "verify_32_wire_ms", "verify_1_wire_ms",
           "verify_32_container_ms", "verify_1_container_ms", "verify_32_parsed_ms", "verify_1_parsed_ms",
           "commit_bytes", "proof_bytes", "total_bytes", "total_kib", "rss_gib", "native_rbr_bits",
           "base_field_elements", "challenge_field_elements", "merkle_hashes")


def rel(path):
    try:
        return str(path.relative_to(ROOT))
    except ValueError:
        return str(Path("../..") / path.relative_to(WORKSPACE))


def aggregate(rows, source, cohort, boundary, scope, *, statistic="median", count=None, affinity=""):
    for r in rows:
        if r.get("commit_ms") not in (None, "") and r.get("open_ms") not in (None, ""):
            r.setdefault("prove_ms", float(r["commit_ms"]) + float(r["open_ms"]))
        if r.get("total_bytes") not in (None, ""):
            r["total_kib"] = float(r["total_bytes"]) / 1024
    if statistic == "mean":
        metrics = {key + "_mean": float(rows[0][key]) for key in METRICS
                   if rows[0].get(key) not in (None, "")}
    else:
        metrics = distribution(rows, METRICS)
    return dict(status="verified", data_origin=cohort, statistic=statistic,
                samples=count if count is not None else len(rows),
                verify_boundary=boundary, security_scope=scope, affinity=affinity,
                source=source, **metrics)


def timing(path):
    return median(float(r["verify_ms"]) for r in read_rows(path))


def accepted_metrics(folder):
    return [p.with_name("metrics.json") for p in sorted(folder.glob("sample-*/result.json"))
            if json.loads(p.read_text())["status"] == "ok"]


def gust_results():
    for folder in ("pcs-refresh-gold-half", "pcs-refresh-gold", "pcs-refresh-m127"):
        for path in sorted((ROOT / "raw" / folder).glob("*/config.json")):
            spec = json.loads(path.read_text())
            cfg = spec["config"]
            bits, base = cfg["log2_n"], cfg["base"]
            field = "M127" if cfg["domain"] == "m127" else "Goldilocks"
            rate = cfg.get("initial_rate", "1/2")
            samples = []
            failures = []
            for log in sorted(path.parent.glob("sample-*/attempt-*/result.json")):
                status = json.loads(log.read_text())["status"]
                if status != "ok":
                    failures.append((status, log))
                    continue
                sample = log.parent
                r, = read_rows(sample / "run.csv")
                root = read_rows(sample / "layers.csv")[0]
                assert int(root["n"]) == int(rate[2:]) * int(root["k"])
                verify_32 = timing(sample / "verify-32-wire.csv")
                r.update(verify_32_ms=verify_32, verify_32_wire_ms=verify_32,
                         verify_1_wire_ms=timing(sample / "verify-1-wire.csv"),
                         verify_1_container_ms=timing(sample / "verify-1-container.csv"),
                         verify_32_container_ms=timing(sample / "verify-32-container.csv"),
                         rss_gib=int(r["rss_kib"]) / 2**20)
                samples.append(r)
            key = (field, GUST_NAMES[base], rate, bits)
            if samples:
                scope = "prior S2 interactive model" if cfg["meets_100_bits_in_stated_model"] else "fixed query performance profile"
                row = aggregate(samples, rel(path.parent), "fresh", "wire proof, fixed public parameters",
                                scope, affinity=",".join(map(str, spec["cpus"])))
                yield key, dict(**row, config=cfg["id"], pow_bits=cfg["pow"],
                                root_sparse_weight=cfg["weights"][0],
                                modeled_interactive_bits=cfg.get("modeled_interactive_bits", ""),
                                challenge_field=f"{field}^{2 if field == 'M127' else 3}")
            elif failures:
                yield key, dict(status=failures[-1][0], source=rel(failures[-1][1]))


def native_results():
    for short, (field, system) in BASELINE_NAMES.items():
        for rate in RATES:
            suffix = rate[2:]
            new = ROOT / "raw" / f"pcs-refresh-{short}-r{suffix}"
            retry = ROOT / "raw" / f"pcs-refresh-{short}-r{suffix}-retry"
            for bits in SIZES:
                key = (field, system, rate, bits)
                cohort = "fresh"
                folder = new / f"{short}-n{bits}"
                paths = accepted_metrics(folder)
                retry_folder = retry / folder.name
                recovered = accepted_metrics(retry_folder)
                if recovered:
                    folder, paths = retry_folder, recovered
                if not paths and rate == "1/2":
                    histories = ("baselines-binius-single", "baselines", "baselines-resource-retry", "baselines-n28-retry")
                    for history in histories:
                        older = ROOT / "raw" / history / f"{short}-n{bits}"
                        paths = accepted_metrics(older)
                        if paths:
                            folder, cohort = older, "archive"
                            break
                if paths:
                    groups = defaultdict(list)
                    for p in paths:
                        result = json.loads((p.parent / "result.json").read_text())
                        argv = result.get("argv", [])
                        affinity = argv[2] if argv[0:2] == ["taskset", "-c"] else ""
                        groups[affinity, result.get("binary_sha256", "")].append(json.loads(p.read_text()))
                    (affinity, _), rows = max(groups.items(), key=lambda group: len(group[1]))
                    for r in rows:
                        assert r.get("initial_rate", rate) == rate
                        if "inverse_rate" in r:
                            assert int(r["inverse_rate"]) == int(suffix)
                        if short == "whir":
                            r["verify_1_wire_ms"] = r["verify_1_ms"]
                        r["rss_gib"] = r["process_hwm_kib"] / 2**20
                    boundary = {"whir": "native transcript verification", "binius": "native transcript verification",
                                "flock": "decoded object, separate parsed timings"}[short]
                    yield key, aggregate(rows, rel(folder), cohort, boundary, rows[0]["security_scope"],
                                         affinity=affinity)
                else:
                    attempts = sorted(folder.glob("*/result.json")) + sorted(retry_folder.glob("*/result.json"))
                    if attempts:
                        yield key, dict(status=json.loads(attempts[-1].read_text())["status"], source=rel(attempts[-1]))


def archive_results():
    source = HYPERFOLD / "hyperfold.csv"
    for r in read_rows(source):
        cohort = {"rs-goldilocks": ("Goldilocks", "HyperFold[RS]"),
                  "qa-m127": ("M127", "HyperFold[QA]")}.get(r["variant"])
        if cohort and r["r"] == "2" and int(r["k"]) in SIZES:
            row = {**r, "total_bytes": r["proof_bytes"], "verify_32_ms": r["verify_ms"],
                   "prove_ms": r["prover_ms"]}
            del row["proof_bytes"]
            yield (*cohort, "1/" + r["c"], int(r["k"])), aggregate(
                [row], rel(source), "archive", "decoded evaluation proof",
                "published interactive IOP parameter profile", statistic="mean", count="")
    source = HYPERFOLD / "basefold.csv"
    for r in read_rows(source):
        if r["variant"] == "qa-m127" and int(r["k"]) in SIZES:
            key = ("M127", "BaseFold[QA]", "1/2", int(r["k"]))
            if r["commit_ms"]:
                row = {**r, "total_bytes": r["proof_bytes"], "verify_32_ms": r["verify_ms"],
                       "rss_gib": r["peak_rss_gib"], "prove_ms": r["prover_ms"]}
                del row["proof_bytes"]
                yield key, aggregate([row], rel(source), "archive", "native proof verification",
                                     "published conditional profile", count=3, affinity="0-31")
            else:
                yield key, dict(status="source_memory_limit", source=rel(HYPERFOLD / "basefold.md"))
    archive = ARCHIVE / "pcs_m127_raw.csv"
    by_profile = defaultdict(list)
    for r in read_rows(archive):
        if r["scheme"] in ("QAPCS", "QAFold") and r["verified"] == "True" and r["status"] == "completed":
            by_profile[(r["scheme"], r["code_rate"], int(r["log_n"]))].append({
                **r, "commit_bytes": r["commitment_bytes"], "total_bytes": r["total_proof_bytes"],
                "verify_32_ms": r["verify_ms"], "rss_gib": int(r["peak_rss_kib"]) / 2**20,
            })
    for key, group in by_profile.items():
        yield ("M127", *key), aggregate(group, rel(archive), "archive", "native transcript verification",
                                        group[0]["security_model"])


def supplemental_results():
    paths = [path for folder in ("pcs-refresh-m127-baselines", "pcs-refresh-m127-baselines-retry")
             for path in sorted((ROOT / "raw" / folder).glob("*/result.json"))]
    for path in paths:
        r = json.loads(path.read_text())
        scheme = {"basefold": "BaseFold[random]", "qapcs": "QAPCS"}[r["scheme"]]
        key = ("M127", scheme, r["initial_rate"], r["bits"])
        if r["status"] != "ok":
            yield key, dict(status=r["status"], source=rel(path))
            continue
        raw = json.loads((path.parent / "metrics.json").read_text())
        rows = []
        for sample in raw["rows"]:
            rows.append({**sample, "verify_32_ms": sample["verify_ms"], "commit_bytes": sample["commitment_bytes"],
                         "total_bytes": sample["commitment_bytes"] + sample["proof_bytes"],
                         "rss_gib": raw["process_hwm_kib"] / 2**20})
        scope = "fixed queries from archived size template" if r["scheme"] == "basefold" else "native QAPCS parameter selection"
        yield key, aggregate(rows, rel(path.parent), "fresh", "native transcript verification", scope,
                             affinity=",".join(map(str, r["cpus"])))


def value(row, key):
    return row.get(f"{key}_{row.get('statistic', 'median')}")


def cell(v, missing="—"):
    return f"{v:,.2f}" if v is not None else missing


def missing(field, system, rate):
    if field == "M127":
        if system == "Brakedown":
            return ("excluded_rs_bottom" if rate == "1/2" else "no_non_rs_rate_profile",
                    "../../results/shepherding/revision/plonkish/plonkish_backend/src/util/code/brakedown.rs")
        if system == "ERA":
            return ("no_matched_non_rs_rate_profile", "../../era/src/bin/pcs_compare.rs")
        if system == "QAFold" and rate == "1/4":
            return ("native_rate_half_only",
                    "../../results/shepherding/revision/plonkish/plonkish_backend/src/pcs/multilinear/qafold.rs")
        if system == "BaseFold[QA]" and rate == "1/4":
            return ("archive_rate_half_only", "../../hyperfold-latest/results/basefold.md")
    return ("no_verified_sample", "")


def render_tables(rows):
    tex = ["% See pcs_refresh_results.csv for boundaries, statistics, and sources."]
    text = ["## Results by field and rate", "",
            "Each cell reports prove ms / verify ms / total KiB. Verify uses the 32-thread benchmark configuration. "
            "The CSV separately includes single-thread and container timings for Gust when measured. "
            "A dash denotes a cell without accepted data.", ""]
    for field, schemes in FIELDS.items():
        for rate in RATES:
            selected = [r for r in rows if r["field"] == field and r["initial_rate"] == rate]
            text.extend([f"### {field}, rate {rate}", "",
                         "| Scheme | 20 | 22 | 24 | 26 | 28 | 30 |",
                         "| --- | ---: | ---: | ---: | ---: | ---: | ---: |"])
            latex_field = field if field != "F2^128" else r"$F_{2^{128}}$"
            tex.extend([rf"\par\medskip\noindent\textbf{{{latex_field}, rate {rate}}}\par",
                        r"{\small\setlength{\tabcolsep}{4pt}\begin{tabular}{@{}lrrrr@{}}",
                        r"\hline", r"Scheme & $\log_2 N$ & Prove (ms) & Verify (ms) & Total (KiB) \\", r"\hline"])
            for scheme in schemes:
                subset = [r for r in selected if r["system"] == scheme]
                triples = [tuple(value(r, k) for k in ("prove_ms", "verify_32_ms", "total_kib")) for r in subset]
                cells = [" / ".join(cell(v) for v in triple) if any(v is not None for v in triple) else "—"
                         for triple in triples]
                text.append("| " + " | ".join([scheme, *cells]) + " |")
                for row, triple in zip(subset, triples):
                    if row["status"] == "verified":
                        columns = [scheme, str(row["bits"]), *(cell(v, r"\textemdash") for v in triple)]
                        tex.append(" & ".join(columns) + r" \\")
            tex.extend([r"\hline", r"\end{tabular}}"])
            text.append("")
    (ROOT / "tables/main-results.tex").write_text("\n".join(tex) + "\n")
    (ROOT / "processed/pcs_refresh_tables.md").write_text("\n".join(text) + "\n")


def summarize_refresh():
    records = dict((*archive_results(), *native_results(), *gust_results(), *supplemental_results()))
    rows = []
    for field, schemes in FIELDS.items():
        for scheme, rate, bits in product(schemes, RATES, SIZES):
            record = records.get((field, scheme, rate, bits))
            if record is None:
                status, source = missing(field, scheme, rate)
                record = dict(status=status, source=source)
            rows.append(dict(system=scheme, field=field, bits=bits, initial_rate=rate, threads=32, **record))
    dump(ROOT / "processed/pcs_refresh_results.csv", rows)
    dump(ROOT / "processed/pcs_refresh_coverage.csv", [
        {k: r.get(k, "") for k in ("system", "field", "bits", "initial_rate", "status", "data_origin",
                                 "statistic", "samples", "affinity", "source")} for r in rows
    ])
    render_tables(rows)


if __name__ == "__main__":
    summarize_refresh()
