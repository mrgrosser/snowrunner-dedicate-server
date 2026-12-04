# Development roadmap

## Native admission before vehicle control

The next acceptance gate is a licensed client with a game-issued local peer in an independently coordinated session, a recognized authorized remote participant and observable teardown. Status is **open**. Stock reference evidence now distinguishes actual gameplay membership from lobby and social-history events. [Admission gate](docs/native-session-admission.md#smallest-acceptance-test)

## Shared campaign milestones

The independent receiver can resolve an online owner's explicitly bound truck to a distinct loaded chassis in Black River. SHARED-3 still requires a native peer for the authorized driver, control of that chassis under the game's simulation and visible motion on the other client. [December 4 experiment](docs/vehicle-driver-authority.md#independent-driver-lookup)

The stock reference now covers a borrowed pickup's motion and retention after its guest leaves. Driver reacquisition was interrupted by a client crash. In isolated Docker testing, the same enrollment can leave, return and rebind one durable truck; a different enrollment cannot claim it. The next independent integration needs to create a valid native session and assign the authorized driver to the campaign-loaded truck on the receiving PC. [Vehicle and driver evidence](docs/vehicle-driver-authority.md) · [Docker grant and checkpoint test](docs/docker-ownership-reconnect.md)

Live multiplayer is the current priority. A licensed stock co-op host saw a campaign-loaded CK1500 become active, move and turn, then stay parked when the guest left. The guest saw the host's stationary Fleetstar. Independent Docker admission has yet to produce the native co-op context that supplied this behavior. [Stock reference and independent milestones](docs/live-multiplayer-lifecycle.md)

| Gate | Acceptance | Status |
|---|---|---|
| SHARED-1 | One retail client loads its own pickup and another owner's stationary pickup at their saved positions. The receiver retains control and reconnects without duplication. | Passed with two genuine CK1500 records in the prepared Black River campaign on 0.2.11. |
| SHARED-2 | Two licensed PCs each park their own truck and see the other's parked truck on return. | Passed in Black River with two stock CK1500s. The development PC matched both physical chassis. The gaming PC saw the offline pickup beside the garage doors and retained its own registered truck. |
| SHARED-3 | The offline owner returns and takes control of their existing truck without duplicating either vehicle. | Open. |
| SHARED-4 | Two connected players independently drive and see updates to both native vehicles. | Failed the two-PC trial. The gaming PC showed the development pickup stationary at its saved spot. The development PC received the gaming pickup's changing position, but the truck never appeared. |
| SHARED-5 | Both players leave, Docker restarts and the returning players recover the same shared world. | Open. Two stored profiles and one shared watchtower survived a physical restart. A separate single-player licensed return recovered the balance after an equipment sale. A two-owner retail return with both vehicles, positions and profiles still needs verification. |

## Bring an existing campaign

A player with four occupied Steam slots must be able to select any one of their
existing campaigns and join the shared world without freeing a slot or starting
over. The 0.3.0 client can make a verified private copy of an occupied slot and
temporarily mount it with the game and Steam closed and app Cloud disabled.
Acceptance requires retail Load Game to recognize the selected campaign
and the original campaigns to remain recoverable. The disposable Black River
slot and stock CK1500 remain the scope of the current parking proof.

Test each source slot, including slot 1 and a progressed campaign outside Black
River. Compare rank, money, owned trucks and upgrades, garage and warehouse
inventory, map discovery, contracts and tasks before joining and after leaving
and rejoining. Verify that the other three campaigns keep their contents.
Test two players who arrive with different progress on the same contract. The
import must account for that conflict and prevent duplicate rewards or silent
loss of progress. The first operator-approved source seeds the world. Later
imports supply only personal progression. Use expected revisions, retain
conflicting inputs and reject conflicting writes. Only verified monotonic tower
discoveries currently merge. Contract write and reward semantics still need
retail evidence. [Supported state and exclusions](ARCHITECTURE.md#campaign-ownership-and-import)

## Persistent multiplayer acceptance

| Gate | Acceptance |
|---|---|
| PERSIST-1 | Two distinct enrolled players register and update vehicles. Both ownership and pose survive their departure. |
| PERSIST-2 | With all leases gone, restart the isolated Docker service and recover the same world settings, vehicle IDs and poses. |
| PERSIST-3 | Reauthenticate, reconcile the client binding and recover the existing checkpoint. Reject stale or foreign updates and verify that the retail client restores the same native vehicle without duplicate deployment. Verify configuration only where client evidence supports it. |
| PERSIST-4 | A new player gets the current map registry with vehicles from online and offline owners. Check the revision cursor, map isolation and enrollment ownership. |
| PERSIST-5 | One verified experimental route prepares a reserved campaign before normal map loading. SHARED-1 passed for the tested offline CK1500; dynamic entry and other configurations remain open. |
| PERSIST-6 | Two real SnowRunner clients independently join the persistent world, drive their own vehicles and visibly observe each other's vehicles. |
| PERSIST-7 | A parks and leaves. B stays or joins later and sees A's vehicle. A returns and resumes control of the same vehicle without a second entity. |

Use [current results](PROGRESS.md) for evidence. PERSIST-5 through PERSIST-7 require native game observations. Shared progression and physical interaction with offline vehicles follow basic multiplayer persistence.

## Earlier playable proof of concept

| Gate | Status |
|---|---|
| POC-A, code to playable Black River | Passed with the 0.2.7 and 0.2.8 extensions. In 0.2.8 the game registered the CK1500 and Docker supplied its complete transform to an independent observer. |
| POC-B, two connected retail clients with independently registered vehicles | Open. Two compiled extension transports exercised the code and entity protocol against Docker. |
| POC-C, visible game-owned remote CK1500 | Partial. An authenticated Docker lab command created a visible, separately registered CK1500 at one surveyed Summer Proving Grounds pad through the stock catalog. Automatic remote-player association and creation during ordinary gameplay remain open. |
| POC-D, remote movement and turning | Open. Requires visible motion of the remote retail actor and independent readback. |
| POC-E, independent driving | Open. Requires two simultaneous real players. |
| POC-F, two-player reconnect and recovery | Open. Previous checkpoint tests cover individual components. |

## Crossplay and independent world codes

| Gate | Required demonstration | Current evidence |
|---|---|---|
| RE-1 | Fingerprinted executable, native inspection, cross-references and decompilation | Retail build 26218478 and its matching PROS SDK inspected. |
| RE-2 | Native code creation and resolution through the service boundary | Static party generation, use and callback paths identified. A correlated retail lifecycle trace is pending. |
| RE-3 | Authorized headless registration accepted by retail matchmaking | Open. No independent service registration established. |
| RE-4 | Enrolled client exchanges a project code for an authenticated Docker world session | Passed in the licensed retail title process with 0.2.7. Docker independently observed the destination-world heartbeats. |
| RE-5 | Normally launched game enters the assigned world from the integrated connection workflow | Title assignment passed. The code trial ended before map load. |
| RE-6 | A game-owned remote vehicle visibly moves from server-distributed state | Open. The static revive/reinitialization reference does not establish a physics-tick operation. |
| RE-7 | Two licensed players visibly interact in one persistent Docker world | Open. |

## Native compatibility

| Gate | Exit evidence | December 2 status |
|---|---|---|
| N1 | New controlled native-session experiment plus remaining contract | Private association independently read back, stock warm launch observed. Boundary and next control documented. |
| N2 | Stock game recognizes independent session | Open. A separate Steam observer received the join notification. |
| N3 | Retail game enters the server-assigned world | The player-facing picker switched a real retail title-screen session from the Alaska assignment to Black River. The managed development driver then loaded the matching campaign in the same process. Packaged automatic entry and shared native simulation remain open. |
| N4 | Correct active, owned vehicle survives switching, map change, restart and mismatch | Regression, packaging and stale-identity rejection verified. Real two-client vehicle switching and recovery remain open. |
| N5 | Independently observed remote truck movement inside retail | Open. Native level-pool, ownership and remote lifecycle evidence identifies the missing integration point. |
| N6 | Verified private deployment, automated recovery, versioned Windows build and prepared player test | Passed for the isolated 0.2.4 development release. See [test and release evidence](PROGRESS.md) and the [acceptance queue](TASKS.md). |

## Playable alpha

| Milestone | Retail exit criterion |
|---|---|
| A | Passed on the licensed development PC. The Windows client chose expedition, loaded its dedicated Black River slot, registered the identified CK1500 and sent authenticated live state. |
| B | Recover the same parked vehicle and orientation after disconnect, Docker restart and reconnect. |
| C | Two real games in the same world each receive the other driver's changing position. |
| D | Render and update the actual remote truck in the running game. |
| E | Drive in both directions with independent controls and verify parking, reconnect and restart recovery. |
| F | Verify synchronized day/night time on both retail clients during play and after reconnect. Validate shared discoveries, mission progress, ownership, condition, configurations, cargo, trailers and garage contents individually in retail. |

| Docker priority | Exit criterion |
|---|---|
| POC-1 | Healthy Linux container, network listeners and durable state across restart. |
| POC-2 | Private authenticated administration from a second machine, including enrollment, settings, backup and diagnostics. |
| POC-3 | One versioned Windows installation and removal path, with credentials and build checks. |
| POC-4 | A real licensed client authenticates to the VM, reports its map and truck, disconnects and reconnects. |
| POC-5 | A disposable client campaign recovers supported world and vehicle checkpoints after a server restart. |
| POC-6 | Two live clients interact with the same persistent world. Resume vehicle simulation dispatch against the Docker service. |

The initial Docker deployment passed on revision 5227aba. POC-1 and POC-2 passed on the VM. POC-3 has a tested Windows package. POC-4 passed with a licensed gaming PC, including automatic reconnect. The vehicle model name remains unknown. POC-5 has durable checkpoints and closed-game restoration tooling. Its Docker-to-retail restoration test remains open. POC-6 requires game-side execution and independent visual verification.

Earlier milestones and their evidence follow.

| Milestone | Acceptance test | Status |
|---|---|---|
| 0. Baseline | Identify retail build, reproduce validation and prior inspector tests, initialize Steam client | Complete |
| 1. Session architecture | Two licensed clients exercise private create, join, guest leave and host exit. Identify discovery and world authority | In progress |
| 2. Connectivity | Independent host exchanges identifiable application state with an actual client and handles reconnect | PC extension verified locally and on a second PC. Stock join remains open |
| 3. Persistence | Transactional world and entity model survives restart | Complete, including copied retail garage descriptor |
| 4. Replication | Real truck moves, disconnects and returns at committed transform | Passed at load on the remote Steam client with the checkpoint extension. Live movement remains open |
| 5. Multiplayer | Two independent players interact with the same persistent world | Open |
| 6. Ownership | Two players retain individual fleets and equipment without duplication | Open |
| 7. Empty world | Last player leaves, host survives restart and next player recovers world | Open |
| 8. Administration | Authenticated remote status, access management and backup controls | Open |
| 9. Operations | Deploy and recover on a clean GPU-free host | Open |
| 10. Alpha | Real-client regression tests and 24-hour stability run | Open |
