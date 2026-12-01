#!/usr/bin/env python3
"""Fig. 9 / Table 3 — communication split (transfer / protocol / waiting) and throughput-gain bounds.

Inputs: the real runs of 3_time_breakdown and the replays of run.sh. Formulas: common/breakdown.py.
Table 3 bounds (Amdahl, upper bounds): removing a share s of the runtime raises throughput by at most
1/(1-s) - 1; columns RDMA (= RDMA gain on transfer), protocol, waiting.
Output: $OUTPUT_DIR/4_comm_replay/comm_split.csv
        (system, target, config, transfer, protocol, waiting, other_exchanges, rdma_gain,
         bound_rdma, bound_protocol, bound_waiting)
"""
import csv
import glob
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "common"))
import breakdown as B  # noqa: E402
import didi            # noqa: E402

ROOT = os.environ["OUTPUT_DIR"]
OUT = os.path.join(ROOT, "4_comm_replay")
BD = os.path.join(ROOT, "3_time_breakdown")
P = didi.load(os.path.join(HERE, "params.yaml"))["systems"]
read = lambda f: open(f, errors="replace").read()


def row(system, target, config, s, other=0.0):
    r = dict(system=system, target=target, config=config, transfer=s["transfer"], protocol=s["protocol"],
             waiting=s["waiting"], other_exchanges=other, rdma_gain=s["rdma_gain"])
    r.update(bound_rdma=B.amdahl_bound(s["rdma_gain"]), bound_protocol=B.amdahl_bound(s["protocol"]),
             bound_waiting=B.amdahl_bound(s["waiting"]))
    return r


def main():
    out = []
    for i, cfg in enumerate(P["GP-ANN*"]["configs"]):
        target = ["0.80", "0.90", "0.95", "0.99"][i]
        np_, ef = cfg.split(":")
        real = [read(f) for f in sorted(glob.glob(f"{BD}/gp-ann/real/rep*/gp_np{np_}_ef{ef}.log"))]
        comm = [read(f) for f in sorted(glob.glob(f"{OUT}/gp-ann/comm/rep*/gp_np{np_}_ef{ef}.log"))]
        rep = f"{OUT}/gp-ann/replay_gp_np{np_}_ef{ef}.log"
        if real and comm and os.path.exists(rep):
            b = B.gp_breakdown(real)
            tm, tr = B.replay_total(read(rep))
            out.append(row("GP-ANN*", target, f"nprobe={np_} ef={ef}", B.split(b["T"], b, B.gp_c_replay(comm), tm, tr)))
    for i, cfg in enumerate(P["Pyramid*"]["configs"]):
        target = ["0.80", "0.90", "0.95", "0.99"][i]
        k, ef = cfg.split(":")
        real = [read(f) for f in sorted(glob.glob(f"{BD}/pyramid/real/rep*/pyr_K{k}_ef{ef}.log"))]
        comm = [read(f) for f in sorted(glob.glob(f"{OUT}/pyramid/comm/rep*/pyr_K{k}_ef{ef}.log"))]
        rep = f"{OUT}/pyramid/replay_pyramid_K{k}_ef{ef}.log"
        if real and comm and os.path.exists(rep):
            b = B.pyramid_breakdown(real)
            tm, tr = B.replay_total(read(rep))
            out.append(row("Pyramid*", target, f"K={k} ef={ef}", B.split(b["T"], b, B.pyramid_c_replay(comm), tm, tr)))
    for target, cfg in zip(["0.80", "0.90", "0.93*"], P["DistributedANN*"]["configs"]):
        bw, l, h = cfg.split(":")
        prof = f"{BD}/distributedann/profiled/da_bw{bw}_h{h}_l{l}.log"
        rep = f"{OUT}/distributedann/replay_da_bw{bw}_L{l}_H{h}.log"
        if os.path.exists(prof) and os.path.exists(rep):
            d = B.da_profiled(read(prof))
            tm, tr = B.replay_total(read(rep))
            sync, _ = B.replay_total(read(rep), "sync")
            transfer, protocol = 100 * tm / d["T"], 100 * sync / d["T"]
            s = dict(transfer=transfer, protocol=protocol, waiting=d["waiting"], rdma_gain=100 * (tm - tr) / d["T"])
            out.append(row("DistributedANN*", target, f"BW={bw} H={h} L={l}", s,
                           other=d["comm_exchanges"] - transfer - protocol))
    os.makedirs(OUT, exist_ok=True)
    keys = ["system", "target", "config", "transfer", "protocol", "waiting", "other_exchanges", "rdma_gain",
            "bound_rdma", "bound_protocol", "bound_waiting"]
    with open(f"{OUT}/comm_split.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=keys)
        w.writeheader()
        for x in out:
            w.writerow({k: (round(v, 4) if isinstance(v, float) else v) for k, v in x.items()})
    print(f"{len(out)} rows -> {OUT}/comm_split.csv")


if __name__ == "__main__":
    main()
