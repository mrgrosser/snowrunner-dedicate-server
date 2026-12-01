#pragma once
#include <array>
#include <optional>
#include <string>
#include <cstdint>

struct ChassisPose {
    std::array<int, 4> wire{};
    std::array<double, 3> position{};
    std::array<double, 9> orientation{};
    uint64_t binding = 0;
};

class Sensor {
public:
    bool initialize();
    std::string level() const;
    std::optional<ChassisPose> pose();
private:
    uintptr_t image_ = 0, level_slot_ = 0, last_truck_ = 0;
    size_t body_offset_ = 0;
    uintptr_t last_body_ = 0;
    uint64_t binding_ = 0;
};
