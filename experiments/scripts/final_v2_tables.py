#!/usr/bin/env python3
"""Render concise Section 7 and appendix tables from final-v2 CSV."""

import csv
from pathlib import Path
from final_v2_parameters import SIZES, ROOT
from final_v2_results import NAMES

OUT=ROOT/"processed"


def rows():
    return list(csv.DictReader((OUT/"main_results_v2.csv").open()))


def val(r,k):
    x=r.get(k+"_median","")
    return "--" if x in ("","None") else f"{float(x)/1000:.2f}" if k in ("commit_ms","open_ms","prover_ms") else f"{float(x):.2f}"


def table(field, schemes):
    out=[r"\begin{table}[t]",r"\centering",r"\small",rf"\caption{{{field} PCS performance at initial rate $1/2$.}}",
         rf"\label{{tab:gust-v2-{field.lower()}}}",r"\begin{tabular}{llrrrrr}",r"\toprule",
         r"$\log_2 N$ & PCS & Commit (s) & Open (s) & Prover (s) & Verify (ms) & Proof (KiB) \\",r"\midrule"]
    for n in SIZES:
        for s in schemes:
            r=next((x for x in data if x["field"]==field and x["scheme"]==s and x["log2_n"]==str(n)),None)
            if not r: continue
            out.append(f"$2^{{{n}}}$ & {s} & {val(r,'commit_ms')} & {val(r,'open_ms')} & {val(r,'prover_ms')} & {val(r,'verify_ms')} & {val(r,'total_kib')} \\\\")
    return "\n".join(out+[r"\bottomrule",r"\end{tabular}",r"\end{table}"])


def pair_table():
    p=list(csv.DictReader((OUT/"rate_shifting_v2.csv").open()))
    out=[r"\begin{table}[t]",r"\centering",r"\small",
         r"\caption{Fixed-rate $\to$ rate-shifting Gust openings.}",r"\begin{tabular}{llrrrr}",r"\toprule",
         r"PCS & $\log_2 N$ & Queries & Open (s) & Verify (ms) & Proof (KiB) \\",r"\midrule"]
    for s in ("Gust[RS]","Gust[HFCRS]","Gust[HFCQA]","Gust[BaseFold]"):
        for n in SIZES:
            def get(metric):
                x=next((r for r in p if r["scheme"]==s and r["log2_n"]==str(n) and r["metric"]==metric),None)
                if not x or x["fixed_status"]!="verified" or x["shift_status"]!="verified": return "--$\\to$--"
                return x["fixed_rate"]+"$\\to$"+x["rate_shifting"]
            out.append(f"{s} & {n} & {get('queries')} & {get('open_ms')} & {get('verify_ms')} & {get('total_kib')} \\\\")
    return "\n".join(out+[r"\bottomrule",r"\end{tabular}",r"\end{table}"])


data=rows()
gold=table("Goldilocks",["Gust[RS]","Gust[HFCRS]"])
m127=table("M127",["Gust[HFCQA]","Gust[BaseFold]"])
section=r"""\section{Evaluation}
\subsection{Experimental Setup}
We use four message sizes $2^{22},2^{24},2^{26},2^{28}$ at initial rate $1/2$. Each new configuration has an independent warm-up and three formal samples on 32 pinned physical cores of one NUMA node. Prove is computed per sample as Commit plus Open, with Open including serialization. Verify parses the in-memory serialized proof and excludes disk I/O and setup. All accepted proofs pass verification. The common target is 100-bit single-opening interactive security with zero grinding.

\subsection{Gust Performance}
""" + gold + "\n\n" + m127 + r"""
\subsection{Effect of Rate Shifting}
""" + pair_table()
(ROOT/"Gust_Section7_Final.tex").write_text(section+"\n")
appendix=r"""\section{Experimental Appendix}
The appendix retains the same four message sizes at initial rate $1/2$ and supported initial-rate $1/4$ configurations. Unsupported native combinations remain explicitly marked in the CSV coverage ledger.
""" + "\n\n" + gold + "\n\n" + m127
(ROOT/"Gust_Experimental_Appendix_Final.tex").write_text(appendix+"\n")
