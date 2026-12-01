# Windows client extension experiment

The stock Steam guest displayed “Impossible to join to the session.” The standalone host had one member and logged no invited-member transition, lobby message or legacy Steam P2P request through that warning. The stage at which the retail game rejected the invite is unknown.

The development fallback reads the loaded level through SnowLoader's script SDK. A loopback UDP server issues a new session challenge, receives the level reported by the game and acknowledges it. The extension displays the acknowledgement in-game and retries after server loss. This first test uses one development PC. Remote identity, world loading and replication remain open.

## Build and run

Build the x64 loader at [SnowLoader revision 35151eb](https://github.com/maxpowa/SnowLoader/tree/35151eb63c4fff2e4ad021e7afb734f13931f78b). In that checkout insert `Sleep(30000);` as the first statement of `DWORD WINAPI InitHook(LPVOID)` in `src/host/dllmain.cpp`, then use the upstream CMake instructions and build the Release target `snowloader_asi`. Immediate initialization crashed during repeated renderer resizes on the development PC. The delayed worker reached the retail title screen and loaded the extension. This timing has been tested on one PC. The tested dependencies were MinHook 1e2fe868bfae031db0013b4a51b73bd294ec23d6 and ImGui 993fa347495860ed44b83574254ef2a317d0c14f. Build the project extension from the repository root with the following commands in a Visual Studio developer shell.

```powershell
cmake -S client/level_session -B build/level-session -A x64 -DSNOWLOADER_SOURCE=C:/src/SnowLoader
cmake --build build/level-session --config Release
```

The tested player-side layout under the game's `Sources/Bin` is Ultimate ASI Loader v10.0.5 x64 as `dinput8.dll`, the delayed `SnowLoader.asi`, `SnowLoader/imgui.dll` and `SnowLoader/scripts/level_session.dll`. Only the development PC needs the build tools. The test added these four files to a clean installation without replacing any original game file. With the game closed, moving the added `dinput8.dll` outside the game directory disables this setup.

Start `python server/level_session.py`, launch the game through Steam, load a map, and check the server-reported map against the in-game acknowledgement. Restart the server with the game running and verify the next challenge completes. The unit test exercises the wire format in isolation.

## Live acceptance result

The independent Python process reported `level_main_menu_us19` at the retail title screen. Selecting Continue on the development account showed Black River, Michigan on the loading screen. The service then reported `level_us_01_01`. After terminating the service and starting a new instance, the still-running client answered a fresh session challenge with that map ID. The Black River garage displayed “Server acknowledged level_us_01_01” above the Chevrolet CK1500. The game supplied the level at runtime through the SDK. No save import or simulated guest participated.

This passes the Milestone 2 application-state exchange and reconnect gate through the extension on loopback. The client loaded its local campaign. Authenticated remote player identity, LAN access, server-directed world loading, vehicle transforms and simulation ownership are still open. The nonce correlates a local session and does not authenticate a Steam account.

## Corroborating pause and resume

The optional activity query in the development extension reads the public
`IGameStateService::IsInGame()` and `IsPaused()` accessors. To observe a
continuous two-second interval, use:

```text
python server/level_session.py --expect-level mod_level_sr_center_yard --expect-activity paused --hold-seconds 2 --seconds 10
python server/level_session.py --expect-level mod_level_sr_center_yard --expect-activity running --hold-seconds 2 --seconds 10
```

Run the first check during a verified game pause and the second after resuming.
Each check requires matching responses to distinct challenges from one local
endpoint. A mismatched flag resets the interval. A report gap above 1.25 s
starts a new interval. Reserve the standard observation port for this check
and run the level-only command delivery check separately.

In SDK revision 35151eb the implementation of `ReadPauseFlag` returns false on
a failed read. A running report therefore needs a real positive pause control
from the same build. The reports describe the SDK's view of activity at
presentation time. Independent chassis readback and visible gameplay are
still required for the movement experiment.
