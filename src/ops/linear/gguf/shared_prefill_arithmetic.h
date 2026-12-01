#pragma once

// Experimental, host-thread-local dispatch context for a single small packed prefill.
// No flag persists across requests, graph captures, or exceptions.
namespace ninfer::ops::detail {
inline thread_local bool shared_prefill_vector_arithmetic_active = false;

class ScopedSharedPrefillVectorArithmetic {
public:
    explicit ScopedSharedPrefillVectorArithmetic(bool enabled) noexcept
        : previous_(shared_prefill_vector_arithmetic_active) {
        shared_prefill_vector_arithmetic_active = enabled;
    }
    ScopedSharedPrefillVectorArithmetic(const ScopedSharedPrefillVectorArithmetic&) = delete;
    ScopedSharedPrefillVectorArithmetic& operator=(const ScopedSharedPrefillVectorArithmetic&) = delete;
    ~ScopedSharedPrefillVectorArithmetic() {
        shared_prefill_vector_arithmetic_active = previous_;
    }
private:
    bool previous_;
};

[[nodiscard]] inline bool shared_prefill_vector_arithmetic() noexcept {
    return shared_prefill_vector_arithmetic_active;
}
} // namespace ninfer::ops::detail
