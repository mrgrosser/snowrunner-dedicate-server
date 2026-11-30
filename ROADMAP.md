# Development roadmap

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
