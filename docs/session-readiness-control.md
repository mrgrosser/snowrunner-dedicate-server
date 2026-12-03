# Stock session readiness control

On Steam build 26218478, the retail truck replication handler can log the value of its initial-entities-loaded flag when it receives a host truck. A false value and a true value describe different states of the receiver at that instant. Prior static inspection connected the flag to the initial-entities-spawned notification and to the multiplayer loading-screen predicate. The game registers a separate notification for permission to spawn. A capture may include several trucks or sessions, so a pair of flag values alone cannot establish timing or entity ownership. [Stock lifecycle findings](native-vehicle-integration.md)

Valve documents lobby membership and the subsequent connection to a game as separate stages. Saber describes SnowRunner's stock co-op as a session hosted on a player's PC. The licensed reference in this project saw the guest truck on the stock host's map and saw it disappear after the guest left. Three previously retained development lifecycle windows each recorded zero fresh backend-log bytes. The joined reference's initial-entity flag and the dedicated candidate's flag both remain unknown. The reviewed public documentation supplies no SnowRunner interface through which an independent service can initialize this replication system. [Valve matchmaking](https://partner.steamgames.com/doc/features/multiplayer/matchmaking) · [Saber connection guide](https://support.saber.games/hc/en/snowrunner/articles/snow-runner-connection-issues-8) · [Retail reference](session-lifecycle.md)

## Paired capture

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

The installed English localization includes a recovery warning specific to driving a truck owned by another player. In all three shipped script variants, the recovery popup's `CreateData` method fetches the current truck, calls `IsOwnedByUser` and conditionally selects this warning. The HUD also contains a separate garage-entry restriction for a borrowed truck. During an ordinary licensed control, the operator can record whether the recovery popup shows the ownership warning, then cancel it. Record the selected truck and the other player's view of its motion separately. The condition concerns recovery rights while driving. Its absence cannot establish that the earlier **Change Truck** request failed. No live popup observation was available for this inspection. [Stock Change Truck flow](truck-handoff-control.md)

A read-only Ghidra check verified the saved project's executable digest against Steam build 26218478. Its mapped executable yielded zero exact ASCII or UTF-16LE occurrences for `RequestTruckOwnership`, `FinishChangingTruck`, `SetCurrentTruck`, `OnTruckClaimed` and `OnTruckReleased`. Those verified script labels therefore supplied no native executable reference to an approval or refusal dialog. The recovery warning above is grounded in the shipped UI scripts and localization.
