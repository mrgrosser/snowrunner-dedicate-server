# Native vehicle integration on Windows

## Independent CK1500 activation

On product version 1.907887.SNOW_DLC_19, start Summer Proving Grounds from the Mod Browser. Leave the starting CK1500 parked with the handbrake on. Under Tools → Create, select Chevrolet CK1500, click clear ground to the left and slightly ahead of the player, then select Add and Done. This run produced pickup number 2 alongside player pickup number 0. The Azov remained in the yard. Neither pickup needed a cable or driving input.

Run `client/replica_binding.py --reader-dir <local-reader-directory> --survey` to find the local chassis and its neighbours. Then use `--point X Y Z --radius 0.25` on the nearby pickup to check its listener registration independently. Supply the current run's coordinates.

| Truck | Chassis position in metres (X, Y, Z) | Distance from player | Action belongs to a physics world |
|---|---|---:|---|
| Player CK1500 | 86.07479, 31.77746, 14.10202 | 0 | Yes |
| Added CK1500 | 88.27217, 31.90202, 18.10928 | 4.572 m | Yes |
| Other parked truck | 113.29383, 32.57316, -10.25782 | 36.536 m | No |

The added pickup's chassis X basis was (0.99865, -0.03174, 0.04101). The subsequent bounded lookup found exactly one non-player truck and confirmed its listener in the world's registration table. This establishes an independently active test target at this placement. A general activation radius remains unknown.

## Routes to applying a command

- **Retail remote vehicles.** Retail co-op moves a complete vehicle and the recorded Alaska run identifies a separate physical truck. The project has verified a listener that observes completed simulation steps. A callable game operation for submitting an authoritative pose to that truck remains unidentified.
- **SnowLoader.** The installed revision is 35151eb63c4fff2e4ad021e7afb734f13931f78b. Its presentation callback is suitable for displaying status. An extension still needs an engine-supported simulation entry point with a valid vehicle lifetime and a way to update the whole assembly. The development observer uses the local minimap reader at d0b6e0220d24a23f030b87b579ed9e540e3168ca. License grants for redistribution of these checkouts remain unverified. This experiment adds no third-party code or binary to the repository.
- **Mod tools.** The in-game Create tool successfully created the second CK1500. Saber's editor position and rotation fields configure map placement. The documented powered constraints operate on addons and trailers. None of these inspected controls exposes a live pose command for an existing independent truck. [Map vehicle fields](https://expeditions-guides.saber.games/map_modding/creating_a_map/trucks/adding_trucks/) · [Powered constraints](https://expeditions-guides.saber.games/truck_modding/additional_info_on_trucks/powered_constraints/powered_constraints_overview/)

## Remaining acceptance test

With both pickups parked and the target registered, record both initial chassis poses. Submit a one-metre target through the standalone server once a game-side movement interface is available. Verify the same target moves visibly, measure both poses after settling and check that the player stayed still. This run ended at registration verification.
