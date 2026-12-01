#include "peer_state.hpp"
#include <cstdlib>

int main() {
    const auto list = peer_state::roster("peers driver_two guest", "driver_one");
    if (!list || list->size() != 2 || list->front() != "driver_two") return EXIT_FAILURE;
    if (!peer_state::roster("peers", "one") || peer_state::roster("peers one", "one") ||
        peer_state::roster("peers other other", "one") || peer_state::roster("peers bad/path", "one") ||
        peer_state::roster("empty", "one")) return EXIT_FAILURE;
    constexpr long long now = 1796140000000;
    auto value = peer_state::parse("1796139999900 4500 -200 700 120", now);
    if (!value || value->pose[1] != -200 || value->timestamp_ms != now - 100) return EXIT_FAILURE;
    if (peer_state::parse("empty", now) || peer_state::parse("1796139997000 1 2 3 4", now) ||
        peer_state::parse("1796140004000 1 2 3 4", now) || peer_state::parse("1796140000000 1 2 3 18001", now) ||
        peer_state::parse("1796140000000 1 2 -100000001 0", now) ||
        peer_state::parse("1796140000000 1 2 3 4 extra", now)) return EXIT_FAILURE;
    return EXIT_SUCCESS;
}
