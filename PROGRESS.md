# Development handoff

Milestone 0 complete, Milestone 1 under investigation. Baseline tag: milestone-0-baseline. Starting revision fd2ce9a. The installed Steam client was launched and Start Co-op reached save selection. Both networking libraries were loaded. The validator passed, all five existing unit tests passed, and the live session observer returned aggregate socket counts. Static reference search returned no matches even for the lobby control string.

Read docs/environment.md and docs/session-lifecycle.md to repeat the test. The baseline commit c53536b and its tag were verified on GitHub. A private four-slot Black River reference host loaded from a fresh slot 1 New Game + save. Manage Party showed one host and three empty slots. Menu and pre-guest socket samples are in docs/session-lifecycle.md. Next: invite the second licensed Steam client, verify the guest reaches Black River, and capture both sides before moving a truck or disconnecting. Host authority, authenticated independent discovery, save restoration and server-side physics remain open. No network server implementation has passed a real-client test.

Private reference guest join verified on the host roster with a ZiKZ 5368. The joined-state save snapshot parsed successfully. Next capture a controlled parking location while the guest remains connected, then observe what happens to that vehicle on disconnect and reconnect.

The parked guest truck was visible on both maps. A validated pre-disconnect save copy is local. Next observe the host map immediately after guest exit and before reconnect.

Guest exit observed. The guest-supplied ZiKZ disappeared from the host map and vehicle list. The sampled host campaign and decoded level matched the parked snapshot. Next check the same session after guest reconnect, before the guest deploys a vehicle.

Reconnect checked before deployment. Guest reported the ZiKZ in storage and the host map still showed the shed empty. Next compare the first outdoor position and fuel after redeployment with the original 98% observation.

Redeployment completed the reference guest truck cycle. Both clients showed 100% beside the garage after deployment. Pre-exit fuel was 98% by the shed. The point of refueling and instance identity remain open. Next session-lifecycle experiment: observe what the connected guest sees when the reference host exits.

Orderly host-exit reference test complete. Both clients showed Session Complete. Native connectivity investigation now has an executable import inventory and a specific target: observe whether Steam game-server initialization occurs during startup or private host creation. Independent discovery and application data exchange remain unverified.

Live instrumentation recorded zero entries to the four named Steam game-server exports through private host creation. A separate CPU-only process created an invite-only Steam lobby under the licensed app ID with SnowRunner closed. First stock guest invitation pending. See docs/steam-lobby-experiments.md for counts and reproduction. Milestone 2 remains open.

First stock guest invitation delivered and clicked. The probe observed one member through the post-click check and the guest did not enter a world. Next compare a retail private invite with the observable PC as guest. Stock-client compatibility remains open.

The reversed retail control reached the North Port garage from a Steam chat invite. The receiving Steam client recorded a joinlobby URL at acceptance. Next compare the public lobby data exposed by a retail host with the independent lobby before repeating the stock-client test.

The new Steam metadata reader measured zero fields, four slots and no Steam game-server association on a fresh probe lobby. Steam reported the previous Alaska invite's lobby unavailable. The retail field comparison requires a live retail lobby.

Live retail metadata comparison complete. Retail North Port and the independent probe matched on enumerable lobby fields (zero), member limit (four) and Steam game-server association (absent). A seeded field passed a positive control. The inviter had a separate cached rich-presence key named hydraUID. Whether it participates in joining remains open.

Milestone 3 completed independently of the connectivity work. The SQLite world process passed clean restart and acknowledged-write recovery after forced termination. A second process recovered the full garage truck descriptor from the parked Black River reference snapshot. Two-writer revision checks and rejection of invalid ownership passed. The retail client still needs a gameplay transport to this process. Milestone 2 remains the next integration gate.

Milestone 2 stock P2P test: the invited guest displayed the explicit join failure. No remote lobby or legacy P2P event was recorded before the host was stopped. The level-session fallback now has an independent loopback server and a Windows SnowLoader SDK client implementation. The protocol passed a synthetic challenge/level/ack test. Actual plugin loading and live game data remain unverified. See docs/level-session.md.

Milestone 2 connectivity acceptance passed on the extension path. A live retail Steam client reported its title level and Black River level to the separate Python service. After a server restart, the Black River garage displayed the new server acknowledgement. All nine automated tests passed. See docs/level-session.md for the tested client installation, startup crash and timing adjustment. Next gate: authenticated remote client and server-directed game state. The stock client still fails the private probe invitation.
## Two-PC extension test

The second PC's retail client with the guest extension reported `level_main_menu_us19` over authenticated UDP. With the client still at the menu, the operator changed the persistent world's target hour from 23 to 7. The guest polled again at server revision 5 and the player confirmed seeing the new hour and revision in SnowRunner's overlay. This establishes a remote round trip through the actual client. Native clock readback and a server-owned playable map remain open.

In a separate development-PC test, the settings download succeeded and staging created a fourth-slot campaign with Black River and hour 23. The retail Load Game screen still displayed an empty fourth slot. The local Steam remote cache listed only the original campaign file. The cause remains unverified.

## Remote native clock and watchtower checkpoints

The guest loaded a retail-created disposable Black River slot with the server hour set to 23. The guest's native map showed Evening 23:09. This was a load-time change. The graphical client ran the simulation.

The guest activated Black River tower US_01_01_W3, saved, and reported the new tower identifier. The independent HTTPS service returned that tower at revision 7 to the development client. The receiver had W3 false before import. It merged the flag, loaded the campaign in retail SnowRunner and retained W3 true with an advanced native save timestamp after autosaving. Fog-of-war and mission completion are separate acceptance checks. Live entity replication and server-owned simulation remain open.

## Vehicle position experiment

The disposable development Black River map contains two distinct CK1500 descriptors with instance identifiers. A read-only comparison found 34 candidate transform matrices in bounded windows following those descriptors. Running both phases of the packaged tool on the same map returned zero displacement for every matched matrix. The candidates still need validation against a controlled drive. The tool keeps its baseline local and reads the guest map from the reserved slot.

The guest drive distinguished the moving CK1500 from the stationary instance. On the separate development campaign the host stored a target four metres farther along the X axis. The checkpoint client restored it in slot 2. Retail SnowRunner displayed the displaced truck, rewrote the map during play, and saved the tracked frame 0.161 metres from the server target. This implements load-time position restoration. The test preserves the current orientation and has not established live vehicle simulation. The next check restores the guest's pre-drive position from its own authenticated reservation.

The remote CK1500 returned to the Black River watchtower observation zone after the guest loaded slot 3. The pre-apply backup measured 144.42 metres from the reserved position. The prepared map measured 0.00 metres from the target and matched the reconstructed checkpoint byte for byte. The player confirmed the landmark and supplied an in-game image showing the truck beside the tower with Launch Observation available. Following a checkpoint-service restart, an authenticated guest readback on the host returned the same instance, anchor and XYZ at revision 9. No post-restart guest reconnect or live relocation was tested in this run.

The development client tested a server target with a 90-degree heading change at its existing position. The prepared map read back within 0.03 degrees. Retail SnowRunner loaded the CK1500 facing the lit shelter across the road and wrote a fresh native map. That map measured 0.11 metres and 7.72 degrees of full 3D attitude error. The horizontal projections of the two truck axes were within 0.35 degrees of target. The full-pose endpoint keeps a separate immutable reservation for each test player. The remote drive-away and full-pose reload test is pending.

Milestone 4 passed the checkpoint acceptance test on the second PC. The guest captured the CK1500 at revision 11, drove 17.89 metres from the recorded point, and saved with an orientation difference of 135.12 degrees. Before reload, the prepared slot measured 0.00 metres and 0.06 degrees from the target. In-game images showed the truck facing the trail inside the watchtower observation zone before the drive and again after reload. The intervening image showed it facing downhill away from the zone. Fuel read 63/80 L initially and 62/80 L after both the drive and reload. The numeric errors are pre-load measurements. The in-game confirmation is visual. Concurrent movement and interaction remain open under Milestone 5.

Milestone 5 development test on Steam build 26218478. A read-only minimap reader sampled the running Black River CK1500. Ten position and heading samples passed through the world UDP endpoint over loopback and matched exactly at a separately authenticated observer. The truck was stationary, the map was specified manually, and the observer was a diagnostic client. The installed SnowLoader SDK has no typed service for spawning or updating a remote vehicle. A retail two-player reference drive is needed to observe the remote truck lifecycle before testing an independent receiver.

Milestone 5 retail co-op reference in North Port. A receiving client sampled 50 distinct physics bodies linked to truck addon models at about 5 Hz. Three bodies followed the driver's yard manoeuvre. Two sample points remained 6.274 to 6.278 metres apart throughout the trace and their horizontal axis rotated 106.4 degrees between parked positions. A third tracked within 0.138 metres of one of the pair. The remaining bodies stayed within 0.05 metres of their starts (rounded). Component numbers are recording-local. Chassis, wheels and addon names have not been resolved. This identifies a moving truck assembly in the receiving retail client. Reproducing the motion through the standalone server remains open.

Milestone 5 standalone replay of a retail reference drive. An isolated world server process relayed 1,257 North Port frames between two authenticated diagnostic identities. The tracked anchor reached 77.58 metres from its start. A yaw-only rigid transform reconstructed the third component within 0.139 metres at every complete frame. The check component nearly coincided with the heading reference, so it gives little information about roll or pitch. This run measured the receiver calculation offline, without applying it to a SnowRunner entity. Inspection of the installed retail executable's 371 named exports found no named vehicle or physics transform interface. The installed SnowLoader SDK provides no typed setter for an independently owned truck. Live receiver binding, safe simulation-tick updates and visual confirmation remain open.
