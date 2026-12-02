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

class ChassisBinding {
public:
    uint64_t observe(uintptr_t truck, uintptr_t body) {
        if (truck != truck_ || body != body_) {
            truck_ = truck;
            body_ = body;
            ++generation_;
        }
        return generation_;
    }
    void release() { truck_ = body_ = 0; }
private:
    uintptr_t truck_ = 0, body_ = 0;
    uint64_t generation_ = 0;
};

class Sensor {
public:
#ifdef TEST_PREPLACED_REPLICA
    struct Actor {
        uintptr_t world, truck, listener, action, chassis;
        bool operator==(const Actor&) const = default;
    };
    std::optional<Actor> parked_actor(const std::array<int,4>& spawn,
                                     const std::array<double,9>& orientation,
                                     const std::optional<Actor>& bound) const;
#endif
    bool initialize();
    std::string level() const;
    std::optional<ChassisPose> pose();
    // End this continuous observation even if the engine later reuses both addresses.
    void end_binding() { last_truck_ = body_offset_ = 0; binding_.release(); }
private:
#ifdef SENSOR_GRAPH_FIXTURE
    friend class ParkedActorGraph;
#endif
    uintptr_t image_ = 0, level_slot_ = 0, last_truck_ = 0;
    size_t body_offset_ = 0;
    ChassisBinding binding_;
};
