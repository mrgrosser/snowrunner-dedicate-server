#pragma once
#include <windows.h>
#include <bcrypt.h>
#include <array>
#include <filesystem>
#include <regex>
#include <string>
#include <vector>

// Hash while holding a read-only, non-replaceable handle through CreateProcess.
// The packaged extension pins the exact kit manager executable at build time.
inline bool start_pickup_witness(const std::filesystem::path& profile, const std::string& entry,
                                 const std::string& session = {}) {
#ifndef PICKUP_WITNESS_SHA256
    return false;
#else
    std::error_code ec;
    if (!std::filesystem::is_regular_file(profile / L"pickup-permit.json", ec)
            || !std::regex_match(entry, std::regex("[0-9a-f]{32}"))) return false;
    std::wstring module(32768, L'\0');
    DWORD length = GetModuleFileNameW(nullptr, module.data(), static_cast<DWORD>(module.size()));
    if (!length || length >= module.size()) return false;
    module.resize(length);
    auto helper = std::filesystem::path(module).parent_path() / L"PickupWitness.exe";
    struct File {
        HANDLE handle;
        ~File() { if (handle != INVALID_HANDLE_VALUE) CloseHandle(handle); }
    } file{CreateFileW(helper.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr, OPEN_EXISTING,
                       FILE_ATTRIBUTE_NORMAL, nullptr)};
    LARGE_INTEGER size{};
    if (file.handle == INVALID_HANDLE_VALUE || !GetFileSizeEx(file.handle, &size)
            || size.QuadPart <= 0 || size.QuadPart > 64 * 1024 * 1024) return false;
    std::vector<unsigned char> bytes(static_cast<size_t>(size.QuadPart));
    DWORD read = 0;
    if (!ReadFile(file.handle, bytes.data(), static_cast<DWORD>(bytes.size()), &read, nullptr)
            || read != bytes.size()) return false;
    BCRYPT_ALG_HANDLE algorithm = nullptr;
    if (BCryptOpenAlgorithmProvider(&algorithm, BCRYPT_SHA256_ALGORITHM, nullptr, 0) < 0) return false;
    std::array<unsigned char, 32> hash{};
    auto status = BCryptHash(algorithm, nullptr, 0, bytes.data(), read, hash.data(), static_cast<ULONG>(hash.size()));
    BCryptCloseAlgorithmProvider(algorithm, 0);
    std::string digest;
    constexpr char digits[] = "0123456789abcdef";
    for (auto byte : hash) { digest += digits[byte >> 4]; digest += digits[byte & 15]; }
    if (status < 0 || digest != PICKUP_WITNESS_SHA256) return false;
    // This copy captures a real accepted title heartbeat before the player can load.
    if (!CopyFileW((profile / L"native-state.json").c_str(), (profile / L"pickup-title.json").c_str(), FALSE))
        return false;
    auto command = L"\"" + helper.wstring() + L"\" watch-pickup --entry " +
                   std::wstring(entry.begin(), entry.end()) + L" --pid " + std::to_wstring(GetCurrentProcessId());
    if (!session.empty() && !std::regex_match(session, std::regex("[0-9a-f]{32}"))) return false;
    SECURITY_ATTRIBUTES inheritable{sizeof(SECURITY_ATTRIBUTES), nullptr, TRUE};
    File reader{nullptr}, writer{nullptr};
    if (!CreatePipe(&reader.handle, &writer.handle, &inheritable, 0) ||
        !SetHandleInformation(writer.handle, HANDLE_FLAG_INHERIT, 0)) return false;
    DWORD sent = 0;
    if (!WriteFile(writer.handle, session.data(), static_cast<DWORD>(session.size()), &sent, nullptr)
        || sent != session.size()) return false;
    CloseHandle(writer.handle); writer.handle = INVALID_HANDLE_VALUE;
    SIZE_T attr_size = 0;
    InitializeProcThreadAttributeList(nullptr, 1, 0, &attr_size);
    std::vector<BYTE> storage(attr_size);
    auto attrs = reinterpret_cast<LPPROC_THREAD_ATTRIBUTE_LIST>(storage.data());
    if (!InitializeProcThreadAttributeList(attrs, 1, 0, &attr_size)) return false;
    STARTUPINFOEXW startup{}; startup.StartupInfo.cb = sizeof(startup);
    startup.StartupInfo.dwFlags = STARTF_USESTDHANDLES;
    startup.StartupInfo.hStdInput = reader.handle;
    startup.lpAttributeList = attrs;
    PROCESS_INFORMATION process{};
    bool launched = UpdateProcThreadAttribute(attrs, 0, PROC_THREAD_ATTRIBUTE_HANDLE_LIST,
        &reader.handle, sizeof(HANDLE), nullptr, nullptr) &&
        CreateProcessW(helper.c_str(), command.data(), nullptr, nullptr, TRUE,
            CREATE_NO_WINDOW | EXTENDED_STARTUPINFO_PRESENT, nullptr, nullptr, &startup.StartupInfo, &process);
    DeleteProcThreadAttributeList(attrs);
    if (!launched) return false;
    CloseHandle(process.hThread);
    CloseHandle(process.hProcess);
    return true;
#endif
}
