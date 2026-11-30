# Windows client extension experiment

The stock Steam guest displayed “Impossible to join to the session.” The standalone host had one member and logged no invited-member transition, lobby message or legacy Steam P2P request through that warning. The stage at which the retail game rejected the invite is unknown.

The development fallback reads the loaded level through SnowLoader's script SDK. A loopback UDP server issues a new session challenge, receives the level reported by the game and acknowledges it. The extension displays the acknowledgement in-game and retries after server loss. This first test uses one development PC. Remote identity, world loading and replication remain open.

## Build and run

Build the x64 loader at [SnowLoader revision 35151eb](https://github.com/maxpowa/SnowLoader/tree/35151eb63c4fff2e4ad021e7afb734f13931f78b) using the upstream CMake instructions. Build the project extension from the repository root with the following commands in a Visual Studio developer shell.

```powershell
cmake -S client/level_session -B build/level-session -A x64 -DSNOWLOADER_SOURCE=C:/src/SnowLoader
cmake --build build/level-session --config Release
```

The expected player-side layout under the game's `Sources/Bin` is the upstream x64 Ultimate ASI Loader, `SnowLoader.asi`, `SnowLoader/imgui.dll` and `SnowLoader/scripts/level_session.dll`. Only the development PC needs the build tools. Test compatibility on the installed retail build before distributing any binaries.

Start `python server/level_session.py`, launch the game through Steam, load a map, and check the server-reported map against the in-game acknowledgement. Restart the server with the game running and verify the next challenge completes. The unit test exercises the wire format in isolation. Milestone 2 still requires a live licensed client test.
