#include "pickup_launch.hpp"
#include <iostream>

// No game, server or SDK is loaded. The test controls the synthetic title heartbeat.
int wmain(int argc, wchar_t** argv) {
    if (argc != 2) return 2;
    std::string signal;
    if (!std::getline(std::cin, signal) || signal != "start") return 2;
    bool launched = start_pickup_witness(argv[1], "00000000000000000000000000000001");
    std::cout << (launched ? "started" : "refused") << std::endl;
    if (launched) std::getline(std::cin, signal);
    return 0;
}
