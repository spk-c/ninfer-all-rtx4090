#pragma once

// Adaptive MTP verification width (--adaptive-mtp), shared by the Qwen3.5 Programs and the
// Qwen3.8-Flash-Next core, the width of a masked drafter's round in the Qwen3.5 Programs
// (MaskedWidthController), the per-row extents of a packed verification (MtpPackedPlanner), and
// whether a lone request's rounds commit tokens faster than plain decode steps (SpeculationGate).
// Each request keeps an estimate of how far its drafts survive; a batch
// controller picks the verification width that maximizes expected committed tokens per unit of
// round cost, moving between widths only after a candidate has won several rounds and a width has
// held for a few. Round costs are measured per batch size and width as the rounds run; a width not
// yet run is priced from a relative cost shape scaled by the widths that have.

#include "ninfer/ops/context_bucket.h"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <span>

namespace ninfer::runtime {

inline constexpr std::uint32_t kAdaptiveMtpMaximumDrafts = 15;
inline constexpr std::uint32_t kAdaptiveMtpMaximumBatch  = 8;

class MtpAdaptiveSignal final {
public:
    void reset() noexcept { *this = MtpAdaptiveSignal{}; }

    void observe(std::uint32_t proposed, std::uint32_t accepted) noexcept {
        proposed = std::min(proposed, kAdaptiveMtpMaximumDrafts);
        accepted = std::min(accepted, proposed);
        for (std::uint32_t position = 0; position < kAdaptiveMtpMaximumDrafts; ++position) {
            if (position < proposed) {
                const float sample = position < accepted ? 1.0F : 0.0F;
                fast_[position] += kFastAlpha * (sample - fast_[position]);
                slow_[position] += kSlowAlpha * (sample - slow_[position]);
                if (observations_[position] != UINT16_MAX) { ++observations_[position]; }
                if (sample == 1.0F) {
                    if (success_streak_[position] != UINT8_MAX) { ++success_streak_[position]; }
                } else {
                    success_streak_[position] = 0;
                }
                stale_rounds_[position] = 0;
            } else if (stale_rounds_[position] != UINT8_MAX) {
                ++stale_rounds_[position];
                if (stale_rounds_[position] >= kStaleRounds) { success_streak_[position] = 0; }
            }
        }
    }

    // Expected committed tokens of one round verifying `window` drafts, `available` of them ready.
    [[nodiscard]] float expected_tokens(std::uint32_t window,
                                        std::uint32_t available) const noexcept {
        const std::uint32_t extent = std::min({window, available, kAdaptiveMtpMaximumDrafts});
        float expected             = 1.0F;
        float previous             = 1.0F;
        for (std::uint32_t position = 0; position < extent; ++position) {
            const float evidence =
                std::min(1.0F, static_cast<float>(observations_[position]) / 4.0F);
            float estimate = kPriorSurvival[position] +
                             evidence * (0.75F * fast_[position] + 0.25F * slow_[position] -
                                         kPriorSurvival[position]);
            if ((observations_[position] == 0 || stale_rounds_[position] >= kStaleRounds) && position != 0) {
                const float continuation = success_streak_[position - 1U] >= 2 ? 0.85F : 0.60F;
                estimate                 = std::max(estimate, previous * continuation);
            }
            estimate = std::clamp(estimate, 0.0F, previous);
            expected += estimate;
            previous = estimate;
        }
        return expected;
    }

    [[nodiscard]] bool confident_tail(std::uint32_t window) const noexcept {
        return window != 0 && window <= kAdaptiveMtpMaximumDrafts &&
               stale_rounds_[window - 1U] < kStaleRounds &&
               success_streak_[window - 1U] >= kWideningSuccessStreak;
    }

    [[nodiscard]] bool strong_wide_prefix() const noexcept {
        constexpr std::array<float, 3> thresholds{0.75F, 0.60F, 0.45F};
        for (std::size_t position = 0; position < thresholds.size(); ++position) {
            if (observations_[position] < 4 || stale_rounds_[position] >= kStaleRounds ||
                0.75F * fast_[position] + 0.25F * slow_[position] < thresholds[position]) {
                return false;
            }
        }
        return success_streak_[thresholds.size() - 1U] >= kWideningSuccessStreak;
    }

private:
    static constexpr std::uint8_t kStaleRounds = 4;
    static constexpr float kFastAlpha                    = 0.375F;
    static constexpr float kSlowAlpha                    = 0.125F;
    static constexpr std::uint8_t kWideningSuccessStreak = 6;
    static constexpr std::array<float, kAdaptiveMtpMaximumDrafts> kPriorSurvival{
        0.54F,      0.16F,       0.08F,        0.04F,         0.02F,
        0.01F,      0.005F,      0.0025F,      0.00125F,      0.000625F,
        0.0003125F, 0.00015625F, 0.000078125F, 0.0000390625F, 0.00001953125F};

    std::array<float, kAdaptiveMtpMaximumDrafts> fast_ = kPriorSurvival;
    std::array<float, kAdaptiveMtpMaximumDrafts> slow_ = kPriorSurvival;
    std::array<std::uint16_t, kAdaptiveMtpMaximumDrafts> observations_{};
    std::array<std::uint8_t, kAdaptiveMtpMaximumDrafts> stale_rounds_{};
    std::array<std::uint8_t, kAdaptiveMtpMaximumDrafts> success_streak_{};
};

// Round cost by batch size and verification width, in seconds once measured. A width without
// enough rounds is priced from the relative shape below, scaled by the most-run width of its batch
// size; with nothing measured every width is priced in the shape's own units.
class MtpRoundCostModel final {
public:
    void observe(std::size_t batch_size, std::uint32_t window, double seconds, std::uint32_t context = 0) noexcept {
        if (!valid(batch_size, window) || !(seconds > 0.0) || !std::isfinite(seconds) ||
            !std::isfinite(static_cast<float>(seconds)) || !(static_cast<float>(seconds) > 0.0F))
            return;
        const auto bucket = bucket_index(context);
        float& cost           = seconds_[bucket][batch_size - 1U][window - 1U];
        std::uint16_t& counts = samples_[bucket][batch_size - 1U][window - 1U];
        const auto sample     = static_cast<float>(seconds);
        // The first two rounds of each width/context bucket may record CUDA graphs.
        if (counts >= kWarmRounds) {
            cost = counts == kWarmRounds ? sample : cost + kAlpha * (sample - cost);
        }
        if (counts != UINT16_MAX) { ++counts; }
    }

    [[nodiscard]] float cost(std::size_t batch_size, std::uint32_t window,
                             std::uint32_t context = 0) const noexcept {
        if (!valid(batch_size, window)) { return 1.0F; }
        const auto bucket = bucket_index(context);
        const auto& seconds = seconds_[bucket][batch_size - 1U];
        const auto& samples = samples_[bucket][batch_size - 1U];
        if (samples[window - 1U] >= kMeasuredRounds) { return seconds[window - 1U]; }
        std::size_t reference = kAdaptiveMtpMaximumDrafts;
        for (std::size_t index = 0; index < kAdaptiveMtpMaximumDrafts; ++index) {
            if (samples[index] >= kMeasuredRounds &&
                (reference == kAdaptiveMtpMaximumDrafts || samples[index] > samples[reference])) {
                reference = index;
            }
        }
        const float shape = kRelativeCost[window - 1U];
        if (reference != kAdaptiveMtpMaximumDrafts)
            return shape * seconds[reference] / kRelativeCost[reference];

        // Keep all batch costs in the same units within a context bucket. The
        // two-round score can compare this batch with a smaller surviving one;
        // adding an unscaled relative unit to measured seconds would overwhelm
        // real timings. Use the nearest measured batch as an explicit prior.
        for (std::size_t distance = 1; distance < kAdaptiveMtpMaximumBatch; ++distance) {
            for (const auto candidate : {batch_size > distance ? batch_size - distance : 0,
                                         batch_size + distance}) {
                if (candidate == 0 || candidate > kAdaptiveMtpMaximumBatch) continue;
                const auto& other = samples_[bucket][candidate - 1U];
                std::size_t best = kAdaptiveMtpMaximumDrafts;
                for (std::size_t i = 0; i < other.size(); ++i) {
                    if (other[i] >= kMeasuredRounds &&
                        (best == kAdaptiveMtpMaximumDrafts || other[i] > other[best])) best = i;
                }
                if (best != kAdaptiveMtpMaximumDrafts) {
                    const float ratio = (1.0F + 0.25F * float(batch_size - 1U)) /
                                        (1.0F + 0.25F * float(candidate - 1U));
                    return shape * seconds_[bucket][candidate - 1U][best] /
                           kRelativeCost[best] * ratio;
                }
            }
        }
        return shape;
    }

private:
    static constexpr std::size_t bucket_index(std::uint32_t context) noexcept {
        return static_cast<std::size_t>(ops::select_context_bucket(
            std::min(context, ops::kContextBucketTokens.back())));
    }

    [[nodiscard]] static bool valid(std::size_t batch_size, std::uint32_t window) noexcept {
        return batch_size != 0 && batch_size <= kAdaptiveMtpMaximumBatch && window != 0 &&
               window <= kAdaptiveMtpMaximumDrafts;
    }

    static constexpr float kAlpha                  = 0.125F;
    static constexpr std::uint16_t kMeasuredRounds = 4;
    static constexpr std::uint16_t kWarmRounds = 2;
    // Verification cost of 1..15 drafts relative to one, from the upstream adaptive-MTP baseline.
    static constexpr std::array<float, kAdaptiveMtpMaximumDrafts> kRelativeCost{
        1.000F, 1.075F, 1.064F, 1.125F, 1.177F, 1.227F, 1.281F, 1.334F,
        1.388F, 1.442F, 1.496F, 1.550F, 1.604F, 1.658F, 1.712F};

    using Costs = std::array<std::array<float, kAdaptiveMtpMaximumDrafts>, kAdaptiveMtpMaximumBatch>;
    using Counts = std::array<std::array<std::uint16_t, kAdaptiveMtpMaximumDrafts>,
                              kAdaptiveMtpMaximumBatch>;
    std::array<Costs, ops::kContextBucketCount> seconds_{};
    std::array<Counts, ops::kContextBucketCount> samples_{};
};

class MtpAdaptiveBatchController final {
public:
    // Startup graph probes provide a latency prior, not draft-survival or
    // request/cohort evidence. Live rounds continue adapting this estimate.
    void seed_cost(std::uint32_t batch, std::uint32_t window,
                   double seconds, std::uint32_t context) noexcept {
        if (window > maximum_window_) return;
        for (unsigned i = 0; i < 4; ++i) costs_.observe(batch, window, seconds, context);
    }

    // `floor_window` is the narrowest width the controller settles on while every row has that
    // many drafts ready: 3 where narrower widths cost about as much (the Qwen3.5 Programs, whose
    // drafts are ready before the round), 1 where each draft is a step of its own.
    void reset(std::uint32_t maximum_window, std::uint32_t floor_window = 3) noexcept {
        costs_ = {};
        context_ = 0;
        maximum_window_             = std::clamp(maximum_window, 1U, kAdaptiveMtpMaximumDrafts);
        floor_window_               = std::clamp(floor_window, 1U, maximum_window_);
        selected_window_            = default_startup_window();
        candidate_window_           = selected_window_;
        rounds_at_window_           = 0;
        candidate_rounds_           = 0;
        execution_samples_          = {};
        last_width_execution_round_ = {};
        execution_round_            = 0;
        selection_cohort_key_       = 0;
        last_transition_from_       = selected_window_;
        last_transition_to_         = selected_window_;
    }

    // Widths first..last are never chosen: a range whose rounds cost more than the width after it
    // takes. The controller steps over the range as over one width. Kept across reset().
    void avoid(std::uint32_t first, std::uint32_t last) noexcept {
        avoid_first_ = first;
        avoid_last_  = last;
    }

    void observe_execution(std::uint32_t batch_size, std::uint32_t window,
                           double seconds, std::uint32_t context = 0) noexcept {
        if (batch_size == 0 || batch_size > kAdaptiveMtpMaximumBatch || window == 0 ||
            window > maximum_window_ || !(seconds > 0.0) || !std::isfinite(seconds)) {
            return;
        }
        costs_.observe(batch_size, window, seconds, context);
        const std::size_t batch = batch_size - 1U;
        const std::size_t width = window - 1U;
        if (execution_round_ != UINT64_MAX) { ++execution_round_; }
        if (execution_samples_[batch][width] != UINT16_MAX) { ++execution_samples_[batch][width]; }
        last_width_execution_round_[batch][width] = execution_round_;
    }

    // `available` counts each row's ready drafts, `room` its remaining tokens; a new cohort key (a
    // different set of requests) restarts the selection from a short probe.
    [[nodiscard]] std::uint32_t select(std::span<const MtpAdaptiveSignal* const> signals,
                                       std::span<const std::uint32_t> available,
                                       std::span<const std::uint32_t> room,
                                       std::uint64_t cohort_key,
                                       std::uint32_t context = 0) noexcept {
        last_transition_from_ = selected_window_;
        last_transition_to_   = selected_window_;
        if (signals.empty() || signals.size() > kAdaptiveMtpMaximumBatch ||
            signals.size() != available.size() || signals.size() != room.size()) {
            return selected_window_;
        }
        const auto bucket = [](std::uint32_t value) {
            return ops::select_context_bucket(std::min(value, ops::kContextBucketTokens.back()));
        };
        const bool changed_context = bucket(context_) != bucket(context);
        context_ = context;
        if (selection_cohort_key_ != cohort_key || changed_context) {
            selected_window_            = startup_window(signals, available, room);
            candidate_window_           = selected_window_;
            rounds_at_window_           = 0;
            candidate_rounds_           = 0;
            execution_samples_          = {};
            last_width_execution_round_ = {};
            execution_round_            = 0;
            selection_cohort_key_       = cohort_key;
        }
        const std::uint32_t round_window = selected_window_;

        const std::uint32_t minimum_window = minimum_selectable_window(available);
        if (selected_window_ < minimum_window) {
            selected_window_  = minimum_window;
            candidate_window_ = minimum_window;
            rounds_at_window_ = 0;
            candidate_rounds_ = 0;
        }

        std::uint32_t best_window = selected_window_;
        float best_score          = score(selected_window_, signals, available, room);
        const std::uint32_t upward_limit =
            selected_window_ == 1 && maximum_window_ >= 3 ? 3U : wider(selected_window_);
        for (std::uint32_t window = minimum_window; window <= maximum_window_; ++window) {
            if (window > upward_limit || avoided(window)) { continue; }
            const float candidate = score(window, signals, available, room);
            if (candidate > best_score) {
                best_score  = candidate;
                best_window = window;
            }
        }

        if (maximum_window_ >= 6 && best_window < 6) {
            bool all_prefixes_strong = true;
            for (const MtpAdaptiveSignal* signal : signals) {
                all_prefixes_strong = all_prefixes_strong && signal->strong_wide_prefix();
            }
            const std::uint32_t floor_window = widest_admissible_width(
                avoided(6) ? std::min(wider(6), maximum_window_) : 6, best_window, signals.size());
            if (all_prefixes_strong && floor_window != 0) {
                best_window = floor_window;
                best_score  = score(best_window, signals, available, room);
            }
        }

        const float current_score = score(selected_window_, signals, available, room);
        bool confident_probe      = false;
        const std::size_t batch   = signals.size() - 1U;
        if (selected_window_ < maximum_window_) {
            bool has_continuing_row  = false;
            bool all_tails_confident = true;
            for (std::size_t row = 0; row < signals.size(); ++row) {
                if (available[row] < selected_window_ || room[row] <= selected_window_ + 1U) {
                    continue;
                }
                has_continuing_row = true;
                all_tails_confident =
                    all_tails_confident && signals[row]->confident_tail(selected_window_);
            }
            const std::uint32_t next            = wider(selected_window_);
            const std::uint32_t preferred_probe = std::min(
                next > selected_window_ + 1U ? next : wider(next), maximum_window_);
            const std::uint32_t probe_window =
                widest_admissible_width(preferred_probe, selected_window_, signals.size());
            if (probe_window != 0) {
                const std::uint64_t observed_round =
                    last_width_execution_round_[batch][probe_window - 1U];
                const bool probe_due =
                    observed_round == 0 || execution_round_ - observed_round >= 32;
                if (has_continuing_row && all_tails_confident && probe_due) {
                    best_window     = probe_window;
                    best_score      = std::max(score(best_window, signals, available, room),
                                               current_score * 1.011F);
                    confident_probe = true;
                }
            }
        }
        const bool material_gain = best_score > current_score * 1.01F;
        if (best_window != selected_window_ && material_gain) {
            if (candidate_window_ == best_window) {
                if (candidate_rounds_ != UINT8_MAX) { ++candidate_rounds_; }
            } else {
                candidate_window_ = best_window;
                candidate_rounds_ = 1;
            }
            const bool high_width_contraction =
                best_window < selected_window_ && selected_window_ >= 6;
            const bool maximum_width_probation =
                selected_window_ == maximum_window_ &&
                execution_samples_[batch][selected_window_ - 1U] <= 2;
            const std::uint8_t minimum_residency         = confident_probe           ? 2
                                                           : maximum_width_probation ? 2
                                                           : high_width_contraction  ? 12
                                                                                     : 3;
            const std::uint8_t required_candidate_rounds = confident_probe           ? 2
                                                           : maximum_width_probation ? 2
                                                                                     : 4;
            if (candidate_rounds_ >= required_candidate_rounds &&
                rounds_at_window_ >= minimum_residency) {
                selected_window_  = best_window;
                candidate_window_ = best_window;
                rounds_at_window_ = 0;
                candidate_rounds_ = 0;
            }
        } else {
            candidate_window_ = selected_window_;
            candidate_rounds_ = 0;
        }
        if (rounds_at_window_ != UINT8_MAX) { ++rounds_at_window_; }
        last_transition_from_ = round_window;
        last_transition_to_   = selected_window_;
        return selected_window_;
    }

    [[nodiscard]] std::uint32_t selected_window() const noexcept { return selected_window_; }

    [[nodiscard]] bool transitioned() const noexcept {
        return last_transition_from_ != last_transition_to_;
    }

private:
    [[nodiscard]] bool avoided(std::uint32_t window) const noexcept {
        return window >= avoid_first_ && window <= avoid_last_;
    }

    // The next width above `window` that may be chosen.
    [[nodiscard]] std::uint32_t wider(std::uint32_t window) const noexcept {
        return avoided(window + 1U) ? avoid_last_ + 1U : window + 1U;
    }

    [[nodiscard]] std::uint32_t default_startup_window() const noexcept {
        return std::min(3U, maximum_window_);
    }

    [[nodiscard]] std::uint32_t
    minimum_selectable_window(std::span<const std::uint32_t> available) const noexcept {
        if (maximum_window_ < floor_window_) { return 1; }
        for (const std::uint32_t row_available : available) {
            if (row_available < floor_window_) { return 1; }
        }
        return floor_window_;
    }

    [[nodiscard]] std::uint32_t startup_window(std::span<const MtpAdaptiveSignal* const> signals,
                                               std::span<const std::uint32_t> available,
                                               std::span<const std::uint32_t> room) const noexcept {
        const std::uint32_t startup = default_startup_window();
        std::uint32_t best_window   = minimum_selectable_window(available);
        float best_score            = score(best_window, signals, available, room);
        for (std::uint32_t window = best_window + 1U; window <= startup; ++window) {
            const float candidate = score(window, signals, available, room);
            if (candidate > best_score) {
                best_score  = candidate;
                best_window = window;
            }
        }
        return best_window;
    }

    // Expected tokens per unit cost over this round and the next one at the same width.
    [[nodiscard]] float score(std::uint32_t window,
                              std::span<const MtpAdaptiveSignal* const> signals,
                              std::span<const std::uint32_t> available,
                              std::span<const std::uint32_t> room) const noexcept {
        float expected           = 0.0F;
        float future_expected    = 0.0F;
        float cost               = costs_.cost(signals.size(), window, context_);
        std::size_t future_batch = 0;
        for (std::size_t row = 0; row < signals.size(); ++row) {
            if (room[row] == 0) continue;
            const auto ready = std::min(available[row], room[row] - 1U);
            expected += signals[row]->expected_tokens(window, ready);
            const std::uint32_t consumed    = std::min(window, ready) + 1U;
            const std::uint32_t future_room = room[row] > consumed ? room[row] - consumed : 0U;
            const std::uint32_t future_extent =
                std::min(window, future_room > 0 ? future_room - 1U : 0U);
            if (future_room != 0) {
                future_expected += signals[row]->expected_tokens(window, future_extent);
                ++future_batch;
            }
        }
        if (future_batch != 0) {
            expected += future_expected;
            cost += costs_.cost(future_batch, window, context_);
        }
        return expected / std::max(cost, 1e-6F);
    }

    // A width whose cost exceeds what even full acceptance could repay against a narrower one.
    [[nodiscard]] bool physically_dominated(std::uint32_t window,
                                            std::size_t batch_size) const noexcept {
        const float candidate_cost = costs_.cost(batch_size, window, context_);
        for (std::uint32_t narrower = 1; narrower < window; ++narrower) {
            const float narrower_cost = costs_.cost(batch_size, narrower, context_);
            const float maximum_yield_ratio =
                static_cast<float>(window + 1U) / static_cast<float>(narrower + 1U);
            if (candidate_cost >= narrower_cost * maximum_yield_ratio) { return true; }
        }
        return false;
    }

    [[nodiscard]] std::uint32_t widest_admissible_width(std::uint32_t preferred,
                                                        std::uint32_t lower_exclusive,
                                                        std::size_t batch_size) const noexcept {
        for (std::uint32_t window = preferred; window > lower_exclusive; --window) {
            if (!avoided(window) && !physically_dominated(window, batch_size)) { return window; }
        }
        return 0;
    }

    MtpRoundCostModel costs_;
    std::uint32_t context_ = 0;
    std::uint32_t maximum_window_   = 1;
    std::uint32_t floor_window_     = 3;
    std::uint32_t selected_window_  = 1;
    std::uint32_t candidate_window_ = 1;
    std::uint32_t avoid_first_      = 1; // an empty range
    std::uint32_t avoid_last_       = 0;
    std::uint8_t rounds_at_window_  = 0;
    std::uint8_t candidate_rounds_  = 0;
    std::array<std::array<std::uint16_t, kAdaptiveMtpMaximumDrafts>, kAdaptiveMtpMaximumBatch>
        execution_samples_{};
    std::array<std::array<std::uint64_t, kAdaptiveMtpMaximumDrafts>, kAdaptiveMtpMaximumBatch>
        last_width_execution_round_{};
    std::uint64_t execution_round_      = 0;
    std::uint64_t selection_cohort_key_ = 0;
    std::uint32_t last_transition_from_ = 1;
    std::uint32_t last_transition_to_   = 1;
};

// A request's acceptance under a masked drafter's two widths, a narrow n and a wide W. With A the
// drafts a wide round accepts, a narrow round commits min(A, n) + 1 tokens and a wide one adds
// (A - n) when A >= n, so E[wide] = E[narrow] + P(A >= n) * E[A - n | A >= n]. Every round
// measures the first two terms; only a wide round measures the tail, whose last value stands
// while narrow rounds run. Moving averages over about ten rounds.
class MaskedWidthSignal final {
public:
    void observe(std::uint32_t window, std::uint32_t narrow, std::uint32_t accepted) noexcept {
        const float head = static_cast<float>(std::min(accepted, narrow)) + 1.0F;
        narrow_tokens_ += kAlpha * (head - narrow_tokens_);
        full_ += kAlpha * ((accepted >= narrow ? 1.0F : 0.0F) - full_);
        if (window > narrow && accepted >= narrow) {
            tail_ += kAlpha * (static_cast<float>(accepted - narrow) - tail_);
        }
    }

    // Expected committed tokens of a round at `window` (the narrow width or wider) with `ready`
    // drafts the request can still take.
    [[nodiscard]] float expected_tokens(std::uint32_t window, std::uint32_t narrow,
                                        std::uint32_t ready) const noexcept {
        const float expected = window > narrow ? narrow_tokens_ + full_ * tail_ : narrow_tokens_;
        return std::min(expected, static_cast<float>(std::min(window, ready)) + 1.0F);
    }

    // A neutral start for widths n and W: half the narrow drafts kept, half the rounds full, and
    // half the drafts past them kept in a full round.
    void reset(std::uint32_t narrow, std::uint32_t wide) noexcept {
        narrow_tokens_ = 1.0F + 0.5F * static_cast<float>(narrow);
        full_          = 0.5F;
        tail_          = 0.5F * static_cast<float>(wide > narrow ? wide - narrow : 0U);
    }

private:
    static constexpr float kAlpha = 0.1F;
    float narrow_tokens_ = 1.0F;
    float full_          = 0.0F;
    float tail_          = 0.0F;
};

// The width of a masked drafter's round (DFlash, DFlash2 and DSpine in the Qwen3.5 Programs, under
// --adaptive-mtp): the draft window W or n = W/2, each with its own CUDA Graphs. A masked drafter
// makes all of a round's drafts in one pass at the round's width, so a narrower round also drafts
// less. The controller keeps the width with the most expected committed tokens of the round's rows
// (MaskedWidthSignal) per second of round time at that batch size; a width changes after it has led
// by kMargin for kSwitchRounds rounds in a row. Round times grow as contexts lengthen, so the width
// not running is priced from the running width's current time and the ratio of the two widths
// measured close together: a batch size runs the other width kProbeRounds rounds once the selected
// width is measured there, and again every kRefreshRounds rounds. A new request starts from the
// pooled estimate of every request's rounds. Selection, probes and cost samples are isolated by
// batch size and context-length bucket so a short request cannot price a long-context round.
// Survival evidence belongs to a successfully committed, complete neural round.
// Store the observation with the pending transaction, not in the live controller.
// Physical execution timing remains a separate measurement.
struct MaskedRoundFeedback {
    std::uint32_t window = 0;
    std::uint32_t accepted = 0;

    [[nodiscard]] constexpr bool eligible(std::uint32_t committed, bool terminal,
                                           bool cancelled, bool stop_held) const noexcept {
        return window != 0 && window <= kAdaptiveMtpMaximumDrafts &&
               accepted <= window && committed == accepted + 1U &&
               !terminal && !cancelled && !stop_held;
    }
};

class MaskedWidthController final {
public:
    void reset(std::uint32_t wide_window, std::uint32_t narrow_window) noexcept {
        wide_              = std::clamp(wide_window, 1U, kAdaptiveMtpMaximumDrafts);
        narrow_            = std::clamp(narrow_window, 1U, wide_);
        transitioned_      = false;
        batches_           = {};
        for (auto& bucket : batches_) {
            for (auto& batch : bucket) batch.selected = wide_;
        }
        pooled_.reset(narrow_, wide_);
    }

    [[nodiscard]] std::uint32_t wide() const noexcept { return wide_; }
    [[nodiscard]] std::uint32_t narrow() const noexcept { return narrow_; }

    // The estimate a new request starts from.
    [[nodiscard]] const MaskedWidthSignal& pooled() const noexcept { return pooled_; }

    // A round of `window` drafts that one request ran to its full width, `accepted` of them kept.
    void observe_round(MaskedWidthSignal& signal, std::uint32_t window,
                       std::uint32_t accepted) noexcept {
        signal.observe(window, narrow_, accepted);
        pooled_.observe(window, narrow_, accepted);
    }

    // Call only after the transaction has resolved successfully. A complete
    // target-verified round can still be cut by the frontend or cancelled.
    void observe_committed_round(MaskedWidthSignal& signal, MaskedRoundFeedback feedback,
                                 std::uint32_t committed, bool terminal,
                                 bool cancelled, bool stop_held) noexcept {
        if ((feedback.window == wide_ || feedback.window == narrow_) &&
            feedback.eligible(committed, terminal, cancelled, stop_held)) {
            observe_round(signal, feedback.window, feedback.accepted);
        }
    }

    // `room` counts each row's remaining tokens, the round's committed bonus token included.
    [[nodiscard]] std::uint32_t select(std::span<const MaskedWidthSignal* const> signals,
                                       std::span<const std::uint32_t> room,
                                       std::uint32_t context = 0) noexcept {
        transitioned_ = false;
        if (narrow_ == wide_ || signals.empty() || signals.size() > kAdaptiveMtpMaximumBatch ||
            signals.size() != room.size()) {
            return wide_;
        }
        Batch& batch = batches_[context_bucket(context)][signals.size() - 1U];
        if (std::all_of(room.begin(), room.end(), [this](std::uint32_t r) {
                return r <= narrow_ + 1U;
            })) return narrow_;
        const std::uint32_t other = batch.selected == wide_ ? narrow_ : wide_;
        if (batch.probe_rounds > 0) {
            --batch.probe_rounds;
            return other;
        }
        const Width& running = batch.widths[index(batch.selected)];
        const Width& idle    = batch.widths[index(other)];
        if (running.samples >= kMeasuredRounds &&
            (idle.samples == 0 || batch.rounds - idle.last_round > kRefreshRounds)) {
            batch.probe_rounds = (idle.samples == 0 ? kProbeRounds : kRefreshProbeRounds) - 1U;
            return other;
        }
        if (score(batch, other, signals, room) >
            (1.0F + kMargin) * score(batch, batch.selected, signals, room)) {
            if (++batch.challenger_rounds >= kSwitchRounds) {
                batch.selected          = other;
                batch.challenger_rounds = 0;
                transitioned_      = true;
            }
        } else {
            batch.challenger_rounds = 0;
        }
        return batch.selected;
    }

    void observe_execution(std::uint32_t batch_size, std::uint32_t window,
                           double seconds, std::uint32_t context = 0) noexcept {
        if (batch_size == 0 || batch_size > kAdaptiveMtpMaximumBatch ||
            (window != wide_ && window != narrow_) || !(seconds > 0.0) || !std::isfinite(seconds)) {
            return;
        }
        Batch& batch       = batches_[context_bucket(context)][batch_size - 1U];
        Width& width       = batch.widths[index(window)];
        const Width& other = batch.widths[index(window == wide_ ? narrow_ : wide_)];
        const auto sample  = static_cast<float>(seconds);
        ++batch.rounds;
        // A width that has not run for a while starts its average again.
        const bool stale = width.samples == 0 || batch.rounds - width.last_round > kFreshRounds;
        width.seconds    = stale ? sample : width.seconds + kCostAlpha * (sample - width.seconds);
        if (stale) { width.samples = 0; }
        if (width.samples != UINT16_MAX) { ++width.samples; }
        width.last_round = batch.rounds;
        if (other.samples != 0 && batch.rounds - other.last_round <= kFreshRounds) {
            batch.wide_over_narrow =
                batch.widths[1].seconds / std::max(batch.widths[0].seconds, 1e-9F);
        }
    }

    void seed_cost(std::uint32_t batch, std::uint32_t window,
                   double seconds, std::uint32_t context) noexcept {
        if (!batch || batch > kAdaptiveMtpMaximumBatch ||
            (window != wide_ && window != narrow_) ||
            !(seconds > 0.0) || !std::isfinite(seconds) ||
            !(static_cast<float>(seconds) > 0.0F) ||
            !std::isfinite(static_cast<float>(seconds))) return;
        Batch& state = batches_[context_bucket(context)][batch - 1U];
        Width& width = state.widths[index(window)];
        width.seconds = static_cast<float>(seconds);
        width.samples = kMeasuredRounds;
        width.last_round = state.rounds;
        if (state.widths[0].samples && state.widths[1].samples)
            state.wide_over_narrow = state.widths[1].seconds / state.widths[0].seconds;
    }

    // Whether the last select() moved the selected width.
    [[nodiscard]] bool transitioned() const noexcept { return transitioned_; }

private:
    struct Width {
        float seconds          = 0.0F;
        std::uint16_t samples  = 0;
        std::uint32_t last_round = 0;
    };
    struct Batch {
        std::array<Width, 2> widths{}; // narrow, wide
        std::uint32_t rounds   = 0;
        std::uint32_t selected = 1, challenger_rounds = 0, probe_rounds = 0;
        float wide_over_narrow = 0.0F;  // 0 until both widths ran close together
    };

    [[nodiscard]] std::size_t index(std::uint32_t window) const noexcept {
        return window == wide_ ? 1U : 0U;
    }

    // Seconds of a round at `window`: its own current time, else the other width's scaled by their
    // ratio; relative units while neither width has run at this batch size.
    [[nodiscard]] float cost(const Batch& batch, std::uint32_t window) const noexcept {
        const std::size_t own   = index(window);
        const Width& mine       = batch.widths[own];
        const Width& theirs     = batch.widths[1U - own];
        const float ratio       = batch.wide_over_narrow > 0.0F
                                      ? batch.wide_over_narrow
                                      : 1.0F + kRelativeCostPerDraft *
                                                   static_cast<float>(wide_ - narrow_);
        const bool mine_current = mine.samples != 0 &&
                                  batch.rounds - mine.last_round <= kFreshRounds;
        if (mine_current || theirs.samples == 0) {
            if (mine.samples != 0) { return mine.seconds; }
            return own == 1U ? ratio : 1.0F;
        }
        return own == 1U ? theirs.seconds * ratio : theirs.seconds / ratio;
    }

    [[nodiscard]] float score(const Batch& batch, std::uint32_t window,
                              std::span<const MaskedWidthSignal* const> signals,
                              std::span<const std::uint32_t> room) const noexcept {
        float expected = 0.0F;
        for (std::size_t row = 0; row < signals.size(); ++row) {
            if (room[row] == 0) continue;
            const std::uint32_t ready = room[row] - 1U;
            expected += signals[row]->expected_tokens(window, narrow_, ready);
        }
        return expected / std::max(cost(batch, window), 1e-9F);
    }

    static constexpr std::uint32_t kSwitchRounds       = 4;
    static constexpr std::uint32_t kProbeRounds        = 4;
    static constexpr std::uint32_t kRefreshProbeRounds = 2;
    static constexpr std::uint32_t kRefreshRounds      = 96;
    static constexpr std::uint32_t kFreshRounds        = 8;
    static constexpr std::uint16_t kMeasuredRounds     = 4;
    static constexpr float kMargin                     = 0.02F;
    static constexpr float kCostAlpha                  = 0.125F;
    // Round time per extra draft relative to the narrow round, before both widths ran: 15 against 7
    // DSpine drafts took 1.21 times as long for one Qwen3.8-27B request on an RTX 5090, 1.26 for
    // eight.
    static constexpr float kRelativeCostPerDraft = 0.0275F;

    // Keep short-context timing samples out of the long-context cost estimates.
    static constexpr std::size_t context_bucket(std::uint32_t context) noexcept {
        return static_cast<std::size_t>(ops::select_context_bucket(
            std::min(context, ops::kContextBucketTokens.back())));
    }

    std::uint32_t wide_ = 1, narrow_ = 1;
    bool transitioned_ = false;
    std::array<std::array<Batch, kAdaptiveMtpMaximumBatch>, ops::kContextBucketCount> batches_{};
    MaskedWidthSignal pooled_;
};

// Draft extents of a packed verification, where each row verifies only its own anchor and drafts
// and the round's cost follows the total rows verified. Given each row's ready drafts, the plan
// keeps the extents that maximize expected committed tokens per unit of that cost: for every total
// it finds the best split over the rows (a knapsack over each row's expected tokens, whose gains
// shrink with depth), then takes the total with the best ratio. Costs are measured per total as
// rounds run; a total not yet measured is priced from the nearest measured totals, or from a cost
// that grows by a twentieth of one row's per extra row while nothing is measured.
class MtpPackedPlanner final {
public:
    static constexpr std::uint32_t kMaximumRows =
        kAdaptiveMtpMaximumBatch * (kAdaptiveMtpMaximumDrafts + 1U);

    void observe(std::uint32_t rows, double seconds) noexcept {
        if (rows == 0 || rows > kMaximumRows || !(seconds > 0.0) || !std::isfinite(seconds)) { return; }
        float& cost           = seconds_[rows - 1U];
        std::uint16_t& counts = samples_[rows - 1U];
        const auto sample     = static_cast<float>(seconds);
        // The first two rounds of each width/context bucket may record CUDA graphs.
        if (counts >= kWarmRounds) {
            cost = counts == kWarmRounds ? sample : cost + kAlpha * (sample - cost);
        }
        if (counts != UINT16_MAX) { ++counts; }
    }

    [[nodiscard]] float cost(std::uint32_t rows) const noexcept {
        rows = std::clamp(rows, 1U, kMaximumRows);
        if (samples_[rows - 1U] >= kMeasuredRounds) { return seconds_[rows - 1U]; }
        std::uint32_t below = 0;
        std::uint32_t above = 0;
        for (std::uint32_t r = rows; r-- > 1U;) {
            if (samples_[r - 1U] >= kMeasuredRounds) {
                below = r;
                break;
            }
        }
        for (std::uint32_t r = rows + 1U; r <= kMaximumRows; ++r) {
            if (samples_[r - 1U] >= kMeasuredRounds) {
                above = r;
                break;
            }
        }
        const auto shape = [](std::uint32_t r) { return 1.0F + kRowShare * float(r - 1U); };
        if (below != 0 && above != 0) {
            const float t = float(rows - below) / float(above - below);
            return seconds_[below - 1U] + t * (seconds_[above - 1U] - seconds_[below - 1U]);
        }
        if (below != 0) { return seconds_[below - 1U] * shape(rows) / shape(below); }
        if (above != 0) { return seconds_[above - 1U] * shape(rows) / shape(above); }
        return shape(rows);
    }

    // extents[j] in [0, limits[j]]; a row without a signal keeps its limit (a lookup's proposal).
    void plan(std::span<const MtpAdaptiveSignal* const> signals,
              std::span<const std::uint32_t> limits, std::span<std::uint32_t> extents) const noexcept {
        const std::size_t b = signals.size();
        if (b == 0 || b > kAdaptiveMtpMaximumBatch || limits.size() != b || extents.size() != b) {
            return;
        }
        constexpr std::uint32_t kDrafts = kAdaptiveMtpMaximumBatch * kAdaptiveMtpMaximumDrafts;
        constexpr float kNone           = -1.0F;
        // best[j][d]: the most expected tokens of rows [0, j) verifying d drafts in all.
        std::array<std::array<float, kDrafts + 1U>, kAdaptiveMtpMaximumBatch + 1U> best{};
        std::array<std::array<std::uint8_t, kDrafts + 1U>, kAdaptiveMtpMaximumBatch> choice{};
        for (auto& row : best) { row.fill(kNone); }
        best[0][0]          = 0.0F;
        std::uint32_t total = 0;
        for (std::size_t j = 0; j < b; ++j) {
            const std::uint32_t limit = std::min(limits[j], kAdaptiveMtpMaximumDrafts);
            const std::uint32_t first = signals[j] == nullptr ? limit : 0U;
            for (std::uint32_t d = 0; d <= total; ++d) {
                if (best[j][d] == kNone) { continue; }
                for (std::uint32_t e = first; e <= limit; ++e) {
                    const float gain = signals[j] == nullptr
                                           ? 1.0F + kLookupSurvival * float(e)
                                           : signals[j]->expected_tokens(e, limit);
                    if (best[j][d] + gain > best[j + 1U][d + e]) {
                        best[j + 1U][d + e] = best[j][d] + gain;
                        choice[j][d + e]    = static_cast<std::uint8_t>(e);
                    }
                }
            }
            total += limit;
        }
        std::uint32_t chosen = 0;
        float ratio          = kNone;
        for (std::uint32_t d = 0; d <= total; ++d) {
            if (best[b][d] == kNone) { continue; }
            const float candidate =
                best[b][d] / std::max(cost(static_cast<std::uint32_t>(b) + d), 1e-9F);
            if (candidate > ratio * kGain) {
                ratio  = candidate;
                chosen = d;
            }
        }
        for (std::size_t j = b; j-- > 0;) {
            extents[j] = choice[j][chosen];
            chosen -= extents[j];
        }
    }

private:
    static constexpr float kAlpha                  = 0.125F;
    static constexpr std::uint16_t kMeasuredRounds = 4;
    static constexpr std::uint16_t kWarmRounds = 2;
    static constexpr float kRowShare               = 0.05F;
    // A deeper plan replaces a shallower one only for a ratio this much better.
    static constexpr float kGain = 1.005F;
    // The share of a lookup's drafts a plan counts on.
    static constexpr float kLookupSurvival = 0.5F;

    std::array<float, kMaximumRows> seconds_{};
    std::array<std::uint16_t, kMaximumRows> samples_{};
};

// Whether a lone request's speculative rounds commit tokens faster than plain decode steps. Both
// commit the same tokens, so the choice changes only speed. The mode that runs is timed step by
// step (tokens committed, seconds, with the first steps after a switch left out) in moving sums;
// every kRunSteps steps the other mode runs a probe (kPlainProbe plain steps or kRoundProbe rounds,
// the first of them not counted), and the probe's mode runs next when its rate beats the running
// mode's by kMargin. A plain step only slows down as the context grows, so rounds that still lead
// the plain rate last measured by kLead skip the plain probe. A new request starts speculating.
class SpeculationGate final {
public:
    void reset() noexcept { *this = SpeculationGate{}; }

    // Whether the next step runs a round (else a plain decode step).
    [[nodiscard]] bool speculates() const noexcept { return speculating_ != probing_; }

    // A finished step of the mode speculates() named: the tokens it committed and its seconds.
    void observe(std::uint32_t tokens, double seconds) noexcept {
        if (!(seconds > 0.0) || !std::isfinite(seconds)) { return; }
        if (!probing_) {
            if (steps_ >= kWarmSteps) {
                run_tokens_  = run_tokens_ * (1.0 - kAlpha) + tokens;
                run_seconds_ = run_seconds_ * (1.0 - kAlpha) + seconds;
            }
            if (++steps_ >= kRunSteps && run_seconds_ > 0.0) {
                if (speculating_ && plain_seconds_ > 0.0 &&
                    run_tokens_ / run_seconds_ >
                        plain_tokens_ / plain_seconds_ * (1.0 + kLead)) {
                    steps_ = kWarmSteps;
                    return;
                }
                probing_       = true;
                steps_         = 0;
                probe_tokens_  = 0.0;
                probe_seconds_ = 0.0;
            }
            return;
        }
        if (steps_ >= kWarmSteps) {
            probe_tokens_ += tokens;
            probe_seconds_ += seconds;
        }
        const std::uint32_t probe = speculating_ ? kPlainProbe : kRoundProbe;
        if (++steps_ < kWarmSteps + probe) { return; }
        probing_ = false;
        steps_   = 0;
        // The plain rate: the probe's while speculating, else the plain run's.
        plain_tokens_  = speculating_ ? probe_tokens_ : run_tokens_;
        plain_seconds_ = speculating_ ? probe_seconds_ : run_seconds_;
        if (probe_tokens_ / probe_seconds_ > run_tokens_ / run_seconds_ * (1.0 + kMargin)) {
            speculating_ = !speculating_;
            ++switches_;
            // The probe measured the mode that now runs, so its first steps count.
            run_tokens_  = probe_tokens_;
            run_seconds_ = probe_seconds_;
            steps_       = kWarmSteps;
        }
    }

    [[nodiscard]] std::uint32_t switches() const noexcept { return switches_; }

private:
    static constexpr std::uint32_t kWarmSteps  = 1;
    static constexpr std::uint32_t kRunSteps   = 64;
    static constexpr std::uint32_t kPlainProbe = 4;
    static constexpr std::uint32_t kRoundProbe = 8;
    static constexpr double kAlpha             = 1.0 / 16.0;
    static constexpr double kMargin            = 0.03;
    static constexpr double kLead              = 0.10;

    bool speculating_      = true;
    bool probing_          = false;
    std::uint32_t steps_   = 0;
    std::uint32_t switches_ = 0;
    double run_tokens_     = 0.0;
    double run_seconds_    = 0.0;
    double probe_tokens_   = 0.0;
    double probe_seconds_  = 0.0;
    double plain_tokens_   = 0.0;
    double plain_seconds_  = 0.0;
};

class MuseSpeculationGate final {
public:
    void reset() noexcept { *this = MuseSpeculationGate{}; }

    // Whether the next step runs a round (else a plain decode step).
    [[nodiscard]] bool speculates() const noexcept { return speculating_ != probing_; }

    // A finished step of the mode speculates() named: the tokens it committed and its seconds.
    void observe(std::uint32_t tokens, double seconds) noexcept {
        if (!(seconds > 0.0)) { return; }
        observed_ = true;
        if (!probing_) {
            if (steps_ >= kWarmSteps) {
                run_tokens_  = run_tokens_ * (1.0 - kAlpha) + tokens;
                run_seconds_ = run_seconds_ * (1.0 - kAlpha) + seconds;
            }
            if (++steps_ >= run_steps_ && run_seconds_ > 0.0) {
                if (confirming_) {
                    confirming_ = false;
                    steps_      = kWarmSteps;
                    run_steps_  = kRunSteps;
                    if (plain_tokens_ / plain_seconds_ >
                        run_tokens_ / run_seconds_ * (1.0 + kMargin)) {
                        speculating_ = false;
                        ++switches_;
                        run_tokens_  = plain_tokens_;
                        run_seconds_ = plain_seconds_;
                    }
                    return;
                }
                if (speculating_ && plain_seconds_ > 0.0 &&
                    run_tokens_ / run_seconds_ >
                        plain_tokens_ / plain_seconds_ * (1.0 + kLead)) {
                    steps_ = kWarmSteps;
                    return;
                }
                probing_       = true;
                steps_         = 0;
                probe_tokens_  = 0.0;
                probe_seconds_ = 0.0;
            }
            return;
        }
        if (steps_ >= kWarmSteps) {
            probe_tokens_ += tokens;
            probe_seconds_ += seconds;
        }
        const std::uint32_t probe = speculating_ ? kPlainProbe : kRoundProbe;
        if (++steps_ < kWarmSteps + probe) { return; }
        probing_ = false;
        steps_   = 0;
        // The plain rate: the probe's while speculating, else the plain run's.
        plain_tokens_  = speculating_ ? probe_tokens_ : run_tokens_;
        plain_seconds_ = speculating_ ? probe_seconds_ : run_seconds_;
        if (probe_tokens_ / probe_seconds_ > run_tokens_ / run_seconds_ * (1.0 + kMargin)) {
            if (speculating_ &&
                probe_tokens_ / probe_seconds_ < run_tokens_ / run_seconds_ * (1.0 + kFar)) {
                // Plain steps beat the run's rounds narrowly: rounds timed afresh decide.
                confirming_  = true;
                run_tokens_  = 0.0;
                run_seconds_ = 0.0;
                run_steps_   = kWarmSteps + kRoundProbe;
                return;
            }
            speculating_ = !speculating_;
            ++switches_;
            // The probe measured the mode that now runs, so its first steps count.
            run_tokens_  = probe_tokens_;
            run_seconds_ = probe_seconds_;
            steps_       = kWarmSteps;
            run_steps_   = kRunSteps;
        } else if (probe_tokens_ / probe_seconds_ < run_tokens_ / run_seconds_ * (1.0 - kFar)) {
            run_steps_ = std::min(4U * run_steps_, kLongestFarRun);
        } else {
            run_steps_ = std::min(2U * run_steps_, kLongestRun);
        }
    }

    [[nodiscard]] std::uint32_t switches() const noexcept { return switches_; }

    // Whether no step has been observed yet.
    [[nodiscard]] bool fresh() const noexcept { return !observed_; }

    // The mode its runs take, apart from probes.
    [[nodiscard]] bool runs_rounds() const noexcept { return speculating_; }

    // A gate no step has reached starts in the mode `rounds` names, probing the other one after a
    // first run, of kRunSteps steps where the mode is `sure`.
    void start(bool rounds, bool sure) noexcept {
        if (observed_) { return; }
        speculating_ = rounds;
        run_steps_   = sure ? kRunSteps : kFirstRunSteps;
    }

    // Other text from here on: rounds run again, timed afresh, and probe plain steps after a run of
    // kRunSteps steps, since a text's first rounds may keep fewer drafts than its later ones. The
    // plain rate last measured stands, a plain run under way giving it; a probe under way ends.
    void renew() noexcept {
        if (!observed_) { return; }
        if (!speculating_ && !probing_ && run_seconds_ > 0.0) {
            plain_tokens_  = run_tokens_;
            plain_seconds_ = run_seconds_;
        }
        speculating_ = true;
        probing_     = false;
        confirming_  = false;
        steps_       = 0;
        run_steps_   = kRunSteps;
        run_tokens_  = 0.0;
        run_seconds_ = 0.0;
    }

private:
    static constexpr std::uint32_t kWarmSteps  = 1;
    static constexpr std::uint32_t kFirstRunSteps = 16;
    static constexpr std::uint32_t kRunSteps   = 64;
    static constexpr std::uint32_t kLongestRun = 1024;
    static constexpr std::uint32_t kLongestFarRun = 4096;
    static constexpr std::uint32_t kPlainProbe = 4;
    static constexpr std::uint32_t kRoundProbe = 8;
    static constexpr double kAlpha             = 1.0 / 16.0;
    static constexpr double kMargin            = 0.03;
    static constexpr double kLead              = 0.10;
    static constexpr double kFar               = 0.25;

    bool speculating_      = true;
    bool probing_          = false;
    bool confirming_       = false; // rounds timed afresh after a plain probe that won
    bool observed_         = false;
    std::uint32_t steps_   = 0;
    std::uint32_t switches_ = 0;
    std::uint32_t run_steps_ = kFirstRunSteps;
    double run_tokens_     = 0.0;
    double run_seconds_    = 0.0;
    double probe_tokens_   = 0.0;
    double probe_seconds_  = 0.0;
    double plain_tokens_   = 0.0;
    double plain_seconds_  = 0.0;
};

// Whether a step of `rows` decoding requests (1 to kMaximumRows) runs a speculative
// round or a plain batched step: a MuseSpeculationGate for each count of requests, timed only on steps
// that ran every one of those requests and nothing else. Each row's drafts cost a verification
// column, and how a card's rounds grow with columns sets the count from which plain steps commit
// tokens faster; the gates find it on the card that runs. Their measurements outlive requests. A
// round gains less over plain steps the more rows it verifies, so a count no step has reached yet
// starts in plain steps where a smaller count runs them and in rounds where a larger count runs
// them, sure of either; else in the mode of the nearest count that has run (the smaller of two as
// near), else in rounds. A lone request's rounds gain on plain steps by how far its own drafts
// survive, which its text decides, so another lone request starts the gate of one request in
// rounds again (MuseSpeculationGate::renew); counts of several requests average their texts and keep
// their runs.
class BatchSpeculationGate final {
public:
    static constexpr std::size_t kMaximumRows = 32;

    // The request that a step of one request runs, by an identity no later request repeats; call it
    // before speculates(1).
    void lone(std::uint64_t request) noexcept {
        if (request == lone_) { return; }
        lone_ = request;
        gates_[0].renew();
    }

    [[nodiscard]] bool speculates(std::size_t rows) const noexcept {
        if (rows == 0 || rows > gates_.size()) { return true; }
        const MuseSpeculationGate& gate = gates_[rows - 1U];
        return gate.fresh() ? prior(rows).rounds : gate.speculates();
    }

    // A step that ran exactly `rows` requests in the mode speculates(rows) named.
    void observe(std::size_t rows, std::uint32_t tokens, double seconds) noexcept {
        if (rows == 0 || rows > gates_.size()) { return; }
        MuseSpeculationGate& gate = gates_[rows - 1U];
        if (gate.fresh()) {
            const Prior start = prior(rows);
            gate.start(start.rounds, start.sure);
        }
        gate.observe(tokens, seconds);
    }

    [[nodiscard]] std::uint32_t switches(std::size_t rows) const noexcept {
        return rows != 0 && rows <= gates_.size() ? gates_[rows - 1U].switches() : 0U;
    }

private:
    struct Prior {
        bool rounds = true;
        bool sure   = false;
    };

    // The mode a count no step has reached starts in (see the class comment).
    [[nodiscard]] Prior prior(std::size_t rows) const noexcept {
        const std::size_t at = rows - 1U;
        for (std::size_t r = 0; r < at; ++r) {
            if (!gates_[r].fresh() && !gates_[r].runs_rounds()) { return {false, true}; }
        }
        for (std::size_t r = at + 1U; r < gates_.size(); ++r) {
            if (!gates_[r].fresh() && gates_[r].runs_rounds()) { return {true, true}; }
        }
        for (std::size_t d = 1; d < gates_.size(); ++d) {
            if (at >= d && !gates_[at - d].fresh()) { return {gates_[at - d].runs_rounds(), false}; }
            if (at + d < gates_.size() && !gates_[at + d].fresh()) {
                return {gates_[at + d].runs_rounds(), false};
            }
        }
        return {};
    }

    std::array<MuseSpeculationGate, kMaximumRows> gates_{};
    std::uint64_t lone_ = UINT64_MAX;
};

} // namespace ninfer::runtime
