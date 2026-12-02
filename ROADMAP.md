# Development roadmap

## Crossplay and independent world codes

| Gate | Required demonstration | Current evidence |
|---|---|---|
| RE-1 | Fingerprinted executable, native inspection, cross-references and decompilation | Retail build 26218478 and its matching PROS SDK inspected. |
| RE-2 | Native code creation and resolution through the service boundary | Static party generation, use and callback paths identified. A correlated retail lifecycle trace is pending. |
| RE-3 | Authorized headless registration accepted by retail matchmaking | Open. No independent service registration established. |
| RE-4 | Enrolled client exchanges a project code for an authenticated Docker world session | Windows extension transport redeemed a private code and verified the new world over signed UDP on the VM. |
| RE-5 | Normally launched game enters the assigned world from the integrated connection workflow | The code control ships in experimental client 0.2.7. Verify game entry separately from title assignment. |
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
