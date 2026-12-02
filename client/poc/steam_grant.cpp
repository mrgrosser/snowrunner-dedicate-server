#include "steam_grant.hpp"
#include <windows.h>
#include <roapi.h>
#include <winrt/Windows.Data.Json.h>
#include <array>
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
std::string post(const std::filesystem::path& dir, const std::string& url, std::string& input) {
    wchar_t system[MAX_PATH];
    auto len = GetSystemDirectoryW(system, MAX_PATH);
    if (!len || len >= MAX_PATH) return {};
    auto curl = (std::filesystem::path(system) / L"curl.exe").wstring();
    auto cert = (dir / L"host.pem").wstring();
    if (cert.find_first_of(L"\"\r\n") != std::wstring::npos) return {};
    auto command = L"\"" + curl + L"\" --disable --silent --noproxy * --max-time 6 --max-filesize 4096 --proto =https "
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
    if (WaitForSingleObject(process.value,8000) != WAIT_OBJECT_0) {
        TerminateProcess(process.value,1);
        WaitForSingleObject(process.value,1000);
        return {};
    }
    DWORD code, count=0;
    std::array<char,4200> data{};
    if (!sent || !GetExitCodeProcess(process.value,&code) || code ||
        !ReadFile(reader.value,data.data(),static_cast<DWORD>(data.size()),&count,nullptr) || count == data.size()) return {};
    std::string result(data.data(),count);
    SecureZeroMemory(data.data(),data.size());
    return result;
}
}

SteamGrant request_steam_grant(const std::filesystem::path& dir, const std::string& host, const std::string& port,
        const std::string& world, const std::string& player, const std::string& bearer, const std::string& public_player, const std::string& id) {
    SteamGrant result;
    struct Apartment {
        HRESULT state = RoInitialize(RO_INIT_MULTITHREADED);
        ~Apartment() { if (SUCCEEDED(state)) RoUninitialize(); }
    } apartment;
    if (FAILED(apartment.state) && apartment.state != RPC_E_CHANGED_MODE) return result;
    if (!std::regex_match(host,std::regex("[A-Za-z0-9][A-Za-z0-9.-]{0,252}")) ||
        !std::regex_match(port,std::regex("[0-9]{1,5}")) || std::stoi(port)<1 || std::stoi(port)>65535 ||
        !std::regex_match(world,std::regex("[a-z0-9_-]{1,32}")) ||
        !std::regex_match(player,std::regex("[a-z0-9_-]{1,32}")) ||
        !std::regex_match(bearer,std::regex("[a-f0-9]{64}")) || !std::regex_match(id,std::regex("[a-f0-9]{32}"))) return result;
    auto input = "header = \"Authorization: Bearer "+bearer+"\"\nheader = \"X-Player: "+player+
        "\"\nheader = \"X-World: "+world+"\"\ndata = \"{\\\"world\\\":\\\""+world+
        "\\\",\\\"if_idle\\\":true,\\\"request_id\\\":\\\""+id+"\\\",\\\"protocol_versions\\\":[2,1]}\"\n";
    auto response = post(dir,"https://"+host+":"+port+"/world-session",input);
    SecureZeroMemory(input.data(),input.size());
    try {
        const auto sep = response.rfind('\n');
        if (sep == std::string::npos) return result;
        const auto code = response.substr(sep+1);
        const auto record = winrt::Windows::Data::Json::JsonObject::Parse(winrt::to_hstring(response.substr(0,sep)));
        if (code == "409") {
            auto message = winrt::to_string(record.GetNamedString(L"error",L""));
            result.reason = message == "request_retired" ? "request_retired" : "session_occupied";
        } else if (code == "200" && winrt::to_string(record.GetNamedString(L"world")) == world
                   && winrt::to_string(record.GetNamedString(L"player_id")) == public_player
                   && (record.GetNamedNumber(L"protocol_version") == 2 || record.GetNamedNumber(L"protocol_version") == 1)
                   && std::regex_match(winrt::to_string(record.GetNamedString(L"boot_id")),std::regex("[0-9a-f]{32}"))) {
            auto session = winrt::to_string(record.GetNamedString(L"session"));
            auto key = winrt::to_string(record.GetNamedString(L"udp_key"));
            if (std::regex_match(session,std::regex("[0-9a-f]{32}")) && std::regex_match(key,std::regex("[0-9a-f]{64}"))) {
                result.session=std::move(session); result.udp_key=std::move(key);
            }
        }
    } catch (const winrt::hresult_error&) {}
    SecureZeroMemory(response.data(),response.size());
    return result;
}
