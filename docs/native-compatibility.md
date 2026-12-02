# Native multiplayer compatibility

The acceptance test starts with the player launching SnowRunner through Steam. It ends when a second player sees the first player's truck move in the same map and can reconnect to the same persistent world. The Docker process owns that world. The existing checkpoint manager supplies a working development control.

## Connection paths

| Path | Current evidence | Next gate |
|---|---|---|
| A. Stock Steam client | A retail private lobby and an independent private lobby both exist. The retail invite works between licensed games. A previous independent invite ended at the game's join warning. | Observe the retail client's native recognition of an independently hosted session, then an authenticated handshake at our endpoint and a map load. |
| B. Install-once extension | The installed extension has sent real map and chassis data. Docker can now assign an enrolled player a world and return a complete snapshot. | Acquire an idle session on normal game startup with pinned TLS. Verify the receiving game reports its actual loaded map and releases the session on exit. Native map entry and spawning require separate game-side support. |
| C. Checkpoint manager | Two licensed clients exchanged movement samples. Reloading a disposable slot restored the pickup's position and orientation in retail. | Keep this path usable for comparison, recovery and diagnosis. |

Steam documents lobby membership, invitations, launch arguments and lobby-to-server association. A publisher chooses how its application consumes these. In our retail reference private lobby the server association was empty. The private reference host advertised a rich-presence key named `hydraUID`. Its presence establishes neither its issuer nor the API that authorizes a SnowRunner session. The installed Epic components establish the presence of an SDK. The tested evidence leaves the division of session authority between the game, Saber and Epic unresolved. [Valve matchmaking documentation](https://partner.steamgames.com/doc/features/multiplayer/matchmaking?language=english)

## Server-managed entry

An enrolled client uses certificate-validated HTTPS to fetch the world catalog and negotiate a protocol in the join request. Version 1 preserves the existing workflow. Version 2 adds an authenticated full-replacement snapshot of one world. The boot identifier scopes the sequence counter. After reconnect, discard prior boot state and obtain a fresh snapshot. A public player ID follows the enrollment across restarts and changes on revocation and re-enrollment.

The server derives entity eligibility from the current managed session, world, map, vehicle binding and freshness of the signed 3D pose. A receiver replaces its entity set on each accepted snapshot, including an empty set. A display name, nearby mission truck or chassis memory address alone cannot select a replica. Day/night synchronization remains a separate shared-world requirement. The snapshot clock is the assigned world setting. Synchronizing live time still requires a game-side consumer.

## Game-owned remote representation

**Static inspection, retail build 26218478.** Run `python tools/inspect_truck_scripts.py "<initial.pak>" --lifecycle`. Release, profile and debug each contained 2,284 modules, with script bodies for 12 selected lifecycle methods and declarations only for two controller methods. The manager exposes level-pool membership, level load, lookup by truck global ID, peer ownership resolution and unload by owner. The remote truck exposes spawn, replication validity, replication completion, tracking and chassis-transform callbacks. The query reads declarations and bodies' presence. It does not establish call order during play.

A Docker vehicle ID must first be associated with a game-created remote entity in the correct level and under the correct peer ownership. The verified local physics listener and the map's authored `yard_replica` name establish neither association. The two controller declarations also omit how an external caller could acquire a valid instance and dispatch on the simulation thread. Saber's authored truck ID and active-truck setting offer a separate way to identify a map object. [Saber truck placement](https://expeditions-guides.saber.games/map_modding/creating_a_map/trucks/adding_trucks/)

For the next licensed reference join, observe the remote object's appearance and disappearance from an independent spectator while the driver joins, switches vehicles and leaves. Preserve the local player's identity across that sequence. Any proposed adapter must demonstrate an engine-supported callback taking a live named target or an authenticated peer-owned native entity. Once bound, command a one-metre move, independently measure both chassis before and after settling, and capture the visible change. A packet receipt or invocation attempt cannot pass this test.

## December 2 retail receiver acceptance

One-time opt-in let the installed extension acquire a managed grant on ordinary Steam launch. From the main menu the operator selected the already designated Black River slot in Load Game. Docker independently recorded the same player's transition from the title map to its assigned Black River map and fresh chassis telemetry. The game chose the slot through its own menu. Automatic server-directed map loading is still open.

A separate enrolled playback driver transmitted the retained Black River recording to the Linux lab at its original rate. The actual running game reported frames 2–102, with 91 distinct positions and 145.204 m peak displacement. Each observed position, heading, registered vehicle ID and quantized orientation matched the sender. The missing first frame establishes the limit of this receiver sampling run. The recording supplied yaw only, so the sender synthesized pitch and roll as zero. The receiving game's own vehicle was unregistered on this startup path. No peer-owned game actor was demonstrated.

Restarting the lab container terminated the original grant. The same SnowRunner process remained in Black River, briefly lost authentication, then obtained a fresh managed session and resumed chassis reporting. The server's new container start time and authenticated live telemetry independently corroborated the local result. No additional game launch, launcher, save restore or manual reconnect occurred.

## Deployment and rollback rehearsal

Use a clean worktree on the Docker host for the candidate revision. From that worktree run `sh deployment/native-lab.sh up` followed by `python3 deployment/verify_native_lab.py`. The verifier creates two temporary enrolled players on the isolated lab, compares positions and orientation, restarts only the lab, rejoins, checks checkpoint persistence, revokes the test players and checks SQLite integrity. Game and admin ports, image, volumes and project name are distinct from production. Run `sh deployment/native-lab.sh stop` to withdraw the lab while preserving its data. Production retains its existing client kit, image and world. The saved baseline can separately be exercised with `deployment/rehearse-restore.sh`.

For LAN testing, store the VM's private IPv4 address on one line in the ignored file `deployment/private/lab-ipv4` before starting the lab. The game listeners then bind that interface and a separate lab configuration volume supplies a matching TLS certificate. Administration stays on loopback. The authenticated lab portal can serve the generic kit after `sh deployment/native-lab.sh install-client <archive> <trusted-sha256>`. Personal enrollment credentials are distributed separately.

Before and after the separate-account stock invite, run `python3 deployment/verify_native_lab.py --traffic` on an otherwise idle lab. It reads aggregate UDP arrival and authentication counters together with the container start time. Discard the comparison if the start time changes. Correlate traffic with the guest screen and membership. An arrival count alone cannot identify the sender or establish a gameplay handshake.
