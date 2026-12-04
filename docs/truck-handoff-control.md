# Who can drive a parked co-op truck

On Steam build 26218478, the stock **Change Truck** flow binds the selected truck to a completion callback. In multiplayer it requests permission using that truck's global ID. The result handler runs the callback only on approval, then clears it. The completion callback passes the selected truck to the session's truck manager to make it current. The local-game branch can complete selection directly. These relationships passed a read-only check of the installed release, profile and debug script bundles. [Handoff inspector](../tools/inspect_truck_handoff.py)

| Stage | Verified in the shipped scripts |
|---|---|
| Enter a truck | The entity manager retains the supplied selection callback. The stock ownership request looks up an existing managed truck by global ID. A missing lookup can end the request before dispatch. [Existing ownership check](../tools/inspect_retained_ownership.py) |
| Switch vehicles | The current-truck change handler has a path that releases the previously cached truck. It stores the incoming truck as current and calls the multiplayer client's claim operation for that truck. |
| Record the driver | The truck entity's claim callback clears its shared flag and supplies the incoming peer and the entity's global ID to the manager. The master-side manager can store that peer in its ownership table under the truck ID. |
| Relinquish control | The release callback sets the shared flag and supplies the same entity global ID to the manager's reset operation, which can remove that table entry. The checked claim and release callbacks contain no direct reassignment of the entity's global ID, owner peer ID or instance owner peer ID. |
| Reclaim | Selecting the truck again uses the same permission path if the game still has an eligible entity for that global ID. Static inspection cannot establish its continued presence or the outcome of a later request. |

The manager's temporary driving claim, the entity's recorded owner fields and the Docker enrollment's persistent vehicle ownership have distinct evidence. A claim or release alone cannot establish a sale, inventory transfer, unchanged physical chassis, visible movement or the return of control to a particular driver. The approved retail-host reference also has a separate session-entry requirement. The independent service still needs an eligible game-managed session and vehicle before this path can participate in a handoff. [Native compatibility](native-compatibility.md) · [Live multiplayer status](live-multiplayer-lifecycle.md)

## Which context grants the claim

**December 4, static inspection of build 26218478.** During initialization, the entity manager obtains the ownership synchronization object from the current application mode's synchronization-object holder. It tests whether that object is a `TruckOwnershipMaster` to set its own master flag. It binds the ownership-request event to `ResolveOwnership` and the result event to `FinishRequest`. The driving permission therefore depends on the game-managed session's master and its claimant table. The check identified no public extension interface that creates that context or delegates it to a Docker enrollment. [Handoff inspector](../tools/inspect_truck_handoff.py)

| Stock selection condition | Checked script decision |
|---|---|
| A previous selection callback is pending | The requesting manager returns before accepting another request. The debug bundle also logs the condition. |
| The manager has no network entity for the requested truck ID | The requester returns before retaining the new success callback or asking for a driving claim. A physical chassis or a saved map record alone cannot complete selection through this path. |
| The entity exists and the master table has no claimant for this ID | The resolver permits selection and passes the requesting peer and the same truck ID to the table update. |
| The requesting peer already holds this ID | The resolver also permits this request. |
| Another peer holds this ID | The resolver reports denial and skips the claim update. The result handler clears the pending callback and the successful selection action does not run. |

Relinquishing a driving claim removes the table entry for the truck ID. That makes a later request eligible for a new decision if the entity still exists. Owner-disconnect cleanup separately has a path through the entity manager's unload helper to `NetTruckEntity.Unload`, which can destroy a physical truck through its truck manager. The inspector found no direct transition to that unload or destroy operation in the release callback or claim-table reset. The actual outcome of disconnect depends on the game-owned entity and session state. This check exercised no live claim, authentication exchange or native callback. [Native removal analysis](native-vehicle-integration.md)

For a stock reference capture, have the host leave a known truck parked and the guest select it by ordinary game controls, drive an identifiable turn, then select a different truck. Have the host or returning guest select the original truck and drive a second route. Record the selected truck on each screen, the identity association, who controls it at each step and which motion the other player sees. A reference session with a retail host and acceptance with the independent server are separate trials. No retail input or running-process inspection was used for this static check.

Run `python tools/inspect_truck_handoff.py <initial.pak>` against the licensed installation. The expanded checker passed on all three shipped variants. Three generated tests cover incorrect identity writes and resets, inversion of the same-peer comparison, and denial branching into the claim update. These controls exercise the checker in memory. [Regression tests](../tests/test_truck_handoff.py)
