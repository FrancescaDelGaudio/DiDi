#!/usr/bin/env python3
"""Fig. 7 — query-time breakdown (% of the query-phase runtime) from the logs of run.sh.

DistributedANN*'s communication needs the transfer-only replay of 4_comm_replay (to separate the exchange
time from its transfer and protocol parts); without it, its communication is reported as one share.
Formulas: common/breakdown.py.
Output: $OUTPUT_DIR/3_time_breakdown/breakdown.csv
        (system, target, config, qps, routing, search, merge, communication, other)
"""
import csv
import glob
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "common"))
import breakdown as B  # noqa: E402
import didi            # noqa: E402

OUT = os.path.join(os.environ["OUTPUT_DIR"], "3_time_breakdown")
P = didi.load(os.path.join(HERE, "params.yaml"))["systems"]
NQ = 10000
read = lambda f: open(f, errors="replace").read()


def rows():
    out = []
    gp = P["GP-ANN*"]["configs"]
    for target, cfg in gp.items():
        np_, ef = cfg.split(":")
        real = [read(f) for f in sorted(glob.glob(f"{OUT}/gp-ann/real/rep*/gp_np{np_}_ef{ef}.log"))]
        if real:
            b = B.gp_breakdown(real)
            out.append(dict(system="GP-ANN*", target=target, config=f"nprobe={np_} ef={ef}", qps=NQ / b["T"],
                            routing=b["routing"], search=b["search"], merge=b["merge"],
                            communication=100 - b["routing"] - b["search"] - b["merge"], other=0.0))
    for target, cfg in P["Pyramid*"]["configs"].items():
        k, ef = cfg.split(":")
        real = [read(f) for f in sorted(glob.glob(f"{OUT}/pyramid/real/rep*/pyr_K{k}_ef{ef}.log"))]
        if real:
            b = B.pyramid_breakdown(real)
            out.append(dict(system="Pyramid*", target=target, config=f"K={k} ef={ef}", qps=NQ / b["T"],
                            routing=b["routing"], search=b["search"], merge=0.0,
                            communication=100 - b["routing"] - b["search"], other=0.0))
    prof = f"{OUT}/cotra/prof/cotra_sweep.log"
    if os.path.exists(prof):
        shares = B.cotra_breakdown(read(prof), 8)
        base = {p["config"]: p["qps"] for p in __import__("parse").cotra(read(f"{OUT}/cotra/base/cotra_sweep.log"), NQ)} \
            if os.path.exists(f"{OUT}/cotra/base/cotra_sweep.log") else {}
        for target, ef in P["CoTra"]["configs"].items():
            s = shares.get(str(ef))
            if s:
                out.append(dict(system="CoTra", target=target, config=f"ef={ef}", qps=base.get(f"ef={ef}"), other=0.0, **s))
    for target, cfg in P["DistributedANN*"]["configs"].items():
        bw, l, h = cfg.split(":")
        f = f"{OUT}/distributedann/profiled/da_bw{bw}_h{h}_l{l}.log"
        if not os.path.exists(f):
            continue
        d = B.da_profiled(read(f))
        out.append(dict(system="DistributedANN*", target=target, config=f"BW={bw} H={h} L={l}", qps=NQ / d["T"],
                        routing=d["routing"], search=d["search"], merge=d["merge"],
                        communication=d["waiting"] + d["comm_exchanges"], other=d["other"]))
    return out


def main():
    r = rows()
    keys = ["system", "target", "config", "qps", "routing", "search", "merge", "communication", "other"]
    with open(f"{OUT}/breakdown.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=keys)
        w.writeheader()
        for x in r:
            w.writerow({k: (round(v, 3) if isinstance(v, float) else v) for k, v in x.items()})
    print(f"{len(r)} rows -> {OUT}/breakdown.csv")


if __name__ == "__main__":
    main()
