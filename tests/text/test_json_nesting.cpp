#include "text/json_nesting.h"

#include <iostream>
#include <string>

int main() {
    using ninfer::text::nests_too_deep;
    const auto nested = [](std::size_t depth) {
        return std::string(depth, '[') + "0" + std::string(depth, ']');
    };
    if (nests_too_deep(nested(128)) || !nests_too_deep(nested(129)) ||
        !nests_too_deep(nested(100000)) ||
        nests_too_deep("\"" + std::string(100000, '[') + "\"") ||
        nests_too_deep(R"({"x":"escaped quote \" and [ {"})") ||
        nests_too_deep(R"({"x":"escaped slash \\"})") ||
        !nests_too_deep(R"({"x":[{}]})", 2) ||
        nests_too_deep(R"({"x":[{}]})", 3)) {
        std::cerr << "JSON nesting boundary or quoting failed\n";
        return 1;
    }
    std::cout << "JSON nesting limits: OK\n";
    return 0;
}
