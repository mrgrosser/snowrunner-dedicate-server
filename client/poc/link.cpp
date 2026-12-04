#include <winsock2.h>
#include <ws2tcpip.h>
#include <windows.h>
#include <bcrypt.h>
#include <array>
#include <chrono>
#include <filesystem>
#include <fstream>
#include <iomanip>
#include <map>
#include <memory>
#include <regex>
#include <sstream>
#include <vector>
#include "sensor.hpp"
#include "steam_grant.hpp"
#include "peer_state.hpp"
#include "world_picker.hpp"
#include "pickup_launch.hpp"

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
    std::string player, world, vehicle, observation_id, assigned_level, entry_session;
    bool managed = false, full_pose = false, automatic = false;
    std::unique_ptr<TitleSession> title_session;
    std::string switch_id, switch_target;
    std::string verified_pid, verified_binding;
    ULONGLONG next_witness_check = 0;
    bool launch_pickup_witness = false;
    bool code_entry = false;
    std::wstring campaign_notice(const fs::path& dir) const {
        if (!code_entry || assigned_level!="level_us_01_01") return {};
        constexpr auto pending = L"Checking the shared campaign. Wait here before using Load Game.";
        auto path=dir/"campaign-title.txt";
        std::error_code error;
        if (fs::file_size(path,error)>192 || error) return pending;
        std::ifstream file(path);
        std::string entry, result, extra;
        DWORD pid=0;
        long long stamp=0;
        int slot=0;
        if (!(file>>entry>>pid>>stamp>>slot>>result) || file>>extra || entry!=entry_session ||
                pid!=GetCurrentProcessId() || stamp>utc_ms() || stamp<utc_ms()-15000 ||
                slot<2 || slot>4) return pending;
        const auto number=std::to_wstring(slot);
        if (result=="ready") return L"Shared campaign ready. Use Load Game to open slot "+number+L".";
        if (result=="deploy") return L"Load slot "+number+L", deploy your CK1500 and save. Relaunch through Steam to load parked trucks.";
        if (result=="restart") return L"Parked trucks changed. Exit SnowRunner and relaunch through Steam before loading slot "+number+L".";
        return L"Campaign check unavailable. Wait for a retry before loading your slot.";
    }
    void check_pickup(const fs::path& dir, const std::string& level, const ChassisPose& pose) {
        if (!automatic || !title_session || !full_pose || level!="level_us_01_01" || assigned_level!=level) return;
        auto binding=std::to_string(pose.binding);
        if (!vehicle.empty() && verified_binding==binding) return;
        vehicle.clear();
        if (GetTickCount64()<next_witness_check) return;
        next_witness_check=GetTickCount64()+1000;
        // Only the read-only save/live witness writes this bounded, session-specific receipt.
        std::error_code error;
        auto path=dir/"pickup-witness.txt";
        if (fs::file_size(path,error)>256 || error) return;
        std::ifstream file(path);
        std::string entry,pid,generation,identity,anchor,extra;
        long long stamp=0;
        if (!(file>>entry>>pid>>generation>>stamp>>identity>>anchor) || file>>extra ||
            entry!=entry_session || pid!=std::to_string(GetCurrentProcessId()) || generation!=binding ||
            stamp<utc_ms()-10000 || stamp>utc_ms()) return;
        auto id=title_session->register_pickup(identity,anchor);
        if (id.empty()) return;
        vehicle=std::move(id); verified_binding=binding; verified_pid=pid;
    }
    long long clock_offset_ms = 0;
    long long world_revision = -1;

    ~Link() {
        if (socket != INVALID_SOCKET) closesocket(socket);
        if (algorithm) BCryptCloseAlgorithmProvider(algorithm, 0);
        SecureZeroMemory(key.data(), key.size());
    }
    bool open(const fs::path& dir, std::string& launch_id, const std::string& chosen_world = {}) {
        const auto ini = dir / "connection.ini";
        auto get = [&](const wchar_t* name) {
            wchar_t buffer[512]{};
            auto size = GetPrivateProfileStringW(L"world", name, L"", buffer, 512, ini.c_str());
            std::string result;
            if (size < 511) {
                for (DWORD i = 0; i < size; ++i) {
                    if (buffer[i] > 127) { result.clear(); break; }
                    result.push_back(static_cast<char>(buffer[i]));
                }
            }
            SecureZeroMemory(buffer, sizeof(buffer));
            return result;
        };
        player = get(L"player");
        world = get(L"world");
        auto session = get(L"session");
        auto scoped_key = get(L"udp_key");
        vehicle = get(L"vehicle");
        verified_pid = get(L"verified_pid");
        verified_binding = get(L"verified_binding");
        observation_id = get(L"observation_id");
        if (!observation_id.empty() && !std::regex_match(observation_id, std::regex("[0-9a-f]{32}")))
            return false;
        managed = get(L"require_session") == "1" || !session.empty() || !scoped_key.empty();
        auto marker = dir / "steam-start.ini";
        automatic = session.empty() && scoped_key.empty() && fs::is_regular_file(marker);
        if (!vehicle.empty() && !std::regex_match(vehicle, std::regex("[0-9a-f]{32}"))) return false;
        if (!std::regex_match(player, std::regex("[a-z0-9_-]{1,32}")) ||
            !std::regex_match(world, std::regex("[A-Za-z0-9_-]{1,64}"))) return false;
        if (BCryptOpenAlgorithmProvider(&algorithm, BCRYPT_SHA256_ALGORITHM, nullptr,
                                        BCRYPT_ALG_HANDLE_HMAC_FLAG) < 0) return false;
        auto secret = (automatic || !managed) ? get(L"key") : scoped_key;
        SecureZeroMemory(scoped_key.data(), scoped_key.size());
        if (!use_key(secret)) return false;
        if (automatic) {
            const auto host=get(L"host"), port=get(L"https_port");
            wchar_t consent[66]{};
            GetPrivateProfileStringW(L"steam",L"scope",L"",consent,66,marker.c_str());
            auto scope = tag("steam-start-opt-in-v1 " + host + " " + port + " " + get(L"port") + " " + world + " " + player);
            if (scope.empty() || std::wstring(scope.begin(),scope.end()) != consent) return false;
            if (!chosen_world.empty()) world = chosen_world;
            if (launch_id.empty()) launch_id = nonce();
            auto bearer = tag("checkpoint-v1");
            std::string subject="snowrunner-public-player-id-v1";
            subject.push_back('\0');
            auto public_player=tag(subject+player).substr(0,32);
            auto grant = request_steam_grant(dir,host,port,world,player,bearer,public_player,launch_id);
            if (grant.session.empty()) {
                SecureZeroMemory(bearer.data(),bearer.size());
                if (grant.reason == "request_retired") launch_id.clear();
                return false;
            }
            managed=true;
            session=std::move(grant.session);
            title_session = std::make_unique<TitleSession>();
            title_session->directory=dir; title_session->host=host; title_session->port=port;
            title_session->world=world; title_session->player=player; title_session->bearer=std::move(bearer);
            title_session->public_player=public_player; title_session->session=session;
            entry_session = nonce(); // Public correlation value, independent of session credentials.
            if (!use_key(grant.udp_key)) return false;
            vehicle.clear(); verified_binding.clear(); verified_pid.clear(); observation_id.clear();
        }
        if (managed && !std::regex_match(session,std::regex("[0-9a-f]{32}"))) return false;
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
    bool select_world(const std::string& target, bool by_code) {
        if (!automatic || !title_session || target==world) return false;
        if (!switch_target.empty() && switch_target!=target) return false;
        switch_target=target;
        if (switch_id.empty()) switch_id=nonce();
        auto grant=title_session->select(target,switch_id,by_code);
        if (grant.session.empty() && grant.reason.empty())
            grant=title_session->select(target,switch_id,by_code); // Retry the same atomic transition after a lost response.
        if (grant.session.empty()) {
            if (!grant.reason.empty()) { switch_id.clear(); switch_target.clear(); }
            return false;
        }
        if (!use_key(grant.udp_key)) return false;
        world=grant.world;
        launch_pickup_witness=by_code;
        code_entry=by_code;
        title_session->world=world;
        SecureZeroMemory(title_session->session.data(),title_session->session.size());
        title_session->session=std::move(grant.session);
        assigned_level.clear(); full_pose=false; vehicle.clear(); entry_session=nonce();
        switch_target.clear(); switch_id.clear();
        return true;
    }
    bool use_key(std::string& secret) {
        if (!std::regex_match(secret, std::regex("[0-9a-f]{64}"))) return false;
        for (size_t i=0; i<key.size(); ++i)
            key[i] = static_cast<unsigned char>(std::stoul(secret.substr(i*2,2),nullptr,16));
        SecureZeroMemory(secret.data(),secret.size());
        return true;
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
        char data[2048]; // Up to 32 peer identifiers plus nonce and HMAC.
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
struct Receipt {
    peer_state::Sample sample;
    long long received_ms = 0;
    unsigned updates = 0, changes = 0;
    unsigned logged_changes = 0;
    ULONGLONG next_log = 0;
};
struct Peers {
    std::vector<std::string> names;
    std::map<std::string, Receipt> receipts;
    size_t next = 0;
    ULONGLONG list_at = 0;

    void update(Link& link, const std::string& level, const fs::path& dir) {
        if (GetTickCount64() >= list_at) {
            list_at = GetTickCount64() + 1000;
            auto list = peer_state::roster(link.request("SRP1", level, "peers"), link.player);
            names = list.value_or(std::vector<std::string>{});
            std::erase_if(receipts, [&](const auto& entry) {
                return std::find(names.begin(), names.end(), entry.first) == names.end();
            });
        }
        if (names.empty()) return;
        auto source = names[next++ % names.size()];
        auto reply = link.request(link.full_pose ? "SRP2" : "SRP1", level, "get " + source);
        auto wall = utc_ms();
        auto sample = peer_state::parse(reply, wall + link.clock_offset_ms, link.full_pose);
        if (!sample) { receipts.erase(source); return; }
        auto& receipt = receipts[source];
        if (sample->timestamp_ms > receipt.sample.timestamp_ms) {
            if (receipt.updates && (sample->pose != receipt.sample.pose ||
                    sample->orientation != receipt.sample.orientation || sample->vehicle != receipt.sample.vehicle)) ++receipt.changes;
            receipt.sample = *sample;
            receipt.received_ms = wall;
            ++receipt.updates;
            if (!receipt.next_log || (receipt.changes != receipt.logged_changes && GetTickCount64() >= receipt.next_log)) {
                log_state(dir, "Verified peer pose receiver=" + link.player + " source=" + source +
                    " world=" + link.world + " map=" + level + " sample_ms=" + std::to_string(sample->timestamp_ms) +
                    " changes=" + std::to_string(receipt.changes));
                receipt.next_log = GetTickCount64() + 2000;
                receipt.logged_changes = receipt.changes;
            }
        }
    }
};

#ifdef TEST_PREPLACED_REPLICA
// This lab-only association borrows an existing vehicle. Releasing it leaves its normal game ownership intact.
struct PreplacedBinding {
    std::optional<Sensor::Actor> actor;
    std::string entry, player, vehicle;
    std::string retired_entry, retired_vehicle;
    void update(Sensor& sensor, const Link* link, const Peers& peers, bool playable, const fs::path& dir) {
        std::optional<Sensor::Actor> found;
        std::string scope,owner,id;
        // Operator supplies this permit only after a saved CK1500 and a distinct live chassis match.
        std::error_code ec;
        auto permit=dir/"preplaced-pickup.txt";
        if (playable && link && link->world=="code_yard" && link->full_pose &&
                fs::file_size(permit,ec)<=256 && !ec) {
            std::ifstream file(permit);
            std::string extra;
            std::array<int,4> parked{};
            if (file>>scope>>owner>>id>>parked[0]>>parked[1]>>parked[2] && !(file>>extra)
                    && scope==link->entry_session && !scope.empty() && owner!=link->player) {
                auto i=peers.receipts.find(owner);
                if (i!=peers.receipts.end() && !id.empty() && id==i->second.sample.vehicle &&
                    std::abs(utc_ms()+link->clock_offset_ms-i->second.sample.timestamp_ms)<=2000) {
                    const auto& pose=i->second.sample.pose;
                    bool same=actor && entry==scope && player==owner && vehicle==id;
                    bool retired=retired_entry==scope && retired_vehicle==id;
                    if (!retired && (same || (pose[0]==parked[0] && pose[1]==parked[1] && pose[2]==parked[2])))
                        found=sensor.parked_actor(parked,i->second.sample.orientation,same ? actor : std::nullopt);
                }
            }
        }
        if (found!=actor || (found && (scope!=entry || owner!=player || id!=vehicle))) {
            if (actor) {
                // A replacement at exactly the same place still needs an independent witness.
                retired_entry=entry; retired_vehicle=vehicle;
                log_state(dir,"Released preplaced actor association, entity="+vehicle);
            }
            if (found) log_state(dir,"Bound distinct preplaced physics actor, owner="+owner+" entity="+id);
        }
        actor=found; entry=scope; player=owner; vehicle=id;
    }
};
#endif

template<typename T> void json_array(std::ostream& out, const T& data) {
    out << '[';
    for (size_t i = 0; i < data.size(); ++i) { if (i) out << ','; out << data[i]; }
    out << ']';
}
void publish_status(const fs::path& dir, const Link* link, const std::string& level,
                    bool accepted, const std::optional<ChassisPose>& pose, const Peers& peers) {
    // Identifiers below were restricted to plain identifier characters by the parser, sensor, or configuration.
    const long long now = utc_ms();
    auto path = dir / "native-state.json";
    auto temp = dir / ("native-state-" + std::to_string(GetCurrentProcessId()) + ".tmp");
    std::ofstream out(temp, std::ios::binary | std::ios::trunc);
    if (!out) return;
    out << std::setprecision(10) << "{\"captured_at_ms\":" << now
        << ",\"game_pid\":" << GetCurrentProcessId()
        << ",\"observation_id\":\"" << (link && link->managed && accepted ? link->observation_id : "") << "\""
        << ",\"authenticated\":" << (accepted ? "true" : "false")
        << ",\"assigned_level\":\"" << (link && link->automatic && accepted ? link->assigned_level : "")
          << "\",\"world_revision\":" << (link && accepted ? link->world_revision : -1)
          << ",\"entry_session\":\"" << (link && link->automatic && accepted ? link->entry_session : "")
        << "\",\"level\":\"" << level << "\",\"world\":\"" << (link ? link->world : "")
        << "\",\"player\":\"" << (link ? link->player : "") << "\",\"vehicle\":\""
          << (link ? link->vehicle : "") << "\",\"live_vehicle_identity_verified\":"
          << (pose && accepted && link && link->automatic && link->full_pose && !link->vehicle.empty() &&
              link->verified_binding==std::to_string(pose->binding) ? "true" : "false");
    if (pose && accepted) {
        out << ",\"binding\":" << pose->binding << ",\"position_m\":";
        json_array(out, pose->position);
        out << ",\"orientation\":";
        json_array(out, pose->orientation);
    }
    out << ",\"peers\":[";
    bool first = true;
    for (const auto& [source, receipt] : peers.receipts) {
        if (!accepted || !link || now + link->clock_offset_ms - receipt.sample.timestamp_ms > 2000) continue;
        if (!first) out << ',';
        first = false;
        out << "{\"player\":\"" << source << "\",\"timestamp_ms\":" << receipt.sample.timestamp_ms
            << ",\"received_at_ms\":" << receipt.received_ms << ",\"updates\":" << receipt.updates
            << ",\"changes\":" << receipt.changes << ",\"position_mm\":["
            << receipt.sample.pose[0] << ',' << receipt.sample.pose[1] << ',' << receipt.sample.pose[2]
            << "],\"heading_centideg\":" << receipt.sample.pose[3];
        if (!receipt.sample.vehicle.empty()) {
            out << ",\"vehicle\":\"" << receipt.sample.vehicle << "\",\"orientation\":";
            json_array(out, receipt.sample.orientation);
        }
        out << '}';
    }
    out << "]}";
    out.close();
    if (out) MoveFileExW(temp.c_str(), path.c_str(), MOVEFILE_REPLACE_EXISTING);
}
bool heartbeat(Link& link, const std::string& level) {
    auto start_wall = utc_ms();
    auto start_tick = GetTickCount64();
    auto ack = link.request("SRW2", level, "-1 0");
    auto elapsed = GetTickCount64() - start_tick;
    std::istringstream input(ack);
    std::string world, target, extra;
    long long revision, remote_ms;
    int hour;
    const bool accepted = (input >> world >> target >> revision >> hour >> remote_ms) && !(input >> extra) &&
               world == link.world && std::regex_match(target,std::regex("(mod_)?level_[a-z0-9_]{1,64}")) && revision >= 0 && 0 <= hour && hour < 24 &&
               elapsed <= 1500 && remote_ms >= start_wall - 30000 && remote_ms <= start_wall + 30000;
    if (accepted) {
        link.assigned_level = target;
        link.world_revision = revision;
        link.clock_offset_ms = remote_ms - start_wall - static_cast<long long>(elapsed / 2);
        auto capabilities = link.request("SRM1", level, "0.3.2 unknown 26218478");
        link.full_pose = link.managed && target == level && capabilities == "ok full_pose";
    }
    return accepted;
}

bool send_pose(Link& link, const std::string& level, const ChassisPose& pose) {
    std::string fields = "put";
    for (auto v : pose.wire) fields += " " + std::to_string(v);
    const bool identified = link.full_pose && !link.vehicle.empty() &&
        link.verified_pid == std::to_string(GetCurrentProcessId()) &&
        link.verified_binding == std::to_string(pose.binding);
    if (identified) {
        fields += " " + link.vehicle;
        for (double axis : pose.orientation)
            fields += " " + std::to_string(std::llround(axis * 1000000));
    }
    return link.request(identified ? "SRP2" : "SRP1", level, fields) == "ok";
}

#ifndef SNOWRUNNER_TRANSPORT_FIXTURE
DWORD WINAPI run(void*) {
    try {
        wchar_t ordinary[2]{};
        if (GetEnvironmentVariableW(L"SNOWRUNNER_ORDINARY_PLAY", ordinary, 2) == 1 && ordinary[0] == L'1') return 0;
        wchar_t path[32768]{};
        if (!GetEnvironmentVariableW(L"LOCALAPPDATA", path, 32768)) return 0;
        auto dir = fs::path(path) / "SnowRunnerDedicatedPOC";
        if (fs::exists(dir / "ordinary-play")) return 0;
        SteamJsonApartment json;
        wchar_t scope[65]{};
        auto size = GetEnvironmentVariableW(L"SNOWRUNNER_CANONICAL_SCOPE", scope, 65);
        if (size) {
            if (size != 64 || !std::regex_match(scope, std::wregex(L"[0-9a-f]{64}"))) return 0;
            dir = dir / "canonical" / scope / "runtime";
        }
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
        std::unique_ptr<Link> connection;
        fs::file_time_type loaded_config{};
        Peers peers;
        WorldPicker picker;
#ifdef TEST_PREPLACED_REPLICA
        PreplacedBinding replica;
#endif
        std::string chosen_world;
        std::string previous, accepted_level, observed_level, launch_id;
        unsigned missed_heartbeats=0;
        ULONGLONG next_heartbeat = 0, next_config = 0, next_status = 0;
        bool accepted = false;
        for (;;) {
            auto level = sensor.level();
            if (level != observed_level) {
                sensor.end_binding();
                observed_level = level;
            }
            std::optional<ChassisPose> pose;
            std::string status = "Waiting for a loaded map";
            if (GetTickCount64() >= next_config) {
                next_config = GetTickCount64() + 1000;
                std::error_code error;
                auto modified = fs::last_write_time(dir / "connection.ini", error);
                if (!connection || error || modified != loaded_config) {
                    connection.reset();
                    peers = {}; accepted = false; accepted_level.clear();
                    auto fresh = std::make_unique<Link>();
                    if (modified != loaded_config && loaded_config != fs::file_time_type{}) {
                        chosen_world.clear(); launch_id.clear();
                    }
                    if (!error && fresh->open(dir,launch_id,chosen_world)) {
                        connection = std::move(fresh);
                        loaded_config = modified;
                        missed_heartbeats=0;
                    } else if (fresh->automatic) {
                        next_config = GetTickCount64()+10000;
                    }
                }
            }
            if (!connection) status = "Waiting for a valid server connection configuration";
            else if (!level.empty()) {
                auto& link = *connection;
                if (level != accepted_level || GetTickCount64() >= next_heartbeat) {
                    if (level != accepted_level) peers = {};
                    next_heartbeat = GetTickCount64() + 1500;
                    accepted_level = level;
                    accepted = heartbeat(link, level);
                    if (link.automatic && !accepted && ++missed_heartbeats >= 3) {
                        connection.reset();
                        next_config = GetTickCount64()+10000;
                        peers={}; accepted_level.clear(); sensor.end_binding();
                        continue;
                    }
                    if (accepted) missed_heartbeats=0;
                }
                status = accepted ? "Authenticated map " + level : "No authenticated reply for configured world";
                if (accepted && !level.starts_with("level_main_menu")) {
                    pose = sensor.pose();
                    if (pose && sensor.level() == level) {
                        link.check_pickup(dir,level,*pose);
                        status += send_pose(link, level, *pose) ?
                            " | truck telemetry acknowledged" : " | truck telemetry unacknowledged";
                    } else pose.reset();
                    if (link.managed && sensor.level() == level) peers.update(link, level, dir);
                    if (sensor.level() != level) { pose.reset(); peers = {}; }
                } else peers = {};
            } else { accepted = false; accepted_level.clear(); peers = {}; }
            if (!pose) sensor.end_binding();
#ifdef TEST_PREPLACED_REPLICA
            replica.update(sensor,connection.get(),peers,pose && accepted && level=="level_us_01_01",dir);
#endif
            auto title = [&] {
                return connection && connection->automatic && connection->title_session && accepted &&
                       sensor.level().starts_with("level_main_menu");
            };
            const bool at_title=title();
            const bool automatic_campaign=at_title && fs::is_regular_file(dir/"automatic-world.json");
            const auto notice=automatic_campaign ? connection->campaign_notice(dir) : std::wstring{};
            picker.tick(at_title,connection ? connection->world : "",automatic_campaign,notice,[&] {
                return title() ? connection->title_session->worlds() : std::vector<std::string>{};
            },[&](const std::string& name) {
                return connection->title_session->levels.at(name);
            },[&](const std::string& target, bool by_code) {
                if (!title() || !connection->select_world(target,by_code)) return false;
                chosen_world=connection->world; launch_id.clear(); peers={}; accepted=false;
                accepted_level.clear(); next_heartbeat=0; missed_heartbeats=0;
                return true;
            });
            if (GetTickCount64() >= next_status) {
                publish_status(dir, connection.get(), level, accepted, pose, peers);
                if (connection && connection->launch_pickup_witness && accepted) {
                    connection->launch_pickup_witness = false;
                    if (title() && connection->assigned_level == "level_us_01_01")
                        start_pickup_witness(dir, connection->entry_session, connection->title_session->session);
                }
                next_status = GetTickCount64() + 500;
            }
            if (previous != status) { log_state(dir, status); previous = status; }
            Sleep(250);
        }
    } catch (...) { return 0; }
}
#endif
}

#ifndef SNOWRUNNER_TRANSPORT_FIXTURE
BOOL WINAPI DllMain(HINSTANCE module, DWORD reason, LPVOID) {
    if (reason == DLL_PROCESS_ATTACH) {
        DisableThreadLibraryCalls(module);
        // ASI is loaded for the game's lifetime. Perform all work outside the loader lock.
        HANDLE worker = CreateThread(nullptr, 0, run, nullptr, 0, nullptr);
        if (worker) CloseHandle(worker);
    }
    return TRUE;
}

#else
#include "transport_fixture.inc"
#endif
