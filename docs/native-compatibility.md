# Native multiplayer compatibility

The [native crossplay boundary](native-crossplay-boundary.md) traces stock code entry to the PROS party interface and separates it from gameplay session startup. The [project-code contract](project-session-codes.md) documents the independent path available to enrolled 0.2.7 clients.

## Persistent world snapshot consumption

### Retail parked truck loading

On build 26218478 the 0.2.11 experiment preserved a game-authored parked CK1500
from one disposable campaign and added it to the matching receiving map before
launch. The client kept the receiver's original selection index. The stock
campaign loader created both physical pickups during ordinary entry. Returning
to the same slot created one chassis per persistent record again. [Retail results](../PROGRESS.md)

**Static inspection.** In the release, profile and debug script variants,
`TrucksManager.HandleLevelLoaded` enumerates loaded trucks, then separately gets
the current truck. The level-transition code also has an engine-managed round
trip from a live truck through a memory buffer to a truck. Ordinary campaign
entry calls the save loader with game-mode and backup arguments. Ghidra found
separate deserialization diagnostics for descriptors, physics, wheels, decals
and attachments. These checks establish neither binary interchangeability
between a transition buffer and a map record nor an API for submitting a Docker
record directly to the running engine. The tested adapter uses the map format.
The private REA build-identification record is
`ev_4951b2654de5d536d2bb8e40a3f1ad311eb42d3e977fc861e26061dc13a2e296`.

The 0.2.9 installed client now reads the enrollment inventory at title admission and consumes the assigned map snapshot after witnessing its own truck. In the licensed return trial, SnowRunner's ordinary loader reconstructed the local campaign's parked CK1500. The extension matched its saved anchor and the live chassis to the server's record. A second enrollment received the offline descriptor. To extend this to other players, a native multiplayer or supported loading interface must associate a remote persistent ID with a game-owned entity that the receiving campaign can display. The observed local save loader covers a truck already present in that campaign.

Saber documents retail co-op as peer-to-peer, with one player's game hosting and storing the session. The published retail connection flow provides no independent admission or entity-registration interface for the Docker registry. [Saber SnowRunner connection guide](https://support.saber.games/hc/en/snowrunner/articles/snow-runner-connection-issues-8)

The Docker world owns durable vehicle identity, ownership and last accepted state. The retail client owns the loaded map, the local vehicle and the physical representation it sees. Keep the project session, the loaded game scene and the native multiplayer session separately observable.

| Stage | Evidence | Integration gate |
|---|---|---|
| Admission and assignment | A licensed Steam launch with the install-once extension redeemed a Docker-issued project code and authenticated to the assigned world. Stock invitation delivery was observed separately. | Preserve project-code redemption for the adapter. For stock compatibility, establish a supported route from native session assignment to an independently hosted gameplay connection. |
| Map readiness | A licensed extension run loaded an existing Black River campaign through SnowRunner's own Load Game menu and the server independently recorded the map. | Confirm the actual gameplay map on the same authenticated connection before reconciling vehicles. A title assignment or loading screen is too early. |
| Identity | A licensed extension run matched two live chassis observations to a single saved pickup and reported a persistent registered ID. The saved-slot restoration control recovered a registered vehicle after server restart. | Match the persistent world, owner, vehicle and local identity before applying restoration data. An ambiguous local match pauses realization. |
| Snapshot receipt | In the 0.2.10 development trial a licensed client read an offline enrollment's durable vehicle record at the title. After loading Black River it distinguished its own active chassis from the unresolved offline record. The live peer reader separately uses signed SRP1/SRP2 queries. | Attribute each remote record to the corresponding game-owned chassis during world entry. The public registry carries the logical vehicle ID and owner. Native save identity is private to the owner. |
| Game realization | In the 0.2.11 retail trial the ordinary campaign loader created the approved offline CK1500 alongside the receiving driver's truck. The separate native multiplayer factory requires a typed entity and a replication manager. | Extend the verified campaign preparation to another licensed PC. Direct creation through a live replication session remains open. |
| Departure and reclaim | In a licensed private co-op reference the departing guest's ZiKZ disappeared from the host map and vehicle list. Static inspection identifies owner-scoped teardown. | Keep persistent ownership separate from the session's native representation. Prove a supported native retention or re-realization path, then reconcile the returning owner with the same persistent record and one visible vehicle. |

For the install-once path, fetch the initial map registry after managed admission and confirmed game map readiness. Scope cached records to the world and map. Track durable revisions independently of the boot-scoped live stream. Apply incremental state only against a known baseline and fetch a replacement when the server cannot supply a continuous history. After reconnection recover a fresh baseline before resuming ownership. An offline record carries the last validated state and its age. A missing or unverified field should stay unknown in the client. The existing v2 peer view can continue to expire current poses independently.

For native multiplayer investigation, use a licensed private reference join and departure. Record Steam delivery, managed admission, actual map, native entity identity and visible vehicle behavior separately. For the campaign path, repeat the SHARED-1 observation on a second enrolled PC. Keep independent tests in the separate Compose lab and use one operator per retail desktop. [Retail lifecycle index](native-lifecycle-index.md)

## Native session startup and world selection trials

On retail build 26218478, `python tools/inspect_native_session.py "<initial.pak>"` checked the release, profile and debug script bundles. All three contained the same five selected modules and the same 16 selected methods with script bodies. The party invite handler has receipt and acceptance methods. The user matchmaking session exposes configuration, readiness and session-start notification. The host startup state exposes server startup, readiness and timeout. Both the host and guest state modules reference `SessionServerData`. The guest connect state contains separate game-created, server-data-updated, connect and game-ready methods. Its symbol table includes `RequestConnectToServer`. These are static observations. They establish neither a precise runtime call order nor a public API for issuing that data to a licensed guest.

This narrows the stock trial. Observe independently whether the guest leaves the invite screen, recognizes a game session, attempts a connection to the advertised endpoint and enters the assigned map. Compare to a working retail private host. The presence of Epic modules, an account presence key, and Steam delivery alone cannot establish which service issues the session data. [Retail controls](steam-lobby-experiments.md)

**Install-once candidate.** An authenticated client can query `GET /worlds` for the `title_world_switch_v1` capability. After a signed menu heartbeat, `POST /world-session/switch` names the target world and a unique selection request. The caller supplies its current session and world. The server rotates the wire key, retains the enrollment ID and drops the prior binding. Identical retries from the immediately preceding grant recover the same receipt. An unknown target, another player's grant or a gameplay heartbeat cannot displace the current session. A lab test switched from an Alaska assignment to Black River; old-grant reads were denied.

**Retail menu entry, client 0.2.5.** On normal Steam launch the development driver validated the signed assignment, the live game process and the already-designated slot's digest. It operated the stock menus. The actual game displayed the parked pickup in Black River, and Docker independently recorded the authenticated map change. This run required an operator to invoke the managed desktop driver once. The driver is development tooling. SnowRunner's own autosave changed the slot digest after play; a later attempt requires a fresh, independently checked permit. No campaign file was prepared to make the map load.

**Vehicle identity.** The manager now witnesses a changed campaign digest against two consistent live/save observations, checks the persisted enrollment ID and excludes other ledgers' vacant slots before staging. A synthetic pair of contiguous truck descriptors 550 metres apart exposed a separate parser error: the first truck acquired transform candidates from the second. Bounding the scan at a validated named descriptor fixes that case, including another model; the neighboring bytes survived a fixture move unchanged. Four copied retail maps still yielded a 12-frame pickup body cluster each. The historical field mismatch has no independently established root cause.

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
