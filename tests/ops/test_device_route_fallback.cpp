// Roadmap 6.2: a lookup for a key, a width or a device that the profile knows nothing about must
// leave the Op on its compiled route rather than route it somewhere unqualified. This pins that
// contract at the level every Op sees it, without a GPU: an unknown key answers empty, a width past
// the last band answers empty, and removing an installed profile puts the compiled answer back.
#include "ops/common/device_route.h"

#include <cstdio>
#include <memory>
#include <string>

int main() {
    using ninfer::ops::DeviceRouteBand;
    using ninfer::ops::DeviceRouteProfile;

    // An unknown key never answers, so the Op keeps its compiled choice.
    if (!ninfer::ops::device_route_schedule("route/does-not-exist", 128).empty()) {
        std::fprintf(stderr, "unknown key answered a schedule\n");
        return 1;
    }

    // A profile with one band: [1, 256] routes "wide", and the key must answer there and only there.
    auto profile      = std::make_shared<DeviceRouteProfile>();
    profile->routes["route/only"] = {DeviceRouteBand{256, "wide"}};
    ninfer::ops::install_device_route_profile(profile);
    if (ninfer::ops::device_route_schedule("route/only", 200) != "wide") {
        std::fprintf(stderr, "the installed band did not answer inside its range\n");
        return 1;
    }
    if (!ninfer::ops::device_route_schedule("route/only", 257).empty()) {
        std::fprintf(stderr, "a width past the last band answered anyway\n");
        return 1;
    }

    // Removing the profile returns the compiled route for every key.
    ninfer::ops::install_device_route_profile(nullptr);
    if (!ninfer::ops::device_route_schedule("route/only", 200).empty()) {
        std::fprintf(stderr, "the route survived the profile being removed\n");
        return 1;
    }

    std::printf("PASS device route fallback\n");
    return 0;
}
