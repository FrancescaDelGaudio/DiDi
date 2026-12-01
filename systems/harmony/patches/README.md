# Harmony — instrumentation patch

`instrumentation.patch` adds timers and per-team statistics to the original code, and the
communication-replay bench `bench/harmony_comm_replay.cpp`; the algorithm is unchanged.
`../../build_all.sh` applies it to a copy of the sources (build variant `instr`).
