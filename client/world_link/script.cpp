#include <winsock2.h>
#include <ws2tcpip.h>
#include <bcrypt.h>
#include "sdk/script_api.h"
#include <array>
#include <cmath>
#include <ctime>
#include <filesystem>
#include <sstream>
#include <string>

namespace {
using Bytes = unsigned char;
std::string hex(const Bytes* bytes, size_t size) {
    constexpr char digits[] = "0123456789abcdef";
    std::string out;
    for (size_t i = 0; i < size; ++i) {
        out += digits[bytes[i] >> 4];
        out += digits[bytes[i] & 15];
    }
    return out;
}

class WorldLink final : public IScript {
    ScriptContext ctx_{};
    SOCKET sock_ = INVALID_SOCKET;
    bool winsock_ = false;
    BCRYPT_ALG_HANDLE alg_ = nullptr;
    std::array<Bytes, 32> secret_{};
    std::string player_, nonce_, map_, previousNotice_;
    ULONGLONG next_ = 0;
    std::string mac(const std::string& body) {
        std::array<Bytes, 32> digest{};
        if (BCryptHash(alg_, secret_.data(), static_cast<ULONG>(secret_.size()),
                       reinterpret_cast<PUCHAR>(const_cast<char*>(body.data())),
                       static_cast<ULONG>(body.size()), digest.data(), 32) < 0) return {};
        return hex(digest.data(), digest.size());
    }
    void receive(const std::string& packet) {
        auto sep = packet.rfind(' ');
        if (sep == std::string::npos || packet.size()-sep-1 != 64) return;
        auto body = packet.substr(0, sep);
        auto tag = mac(body);
        if (tag.size() != 64) return;
        unsigned difference = 0;
        for (size_t i=0; i<64; ++i) difference |= tag[i] ^ packet[sep+1+i];
        if (difference) return;
        std::istringstream input(body);
        std::string version, nonce, world, target, extra;
        unsigned long long revision;
        int hour;
        if (!(input >> version >> nonce >> world >> target >> revision >> hour) || input >> extra ||
            version != "SRW1" || nonce_.empty() || nonce != nonce_ || hour < 0 || hour > 23) return;
        nonce_.clear();
        const char* live = ctx_.gameState->GetLevelName();
        if (!live || map_ != live) return;
        auto notice = "Server " + world + " | " + target + " | target hour " +
                      std::to_string(hour) + " | revision " + std::to_string(revision);
        if (previousNotice_ != notice) {
            ctx_.overlays->ShowTransientMessage(notice.c_str(), 6000);
            previousNotice_ = notice;
        }
    }
public:
    const char* GetName() const override { return "world_link"; }
    bool Initialize(const ScriptContext& context) override {
        ctx_ = context;
        if (!ctx_.gameState || !ctx_.overlays) return false;
        wchar_t exe[32768];
        if (!GetModuleFileNameW(nullptr, exe, 32768)) return false;
        auto config = std::filesystem::path(exe).parent_path() / "SnowLoader" / "world.ini";
        auto setting = [&](const char* key) {
            char value[128]{};
            GetPrivateProfileStringA("world", key, "", value, sizeof(value), config.string().c_str());
            return std::string(value);
        };
        auto key = setting("key");
        if (key.size() != 64 || key.find_first_not_of("0123456789abcdef") != std::string::npos) return false;
        for (size_t i=0; i<32; ++i) secret_[i] = static_cast<Bytes>(std::stoul(key.substr(i*2,2), nullptr,16));
        player_ = setting("player");
        sockaddr_in peer{};
        peer.sin_family = AF_INET;
        int port = GetPrivateProfileIntA("world", "port", 37622, config.string().c_str());
        if (port < 1 || port > 65535 || player_.empty()) return false;
        peer.sin_port = htons(static_cast<u_short>(port));
        WSADATA data{};
        if (WSAStartup(MAKEWORD(2,2), &data)) return false;
        winsock_ = true;
        sock_ = socket(AF_INET, SOCK_DGRAM, IPPROTO_UDP);
        u_long nonblocking = 1;
        if (inet_pton(AF_INET, setting("host").c_str(), &peer.sin_addr) != 1 ||
            sock_ == INVALID_SOCKET || ioctlsocket(sock_, FIONBIO, &nonblocking) ||
            connect(sock_, reinterpret_cast<sockaddr*>(&peer), sizeof(peer)) ||
            BCryptOpenAlgorithmProvider(&alg_, BCRYPT_SHA256_ALGORITHM, nullptr, BCRYPT_ALG_HANDLE_HMAC_FLAG) < 0) {
            Shutdown();
            return false;
        }
        return true;
    }
    void OnTick(float) override {
        char buffer[512];
        int n = recv(sock_, buffer, sizeof(buffer), 0);
        if (n > 0) receive(std::string(buffer, n));
        auto now = GetTickCount64();
        if (now < next_) return;
        next_ = now + 1000;
        const char* live = ctx_.gameState->GetLevelName();
        if (!live || !*live) return;
        if (map_ != live) { map_ = live; previousNotice_.clear(); }
        std::array<Bytes,16> random{};
        if (BCryptGenRandom(nullptr,random.data(),16,BCRYPT_USE_SYSTEM_PREFERRED_RNG)<0) return;
        nonce_ = hex(random.data(), random.size());
        // A native clock readback and applied revision are unavailable.
        auto body = "SRW1 " + player_ + " " + std::to_string(std::time(nullptr)) + " " + nonce_ +
                    " " + map_ + " -1 0";
        auto tag = mac(body);
        if (tag.empty()) return;
        auto packet = body + " " + tag;
        send(sock_, packet.data(), static_cast<int>(packet.size()), 0);
    }
    void Shutdown() override {
        if (sock_ != INVALID_SOCKET) closesocket(sock_);
        sock_ = INVALID_SOCKET;
        if (alg_) BCryptCloseAlgorithmProvider(alg_,0);
        alg_ = nullptr;
        if (winsock_) WSACleanup();
        winsock_ = false;
        SecureZeroMemory(secret_.data(), secret_.size());
    }
};
}
SNOWLOADER_DEFINE_SCRIPT(WorldLink)
