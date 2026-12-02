#pragma once
#include <filesystem>
#include <string>
#include <vector>
#include <map>

struct SteamGrant {
    std::string session, udp_key, reason, world;
};
class SteamJsonApartment {
    long state;
public:
    SteamJsonApartment();
    ~SteamJsonApartment();
    SteamJsonApartment(const SteamJsonApartment&) = delete;
    SteamJsonApartment& operator=(const SteamJsonApartment&) = delete;
};
SteamGrant request_steam_grant(const std::filesystem::path& directory, const std::string& host,
    const std::string& port, const std::string& world, const std::string& player,
    const std::string& bearer, const std::string& public_player, const std::string& request_id);

struct TitleSession {
    std::filesystem::path directory;
    std::string host, port, world, player, bearer, public_player, session;
    ~TitleSession();
    std::vector<std::string> worlds();
    std::map<std::string,std::string> levels;
    SteamGrant select(const std::string& target, const std::string& request_id, bool by_code) const;
    std::string register_pickup(const std::string& identity, const std::string& anchor) const;
};
