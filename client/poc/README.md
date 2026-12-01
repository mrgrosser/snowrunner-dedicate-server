# SnowRunner Dedicated Server POC Windows client 0.1.1

Extract the complete ZIP into a folder you control. Double-click **SnowRunnerClient.exe** for the numbered menu or use the commands below in PowerShell. Keep the payload folder alongside the executable.

**Enrolled player kit:** if your administrator included both `enrollment.json` and `host.pem`, close SnowRunner, double-click **Setup.cmd**, and launch through Steam after it confirms your world. Setup finds the game in your Steam libraries, validates the game build and verifies the server's certificate and enrollment before installing. Keep the enrolled ZIP private.

1. Close SnowRunner. Choose **Install or upgrade** and enter the Steam game's **Sources\Bin** folder (Steam → SnowRunner → Manage → Browse local files). Setup verifies the executable for Steam build **26218478** before installing the x64 ASI loader and project extension.
2. Have the server administrator enroll a separate player identity for this PC. Obtain the enrollment JSON and the server's public certificate through an authenticated channel. Choose **Configure**, enter the two paths, and keep the enrollment private. Manual setup also accepts the LAN hostname or IPv4 address, UDP and HTTPS ports, world, player ID and hidden enrollment key. The address must match a name or IP in the certificate.
3. Choose **Diagnose**. It checks the authenticated HTTPS service, world and most recent vehicle checkpoint. It also shows the latest local extension status when available.
4. Launch through Steam, or choose **Launch** for a compatibility and HTTPS check first. Once the retail game supplies a map name, the extension sends signed heartbeats. Drive a truck outside the garage on the designated map to transmit real position and heading. The dashboard refreshes independently. The client log records authenticated replies and telemetry acknowledgements.

The extension reports the runtime map, extension version, supported Steam build, active truck chassis position and yaw. Vehicle model is reported as unknown until a verified identifier is available. A valid game reading and a matching signed world reply are required to send truck telemetry. Returning to the menu stops truck samples, and exiting the game lets the server's session lease expire. The authenticated server retains its latest vehicle checkpoint.

### Disposable world

Native world selection and live spawning of other players' trucks remain experimental. **Prepare empty slot** can stage the server's supported map and clock in an unused slot 2, 3 or 4 with SnowRunner closed. Supply your own Steam account's `userdata/<account>/1465360/remote` directory. At least one local campaign must already exist. Preparation currently supports Black River and North Port. It copies a local campaign as a template, refuses an occupied target and leaves source files alone. Select **Load Game** and the staged slot after launching. It does not apply a live vehicle checkpoint to the running game. The raw server vehicle checkpoint can be inspected with **Diagnose**.

### Commands

With SnowRunner closed, `campaign inspect` reports the local hashes and CK1500 identities of the disposable slot created by **this version** of **Prepare empty slot**. Each operation uses the registered server, world and player. Existing personal or previously unregistered slots cannot be selected here.

- `campaign clock-apply --expected <campaign-sha256>` applies the server hour and preserves the original campaign.
- `campaign discovery-report` sends newly discovered Black River towers. `campaign discovery-apply --expected <campaign-sha256>` merges the server's discoveries into this slot.
- `campaign pose-capture --truck <saved-id>` reserves that CK1500's saved position and orientation. The server accepts one reservation per player in this world. `campaign pose-apply --truck <saved-id> --expected <map-sha256>` restores the reservation after backing up and independently checking the generated map. Reload the staged campaign to see the result. These operations work on closed-game checkpoints.

```powershell
.\SnowRunnerClient.exe install --game-bin "$gameBin"
.\SnowRunnerClient.exe configure --enrollment "$enrollmentJson" --cert "$serverPem"
.\SnowRunnerClient.exe diagnose
.\SnowRunnerClient.exe prepare --remote "$steamRemote" --slot 4
.\SnowRunnerClient.exe launch
.\SnowRunnerClient.exe uninstall
```

Run **Install or upgrade** from a newer extracted kit with the game closed. Setup preserves player configuration and reuses an identical existing loader. An incompatible pre-existing loader is listed for the player to resolve. Uninstall removes project-owned, unchanged game files and the local enrollment. Uninstall preserves other mods, shared loaders and campaigns. Revoke the credential in the dashboard to stop other copies from using it.

### Troubleshooting

- **No authenticated HTTPS**. Verify the world name, host, certificate and HTTPS port with the administrator. The script uses Windows system curl and certificate verification. A successful HTTPS test verifies management connectivity independently of UDP.
- **No authenticated game reply**. Check the UDP port and the clocks on both machines. The server rejects stale authenticated timestamps. Review `%LOCALAPPDATA%\SnowRunnerDedicatedPOC\connection.log`. One earlier log is retained.
- **Map present, truck absent**. Wait for loading to finish and enter a truck outdoors. Unknown bindings and unsupported executables suppress vehicle readings. Network outages and temporary garage/menu states can also leave a prior checkpoint on the dashboard. Check its timestamp.
- **Shared development installation**. An older laboratory SnowLoader world_link extension, if installed, may send heartbeats to its separately configured service. Close the game and disable that legacy test extension before testing this kit against a new server. Keep legitimate unrelated mods and the shared loader intact.

### Build

Windows x64 with Visual Studio C++ Build Tools, CMake 3.20+, CPython 3.11–3.13 and PyInstaller 6.16.0 is required for release builds. In a clean build environment install PyInstaller, extract `dinput8.dll` from the upstream v10.0.5 x64 release, and run `python client/poc/build_package.py --loader <path-to-dinput8.dll>`. The builder verifies the pinned DLL hash and places the ZIP in `dist/`. The Windows player needs Steam, their licensed SnowRunner installation and system curl. The ZIP includes the MIT Ultimate ASI Loader and the project extension. Third-party notices are included. [Ultimate ASI Loader](https://github.com/ThirteenAG/Ultimate-ASI-Loader/releases/tag/v10.0.5)
