#include "steam_grant.hpp"
#include <windows.h>
#include <roapi.h>
#include <winrt/Windows.Data.Json.h>
#include <winrt/Windows.Foundation.Collections.h>
#include <array>
#include <algorithm>
#include <fstream>
#include <regex>
#include <vector>

namespace {
struct Handle {
    HANDLE value = nullptr;
    ~Handle() { close(); }
    void close() {
        if (value && value != INVALID_HANDLE_VALUE) CloseHandle(value);
        value = nullptr;
    }
};

struct Attributes {
    std::vector<BYTE> storage;
    LPPROC_THREAD_ATTRIBUTE_LIST list = nullptr;
    ~Attributes() { if (list) DeleteProcThreadAttributeList(list); }
    bool init(HANDLE* handles, size_t bytes) {
        SIZE_T size = 0;
        InitializeProcThreadAttributeList(nullptr, 1, 0, &size);
        storage.resize(size);
        auto p = reinterpret_cast<LPPROC_THREAD_ATTRIBUTE_LIST>(storage.data());
        if (!InitializeProcThreadAttributeList(p, 1, 0, &size)) return false;
        list = p;
        return UpdateProcThreadAttribute(list, 0, PROC_THREAD_ATTRIBUTE_HANDLE_LIST, handles, bytes, nullptr, nullptr);
    }
};

// Use the same system TLS client and private CA as the enrollment manager. The bearer
// travels through an anonymous pipe. Only the three standard I/O handles are inherited.
std::string https(const std::filesystem::path& dir, const std::string& url, std::string& input,
                  size_t limit=4096) {
    wchar_t system[MAX_PATH];
    auto len = GetSystemDirectoryW(system, MAX_PATH);
    if (!len || len >= MAX_PATH) return {};
    auto curl = (std::filesystem::path(system) / L"curl.exe").wstring();
    auto cert = (dir / L"host.pem").wstring();
    if (cert.find_first_of(L"\"\r\n") != std::wstring::npos) return {};
    auto command = L"\"" + curl + L"\" --disable --silent --noproxy * --max-time 6 --max-filesize " +
        std::to_wstring(limit) + L" --proto =https "
        L"--write-out \"\\n%{http_code}\" --cacert \"" + cert + L"\" --config - \"" +
        std::wstring(url.begin(),url.end()) + L"\"";
    SECURITY_ATTRIBUTES sa{sizeof(sa), nullptr, TRUE};
    Handle in, writer, out, reader, errors, process, thread;
    if (!CreatePipe(&in.value,&writer.value,&sa,0) || !CreatePipe(&reader.value,&out.value,&sa,8192) ||
        !SetHandleInformation(writer.value,HANDLE_FLAG_INHERIT,0) ||
        !SetHandleInformation(reader.value,HANDLE_FLAG_INHERIT,0)) return {};
    errors.value = CreateFileW(L"NUL", GENERIC_WRITE, FILE_SHARE_READ | FILE_SHARE_WRITE,
                               &sa, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (errors.value == INVALID_HANDLE_VALUE) return {};
    HANDLE inherited[]{in.value,out.value,errors.value};
    Attributes attributes;
    if (!attributes.init(inherited,sizeof(inherited))) return {};
    STARTUPINFOEXW si{};
    si.StartupInfo.cb = sizeof(si);
    si.StartupInfo.dwFlags = STARTF_USESTDHANDLES;
    si.StartupInfo.hStdInput=in.value; si.StartupInfo.hStdOutput=out.value; si.StartupInfo.hStdError=errors.value;
    si.lpAttributeList = attributes.list;
    PROCESS_INFORMATION pi{};
    if (!CreateProcessW(curl.c_str(),command.data(),nullptr,nullptr,TRUE,
            CREATE_NO_WINDOW | EXTENDED_STARTUPINFO_PRESENT,nullptr,nullptr,&si.StartupInfo,&pi)) return {};
    process.value=pi.hProcess; thread.value=pi.hThread;
    in.close(); out.close();
    DWORD written=0;
    const bool sent = WriteFile(writer.value,input.data(),static_cast<DWORD>(input.size()),&written,nullptr)
                      && written == input.size();
    writer.close();
    std::string result;
    std::array<char,4096> data{};
    const auto deadline=GetTickCount64()+8000;
    bool done=false;
    while (sent && GetTickCount64()<deadline && result.size()<=limit+4) {
        const bool exited=WaitForSingleObject(process.value,10)==WAIT_OBJECT_0;
        DWORD available=0;
        if (!PeekNamedPipe(reader.value,nullptr,0,nullptr,&available,nullptr) || available==0) {
            if (exited) { done=true; break; }
            continue;
        }
        DWORD count=0;
        if (!ReadFile(reader.value,data.data(),static_cast<DWORD>((std::min)(data.size(),size_t(available))),
                      &count,nullptr) || !count) break;
        result.append(data.data(),count);
    }
    SecureZeroMemory(data.data(),data.size());
    DWORD code=1;
    if (!done || !GetExitCodeProcess(process.value,&code) || code) {
        if (!done) { TerminateProcess(process.value,1); WaitForSingleObject(process.value,1000); }
        SecureZeroMemory(result.data(),result.size());
        return {};
    }
    return result;
}
bool identifier(const std::string& value) {
    return std::regex_match(value,std::regex("[a-z0-9_-]{1,32}"));
}
bool token(const std::string& value) { return std::regex_match(value,std::regex("[a-f0-9]{32}")); }
bool endpoint(const std::string& host, const std::string& port, const std::string& player, const std::string& bearer) {
    return std::regex_match(host,std::regex("[A-Za-z0-9][A-Za-z0-9.-]{0,252}")) &&
        std::regex_match(port,std::regex("[0-9]{1,5}")) && std::stoi(port)>0 && std::stoi(port)<=65535 &&
        identifier(player) && std::regex_match(bearer,std::regex("[a-f0-9]{64}"));
}
std::string headers(const std::string& bearer,const std::string& player) {
    return "header = \"Authorization: Bearer "+bearer+"\"\nheader = \"X-Player: "+player+"\"\n";
}
SteamGrant parse_grant(std::string response, const std::string& world, const std::string& public_player, bool v2) {
    SteamGrant result;
    try {
        const auto sep = response.rfind('\n');
        if (sep == std::string::npos) return result;
        const auto code = response.substr(sep+1);
        const auto record = winrt::Windows::Data::Json::JsonObject::Parse(winrt::to_hstring(response.substr(0,sep)));
        if (code == "409") {
            auto message = winrt::to_string(record.GetNamedString(L"error",L""));
            result.reason = message == "request_retired" ? "request_retired" : "session_occupied";
        } else if (code != "200") {
            result.reason = "refused";
        } else if (identifier(winrt::to_string(record.GetNamedString(L"world")))
                   && (world.empty() || winrt::to_string(record.GetNamedString(L"world")) == world)
                   && winrt::to_string(record.GetNamedString(L"player_id")) == public_player
                   && (record.GetNamedNumber(L"protocol_version") == 2 || (!v2 && record.GetNamedNumber(L"protocol_version") == 1))
                   && std::regex_match(winrt::to_string(record.GetNamedString(L"boot_id")),std::regex("[0-9a-f]{32}"))) {
            auto session = winrt::to_string(record.GetNamedString(L"session"));
            auto key = winrt::to_string(record.GetNamedString(L"udp_key"));
            if (std::regex_match(session,std::regex("[0-9a-f]{32}")) && std::regex_match(key,std::regex("[0-9a-f]{64}"))) {
                result.world=winrt::to_string(record.GetNamedString(L"world"));
                result.session=std::move(session); result.udp_key=std::move(key);
            }
        }
    } catch (const winrt::hresult_error&) {}
    SecureZeroMemory(response.data(),response.size());
    return result;
}
}

// Keep the JSON activation factories valid across requests; run on the worker, outside DllMain.
SteamJsonApartment::SteamJsonApartment() : state(RoInitialize(RO_INIT_MULTITHREADED)) {}
SteamJsonApartment::~SteamJsonApartment() { if (SUCCEEDED(state)) RoUninitialize(); }

SteamGrant request_steam_grant(const std::filesystem::path& dir, const std::string& host, const std::string& port,
        const std::string& world, const std::string& player, const std::string& bearer, const std::string& public_player, const std::string& id) {
    if (!endpoint(host,port,player,bearer) || !identifier(world) || !token(id)) return {};
    auto input = headers(bearer,player)+"header = \"X-World: "+world+"\"\ndata = \"{\\\"world\\\":\\\""+world+
        "\\\",\\\"if_idle\\\":true,\\\"request_id\\\":\\\""+id+"\\\",\\\"protocol_versions\\\":[2,1]}\"\n";
    auto response = https(dir,"https://"+host+":"+port+"/world-session",input);
    SecureZeroMemory(input.data(),input.size());
    return parse_grant(std::move(response),world,public_player,false);
}

TitleSession::~TitleSession() {
    SecureZeroMemory(bearer.data(),bearer.size());
    SecureZeroMemory(session.data(),session.size());
}

std::vector<std::string> TitleSession::worlds() {
    levels.clear();
    if (!endpoint(host,port,player,bearer)) return {};
    auto input = headers(bearer,player);
    auto response = https(directory,"https://"+host+":"+port+"/worlds",input,1<<20);
    SecureZeroMemory(input.data(),input.size());
    if (!response.ends_with("\n200")) return {};
    try {
        auto record = winrt::Windows::Data::Json::JsonObject::Parse(winrt::to_hstring(response.substr(0,response.size()-4)));
        bool supported = false;
        auto capabilities=record.GetNamedArray(L"capabilities");
        for (unsigned i=0;i<capabilities.Size();++i)
            if (capabilities.GetStringAt(i)==L"title_world_switch_v1") supported = true;
        if (!supported) return {};
        std::vector<std::string> names;
        std::map<std::string,std::string> maps;
        auto entries=record.GetNamedArray(L"worlds");
        for (unsigned i=0;i<entries.Size();++i) {
            auto entry=entries.GetObjectAt(i);
            auto name = winrt::to_string(entry.GetNamedString(L"world"));
            auto level = winrt::to_string(entry.GetNamedString(L"level"));
            if (!identifier(name) || !std::regex_match(level,std::regex("(mod_)?level_[a-z0-9_]{1,64}")) ||
                !maps.emplace(name,level).second) return {};
            names.push_back(name);
        }
        if (std::find(names.begin(),names.end(),world) == names.end()) return {};
        levels=std::move(maps);
        return names;
    } catch (const winrt::hresult_error&) { return {}; }
}

SteamGrant TitleSession::select(const std::string& target, const std::string& id, bool by_code) const {
    const bool valid = by_code ? std::regex_match(target,std::regex("SR(-[A-Z2-7]{4}){4}"))
                               : identifier(target) && target!=world;
    if (!valid || !endpoint(host,port,player,bearer) || !identifier(world) || !token(id) || !token(session))
        return {"","","refused",{}};
    const std::string field = by_code ? "code" : "world";
    auto input = headers(bearer,player)+"header = \"X-World: "+world+"\"\nheader = \"X-Session: "+session+
        "\"\ndata = \"{\\\""+field+"\\\":\\\""+target+"\\\",\\\"request_id\\\":\\\""+id+"\\\"}\"\n";
    auto response = https(directory,"https://"+host+":"+port+(by_code ? "/world-session/code" : "/world-session/switch"),input);
    SecureZeroMemory(input.data(),input.size());
    return parse_grant(std::move(response),by_code ? "" : target,public_player,true);
}

std::string TitleSession::register_pickup(const std::string& identity, const std::string& anchor) const {
    if (!endpoint(host,port,player,bearer) || !identifier(world) || !token(session) ||
        !std::regex_match(identity,std::regex("[a-f0-9]{16}")) ||
        !std::regex_match(anchor,std::regex("[0-9]{1,4}"))) return {};
    auto input = headers(bearer,player)+"header = \"X-World: "+world+"\"\nheader = \"X-Session: "+session+
        "\"\ndata = \"{\\\"identity\\\":\\\""+identity+"\\\",\\\"anchor\\\":\\\""+anchor+
        "\\\",\\\"map\\\":\\\"level_us_01_01\\\"}\"\n";
    auto response = https(directory,"https://"+host+":"+port+"/vehicles/register",input);
    SecureZeroMemory(input.data(),input.size());
    if (!response.ends_with("\n200")) return {};
    try {
        auto record=winrt::Windows::Data::Json::JsonObject::Parse(winrt::to_hstring(response.substr(0,response.size()-4)));
        auto vehicle=winrt::to_string(record.GetNamedString(L"vehicle"));
        if (winrt::to_string(record.GetNamedString(L"world"))==world && token(vehicle)) return vehicle;
    } catch (const winrt::hresult_error&) {}
    return {};
}
