#pragma once
#include <algorithm>
#include <array>
#include <cmath>
#include <optional>
#include <sstream>
#include <string>
#include <vector>

namespace peer_state {
struct Sample {
    long long timestamp_ms = 0;
    std::array<int, 4> pose{};
    std::string vehicle;
    std::array<double, 9> orientation{};
};

inline std::optional<std::vector<std::string>> roster(const std::string& text, const std::string& self) {
    std::istringstream input(text);
    std::string word;
    if (!(input >> word) || word != "peers") return {};
    std::vector<std::string> peers;
    while (input >> word) {
        if (word == self || word.size() > 32 || peers.size() >= 32 ||
            word.find_first_not_of("abcdefghijklmnopqrstuvwxyz0123456789_-") != std::string::npos ||
            std::find(peers.begin(), peers.end(), word) != peers.end()) return {};
        peers.push_back(word);
    }
    return peers;
}

inline std::optional<Sample> parse(const std::string& text, long long server_now, bool allow_full = false) {
    std::istringstream input(text);
    Sample sample;
    std::string extra;
    if (!(input >> sample.timestamp_ms) || sample.timestamp_ms < server_now-2000 ||
        sample.timestamp_ms > server_now+2000) return {};
    for (int& value : sample.pose)
        if (!(input >> value) || value < -100000000 || value > 100000000) return {};
    if (sample.pose[3] < -18000 || sample.pose[3] > 18000) return {};
    if (!(input >> sample.vehicle)) return sample;
    if (!allow_full || sample.vehicle.size() != 32 ||
        sample.vehicle.find_first_not_of("0123456789abcdef") != std::string::npos) return {};
    for (double& axis : sample.orientation) {
        int fixed;
        if (!(input >> fixed) || fixed < -1010000 || fixed > 1010000) return {};
        axis = fixed / 1000000.0;
    }
    if (input >> extra) return {};
    const auto& m = sample.orientation;
    for (int i : {0,3,6})
        if (std::abs(std::hypot(m[i], m[i+1], m[i+2])-1) >= .01) return {};
    if (std::hypot(m[1]*m[5]-m[2]*m[4]-m[6], m[2]*m[3]-m[0]*m[5]-m[7],
                   m[0]*m[4]-m[1]*m[3]-m[8]) >= .015) return {};
    return sample;
}
}
