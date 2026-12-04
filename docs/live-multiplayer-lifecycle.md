# Live multiplayer and returning truck ownership

The December 3 licensed two-PC trial failed simultaneous driving. The gaming player saw a pickup stay beside the KEEP CLEAR doors while its owner drove to the cable spools. The development player never saw the gaming player's pickup. Each of two development-side surveys found 25 chassis and placed the nearest non-driver more than 60 m from the incoming peer position. On earlier launches both clients had seen a foreign **offline** parked pickup. That earlier result establishes what the campaign loader can realize on entry. [Retail trial record](../PROGRESS.md)

## Path A — game-managed multiplayer

Saber describes stock co-op as peer-to-peer with one player's PC hosting. Steam documents lobby discovery and the subsequent transition to gameplay as separate application responsibilities. A licensed reference host saw a guest and their ZiKZ on its roster and map. After the guest left, the ZiKZ disappeared from the host's map and vehicle list. This establishes a real guest lifecycle under a retail host. Docker project-code admission and Steam invitation delivery have separate evidence. Independent native session admission remains unverified. [Saber connection guide](https://support.saber.games/hc/en/snowrunner/articles/snow-runner-connection-issues-8) · [Valve matchmaking and lobbies](https://partner.steamgames.com/doc/features/multiplayer/matchmaking) · [Stock session observations](../PROGRESS.md)

Prior static inspection of Steam build 26218478 found that the co-op host starter obtains its level and world from the host save. The retail multiplayer session initializes its region, entity manager and client. The connection manager installs the replication protocol, and the readiness path uses its spawn policy for initial entities. A replicated truck descriptor and owner feed the game-owned truck entity, which can create the physical truck and its replica controller. Ghidra diagnostics and the shipped scripts support these relationships. The exact callbacks taken during a given retail join remain unknown. [Native lifecycle findings](native-vehicle-integration.md) · [Session lifecycle](session-lifecycle.md)

Docker owns the canonical campaign, enrollments and revisions. A licensed retail host launching a reconstructable working copy can serve as a reference for the stock lifecycle. The target topology requires an independent Docker gameplay host. It still needs a legitimate game-side session and replication integration. The reviewed public material supplies no such interface. [Compatibility paths](native-compatibility.md)

## Path B — reuse a campaign-loaded truck

The existing launcher selects foreign parked descriptors before retail opens the map. The installed live receiver records incoming poses. The inspected extension interfaces provide game state and a render-driven callback. An ownership-aware operation for submitting a pose to the receiver's game simulation has yet to be identified. Saber's modding guide documents authored truck placement and activation in the map editor. [Campaign preparation](../client/poc/automatic_campaign.py) · [Native interface inventory](native-vehicle-integration.md) · [Saber truck authoring](https://expeditions-guides.saber.games/map_modding/creating_a_map/trucks/adding_trucks/)

The shipped scripts contain a mechanism for associating an existing truck with a network entity. Its verified callers use multiplayer context. The creation callback selects trailers, and other callers use the current player's truck, garage exit or a gateway. Applying these findings to a foreign parked CK1500 requires an independently verified owner-scoped adoption operation and a game-owned simulation callback. Classification as parked, a matching position, or an incoming packet supplies neither. The shipping client's implementation does not perform that handoff. [Existing-truck sharing findings](native-vehicle-integration.md)

## Read-only handoff measurement

The lifecycle summarizer now follows one non-driver chassis present in the first survey. The previous arrival count omitted the parked copy because that copy already existed. Keep the game build fixed and capture with the existing lifecycle recorder. Select the private first-survey actor alias using an independently checked saved vehicle identity and enrollment. If several candidates fit, mark the target unknown. A survey alias alone has no owner information. [Capture tool](../tools/capture_retail_lifecycle.py) · [Saved identity comparison](../client/poc/association.py)

For an existing private capture in PowerShell, substitute its checked integer alias for `N`.

```powershell
Get-Content -LiteralPath .\private-capture.jsonl | python tools/summarize_retail_lifecycle.py --baseline-actor N
```

The report gives the number of surveys containing the same chassis, the number verifying its registration in the player's physics world, its presence in the final survey and its greatest sampled displacement from the initial position while registered there. A null distance means no eligible sample existed. An alias ends at its first sampled disappearance. A replacement receives a new alias and counts separately if registered on arrival. Events between surveys may be missed. Screens from both players are required to establish visible movement, stopping and turning. The tool reads only the supplied capture and emits no raw positions or actor IDs. [Summarizer](../tools/summarize_retail_lifecycle.py)

**Archived licensed solo control, reanalyzed December 3.** Three complete surveys contained 25 baseline chassis. One was the registered local driver. The other 24 lacked registration in the driver's physics world. A selected non-driver persisted for all three samples and returned zero registered samples and null eligible displacement. No peer joined this control.

**Automated fixtures.** The tests cover a stationary baseline target, a registered move of 3 m, a larger change while unregistered, and a disappearance followed by an address reuse. The later arrival leaves the first lifetime's distance at 3 m. Selecting the driver, selecting an actor absent from baseline or using an incomplete capture fails. [Regression tests](../tests/test_retail_lifecycle.py)

## Next retail acceptance

During the December 3 stock private co-op test, the host switched to a green Fleetstar so that the identified CK1500 beside the garage doors became available to the guest. The target's saved pose and orientation uniquely matched one non-driver chassis before selection. The host saw that pickup drive into view. The guest reported seeing the Fleetstar before leaving. On departure the host saw the guest badge disappear, while the pickup remained parked and its chassis ceased to be registered in the host's local physics world. These observations establish a parked-to-driven-to-parked transition under retail co-op. The observer's earlier seat changes required separate capture segments. [Session observations](../PROGRESS.md)

### Stock co-op control for an already loaded pickup

The development PC hosts a private **Start Co-op** session on the protected Black River slot 2 working copy. The host remains in the same CK1500 throughout. The target is the second, already parked CK1500 identified in the prelaunch parking ledger. Stock **Change Truck** has an approval path keyed by the selected truck's global ID, followed by a temporary driving claim. Whether a guest can obtain that claim for this campaign-loaded pickup is the question. The Docker identity in the prepared map supplies provenance. Native co-op supplies the session and controller for this reference. [Verified stock selection path](truck-handoff-control.md)

1. The host operator verifies the game build, backup and working-copy ticket, enters a private game through stock co-op, and keeps the target and host vehicle visible. Start the receiver capture with a new private JSONL and a new phase file before the guest joins. Start the separate fresh-log readiness measurement at the same time. Use the official private game invitation for the licensed guest. [Readiness evidence and interpretation](session-readiness-control.md)
2. Record the first complete host chassis survey. Match both native saved vehicle identities and orientations to that survey using the copied prelaunch map and matching ledger. If either match is ambiguous, retain the screen observations and record physical identity as unresolved. The tool outputs two capture-local aliases.
3. Mark the guest joining, choosing **Change Truck** on the parked pickup and obtaining or being denied control. On success, hold still for two complete surveys, drive straight, then turn and stop near a distinct landmark. Hold each final pose for two complete surveys. The host stays parked. Record both screens and observe which player controls each truck.
4. The guest switches away, disconnects, rejoins the same private session, then attempts to reclaim that pickup. Repeat a short, visible drive and turn on success. Record the truck count and control state after release, departure and return. If the game refuses selection, record the exact UI result and whether the truck remains visible. Do not force a state change.
5. Compare fully observed windows. Preserve the original actor's lifetime and any replacement actor separately. A gap between complete surveys leaves continuity unresolved. A replacement can count toward a successful handoff only if independent evidence links it to the same logical truck and shows a single controllable representation. Close the private session, restore the slot, compare the account files and verify Steam Cloud after cleanup.

Run these host-side commands in PowerShell 7, using local paths and private outputs.

```powershell
python tools/capture_retail_lifecycle.py --reader-dir $reader --backend-log $stockLog --seconds 900 --phase-file $marks > $capture
# From a second terminal, mark transitions as they happen, e.g. the start of a turn.
python tools/mark_retail_phase.py $marks turn
python tools/identify_handoff_baseline.py --map $mapCopy --ledger $ledgerCopy --capture $capture
Get-Content -LiteralPath $capture | python tools/summarize_retail_lifecycle.py --baseline-actor $targetAlias --phases
```

Record invitation delivery, stock co-op roster entry, loaded map, attributed vehicle/controller and corresponding visible movement independently. A silent backend log contributes no replication-readiness value. A stock control result informs the integration choice. SHARED-3 and SHARED-4 still require the independent Docker topology.

### Independent-server milestones

1. Before involving the second player, identify a supported owner-scoped integration for the selected topology. For Path A, first establish an independent game-managed admission and replication interface. Use licensed stock co-op as a separate reference when a particular lifecycle transition needs comparison. For Path B, first identify a supported way to adopt the authenticated peer's truck and apply its updates on the simulation thread.
2. Start the receiving survey before the owner returns. Bind the existing parked truck to the canonical vehicle and owner with the same map revision. During the join, record which chassis survives or disappears, any replacement, and whether two representations coexist. Keep the local driver under local control. Ambiguous ownership or a survey gap leaves that portion unverified.
3. With the two clients on the same loaded map, have each owner drive, turn and stop while the other observes. Record both screens, receiver-side chassis movement and the owner's association. Disconnect, reconnect and repeat the observation by canonical vehicle ID. Record invitation delivery, native entry, loaded map, attributed physical state and visible movement individually. SHARED-3 and SHARED-4 remain open.
