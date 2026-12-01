#!/usr/bin/env python3
"""Configuration resolver for the DiDi experiment scripts.

Reads configs/datasets.yaml, configs/<system>/{index,search}.yaml, configs/operating_points.yaml and
experiments/<exp>/params.yaml, and prints what a shell launcher needs, one item per line.

  didi.py path    DATASET FIELD                 absolute path of a dataset file ($DATA_DIR + datasets.yaml)
  didi.py dataset DATASET                       KEY=VALUE lines (dim, metric, num_queries, size_m, every path)
  didi.py index   SYSTEM DATASET NODES          KEY=VALUE lines: index-construction parameters
  didi.py runs    SYSTEM DATASET NODES          one search run per line (format depends on the system)
  didi.py op      SYSTEM DATASET NODES TARGET   configuration of an operating point (empty if n/r)
  didi.py param   EXPERIMENT KEY.SUBKEY...      one value of experiments/<EXPERIMENT>/params.yaml
  didi.py exp-runs EXPERIMENT SYSTEM            configurations of experiments/<EXPERIMENT>/params.yaml (runs format)

Run formats: gp-ann "NPROBE EF", pyramid "K EF", harmony "NPROBE", cotra "EF", distributedann "BW H L".
Requires Python 3 with PyYAML.
"""
import math
import os
import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
CFG = ROOT / "configs"
SYSTEMS = ["gp-ann", "pyramid", "harmony", "cotra", "distributedann"]
OP_NAME = {"gp-ann": "GP-ANN*", "pyramid": "Pyramid*", "harmony": "Harmony", "cotra": "CoTra",
           "distributedann": "DistributedANN*"}


def load(path):
    with open(path) as f:
        return yaml.safe_load(f)


def die(msg):
    sys.exit(f"didi.py: {msg}")


def datasets():
    return load(CFG / "datasets.yaml")


def dataset(name):
    d = datasets()
    if name not in d:
        die(f"unknown dataset {name} (known: {', '.join(d)})")
    return d[name]


def size_m(name):  # DEEP10M -> 10, MSMARCO100M -> 100
    return int(re.search(r"(\d+)M$", name).group(1))


def family(name):  # DEEP10M -> DEEP
    return re.sub(r"\d+M$", "", name)


def data_dir():
    v = os.environ.get("DATA_DIR")
    if not v:
        die("DATA_DIR is not set (source env.sh)")
    return v


def kv(pairs):
    for k, v in pairs.items():
        print(f"{k}={v}")


def cmd_path(name, field):
    e = dataset(name)
    if field not in e:
        die(f"{name} has no field {field}")
    print(os.path.join(data_dir(), e[field]))


def cmd_dataset(name):
    e = dataset(name)
    out = {"DIM": e["dim"], "METRIC": e["metric"], "NUM_QUERIES": e["num_queries"], "SIZE_M": size_m(name)}
    for k, v in e.items():
        if k not in ("dim", "metric", "num_queries"):
            out[k.upper()] = os.path.join(data_dir(), v) if k != "harmony" else v
    kv(out)


def cmd_index(system, name, nodes):
    nodes = int(nodes)
    ix = load(CFG / system / "index.yaml")
    e = dataset(name)
    m = size_m(name)
    out = {}
    if system == "gp-ann":
        p = ix["partition"]
        out = dict(NUM_SHARDS=nodes, OVERLAP=p["overlap"], PARTITION_MODE=p["mode"], KAMINPAR=p["kaminpar"],
                   EPS=p["epsilon"][f"{m}M"], MEMORY_BUDGET_GB=p["memory_budget_gb"][f"{m}M"], METHOD=p["method"])
    elif system == "pyramid":
        c = ix["common"]
        out = dict(NUM_SUBHNSW=nodes, NUM_CENTROID=c["num_centroid"], MIPS=int(e["metric"] == "ip"),
                   MIPS_SAMPLE_N0=ix["mips"]["mips_sample_n0"], MIPS_REPLICA_R=ix["mips"]["mips_replica_r"],
                   SYMFIX=int(family(name) == "MSMARCO"))
    elif system == "harmony":
        n = m * 1_000_000
        out = dict(NLIST=int(math.isqrt(n)), OPT_LEVELS=ix["build"]["opt_levels"],
                   SUB_NPROBE_RATIO=ix["build"]["sub_nprobe_ratio"], METRIC=ix["build"]["metric"][family(name)])
    elif system == "cotra":
        b = ix["build"]
        out = dict(R=b["max_degree"], L=b["Lbuild"], B=b["search_dram_budget_gb"], M=b["build_dram_budget_gb"],
                   BUILD_THREADS=b["threads"], DIST_FN=b["metric"][family(name)], MILLION=m)
    elif system == "distributedann":
        s = ix["steps"]
        out = dict(K=s["1_clustering"]["K"][f"{m}M"], KMEANS_ITER=s["1_clustering"]["kmeans_iter"],
                   KMEANS_TOL=s["1_clustering"]["kmeans_tol"], EPSILON=s["1_clustering"]["epsilon"],
                   MAX_REPLICAS=s["1_clustering"]["max_replicas"], REPLICA_R=s["1_clustering"]["replica_r"],
                   R=s["2_cluster_graphs"]["R"], L=s["2_cluster_graphs"]["L"], ALPHA=s["2_cluster_graphs"]["alpha"],
                   PASSES=s["2_cluster_graphs"]["passes"], PQ_M=s["4_pq"]["m"], PQ_TRAIN=s["4_pq"]["train_size"],
                   PQ_ITERS=s["4_pq"]["iters"], HEAD_FRAC=s["5_head_index"]["head_frac"],
                   HEAD_M=s["5_head_index"]["M"], HEAD_EFC=s["5_head_index"]["ef_construction"],
                   HEAD_METHOD=s["5_head_index"]["method"], METRIC=ix["metric"][family(name)])
    else:
        die(f"unknown system {system}")
    kv(out)


def runs(system, name, nodes):
    nodes = int(nodes)
    s = load(CFG / system / "search.yaml")
    setup = s["setups"].get(name)
    if not isinstance(setup, dict) or nodes not in setup:
        die(f"{system}: no search runs for {name} on {nodes} nodes")
    v = setup[nodes]
    if system == "gp-ann":
        return [r.replace(":", " ") for r in v]
    if system == "pyramid":
        grid = [x for row in s["grids"]["standard"] for x in row]
        return [r.replace(":", " ") for r in grid + v["extra"]]
    if system in ("harmony", "cotra"):
        return [str(x) for x in v]
    if system == "distributedann":
        g = s["grids"][v]
        if "runs" in g:  # "BW:H:L"
            return [r.replace(":", " ") for r in g["runs"]]
        if g["L"] == "max(400, BW)":
            return [f"{bw} {h} {max(400, bw)}" for bw in g["BW"] for h in g["H"]]
        return [f"{bw} {h} {l}" for bw in g["BW"] for h in g["H"] for l in g["L"]]
    die(f"unknown system {system}")


def cmd_runs(system, name, nodes):
    print("\n".join(runs(system, name, nodes)))


def cmd_op(system, name, nodes, target):
    ops = load(CFG / "operating_points.yaml")["points"]
    v = ops[OP_NAME[system]].get(f"{name}-{nodes}n", {}).get(f"{float(target):.2f}")
    if v is None or v == "n/r":
        return
    cfg = v.split("|")[0]
    vals = dict(re.findall(r"(\w+)=(\d+)", cfg))
    order = {"gp-ann": ["nprobe", "ef"], "pyramid": ["K", "ef"], "harmony": ["nprobe"], "cotra": ["ef"],
             "distributedann": ["BW", "H", "L"]}[system]
    print(" ".join(vals[k] for k in order))


def cmd_exp_runs(exp, system):
    """configurations of experiments/<exp>/params.yaml for one system, in the format of `runs`."""
    d = load(next((ROOT / "experiments").glob(f"{exp}*/params.yaml")))["systems"][OP_NAME[system]]["configs"]
    vals = d.values() if isinstance(d, dict) else d
    for v in vals:
        v = str(v)
        if system == "distributedann":  # params use BW:L:H, runs use "BW H L"
            bw, l, h = v.split(":")
            v = f"{bw}:{h}:{l}"
        print(v.replace(":", " "))


def cmd_param(exp, keys):
    d = load(next((ROOT / "experiments").glob(f"{exp}*/params.yaml")))
    for k in keys.split("."):
        d = d[k]
    print(" ".join(map(str, d)) if isinstance(d, list) else d)


def main(argv):
    if len(argv) < 2:
        die(__doc__)
    cmd, args = argv[1], argv[2:]
    table = {"path": cmd_path, "dataset": cmd_dataset, "index": cmd_index, "runs": cmd_runs, "op": cmd_op,
             "param": cmd_param, "exp-runs": cmd_exp_runs}
    if cmd not in table:
        die(f"unknown command {cmd}\n{__doc__}")
    table[cmd](*args)


if __name__ == "__main__":
    main(sys.argv)
