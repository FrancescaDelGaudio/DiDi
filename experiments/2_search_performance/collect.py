#!/usr/bin/env python3
"""Fig. 5 / Fig. 6 (and the inputs of Fig. 11): parse every search log of run.sh.

Outputs in $OUTPUT_DIR/2_search_performance/:
  points.csv           every configuration: system, setup, config, recall10, qps, imbalance, bytes_per_query
  pareto.csv           Pareto front of each (system, setup)                      -> Fig. 5
  operating_points.csv fastest configuration with recall >= target (0.80/0.90/0.95/0.99), with its load
                       imbalance and bytes per query                              -> Fig. 6, Fig. 11
"""
import csv
import glob
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "common"))
import didi   # noqa: E402
import parse  # noqa: E402

OUT = os.path.join(os.environ["OUTPUT_DIR"], "2_search_performance")
TARGETS = [0.80, 0.90, 0.95, 0.99]
NAME = {"gp-ann": "GP-ANN*", "pyramid": "Pyramid*", "harmony": "Harmony", "cotra": "CoTra",
        "distributedann": "DistributedANN*"}
FIELDS = ["system", "setup", "config", "recall10", "qps", "imbalance", "bytes_per_query"]


def row(system, setup, p):
    return dict(system=NAME[system], setup=setup, config=p["config"], recall10=p["recall"], qps=round(p["qps"], 1),
                imbalance=None if p["imbalance"] is None else round(p["imbalance"], 3),
                bytes_per_query=None if p["bytes_per_query"] is None else round(p["bytes_per_query"], 1))


def main():
    points, fronts, ops = [], [], []
    for d in sorted(glob.glob(f"{OUT}/*/*_*n")):
        system, setup = d.split("/")[-2], d.split("/")[-1]
        ds, nodes = setup.rsplit("_", 1)
        e = didi.dataset(ds)
        pts = []
        for f in sorted(glob.glob(f"{d}/*.log")):
            pts += parse.parse_file(system, f, e["dim"], e["num_queries"])
        tag = f"{ds}-{nodes}"
        points += [row(system, tag, p) for p in pts]
        fronts += [row(system, tag, p) for p in parse.pareto(pts)]
        for t in TARGETS:
            p = parse.operating_point(pts, t)
            ops.append(dict(row(system, tag, p), target=t) if p else
                       dict(system=NAME[system], setup=tag, target=t, config="n/r"))
    for name, rows, fields in (("points", points, FIELDS), ("pareto", fronts, FIELDS),
                               ("operating_points", ops, ["target"] + FIELDS)):
        with open(f"{OUT}/{name}.csv", "w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=fields)
            w.writeheader()
            w.writerows(rows)
    print(f"{len(points)} points, {len(ops)} operating points -> {OUT}/{{points,pareto,operating_points}}.csv")


if __name__ == "__main__":
    main()
