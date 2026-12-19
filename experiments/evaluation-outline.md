# Experimental Evaluation outline

1. **Evaluation questions and comparison contract**  
   State the code families, fields, initial rate, terminal dimensions and CPU policy. Present the two-adaptive-opening interactive bound, the ideal setup assumptions, and the native baseline security scopes before comparing times or proof sizes. Explain which verification calls include parsing and setup reconstruction.

2. **How does code choice affect end-to-end PCS costs?**  
   Present the Goldilocks results by starting rate and report the non-RS M127 comparison separately. The binary-domain baselines retain their native fields and parameters. Distinguish the baseline sampling units and timing boundaries in the table note. [Refreshed comparison](pcs-refresh.md).

3. **How much communication does rate shifting save?**  
   Compare S0 and S2 under the same code chain and commitment. Explain the stage-level distance, proximity, query shifts, and added parity work that changed opening time. Report any verifier regressions by code family.

4. **Which schedules offer a reasonable time and proof-size trade-off?**  
   Give measured Pareto frontiers. Show S0, S2 and S5, mark schedules with identical prefixes, and account for the larger early oracles in S5. Justify the chosen setup per family.

5. **When do finite-length distance estimates matter?**  
   Show the benefit of splitting support misses from cancellations. Report when the MDS shortening calculation improves the bound, when it gives the same query count, and when its binning makes it looser.

6. **Where do the prover and verifier save work?**  
   Explain the four paired HFC-RS variants, absolute refresh and transpose costs, and the normalized opening curve. Pair the independent and batched verifier plots with active-column counts and metadata. Separate empirical scaling from the complexity proof.

7. **How much setup and memory does this buy?**  
   Compare the seed-derived and materialized paths, including setup reuse and setup peak memory. Document the available folding geometries and the generic QA experiment. Conclude with results that remain unavailable, including independent security review and missing domain instantiations.
