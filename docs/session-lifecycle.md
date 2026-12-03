# Session lifecycle experiment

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
