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

## Deployment and rollback rehearsal

Use a clean worktree on the Docker host for the candidate revision. From that worktree run `sh deployment/native-lab.sh up` followed by `python3 deployment/verify_native_lab.py`. The verifier creates two temporary enrolled players on the loopback-only lab, compares positions and orientation, restarts only the lab, rejoins, checks checkpoint persistence, revokes the test players and checks SQLite integrity. Game and admin ports, image, volumes and project name are distinct from production. Run `sh deployment/native-lab.sh stop` to withdraw the lab while preserving its data. Production retains its existing client kit, image and world. The saved baseline can separately be exercised with `deployment/rehearse-restore.sh`.
