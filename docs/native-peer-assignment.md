# Stock local peer assignment

On Steam build 26218478, the joining client's current node ID comes from the game client's join event. The join-state handler reads a value from the delivered event, converts it to an integer, and stores it through the active connection manager. A separate accessor returns that stored value. This dataflow was present in the release, profile and debug variants of the licensed script bundle.

| Lifecycle step | Evidence from the shipped scripts |
| --- | --- |
| Enter the joining state | The state subscribes its join handler to the game client owned by the current application mode's network connection manager. The manager returns its retained client protocol. |
| Receive the stock join event | The handler passes the integer derived from the event to the same manager it obtained from the current application mode. The ID has a source independent of the local campaign and of merely adding a name to the connected-node list. |
| Leave the joining state | The state removes its handler from that game client's join event. The separate connection manager continues to own the assigned value. |
| Clear the connection | The manager clears its node list and sets its current node ID to the invalid sentinel. These are distinct operations in the stock cleanup path. |

The immediate supplier visible at the script boundary is the stock game client. The scripts establish neither the upstream allocator nor the checks that authenticated the join before the event arrived. Host-side ID creation, the actual numeric ID for a retail participant and a supported interface for an independent service to obtain an equivalent assignment remain unverified. A Docker enrollment, a private session code and a Recent Players entry each establish different facts from execution of this callback. The existing licensed stock party reference supplies an independent observation of party membership. [Stock session reference](session-lifecycle.md) · [Session readiness](session-readiness-control.md)

## Can a stock player read the assigned node?

No ordinary release readout was verified for this build. Two paths consume the local node and reach presentation code.

| Consumer | What the shipped code does | What an operator can observe |
| --- | --- | --- |
| Timed diagnostic text | The display routine reads the current manager's local node, converts it to text and passes it to the diagnostic renderer. The timer starter returns immediately in release and profile. Only the debug variant schedules the display callback. | A normal release session has no verified action that starts this display. |
| In-game party status feed | The game log compares the event's participant with the local ID. It skips the local player's own status event, looks up the other participant's nickname, and adds the formatted message to the HUD. | A remote nickname can corroborate a party event. It does not disclose the numeric local node. |

The package scan covered 2,284 script modules per variant. No other module imported the diagnostic display or its starter. Within the owning class, only the debug variant had a callback reference to the display. The comparison cannot establish what every compiled engine path or platform UI exposes. No public extension callback or stock log record carrying this value was verified. Separately, review of three archived retail driving-HUD frames found a named remote card and the KSIVA support tag, with no explicit peer-number overlay. A fresh party-card observation supports membership evidence only. [Read-only checker](../tools/inspect_peer_lifetime.py)

## Reproduce the static check

Run the following command against the installed game's package. The checker reads the three shipped variants and verifies the application-mode source, client protocol accessor, join-state subscription and removal, node accessor and invalidation. The join argument's passage into the stored value was checked separately in each variant. Four in-memory negative controls independently removed the subscription, removal, application-mode lookup and cleanup bodies. The checker rejected each changed input. [Read-only checker](../tools/inspect_peer_lifetime.py)

```powershell
python tools/inspect_peer_lifetime.py "<SnowRunner>/preload/paks/client/initial.pak"
```

For a retail comparison, record stock party membership and initial-entity readiness separately. An observable game-authored assignment tied to that same session would add direct evidence of local peer admission. If the stock UI and logs expose no such association, keep peer assignment unknown for that run.
