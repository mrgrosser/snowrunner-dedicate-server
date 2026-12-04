# Persistent multiplayer world

**December 4, native session admission.** Verified the source and lifetime of the joining client's local node ID in all three shipped variants. The stock gameplay HUD distinguishes another admitted user from the local user. Reanalysis of the licensed reference found a Docker-authenticated host and a stock guest in the same run, with no record linking the guest's native node to a Docker enrollment. Independent native admission remains open. [Architecture trials and evidence](docs/native-session-admission.md)

All 179 baseline tests and two new social-history controls passed. The installed 0.3.3 files and frozen release matched their recorded hashes. All 30 development-PC Steam files and cache hashes matched, Cloud was enabled, and no slot lease was active.

**December 4, client 0.3.3 retail acceptance.** Steam launched ordinary single-player, a private stock co-op host and the approved managed slot on the licensed development PC. After the trial, all 30 local files matched the pretrial hashes, the slot lease was released, and Steam Cloud displayed **Up to date**. The full regression suite passed 179 tests. [Retail evidence and scope](docs/client-033-retail-acceptance.md)

**December 4, independent driver lookup.** The isolated Linux service bound a synthetic driver to its registered CK1500. A licensed Windows receiver loaded a verified slot 2 working copy and resolved that binding to a distinct parked chassis. The first live survey found the truck outside the receiver's active physics world. Its game log produced no matching fresh replication or load event during this attempt. No conventional player host participated. [Experiment and evidence limits](docs/vehicle-driver-authority.md#independent-driver-lookup)

**December 4, Steam Cloud restored after the private co-op reference.** All 30 files downloaded from the development account's Steam Cloud matched the pretrial SHA-256 manifest. The local video preferences differed only in serialization. With Steam and SnowRunner closed, the operator restored the exact Cloud copy. All 24 campaign files, four account files and the video file then matched their pretrial hashes. The remaining preferences file retained the player's reset control bindings. After per-game Cloud sync was enabled, Steam uploaded only that preferences file and displayed **Up to date**. A final local hash check passed for all 30 expected files.

**December 3, Windows candidate verification.** All 171 regression tests passed. The 0.3.3 Windows ZIP passed the existing frozen-package integration suite, including service restart, occupied-slot and stale-save refusals. In three disposable Windows processes, the actual packaged project extension loaded successfully. With its ordinary-mode environment switch or saved ordinary-mode preference, it produced no startup log or new files. Without either, the same module reached its normal build check and logged the expected unsupported synthetic host. The test used no licensed game or personal save. Licensed ordinary single-player and co-op on the new package remain untested. The verified 0.3.2 ZIP retained its original digest.

**December 3, departure and interrupted return.** The guest saw the stationary Fleetstar before leaving. The host then saw the badge disappear and the CK1500 remain parked. Its observed chassis lost local physics registration and retained its last pose. The returning guest appeared on the native roster but crashed before a second drive was established. The host was closed during recovery, expiring its invite. After exit, the saved CK1500 still had its original native identity and was 15.379 m from the same Fleetstar. The two receipt-verified saved maps put its displacement at 61.274 m. [Full lifecycle and authority distinctions](docs/vehicle-driver-authority.md)

**December 3, independent Linux authority check.** Two synthetic participants used the authenticated project APIs in a fresh isolated world. Normal departure invalidated the old session. The owner returned with a fresh session and rebound exactly one existing vehicle with its original checkpoint. A different enrollment could neither register its identity nor write the checkpoint. The Windows receiver now distinguishes a binding to a specific vehicle from an owner's general session presence. Native co-op admission and controller activation against the independent service remain open. [Docker trial](docs/docker-ownership-reconnect.md)

**December 3, ordinary play candidate.** Client 0.3.3 adds a reversible ordinary-play selection for stock single-player and private co-op. The same Steam launch option skips managed map preparation in ordinary mode and the project extension exits early. Managed mode retains the original map, fingerprint, build and lease checks. The gaming PC recovered access to the retail join menu after its older launch option was cleared. The expired invitation prevented another successful join. No crash trace established why the game process exited. [Player instructions](client/poc/README.md#ordinary-single-player-and-stock-co-op)

**December 3, game-managed movement of the staged pickup in licensed co-op.** After the development host switched to a stationary green Fleetstar, the next receiver survey matched one non-driver chassis at the garage doors to the foreign CK1500 in the prelaunch map and parking ledger. It initially lacked registration in the host truck's physics world. The same survey alias became registered and reached a sampled displacement of 60.7 m. The host first saw an empty yard, then saw the blue-and-white CK1500 broadside across the yellow line in front of the Fleetstar. The second pickup had already left its saved position, so the full two-pose baseline could no longer be reproduced. This reference establishes that a campaign-loaded pickup of known provenance can become a visibly moving truck on a stock co-op host. The recorded actor survived across the sampled frames. The capture cannot rule out a transition between samples. Docker did not host the native gameplay session.

**December 3, guest-side ownership observation.** When the guest drove up to the garage, their screenshot showed the retail garage warning that the current truck belonged to another player and could not enter. Together with the host seeing the guest drive up, this establishes visible guest movement and retail recognition of a borrowed truck in this stock session. The garage warning supplies no Docker vehicle identity.

**December 3, licensed private co-op reference.** The development PC hosted Black River through retail Start Co-op on the protected slot 2 working copy. The private game offered its own crossplay code. The host HUD reported the guest's entry. The host then saw a blue CK1500 approach and park beside it at the KEEP CLEAR doors. This is a positive guest-to-host movement observation in a player-hosted game. The approach alone does not identify which saved pickup the guest drove. In each of the first two host capture segments, both chassis matched unique saved poses. The host was driving the foreign pickup by the doors. A subsequent survey again matched that pickup to the host, while the second truck had left its saved pose. Later in this session the host observed the foreign pickup in motion and its release on departure. The returning guest appeared on the roster but crashed before recovering control. Host-to-guest driving and independent Docker movement remain unverified. [Reference procedure](docs/live-multiplayer-lifecycle.md#stock-co-op-control-for-an-already-loaded-pickup)

**December 3, live multiplayer investigation from `f2d58ba`.** Static inspection of all three shipped script variants found that stock **Change Truck** requests permission for the selected truck's global ID. Approval runs the callback that makes that truck current. The host can record and release a temporary driving claim using the same global ID. The recovery dialog separately checks whether the driver owns the current truck. This inspection preceded the licensed reference described above. The capture did not trace individual internal callbacks. [Truck selection and claims](docs/truck-handoff-control.md) · [Ownership warning and receiver readiness](docs/session-readiness-control.md)

**Private reference preparation.** The frozen 0.3.2 client prepared a detached development slot 2 copy containing two game-authored CK1500s. The Black River map matched the retained parking ledger, the two native identities were distinct and the independent QA world accepted the copy for mounting. The original slot hashes remained intact. Steam Cloud was enabled, no lease was active and the game was closed at staging. A new read-only matcher relates the two saved poses to a complete first chassis survey and rejects ambiguous matches. The receiver recorder separates drive, turn, release and return windows, reports their sampling gaps and tracks a possible replacement separately. Three archived solo surveys provided 20.532 seconds of observation with no peer and no registered target movement. At staging, only the solo data were available. The subsequent licensed trial is recorded above. [Two-player procedure](docs/live-multiplayer-lifecycle.md#stock-co-op-control-for-an-already-loaded-pickup)

**Branch integration review.** At the start of this investigation, `main` at `fab91b7` was an ancestor of the development branch, 19 commits behind. All 164 tests passed with the new diagnostics. The 0.3.2 installed client, production deployment and SHARED-2 tag were preserved. A separate first-use check reproduced a limitation in the existing Steam wrapper. With no prior campaign and no managed lease, the signed-in account lookup rejects launch before the player can create their first save through the wrapper. The occupied-slot tests use initialized accounts. The 0.3.3 candidate now distinguishes a new account from an orphaned lease even when its first save folder does not yet exist. SHARED-2 covers reciprocal parked visibility. The latest independent-server SHARED-4 trial failed in both directions. SHARED-3 and SHARED-5 remain open.

**December 3, development account restored.** After the licensed return, all 24 campaign-slot files matched their original hashes. Steam reported four pending account-wide uploads. Read-only copies obtained from the signed-in Steam Cloud account matched their pretrial hashes. Three files had changed only in serialization. The fourth recorded two achievement counters from the trial. With the owner's separate approval, the operator retained both versions privately, exited Steam and restored the four original files. All 30 files then matched their pretrial hashes. Steam reported every file in sync, zero uploads or downloads pending, and no conflict. The operator restored the original per-game Cloud setting and verified **Up to date** in the Library. The game was closed and the slot lease released. Client 0.3.2 now preserves and compares the four account files during future slot leases. All 157 regression tests passed on client source `44afbc8`.

**December 3, inventory verification on the upgraded lab.** Server `53d94b1` upgraded the existing isolated database with zero players. All three prior enrollments retained their profile, discoveries and revisions. The data and configuration volumes and TLS identity carried through the upgrade. A newly approved enrollment used the verified nine-file post-sale campaign. Its gameplay-derived template received a mount ticket. The pre-sale template could display the current balance in a detached inspection, but the client rejected it for mounting. The earlier sale's enrollment retains an unset inventory fingerprint because its original complete capture manifest was unavailable. This was a client and Docker check on private copies. The licensed garage observations below used 0.3.0.

**December 3, licensed return after restart.** On the second ordinary Steam launch, the development operator loaded the Black River garage and saw 4,900 credits, the same Bandit, its crane and its bare frame. The return used the retained gameplay-derived working copy. A separate fresh projection from the pre-sale original recovered the server's supported fields at shared revision 2 and profile revision 2. It also retained the old template's native equipment, so the operator kept that projection detached. The 0.3.1 inventory check covers this specific discrepancy. Stock Steam invitation delivery and native co-op session entry were outside this campaign-return trial. No remote player participated. [Four-slot and inventory evidence](docs/campaign-field-acceptance.md)

**December 3, fresh licensed campaign change.** With all four development slots occupied, the operator mounted the managed copy of slot 2. The retail Load Game menu displayed all four campaigns. The operator loaded Black River and authorized selling the Bandit's removable sideboard bed. The sale removed the bed, retained the crane, and raised the in-game balance by 4,900. After a normal game exit the client captured the game's files, restored the original slot and published the personal update. The isolated Docker service accepted profile revision 2. An actual service restart with zero players preserved the balance, shared revision 2, personal revision 2 and the existing watchtower. All 24 slot files matched their before-test hashes after the first restore. Retail also wrote four account-wide files outside those slots. This exercise tested a personal gameplay change. The watchtower change below used an archived game-authored save.

**December 3, canonical campaign API and restart.** A separate Compose lab running server commit `63b4be8` imported two genuine, previously copied retail profiles with different owned-truck inventories. The approved Black River seed had no discovered watchtowers. Replaying W3 from a later game-authored copy advanced the world revision from 2 to 3. Repeating the same transaction preserved its response. Both enrollments subsequently read W3 alongside their own profile. All fields and revisions matched after physically restarting the service with zero players. Existing containers retained their identities. This used archived gameplay evidence. [State model](ARCHITECTURE.md#campaign-ownership-and-import)

**December 3, occupied-slot preservation.** All four development Steam slots contained campaigns, including a mod map in slot 3. The development operator disabled app Cloud and exited Steam. The client verified nine files for slot 2 against detached backup bytes, mounted a semantically identical copy with different JSON whitespace, and restored it. All 30 inventoried files matched their original hashes in that closed-game exchange. A separate audit reconstructed all four campaigns from private copies using SQLite. Generated tests cover interrupted mounts and restorations. [Field comparison](docs/campaign-field-acceptance.md) · [Roadmap](ROADMAP.md)

**December 3, simultaneous driving trial (SHARED-4).** Both licensed players
loaded Black River at the same time. Docker matched each active vehicle to its
own enrolled driver. On the development PC, a signed position update placed
the gaming pickup 24.31 m from its starting point. Two surveys of the retail
game each found 25 physical chassis. The nearest chassis other than the local
driver was over 60 m from the gaming player's reported position in both checks.
The development driver then backed away from the KEEP CLEAR doors and parked
12.73 m from the starting position. The installed client selects offline
parked pickups during Steam preparation. Its live receiver records peer
positions. In the operator's side-by-side views, the development truck backed
up to the cable spools while its parked copy stayed by the garage doors on the
gaming PC. The gaming player's truck never appeared on the development PC.
Neither player saw the other's live movement. SHARED-4 failed this trial.

**December 3, two-PC parking trial with gaming client 0.2.14.** The gaming
PC's retail Load Game screen showed three campaigns and a blank fourth card,
although the registered Steam directory contained slot 4 files. After creating
a campaign in the empty card, the player reported parking and supplied an
in-game image of the pickup with its parking brake engaged. The Linux service
received the second player's authenticated Black River session and position.
The registered map file still had its prelaunch timestamp while the pickup
was parked. At 12:16:29 local time, retail wrote the slot 4 Black River map.
The service then reported a verified vehicle binding and a revision 1 parked
checkpoint with descriptor for the second player. The two players had distinct
vehicle IDs. The cause of the blank card is undetermined.

After the gaming player exited, the development player's catalog returned the
offline truck and its parked descriptor. Steam prepared the development
player's enrolled slot 2 and displayed its refresh notice. On the next Steam
launch the player authenticated, selected Load Game and entered Black River.
A read-only survey of the running retail game matched two distinct physical
chassis to the two saved identities. The development player controlled the
pickup by the garage doors. The gaming player's chassis was 0.592 m from its
published checkpoint. The two saved positions were 47.86 m apart. The
development client also produced a current receipt for its own pickup. The
garage-facing camera showed the local pickup.

**SHARED-2 passed for the two stock CK1500s in Black River.** After the
development player exited, the gaming player returned and supplied two retail
screenshots. The first showed the second pickup across the yard. The closer
view showed it parked beside the KEEP CLEAR garage doors, with the gaming
player's pickup in the foreground. During that return the server received an
authenticated Black River position and the driver's vehicle ID matched the
gaming player's existing owner record. The registry contained two distinct
vehicle IDs and listed the development player offline with a revision 1 parked
descriptor. At the time of the check the gaming player's revision 2 parked
record was marked stale. A new parking position requires a fresh checkpoint.
The screenshots and live binding cover the return visit. Simultaneous driving
remains untested.

**December 3, automatic shared campaign candidate 0.2.12.** On Steam build
26218478 the development player entered the project code, loaded the reserved
Black River slot and parked a stock CK1500 facing the garage doors. The client
matched the controlled chassis to its game-authored autosave. After exit, a
different enrollment retrieved the owner's offline checkpoint at revision 1 and
its versioned descriptor from the independent Linux service. This run used no
administrator-supplied vehicle record. The service verified the enrollment,
vehicle ID, native identity, configuration, checkpoint pose and digest.

In a receiving rehearsal on the same development PC, the installed Steam helper
retrieved the offline record and reconstructed it from another genuine
campaign's stock pickup. The parked positions were 19.90 m apart. Applying the
same catalog twice produced identical map bytes and preserved the local driver.
The final package opened the slot through retail Load Game. A read-only survey
found one physical chassis for each saved identity. The local controller held
the receiving pickup and the offline chassis was 0.59 m from Docker's checkpoint.
The receiving rehearsal used its prelaunch catalog authorization and deliberately
left its gameplay registration available for the separately licensed gaming PC.

**Steam timing.** An early build rewrote the map after Steam had indexed the
shorter file and started SnowRunner immediately. Retail regenerated the map with
the tutorial pickup. The identical prepared bytes loaded both intended trucks
when present before the next Steam start. In the final build, Setup prepares
available parked trucks with the game closed. If a later Play changes the map,
the helper completes the transaction and exits with a refresh notice. Pressing
Play again opened both pickups in the retail regression. The exact file length
read internally by SnowRunner was not measured.

All 121 automated tests passed. The lab runs server revision `454ecca`; its
original configuration volume, world volume and certificate were verified
across deployment. Other running container IDs were unchanged. The gaming
PC's observation, its own parking event and the return leg on the development
PC remain open under SHARED-2. Returning-owner control and simultaneous driving
retain separate acceptance gates.

**December 3, SHARED-1 passed on retail Steam build 26218478 with client 0.2.11.**
The receiving player's CK1500 and the offline owner's CK1500 came from separate
licensed deployment trials on the development PC. Each saved native identity and
pose matched its own accepted checkpoint. The two parking points were 19.89 m
apart. The independent Linux service retained two vehicle IDs and two enrollment
owners in the same Black River world.

With SnowRunner closed, packaged Setup redeemed the receiving player's invitation,
verified both records and downloaded the offline pickup's 4,639-byte descriptor
from Docker. Setup backed up the reserved map and added the donor's native
record and auxiliary data. The receiver's active truck index, campaign JSON and
garage inventory were preserved. On a normal Steam launch the extension admitted
the player through its project-code picker. SnowRunner's Load Game menu opened
the designated slot. The local pickup was in front of the garage doors and the
offline pickup was visible beside the stacked pipes in the same scene.

After an ordinary quit, a new process and a new managed session saw both records
at the title. There was no setup or save edit between launches. Both trucks
reappeared. A read-only survey found exactly one physical chassis within 2 m of
each checkpoint on each launch. On return, the two chassis matched distinct
native identities through their saved body transforms. The active controller
pointed to the receiving player's pickup. The offline pickup had a physical
chassis and was visible, with an inactive physics listener at this distance.
The map retained its original CK1500 descriptors plus exactly one foreign
descriptor. No stock Steam invitation callback, second PC, remote motion or
offline towing was tested. Captures and native bytes are retained privately.

All 90 regression tests passed. The packaged ZIP also passed the loopback
installation, authentication, transport, restore and uninstall checks. Its
SHA-256 is `01c0d9f8b6ae289148abbc1feb281c14c4daac978c61991391bcce6dbb830f22`.
The isolated lab ran the descriptor service
from `f1422fd`. Its world database and original enrollment certificate were
verified after deployment. An initial upgrade selected the lab's alternate
configuration volume and the client correctly rejected its certificate.
Reattaching the matching LAN volume restored access. The upgrade helper now
preserves the configuration volume on an existing persistence lab. Other
running containers retained their identities. The corrected deployment at
`9700590` retained both original volumes, the pinned certificate and both
vehicle-to-owner assignments. After the trial the development
PC's original client, profile and reserved save files were restored and verified.

The tested envelope preserves a 4,468-byte game-authored record, 131 auxiliary
bytes, and 40 bytes of format and map identification. A map has a counted
object list, an index entry per object and an independent active driver index.
The earlier warehouse descriptor contained 40 fields, including equipment,
physical bodies and damage, but had empty instance IDs. Preserving the complete
observed record sufficed for this layout. Which individual fields the game can
omit remains unknown. [Native loading evidence](docs/native-compatibility.md#retail-parked-truck-loading)

**December 3, fresh garage deployment and return passed with candidate 0.2.10.**
The licensed Steam client joined an empty test world on the separate Linux host.
The player selected an owned CK1500 from Truck Storage, deployed it and left the
Black River garage. The game loaded the truck onto the apron and Docker registered
its first checkpoint at revision 1. The player drove 17.94 m, parked beside the
pipes and cones and quit. The final saved position reached Docker at revision 2.

A fresh Steam launch redeemed the same invitation and entered the same reserved
campaign without intervening setup or save edits. The pickup appeared beside the
same pipes with its handbrake engaged. The new managed session matched the same
persistent ID, revision and position (within 1 mm). Docker returned one vehicle.
An independent read-only chassis survey found exactly one registered chassis
within 3 m of the checkpoint, under player control. Compared with the predeployment
save, the returned map had one additional CK1500 descriptor, matching the active
truck, and retained all prior CK1500 descriptors. This used project-code admission.
The trial did not exercise stock Steam invitation callbacks. The 80 regression
tests, the packaged automatic pickup witness and the ZIP's loopback installation,
authentication, restore and uninstall tests passed. Afterward the original 0.2.9
client binaries, profile and reserved save files were restored and hash-checked.

**December 3, shared-map entry on the licensed development PC.** The 0.2.10
candidate consumed the full durable snapshot at the title after code redemption.
On loading disposable Black River slot 2, the same session reported two distinct
vehicle records. The local CK1500 matched its live chassis. The offline test
enrollment held a synthetic vehicle identity with a saved checkpoint. The client
reported that record as unresolved. No game-owned chassis was attributed to the
offline record. The later 0.2.11 trial above used a genuine descriptor.

**Storing an already registered truck.** In a separate trial the operator recovered the local pickup, retained it,
selected it in Truck Storage, chose Deploy and left the garage. The truck appeared
on the apron. Comparing copied saves before and after showed two CK1500 descriptors
on both sides. One descriptor kept its GUID. The active pickup's descriptor
received a new GUID and matched the new live chassis. A subsequent game-authored
warehouse save contained one owned CK1500 with empty `id` and `globalId` fields.
Model, appearance and position alone cannot link the new instance to the old
Docker ID. The candidate now withholds a new registration when a previously
registered pickup is missing from the same map. This preserves the old checkpoint.

The retail-session and saved-descriptor evidence above concerns stock Black River.
Saber documents adding trucks with instance IDs and poses in an authored map.
That path requires a map built with the editor. The examined native multiplayer
loader requires a retail replication entity associated with the session. Neither
path has yet realized this offline checkpoint on stock Black River.
[Saber map editor documentation](https://expeditions-guides.saber.games/map_modding/creating_a_map/trucks/adding_trucks/)
and [native truck loading evidence](docs/native-vehicle-integration.md).

A read-only comparison of the garage trial's copied maps found one new CK1500
descriptor and one new distinct GUID. The decoded map grew by 4,665 bytes, with
changes outside the added truck. A single insertion cannot reproduce the returned
map. The new map GUID appeared once in the returned map and nowhere in the
corresponding campaign JSON keys or values. The existing reader can locate known
truck transforms, but this comparison supplied neither complete record boundaries
nor a transferable owner binding for a second campaign.

**December 3, licensed Windows client acceptance.** On Steam build 26218478, the install-once 0.2.9 client redeemed a project code in the game process, reported loading the designated Black River campaign and associated the active CK1500 with a unique saved vehicle. The pickup was already deployed on the garage apron. Windows driving input moved it approximately 7.56 m and its handbrake was visibly engaged in the new position. The Docker map snapshot carried the attributed chassis transform. The independent exit-save and accepted checkpoint matched in position and orientation.

A quick second quit exposed the chassis disappearing from the last client reading during save. The release retains the preceding attributed observation for a time-correlated final save. In the repeat trial the ordinary quit committed checkpoint revision 4 and renewed the disposable campaign fingerprint. With zero connected players the isolated container restarted. A fresh Steam launch of the same installed release used the original enrollment and code, loaded the same slot, and matched the previous vehicle ID, position, orientation and revision. The pickup appeared at the parking spot. Docker returned exactly one vehicle for the player. This repeat required no setup or operator save edit between runs.

After the owner exited, a different authenticated protocol client received the offline truck in the map snapshot. The tested owner's local campaign already contained the parked vehicle. The later 0.2.10 trial above covers a first deployment from garage inventory. Remote game-side visibility remains open. No stock Steam invitation callback or native co-op admission was part of this project-code test. The test used the independent Linux persistence lab on the existing server revision and 75 regression tests passed.

**December 3, 2026.** Built and deployed `ad86bfe` to the isolated persistence Compose project on the Linux host. The 74 Python regression tests passed, including Docker-issued code redemption and checkpoint conflict handling. The deployed verifier used two temporary enrollments to register distinct vehicles, exchange authenticated full poses and read the shared map registry. It checked owner-only inventory, a map-scoped delta, and retention after both players left. After an actual Docker restart, the zero-player world retained its settings, revision, vehicle IDs and transforms. The returning enrollment recovered the same checkpoint and vehicle ID. SQLite integrity passed. The production container remained healthy with the same identity and start time.

PERSIST-1, PERSIST-2 and the server contract for PERSIST-4 passed with synthetic protocol clients. PERSIST-3 passed at the enrollment, binding and checkpoint API. Prior licensed trials demonstrated restore in a designated test slot. This release still needs retail reconciliation and duplicate-deployment acceptance. Fuel, damage, upgrades, add-ons, cargo, trailers and exact deployment state remain unverified. Shared gameplay progression needs a client reporting path.

**Native evidence for this increment.** No new Steam callback, retail managed entry, loaded map, attributed retail vehicle state or visible game-side movement was exercised. Prior evidence and the independent client integration gates are recorded in [the native compatibility design](docs/native-compatibility.md#persistent-world-snapshot-consumption). PERSIST-5 through PERSIST-7 remain open.

## Earlier playable alpha evidence

**December 3 native vehicle sprint.** Compiled retail code in release, profile and debug ties the typed truck constructor to session-manager acquisition and the receiving entity's pool insertion. Descriptor provenance now reaches both ordinary physical factory calls. Native class annotations, token annotations and local/remote class compatibility diagnostics narrow the unresolved receive operation to selection and registration of the game-owned instance. The exact dispatcher remains unidentified. The installed loader context and the examined blueprint creation path could not supply a typed, registered entity to it. No Docker-directed truck spawn, movement or removal was demonstrated.

The new reference recorder follows fresh stock log events while separately surveying chassis. In the parked licensed-client control it completed three surveys of the same 25 chassis, with zero newly registered trucks and no new backend events. The longest survey spanned 7.0 seconds. The isolated Docker lab independently summarized the same private capture. The paired reference trial has its command, capture timing and evidence requirements in [TASKS.md](TASKS.md). The [lifecycle index](docs/native-lifecycle-index.md) distinguishes compiled behavior, diagnostic evidence and outstanding live observations for all eleven stages.

**Native guest initialization, December 2.** Implemented two offline adapters for the start map and roster/level clock. On Windows, all four map outcomes agreed with the branches in each of the installed release, profile and debug scripts. The selector also returned Black River with an open garage from a copied licensed campaign. The isolated Linux code-lab container reproduced that result, the three constructed fallback cases and a two-peer, two-clock roster trial. The selected map and clock were computed locally in the lab. Retail guest admission and delivery of these settings to a running guest remain untested.

**Native vehicle lifecycle.** On the running Windows client three bounded reads confirmed that the installed replication type matches the loaded image. The game-owned manager constructs the protocol and game client separately. The stock truck handler requires an existing typed entity and can request missing descriptor data on a later frame. On departure it takes different actions for the departing owner’s trucks and retained trucks. These call paths passed static checks in all three retail variants. A one-second read of the stock backend log yielded zero new bytes. No truck was introduced, moved or removed by Docker in this experiment. The [next trial](TASKS.md) uses independently observed chassis identities and fresh stock log events during an ordinary licensed join and departure.

**Native host feasibility, December 2, 2026.** A licensed private crossplay host loaded the disposable Black River world and displayed its stock game invite code. Across 165 read-only samples spanning host creation and the visible Manage Party screen, PROS was initialized throughout and neither its server role nor its standalone role appeared. No guest joined. The Linux code-lab image contained the project's host and no matching native runtime in the inspected directories. Retail host-start and release-console checks passed against the three installed script variants. The four architectures and conditions for resuming implementation are documented in the [feasibility assessment](docs/native-host-feasibility.md). No native gameplay endpoint or remote truck was produced by Docker in this trial.

**Two-machine remote introduction trial.** The licensed Windows game entered its existing Black River slot and authenticated to the isolated Linux Docker world `code_yard`. A participant running inside the Linux container joined with a distinct enrollment, registered a vehicle, announced the CK1500 model, and parked 6.000 m to the side of the local truck. The Windows extension matched 167 distinct updates over 89.582 seconds, including the vehicle ID, position, heading and all nine orientation components. The Linux runtime confirmed the model and normal join/leave events. The post-leave Windows receipt removed that peer. Before, during and after, the independent game reader found the same 25 physical truck identities, the same positions and orientations, and one registered player truck. The adjacent pavement stayed empty in the live game. Acceptance test 1 therefore failed at native entity introduction. There was no new chassis to move or remove.

**Repeatable fixture.** The isolated lab data volume now holds a reusable synthetic participant scenario, the surveyed initial pose and the recorded Black River drive. Two parked runs produced identical owner and vehicle IDs across disconnect and reconnect. This fixture issues a short-lived world invitation at run time and revokes it after leaving. The real Windows game was left connected with its development profile. [Lab operation and remaining integration dependency](TASKS.md)

**Native entity lifecycle pivot.** Chose the stock remote-entity load as the creation interface to integrate. In all three installed script variants, the manager's descriptor and level factories assign the supplied network entity to the truck they just created before adding that truck to the manager. Remote load supplies its own entity on every checked branch. The ordinary local, garage and zone callers checked supply null. A guest requires the active game session's connection manager, native client, replication protocol and entity manager. The stock matchmaking address is read from the in-match session. The installed development extension has no verified means of originating the required entity in that context. The alternative stock driving controller routes steering and throttle to the active vehicle. These results identify the factory and its prerequisites; automatic remote spawning and movement from Docker remain unverified. [Architecture decision and checks](docs/native-vehicle-integration.md)

**Stock same-truck network binding.** All three installed script variants can associate an existing physical truck with a network entity using the game's own connection manager and spawn policy. The ordinary vehicle-created callback that reaches this route requires a trailer. None of the checked callers selects the parked second pickup under its current ownership in Summer Proving Grounds. This is static evidence; a stock network identity or a live body update for the Docker-created pickup has yet to be observed.

**Retained-vehicle replication trial.** The development session survived between operations. Two independent snapshots taken 899.969 seconds apart agreed on the identities, positions and orientations of all three trucks. Both CK1500s still had registered physics listeners and the player retained the original truck. The new checks against the shipped networking scripts found that the ownership request indexes the network-entity manager by global ID before requesting ownership from the master. The standalone placement receipt identifies a physical chassis but supplies no verified entry in that manager. The installed loader exposes read-only game state and a render callback. The body decoder has separate position and velocity frame sets, and the checked script scheduling calls handle descriptions and attachments. A validated running-game body-state input is still missing. Server-directed movements of the surviving chassis: zero. [Integration evidence](docs/native-vehicle-integration.md)

**Docker-directed stock creation, isolated lab revision 1.** In a fresh Summer Proving Grounds session, the lab world committed a one-use CK1500 spawn at (91.829, 31.968, 14.339) m. The development operator prepared the stock catalog and supplied the digest from the pinned SSH channel to the managed receiver. The receiver verified the game, scene, preview, command and expiry, consumed the challenge and clicked Add. SnowRunner rendered a new blue CK1500 while the original pickup remained selected. An independent reader found a new registered chassis 1.64 mm from the command position. Both pre-existing chassis retained their identities and positions. A separate observer saw registration 66 ms after the click returned and retained the new identity at the same position to centimetre precision for over 40 seconds. This is a development-only, UI-mediated creation at one calibrated pad. Live updates to the existing truck and remote-player ownership remain open.

**Operation Native Execution, retail reference.** In Summer Proving Grounds the independent survey saw the starting CK1500 and the Azov before and during the CK1500 placement preview. After the stock Add click, a third object appeared. A second reader observed the new truck's registration in the player's physics world 208 ms after input. Its chassis settled 5.760 m from the CK1500 under player control. Both original chassis survived and the player position matched the baseline. The subscriber reconstructed from shipped scripts creates, places and registers its returned truck. Runtime samples establish a creation outcome but do not identify which instruction published the event. [Stock event and object lifetime](docs/native-vehicle-integration.md)

**Operation Two Trucks, Black River live result.** The read-only observer found 25 truck objects and matched two distinct CK1500 chassis to separate saved vehicle identities using position and all nine orientation components. The player had a registered physics world. The second truck, 580.117 m away, had no active action world. Its position matched the authored Drowned Trucks vehicle. Only the player's truck was visible outside the garage. The designated campaign had one owned CK1500, zero currency, a 3,000 base CK1500 price, and two stored trucks of different models. All four campaign slots were occupied. The operator left the mission truck untouched, closed normally, verified the prior client and profile hashes, and revoked the trial credentials.

An experimental receiver behind `TEST_PREPLACED_REPLICA` now implements a read-only association to one separately witnessed, preplaced chassis. The native Release fixture exercised acquisition, exclusion of the player, ambiguity, mismatched pose, lost listeners and lifetime invalidation. This build was not installed in retail during this trial. No server-associated truck was observed or moved in-game. POC-C and POC-D remain open. The published 0.2.8 client and Docker deployments were preserved.

**POC-A delivery.** The isolated code lab runs `4f88709`. Its portal serves the generic Windows 0.2.8 ZIP with verified SHA-256 `6ea707b1a1feddd28d312091a21ad82d93cef89db24def39a8d63361de784323`. The complete packaged regression passed, including install/uninstall, wrong-certificate refusal and full-pose recovery across service restart. The deployed pair check verified two independent persistent vehicle IDs and exactly one world-scoped join and leave per test enrollment. The development game and helper closed normally, the test credentials were revoked, and the previous installation and ten original profile files were restored and verified against their pretest hashes. All four Docker containers reported healthy.

**Recorded sender to a registered retail receiver.** A temporary independently enrolled replay sender redeemed a private code for the same lab world while the real 0.2.8 truck remained parked. Docker authenticated all 102 samples in the 54.487-second Black River recording. The same retail receiver matched 101 of them, including the final frame, the remote vehicle ID and the orientation reconstructed from recorded heading. Maximum observed displacement was 145.204 m. The sender left, its peer record disappeared, and the local vehicle retained its ID and its final position was within 0.1 m of its initial position. This test verified the receiver's data path. There was no visible second truck.

**POC-A, independently attributed full pose.** The 0.2.8 retail trial repeated the project-code join, game-owned slot load and active CK1500 selection. The packaged helper launched automatically at the code-confirmed title. It matched two live chassis readings to the same saved Black River pickup. The in-process extension registered the truck on its existing authenticated session. Docker received 47 signed SRP2 messages by the first check. A separate enrollment read world revision 1 and one entity with distinct player and vehicle identifiers, XYZ `[415017, 30050, -598084]` mm, heading `-9420` centidegrees and a nine-component orientation. Independent local/server comparison measured a 0.4 mm position difference and less than 0.000001 error per orientation component. The game displayed the parked CK1500 outside the garage. The second enrollment was a diagnostic reader. POC-B requires another licensed retail game.

**POC-A passed.** In a normal Steam launch on build 26218478, the 0.2.7 extension redeemed a private project code for `code_yard`. The same SnowRunner process used Load Game to enter the designated Black River slot. The game map identified the Chevrolet CK1500. Selecting it showed the truck parked outside the garage with its handbrake on and 78/80 L. The independent Docker observer counted 128 signed SRP1 messages and read XYZ `[415023, 30046, -598089]` mm and heading `-9437` centidegrees. The local live reading and Docker position agreed within 0.5 mm per axis. A read-only comparison of the copied map found two saved CK1500 records and exactly one position-and-orientation match. The server-side vehicle ID was empty in this 0.2.7 run. After a normal exit the code and enrollment were revoked and the original installation and profile hashes were verified.

**Two-client transport regression.** Two Windows extension transports entered the separate `pair_transport` world with private project codes. Registering identical fixture descriptors from independent enrollments yielded distinct persistent vehicle IDs. Each received the other's position. The receiver read back a 20-metre X displacement and a 90-degree heading change, and dropped the remote sample after the sender's enrollment was revoked. These synthetic inputs validate the protocol. Actual two-client map entry and a game-owned remote truck remain separate acceptance gates.

**RE-4 passed in the running retail process.** SnowRunner launched normally on the development PC with the 0.2.7 extension. The title picker confirmed redemption of a world-specific private project code. Docker independently recorded the same enrolled player changing from `native_lab / level_main_menu_us19` to `code_yard / level_main_menu_us19`, followed by 14 signed SRW2 and 14 SRM1 messages in the destination world. The client reported Black River as the assigned map. The game stayed at the title screen throughout. The trial used no Steam invitation, player-hosted game or second PC. After normal exit, the operator revoked the code and enrollment and verified both original client binaries and all ten profile files against their pretest hashes.

The code lab now runs `2dc14e7`, which requires the predecessor session for a retry of a finished code switch. The compiled Windows client repeated code redemption and authenticated its new world over UDP against that deployed revision. Production and all three labs reported healthy.

**Independent code lab.** A fourth Compose project deployed server revision `a3d479d` with its own world store, certificate, ports and download. The Windows release transport started in `native_lab`, redeemed a newly issued private code over verified HTTPS and authenticated to `code_yard` with a new grant. The signed reply assigned Black River. The observer was a compiled transport fixture; neither Steam callback delivery nor a running retail map was part of that test. The test revoked its temporary code and enrollment. Production and both older lab containers reported healthy. Run `deployment/verify_code_lab.py --help` on the Windows development host to repeat.

The generic 0.2.7 ZIP published to the new portal has SHA-256 `a52d6a270bbb66956e62132e324c363398fde40997d59b8cbf2ddee9e1522094`. The package regression used the shipped manager and its matching release transport. The full Python suite passed 63 tests, including expiration, revocation, concurrent session handling and title-session rotation. [Project-issued world codes](docs/project-session-codes.md)

**Published candidate.** The candidate portal's generic 0.2.6 download matched SHA-256 `ac204e2dde790eb7ef0282972365e5d7a8f83b771d0173187ac2acc87ecb6edf`. The stable 0.2.4 and production 0.2.1 downloads retained their original checksums. All three rejected anonymous downloads. The 0.2.6 complete package regression, native fixture, 61 Python tests and 23 automation tests passed. A separately enrolled private player kit is staged for the evening. The two temporary desktop trial identities were revoked.

**Title-screen selection, Windows 0.2.6.** From a normal Steam launch, the extension opened its process-owned world picker. The development desktop selected Black River. The independent VM observer recorded `native_lab / level_main_menu_us19`, then `black_river / level_main_menu_us19`, then `black_river / level_us_01_01`. All three samples were authenticated, managed 0.2.6 sessions. The game retained its PID. The second state followed the picker action and a rotated grant. The third followed the separately invoked guarded Load Game workflow; its post-load screenshot showed the Black River garage. The bay was empty. Neither stock multiplayer recognition nor a moving remote actor was verified.

The candidate server runs `0c0727e`. The packaged selector is `eb73646`; the combined retail run is recorded in `19501c6`. On clean exit the development client files were restored byte-for-byte. Normal play changed the disposable campaign digest. The one-time permit expired as intended. [Evening trial and rollback](docs/entry-acceptance.md)

**Native entry candidate, December 2.** The 0.2.5 development PC authenticated from Steam, selected the previously designated disposable campaign through a separately invoked guarded menu driver, and loaded Black River. The post-load scene showed the parked truck. Docker independently confirmed the authenticated gameplay map. Independent candidate stack `dc8b711` additionally supports an atomic per-player switch between two differently mapped worlds. Game-side spawn and physics movement of a remote truck remain open. [Session boundaries and test evidence](docs/native-compatibility.md)

**December 2 release checkpoint.** The healthy native lab runs image revision `ae4a5d8` and serves generic Windows kit 0.2.4, SHA-256 `00ee4dcfb9057ad8a3355a2c2ffc99c4ca84887a9e281ba42569c7b6754be22c`. The extension is from `083c2e4` and the final Setup prompt from `644d24c`. Both lab and production portals rejected anonymous downloads and returned the expected package digests on authenticated download. Both services passed health checks. The existing production portal still serves 0.2.1. The complete suite passed 55 Python tests and the final Windows package passed its installation, Steam opt-in, transport, recovery and uninstall suite. The separate-account stock probe is ready in `f32be71`.

The development game exited normally, and the pretest client files were restored and hash-checked. Both temporary lab identities were revoked. The designated slot's current digest differs from the old companion ledger; no pre-launch digest was taken in this trial. Keep the restoration guard enabled and validate a fresh identity before a future checkpoint test.

**December 2 retail gameplay and recovery.** From the same normal Steam launch the operator selected disposable slot 2 through Load Game. Docker independently saw Black River match the assignment and received actual local chassis telemetry. During a 54.487-second replay from a separate enrolled driver, the running retail extension reported 101 of 102 source frames, matching the identifier, position, heading and derived orientation across 91 distinct positions. Frame 1 was missed. No visible remote actor was verified. After a real lab restart the same retail process lost and recovered authentication, remained in Black River and resumed sending gameplay telemetry with no operator action. [Retail playback verifier](tools/verify_native_replay.py) and [retail test details](docs/native-compatibility.md).

**December 2.** A real Steam launch of SnowRunner with the opt-in 0.2.4 extension entered a managed session on the isolated Linux lab. Independent Docker status recorded authenticated membership in `native_lab`, game build 26218478 and the retail main-menu map. No companion manager was running. The primary service continued on `cd47872` with client 0.2.1.

* **Stock control, `4888854`.** The observer received both Steam association and join callbacks. The stock game stayed at the main menu and the advertised endpoint received zero UDP datagrams during the 50-second window. Both processes shared an account.
* **Docker verification, lab image `96ec86d`.** Two synthetic players received both registered 3D transforms. Their checkpoint and vehicle ID survived an actual container restart, followed by a successful SQLite integrity check. A fresh production backup separately booted under both its original image and the candidate with networking disabled.
* **Identity and snapshots, `348d17f`, `72e0b4e`, `6859c5a`.** Tests cover address reuse, map and garage changes, independent owner bindings, concurrent join requests, refusal to displace a current player and restart recovery. The server suite passed 53 tests at the conditional-start revision. The full packaged 0.2.2 and 0.2.3 installation tests passed. Validation of the historical 550 m mismatch used a fixture.
* **Recorded replay, `d160e07`.** Two synthetic clients reproduced 102 of 102 retained positions and headings through v2 snapshots. The 54.487-second recording covered 145.204 m of peak displacement. Its orientation basis used yaw derived from the recording. The earlier real two-PC drive covered 113 fresh samples; the 102 frames are the retained subset.
* **Remote vehicle, `f8dd93a`.** In each retail script variant 12 selected lifecycle methods had bodies and two setters had declarations only. Live replica dispatch, independent movement readback and synchronized physics remain open.

**December 1 handoff.** One-way real-client movement and turning passed. Visible remote truck movement remains open. The 0.2.2 source adds signed, vehicle-scoped 3D orientation. The protocol change passed 45 Python tests and native parser tests. Two separately authenticated native test clients subsequently exchanged position and full orientation through the loopback service and dropped identity attribution on a chassis change. These tests used synthetic motion. The staged ZIP SHA-256 is `51219806c2d28ed1c8030ee07efb0c6f73001229c531aaef127de67b7b17df06`. Full 0.2.2 packaged acceptance remains pending because SnowRunner was running. Production remains on its verified 0.2.1 kit. The day/night clock is on the shared-world roadmap.

**Live turn on Black River.** In a subsequent drive, both retail processes reported the same Black River runtime map in the same managed world. With the development client connected throughout, the native receiver recorded 113 distinct signed peer samples spanning the drive, turn and stop. The final position was 145.20 metres from the starting point. Net heading changed 149.29 degrees. The maximum source-sample gap in that window was 717 ms and the last 16 positions stayed within 1.42 mm. A private copy of the trajectory is available for receiver development. This verifies live one-way transport. Reciprocal driving, rendering a remote truck and shared physics each require separate acceptance.

Both retail games joined expedition on Black River. The development game received over 1,900 signed peer samples. Its final receipt before disconnect remained within millimetres of the pre-drive reference. Docker subsequently measured a parked endpoint 44.22 m away with an approximately 80-degree heading change. The receiver missed that first drive. The subsequent live turn documented above closed that one-way capture gap.

The original saved CK1500 anchor was about 550 m from the gaming client's reported live chassis. Version 0.2.1 requires a fresh disposable-slot save and two matching live chassis observations before registration. The existing private checkpoint is preserved. The updated server and verified Windows package are deployed.

**Deployment evidence.** The baseline image was retained under its own tag on the Linux VM. An isolated process using a private copy of the SQLite database, server identity, enrollments and original Windows kit passed pinned TLS health and database integrity checks with networking disabled. The original production volumes stayed live during the rehearsal.

**Cross-machine acceptance using protocol clients.** Two temporary players on Windows independently selected the same world over pinned HTTPS, obtained separate vehicle IDs and exchanged signed position and heading in both directions. A repeated checkpoint write was idempotent and a conflicting stale write was refused. After the deployment replaced the container, a fresh session recovered the identical vehicle ID, position, full orientation and revision. The test revoked both temporary enrollments. Thirty-five regression tests passed inside the first alpha Linux image. The final Windows checkout passed 40 combined tests, including enrollment migration and isolation between managed and legacy peer sessions. The private portal served the verified 0.2.0 client ZIP.

**Windows package acceptance.** Version 0.2.0 introduces Connect, supervised disposable-slot autosave checkpoints and same-map peer readback. A packaged executable restored a fixture truck after restarting a service backed by SQLite. The licensed development client chose the deployed expedition world, selected its existing dedicated slot in retail and loaded the outdoor CK1500 in Black River. A prior Docker chassis reading agreed with frames of one saved CK1500 to the millimetre. The other candidate was over 571 metres away. After Docker restarted, the open game resumed acknowledged telemetry in about 3.46 seconds on the same truck and map. A short input test left the handbrake engaged with identical chassis coordinates. After normal retail exit, the supervisor saved revision 2. Docker restarted with SnowRunner closed. On reconnect the same registered CK1500 appeared outdoors in the dedicated slot. Independent saved anchor position and all nine saved orientation components matched revision 2 exactly. The settled live chassis was 3.75 mm from its pre-exit position. The truck was stationary before closing. A changed parking location after a real drive and reciprocal real-client movement still require separate evidence.

# Docker proof of concept

Linux VM, amd64, Docker Engine 29.10.1 and Compose 5.8.1. Commit `d5c65e5` built and ran as UID 10001. Docker reported healthy with the private UDP game port and both private HTTPS ports published. A timestamped verification world retained its custom clock and revision after a normal container restart. The server logged a graceful shutdown and subsequent readiness. World data and server identity use separate persistent volumes.

Cross-machine protocol check. A synthetic player on the Windows development machine enrolled over pinned TLS, reported map, client metadata and pose to the Linux VM over signed UDP, received its checkpoint, appeared in the authenticated dashboard, and lost access on revocation. The test detected a host clock difference of roughly three seconds. The enhanced protocol returns nonce-bound signed server time to calibrate telemetry without expanding its freshness window. The subsequent retail test is recorded below.

The Windows workstation downloaded the generic 0.1.0 installer from authenticated HTTPS and verified its SHA-256. The corrected signed-time protocol passed a separate cross-machine exchange, including session expiry and durable telemetry. Thirty-three tests passed in the non-root Linux image. On deployed commit `5227aba`, a licensed gaming PC on Steam build 26218478 authenticated with client 0.1.0. The dashboard showed the main menu, then North Port in Alaska. Consecutive chassis readings measured 10.74 m of movement and reported heading. The sensor does not identify the vehicle model.

While the service was stopped, an independent read-only volume query retrieved the Alaska checkpoint and SQLite quick_check returned ok. After startup the same game automatically reauthenticated and submitted 22 new heartbeats and 128 new poses by the time of observation. A separate licensed development client running 0.1.1 reported a Summer Proving Grounds chassis checkpoint, retrieved over authenticated HTTPS. The two games were on different maps. A separately enrolled test receiver retrieved three distinct signed telemetry updates from the real Alaska driver through the deployed relay. The newest sample was 265 ms old. Revoking the receiver left the driver connected. Initial Docker deployment acceptance passed. In-game restoration from this deployment and live truck replication require separate tests.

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

Receiver binding on the North Port retail client (development build 26218478). A read-only snapshot identified 21 truck listener/action pairs and one physics world. Each action led back to a truck which referenced that same action and listener, an addon model and a rigid chassis. One truck other than the locally controlled vehicle matched an eight-metre search around the final recorded addon position. Its chassis origin was 4.014 metres from that point, and its listener was one of three entries in the active world's listener table. This identifies a candidate at the recorded location within the retail session. The probe checks registration only. SnowLoader dispatches script ticks from the graphics Present callback. Applying a standalone pose during a verified physics update and demonstrating it in an independent session remain open.

Summer Proving Grounds receiver test, outside co-op. The test scene started in a CK1500 and a second CK1500 was spawned in clear view using Create. Three distinct truck chassis were present. The player truck had a Havok world and simulation island. Neither parked chassis exposed those links at the corresponding fields. The target near the observer matched within the one-metre search radius, but receiver binding stopped with 'Truck action is inactive'. SnowRunner owned zero listening TCP sockets in this scene. The Alaska replay was blocked before its first in-game pose. A local activation control is still needed to distinguish parking from other causes of the inactive action.

Summer Proving Grounds activation control. After the operator attached the winch and started the second CK1500's engine, the same receiver check found exactly one truck other than the locally controlled pickup within eight metres of the recorded spawn point. Its chassis was 1.394 metres from that point, its action referenced a live physics world, and its post-simulation listener was registered there. Before both interventions the target action was inactive. The experiment does not isolate which intervention activated it. No replay pose was applied.

Winched Proving Grounds control during standalone Alaska replay. All 4,209 recorded frames reached the diagnostic observer in the accelerated loopback test. The recorded anchor travelled up to 77.58 metres from its start. Concurrent readback of the bound pickup produced 575 chassis samples with 0.00064 metres maximum displacement and 0.00058 metres final displacement. The existing replay consumer and game probe are read-only with respect to the vehicle. This establishes the physical baseline while packets flow; a physics-step consumer has yet to apply a frame in-game.

## Phase 2 vehicle control

The unwinched CK1500 spawned 4.572 m from the player in Summer Proving Grounds had a registered physics listener after settling. The one-metre server movement test still needs a game-side command interface. See [native vehicle integration](docs/native-vehicle-integration.md).

Real session — local custom scenario. The retail client loaded the editor-packed yard into the previously empty slot 3 on the development PC. Both pickups appeared stacked at the boundary. Independent chassis readback measured 0.452 m separation and verified a physics world for each. Static inspection of the packed scene found two named trucks with spawn coordinates five metres apart. The cause of the discrepancy remains unverified. A separate editor source places the two trucks eight metres apart near the centre for a repeat. No server move was issued.
Static inspection of the second PC map package verified the player and replica spawn coordinates (4, 20.07843, 1) and (-4, 20.07843, 1). The retail client listed the centred yard in Custom Scenarios. Its slot picker now shows all four slots occupied. Loading this variant awaits permission to replace the first yard test in slot 3.

Real session, build 26218478. Loaded the centred yard in the approved development slot 3. Two independent surveys returned identical chassis coordinates for the player (4.348649, 20.563608, 0.992624) and the separate pickup (-3.656596, 20.709059, 1.000000). Both actions referenced a physics world. Separation was 8.007 m. These were stationary baseline readings before any server movement command.

Static inspection. Traversing declared member types, inherited fields and subclasses in the installed editor schema found the transform node via PropBlueprints.blueprints → BluePrint.nodes. The same traversal from the packed map's zone and objective settings roots did not reach that node. This test covers declared member paths and does not resolve native or external resource bindings. The retail initial, editor and boot package member names supplied no standalone blueprint or actor example. A public route for instantiating and triggering the actor property at runtime remains missing.

Real session, centred yard. The independent two-chassis observer sampled the uncommanded scene 80 times in four seconds after a one-second stationary baseline. Neither truck moved at the observed precision. The target missed the requested +X endpoint by 1.0 m; the observer returned a negative result. It retains the initial truck, action, listener, chassis and player identities during the readback. A positional pass requires a final two-second settled interval, target error at most 0.10 m, and at most 0.05 m player displacement throughout. It does not establish command causation or visual confirmation.

Live environment diagnostic. The retail client and the managed input helper had the same interactive session and medium integrity level (0x2000). There was no integrity mismatch in that measurement.

Transport test. A local standalone HTTPS instance issued an absolute one-metre +X target for the development replica. An enrolled client with a pinned certificate validated it for the named map, binding, build and current origin. Duplicate delivery was suppressed and mismatched bindings rejected. The check exercised the transport with an isolated test world. It did not invoke SnowRunner physics.

Authoring test. The stock PC map pack omitted two loose actor-property samples and both text controls. A separate authored Truck Delivery contract instead references the existing truck by ID and a one-metre alternate restart locator. The deployed test PAK retains the stock editor-generated terrain and adds the authored objective. Its compiled geometry contains the two truck IDs and the requested locators. Availability of the contract and original-chassis continuity must be tested during execution.

Unattended acceptance on the development PC. All eight requested transitions were observed. Pause and map used visible garage controls. The named existing slot 3 loaded from the main menu and the field survey found two active chassis 8.020 m apart. Focused Escape and M still failed from the outdoor yard in both windowed and borderless modes. No OSK key reached a verified gameplay transition before the operator interrupted Computer Use.

The initial contract package reproducibly stalled save-card previews. Restoring the original package restored the catalog. The corrected staging writer preserves the original raw ZIP filename separators and pads to the editor's 4096-byte boundary. Its zero-change rebuild matches the entire original file. The corrected contract's live catalog and movement checks are outstanding, and the original yard remains installed.

Real session, corrected package comparison. The aligned full contract again gave four blank save cards on two Load Game entries. With the same editor-compiled locators and the stock objective payload, all four cards populated on fresh launch and slot 3 loaded the parked trucks. This comparison isolates the failure to the objective payload in the tested package.

Real session, level identification. An independent loopback challenge to the installed game extension returned `mod_level_sr_center_yard`. Run `python server/level_session.py --expect-level mod_level_sr_center_yard --seconds 30` during a yard session to repeat the measurement. The SDK can retain a map name on return to menu. Active scene and chassis lifetime still require separate checks.

Real session, authenticated command receipt. In the locator-only yard the receiver verified the running game image, checked the original local and separate chassis, and polled a temporary standalone HTTPS server with enrolled credentials and a pinned certificate. The command began at the observed (−3657, 20709, 1000) mm and targeted (−2657, 20709, 1000) mm. The receiver validated it and suppressed its redelivery. The game-side movement callback remains missing. Verified one-metre moves: zero.
