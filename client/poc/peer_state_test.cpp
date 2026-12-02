#include "peer_state.hpp"
#include "sensor.hpp"
#include <cstdlib>

int main() {
    ChassisBinding chassis;
    auto initial = chassis.observe(1, 2);
    if (!initial || chassis.observe(1, 2) != initial || chassis.observe(3, 2) == initial) return EXIT_FAILURE;
    auto switched = chassis.observe(3, 2);
    chassis.release(); // Garage or map transition followed by address reuse.
    auto deployed = chassis.observe(3, 2);
    if (deployed == switched || chassis.observe(3, 4) == deployed) return EXIT_FAILURE;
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
    const std::string head = "1796140000000 123 456 789 120 ";
    const std::string id = "0123456789abcdef0123456789abcdef";
    const std::string slope = " 1000000 0 0 0 866025 500000 0 -500000 866025";
    auto full = peer_state::parse(head + id + slope, now, true);
    if (!full || full->vehicle != id || full->orientation[5] != .5 ||
        peer_state::parse(head + id + slope, now) || peer_state::parse(head + "foreign" + slope, now, true) ||
        peer_state::parse(head + id + " 1000000 0 0 0 1000000 0 0 0 -1000000", now, true) ||
        peer_state::parse(head + id + slope + " extra", now, true)) return EXIT_FAILURE;
    return EXIT_SUCCESS;
}
