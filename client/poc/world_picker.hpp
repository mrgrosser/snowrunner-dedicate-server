#pragma once
#include <windows.h>
#include <algorithm>
#include <string>
#include <vector>

// Runs on the extension worker. The game owns the top-level window and keeps its own message pump.
class WorldPicker {
    HWND panel = nullptr, list = nullptr, join = nullptr, label = nullptr, code = nullptr;
    bool registered = false;
    std::wstring last_notice;
    std::vector<std::string> names;
    static constexpr int hotkey = 0x5721;
    static std::string map_label(const std::string& id) {
        if (id=="level_us_01_01") return "Black River";
        if (id=="level_us_02_01") return "North Port, Alaska";
        return id;
    }

    static LRESULT CALLBACK proc(HWND hwnd, UINT msg, WPARAM wp, LPARAM lp) {
        if (msg == WM_COMMAND && HIWORD(wp)==BN_CLICKED) {
            if (LOWORD(wp)==1) { PostMessageW(hwnd,WM_APP+1,0,0); return 0; }
            if (LOWORD(wp)==2) { ShowWindow(hwnd,SW_HIDE); return 0; }
            if (LOWORD(wp)==3) { PostMessageW(hwnd,WM_APP+2,0,0); return 0; }
        }
        if (msg == WM_CLOSE) { ShowWindow(hwnd,SW_HIDE); return 0; }
        return DefWindowProcW(hwnd,msg,wp,lp);
    }
    static HWND game_foreground() {
        HWND window = GetForegroundWindow();
        DWORD pid = 0;
        GetWindowThreadProcessId(window,&pid);
        if (pid!=GetCurrentProcessId() || !window || !IsWindowVisible(window)) return nullptr;
        window = GetAncestor(window,GA_ROOTOWNER);
        GetWindowThreadProcessId(window,&pid);
        return pid==GetCurrentProcessId() ? window : nullptr;
    }
    void show(HWND owner) {
        if (!panel) {
            WNDCLASSW cls{};
            cls.hInstance = GetModuleHandleW(nullptr);
            cls.lpszClassName = L"SnowRunnerDedicatedWorldPicker";
            cls.lpfnWndProc = proc;
            cls.hCursor = LoadCursor(nullptr,IDC_ARROW);
            cls.hbrBackground = GetSysColorBrush(COLOR_BTNFACE);
            if (!RegisterClassW(&cls) && GetLastError()!=ERROR_CLASS_ALREADY_EXISTS) return;
            RECT pos{};
            GetWindowRect(owner,&pos);
            panel = CreateWindowExW(WS_EX_TOOLWINDOW,cls.lpszClassName,L"Standalone server worlds",
                WS_CAPTION|WS_SYSMENU|WS_POPUP,pos.left+50,pos.top+60,360,370,owner,nullptr,cls.hInstance,nullptr);
            if (!panel) return;
            label = CreateWindowW(L"STATIC",L"",WS_CHILD|WS_VISIBLE,12,10,326,58,panel,nullptr,cls.hInstance,nullptr);
            list = CreateWindowW(L"LISTBOX",L"",WS_CHILD|WS_VISIBLE|WS_BORDER|WS_VSCROLL|LBS_NOTIFY,
                12,72,320,146,panel,nullptr,cls.hInstance,nullptr);
            join = CreateWindowW(L"BUTTON",L"Join world",WS_CHILD|WS_VISIBLE|WS_TABSTOP,
                12,226,114,32,panel,reinterpret_cast<HMENU>(1),cls.hInstance,nullptr);
            CreateWindowW(L"BUTTON",L"Close",WS_CHILD|WS_VISIBLE|WS_TABSTOP,
                140,226,94,32,panel,reinterpret_cast<HMENU>(2),cls.hInstance,nullptr);
            CreateWindowW(L"STATIC",L"Project session code",WS_CHILD|WS_VISIBLE,
                12,265,200,18,panel,nullptr,cls.hInstance,nullptr);
            code = CreateWindowExW(WS_EX_CLIENTEDGE,L"EDIT",L"",WS_CHILD|WS_VISIBLE|WS_TABSTOP|ES_UPPERCASE|ES_AUTOHSCROLL,
                12,286,200,28,panel,nullptr,cls.hInstance,nullptr);
            SendMessageW(code,EM_SETLIMITTEXT,22,0);
            CreateWindowW(L"BUTTON",L"Join by code",WS_CHILD|WS_VISIBLE|WS_TABSTOP,
                220,284,100,32,panel,reinterpret_cast<HMENU>(3),cls.hInstance,nullptr);
        }
        ShowWindow(panel,SW_SHOW);
        SetForegroundWindow(panel);
    }
public:
    ~WorldPicker() { if (registered) UnregisterHotKey(nullptr,hotkey); if(panel) DestroyWindow(panel); }
    void message(const wchar_t* text) { if (label) SetWindowTextW(label,text); }
    template<class Catalog, class Level, class Select> void tick(bool title, const std::string& current,
            bool automatic_campaign, const std::wstring& notice, Catalog catalog, Level level, Select select) {
        const HWND owner = game_foreground();
        const bool usable = title && owner;
        if (usable && !registered)
            registered = RegisterHotKey(nullptr,hotkey,MOD_CONTROL|MOD_SHIFT|MOD_NOREPEAT,VK_F9)!=FALSE;
        if (!usable) {
            if (registered) { UnregisterHotKey(nullptr,hotkey); registered=false; }
            if (panel && IsWindowVisible(panel)) ShowWindow(panel,SW_HIDE);
        }
        if (notice!=last_notice) {
            if (usable && !notice.empty()) message(notice.c_str());
            last_notice=notice;
        }
        MSG msg{};
        while (PeekMessageW(&msg,nullptr,0,0,PM_REMOVE)) {
            if (msg.message==WM_HOTKEY && msg.wParam==hotkey) {
                if (!usable || game_foreground()!=owner) continue;
                show(owner);
                if (!panel) continue;
                names=catalog();
                SendMessageW(list,LB_RESETCONTENT,0,0);
                for (size_t i=0;i<names.size();++i) {
                    const auto row=names[i]+"    "+map_label(level(names[i]));
                    auto wide=std::wstring(row.begin(),row.end());
                    SendMessageW(list,LB_ADDSTRING,0,reinterpret_cast<LPARAM>(wide.c_str()));
                    if (names[i]==current) SendMessageW(list,LB_SETCURSEL,i,0);
                }
                const auto caption=L"Connected to "+std::wstring(current.begin(),current.end());
                message(names.empty()?L"World selection is unavailable on this server.":caption.c_str());
                if (!notice.empty()) message(notice.c_str());
                EnableWindow(join,!names.empty());
                SetFocus(list);
            } else if (panel && msg.hwnd==panel && msg.message==WM_APP+1 && IsWindowVisible(panel)) {
                auto idx=SendMessageW(list,LB_GETCURSEL,0,0);
                if (!usable || game_foreground()!=owner || idx<0 || static_cast<size_t>(idx)>=names.size()) continue;
                if (names[idx]==current || select(names[idx],false)) {
                    auto text="World "+names[idx]+" selected. Use Load Game for "+map_label(level(names[idx]))+".";
                    message(names[idx]==current && !notice.empty() ? notice.c_str() : std::wstring(text.begin(),text.end()).c_str());
                }
                else message(L"World selection was not confirmed. Check the connection.");
            } else if (panel && msg.hwnd==panel && msg.message==WM_APP+2 && IsWindowVisible(panel)) {
                if (!usable || game_foreground()!=owner) continue;
                wchar_t entered[23]{};
                int count=GetWindowTextW(code,entered,23);
                std::string value;
                for (int i=0; i<count && entered[i]<128; ++i) value.push_back(static_cast<char>(entered[i]));
                if (value.size()==22 && select(value,true)) {
                    SetWindowTextW(code,L"");
                    message(automatic_campaign ? L"Code accepted. Checking the shared campaign before Load Game."
                        : L"Server confirmed the world assignment. Use Load Game for its map.");
                } else message(L"Code was not confirmed. Check the code and connection.");
            } else if (!panel || !IsDialogMessageW(panel,&msg)) {
                TranslateMessage(&msg);
                DispatchMessageW(&msg);
            }
        }
    }
};
