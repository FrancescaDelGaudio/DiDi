# DistributedANN*

Our implementation of DistributedANN (Adams et al., arXiv:2509.06046), whose code is not public:
clustering with replication, per-cluster Vamana graphs stitched into one graph, global PQ, HNSW head
index, in-memory key-value shards (one per MPI rank), batched beam search.
Binaries: `build_index`, `build_graph`, `build_stitch`, `build_pq`, `build_head`, `build_kvstore` (index),
`run_query_batch` (queries). Built by `../build_all.sh`.
