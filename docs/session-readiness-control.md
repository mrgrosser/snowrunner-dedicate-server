# Stock session readiness control

On Steam build 26218478, the retail truck replication handler can log the value of its initial-entities-loaded flag when it receives a host truck. A false value and a true value describe different states of the receiver at that instant. Prior static inspection connected the flag to the initial-entities-spawned notification and to the multiplayer loading-screen predicate. The game registers a separate notification for permission to spawn. A capture may include several trucks or sessions, so a pair of flag values alone cannot establish timing or entity ownership. [Stock lifecycle findings](native-vehicle-integration.md)

Valve documents lobby membership and the subsequent connection to a game as separate stages. Saber describes SnowRunner's stock co-op as a session hosted on a player's PC. The licensed reference in this project saw the guest truck on the stock host's map and saw it disappear after the guest left. Three previously retained development lifecycle windows each recorded zero fresh backend-log bytes. The joined reference's initial-entity flag and the dedicated candidate's flag both remain unknown. The reviewed public documentation supplies no SnowRunner interface through which an independent service can initialize this replication system. [Valve matchmaking](https://partner.steamgames.com/doc/features/multiplayer/matchmaking) · [Saber connection guide](https://support.saber.games/hc/en/snowrunner/articles/snow-runner-connection-issues-8) · [Retail reference](session-lifecycle.md)

## Paired capture

For a stock co-op host, the earliest **in-world** admission witness established by the December 3 capture is the HUD's other-player join notification. Record its appearance while the host is on the intended map. On the guest, separately record leaving the loading screen and reaching the intended map. Truck motion is a later observation. The guest's earlier successful entry produced both a host notification and a drive visible to the host. On reconnect the guest appeared on the roster and then crashed before a second drive. [Licensed session record](../PROGRESS.md)

December 4 static checks traced two independently sourced join observations in all three retail variants. The recent-player backend log follows changes to the matchmaking game session's member list. The in-world HUD subscribes to the gameplay user-data manager's join and leave events. On the stock host, that manager subscribes to its user-data synchronization object, stores the incoming data under the peer ID, and publishes that ID. The HUD filters out the local ID and uses separate localized messages for join and leave. This makes the host notification evidence that another player's data reached the gameplay session. Guest loading completion, vehicle creation and vehicle control each need their own evidence. [Membership inspector](../tools/inspect_session_membership.py)

The incoming replication gate also has a distinct lifetime. Session initialization with multiplayer data enables incoming events on the connection manager's installed replication object before telling the client it may request spawning. During session termination, when a host object exists, the game re-enables incoming-event dropping before it asks that manager to disconnect. Entity-manager termination unsubscribes both ownership-request and ownership-result callbacks from its ownership synchronization object. These checks describe whole-session teardown. An individual guest can leave while the retail host continues running. [Guest lifecycle inspector](../tools/inspect_guest_lifecycle.py) · [Membership inspector](../tools/inspect_session_membership.py)

Start the observer on the receiving PC before the licensed guest joins a normal private co-op session. Record the same duration, map and receiver role during the candidate trial where possible. Store the outputs in a private working directory. Give one operator control of the retail desktop. If a licensed reference or candidate join is unavailable, leave its result open.

```powershell
python tools/inspect_session_readiness.py capture "$backendLog" --seconds 120 > "$privateDir/reference.json"
python tools/inspect_session_readiness.py capture "$backendLog" --seconds 120 > "$privateDir/candidate.json"
python tools/inspect_session_readiness.py compare "$privateDir/reference.json" "$privateDir/candidate.json"
```

Each capture skips existing log contents, follows complete new records, and emits counters plus log availability, bytes and requested duration. It recognizes the retail truck category, the explicit boolean values and their numeric forms. Private player identifiers, truck identifiers, paths and raw messages stay out of the report. A capture stops at 16 MiB of fresh input, and the comparison flags that limit.

| Observation | What the retail evidence establishes |
|---|---|
| `recent_player_joined` | The stock player-join message appeared. The replication flag requires its own observation. |
| `false_observed` | The receiver logged a host-truck event while it reported initial entities pending. The observation applies at the event time. |
| `true_observed` or `true_and_false_observed` | At least one stock host-truck record reported initial entities loaded. A visible peer chassis and its motion require separate observations. |
| `file_unavailable`, `no_fresh_bytes` or `no_recognized_flag` | The capture supplies no recognized value. Ordinary stock co-op can have a silent backend log. |

Keep callback delivery, managed session entry, loaded map, peer identity and visible movement as separate results. A comparable positive reference can identify a reported readiness difference. An empty control window leaves that distinction unresolved.

## What can corroborate a successful truck handoff

The installed English localization includes a recovery warning specific to driving a truck owned by another player. In all three shipped script variants, the recovery popup's `CreateData` method fetches the current truck, calls `IsOwnedByUser` and conditionally selects this warning. The HUD also contains a separate garage-entry restriction for a borrowed truck. The December 3 guest screenshot showed the garage restriction on the approach to the garage. The recovery popup remains unobserved. [Stock Change Truck flow](truck-handoff-control.md) · [Licensed observations](../PROGRESS.md)

A read-only Ghidra check verified the saved project's executable digest against Steam build 26218478. Its mapped executable yielded zero exact ASCII or UTF-16LE occurrences for `RequestTruckOwnership`, `FinishChangingTruck`, `SetCurrentTruck`, `OnTruckClaimed` and `OnTruckReleased`. Those verified script labels therefore supplied no native executable reference to an approval or refusal dialog. The recovery warning above is grounded in the shipped UI scripts and localization.

## Driver input and the receiver's physics world

In the stock December 3 control the host remained in the stationary Fleetstar. The host observer matched the parked CK1500 to its saved pose before selection, then measured the same sampled chassis registered in the host's physics world with 60.7 m of displacement. After the guest left, the host saw the pickup stay parked and its registration end. The guest's garage warning independently showed that they were driving a borrowed truck. Together these observations establish guest-to-host movement under the retail host. Neither machine recorded which process computed the authoritative physics step. [Observed sequence](live-multiplayer-lifecycle.md)

Read-only checks of the release, profile and debug bundles distinguished three game operations. Changing the current truck sets the target of local steering and pedal input. A driving claim and its release change one tracking-reason entry. Entering or leaving proximity uses a different entry, and removing a winch affects a third. The controller's tracking update reads local and remote tracking reasons and checks synchronization ownership. A registered chassis is therefore a useful receiver observation; identifying an active driver also requires the seat assignment and witnessed driving response. [Stock input checks](../tools/inspect_stock_driver.py) · [Driving claim checks](truck-handoff-control.md)

The matching executable contained two ASCII diagnostics naming `SetAsRemotelyControlled`. One says the operation cannot be called for the current truck. The other reports a truck's remote-control setting. The read-only Ghidra project had zero recorded references to either string start. The messages distinguish the current input target from a remotely controlled truck; their presence gives no runtime call trace or demonstrated way for Docker to assign control.

To test return of control, keep the receiver's driver seat fixed during each capture segment. Record the guest relinquishing the identified CK1500, the next driver selecting it, and a second deliberate turn visible on the other screen. Compare guest departure while the retail host stays in Black River with the separately observed orderly host exit, which ended the session on both screens. Host-independent driving remains open. [Stock host exit](session-lifecycle.md)
