#pragma once
#include <algorithm>
#include <array>
#include <optional>
#include <sstream>
#include <string>
#include <vector>

namespace peer_state {
struct Sample {
    long long timestamp_ms = 0;
    std::array<int, 4> pose{};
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

inline std::optional<Sample> parse(const std::string& text, long long server_now) {
    std::istringstream input(text);
    Sample sample;
    std::string extra;
    if (!(input >> sample.timestamp_ms) || sample.timestamp_ms < server_now-2000 ||
        sample.timestamp_ms > server_now+2000) return {};
    for (int& value : sample.pose)
        if (!(input >> value) || value < -100000000 || value > 100000000) return {};
    if (sample.pose[3] < -18000 || sample.pose[3] > 18000 || (input >> extra)) return {};
    return sample;
}
}
