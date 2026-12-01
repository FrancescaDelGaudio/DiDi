#!/usr/bin/env python3
"""Table 1 — relative contrast of the query workloads (He, Kumar, Chang 2012), L2 distance.

    RC_k(q) = mean L2 distance from q to the base / L2 distance from q to its k-th nearest neighbour

Every query is searched by brute force in L2 (exact top-100, base streamed in chunks); the mean distance
is estimated on a uniform random sample of 100,000 base vectors (seed 0). The paper reports the median
of RC_100 over all queries of the 10M version of each dataset.

  python3 datasets/relative_contrast.py [DATASET ...]      (default: DEEP10M TTI10M MSMARCO10M)

Input: the files of configs/datasets.yaml under $DATA_DIR. Output: $OUTPUT_DIR/relative_contrast.tsv
(dataset, k, mean, median, p10, p90, n) for k = 1, 10, 100 (k = 1 uses the first neighbour at distance > 0).
"""
import os
import sys
import time
from pathlib import Path

import numpy as np
import yaml

ROOT = Path(__file__).resolve().parents[1]
K, CHUNK, SAMPLE, SEED = 100, 200_000, 100_000, 0


def fbin(path):
    n, d = np.fromfile(path, dtype=np.uint32, count=2)
    return np.memmap(path, dtype=np.float32, mode="r", offset=8, shape=(int(n), int(d)))


def knn_l2(base, q, k):
    """Exact top-k squared L2 distances, increasing."""
    qn = (q * q).sum(1)
    best_d = np.full((len(q), k), np.inf, dtype=np.float32)
    best_i = np.zeros((len(q), k), dtype=np.int64)
    t0 = time.time()
    for s in range(0, len(base), CHUNK):
        x = np.ascontiguousarray(base[s:s + CHUNK])
        d2 = (x * x).sum(1)[None, :] - 2.0 * (q @ x.T) + qn[:, None]
        part = np.argpartition(d2, k, axis=1)[:, :k]
        alld = np.concatenate([best_d, np.take_along_axis(d2, part, 1)], 1)
        alli = np.concatenate([best_i, part + s], 1)
        sel = np.argpartition(alld, k, axis=1)[:, :k]
        best_d, best_i = np.take_along_axis(alld, sel, 1), np.take_along_axis(alli, sel, 1)
        if (s // CHUNK) % 10 == 0:
            print(f"    {s + len(x):>11,} / {len(base):,} vectors  {time.time() - t0:6.0f} s", flush=True)
    o = np.argsort(best_d, 1)
    return np.maximum(np.take_along_axis(best_d, o, 1), 0.0)


def relative_contrast(base, q, d2):
    """{k: RC_k per query} from the exact squared L2 distances d2 (nq x 100)."""
    sid = np.sort(np.random.default_rng(SEED).choice(len(base), SAMPLE, replace=False))
    x = np.ascontiguousarray(base[sid]).astype(np.float32)
    mean = np.zeros(len(q))
    for s in range(0, len(q), 1000):
        qq = q[s:s + 1000]
        dd = (x * x).sum(1)[None, :] - 2.0 * (qq @ x.T) + (qq * qq).sum(1)[:, None]
        mean[s:s + 1000] = np.sqrt(np.maximum(dd, 0)).mean(1)
    r = np.sqrt(d2.astype(np.float64))
    first = np.array([row[row > 0][0] if (row > 0).any() else np.nan for row in r])
    return {"1": mean / first, "10": mean / r[:, 9], "100": mean / r[:, 99]}


def main(names):
    data, out = Path(os.environ["DATA_DIR"]), Path(os.environ["OUTPUT_DIR"])
    sets = yaml.safe_load(open(ROOT / "configs" / "datasets.yaml"))
    out.mkdir(parents=True, exist_ok=True)
    summ = out / "relative_contrast.tsv"
    if not summ.exists():
        summ.write_text("dataset\tk\tmean\tmedian\tp10\tp90\tn\n")
    for name in names:
        base, q = fbin(data / sets[name]["base_fbin"]), fbin(data / sets[name]["query_fbin"])
        q = np.ascontiguousarray(q).astype(np.float32)
        print(f"== {name}: base {base.shape}, {len(q)} queries", flush=True)
        res = relative_contrast(base, q, knn_l2(base, q, K))
        with open(summ, "a") as fh:
            for k, v in res.items():
                v = v[np.isfinite(v)]
                fh.write(f"{name}\t{k}\t{v.mean():.3f}\t{np.median(v):.3f}\t{np.percentile(v, 10):.3f}\t"
                         f"{np.percentile(v, 90):.3f}\t{len(v)}\n")
                print(f"{name} RC k={k}: mean {v.mean():.3f} median {np.median(v):.3f}", flush=True)


if __name__ == "__main__":
    main(sys.argv[1:] or ["DEEP10M", "TTI10M", "MSMARCO10M"])
