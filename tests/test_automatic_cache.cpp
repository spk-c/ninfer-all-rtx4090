// The automatic device cache's room: free memory above a keep margin, bounded by the driver's own
// budget so that the plan stays resident instead of being paged out under WDDM. A cache sized from
// the free counter alone stalled on a 24 GiB RTX 4090 at a 36,864-token context (measured: 23.8 GiB
// committed, 100% GPU utilisation, no token for seven minutes); the budget bound is what keeps the
// plan inside the memory the driver keeps resident, and the desktop floor keeps room for the
// compositor a desktop session shares the card with.

#include "runtime/contract/automatic_cache.h"

#include <cstdint>
#include <cstdio>
#include <limits>
#include <optional>
#include <stdexcept>

namespace {

using ninfer::runtime::automatic_device_room;

constexpr std::uint64_t kGiB = 1ULL << 30;

void check(bool condition, const char* message) {
    if (!condition) { throw std::runtime_error(message); }
}

// No published budget (native Linux, or a driver that answers nothing): free above the margin.
void free_room_without_a_budget() {
    check(automatic_device_room(6 * kGiB, 24 * kGiB, std::nullopt, 384ULL << 20, 512ULL << 20) ==
              6 * kGiB - (384ULL << 20),
          "without a budget the free room above the margin stands");
    check(automatic_device_room(256ULL << 20, 24 * kGiB, std::nullopt, 384ULL << 20, 512ULL << 20) == 0,
          "free memory below the margin leaves no room");
    check(automatic_device_room(6 * kGiB, 24 * kGiB, 0, 384ULL << 20, 512ULL << 20) ==
              6 * kGiB - (384ULL << 20),
          "a zero budget is no budget");
}

// The budget bounds the plan: allocation + desktop floor may not be crossed.
void budget_bounds_the_room() {
    const std::uint64_t free_bytes  = 5 * kGiB;
    const std::uint64_t total_bytes = 24 * kGiB;
    const std::uint64_t allocated   = total_bytes - free_bytes;
    // A budget 1 GiB above the allocation, with a 512 MiB floor, leaves 512 MiB of room even though
    // the free counter offers ~4.6 GiB.
    check(automatic_device_room(free_bytes, total_bytes, allocated + kGiB, 384ULL << 20,
                                512ULL << 20) == 512ULL << 20,
          "the budget less its floor bounds the room");
    // The budget sits exactly at the allocation plus the floor: no room, never a negative one.
    check(automatic_device_room(free_bytes, total_bytes, allocated + (512ULL << 20), 384ULL << 20,
                                512ULL << 20) == 0,
          "a budget consumed by the floor leaves no room");
    // Already past the budget (the driver is paging): still no room.
    check(automatic_device_room(free_bytes, total_bytes, allocated / 2, 384ULL << 20,
                                512ULL << 20) == 0,
          "an allocation past the budget leaves no room");
    const auto max_bytes = std::numeric_limits<std::uint64_t>::max();
    check(automatic_device_room(kGiB, max_bytes, max_bytes, 0, 2 * kGiB) == 0,
          "the usage and floor cannot wrap and create room");
}

// The smaller of the two bounds wins, and the keep margin still applies.
void the_tighter_bound_wins() {
    const std::uint64_t free_bytes  = 2 * kGiB;
    const std::uint64_t total_bytes = 24 * kGiB;
    const std::uint64_t allocated   = total_bytes - free_bytes;
    check(automatic_device_room(free_bytes, total_bytes, allocated + 8 * kGiB, 384ULL << 20,
                                512ULL << 20) == free_bytes - (384ULL << 20),
          "a generous budget keeps the free bound");
    check(automatic_device_room(free_bytes, total_bytes, allocated + kGiB, 384ULL << 20,
                                512ULL << 20) == kGiB - (512ULL << 20),
          "a tight budget wins over a larger free bound");
}

// A device that reports every byte free is still bounded by its budget.
void an_idle_device_is_still_bounded() {
    check(automatic_device_room(24 * kGiB, 24 * kGiB, 23 * kGiB, 384ULL << 20, 512ULL << 20) ==
              23 * kGiB - (512ULL << 20),
          "an idle device's room stops at its budget less the floor");
}

void external_allocations_count_against_headroom() {
    constexpr auto keep = kGiB / 4;
    constexpr auto floor = kGiB / 2;
    check(automatic_device_room(6 * kGiB, 24 * kGiB, 19 * kGiB, keep, floor) == floor,
          "the remaining budget includes device allocations outside the process");
    check(automatic_device_room(5 * kGiB, 24 * kGiB, 19 * kGiB, keep, floor) == 0,
          "an additional external allocation exhausts the remaining budget");
}

} // namespace

int main() {
    try {
        free_room_without_a_budget();
        budget_bounds_the_room();
        the_tighter_bound_wins();
        an_idle_device_is_still_bounded();
        external_allocations_count_against_headroom();
    } catch (const std::exception& error) {
        std::fprintf(stderr, "FAIL automatic cache: %s\n", error.what());
        return 1;
    }
    std::printf("OK automatic cache room: free, budget and floor bounds\n");
    return 0;
}
