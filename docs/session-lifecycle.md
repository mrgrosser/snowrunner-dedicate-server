# Session lifecycle experiment

## Stock membership and recent-player history

The November 30 licensed host's **Manage Party** screen showed a guest occupying a second seat. The December 4 licensed private host control showed one starred host and three empty seats. These screens give an operator a direct membership check independent of truck movement. They expose a display name and occupancy. Neither capture established the game's assigned network node ID. Saber requests the short on-screen KSIVA code for support reports. The same development account displayed different KSIVA values across these launches, so comparing that code cannot identify a returning player. [Licensed host-only control](client-033-retail-acceptance.md) · [Saber reporting instructions](https://support.saber.games/hc/en/snowrunner/articles/how-to-report-an-issue-6)

The stock account file `user_social_data.cfg` records `UserSocialData.RecentPlayers`. Six privately retained development-PC copies contained one backend UUID paired with the same platform. During the December 3 licensed guest trial the existing row's `dateTime` advanced. Interpreting that hexadecimal number as Unix milliseconds places it 6.96 seconds into the second archived 36-second host capture. All five capture segments recorded zero fresh stock backend-log bytes. The December 4 ordinary trial, which included a host-only session, and the separately authenticated managed trial both retained the pretrial UUID, platform and timestamp. The file can thus corroborate a recent encounter retrospectively, including when the text log is silent. It lacks a current roster, native node assignment and Docker grant identifier.

In that same December 3 host run the installed client logged authenticated Black River at 23:59:43 and again at 00:02:54 UTC. The social timestamp advanced at 00:04:40; the next level change in the project log was the return to the main menu at 00:33:33. Three native driving-HUD screenshots showed the guest's named card beside a truck icon, its absence following departure, and its reappearance beside a garage icon. The visible display name matched the saved contact's nickname. The screenshots did not capture a joined/left message or numeric node assignment. The host's Docker admission and a licensed stock guest therefore coexisted in this run. The guest's Docker enrollment and any mapping to a native node remain unverified.

`python tools/compare_recent_players.py BEFORE_COPY AFTER_COPY` compares two copied social histories. Its report counts records added, removed, or kept with an advanced, identical or earlier timestamp. It keeps account values and player names out of output. Compare snapshots from the same installation with the capture window and independent game observation. A restored historical snapshot can contain the same contact long after departure.

Observed on build 26218478: Steam launch -> first-run notice -> main menu -> Start Co-op -> profile selection. All four slots were empty. Selecting the empty first slot did not advance the co-op screen.

Use a separate test campaign on each account. From each interactive Windows session run ./tools/observe-session.ps1 -Phase menu. Create a private session in the reference host, record private-host, then have the other licensed account join. Record guest-joined on both computers. Move one identifiable truck, have the guest leave, record guest-left, then exit the host and repeat after restarting. Compare copied host and guest saves at each stage using the existing inspector. Also test host exit while the guest remains connected. Keep private invites outside the repo.

Record whether a map actually loaded, which player owned the truck, and what each client displayed. Match timestamps to the observed screen. The observer returns counts and loaded modules only. Determining direct versus relay or identifying application messages needs additional evidence.

## First private host, 30 November 2026

On build 26218478, created a default New Game + campaign in empty slot 1. The Chevrolet CK1500 spawned inside the Black River garage. Returning to the main menu saved the campaign. Start Co-op then accepted slot 1. Create Game defaulted to Public. Switched to Private, kept four slots and Mod Trucks off, and started the session. The client displayed Searching for a Session, loaded Black River and returned to the garage. Manage Party showed one starred host, three empty slots and an Invite action. Crossplay was disabled throughout.

| UTC phase | UDP bindings | TCP established | TCP close-wait | TCP bound |
|---|---:|---:|---:|---:|
| 16:46:54 menu | 31 | 2 | 8 | 10 |
| 16:48:19 private host, zero guests | 32 | 5 | 8 | 13 |

Both snapshots reported Steam and EOS modules loaded. These counts cannot identify a gameplay port or attribute traffic to an SDK. A local-only copy of the pre-guest campaign and level file passed the save inspector (campaign schema 9, two owned trucks). Guest join, map replication and leave remain pending.

At 17:05:54 UTC, Manage Party showed the host in the garage, a guest in slot 2 with active vehicle ZiKZ 5368, and two empty slots. Crossplay remained off. The host had 32 UDP bindings and TCP counts of 2 established, 8 close-wait and 10 bound. UDP binding count was unchanged from the empty lobby. Copied and parsed the host campaign and Black River state locally. Level-file bytes differed from the pre-guest snapshot. Neither decompressed level file contained the exact ASCII token zikz_5368 (case-insensitive). The display model's internal identifier and ownership still require verification. These observations establish a real guest join to the reference host.

Before disconnect, the guest map displayed the ZiKZ 5368 at 98% fuel in the Black River garage yard, between the garage and the white curved-roof shed. The live host map independently listed the ZiKZ and placed the guest marker at the same landmark. A host snapshot at 17:09:21 UTC matched the source files by SHA-256 at copy time. Its decoded level file was byte-identical to the joined snapshot. This establishes a shared live map observation. Serialized coordinates and vehicle ownership remain unverified.

After the guest reported returning to the main menu and confirmed the ZiKZ came from their own truck storage, the still-open host map showed the shed parking spot without the guest marker. The ZiKZ disappeared from Trucks & Trailers. The Fleetstar, flatbed trailer and service trailer remained listed. The host campaign and decoded level captured at 17:13:25 UTC matched the parked snapshot. This comparison concerns files on disk at capture time. Guest inventory after exit and any later host save remain separate observations. At 17:13:32 UTC the host had 32 UDP bindings and TCP counts of 2 established, 9 close-wait and 11 bound.

On reconnect, before redeployment, the guest reported the ZiKZ in Truck Storage. The host map showed a count of two at the garage entrance. The previous shed location was empty and the Trucks & Trailers list contained only the Fleetstar and the two trailers. In this run the guest retained access to the model while its parked location did not return on reconnect. Instance identity, configuration and fuel retention remain unverified.

After manual redeployment the guest reported 100% fuel. Selecting ZiKZ 5368 in the host map list centered the truck beside the Black River garage and displayed 100% in its tooltip. The former shed location remained empty. Fuel was 98% in the guest screenshot before exit. The two readings bracket disconnect, storage, reconnect and garage deployment, so they cannot identify when the fuel changed.

The reference host returned to the main menu with the guest deployed. Both clients displayed Session Complete. The guest screenshot confirms that this orderly exit ended the guest session. Crash or network-loss behavior remains untested.

## Historical two-profile comparison

Use dedicated licensed host and guest profiles with distinct vehicles. In a North Port reference session, inspect copied profiles before entry, after parking, after guest departure and after a host restart. Compare decompressed map identities, transforms and continued visibility or control. Keep the original saves and all raw captures private. Use the read-only inspector on a separate copy.
