"""Parsers of the run logs written by experiments/common/launch.sh.

Every function takes the text of one log and returns a list of points
  {"config": str, "recall": float, "qps": float, "imbalance": float|None, "bytes_per_query": float|None}
(CoTra logs hold a whole ef sweep, the others one configuration).

Load imbalance = L_max / L_mean over nodes; bytes per query = inter-node payload.
Formulas of the paper (exp_eval/docs/load_comm_tables.py):
  GP-ANN*          load = searches per rank; bytes = remote requests x ((4d + 20) + (8k + 24))
  Pyramid*         load = tasks per shard; bytes = task msgs x task size + result msgs x result size
  Harmony          load = compared vectors per team; bytes = 4 B per compared vector (partial distances)
                   + workers x nq x (4d + 8 nprobe + 2 x 8 + 4) + teams x nq x k x 12
  CoTra            load = core participations per node; bytes = RDMA bytes written + read
  DistributedANN*  load = score_imbalance (shard scoring time, max/mean per round); bytes = measured
"""
import re

K = 10


def imbalance(loads):
    loads = [float(x) for x in loads]
    return max(loads) / (sum(loads) / len(loads)) if loads else None


def gp(text, nprobe, ef, dim, nq):
    r = re.search(r"recall@10 \(ID overlap\) ([0-9.]+)", text)
    q = re.search(r"Query QPS ([0-9.]+)", text)
    if not (r and q):
        return []
    ranks = re.findall(r"remote_requests_received=(\d+) local_requests_resolved=\d+ searches_on_rank=(\d+)", text)
    remote = sum(int(a) for a, _ in ranks)
    return [dict(config=f"nprobe={nprobe} ef={ef}", recall=float(r[1]), qps=float(q[1]),
                 imbalance=imbalance([s for _, s in ranks]),
                 bytes_per_query=remote * ((4 * dim + 20) + (8 * K + 24)) / nq)]


def pyramid(text, k, ef, dim, nq):
    q = re.search(r"#\[timer\] query_phase_wall_s=[0-9.eE+-]+ .*?qps=([0-9.eE+-]+)", text)
    rec = None
    m = re.search(r"time \|\| recall\n(?:#[^\n]*\n)*[0-9.eE+-]+ ([0-9.]+)", text)  # a prof line may sit in between
    if m:
        rec = float(m[1])
    if not (q and rec is not None):
        return []
    tasks = re.findall(r"^#\[prof \] slave\S* .*?tasks=(\d+)", text, re.M)
    comm = 0
    for a, b in re.findall(r"^#\[prof \] sender .*?task_msgs=(\d+) task_B=(\d+)", text, re.M):
        comm += int(a) * int(b)
    for a, b in re.findall(r"^#\[prof \] receiver .*?result_msgs=(\d+) result_B=(\d+)", text, re.M):
        comm += int(a) * int(b)
    return [dict(config=f"K={k} ef={ef}", recall=rec, qps=float(q[1]), imbalance=imbalance(tasks),
                 bytes_per_query=comm / nq)]


def harmony(text, nprobe, dim, nq_default):
    r = re.search(r"recall: ([0-9.]+)", text)
    t = re.search(r" query_time: ([0-9.]+)", text)
    if not (r and t and float(t[1]) > 0):
        return []
    nq = int(re.search(r"nq:(\d+)", text)[1]) if re.search(r"nq:(\d+)", text) else nq_default
    work = [int(x) for x in re.findall(r"TeamQueryStats: team=\d+ .*?compare_vectors=(\d+)", text)]
    hdr = re.search(r"teamCount=(\d+) teamSize=(\d+)", text)
    imb = byts = None
    if work and hdr:
        teams, size = int(hdr[1]), int(hdr[2])
        byts = (4 * sum(work) + teams * size * nq * (4 * dim + 8 * nprobe + 2 * 8 + 4) + teams * nq * K * 12) / nq
        imb = imbalance(work)
    return [dict(config=f"nprobe={nprobe}", recall=float(r[1]), qps=nq / float(t[1]), imbalance=imb,
                 bytes_per_query=byts)]


def cotra(text, nq):
    pts = []
    loads, comm = {}, {}
    for line in text.splitlines():
        m = re.match(r"^(\d+)\tcore_load(.*)", line)
        if m:
            loads[m[1]] = re.findall(r"\tm\d+=(\d+)", m[2])
        m = re.match(r"^(\d+)\tcomm_sum\twrites=\d+\treads=\d+\twrite_bytes=(\d+)\tread_bytes=(\d+)", line)
        if m:
            comm[m[1]] = (int(m[2]) + int(m[3])) / nq
    for ef, rec, qps in re.findall(r"^\s*(\d+)\s+([0-9.]+)\s+0\.00\s+([0-9.]+)\s*$", text, re.M):
        pts.append(dict(config=f"ef={ef}", recall=float(rec), qps=float(qps),
                        imbalance=imbalance(loads[ef]) if ef in loads else None, bytes_per_query=comm.get(ef)))
    return pts


def distributedann(text, bw, h, l):
    r = re.search(r"recall@10\s*:\s*([0-9.]+)", text)
    q = re.search(r"QPS\s*:\s*([0-9.]+)", text)
    if not (r and q):
        return []
    imb = re.search(r"score_imbalance\(mean max/mean per round\)=([0-9.]+)", text)
    net = re.search(r"network bytes/query \(remote only\): requests=([0-9.]+) KiB\s+responses=([0-9.]+) KiB", text)
    return [dict(config=f"BW={bw} H={h} L={l}", recall=float(r[1]), qps=float(q[1]),
                 imbalance=float(imb[1]) if imb else None,
                 bytes_per_query=(float(net[1]) + float(net[2])) * 1024 if net else None)]


def parse_file(system, path, dim, nq):
    """Points of one log file written by launch.sh (configuration taken from the file name)."""
    text = open(path, errors="replace").read()
    name = path.rsplit("/", 1)[-1]
    if system == "gp-ann":
        m = re.match(r"gp_np(\d+)_ef(\d+)\.log$", name)
        return gp(text, m[1], m[2], dim, nq) if m else []
    if system == "pyramid":
        m = re.match(r"pyr_K(\d+)_ef(\d+)\.log$", name)
        return pyramid(text, m[1], m[2], dim, nq) if m else []
    if system == "harmony":
        m = re.match(r"hmy_nprobe(\d+)\.log$", name)
        return harmony(text, int(m[1]), dim, nq) if m else []
    if system == "cotra":
        return cotra(text, nq) if name == "cotra_sweep.log" else []
    if system == "distributedann":
        m = re.match(r"da_bw(\d+)_h(\d+)_l(\d+)\.log$", name)
        return distributedann(text, m[1], m[2], m[3]) if m else []
    raise ValueError(system)


def pareto(points):
    """Points not dominated in (recall, qps), sorted by recall."""
    front, best = [], -1.0
    for p in sorted(points, key=lambda p: (-p["recall"], -p["qps"])):
        if p["qps"] > best:
            front.append(p)
            best = p["qps"]
    return sorted(front, key=lambda p: p["recall"])


def operating_point(points, target):
    """Fastest configuration with recall >= target (None = not reached)."""
    ok = [p for p in points if p["recall"] >= target]
    return max(ok, key=lambda p: p["qps"]) if ok else None
