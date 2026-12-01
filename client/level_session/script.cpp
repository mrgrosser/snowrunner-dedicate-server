#include <winsock2.h>
#include "sdk/script_api.h"
#include <string>

class LevelSession final : public IScript {
    SOCKET socket_ = INVALID_SOCKET;
    IGameStateService* game_ = nullptr;
    IOverlayService* overlay_ = nullptr;
    std::string nonce_, lastLevel_, displayed_;
    ULONGLONG nextSend_ = 0, lastReply_ = 0;
    bool winsock_ = false;

public:
    const char* GetName() const override { return "level_session"; }
    bool Initialize(const ScriptContext& context) override {
        game_ = context.gameState;
        overlay_ = context.overlays;
        WSADATA data{};
        if (!game_ || !overlay_ || WSAStartup(MAKEWORD(2, 2), &data) != 0) return false;
        winsock_ = true;
        socket_ = socket(AF_INET, SOCK_DGRAM, IPPROTO_UDP);
        sockaddr_in peer{};
        peer.sin_family = AF_INET;
        peer.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
        peer.sin_port = htons(37621);
        u_long nonblocking = 1;
        if (socket_ == INVALID_SOCKET ||
            ioctlsocket(socket_, FIONBIO, &nonblocking) != 0 ||
            connect(socket_, reinterpret_cast<sockaddr*>(&peer), sizeof(peer)) != 0) {
            Shutdown();
            return false;
        }
        return true;
    }
    void OnTick(float) override {
        auto now = GetTickCount64();
        char buffer[256];
        int bytes = recv(socket_, buffer, sizeof(buffer), 0);
        if (bytes > 0) {
            std::string response(buffer, bytes);
            const std::string prefix = "SR1 LEVEL? ";
            const std::string statePrefix = "SR1 STATE? ";
            if (response.starts_with(statePrefix) && response.size() == statePrefix.size() + 32 &&
                response.find_first_not_of("0123456789abcdef", statePrefix.size()) == std::string::npos) {
                const char* name = game_->GetLevelName();
                std::string level = name ? name : "";
                if (!level.empty() && level.size() <= 128 &&
                    level.find_first_not_of("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-") == std::string::npos) {
                    auto reply = "SR1 STATE " + response.substr(statePrefix.size()) + " " + level +
                        (game_->IsInGame() ? " 1" : " 0") + (game_->IsPaused() ? " 1" : " 0");
                    send(socket_, reply.data(), static_cast<int>(reply.size()), 0);
                }
            } else if (response.starts_with(prefix) && response.size() == prefix.size() + 32 &&
                response.find_first_not_of("0123456789abcdef", prefix.size()) == std::string::npos) {
                nonce_ = response.substr(prefix.size());
                lastReply_ = now;
                nextSend_ = 0;
            } else if (!nonce_.empty() && !lastLevel_.empty() &&
                       response == "SR1 ACK " + nonce_ + " " + lastLevel_) {
                lastReply_ = now;
                if (displayed_ != lastLevel_) {
                    displayed_ = lastLevel_;
                    overlay_->ShowTransientMessage(("Server acknowledged " + displayed_).c_str(), 5000);
                }
            }
        }
        if (now < nextSend_) return;
        nextSend_ = now + 1000;
        if (now - lastReply_ > 5000) {
            nonce_.clear();
            displayed_.clear();
        }
        std::string request = "SR1 HELLO";
        if (!nonce_.empty()) {
            const char* value = game_->GetLevelName();
            if (!value || !*value) return;
            lastLevel_ = value;
            if (lastLevel_.size() > 128 ||
                lastLevel_.find_first_not_of("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-") != std::string::npos) return;
            request = "SR1 LEVEL " + nonce_ + " " + lastLevel_;
        }
        send(socket_, request.data(), static_cast<int>(request.size()), 0);
    }
    void Shutdown() override {
        if (socket_ != INVALID_SOCKET) closesocket(socket_);
        socket_ = INVALID_SOCKET;
        if (winsock_) WSACleanup();
        winsock_ = false;
    }
};

SNOWLOADER_DEFINE_SCRIPT(LevelSession)
