#!/usr/bin/env python3
"""Fig. 10 — MPI vs native RDMA (same protocol), DEEP100M on 8 nodes.

Per target and transport (medians over the repeats):
  communication time of the communication-only runs: GP-ANN* = last router (total - routing - search -
  merge of the rank that finishes routing last), Pyramid* = sender time in MPI_Send;
  saved = (comm MPI - comm RDMA) / T, with T the query-phase runtime of 3_time_breakdown;
  bound = protocol + RDMA gain on transfer of 4_comm_replay (the saving must stay below it);
  QPS of the real runs (GP-ANN*: 10,000 / slowest rank's query-phase time); for GP-ANN* also the estimate 1 / (T_MPI_real - saving) (Fig. 10a).
Output: $OUTPUT_DIR/5_native_rdma/rdma.csv
"""
import csv
import glob
import os
import statistics as st
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "common"))
import breakdown as B  # noqa: E402
import didi            # noqa: E402
import parse           # noqa: E402

ROOT = os.environ["OUTPUT_DIR"]
OUT = os.path.join(ROOT, "5_native_rdma")
P = didi.load(os.path.join(HERE, "params.yaml"))["systems"]
TARGETS = ["0.80", "0.90", "0.95", "0.99"]
NQ = 10000
read = lambda f: open(f, errors="replace").read()


def comm_split(system, cfgname):
    f = os.path.join(ROOT, "4_comm_replay", "comm_split.csv")
    if not os.path.exists(f):
        return None
    for r in csv.DictReader(open(f)):
        if r["system"] == system and r["config"] == cfgname:
            return float(r["protocol"]) + float(r["rdma_gain"])
    return None


def main():
    rows = []
    for system, slug, fname, cfgs in (("GP-ANN*", "gp-ann", "gp_np{0}_ef{1}.log", P["GP-ANN*"]["configs"]),
                                      ("Pyramid*", "pyramid", "pyr_K{0}_ef{1}.log", P["Pyramid*"]["configs"])):
        for target, cfg in zip(TARGETS, cfgs):
            a, b = cfg.split(":")
            name = f"nprobe={a} ef={b}" if slug == "gp-ann" else f"K={a} ef={b}"
            logs = lambda mode, v: [read(f) for f in sorted(glob.glob(f"{OUT}/{slug}/{mode}/{v}/rep*/" + fname.format(a, b)))]
            real_bd = [read(f) for f in sorted(glob.glob(f"{ROOT}/3_time_breakdown/{slug}/real/rep*/" + fname.format(a, b)))]
            if not real_bd or not logs("comm", "mpi"):
                continue
            if slug == "gp-ann":
                T = B.gp_breakdown(real_bd)["T"]
                c = {v: 1e3 * B.gp_c_replay(logs("comm", v)) for v in ("mpi", "rdma")}
                # one batch per process: T = query-phase time of the slowest rank (first 8 prof rows)
                bt = lambda t: max(r["total_s"] for r in B.gp_ranks(t)[:8])
                qps = {v: st.median(NQ / bt(t) for t in logs("real", v) if B.gp_ranks(t)) for v in ("mpi", "rdma")}
                t_mpi = st.median(bt(t) for t in logs("real", "mpi") if B.gp_ranks(t))
                est = NQ / (t_mpi - (c["mpi"] - c["rdma"]) / 1e3)
            else:
                T = B.pyramid_breakdown(real_bd)["T"]
                c = {v: 1e3 * B.pyramid_c_replay(logs("comm", v)) for v in ("mpi", "rdma")}
                qps = {v: st.median(p["qps"] for t in logs("real", v) for p in parse.pyramid(t, a, b, 96, NQ)) for v in ("mpi", "rdma")}
                est = None
            saved = 100 * (c["mpi"] - c["rdma"]) / (1e3 * T)
            rows.append(dict(system=system, target=target, config=name, T_ms=round(1e3 * T, 1),
                             comm_mpi_ms=round(c["mpi"], 2), comm_rdma_ms=round(c["rdma"], 2), saved_pct=round(saved, 2),
                             bound_pct=comm_split(system, name), qps_mpi=round(qps["mpi"]), qps_rdma=round(qps["rdma"]),
                             gain_pct=round(100 * (qps["rdma"] / qps["mpi"] - 1), 1),
                             qps_rdma_estimate=round(est) if est else None))
    os.makedirs(OUT, exist_ok=True)
    with open(f"{OUT}/rdma.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]) if rows else ["system"])
        w.writeheader()
        w.writerows(rows)
    print(f"{len(rows)} rows -> {OUT}/rdma.csv")


if __name__ == "__main__":
    main()
