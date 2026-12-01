#!/usr/bin/env python3
"""Download and prepare the datasets of the paper in the layout of configs/datasets.yaml.

  python3 datasets/prepare.py all     DATASET     # download + gt + formats
  python3 datasets/prepare.py download DATASET    # base and queries (only the bytes needed), official GT
  python3 datasets/prepare.py gt       DATASET    # exact ground truth where no official one exists
  python3 datasets/prepare.py formats  DATASET    # fvecs, CoTra / Pyramid* / Harmony ground-truth formats
  python3 datasets/prepare.py learn               # DEEP learn set (needed by experiments/7_skew only)

DATASET: DEEP10M DEEP100M TTI10M TTI100M MSMARCO10M MSMARCO100M. Output under $DATA_DIR.

Sources (official files; subsets are prefixes, downloaded with HTTP range requests):
  DEEP10M      base.10M.fbin of Yandex DEEP (a file of its own, not a prefix of base.1B); query.public.10K;
               ground truth computed (exact L2, top-100)
  DEEP100M     first 100M vectors of DEEP base.1B.fbin; query.public.10K; big-ann-benchmarks GT_100M/deep-100M
  TTI10M       first 10M vectors of Text-to-Image base.1B.fbin; first 10K of query.public.100K;
               ground truth computed (exact inner product, top-100)
  TTI100M      first 100M vectors of base.1B.fbin; first 10K of query.public.100K;
               first 10K rows of big-ann-benchmarks GT_100M/text2image-100M
  MSMARCO10M   first 10M vectors of MS MARCO Web Search (SimANS) passage vectors; all 9,376 query vectors;
  MSMARCO100M  ground truth computed (exact inner product, top-10); 100M: first 100M vectors
Ground-truth conventions: L2 = squared distance, increasing; inner product = decreasing.
File formats: fbin = int32 n, int32 d, float32 data; fvecs = per vector int32 d + d float32;
  gt (GP-ANN*, DistributedANN*) = int32 nq, k | int32 ids | float32 distances;
  gt_cotra = uint32 nq, k | uint32 ids;  Pyramid* gt_k10.lshbox = text "nq k" then "q id dist ..." (k = 10);
  Harmony result/groundtruth_<k>.bin = int64 ids | float32 distances (k = 10 and 100 when available).
Requires Python 3 with NumPy and PyYAML, and curl.
"""
import argparse
import multiprocessing as mp
import os
import struct
import subprocess
import sys
from pathlib import Path

import numpy as np
import yaml

ROOT = Path(__file__).resolve().parents[1]
CHUNK = 1 << 28
YA = "https://storage.yandexcloud.net/yandex-research/ann-datasets"
FB = "https://dl.fbaipublicfiles.com/billion-scale-ann-benchmarks"
MS = "https://msmarco.z22.web.core.windows.net/msmarcowebsearch/vectors/SimANS"

# dataset -> (base url, base rows, query url, query rows, gt: ("url", url, rows) or ("compute", metric, k))
SOURCES = {
    "DEEP10M": (f"{YA}/DEEP/base.10M.fbin", 10_000_000, f"{YA}/DEEP/query.public.10K.fbin", 10_000, ("compute", "l2", 100)),
    "DEEP100M": (f"{YA}/DEEP/base.1B.fbin", 100_000_000, f"{YA}/DEEP/query.public.10K.fbin", 10_000, ("url", f"{FB}/GT_100M/deep-100M", 10_000)),
    "TTI10M": (f"{YA}/T2I/base.1B.fbin", 10_000_000, f"{YA}/T2I/query.public.100K.fbin", 10_000, ("compute", "ip", 100)),
    "TTI100M": (f"{YA}/T2I/base.1B.fbin", 100_000_000, f"{YA}/T2I/query.public.100K.fbin", 10_000, ("url", f"{FB}/GT_100M/text2image-100M", 10_000)),
    "MSMARCO10M": (f"{MS}/passage_vectors/vectors.bin", 10_000_000, f"{MS}/query_vectors/vectors.bin", 9_376, ("compute", "ip", 10)),
    "MSMARCO100M": (f"{MS}/passage_vectors/vectors.bin", 100_000_000, f"{MS}/query_vectors/vectors.bin", 9_376, ("compute", "ip", 10)),
}
LEARN = (f"{YA}/DEEP/learn.350M.fbin", "DEEP/learn.350M.fbin")


def data_dir():
    v = os.environ.get("DATA_DIR")
    if not v:
        sys.exit("DATA_DIR is not set (source env.sh)")
    return Path(v)


def layout(ds):
    e = yaml.safe_load(open(ROOT / "configs" / "datasets.yaml"))[ds]
    p = {k: data_dir() / v for k, v in e.items() if k not in ("dim", "metric", "num_queries", "harmony")}
    if "harmony" in e:
        p["harmony"] = data_dir() / e["harmony"]
        p["harmony_name"] = e["harmony"]
    return e, p


def log(*a):
    print(*a, flush=True)


def header(path):
    with open(path, "rb") as f:
        return struct.unpack("<ii", f.read(8))


# ------------------------------------------------------------------------------------------------ download
def fetch_rows(url, rows, dim, dst):
    """First `rows` vectors of a remote fbin file -> fbin with header (rows, dim)."""
    dst = Path(dst)
    if dst.exists() and dst.stat().st_size == 8 + rows * dim * 4 and header(dst) == (rows, dim):
        log(f"ok   {dst}")
        return
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_name(dst.name + ".part")
    with open(tmp, "wb") as f:
        f.write(struct.pack("<ii", rows, dim))
    end = 8 + rows * dim * 4 - 1
    log(f"get  {url} bytes 8-{end} -> {dst}")
    with open(tmp, "ab") as f:
        subprocess.run(["curl", "-fsSL", "--retry", "5", "-r", f"8-{end}", url], stdout=f, check=True)
    if tmp.stat().st_size != 8 + rows * dim * 4:
        sys.exit(f"short download for {dst}")
    tmp.rename(dst)


def fetch_gt_rows(url, rows, dst):
    """Ground truth (int32 nq, k | ids | dists) restricted to its first `rows` queries."""
    dst = Path(dst)
    full = dst.with_name(dst.name + ".full")
    if not full.exists():
        subprocess.run(["curl", "-fsSL", "--retry", "5", "-o", str(full), url], check=True)
    nq, k = header(full)
    ids = np.fromfile(full, dtype=np.int32, offset=8, count=nq * k).reshape(nq, k)[:rows]
    dis = np.fromfile(full, dtype=np.float32, offset=8 + nq * k * 4, count=nq * k).reshape(nq, k)[:rows]
    write_gt(dst, ids, dis)
    if rows == nq:
        full.unlink()


def remote_dim(url):
    out = subprocess.run(["curl", "-fsL", "-r", "0-7", url], capture_output=True, check=True).stdout
    return struct.unpack("<ii", out)[1]


def cmd_download(ds):
    e, p = layout(ds)
    burl, nb, qurl, nq, gt = SOURCES[ds]
    d = e["dim"]
    assert remote_dim(burl) == d
    fetch_rows(burl, nb, d, p["base_fbin"])
    fetch_rows(qurl, nq, d, p["query_fbin"])
    if gt[0] == "url":
        fetch_gt_rows(gt[1], gt[2], p["gt"])


def cmd_learn():
    url, rel = LEARN
    dst = data_dir() / rel
    dst.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["curl", "-fsSL", "--retry", "5", "-o", str(dst), url], check=True)


# ------------------------------------------------------------------------------------------------ ground truth
def write_gt(path, ids, dis):
    with open(path, "wb") as f:
        f.write(struct.pack("<ii", *ids.shape))
        f.write(ids.astype(np.int32).tobytes())
        f.write(dis.astype(np.float32).tobytes())


def read_gt(path):
    nq, k = header(path)
    ids = np.fromfile(path, dtype=np.int32, offset=8, count=nq * k).reshape(nq, k)
    dis = np.fromfile(path, dtype=np.float32, offset=8 + nq * k * 4, count=nq * k).reshape(nq, k)
    return ids, dis


def _topk_range(args):
    base_path, query_path, n, d, metric, k, lo, hi = args
    q = np.fromfile(query_path, dtype=np.float32, offset=8).reshape(-1, d)
    base = np.memmap(base_path, dtype=np.float32, mode="r", offset=8, shape=(n, d))
    best_s = np.full((q.shape[0], k), -np.inf, dtype=np.float32)
    best_i = np.full((q.shape[0], k), -1, dtype=np.int64)
    for s in range(lo, hi, 8000):
        x = np.asarray(base[s:min(hi, s + 8000)])
        sc = q @ x.T                                              # inner products
        if metric == "l2":                                        # -(||x||^2 - 2 q.x) ranks like -||x - q||^2
            sc = 2 * sc - (x * x).sum(1)[None, :]
        part = np.argpartition(-sc, k - 1, axis=1)[:, :k]
        cs = np.concatenate([best_s, np.take_along_axis(sc, part, 1)], 1)
        ci = np.concatenate([best_i, part + s], 1)
        keep = np.argpartition(-cs, k - 1, axis=1)[:, :k]
        best_s, best_i = np.take_along_axis(cs, keep, 1), np.take_along_axis(ci, keep, 1)
    return best_s, best_i


def cmd_gt(ds, procs):
    e, p = layout(ds)
    gt = SOURCES[ds][4]
    if gt[0] != "compute":
        log(f"{ds}: official ground truth (prepare.py download)")
        return
    _, metric, k = gt
    n, d = header(p["base_fbin"])
    nq, _ = header(p["query_fbin"])
    bounds = np.linspace(0, n, procs * 4 + 1, dtype=np.int64)
    tasks = [(str(p["base_fbin"]), str(p["query_fbin"]), n, d, metric, k, int(a), int(b)) for a, b in zip(bounds, bounds[1:])]
    best_s = np.full((nq, k), -np.inf, dtype=np.float32)
    best_i = np.full((nq, k), -1, dtype=np.int64)
    with mp.get_context("fork").Pool(procs) as pool:
        for i, (s, ix) in enumerate(pool.imap_unordered(_topk_range, tasks), 1):
            cs, ci = np.concatenate([best_s, s], 1), np.concatenate([best_i, ix], 1)
            keep = np.argpartition(-cs, k - 1, axis=1)[:, :k]
            best_s, best_i = np.take_along_axis(cs, keep, 1), np.take_along_axis(ci, keep, 1)
            if i % procs == 0:
                log(f"gt {ds}: {i}/{len(tasks)}")
    order = np.argsort(-best_s, axis=1, kind="stable")
    ids = np.take_along_axis(best_i, order, 1)
    sc = np.take_along_axis(best_s, order, 1)
    if metric == "l2":                                            # back to squared L2 distances
        q = np.fromfile(p["query_fbin"], dtype=np.float32, offset=8).reshape(-1, d)
        dis = (q * q).sum(1)[:, None] - sc
    else:
        dis = sc
    write_gt(p["gt"], ids, np.maximum(dis, 0) if metric == "l2" else dis)
    log(f"wrote {p['gt']}")


# ------------------------------------------------------------------------------------------------ formats
def fbin_to_fvecs(src, dst):
    dst = Path(dst)
    n, d = header(src)
    if dst.exists() and dst.stat().st_size == n * (d + 1) * 4:
        return
    dst.parent.mkdir(parents=True, exist_ok=True)
    data = np.memmap(src, dtype=np.float32, mode="r", offset=8, shape=(n, d))
    rows = max(1, CHUNK // (d * 4))
    tmp = dst.with_name(dst.name + ".part")
    with open(tmp, "wb") as out:
        for s in range(0, n, rows):
            blk = np.asarray(data[s:s + rows])
            rec = np.empty((blk.shape[0], d + 1), dtype=np.float32)
            rec[:, 0] = np.array([d], dtype=np.int32).view(np.float32)[0]
            rec[:, 1:] = blk
            out.write(rec.tobytes())
    tmp.rename(dst)
    log(f"wrote {dst}")


def link(path, target):
    path = Path(path)
    if path.resolve() == Path(target).resolve():
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_symlink() or path.exists():
        path.unlink()
    path.symlink_to(target)


def cmd_formats(ds):
    e, p = layout(ds)
    ids, dis = read_gt(p["gt"])
    nq, k = ids.shape
    fbin_to_fvecs(p["base_fbin"], p["base_fvecs"])
    with open(p["gt_cotra"], "wb") as f:                                         # CoTra
        f.write(struct.pack("<II", nq, k))
        f.write(ids.astype(np.uint32).tobytes())
    if "pyramid_dir" in p:                                                       # Pyramid*
        pyr = p["pyramid_dir"]
        query_fvecs = pyr / "query.fvecs"
        fbin_to_fvecs(p["query_fbin"], query_fvecs)
        link(pyr / "base.fvecs", p["base_fvecs"])
        with open(pyr / "gt_k10.lshbox", "w") as f:
            f.write(f"{nq}\t10\n")
            for q in range(nq):
                f.write(str(q) + "\t" + "\t".join(f"{ids[q, j]}\t{float(dis[q, j])!r}" for j in range(10)) + "\n")
    if "harmony" in p:                                                           # Harmony
        h, name = p["harmony"], p["harmony_name"]
        for sub in ("origin", "result", "index"):
            (h / sub).mkdir(parents=True, exist_ok=True)
        link(h / "origin" / f"{name}_base.fvecs", p["base_fvecs"])
        link(h / "origin" / f"{name}_query.fvecs", p["pyramid_dir"] / "query.fvecs")
        for kk in (10, 100):
            if kk <= k:
                with open(h / "result" / f"groundtruth_{kk}.bin", "wb") as f:
                    f.write(ids[:, :kk].astype(np.int64).tobytes())
                    f.write(dis[:, :kk].astype(np.float32).tobytes())
    log(f"{ds}: formats written")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("step", choices=["all", "download", "gt", "formats", "learn"])
    ap.add_argument("dataset", nargs="?", choices=list(SOURCES))
    ap.add_argument("--procs", type=int, default=os.cpu_count())
    a = ap.parse_args()
    if a.step == "learn":
        return cmd_learn()
    if not a.dataset:
        ap.error("DATASET required")
    if a.step in ("all", "download"):
        cmd_download(a.dataset)
    if a.step in ("all", "gt"):
        cmd_gt(a.dataset, a.procs)
    if a.step in ("all", "formats"):
        cmd_formats(a.dataset)


if __name__ == "__main__":
    main()
