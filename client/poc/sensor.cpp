#include <windows.h>
#include <algorithm>
#include <cmath>
#include <cstring>
#include <vector>
#include "sensor.hpp"

namespace {
bool read_bytes(uintptr_t address, void* dest, size_t size) {
    SIZE_T count = 0;
    return address && ReadProcessMemory(GetCurrentProcess(), reinterpret_cast<const void*>(address),
                                        dest, size, &count) && count == size;
}
template<typename T> T read(uintptr_t address) {
    T value{};
    return read_bytes(address, &value, sizeof(value)) ? value : T{};
}
bool class_is(uintptr_t image, uintptr_t obj, const char* name) {
    auto vtable = read<uintptr_t>(obj);
    constexpr uintptr_t image_size = 0x2e07000;
    if (vtable < image + 8 || vtable >= image + image_size) return false;
    auto locator = read<uintptr_t>(vtable - 8);
    if (locator < image || locator >= image + image_size - 24) return false;
    auto type_rva = read<uint32_t>(locator + 12);
    if (!type_rva || type_rva > image_size - 96) return false;
    char actual[80]{};
    return read_bytes(image + type_rva + 16, actual, sizeof(actual)) &&
           std::memchr(actual, 0, sizeof(actual)) && std::strcmp(actual, name) == 0;
}
}

bool Sensor::initialize() {
    image_ = reinterpret_cast<uintptr_t>(GetModuleHandleW(nullptr));
    auto pe = image_ + read<IMAGE_DOS_HEADER>(image_).e_lfanew;
    auto nt = read<IMAGE_NT_HEADERS64>(pe);
    if (nt.Signature != IMAGE_NT_SIGNATURE || nt.FileHeader.TimeDateStamp != 0x6adb8627 ||
        nt.OptionalHeader.SizeOfImage != 0x2e07000) return false;
    // The SDK's game-manager getter has one match in the loaded, licensed game.
    // Resolve only the variable it reads. Never execute or alter the getter.
    constexpr unsigned char tail[]{0x48,0x85,0xc0,0x75,0x01,0xc3,0x80,0x78,0x50,0,0x0f,0x94,0xc0,0xc3};
    auto section_table = pe + offsetof(IMAGE_NT_HEADERS64, OptionalHeader) + nt.FileHeader.SizeOfOptionalHeader;
    uintptr_t found = 0;
    for (unsigned n = 0; n < nt.FileHeader.NumberOfSections; ++n) {
        auto sec = read<IMAGE_SECTION_HEADER>(section_table + n * sizeof(IMAGE_SECTION_HEADER));
        if (!(sec.Characteristics & IMAGE_SCN_MEM_EXECUTE) || !sec.Misc.VirtualSize ||
            sec.VirtualAddress >= nt.OptionalHeader.SizeOfImage ||
            sec.Misc.VirtualSize > nt.OptionalHeader.SizeOfImage - sec.VirtualAddress) continue;
        auto start = image_ + sec.VirtualAddress;
        std::vector<unsigned char> bytes(sec.Misc.VirtualSize);
        if (!read_bytes(start, bytes.data(), bytes.size())) continue;
        for (auto it = bytes.begin(); (it = std::search(it, bytes.end(), std::begin(tail), std::end(tail))) != bytes.end(); ++it) {
            if (it - bytes.begin() < 7 || std::memcmp(&*(it - 7), "\x48\x8b\x05", 3)) continue;
            auto address = start + (it - bytes.begin());
            auto slot = address + read<int32_t>(address - 4);
            if (found || slot < image_ || slot >= image_ + nt.OptionalHeader.SizeOfImage - 8) return false;
            found = slot;
        }
    }
    level_slot_ = found;
    return found != 0;
}

#ifdef TEST_PREPLACED_REPLICA
std::optional<Sensor::Actor> Sensor::parked_actor(const std::array<int,4>& spawn,
                                                  const std::array<double,9>& orientation,
                                                  const std::optional<Actor>& bound) const {
    // Walk the local truck's live post-simulation listener table. Never call a listener.
    auto control = read<uintptr_t>(image_ + 0x2a93bf8);
    if (!class_is(image_,control,".?AVTRUCK_CONTROL@combine@@")) return {};
    auto local = read<uintptr_t>(control+8);
    if (!local || local != last_truck_ || !body_offset_) return {};
    auto action = read<uintptr_t>(local+104);
    if (!class_is(image_,action,".?AVcombineTruckAction@combine@@") || read<uintptr_t>(action+48)!=local) return {};
    auto world = read<uintptr_t>(action+16);
    if (!class_is(image_,world,".?AVhkpWorld@@")) return {};
    struct Table { uintptr_t items; uint32_t count, flags; bool operator==(const Table&) const = default; };
    auto table = read<Table>(world+504);
    if (!table.items || !table.count || table.count>(table.flags & 0x3fffffff) ||
        (table.flags & 0x3fffffff)>1024) return {};
    std::vector<uintptr_t> entries(table.count);
    if (!read_bytes(table.items,entries.data(),entries.size()*sizeof(uintptr_t))) return {};
    auto local_listener = read<uintptr_t>(local+112);
    if (!class_is(image_,local_listener,".?AVcombineTruckPostSimulationListener@combine@@") ||
        read<uintptr_t>(local_listener+8)!=action ||
        std::find(entries.begin(),entries.end(),local_listener)==entries.end()) return {};
    auto local_chassis = read<uintptr_t>(local+body_offset_);
    if (!class_is(image_,local_chassis,".?AVhkpRigidBody@@")) return {};
    std::optional<Actor> result;
    for (auto listener : entries) {
        if (listener==local_listener || !class_is(image_,listener,".?AVcombineTruckPostSimulationListener@combine@@")) continue;
        auto other_action = read<uintptr_t>(listener+8);
        if (!class_is(image_,other_action,".?AVcombineTruckAction@combine@@") ||
            read<uintptr_t>(other_action+16)!=world) continue;
        auto truck = read<uintptr_t>(other_action+48);
        if (!truck || truck==local || read<uintptr_t>(truck+104)!=other_action ||
            read<uintptr_t>(truck+112)!=listener) continue;
        auto chassis = read<uintptr_t>(truck+1488);
        if (!class_is(image_,chassis,".?AVhkpRigidBody@@") ||
            chassis==local_chassis) continue;
        Actor found{world,truck,listener,other_action,chassis};
        if (bound) {
            if (found!=*bound) continue;
        } else {
            std::array<float,16> pose{};
            if (!read_bytes(chassis+0x170,pose.data(),sizeof(pose))) continue;
            double distance=std::hypot(pose[12]-spawn[0]/1000.,pose[13]-spawn[1]/1000.,pose[14]-spawn[2]/1000.);
            if (!std::isfinite(distance) || distance>.25) continue;
            double squared_error=0;
            for (int axis=0;axis<9;++axis) {
                double difference=orientation[axis]-pose[axis/3*4+axis%3];
                squared_error+=difference*difference;
            }
            if (!(squared_error<=.01)) continue;
        }
        if (result) return {};
        result=found;
    }
    std::vector<uintptr_t> after(table.count);
    if (!result || read<Table>(world+504)!=table || !read_bytes(table.items,after.data(),after.size()*sizeof(uintptr_t))
        || entries!=after || read<uintptr_t>(control+8)!=local || read<uintptr_t>(result->truck+1488)!=result->chassis
        || read<uintptr_t>(result->action+48)!=result->truck || read<uintptr_t>(result->action+16)!=world
        || read<uintptr_t>(result->truck+112)!=result->listener || read<uintptr_t>(result->listener+8)!=result->action
        || read<uintptr_t>(result->truck+104)!=result->action
        || read<uintptr_t>(local+104)!=action || read<uintptr_t>(action+16)!=world
        || read<uintptr_t>(action+48)!=local || read<uintptr_t>(local+112)!=local_listener
        || read<uintptr_t>(local_listener+8)!=action || read<uintptr_t>(local+body_offset_)!=local_chassis) return {};
    return result;
}
#endif

std::string Sensor::level() const {
    auto manager = read<uintptr_t>(level_slot_);
    if (!manager) return {};
    auto length = read<int>(manager + 16);
    auto inlined = read<int>(manager + 20);
    if (length < 1 || length > 100 || (inlined != 0 && inlined != 1) || (inlined && length > 15)) return {};
    auto data = inlined ? manager + 24 : read<uintptr_t>(manager + 24);
    std::string result(length, '\0');
    if (!read_bytes(data, result.data(), length) || result.find_first_not_of("0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ_-") != std::string::npos) return {};
    return result;
}

std::optional<ChassisPose> Sensor::pose() {
    auto control = read<uintptr_t>(image_ + 0x2a93bf8);
    if (!class_is(image_, control, ".?AVTRUCK_CONTROL@combine@@")) return {};
    auto truck = read<uintptr_t>(control + 8);
    if (!truck) return {};
    bool truck_changed = truck != last_truck_;
    if (truck_changed || !body_offset_ ||
        !class_is(image_, read<uintptr_t>(truck + body_offset_), ".?AVhkpRigidBody@@")) {
        last_truck_ = truck;
        body_offset_ = 0;
        std::array<uintptr_t, 512> members{};
        if (!read_bytes(truck, members.data(), sizeof(members))) return {};
        for (size_t i = 1; i < members.size(); ++i) {
            if (class_is(image_, members[i], ".?AVhkpRigidBody@@")) {
                body_offset_ = i * sizeof(uintptr_t);
                break;
            }
        }
    }
    if (!body_offset_) return {};
    auto body = read<uintptr_t>(truck + body_offset_);
    std::array<float, 16> matrix{};
    if (!read_bytes(body + 0x170, matrix.data(), sizeof(matrix)) ||
        read<uintptr_t>(control + 8) != truck || read<uintptr_t>(truck + body_offset_) != body) return {};
    for (auto value : matrix) if (!std::isfinite(value)) return {};
    // Havok stores three rotation columns in SIMD lanes, followed by translation.
    ChassisPose result;
    for (int col = 0; col < 3; ++col) {
        for (int row = 0; row < 3; ++row) result.orientation[col*3+row] = matrix[col*4+row];
        if (std::abs(std::hypot(matrix[col*4], matrix[col*4+1], matrix[col*4+2]) - 1) > .005) return {};
    }
    const auto& r = result.orientation;
    if (std::hypot(r[1]*r[5]-r[2]*r[4]-r[6], r[2]*r[3]-r[0]*r[5]-r[7],
                   r[0]*r[4]-r[1]*r[3]-r[8]) > .005) return {};
    for (int n = 0; n < 3; ++n) {
        if (std::abs(matrix[12+n]) > 100000) return {};
        result.position[n] = matrix[12+n];
        result.wire[n] = static_cast<int>(std::lround(matrix[12+n] * 1000.0));
    }
    result.wire[3] = static_cast<int>(std::lround(std::atan2(matrix[0], matrix[2]) * 18000.0 / std::acos(-1.0)));
    result.binding = binding_.observe(truck, body);
    return result;
}
