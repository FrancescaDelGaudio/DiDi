# CoTra — instrumentation patch

`instrumentation.patch` adds per-node profiling counters (query-time breakdown of Fig. 7) to the original
code; the algorithm is unchanged. `../../build_all.sh` applies it to a copy of the sources (build variant
`8p_prof`).
