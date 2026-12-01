#!/usr/bin/env python3
"""Fig. 11 — load imbalance at the recall targets: extra work on the busiest node, (L_max / L_mean - 1) x 100.

No runs of its own: reads $OUTPUT_DIR/2_search_performance/operating_points.csv (run
../2_search_performance/collect.py first). Work counters: see params.yaml and common/parse.py.
Output: $OUTPUT_DIR/6_load_balance/load_imbalance.csv (system, setup, target, config, extra_work_pct)
"""
import csv
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "common"))
import didi  # noqa: E402

SRC = os.path.join(os.environ["OUTPUT_DIR"], "2_search_performance", "operating_points.csv")
OUT = os.path.join(os.environ["OUTPUT_DIR"], "6_load_balance")
SETUPS = didi.load(next(p for p in (didi.ROOT / "experiments").glob("6_*/params.yaml")))["setups_in_figure"]

os.makedirs(OUT, exist_ok=True)
rows = []
for r in csv.DictReader(open(SRC)):
    if r["setup"] not in SETUPS:
        continue
    extra = None if r["config"] == "n/r" or not r.get("imbalance") else round((float(r["imbalance"]) - 1) * 100, 1)
    rows.append(dict(system=r["system"], setup=r["setup"], target=r["target"], config=r["config"], extra_work_pct=extra))
with open(f"{OUT}/load_imbalance.csv", "w", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=["system", "setup", "target", "config", "extra_work_pct"])
    w.writeheader()
    w.writerows(rows)
print(f"{len(rows)} rows -> {OUT}/load_imbalance.csv")
