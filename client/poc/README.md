# SnowRunner Dedicated Server experimental Windows client 0.3.3

### Ordinary single-player and stock co-op

With the 0.3.3 kit installed, keep Steam signed in, close SnowRunner, and restore any mounted managed campaign. Double-click **SnowRunnerClient.exe** in the extracted kit. Choose **8** for ordinary play, then use **Play** in Steam. The choice persists across launches. You can leave the existing `prepare-steam %command%` wrapper configured. It checks for an outstanding managed lease and launches the game without reading a campaign fingerprint or preparing a map. The project extension exits before starting its network, vehicle observer or world picker.

Choose **9** to return to managed play. Use the Steam launch option printed by Setup for managed preparation. The command-line choices are `SnowRunnerClient.exe play-mode ordinary` and `SnowRunnerClient.exe play-mode managed`. Switching modes preserves the enrollment, save files and Cloud configuration. A campaign changed during ordinary play must still pass the original managed checks. Changing mode never reauthorizes a different fingerprint.

For older clients the game can be started through Steam with the project wrapper removed from Launch Options after all managed slots have been restored. This skips prelaunch preparation. Older installed extensions can still perform their previously configured startup work. The December 3 guest reported being able to join again after clearing the option; the earlier crash cause and a successful post-crash guest admission were unverified.

### Canonical campaign trial

Use the separate canonical lab enrollment for this trial. Each account keeps its original campaign and a detached working copy. Steam Cloud must finish syncing before the trial. Record the original per-game Cloud setting and Steam launch options. Close SnowRunner. Install the new client with `SnowRunnerClient.exe install --game-bin "<SnowRunner Sources\Bin directory>"`. In Steam's launch options use `"<SnowRunner Sources\Bin directory>\PickupWitness.exe" prepare-steam %command%`. A mounted slot selects the canonical runtime when Steam launches the game.

In PowerShell, run the following from the extracted client folder. Replace the kit directory and slot number with your own. Keep the private vault on the same Windows account until restoration is complete.

```powershell
$kit = '<private enrollment directory>'
$slot = 2
.\SnowRunnerClient.exe canonical slots
.\SnowRunnerClient.exe canonical copy --kit $kit --slot $slot
```

For the first player, give the administrator the source digest printed by **copy**. The signed-in administrator submits the world name, enrollment name and digest as `world`, `player` and `source_sha256` to `POST /api/campaign/approve-seed`. Run **seed** once to establish the world's initial progression. Each later enrollment uses **import** instead of **seed**. Both commands accept `--kit $kit --slot $slot`. Keep the kit's public certificate, enrollment and invitation together. The service receives supported structured fields. The private save bytes remain on Windows.

1. Verify Steam reports the original save up to date. Disable Steam Cloud for SnowRunner and exit Steam completely. Mount with the exact confirmation below. For this trial the working campaign must load Black River.
2. Start Steam, click **Play**, join the canonical world by its project code, and select **Load Game** and the same slot. Keep Cloud disabled. Perform a supported gameplay change, wait for autosave, exit the game normally, then exit Steam.
3. Restore before publishing. The client captures the gameplay files and verifies the original campaign contents during restoration. If interrupted, close Steam and use **restore** again while Cloud is disabled. On a partial mount, **restore** cancels the switch. If a file differs from both recorded versions the client stops for recovery.
4. Check restored hashes and Steam Cloud status for any outstanding conflict before re-enabling Cloud. Keep Cloud off if a conflict or an unexplained change remains. Preserve the existing progression when resolving it. Use **publish** on the detached working copy. Use **pull** to reconcile its supported fields before another mounted visit.

```powershell
.\SnowRunnerClient.exe canonical mount --kit $kit --slot $slot --confirm "MOUNT $slot"
# After gameplay, with SnowRunner and Steam both closed
.\SnowRunnerClient.exe canonical restore --slot $slot --confirm "RESTORE $slot"
.\SnowRunnerClient.exe canonical publish --kit $kit --slot $slot
.\SnowRunnerClient.exe canonical pull --kit $kit --slot $slot
```

Slot 1 uses `CompleteSave.cfg`. Slots 2–4 use suffixes 1–3. A save card and the files in Steam's folder can disagree. **slots** reports what the files support and flags inconsistencies. Read-only personal import can use a valid campaign from another map. Gameplay mounting currently requires a Black River template. Truck inventories with different ownership counts require additional verification. [Field coverage and limits](../../ARCHITECTURE.md#campaign-ownership-and-import)

To reconstruct after a server restart, use **copy** with `--workspace return-test` and the same enrollment and original slot. Use **pull** with that workspace to inspect the server's supported fields on the fresh template. The independent directory preserves the first working copy. Gameplay requires a matching fingerprint for the opaque native campaign fields and slot sidecars. For example, an older template can still contain equipment that the player sold. That template can show the updated balance in a detached inspection, but mounting it or using it to publish another sale is blocked. Use the retained gameplay-derived copy for a playable return.

For a profile created by 0.3.0, **attest** accepts `--manifest <previously captured file-hashes.json>` alongside the original slot and kit. The private JSON object maps every selected filename to its SHA-256 from the independently retained accepted gameplay capture. The local files must match that manifest, and the source digest must match the last accepted version in Docker. If that evidence is unavailable, the legacy profile remains available for detached inspection.

Version 0.3.2 also preserves private before/after evidence for four account-wide files retail wrote in the trial. **Restore** reports changes to `CommonSslSave.cfg`, `GameVersionSave.cfg`, `user_profile.cfg` and `user_social_data.cfg`. These files sit outside the four campaign slots. The client leaves the active account files under Steam and retail control. Check them against the remote copy before re-enabling Cloud if any changed.

### Automatic shared Black River campaign

The private Player B ZIP contains an enrollment and its invitation. On the
enrolled gaming PC, extract the entire ZIP, close SnowRunner and run
**Setup.cmd**. Setup reads **INVITATION.txt** automatically. Choose **Y** and select
a slot that Setup lists as available. If a slot looks empty in Load Game,
Setup shows the filenames it found for that slot. When slot 4 is visually empty
but contains recognized campaign or map files, you can explicitly type
**BACK UP 4** to archive those files and designate slot 4 for this world. Setup
checks the signed-in Steam account and prints the verified backup location
before staging the replacement. Press Enter to cancel. Keep the selected slot number. In Steam, open
**SnowRunner → Properties → General → Launch Options** and paste the exact
line Setup prints. Preserve any existing launch option before replacing it.

Use **Play** in Steam for each visit. If the parked truck list needs a map
rewrite, the installed helper prepares it and displays **Your parked trucks are
ready**. Click **OK**, wait for Steam to show **Play** again and click **Play**.
Steam then indexes the complete updated map. At the SnowRunner title press
**Ctrl+Shift+F9**, enter the code, choose **Join by code**, then use
**Load Game** and choose the reserved slot.
For this candidate, use an unmodified stock Chevrolet CK1500 on Black River.
If the designated slot has no deployed pickup, take your own stock CK1500
out of Truck Storage, leave the garage, wait for the autosave and quit normally.
On the next Steam launch the helper can use that locally authored pickup as
the template for parked vehicles. If the picker reports a changed snapshot,
quit and launch again through Steam.

Park near a recognizable landmark, wait for the save indicator to disappear,
then quit normally. The installed witness associates the driver's saved pickup
with its checkpoint and automatically publishes its supported configuration and
pose. The next player receives the new parked record before their game starts.
Keep the game closed while the other player performs their leg of the test.
To return to your prior Steam launch setup, restore the previous Launch Options
value before uninstalling the client.

During a code-confirmed entry with a registered disposable Black River slot, the
client reads the durable map while the player is still at the title and during
gameplay. It compares this snapshot with the player's inventory and the saved
CK1500 descriptors. Only a separately verified live binding identifies the
controlled chassis. Remote vehicles with unknown native identity remain unresolved.

Extract the complete ZIP into a folder you control. Double-click **SnowRunnerClient.exe** for the numbered menu or use the commands below in PowerShell. Keep the payload folder alongside the executable.

With a private enrolled kit, close SnowRunner and run **Setup.cmd**. Choose **Y** for Steam launch. Setup reuses the enrollment's designated disposable Black River campaign or prompts for an empty slot 2–4. Keep the enrolled ZIP private.

### Earlier 0.2.11 shared campaign experiment

A privately enrolled shared-campaign kit includes `campaign-entry.json` with the
assigned world and approved SHA-256 hashes of the receiving map and parked pickup
descriptor. With the game closed, Setup prompts for the world invitation. It
checks the designated campaign, verifies the driver's registered pickup and
downloads one other owner's record over pinned HTTPS. It backs up the original
map before adding that record. The player's campaign JSON and garage inventory
retain their original bytes. Launch through Steam, join by code at the title and
load the designated slot. Subsequent launches use the map saved by the game.

The experiment requires a matching Black River map, an authorized recipient and
the tested CK1500 configuration. A different map lineage or receiving file fails
validation. Shared preparation runs during setup. Updating other players' trucks
while the game is open remains a separate milestone. [Operator provisioning](../../docs/world-storage.md)

For an existing enrollment, extract the generic ZIP and run **Setup.cmd** with SnowRunner closed. Setup verifies the enrollment and certificate already in your Windows profile.

### Normal Steam launch

With SnowRunner closed, double-click **Setup.cmd** and answer **Y** when asked whether to connect automatically on Steam launch. Answer **N** to disable a previous opt-in, or press Enter to keep the current setting. The command-line equivalent is `SnowRunnerClient.exe steam-start enable`. Launch SnowRunner with Steam. The installed extension requests an idle session over HTTPS with the enrolled server certificate, then sends authenticated heartbeats from the title screen and telemetry on supported maps. Another active session keeps its grant. Closing the game allows the idle grant to expire. Use `steam-start disable` with the game closed to turn this off.

At the title screen press **Ctrl+Shift+F9**, enter the project code, and click **Join by code**. After confirmation, close the picker and choose **Load Game** and the designated Black River slot. Drive the owned CK1500, park and allow the game to autosave before exiting. Repeat the same join on return. The installed helper checks the owner's inventory at entry, matches the actual chassis against the saved pickup, reads the map snapshot and commits matching autosave checkpoints. A parked truck whose saved pose matches Docker loads through SnowRunner's ordinary campaign loader.

To opt into automatic CK1500 identification, run `SnowRunnerClient.exe setup --choose-launch --enable-pickup` once with the game closed and a registered disposable Black River campaign. Enable Steam launch when prompted. The extension starts its package-pinned witness after an accepted project code assigns Black River at the title. Load the designated slot normally. Two fresh, matching chassis readings and an in-game save are required. The witness runs for up to four minutes and reads the campaign without changing it. A changed registration, unenrolled world, expired title selection or unverified campaign fails closed. An operator with an existing scoped development permit can supply `--pickup-permit PATH` in place of `--enable-pickup`.

**Choose a different server world from the title screen.** On an opted-in Steam launch, focus SnowRunner and press **Ctrl+Shift+F9**. Choose an available world in the window and click **Join world**. Close the window to keep your current world. The server must advertise title-screen world selection. The choice lasts for this launch. Load the local campaign for the assigned map separately.

**Join with a project-issued code.** In the same title-screen window, type the administrator's `SR-` code into **Project session code** and click **Join by code**. Wait for confirmation of the world assignment before closing the window. Your current enrollment must be eligible for that invitation. These codes belong to the experimental server and use the extension's title-screen window.

### Connect, play and return

**Connect.cmd** lists accessible worlds with their map and revision. Choose a world and leave the window open while you play. The manager selects or prepares a dedicated local campaign and launches SnowRunner through Steam. In the game, choose **Load Game** and the **slot number printed by Connect**. The retail game still requires this in-game selection. No conventional co-op invitation is involved.

On Black River, park the pickup outside in the designated slot and wait for a game autosave. Connect compares two recent native chassis readings with the saved body position and orientation. It registers a vehicle when exactly one saved body matches. If two pickups are adjacent, park farther apart and wait for another save. The optional `--truck <identity>` restricts which verified pickup can register. Upgrading from 0.2.0 archives the old local registration and requires a fresh match before a checkpoint can be restored. Multiple Steam accounts require `--remote <Steam-account/1465360/remote>`. New worlds use an empty slot 2–4. Filling a slot or switching servers never grants permission to overwrite existing campaigns.

The manager reads stable native map saves during play and at normal exit. For a registered CK1500 it uploads changed position and full orientation with the expected checkpoint revision. On the next connection it retrieves the latest checkpoint before launch, backs up the closed map and verifies the restored transform. Persistence follows the game's autosaves; an unsaved final movement can be lost in a crash. Live UDP pose updates and peer receipts continue between autosaves. Launching the game without the open manager does not supervise checkpoints.

A changed world, owner, vehicle binding, conflicting server revision, or campaign changed outside the witnessed session stops automated restoration. Backups remain under `%LOCALAPPDATA%\SnowRunnerDedicatedPOC\backups`. A pending upload is retried with its original expected revision. The manager distinguishes a real server restart from a session replaced by another PC and only renegotiates automatically after a verified restart.

```powershell
.\SnowRunnerClient.exe worlds --host "$serverName"
.\SnowRunnerClient.exe connect --world "$world"
```

To reuse an **already designated disposable** test slot that predates registration, inspect its **CompleteSave<slot minus one>.cfg** file and obtain its current SHA-256 with `Get-FileHash`. Supplying `connect --world <world> --remote <account/1465360/remote> --slot <2-4> --reserve-existing <campaign-sha256>` explicitly dedicates that slot to this player and world. A subsequent connection can write its registered truck's map. Use an empty slot for personal installations. The client verifies the selected map, server, enrollment and truck identity before a restore.

1. Close SnowRunner. Choose **Install or upgrade** and enter the Steam game's **Sources\Bin** folder (Steam → SnowRunner → Manage → Browse local files). Setup verifies the executable for Steam build **26218478** before installing the x64 ASI loader and project extension.
2. Have the server administrator enroll a separate player identity for this PC. Obtain the enrollment JSON and the server's public certificate through an authenticated channel. Choose **Configure**, enter the two paths, and keep the enrollment private. Manual setup also accepts the LAN hostname or IPv4 address, UDP and HTTPS ports, world, player ID and hidden enrollment key. The address must match a name or IP in the certificate.
3. Choose **Diagnose**. It checks the authenticated HTTPS service, world and most recent vehicle checkpoint. It also shows the latest local extension status when available.
4. Launch through Steam, or choose **Launch** for a compatibility and HTTPS check first. Once the retail game supplies a map name, the extension sends signed heartbeats. Drive a truck outside the garage on the designated map to transmit real position and heading. The dashboard refreshes independently. The client log records authenticated replies and telemetry acknowledgements.

The extension reports the runtime map, extension version, supported Steam build, active truck chassis position and yaw. With a compatible server and a verified saved truck, 0.2.2 also transmits the registered vehicle ID and the nine components of its orientation. The signed receiver records these in `native-state.json` as `peers[].vehicle` and `peers[].orientation`. Each consecutive group of three components is one local chassis axis expressed in world coordinates. Unregistered trucks and older clients still exchange position and yaw. Vehicle model is reported as unknown until a verified identifier is available. A valid game reading and a matching signed world reply are required to send truck telemetry. Returning to the menu stops truck samples, and exiting the game lets the server's session lease expire. The authenticated server retains its latest vehicle checkpoint.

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
