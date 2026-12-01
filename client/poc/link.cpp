#include <winsock2.h>
#include <ws2tcpip.h>
#include <windows.h>
#include <bcrypt.h>
#include <array>
#include <chrono>
#include <filesystem>
#include <fstream>
#include <iomanip>
#include <regex>
#include <sstream>
#include <vector>
#include "sensor.hpp"

namespace fs = std::filesystem;
namespace {
using Bytes = std::array<unsigned char, 32>;
std::string hex(const unsigned char* data, size_t count) {
    std::string result;
    for (size_t i = 0; i < count; ++i) {
        constexpr char digits[] = "0123456789abcdef";
        result += digits[data[i] >> 4];
        result += digits[data[i] & 15];
    }
    return result;
}
std::string nonce() {
    std::array<unsigned char, 16> bytes{};
    if (BCryptGenRandom(nullptr, bytes.data(), 16, BCRYPT_USE_SYSTEM_PREFERRED_RNG) < 0) return {};
    return hex(bytes.data(), bytes.size());
}
long long utc_ms() {
    return std::chrono::duration_cast<std::chrono::milliseconds>(
        std::chrono::system_clock::now().time_since_epoch()).count();
}
void log_state(const fs::path& dir, const std::string& message) {
    auto path = dir / "connection.log";
    std::error_code ec;
    if (fs::file_size(path, ec) > 256 * 1024 && !ec) {
        MoveFileExW(path.c_str(), (dir / "previous.log").c_str(), MOVEFILE_REPLACE_EXISTING);
    }
    std::ofstream(path, std::ios::app) << utc_ms() << " " << message << "\n";
}
struct Link {
    SOCKET socket = INVALID_SOCKET;
    BCRYPT_ALG_HANDLE algorithm = nullptr;
    Bytes key{};
    std::string player, world;
    long long clock_offset_ms = 0;

    ~Link() {
        if (socket != INVALID_SOCKET) closesocket(socket);
        if (algorithm) BCryptCloseAlgorithmProvider(algorithm, 0);
        SecureZeroMemory(key.data(), key.size());
    }
    bool open(const fs::path& dir) {
        const auto ini = dir / "connection.ini";
        auto get = [&](const wchar_t* name) {
            wchar_t buffer[512]{};
            GetPrivateProfileStringW(L"world", name, L"", buffer, 512, ini.c_str());
            std::wstring wide(buffer);
            return std::string(wide.begin(), wide.end());
        };
        player = get(L"player");
        world = get(L"world");
        auto secret = get(L"key");
        if (!std::regex_match(secret, std::regex("[0-9a-f]{64}")) ||
            !std::regex_match(player, std::regex("[a-z0-9_-]{1,32}")) ||
            !std::regex_match(world, std::regex("[A-Za-z0-9_-]{1,64}"))) return false;
        for (size_t i = 0; i < key.size(); ++i) key[i] = static_cast<unsigned char>(std::stoul(secret.substr(i*2, 2), nullptr, 16));
        SecureZeroMemory(secret.data(), secret.size());
        if (BCryptOpenAlgorithmProvider(&algorithm, BCRYPT_SHA256_ALGORITHM, nullptr,
                                        BCRYPT_ALG_HANDLE_HMAC_FLAG) < 0) return false;
        addrinfo hint{}, *addresses = nullptr;
        hint.ai_family = AF_INET;
        hint.ai_socktype = SOCK_DGRAM;
        if (getaddrinfo(get(L"host").c_str(), get(L"port").c_str(), &hint, &addresses)) return false;
        for (auto address = addresses; address; address = address->ai_next) {
            socket = ::socket(address->ai_family, address->ai_socktype, address->ai_protocol);
            if (socket == INVALID_SOCKET) continue;
            if (!connect(socket, address->ai_addr, static_cast<int>(address->ai_addrlen))) break;
            closesocket(socket);
            socket = INVALID_SOCKET;
        }
        freeaddrinfo(addresses);
        DWORD wait = 300;
        return socket != INVALID_SOCKET && !setsockopt(socket, SOL_SOCKET, SO_RCVTIMEO,
            reinterpret_cast<const char*>(&wait), sizeof(wait));
    }
    std::string tag(const std::string& body) {
        Bytes digest{};
        if (BCryptHash(algorithm, key.data(), static_cast<ULONG>(key.size()),
            reinterpret_cast<PUCHAR>(const_cast<char*>(body.data())), static_cast<ULONG>(body.size()),
            digest.data(), static_cast<ULONG>(digest.size())) < 0) return {};
        return hex(digest.data(), digest.size());
    }
    std::string request(const std::string& protocol, const std::string& level, const std::string& fields) {
        auto id = nonce();
        if (id.empty()) return {};
        auto stamp = utc_ms() + clock_offset_ms;
        if (protocol == "SRW2") stamp /= 1000;
        auto body = protocol + " " + player + " " + std::to_string(stamp) + " " + id + " " + level + " " + fields;
        auto signature = tag(body);
        if (signature.empty()) return {};
        auto packet = body + " " + signature;
        if (send(socket, packet.data(), static_cast<int>(packet.size()), 0) == SOCKET_ERROR) return {};
        char data[1024];
        for (unsigned i = 0; i < 4; ++i) {
            auto n = recv(socket, data, sizeof(data), 0);
            if (n <= 0) return {};
            std::string reply(data, n);
            auto sep = reply.rfind(' ');
            if (sep == std::string::npos || reply.size() - sep != 65) continue;
            auto signed_body = reply.substr(0, sep);
            auto expected = tag(signed_body);
            if (expected.size() != 64) return {};
            unsigned mismatch = 0;
            for (size_t j = 0; j < 64; ++j) mismatch |= expected[j] ^ reply[sep+1+j];
            auto prefix = protocol + " " + id + " ";
            if (!mismatch && signed_body.starts_with(prefix)) return signed_body.substr(prefix.size());
        }
        return {};
    }
};
DWORD WINAPI run(void*) {
    try {
        wchar_t path[32768]{};
        if (!GetEnvironmentVariableW(L"LOCALAPPDATA", path, 32768)) return 0;
        auto dir = fs::path(path) / "SnowRunnerDedicatedPOC";
        if (!fs::is_regular_file(dir / "connection.ini")) return 0;
        wchar_t game[32768]{};
        if (!GetModuleFileNameW(nullptr, game, 32768) || _wcsicmp(fs::path(game).filename().c_str(), L"SnowRunner.exe")) return 0;
        WSADATA winsock{};
        if (WSAStartup(MAKEWORD(2, 2), &winsock)) return 0;
        struct Cleanup { ~Cleanup() { WSACleanup(); } } cleanup;
        Sensor sensor;
        bool ready = false;
        for (unsigned attempt = 0; attempt < 6 && !ready; ++attempt) {
            Sleep(5000);
            ready = sensor.initialize();
        }
        if (!ready) { log_state(dir, "Game build or map reader unavailable."); return 0; }
        Link link;
        if (!link.open(dir)) {
            log_state(dir, "Cannot initialize configuration or resolve server. Reload the game after correcting configuration.");
            return 0;
        }
        std::string previous, accepted_level;
        ULONGLONG next_heartbeat = 0;
        bool accepted = false;
        for (;;) {
            auto level = sensor.level();
            std::string status = "Waiting for a loaded map";
            if (!level.empty()) {
                if (level != accepted_level || GetTickCount64() >= next_heartbeat) {
                    next_heartbeat = GetTickCount64() + 1500;
                    accepted_level = level;
                    auto start_wall = utc_ms();
                    auto start_tick = GetTickCount64();
                    auto ack = link.request("SRW2", level, "-1 0");
                    auto elapsed = GetTickCount64() - start_tick;
                    std::istringstream input(ack);
                    std::string world, target, extra;
                    long long revision, remote_ms;
                    int hour;
                    accepted = (input >> world >> target >> revision >> hour >> remote_ms) && !(input >> extra) &&
                               world == link.world && revision >= 0 && 0 <= hour && hour < 24 &&
                               elapsed <= 1500 && remote_ms >= start_wall - 30000 && remote_ms <= start_wall + 30000;
                    if (accepted) {
                        link.clock_offset_ms = remote_ms - start_wall - static_cast<long long>(elapsed / 2);
                        link.request("SRM1", level, "0.1.1 unknown 26218478");
                    }
                }
                status = accepted ? "Authenticated map " + level : "No authenticated reply for configured world";
                if (accepted && !level.starts_with("level_main_menu")) {
                    auto pose = sensor.pose();
                    if (pose && sensor.level() == level) {
                        std::string fields = "put";
                        for (auto v : *pose) fields += " " + std::to_string(v);
                        status += link.request("SRP1", level, fields) == "ok" ?
                            " | truck telemetry acknowledged" : " | truck telemetry unacknowledged";
                    }
                }
            } else { accepted = false; accepted_level.clear(); }
            if (previous != status) { log_state(dir, status); previous = status; }
            Sleep(250);
        }
    } catch (...) { return 0; }
}
}

BOOL WINAPI DllMain(HINSTANCE module, DWORD reason, LPVOID) {
    if (reason == DLL_PROCESS_ATTACH) {
        DisableThreadLibraryCalls(module);
        // ASI is loaded for the game's lifetime. Perform all work outside the loader lock.
        HANDLE worker = CreateThread(nullptr, 0, run, nullptr, 0, nullptr);
        if (worker) CloseHandle(worker);
    }
    return TRUE;
}
