#pragma once

// The room an automatic device cache may take at startup, as a contract shared by the executors
// that grow a cache from what the device has free.

#include <algorithm>
#include <cstdint>
#include <optional>

namespace ninfer::runtime {

// Room in bytes the automatic cache may take: what the device reports free above
// `keep_free_bytes`, and — where the driver publishes a WDDM local budget — never past that budget
// less `desktop_floor_bytes` and a conservative device-wide usage estimate
// (`total_bytes - free_bytes`).
//
// WDDM pages a process's dedicated allocations out to shared system memory once its budget is
// reached, so a cache sized from `cudaMemGetInfo` alone can be paged back out while it is in use:
// the plan then reads as resident but every access straddles PCIe. Bounding the plan by the budget
// keeps it inside what the driver will actually keep resident. Without a published budget the
// free-based room stands, which is what native Linux reports.
[[nodiscard]] inline std::uint64_t automatic_device_room(std::uint64_t free_bytes,
                                                          std::uint64_t total_bytes,
                                                          std::optional<std::uint64_t> budget_bytes,
                                                          std::uint64_t keep_free_bytes,
                                                          std::uint64_t desktop_floor_bytes) noexcept {
    const std::uint64_t free_room = free_bytes > keep_free_bytes ? free_bytes - keep_free_bytes : 0;
    if (!budget_bytes.has_value() || *budget_bytes == 0) { return free_room; }
    const std::uint64_t allocated = total_bytes > free_bytes ? total_bytes - free_bytes : 0;
    const std::uint64_t after_usage = *budget_bytes > allocated ? *budget_bytes - allocated : 0;
    const std::uint64_t budget_room =
        after_usage > desktop_floor_bytes ? after_usage - desktop_floor_bytes : 0;
    return std::min(free_room, budget_room);
}

} // namespace ninfer::runtime
