# Native crossplay code boundary

## Reproduce the static checks

Steam build 26218478. SHA-256 digests of the installed files:

| File | SHA-256 |
| --- | --- |
| SnowRunner.exe | d46623b23808d19a40f7ebeec15332d11f97317637ec4d4e072a501bc78a77c8 |
| pros.sdk.x64.dll | 6139903904312820db05a6941115ffe5872d8d2a194425677cbbe2d424962614 |

Run `python tools/inspect_crossplay_calls.py <game-directory>` with pefile 2024.8.26. It checks seven ordered call sequences against the release, profile and debug script bodies and matches six executable imports to exports in the specific installed SDK. It emits names and counts. `tools/inspect_native_session.py` provides the complementary signature inventory.

REA MCP opened the installed executable and independently returned the same digest. REA CLI 7.0.0 doctor confirmed its client registration. A scoped engine environment reported Ghidra 12.2 available with Temurin JDK 25.0.5.1+2. A persistent headless Ghidra project under the ignored build directory contains the executable and its shipped SDK. The already-running MCP process initially had no configured Ghidra provider. Ghidra headless decompiled the SDK functions. Capstone 5.0.6 independently decoded a direct call from the session-join export to its extended session-join implementation. Frida 17.5.1 enumerated the local device. No process attachment was required.

The project is `build/native-session/Retail26218478.gpr`. Its companion database, private Ghidra output and extracted toolchain live under the same Git-ignored build tree. Existing `inspect_physics_frames.py`, `inspect_vehicle_netsync.py`, and `observe_truck_bodies.py` cover vehicle diagnostics. `observe-session.ps1` records per-process TCP state counts, UDP bindings and selected loaded libraries. These counts cannot identify a completed invite callback.

The REA CLI also ran a full Ghidra decompilation of `hydra5_party_join_code_generate` in a separate engine process. Its returned evidence identified the SDK digest above, provider Ghidra 12.2, operation `procedure_pseudo_code`, and the same object-validation failure branch as the private headless project. The CLI and engine can perform scoped native analysis without restarting the desktop app.

## Script execution paths

The inspector resolves bytecode call operands against each module's member import table. It requires an unambiguous member name in the checked call subsequence. Sequence records describe compiled instructions. A branch can skip instructions at runtime.

| Method | Ordered dispatch within the method |
| --- | --- |
| Code-entry popup, Connect | GetMatchmakingSession → GetCrossplayPartyController → AcceptInviteByCodeAsync |
| Crossplay controller, AcceptInviteByCodeAsync | GetParty → GetInvites → AcceptInviteCode → AddCallbacks |
| Crossplay controller, HandleJoinableChanged | GetParty → GetInvites → GetInviteCode → AddCallbacks |
| Crossplay controller, GetActiveInviteCode | GetParty → GetInvites → InviteCodeGetActive |
| Crossplay controller, ResetInviteCode | GetParty → GetInvites → ResetInviteCode |
| Host startup, RequestStartServer | SetServerAddress → RequestHostServer |
| Guest connection, ConnectToServer | SetServerAddress → RequestConnectToServer |

## Native and service evidence

The executable directly imports the PROS SDK's Hydra party join-code generation, reset and use functions. It separately imports Hydra matchmaking session creation, session join, session status and TURN request operations. Its EOS imports include account authentication, ownership, presence and friends. The executable's normal import table contains no EOS Sessions functions. Dynamic loading and indirect use through other components remain possible.

Ghidra decompilation of the three party-code wrappers shows a shared check that an incoming object belongs to an SDK-managed collection. The wrappers retrieve a common interface and dispatch three distinct operations. The use operation also processes the supplied input. This check establishes an SDK object-lifetime dependency. It does not establish entitlements or identify an available service account type.

The shipped SDK contains separate typed party and matchmaking-session join-code message families. The retail executable directly imports the party-code family. In the SDK's embedded schema, the party generate response has no declared fields, a party update has a join-code field, and the use response contains a correlation ID. The schema also describes join codes on gameplay-session data. Together with the script's generation callback and active-code getter, this supports an asynchronous party invitation path. Which notification delivers each visible UI update still requires a retail trace. There is no evidence here that the stock code box accepts arbitrary world IDs or network addresses.

## Server and standalone SDK surfaces

The installed SDK exports 475 named operations. The retail executable directly imports 104 of them, including Steam and Epic user connection functions. Its import table contains zero names from the `hydra5_server_` and `hydra5_standalone_` families. The SDK nevertheless exports server creation, activation, pending-client acceptance, standalone creation, standalone code connection and server-session data operations. Their existence warrants investigation of service identity and distribution terms.

Ghidra decompilation shows that the standalone code operation requires an initialized standalone object. Its creation predicate and the server creation predicate test different object slots in the SDK context. The stock party-code operation looks up a supplied object in a collection and dispatches through a party-facing interface. The standalone operation dispatches through the dedicated standalone object. No call between these two code paths was observed in those wrappers. The two APIs sharing the word “code” does not establish that their code namespaces or permissions coincide.

No inspected artifact establishes public enrollment for either server surface, permission to redistribute the SDK, or a working independent login for SnowRunner. The exposed symbols identify a technical distinction without proving that enrollment is impossible. A developer-named user connection operation is not evidence of a project service identity.

### Creation, activation and observation in retail

Ghidra decompilation of ten further SDK operations showed that both creation functions check *both* mode slots. Either occupied slot rejects a second creation. They represent mutually exclusive modes within this SDK context. Creation and activation are separate operations. The server activation predicate, lifecycle notifications for game started and finished, and client acceptance all require the server slot. Client acceptance delegates to a subordinate interface. Standalone session-data submission and standalone code connection require the other slot. These wrappers implement service-facing lifecycle and admission operations. They provide no evidence that the SDK runs the SnowRunner map, server simulation or truck replication.

The executable's delay-import table contains compiler, texture and Steam libraries. It adds no PROS functions. Searches of the installed executable found neither SDK role prefix as plain ASCII or UTF-16LE, while the party-code and matchmaking-session prefixes were present in ASCII. These are bounded static checks. They cannot exclude computed symbol names or calls routed indirectly through the SDK.

For an independent runtime check, run `python tools/observe_pros_roles.py` from 64-bit Windows with pefile installed while the licensed development game is running. The observer locates the loaded SDK, checks its digest and verifies both exported predicates' machine code against disk. It samples the same two object-presence conditions as those predicates, using read-only process access. It reports three booleans per sample and makes no game or SDK calls.

In one running retail process with Steam, EOS and PROS loaded, the observer recorded an initialized SDK and both role-presence predicates false in three samples over two seconds. This establishes that loading PROS and initializing its SDK can occur with both special host modes inactive. The running client's menu, party membership and map were not independently attributed during this interval. Repeat the observer across a separately confirmed retail session transition to test whether either role appears temporarily.

### Does PROS start the simulation?

On the SDK build identified above, three further wrappers were decompiled from the local Ghidra project. The server signaling-connect wrapper checks the SDK context, selects an existing server or standalone role object and delegates through its interface. With neither role object it returns an error. The standalone plugin-endpoint getter requires the standalone object and returns endpoint information. The server game-map tag setter passes a string to its server-role object. None of these wrapper bodies starts a SnowRunner level, installs the gameplay replication protocol or creates a truck. Their indirect callees are a limit of this result. No account operations or signaling requests were executed.

A read-only inventory of the running isolated Linux image identified x86-64 Linux and the project's Python host. No SnowRunner, PROS, Hydra5 or MrNet-named native host, library or SDK header appeared under the app, local library or optional software directories. This check establishes the contents of the inspected installation only. Saber's public description attributes stock hosting to a participating player. The public account portal lists player-facing SnowRunner services. Neither page supplies a dedicated runtime or host enrollment contract. [Connection model](https://support.saber.games/hc/en/snowrunner/articles/snow-runner-connection-issues-8) · [Account portal](https://saber.games/)

## What remains to verify

The UI and SDK evidence identifies a party-level invitation boundary. The static host and guest code establishes separate transport-initiation steps. It does not establish a complete successful runtime sequence linking the two, a public third-party service identity, or the code issuer's deployment policy. No service-side traffic was generated in this investigation.

The next native experiment is a count-only observation of a licensed private session during party generation, guest acceptance and world load. Compare SDK party-update, matchmaking-session and transport events against native UI transitions. Retain operation names and ordering without request arguments, code values, session identifiers or credentials. A stock Docker join still requires an authorized registration path and verified game-side session entry.
