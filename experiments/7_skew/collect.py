#!/usr/bin/env python3
"""Fig. 12 — QPS under query skew, compared at the same configuration (DEEP100M, 8 nodes).

Uniform baseline (p = 0) = per-configuration median of three measurements: the DEEP100M-8n sweep of
2_search_performance and the runs on uniform_rep1 and uniform_rep2. Every configuration is placed at its
recall on the uniform workload; the skewed QPS of the same configuration is reported next to it.
Output: $OUTPUT_DIR/7_skew/skew.csv
        (system, workload, p, config, recall_uniform, qps_uniform, recall, qps, qps_ratio)
"""
import csv
import glob
import os
import statistics as st
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "common"))
import parse  # noqa: E402

ROOT = os.environ["OUTPUT_DIR"]
OUT = os.path.join(ROOT, "7_skew")
SYSTEMS = ["gp-ann", "pyramid", "harmony", "cotra", "distributedann"]
NAME = {"gp-ann": "GP-ANN*", "pyramid": "Pyramid*", "harmony": "Harmony", "cotra": "CoTra",
        "distributedann": "DistributedANN*"}
WORKLOADS = {"r1a_p25": 0.25, "r1a_p50": 0.5, "r1a_p75": 0.75, "r1a_p100": 1.0}


def points(d, system):
    pts = {}
    for f in sorted(glob.glob(f"{d}/*.log")):
        for p in parse.parse_file(system, f, 96, 10000):
            pts[p["config"]] = p
    return pts


def main():
    rows = []
    for s in SYSTEMS:
        uni = [points(f"{ROOT}/2_search_performance/{s}/DEEP100M_8n", s)] + \
              [points(f"{OUT}/runs/{w}/{s}", s) for w in ("uniform_rep1", "uniform_rep2")]
        uni = [u for u in uni if u]
        base = {}
        for c in set().union(*uni) if uni else []:
            v = [u[c] for u in uni if c in u]
            base[c] = (st.median(x["recall"] for x in v), st.median(x["qps"] for x in v))
        for w, p in WORKLOADS.items():
            for c, x in points(f"{OUT}/runs/{w}/{s}", s).items():
                if c in base:
                    rows.append(dict(system=NAME[s], workload=w, p=p, config=c, recall_uniform=round(base[c][0], 4),
                                     qps_uniform=round(base[c][1], 1), recall=x["recall"], qps=round(x["qps"], 1),
                                     qps_ratio=round(x["qps"] / base[c][1], 3)))
    os.makedirs(OUT, exist_ok=True)
    keys = ["system", "workload", "p", "config", "recall_uniform", "qps_uniform", "recall", "qps", "qps_ratio"]
    with open(f"{OUT}/skew.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=keys)
        w.writeheader()
        w.writerows(rows)
    print(f"{len(rows)} rows -> {OUT}/skew.csv")


if __name__ == "__main__":
    main()
