#!/usr/bin/env python3
"""Fig. 4 / Table 2: build time and peak memory per node of every index built with run.sh.

Build time = wall clock of run.sh (build_time.tsv). Peak memory per node = largest MaxRSS of the job's
steps, from Slurm accounting (sacct), as in the paper.
Output: $OUTPUT_DIR/1_index_construction/build.csv (system, dataset, nodes, seconds, peak_mem_gb, slurm_job)
"""
import csv
import glob
import os
import re
import subprocess

OUT = os.path.join(os.environ["OUTPUT_DIR"], "1_index_construction")


def to_gb(rss):
    m = re.match(r"([0-9.]+)([KMGT]?)", rss or "")
    if not m:
        return None
    return float(m[1]) * {"": 1 / 2**30, "K": 1 / 2**20, "M": 1 / 2**10, "G": 1, "T": 2**10}[m[2]]


def peak_mem_gb(job):
    if not job:
        return None
    try:
        res = subprocess.run(["sacct", "-j", job, "-n", "-P", "--format=MaxRSS"], capture_output=True, text=True)
    except FileNotFoundError:
        return None
    vals = [to_gb(x) for x in res.stdout.split()]
    vals = [v for v in vals if v]
    return round(max(vals), 1) if vals else None


rows = []
for f in sorted(glob.glob(f"{OUT}/*/*_*n/build_time.tsv")):
    r = next(csv.DictReader(open(f), delimiter="\t"))
    rows.append(dict(system=r["system"], dataset=r["dataset"], nodes=int(r["nodes"]), seconds=int(r["seconds"]),
                     peak_mem_gb=peak_mem_gb(r["slurm_job"]), slurm_job=r["slurm_job"]))
with open(f"{OUT}/build.csv", "w", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=["system", "dataset", "nodes", "seconds", "peak_mem_gb", "slurm_job"])
    w.writeheader()
    w.writerows(rows)
print(f"{len(rows)} builds -> {OUT}/build.csv")
