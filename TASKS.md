# Resume here

Launch the installed SnowRunner map editor with its own `BinEditor` directory as the working directory. Confirm the shader cache and textures load, then open the private `level_sr_stock_yard.xml` and select Zone Settings from the map toolbar. Serialize the replica truck delivery and restart zone, compare the output with the failed hand-authored fixture, and verify a private staged package before a retail test. See [blueprint authoring](docs/blueprint-authoring.md). No additional driver recording is needed for this step.

Production runs server revision `cd47872` and publishes client 0.2.1. Client 0.2.2 is staged locally. Its native loopback transport test passed; run the complete packaged installation smoke test when the development game can be closed. Keep the stable release available through that acceptance.

# Playable alpha queue

1. The licensed development PC passed world selection, slot load and vehicle registration on Black River. Both clients joined expedition on Black River. The development receiver captured the complete 145.20 m drive and 149.29-degree turn. Keep this receiver connected; use the privately retained drive for replay. Validate the 0.2.1 truck association on a fresh autosave before restoring.
2. Capture a supported CK1500, drive, park, disconnect, restart Docker, then reconnect. Compare native saved identity, position and full orientation after reloading. Verify a stale client cannot replace the recovered checkpoint.
3. Test two independently enrolled retail clients in that same world and map. Require successive fresh peer samples on both clients and changing coordinates for each driven truck.
4. Route one metre of motion into an actual replica through a validated game-owned operation. Use independent position readback and verify the local truck stays stationary. Then reverse roles in live driving tests.
5. Synchronize the day/night clock across connected players. Start the two disposable campaigns at different local hours, join the same server world, and compare the in-game map clocks through a day/night transition and after reconnect. Record the observed clock difference on both PCs. Vehicle replication remains the current priority.

## Preserved Milestone 5A queue

Active objectives: verify unattended transitions in retail SnowRunner and move an independently identified CK1500 one metre from an authenticated server command, verifying both trucks after settling twice.

| Order | Work | Status |
|---|---|---|
| 1 | Exercise a stock relocation and check its execution path | Garage recovery observed. The original chassis binding became invalid. The underlying move call remains unknown. |
| 2 | Create an engine-managed movement event for a non-player truck | The locator-only yard loads from slot 3. The handwritten objective prevents all four cards from populating. Open the stock Zone Settings editor on the private copy, create the named Truck Delivery stage there, save it, and compare its serialized objective and zone settings. |
| 3 | Connect a server command to the game-owned event | Absolute +X command tested over authenticated loopback HTTPS. Game-owned execution pending. |
| 4 | Build a receiver with authentication, build and lifetime checks | Authenticated command delivered to the receiver bound to the running yard. Target X advanced from −3657 to −2657 mm. Duplicate delivery was suppressed. Physics dispatch is still pending. |
| 5 | Repeat the one-metre test with independent readback and visual confirmation | Pending. Zero passes. |
| 6 | Play the Alaska recording through the working receiver | Pending 5A. |
| Parallel | Unattended game navigation | Eight transitions observed across the garage and custom yard. Outdoor map access still needs a working method. Test an alternate in-game binding when the editor releases the desktop. |

The existing active unwinched truck and completed observations are documented in docs/native-vehicle-integration.md. The earlier read-only replay delivered all frames while the pickup drifted less than a millimetre. The inspector in tools/inspect_truck_scripts.py distinguishes the stock blueprint from the native movement declaration. Current implementation files also include client/replica_binding.py and client/world_link/script.cpp.

## Earlier experiments, in chronological order

- The original Summer session is open. Pre-reference readback gave player XYZ (86.07479, 31.77746, 14.10202) and replica XYZ (88.27217, 31.90202, 18.10928). The third truck was 36.536 m away.
- Exercised Tools → Garage. It opened a parts and customization panel around the stationary truck. The Functions menu had no Recover command. Close the panel before continuing. Mouse navigation worked. With the game focused the automated Esc and M inputs left it in the yard.
- Next game action: a physical Esc on the development PC to expose the pause menu. Use Load Game and the previously designated disposable campaign for the stock recovery reference. Establish an independent before and after reading around the relevant stock action. Garage customization does not count.
- The stock editor initially failed with Windows loader errors for d3dx9_43.dll and X3DAudio1_7.dll. Microsoft's signed June 2010 DirectX runtime installed successfully and the editor launched. Created a 48 m square terrain named level_sr_replica_yard using New Terrain, then created a CK1500 using the stock asset picker.
- Under the development account's Documents/My Games/SnowRunner/Media/prebuild/level_sr_replica_yard/data, 3_3/Truck.xml specifies the active CK1500 at (15, 20.07843, 16) and 2_3/Truck.xml the second CK1500 at (10, 20.07843, 16). Reloaded the editor document and observed both CK1500 labels and the active marker. Source IDs are yard_player and yard_replica. Persistence of those IDs in the packed level still needs verification.
- The shipped editor schema declares the node's inputs as truckRef and transfrom3dRef (spelling in the schema). The blueprint can belong to PropBlueprints. The ordinary zone property collection accepts ZonePropertyBase. The objective completion enum contains REWARD, DETACH, DESTROY and DO_NOTHING. The ordinary zone menu and completion enum have yet to supply an event that dispatches this node. Next map action: test zone-settings serialization and pack the two-truck map, checking entity IDs in the output before using the map in-game.
- Neither truck has received a one-metre server command. No acceptance run or Alaska playback has been credited.

### Garage recovery and local PC map pack

- The disposable Black River CK1500 was stationary at (-797.91382, 40.21041, -774.62036) before recovery. A 10 Hz observer checking the original chassis binding reported released, and the game displayed the CK1500 inside the garage. Which binding changed and whether the engine called ForceMoveTruckTo remain unknown.
- Packed level_sr_replica_yard through the editor's PC-only command. The editor skipped an invalid material layout mask in block 0_0. In the generated PAK, the compiled [scene]/data_for_ssl.bin contains two chevrolet_ck1500 names and exactly one each of yard_player and yard_replica. The ZIP contains the map PAK. Zone Settings launched and the initial zone_settings.json has an empty zoneDesc collection.
- Next runtime check is loading the local package via Custom Scenarios on the development PC. Check both entity positions before testing a map-authored movement event. The campaign truck was left in the garage. Acceptance passes: 0.

- The original local scenario loaded in empty slot 3. The trucks overlapped visually. Live survey measured player (10.282, 21.091, 9.969) and separate (10.016, 20.727, 9.995), 0.452 m apart. Excluded the run before command dispatch. Created a separate level_sr_center_yard editor source with active X=4, replica X=-4, both Z=1. Pack this source, then open the scenario in an empty slot and survey again. The editor did not respond while Zone Settings remained open. No new acceptance passes.
- Centred yard packed and independently checked in the PAK. The corrected scenario is selected in the retail client. All four slots are occupied. Slot 3 contains the overlapping-truck test created in this run. Await overwrite permission for slot 3, then verify chassis separation and clearance in the running scene.
- Slot 3 overwrite authorized and completed. The corrected yard passed the stationary baseline on two surveys at 8.007 m. For the next movement attempt, obtain a public actor-property binding or simulation callback that accepts a verified vehicle handle. Declared zone/objective member paths do not reach the transform node. Keep the live yard available. Server move passes remain zero.

### Active unattended interaction and movement workstreams

- The development-only input toolkit lives in tools/game_automation. Build its helper with python tools/game_automation/build_ocr.py. Run its offline guard tests and then exercise each route against the licensed retail client. The map and campaign already exist in slots 3 and 2 respectively; enter only through Load Game.
- Once the centred yard is active, run client/replica_binding.py with --reader-dir pointing at the local reader checkout and --watch-yard -3.6566 20.7091 1 --seconds 10. It exits 1 if the physical result fails. A four-second negative control returned 80 samples with zero displacement on both chassis.
- The server and receiver handoff is documented in docs/yard-move.md. Isolated HTTPS delivery and duplicate suppression passed. Invoke the game-side consumer only when an engine-owned action can be reached and the live binding revalidated immediately before application.
- Next authoring experiment: pack level_sr_descriptor_probe with the stock editor PC-only button and run tools/inspect_descriptor_probe.py against the local Media directory. See docs/blueprint-authoring.md for the inert descriptors and named controls. This test has no save slot requirement.
- Completed the isolated descriptor pack. All 23 packaged members were inspected. Both truck IDs were present; neither descriptor nor plain-text control was included.
- Prepare the public truck-delivery restart experiment in the centred yard package. Back up its authored mod sources and PAK, update those mod assets only, and load existing slot 3 via Load Game. Verify the contract appears. Arm the independent observer before a stock restart; require continuous binding through the restart and at least two seconds in the resumed driving simulation. A new chassis at the target, a paused clock, or expiring a command during a menu transition cannot establish a passing movement test.
- Unattended retail acceptance: all eight requested transitions were observed across the baseline yard and Black River garage. Garage pause/map used visible buttons. Original yard had no such footer controls. Slot 3 restored 8.020 m truck separation on the latest load. Continue field-specific controls before marking outdoor game interaction reliable.
- The first rebuilt contract PAK froze the four save-card previews. Restoring the untouched stock yard restored all four immediately. A copied slot 3 parsed and its compressed map validated. Diagnosed the archive writer normalizing raw filename separators and dropping the editor's final zero alignment. Corrected writer's no-op rebuild exactly matched all 10,043,392 stock bytes.
- Next executable action: after orderly game exit, hash-check the stock PAK and install the corrected aligned full-contract PAK from staging. Launch through Steam and enter Load Game, compare the catalog and select existing slot 3. If catalog still fails, compare aligned locators-only package; if it succeeds, inspect Contracts and ModMapError, then test the reference under continuous chassis observation. Preserve campaign files throughout.
- Session handoff: Computer Use reported a physical Escape stop during the optional OSK trial. The real game was last seen running the original centred yard. No OSK key delivery or stock contract restart was observed. All eight requested menu transitions are documented in tools/game_automation/README.md. Fourteen guard tests pass. Next action when managed desktop control is available is an ordinary game exit followed by the aligned full-contract package swap described above. No drive or manual menu navigation is requested.
