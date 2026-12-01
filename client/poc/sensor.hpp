#pragma once
#include <array>
#include <optional>
#include <string>

class Sensor {
public:
    bool initialize();
    std::string level() const;
    std::optional<std::array<int, 4>> pose();
private:
    uintptr_t image_ = 0, level_slot_ = 0, last_truck_ = 0;
    size_t body_offset_ = 0;
};
