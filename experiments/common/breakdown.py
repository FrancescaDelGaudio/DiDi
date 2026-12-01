"""Query-time breakdown (Fig. 7) and communication split (Fig. 9, Table 3), from the logs of
experiments/3_time_breakdown and experiments/4_comm_replay. Shares are % of the query-phase runtime T.

  Fig. 7    routing | local search | merge | communication (| other)
  Fig. 9    communication = transfer + protocol + waiting (+ other exchanges for DistributedANN*)
            transfer = T_MPI (transfer-only replay), protocol = C_replay - T_MPI, waiting = C_real - C_replay
            RDMA gain on transfer = T_MPI - T_RDMA

GP-ANN*   per real run: T = max over ranks of total_s; routing = route_wall_s + post_req_s, search =
          search_wall_s, merge = merge_s, each the mean over ranks divided by that run's T; median over runs.
          C_replay = communication of the rank that finishes routing last in the communication-only runs
          (total - routing - search - merge), median over runs.
Pyramid*  per real run, % of the receiver wall time W, average shard: search = search_util x window,
          routing = min(sender wait for routed queries, shard idle), merge = 0; median over runs.
          C_replay = sender time in MPI_Send in the communication-only runs (median).
DA*       profiled run (--profile_comm 1), mean rank, % of elapsed: routing = head_search + orch_pick_pack,
          search = shard_score + pack_responses, merge = orch_merge, communication = wait_requests +
          comm_requests + wait_responses + comm_responses; waiting = wait_*; protocol = replayed per-round
          Allreduce (phase "sync"); other exchanges = comm_* - transfer - protocol; other = rest of elapsed.
CoTra     profiled pass, mean over the nodes of the profiler shares: routing = query intake, search = local
          subqueries + work stealing + remote tasks, merge = result merge, communication = RDMA polling + idle.
"""
import re
import statistics as st

KV = re.compile(r"(\w+)=([\d.eE+-]+)")


def _kv(s):
    return {a: float(b) for a, b in KV.findall(s)}


def prof_lines(text):
    return [line[len("#[prof ] "):] for line in text.splitlines() if line.startswith("#[prof ] ")]


# ------------------------------------------------------------------------------------------------ replays
def replay_total(text, phase="TOTAL"):
    """(T_MPI, T_RDMA) medians of a transport_replay log."""
    res = {}
    for mode, ph, med in re.findall(r"#\[replay\] mode=(\w+) phase=(\S+) min_s=[\d.]+ median_s=([\d.]+)", text):
        if ph == phase:
            res[mode] = float(med)
    return res.get("mpi"), res.get("rdma")


# ------------------------------------------------------------------------------------------------ GP-ANN*
def gp_ranks(text):
    return [_kv(x) for x in prof_lines(text) if x.startswith("rank")]


def gp_breakdown(real_texts):
    runs = [r for r in (gp_ranks(t) for t in real_texts) if r]
    share = lambda f: st.median(st.mean(f(r) for r in run) / max(r["total_s"] for r in run) * 100 for run in runs)
    T = st.median(max(r["total_s"] for r in run) for run in runs)
    return dict(T=T, routing=share(lambda r: r["route_wall_s"] + r["post_req_s"]),
                search=share(lambda r: r["search_wall_s"]), merge=share(lambda r: r["merge_s"]))


def gp_c_replay(comm_texts):
    vals = []
    for t in comm_texts:
        ranks = gp_ranks(t)
        if ranks:
            last = max(ranks, key=lambda r: r["route_wall_s"] + r["post_req_s"])
            vals.append(last["total_s"] - last["route_wall_s"] - last["post_req_s"] - last["search_wall_s"] - last["merge_s"])
    return st.median(vals)


# ------------------------------------------------------------------------------------------------ Pyramid*
def _pyr_run(text):
    r = {"slaves": []}
    for x in prof_lines(text):
        if x.startswith("sender"):
            r["sender"] = _kv(x)
        elif x.startswith("receiver"):
            r["receiver"] = _kv(x)
        elif x.startswith("slave"):
            r["slaves"].append(_kv(x))
    return r


def pyramid_breakdown(real_texts):
    v = {"W": [], "routing": [], "search": []}
    for t in real_texts:
        r = _pyr_run(t)
        if "receiver" not in r or not r["slaves"]:
            continue
        W, sl = r["receiver"]["wall_s"], r["slaves"]
        search = st.mean(x["search_util"] * x["window_s"] for x in sl)
        idle = st.mean(x["window_s"] * (1 - x["search_util"]) - x["recv_s"] - x["send_s"] for x in sl)
        v["W"].append(W)
        v["routing"].append(100 * min(r["sender"]["send_wait_s"], max(idle, 0.0)) / W)
        v["search"].append(100 * search / W)
    return dict(T=st.median(v["W"]), routing=st.median(v["routing"]), search=st.median(v["search"]), merge=0.0)


def pyramid_c_replay(comm_texts):
    return st.median(_pyr_run(t)["sender"]["send_s"] for t in comm_texts if "sender" in _pyr_run(t))


# ------------------------------------------------------------------------------------------------ DistributedANN*
def da_profiled(text):
    ph = {k: float(mean) for k, mean in re.findall(r"^\s+([a-z_]+)\s+:\s+[\d.]+ \|\s+([\d.]+)\s*$", text, re.M)}
    el = float(re.search(r"COMM_SUMMARY .*?elapsed_s=([\d.]+)", text)[1])
    pct = lambda s: 100 * s / el
    comm_x = ph["comm_requests"] + ph["comm_responses"]
    wait = ph["wait_requests"] + ph["wait_responses"]
    out = dict(T=el, routing=pct(ph["head_search"] + ph["orch_pick_pack"]),
               search=pct(ph["shard_score"] + ph["pack_responses"]), merge=pct(ph["orch_merge"]),
               waiting=pct(wait), comm_exchanges=pct(comm_x))
    out["other"] = 100 - out["routing"] - out["search"] - out["merge"] - out["waiting"] - out["comm_exchanges"]
    return out


# ------------------------------------------------------------------------------------------------ CoTra
COTRA_KEYS = {"routing": ["g_query_Q"], "search": ["g_subquery_Q", "g_steal", "g_task_Q"], "merge": ["g_result_Q"],
              "communication": ["g_poll_proc", "f_wait_time"]}


def cotra_breakdown(text, nodes):
    """{ef: shares} from the profiled pass (one profiler table per node and ef, in sweep order)."""
    efs = re.findall(r"\n(\d+) \t [0-9.]+ \t 0\.00 \t [0-9.]+ \t", text)
    tabs = []
    for blk in re.split(r"\n(?=>> f_task_local)", text)[1:]:
        tabs.append({k: float(m[1]) for k in sum(COTRA_KEYS.values(), [])
                     for m in [re.search(rf">> {k}\s+\d+\s+[\d.]+\s+[\d.]+\s+([\d.]+)%", blk)] if m})
    out = {}
    for i, ef in enumerate(efs):
        g = tabs[nodes * i:nodes * (i + 1)]
        if len(g) == nodes:
            out[ef] = {c: sum(st.mean(x.get(k, 0.0) for x in g) for k in ks) for c, ks in COTRA_KEYS.items()}
    return out


# ------------------------------------------------------------------------------------------------ split
def split(T, base, c_replay, t_mpi, t_rdma, protocol=None):
    """Fig. 9 split for GP-ANN* / Pyramid*: base = breakdown dict with routing/search/merge (% of T)."""
    comm = 100 - base["routing"] - base["search"] - base["merge"]
    transfer = 100 * t_mpi / T
    prot = 100 * (c_replay - t_mpi) / T if protocol is None else protocol
    return dict(communication=comm, transfer=transfer, protocol=prot, waiting=comm - prot - transfer,
                rdma_gain=100 * (t_mpi - t_rdma) / T)


def amdahl_bound(share):
    """Upper bound on the throughput gain (%) of removing a component of share `share` (% of T)."""
    return 100 * (1 / (1 - share / 100) - 1)
