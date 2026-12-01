# Datasets

- `prepare.py` — downloads the official files (only the bytes needed), takes or computes the exact
  ground truth and writes every input format of the five systems at the paths of
  `configs/datasets.yaml` (`all | download | gt | formats DATASET`, `learn`)
- `prepare.sbatch` — Slurm template for `prepare.py`
- `relative_contrast.py` — relative contrast of the query workloads (Table 1)

| Dataset | Base | Queries | Ground truth |
|---|---|---|---|
| DEEP10M | Yandex DEEP `base.10M.fbin` | `query.public.10K` | exact L2, top-100 (computed) |
| DEEP100M | first 100M of DEEP `base.1B.fbin` | `query.public.10K` | big-ann-benchmarks `deep-100M` |
| TTI10M | first 10M of Text-to-Image `base.1B.fbin` | first 10K of `query.public.100K` | exact inner product, top-100 (computed) |
| TTI100M | first 100M of Text-to-Image `base.1B.fbin` | first 10K of `query.public.100K` | big-ann-benchmarks `text2image-100M` (first 10K queries) |
| MSMARCO10M / 100M | first 10M / 100M MS MARCO Web Search SimANS passage vectors | all 9,376 query vectors | exact inner product, top-10 (computed) |
