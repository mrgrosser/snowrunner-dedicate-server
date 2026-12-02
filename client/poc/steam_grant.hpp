#pragma once
#include <filesystem>
#include <string>

struct SteamGrant {
    std::string session, udp_key, reason;
};
SteamGrant request_steam_grant(const std::filesystem::path& directory, const std::string& host,
    const std::string& port, const std::string& world, const std::string& player,
    const std::string& bearer, const std::string& public_player, const std::string& request_id);
