#pragma once

#include <cstddef>
#include <string_view>

namespace ninfer::text {

inline constexpr std::size_t kMaxJsonNesting = 128;

// Bound stack use before passing untrusted data into recursive JSON processing.
// This is a depth guard, not a syntax validator; the JSON parser still validates syntax.
[[nodiscard]] inline bool nests_too_deep(std::string_view input,
                                        std::size_t limit = kMaxJsonNesting) noexcept {
    std::size_t depth = 0;
    bool quoted = false, escaped = false;
    for (const char c : input) {
        if (quoted) {
            if (escaped) { escaped = false; }
            else if (c == '\\') { escaped = true; }
            else if (c == '"') { quoted = false; }
        } else if (c == '"') {
            quoted = true;
        } else if (c == '[' || c == '{') {
            if (++depth > limit) { return true; }
        } else if ((c == ']' || c == '}') && depth > 0) {
            --depth;
        }
    }
    return false;
}

} // namespace ninfer::text
