# Native vehicle integration on Windows

## Stock placement in a running simulation

On build 26218478 the Summer Proving Grounds catalog showed the player CK1500 and the Azov. Selecting Chevrolet CK1500 under Available produced the translucent placement preview. Independent surveys before and during the preview returned the same two chassis. After Add, the catalog displayed a third entry and the truck appeared on the ground. The read-only physics graph observer first saw a separate nonplayer truck and chassis registered in the same world 208 ms after the operator's input. The sampled player position remained fixed and both original chassis survived. These are observations of ordinary stock creation. The sampling interval and input timestamp bound the observation time, rather than the duration of the engine routine.

Saber documents that Add creates the previewed truck and that selecting an entry in Spawned Trucks switches player control. The development operator left the original truck selected. The observed Tools and Create panels offered creation and removal, with no control to reposition a separately selected nonplayer. [Saber’s Proving Grounds creation procedure](https://expeditions-guides.saber.games/truck_modding/getting_started/sample_mod_by_the_game/spawning_mod_vehicle/)

## Independent CK1500 activation

On product version 1.907887.SNOW_DLC_19, start Summer Proving Grounds from the Mod Browser. Leave the starting CK1500 parked with the handbrake on. Under Tools → Create, select Chevrolet CK1500, click clear ground to the left and slightly ahead of the player, then select Add and Done. This run produced pickup number 2 alongside player pickup number 0. The Azov remained in the yard. Neither pickup needed a cable or driving input.

Run `client/replica_binding.py --reader-dir <local-reader-directory> --survey` to find the local chassis and its neighbours. Then use `--point X Y Z --radius 0.25` on the nearby pickup to check its listener registration independently. Supply the current run's coordinates.

| Truck | Chassis position in metres (X, Y, Z) | Distance from player | Action belongs to a physics world |
|---|---|---:|---|
| Player CK1500 | 86.07479, 31.77746, 14.10202 | 0 | Yes |
| Added CK1500 | 88.27217, 31.90202, 18.10928 | 4.572 m | Yes |
| Other parked truck | 113.29383, 32.57316, -10.25782 | 36.536 m | No |

The added pickup's chassis X basis was (0.99865, -0.03174, 0.04101). The subsequent bounded lookup found exactly one non-player truck and confirmed its listener in the world's registration table. This establishes an independently active test target at this placement. A general activation radius remains unknown.

## Routes to applying a command

- **Retail remote vehicles.** Retail co-op moves a complete vehicle and the recorded Alaska run identifies a separate physical truck. The project has verified a listener that observes completed simulation steps. A callable game operation for submitting an authoritative pose to that truck remains unidentified.
- **SnowLoader.** The installed revision is 35151eb63c4fff2e4ad021e7afb734f13931f78b. Its presentation callback is suitable for displaying status. An extension still needs an engine-supported simulation entry point with a valid vehicle lifetime and a way to update the whole assembly. The development observer uses the local minimap reader at d0b6e0220d24a23f030b87b579ed9e540e3168ca. License grants for redistribution of these checkouts remain unverified. This experiment adds no third-party code or binary to the repository.
- **Mod tools.** The in-game Create tool successfully created the second CK1500. Saber's editor position and rotation fields configure map placement. The documented powered constraints operate on addons and trailers. None of these inspected controls exposes a live pose command for an existing independent truck. [Map vehicle fields](https://expeditions-guides.saber.games/map_modding/creating_a_map/trucks/adding_trucks/) · [Powered constraints](https://expeditions-guides.saber.games/truck_modding/additional_info_on_trucks/powered_constraints/powered_constraints_overview/)

## Remaining acceptance test

With both pickups parked and the target registered, record both initial chassis poses. Submit a one-metre target through the standalone server once a game-side movement interface is available. Verify the same target moves visibly, measure both poses after settling and check that the player stayed still. This run ended at registration verification.

## Retail script investigation on build 26218478

Run `python tools/inspect_truck_scripts.py "<game>/preload/paks/client/initial.pak"`. The inspector reads the S3DB directory and the length-delimited metadata in each SSLB module. It checks module boundaries and distinguishes a symbol import, a method with script instructions and a declaration with no script instructions. It prints metadata without extracting game assets. Each of the three variants contains 2,284 modules.

| Hypothesis | Bounded check | Result |
|---|---|---|
| A stock script can target an independent vehicle. | Compare the imports and input members of both truck teleport blueprint nodes in the release bundle. | The general node has a truck reference and a transform reference and imports the four-argument native declaration `ForceMoveTruckTo(truck, transform, forceGrounded, alignTrailer)`. The current-truck node additionally imports a player-truck accessor. The separate-target operation exists at the script boundary. |
| The current Proving Grounds menu can dispatch this node. | Inspect the mode and menu controller method records, the scene data, and the asset catalog. | Neither controller contains a named reference to the transform node or the movement operation. The Summer map's catalog lists the node, as do Winter and Black River. The Summer scene's script data has no literal reference to the node. Numeric or indirect references remain possible. A callable instance with bound inputs in the running scene remains unverified. |
| Retail replication accepts a world pose through the apparent chassis-transform setter. | Compare the network entity's script callback, controller declarations, and native deserialization diagnostics. | The entity stores a chassis-to-truck transform and ownership information. The callback has a script body while the controller setter has a declaration only. Native diagnostics separately deserialize the first physical frame in scene coordinates and subsequent frames in local coordinates. Equating the controller setter with an absolute chassis teleport would be an unsupported assumption. |
| The Alaska recording can establish the owning thread and when the move is safe. | Inspect the original CSV header and distinct timestamps and component IDs. | The capture contains 4,209 timestamps and 50 component IDs, with XYZ coordinates. Thread, instruction, entity ownership and dispatch events were never recorded. The file remains suitable for motion playback. |
| A sibling game's script can supply the missing callback. | Inspect the MudRunner implementation of `ProcessTruck` in vAzhureRacingHub and the local game's script archives. | The MudRunner Lua callback computes telemetry and writes it to a file. SnowRunner's retail script operation is bound through SSL. A compatible incoming command callback was not present in that implementation. No code incorporated. [Inspected Lua source, GPL-3.0](https://github.com/vazhure/vAzhureRacingHub/blob/7139a1f7587e6847a66690c6322fa317688e53fc/MudRunner/lua/truck.lua) |

The specific missing integration is dispatch onto a valid game-owned script or simulation context with a live target reference. A script declaration identifies the game's argument names. It does not establish a Windows calling convention, a valid instance in the current scene, thread ownership, or whether the operation preserves velocity and contacts. The one-metre movement test has yet to run.

## CK1500 co-op physics controls

**Static experiment on the licensed installation.** Run `python tools/inspect_vehicle_netsync.py "<SnowRunner installation>"`. It opens the truck classes directly under the base and DLC `classes/trucks` directories in `initial.pak` and reads the publisher's loose scout example. All 120 stock truck documents parsed. The 113 explicit physics-model `NetSync` elements used a single attribute, `Legacy`. All 275 explicitly synchronized body records used `pv`. The counts cover literal definitions in these classes. The experiment does not expand templates, include addon subdirectories or enumerate executable features.

The stock CK1500 disables legacy synchronization and explicitly enables position and velocity for two of its six declared bodies, the root and `BoneBack_cdt`. The sample mod independently uses the same root setting plus `BoneCabin_cdt`. Saber documents these fields as selection of the physics bodies that co-op synchronizes. The inspected settings supply no peer, endpoint, vehicle creation call or callback into which a standalone receiver can submit a pose. The available CK1500 declarations therefore do not implement a standalone actor bridge. [Saber truck class guide](https://expeditions-guides.saber.games/truck_modding/getting_started/simple_truck_mod_from_scratch/step_5_creating_xml_file_of_truck_class/) · [Saber physics body reference](https://expeditions-guides.saber.games/truck_modding/tags_and_attributes_of_trucks/truck/physicsmodel/body/)

## Which retail functions actually reference the move operation?

**Static inspection, build 26218478.** Run `python tools/inspect_truck_dispatch.py "<game>/preload/paks/client/initial.pak"`. The inspector joins the global import record for `ForceMoveTruckTo` to a four-argument dispatch instruction sequence inside individual method bodies. Both the current-truck teleport and the separate-target transform blueprint provide positive controls. Resolving the import within each module avoids confusing unrelated member calls that use the same numeric slot.

| Installed bundle | Matching methods | Matching sites |
|---|---:|---:|
| Release | 14 | 15 |
| Profile | 16 | 17 |
| Debug | 18 | 19 |

The release network truck has one matching site, inside `OnTruckReviveAndReInit(truckDesc, forceGrounded, truckTransform, levelName_, ownerPeerId_)`. The general blueprint has one in `Start`. Creation, gateway and recovery code also use this operation. The cursor teleport method has a matching site only in the profile and debug bundles. The counts cover direct calls with this encoding. Native executable calls, dynamic dispatch and alternate encodings fall outside the search.

The network truck result ties a specific lifecycle operation to the movement primitive. Its descriptor, level and owner arguments would all need valid game state. No observed execution establishes this callback as the source of per-frame motion or shows it preserves a registered actor across reinitialization. The Alaska recording contains positions with anonymous component IDs and cannot resolve callback execution. Before using this path, observe the stock revive event in a private session and use the existing chassis watcher to determine whether the original binding survives. Continuous motion still needs evidence from the simulation update path. No standalone vehicle movement was observed in this experiment.

**Native frame investigation.** Run `python tools/inspect_physics_frames.py "<game>/Sources/Bin/SnowRunner.exe"` with Capstone 5.0.6 and pefile 2024.8.26. SHA-256 for the tested executable was `d46623b23808d19a40f7ebeec15332d11f97317637ec4d4e072a501bc78a77c8`. Four unique diagnostics distinguished serialization and deserialization of the first scene-space frame and subsequent local-space frames. The on-disk code section measured approximately 8.0 bits of entropy per byte. The search found zero instruction-aligned RIP-relative LEA references to the beginnings of those four strings within Windows unwind ranges. This specific search does not identify the simulation consumer, interpolator or entity lifetime. The test read the installed file without running the target.

**Retail reference.** Once a licensed co-op reference is available, follow one CK1500 through guest spawn, a turn and a change of truck. Track its root and rear separately, check their relation to the parked local chassis, and record the old and new target lifetimes. The existing Alaska recording contains anonymous component IDs and cannot identify either named body on its own. Evidence of a supported registration and simulation dispatch is still required before trying a standalone movement command.

## Retail remote truck creation and removal

**Static inspection of build 26218478.** Run `python tools/inspect_remote_truck.py "<game>/preload/paks/client/initial.pak"`. This checks class records, declaring receiver types and method-level dispatch instructions. All three retail script variants passed the same 22 call-edge checks and the tracking argument check. These checks establish branches present in the shipped implementation. Runtime branch selection, thread affinity and object lifetime require separate observation.

| Stage | Verified in the compiled script |
|---|---|
| Replicated description arrives | `NetTruckEntity.OnReplicated` calls the data-completeness check. Its branches include validating constant fields, finishing replication, and handling missing data. |
| Level membership | `FinishReplication` calls `MrNetEntityManager.AddNetEntityToLevelPool`. The manager checks region loading and can dispatch to `LoadEntity`. This method has separate typed branches for network trucks and network physics entities. |
| Physical truck creation | `NetTruckEntity.Load` has separate calls to `TrucksManager.CreateTruck` and `CreateTruckFromLevelData`, then possible calls to entity initialization and tracking. The entity initializer accepts the truck, descriptor and `usePositionFromNet`. Its native controller initializer accepts the truck and a replica flag. |
| Remote tracking | `TruckTrackingController.UpdateTrackingState` computes `IsRemotelyTracked()` and passes the result to `netTruck.controller.SetAsRemotelyControlled(on)`. This switch takes a Boolean. The separate transform callback saves its argument as `chassisToTruckTransform` and forwards it to the controller setter. No validated world-space input or interpolation callback follows from either signature. |
| Ownership and removal | Ownership lookup uses the game truck GUID and calls `TruckOwnershipSyncObject.RequestOwnershipFromMaster`. Unloading has paths to record controller state, terminate the controller, and destroy the truck via its manager. |

**Token-independent blueprint experiment.** In each of the 2,284-module variants, the exact `TriggerBlueprintEvent` symbol occurs in the custom event node and the blueprint library. The node obtains its own blueprint, then dispatches the event name on that object. The library initializes blueprints with an owning object and exposes handler registration. An independent client would need a live actor with the correct registered handler and a validated way to deliver the event to that actor. The local map pack test omitted the test descriptor. Black River's existing named CK1500 delivery target belongs to a mission. Neither experiment establishes a callable handler for that truck. The editor can place a named truck in a map and the Proving Grounds UI can create one there. Both are valid game-owned creation controls. [Map authoring experiment](blueprint-authoring.md) · [Editor truck placement](https://expeditions-guides.saber.games/map_modding/creating_a_map/trucks/adding_trucks/) · [Proving Grounds vehicle creation](https://expeditions-guides.saber.games/truck_modding/getting_started/sample_mod_by_the_game/spawning_mod_vehicle/)

The native lifecycle can manage a complete truck. The missing link for the playable POC is turning an authenticated Docker entity into a game-owned entity in the current level. The retail path expects its own level pool, identity and tracking state. The token-independent path requires a bound scene node and trigger. Neither path has yet accepted a Docker command in the running Black River scene. The next acceptance trial needs an instance identified before and after one server-side entity creation or movement event, independent chassis readback and a visible in-game result.

## Token-independent Black River factory control

**Stock campaign data and compiled script, build 26218478.** Run `python tools/inspect_level_truck_factory.py "<game>" "<editor Media directory>"`. The verifier checks all three script variants and compares the translations of four compiled CK1500 placements against the source XML in two existing editor yards. It also checks the basis and homogeneous component of each placement before reading Black River.

| Black River CK1500 | Stock scene position in metres (X, Y, Z) | Identity evidence |
|---|---|---|
| Unnamed placement | -801.447, 39.658, -774.783 | A CK1500 placement with an empty editor ID. |
| `FARMER_TRUCK_02` | -164.622, 27.830, -627.435 | The Drowned Trucks task names this instance and specifies destruction on stage completion. |

These positions describe the authored scene. Saves, simulation, mission progress and the player's chosen vehicle can change which actors exist and where they are.

`ObjectiveTruckResolver.Cache` obtains level and truck information from the level data cache. `TryGetTruckPlacement` can look up a current truck by editor UID through the truck manager. On a task restart, the stock handler calls `ReviveTrucksForObjective`, which calls the resolver for that truck's level data and asks the game session to revive the truck. The session has separate normal and co-op finish paths. The normal path calls `TrucksManager.CreateTruckFromLevelData`, whose body calls `AddTruck`. The normal finish path also has a call to `DestroyObjectiveTruck`. This establishes an existing game-owned caller outside retail network replication. Restarting a mission could replace its original actor and change the player's task. The experiment did not restart the mission. Reusing this factory independently still needs a valid session, a level descriptor and a supported dispatch from the extension. A lookup by editor UID alone would not establish Docker ownership.

**Native diagnostic check.** The existing Ghidra 12.2 project confirmed two strings in the installed executable concerning the remote-control setter. One explicitly rejects the current truck. The read-only project contained no incoming reference records for either string, so it supplied no callable native implementation or calling convention. The compiled script checks above independently resolve the ordinary game-side factory caller.

## Game-owned creation request

**Static experiment on build 26218478.** Run `python tools/inspect_truck_create_event.py "<game>/preload/paks/client/initial.pak" --yard "<editor Media>/Mods/level_sr_center_yard.pak"`. All three installed script variants passed. This resolves the event ID from each method's constant table, the bound subscriber from the manager's class table, the moved object from the factory result, and the transform from the handler argument.

* During initialization the truck manager subscribes its own `HandleOnCreateRequest(truckDesc, truckTransform)` to `Game.OnTruckCreateRequest`. Termination unregisters the same event. Both operations obtain the engine through its stock accessor.
* The handler checks the descriptor and requests `CreateTruck(truckDesc, null)`. When the result and requested transform are present, it sends the result and transform to `ForceMoveTruckTo`. It then passes that same truck to `AddTruck`. Those are the handler's only three call instructions. This places the actual new truck before manager registration. No scheduler submission appears inside the subscriber. The event publisher determines the thread and may have deferred work upstream.
* The Proving Grounds controller enables its native UI through `Game.EnablePolygonMenu()`. Its compiled class handles garage, visibility and menu state. The earlier visible Proving Grounds Add action created a truck, but these observations do not establish that this particular button published `OnTruckCreateRequest`. The button-to-publisher edge and its execution thread remain unverified.
* The installed test yard contained both named CK1500s and had zero tasks, contracts, contests or objective external records. The source draft restart contract therefore provides no trigger in this package. The event subscriber accepts game-owned descriptor and transform objects. No extension-facing publisher or lifetime contract for constructing those objects was verified.

## Can the restart or gateway move the original parked chassis?

The factory verifier above also checks both movement call sites. In the ordinary objective restart path, `FinishRevive` calls `DestroyObjectiveTruck` before requesting a truck from `CreateTruckFromLevelData`. The movement call receives that factory result and the supplied destination transform. A yard locator such as `yard_restart_a` can select a restart destination. The script gives no guarantee that the original actor survives, and it explicitly uses the factory result as the move target.

The same-map gateway can move a truck from its existing transition list. The loaded-truck record indexes that list to obtain a `Truck`. The gateway passes this object and the transition record's world transform to `ForceMoveTruckTo`. However, the ordinary request takes only `zoneName`. The loader retrieves the player's current truck, inserts it in the output transition list, and inspects the current truck's trailer and winch connections. This verified request supplies no input for excluding the player's truck and selecting an independent parked truck. The other gateway caller processes inter-level state and can create trucks when starting the new level. All three installed script variants passed these object-flow checks. No restart or gateway transition was issued during the test.
## Retail truck placement and calibration

On Steam build 26218478, `tools/inspect_truck_pose_paths.py <initial.pak>` matched the object and argument flow in all three compiled script variants. These results describe static call paths. No independent truck was spawned or moved in this experiment.

1. Two game-session methods, `FinishReviveInCoop` and `AddSavedTrucksToNetEntityManager`, call `MrNetDebugClient.MakeTruckDescAsShared`. The method constructs a network entity from a truck descriptor, transform, level and phantom-setting flag, then supplies the same entity to the current replication object's spawn policy. Its native `AddEntity` declaration takes the entity, desired entity type, shared flag and exclusive flag. `InitWithDescAndTransform` places the descriptor in `desc`, the supplied net ID in `ownerPeerId` and the transform in `transformRef`.
2. In `NetTruckEntity.Load`, the result of either truck factory enters the same local truck variable. Along different branches the pose variable receives `transformRef` or `controller.GetTransformValue()`. The non-null pose and that specific truck reach `ForceMoveTruckKeepingWheelsHeight(truck, transform)`. The only other two-argument global invocation of this operation in the scanned bundle occurs in `GatewayLogic`. This establishes an absolute placement operation driven by engine-owned truck and transform objects.
3. The chassis callback serves a different purpose. Initialization inverts the live chassis world transform, combines it with the live truck world transform, stores the result in `chassisToTruckTransform` and passes it to the truck controller. `OnChassisToTruckTransformUpdated` stores and forwards the same incoming relative transform. A scene-space server pose is unsuitable for this callback.

The checked retail operation takes a real engine truck reference. The loader's public `OnTick` on the inspected revision is called through `HookedPresent → TickScripts → OnTick`. No current replication spawn-policy object or simulation-owned setter is supplied by that callback. The outstanding integration requirement is a game-owned dispatcher with the correct live entity and lifecycle, followed by a visible displacement and independent readback. These static paths have no verified progression into ongoing independent physics synchronization.
## Borrowed Black River actor experiment

Configure a separate build of `client/poc` with `-DTEST_PREPLACED_REPLICA=ON`. Use the matching 0.2.8 witness-helper hash when running the game candidate. Build Release and run `ctest --test-dir <build-directory> -C Release --output-on-failure`. This option defaults off. The independent Windows fixture runs the actual native lookup against a graph allocated inside the test process.

The operator test uses the scoped code-lab verifier's `--preplaced-reader` option. For an active, parked pair in the existing designated Black River slot it checks the save model and identity against each live chassis position and orientation, checks the separate action's listener registration, and provides a per-session permit for the exact remote entity. The extension walks the local physics world's own listener list and checks the truck, action, chassis and listener references in both directions. It requires a unique candidate within 25 cm whose orientation matches the incoming full-pose sample. The extension holds the borrowed reference only while the authenticated peer and the actor graph remain valid. On disconnect it releases its own association. The underlying vehicle continues to belong to the game. This experiment contains no physics setter.
