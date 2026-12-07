#pragma once

// Opt-in dispatch ledger for the SM89 experiments (roadmap task 0.2).
//
// A selected environment switch is not an executed route. This ledger counts the route each
// experimental selector actually chose, together with the geometry that chose it, so a run can
// answer "which routes ran, with which page layout, and why did a route decline".
//
// Off by default. NINFER_DISPATCH_LEDGER=1 turns it on and NINFER_DISPATCH_LEDGER_OUT=<path>
// names the CSV written when the process exits. The table is a fixed, statically allocated
// set of lock-free slots: recording costs one cached boolean test when the ledger is off, and
// no allocation, no CUDA call and no stream synchronization at any time. Aggregate counts are
// therefore safe inside a capture; a caller that wants per-replay attribution must record at
// capture time and read the per-launch NVTX range on the timeline instead.
//
// Key/tag conventions are per route and documented next to each call site:
//   Route::UnlockLt        tag = (outcome << 8) | destination dtype; a,b,c,d = m,n,k,ld
//   Route::MmqMatrix       tag = ggml_type | (tuned << 15);        a,b,c,d = rows,columns,k,J
//   Route::MmqMoe          tag = ggml_type | (tail << 14) | (forced << 15); a,b,c,d = rows,k,columns,J
//                          (forced: a measured table or a calibration route pinned the tile)
//   Route::MoeFixed        tag = variant;                          a,b,c,d = tokens,hidden,pairs,per_token
//   Route::SparseAttention tag = (page_shift << 8) | split;         a,b,c,d = tokens,group,page_tokens,heads
//   Route::HyperConnection tag = 1 plain | 2 grouped inject | 3 fused norm+inject;
//                          a,b,c,d = tokens,hidden,streams,0
//   Route::KvStage        tag = 1 contiguous | 2 selective | 3 the previous selective call's union
//                                                           a,b,c,d = first_position,pages,
//                                                                    KiB_per_plane (1,2) or the union
//                                                                    in pages (3), planes or tokens
//   Route::KvRead         tag = 1 pooled | 2 staged;      a,b,c,d = tokens,first_position,page_tokens,heads
#include <atomic>
#include <chrono>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <mutex>
#include <thread>

namespace ninfer::detail::dispatch_ledger {

enum class Route : std::uint16_t {
    UnlockLt = 1,
    MmqMatrix,
    MmqMoe,
    MoeFixed,
    SparseAttention,
    HyperConnection,
    KvStage,
    KvRead,
    CublasGemm, // a dense product that leaves for cuBLAS: roadmap 2.1's "which callers"
    ExpertHistogram, // how the routed pairs spread over experts: roadmap 4.1's premise
    Count,
};

inline const char* route_name(Route route) noexcept {
    switch (route) {
    case Route::UnlockLt: return "unlock_lt";
    case Route::MmqMatrix: return "mmq_matrix";
    case Route::MmqMoe: return "mmq_moe";
    case Route::MoeFixed: return "moe_fixed";
    case Route::SparseAttention: return "sparse_attention";
    case Route::HyperConnection: return "hyper_connection";
    case Route::KvStage: return "kv_stage";
    case Route::KvRead: return "kv_read";
    case Route::CublasGemm: return "cublas_gemm";
    case Route::ExpertHistogram: return "expert_histogram";
    case Route::Count: break;
    }
    return "unknown";
}

inline bool enabled() noexcept {
    static const bool on = [] {
        const char* value = std::getenv("NINFER_DISPATCH_LEDGER");
        return value != nullptr && value[0] == '1' && value[1] == '\0';
    }();
    return on;
}

struct Slot {
    std::atomic<std::uint64_t> key{0};
    std::atomic<std::uint64_t> count{0};
    std::int32_t a{0};
    std::int32_t b{0};
    std::int32_t c{0};
    std::int32_t d{0};
    std::uint16_t route{0};
    std::uint16_t tag{0};
};

inline constexpr std::size_t kSlotCount = 8192;

inline Slot* slots() noexcept {
    static Slot table[kSlotCount];
    return table;
}

inline std::atomic<std::uint64_t>& dropped() noexcept {
    static std::atomic<std::uint64_t> value{0};
    return value;
}

inline void dump_to(std::FILE* out) noexcept {
    const Slot* table = slots();
    std::fprintf(out, "route,tag,a,b,c,d,count\n");
    for (std::size_t i = 0; i < kSlotCount; ++i) {
        // The count publishes a row: a non-zero count means its fields were written first.
        if (table[i].count.load(std::memory_order_acquire) == 0) continue;
        std::fprintf(out, "%s,%u,%d,%d,%d,%d,%llu\n",
                     route_name(static_cast<Route>(table[i].route)),
                     static_cast<unsigned>(table[i].tag), static_cast<int>(table[i].a),
                     static_cast<int>(table[i].b), static_cast<int>(table[i].c),
                     static_cast<int>(table[i].d),
                     static_cast<unsigned long long>(table[i].count.load(std::memory_order_relaxed)));
    }
    const std::uint64_t lost = dropped().load(std::memory_order_relaxed);
    if (lost != 0) {
        std::fprintf(out, "slot_overflow,0,0,0,0,0,%llu\n", static_cast<unsigned long long>(lost));
    }
}

inline void dump_now() noexcept {
    // The interval thread and the exit hook both dump; one writer at a time keeps a rewrite from
    // interleaving with another.
    static std::mutex guard;
    const std::lock_guard lock(guard);
    const char* path = std::getenv("NINFER_DISPATCH_LEDGER_OUT");
    if (path != nullptr && path[0] != '\0') {
        if (std::FILE* file = std::fopen(path, "w")) {
            dump_to(file);
            std::fclose(file);
            return;
        }
    }
    dump_to(stderr);
}

inline void dump_at_exit() noexcept {
    dump_now();
}

// A server runs until it is stopped, and a stopped server may never reach its exit handlers, so
// NINFER_DISPATCH_LEDGER_INTERVAL_S=<seconds> rewrites the CSV on that interval while the process
// lives. The table is trivially destructible and slots are published before they are counted, so a
// rewrite that overlaps a recording thread sees either an empty slot or a complete row.
inline void arm_exit_hook() noexcept {
    static const bool armed = [] {
        std::atexit(&dump_at_exit);
        const char* interval = std::getenv("NINFER_DISPATCH_LEDGER_INTERVAL_S");
        const double seconds = interval != nullptr ? std::strtod(interval, nullptr) : 0.0;
        if (seconds > 0.0) {
            std::thread([seconds] {
                const auto period = std::chrono::duration<double>(seconds);
                for (;;) {
                    std::this_thread::sleep_for(period);
                    dump_now();
                }
            }).detach();
        }
        return true;
    }();
    (void)armed;
}

// Records one executed decision. Identical (route, tag, a, b, c, d) tuples share a slot and a
// count; the fields are immutable once the key is published, so a concurrent reader sees either
// an empty slot or the complete record.
inline void record(Route route, std::uint16_t tag, std::int32_t a = 0, std::int32_t b = 0,
                   std::int32_t c = 0, std::int32_t d = 0) noexcept {
    if (!enabled()) return;
    arm_exit_hook();
    std::uint64_t hash = 1469598103934665603ull;
    const auto mix = [&hash](std::uint64_t value) {
        hash ^= value;
        hash *= 1099511628211ull;
    };
    mix(static_cast<std::uint64_t>(route));
    mix(tag);
    mix(static_cast<std::uint32_t>(a));
    mix(static_cast<std::uint32_t>(b));
    mix(static_cast<std::uint32_t>(c));
    mix(static_cast<std::uint32_t>(d));
    if (hash == 0) hash = 1;
    Slot* table = slots();
    for (std::size_t probe = 0; probe < kSlotCount; ++probe) {
        Slot& slot = table[(hash + probe) & (kSlotCount - 1)];
        const std::uint64_t current = slot.key.load(std::memory_order_acquire);
        if (current == hash) {
            slot.count.fetch_add(1, std::memory_order_relaxed);
            return;
        }
        if (current == 0) {
            // Only the thread that wins the key writes the fields: writing them before the
            // exchange let a loser with a different key scribble over the winner's row. The
            // count publishes the row, so a reader sees either a zero count or complete fields.
            std::uint64_t expected = 0;
            if (slot.key.compare_exchange_strong(expected, hash, std::memory_order_release,
                                                 std::memory_order_relaxed)) {
                slot.route = static_cast<std::uint16_t>(route);
                slot.tag   = tag;
                slot.a     = a;
                slot.b     = b;
                slot.c     = c;
                slot.d     = d;
                slot.count.store(1, std::memory_order_release);
                return;
            }
            if (expected == hash) {
                slot.count.fetch_add(1, std::memory_order_relaxed);
                return;
            }
        }
    }
    dropped().fetch_add(1, std::memory_order_relaxed);
}

} // namespace ninfer::detail::dispatch_ledger
