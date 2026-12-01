// Stress test of src/rdma_transport.h through the redirected MPI calls (as message-queue uses them):
// every rank sends ROUNDS messages of random size to every other rank (Isend + Testsome), receives them
// with Improbe / Get_count / Imrecv / Waitall, checks every byte, and runs an Iallreduce (+ Test) and a
// Gather after every round. A small ring (GP_RDMA_RING_MB=1) forces wrap-around and credit waits.
// Usage: mpirun -n <N> stress_rdma_transport [rounds=200] [max_kb=200]
#include <mpi.h>
#include "../src/rdma_transport.h"

#include <cstdio>
#include <random>
#include <vector>

int main(int argc, char** argv) {
    int provided = 0;
    MPI_Init_thread(&argc, &argv, MPI_THREAD_FUNNELED, &provided);
    gp_rdma::init(MPI_COMM_WORLD);
    const int rank = gp_rdma::g.rank, size = gp_rdma::g.size;
    const int rounds = argc > 1 ? std::atoi(argv[1]) : 200;
    const int max_floats = (argc > 2 ? std::atoi(argv[2]) : 200) * 256;
    auto pattern = [](int src, int dst, int round, int i) { return static_cast<float>((src * 131 + dst * 17 + round * 7 + i) % 100003); };
    auto len_of = [&](int src, int dst, int round) {
        std::mt19937 g(src * 1000003 + dst * 1009 + round);
        return 1 + static_cast<int>(g() % max_floats);
    };
    size_t checked = 0;
    for (int round = 0; round < rounds; ++round) {
        std::vector<std::vector<float>> out(size);
        std::vector<MPI_Request> sreq(size, MPI_REQUEST_NULL);
        for (int d = 0; d < size; ++d) {
            if (d == rank) continue;
            out[d].resize(len_of(rank, d, round));
            for (size_t i = 0; i < out[d].size(); ++i) out[d][i] = pattern(rank, d, round, static_cast<int>(i));
            MPI_Isend(out[d].data(), static_cast<int>(out[d].size()), MPI_FLOAT, d, round % 3, MPI_COMM_WORLD, &sreq[d]);
        }
        int got = 0;
        std::vector<int> idx(size);
        while (got < size - 1) {
            int found = 0;
            MPI_Message msg;
            MPI_Status st;
            MPI_Improbe(MPI_ANY_SOURCE, MPI_ANY_TAG, MPI_COMM_WORLD, &found, &msg, &st);
            int outcount;
            MPI_Testsome(size, sreq.data(), &outcount, idx.data(), MPI_STATUSES_IGNORE);
            if (!found) continue;
            int n = 0;
            MPI_Get_count(&st, MPI_FLOAT, &n);
            if (n != len_of(st.MPI_SOURCE, rank, round) || st.MPI_TAG != round % 3) gp_rdma::die("wrong size or tag");
            std::vector<float> in(n);
            MPI_Request r;
            MPI_Imrecv(in.data(), n, MPI_FLOAT, &msg, &r);
            MPI_Waitall(1, &r, MPI_STATUSES_IGNORE);
            for (int i = 0; i < n; ++i)
                if (in[i] != pattern(st.MPI_SOURCE, rank, round, i)) gp_rdma::die("payload mismatch");
            checked += static_cast<size_t>(n);
            ++got;
        }
        MPI_Waitall(size, sreq.data(), MPI_STATUSES_IGNORE);
        size_t counts[2] = {static_cast<size_t>(rank + 1), static_cast<size_t>(round)};
        MPI_Request rr;
        MPI_Iallreduce(MPI_IN_PLACE, counts, 2, MPI_UNSIGNED_LONG, MPI_SUM, MPI_COMM_WORLD, &rr);
        int fl = 0;
        while (!fl) MPI_Test(&rr, &fl, MPI_STATUS_IGNORE);
        if (counts[0] != static_cast<size_t>(size * (size + 1) / 2) || counts[1] != static_cast<size_t>(round * size))
            gp_rdma::die("Iallreduce result");
        unsigned long long mine = rank * 10 + round, all[128];
        MPI_Gather(&mine, 1, MPI_UNSIGNED_LONG_LONG, all, 1, MPI_UNSIGNED_LONG_LONG, 0, MPI_COMM_WORLD);
        if (rank == 0)
            for (int p = 0; p < size; ++p)
                if (all[p] != static_cast<unsigned long long>(p * 10 + round)) gp_rdma::die("Gather result");
    }
    if (rank == 0) std::printf("stress OK: %d ranks, %d rounds, %zu floats checked on rank 0\n", size, rounds, checked);
    gp_rdma::finalize();
    MPI_Finalize();
    return 0;
}
