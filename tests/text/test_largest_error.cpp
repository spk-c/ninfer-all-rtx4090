#include "largest_error.h"

#include <cmath>
#include <limits>
#include <iostream>

int main() {
    using ninfer::test::keep_largest;
    const auto nan = std::numeric_limits<double>::quiet_NaN();
    double error = 0.0;
    keep_largest(error, 0.25, 0.5);
    if (error != 0.5) { return 1; }
    keep_largest(error, nan);
    if (!std::isinf(error)) { return 1; }
    keep_largest(error, 0.0);
    if (!std::isinf(error)) { return 1; }
    float existing = std::numeric_limits<float>::quiet_NaN();
    keep_largest(existing, 0.0);
    if (!std::isinf(existing)) { return 1; }
    std::cout << "NaN error tracking: OK\n";
    return 0;
}
