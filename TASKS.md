# Milestone 5A work queue

Active objective: move an independently identified CK1500 one metre from an authenticated server command and verify both trucks after settling, twice.

| Order | Work | Status |
|---|---|---|
| 1 | Exercise a stock relocation and check its execution path | Active. Inspect the running scene and exercise a stock action in the disposable environment. |
| 2 | Create an engine-managed movement event for a non-player truck | Pending. Check the shipped editor and its data schemas for an authorable event with a truck reference and transform. |
| 3 | Connect a server command to the game-owned event | Pending a working event. |
| 4 | Build a receiver with authentication, build and lifetime checks | Pending a validated dispatch path. |
| 5 | Repeat the one-metre test with independent readback and visual confirmation | Pending. Zero passes. |
| 6 | Play the Alaska recording through the working receiver | Pending 5A. |

The existing active unwinched truck and completed observations are documented in docs/native-vehicle-integration.md. The earlier read-only replay delivered all frames while the pickup drifted less than a millimetre. The inspector in tools/inspect_truck_scripts.py distinguishes the stock blueprint from the native movement declaration. Current implementation files also include client/replica_binding.py and client/world_link/script.cpp.

## Current run

- The original Summer session is open. Pre-reference readback gave player XYZ (86.07479, 31.77746, 14.10202) and replica XYZ (88.27217, 31.90202, 18.10928). The third truck was 36.536 m away.
- Exercised Tools → Garage. It opened a parts and customization panel around the stationary truck. The Functions menu had no Recover command. Close the panel before continuing. Mouse navigation worked. With the game focused the automated Esc and M inputs left it in the yard.
- Next game action: a physical Esc on the development PC to expose the pause menu. Use Load Game and the previously designated disposable campaign for the stock recovery reference. Establish an independent before and after reading around the relevant stock action. Garage customization does not count.
- The stock editor initially failed with Windows loader errors for d3dx9_43.dll and X3DAudio1_7.dll. Microsoft's signed June 2010 DirectX runtime installed successfully and the editor launched. Created a 48 m square terrain named level_sr_replica_yard using New Terrain, then created a CK1500 using the stock asset picker.
- Under the development account's Documents/My Games/SnowRunner/Media/prebuild/level_sr_replica_yard/data, 3_3/Truck.xml specifies the active CK1500 at (15, 20.07843, 16) and 2_3/Truck.xml the second CK1500 at (10, 20.07843, 16). Reloaded the editor document and observed both CK1500 labels and the active marker. Source IDs are yard_player and yard_replica. Persistence of those IDs in the packed level still needs verification.
- The shipped editor schema declares the node's inputs as truckRef and transfrom3dRef (spelling in the schema). The blueprint can belong to PropBlueprints. The ordinary zone property collection accepts ZonePropertyBase. The objective completion enum contains REWARD, DETACH, DESTROY and DO_NOTHING. The ordinary zone menu and completion enum have yet to supply an event that dispatches this node. Next map action: test zone-settings serialization and pack the two-truck map, checking entity IDs in the output before using the map in-game.
- Neither truck has received a one-metre server command. No acceptance run or Alaska playback has been credited.
