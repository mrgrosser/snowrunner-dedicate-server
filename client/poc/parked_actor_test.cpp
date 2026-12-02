#include "sensor.hpp"
#include <algorithm>
#include <array>
#include <cmath>
#include <cstring>
#include <iostream>
#include <limits>
#include <stdexcept>
#include <vector>

namespace {
void check(bool ok, const char* description) {
    if (!ok) throw std::runtime_error(description);
}

// All objects live in this fixture process. Only Sensor reads their bytes.
struct Object {
    alignas(uintptr_t) std::array<unsigned char, 4096> bytes{};
    uintptr_t address() const { return reinterpret_cast<uintptr_t>(bytes.data()); }
    template<typename T> void set(size_t offset, const T& value) {
        check(offset+sizeof(T) <= bytes.size(), "fixture field overflow");
        std::memcpy(bytes.data()+offset, &value, sizeof(T));
    }
};
struct Truck {
    Object truck, action, listener, chassis;
};

constexpr std::array<double, 9> orientation{0,0,1, 0,1,0, -1,0,0};
constexpr std::array<int, 4> spawn{18000, 12000, 39000, 0};
constexpr std::array<float, 16> parked{0,0,1,0, 0,1,0,0, -1,0,0,0, 18,12,39,1};
}

class ParkedActorGraph {
    std::vector<unsigned char> image = std::vector<unsigned char>(0x2a93bf8 + sizeof(uintptr_t));
    size_t next = 0x1000;
    Object control, world, foreign_world, alternate_listener;
    Truck local, remote, extra;
    std::array<uintptr_t, 4> entries{};
    Sensor sensor;
    uintptr_t control_type, action_type, listener_type, chassis_type, world_type;

    template<typename T> void image_field(size_t offset, const T& value) {
        check(offset+sizeof(T) <= image.size(), "fixture image overflow");
        std::memcpy(image.data()+offset, &value, sizeof(value));
    }
    uintptr_t rtti(const char* name) {
        const auto image_base = reinterpret_cast<uintptr_t>(image.data());
        size_t type = next, locator = type+128, vtable = type+192;
        next += 256;
        std::memcpy(image.data()+type+16, name, std::strlen(name)+1);
        image_field(locator+12, static_cast<uint32_t>(type));
        image_field(vtable-8, image_base+locator);
        return image_base+vtable;
    }
    void create(Truck& t) {
        t.action.set(0, action_type);
        t.action.set(16, world.address());
        t.action.set(48, t.truck.address());
        t.listener.set(0, listener_type);
        t.listener.set(8, t.action.address());
        t.truck.set(104, t.action.address());
        t.truck.set(112, t.listener.address());
        t.truck.set(1488, t.chassis.address());
        t.chassis.set(0, chassis_type);
        t.chassis.set(0x170, parked);
    }
    void listeners(std::initializer_list<uintptr_t> active) {
        entries.fill(0);
        std::copy(active.begin(), active.end(), entries.begin());
        world.set(504, reinterpret_cast<uintptr_t>(entries.data()));
        world.set(512, static_cast<uint32_t>(active.size()));
        world.set(516, static_cast<uint32_t>(entries.size()));
    }
    auto find(const std::optional<Sensor::Actor>& bound = {}) const {
        return sensor.parked_actor(spawn, orientation, bound);
    }
public:
    ParkedActorGraph() {
        sensor.image_ = reinterpret_cast<uintptr_t>(image.data());
        control_type = rtti(".?AVTRUCK_CONTROL@combine@@");
        action_type = rtti(".?AVcombineTruckAction@combine@@");
        listener_type = rtti(".?AVcombineTruckPostSimulationListener@combine@@");
        chassis_type = rtti(".?AVhkpRigidBody@@");
        world_type = rtti(".?AVhkpWorld@@");
        create(local); create(remote); create(extra);
        world.set(0, world_type); foreign_world.set(0, world_type);
        control.set(0, control_type); control.set(8,local.truck.address());
        image_field(0x2a93bf8,control.address());
    }
    void run() {
        const auto local_id = local.listener.address(), remote_id = remote.listener.address();
        const auto local_pose = sensor.pose();
        check(local_pose && local_pose->wire[0] == spawn[0] && local_pose->orientation == orientation,
              "fixture requires a real local sensor binding");
        listeners({local_id});
        check(!find(), "same-pose local truck was selected");
        listeners({local_id, remote_id});
        const auto first = find();
        check(first && *first == Sensor::Actor{world.address(),remote.truck.address(),remote_id,
                                              remote.action.address(),remote.chassis.address()}, "unique remote not bound");
        listeners({local_id, remote_id, extra.listener.address()});
        check(!find(), "competing same-pose trucks must be ambiguous");
        listeners({local_id, remote_id, remote_id});
        check(!find(), "duplicate listener accepted");
        listeners({local_id, remote_id});
        remote.action.set(16,foreign_world.address());
        check(!find() && !find(first), "cross-world listener accepted");
        remote.action.set(16,world.address());
        remote.truck.set(1488,local.chassis.address());
        check(!find(), "second truck borrowing the local chassis accepted");
        remote.truck.set(1488,remote.chassis.address());
        auto matrix = parked; matrix[12] += .30f;
        remote.chassis.set(0x170,matrix);
        check(!find() && find(first)==first, "spawn distance and retained identity are separate checks");
        matrix = parked; matrix[2] = -1; matrix[8] = 1;
        remote.chassis.set(0x170,matrix);
        check(!find(), "opposite heading accepted");
        matrix[2] = std::numeric_limits<float>::quiet_NaN();
        remote.chassis.set(0x170,matrix);
        check(!find(), "nonfinite calibration accepted");
        remote.chassis.set(0x170,parked);
        local.truck.set(112,uintptr_t{0});
        listeners({0,remote_id});
        check(!find(), "null slot treated as a registered local listener");
        local.truck.set(112,local_id);
        listeners({local_id});
        check(!find(first), "removed remote listener retained");
        alternate_listener.set(0,listener_type);
        alternate_listener.set(8,remote.action.address());
        remote.truck.set(112,alternate_listener.address());
        listeners({local_id,alternate_listener.address()});
        check(!find(first) && find() && find()->listener==alternate_listener.address(), "listener replacement reused stale identity");
        sensor.end_binding();
        check(!find(), "released local binding remained valid");
        const auto reacquired = sensor.pose();
        check(reacquired && reacquired->binding != local_pose->binding && find().has_value(), "local rebind did not start a new generation");
        check(reacquired->position==local_pose->position && reacquired->orientation==local_pose->orientation,
              "local truck transform changed during remote binding");
    }
};

int main() {
    try {
        ParkedActorGraph test;
        test.run();
        std::cout << "Parked object graph passed identity, exclusion, transform, ambiguity, replacement and release checks.\n";
        return 0;
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
}
