# SnowRunner Dedicated Server

A persistent Black River campaign for licensed SnowRunner players. The goal is for players to join independently, drive their own trucks, leave them parked, and return to the same world even after everyone disconnects. A Linux service keeps the world available. Each Windows game runs its own simulation.

**Current release: Windows client 0.2.9, single-player persistence proof of concept.** A real Steam client drove and parked a CK1500, quit, and recovered the same truck after Docker restarted with zero players. Shared driving and visible vehicles from other players are under development. [Acceptance record](PROGRESS.md)

## What works today

| Capability | Evidence |
|---|---|
| Normal Steam launch and admission | The installed extension redeemed a server-issued code at the title screen. The licensed game loaded its designated Black River campaign through Load Game. |
| Vehicle identity and ownership | The client matched the active chassis to a unique saved pickup. The server bound its persistent ID to the enrolled owner. After reconnect the owner still had exactly one registered vehicle. |
| Parking and recovery | In the retail trial the CK1500 moved about 7.56 m. A repeat trial committed the final parking checkpoint at revision 4. After a zero-player container restart, the saved position, orientation and ID matched on return. |
| Offline records in a shared map | A second authenticated protocol client received the offline owner's vehicle in its map snapshot. Physical visibility in a second retail client remains open. |
| Regression coverage | The 0.2.9 baseline passed 75 automated tests and the packaged helper's identity and save-protection checks. |

The 0.2.9 trial started with a deployed, player-controlled pickup on Steam build 26218478, using a disposable Black River campaign and the install-once Windows extension.

**Development candidate 0.2.10.** A licensed player deployed an owned CK1500 from the garage into an empty test world, drove 17.94 m, parked and quit. On reconnect the same pickup appeared at the parking spot. Docker reported one vehicle and an independent survey found one player-controlled chassis there. In a separate two-owner trial the client received the offline truck record during world entry. Physical visibility for that truck remains open. The candidate passed 80 regression tests. [Development results](PROGRESS.md)

## Architecture

```mermaid
flowchart LR
    subgraph Windows["Licensed Windows client"]
        G["SnowRunner engine<br/>Load maps, drive, render, simulate"]
        X["Install-once extension<br/>Code picker and vehicle identification"]
        C["Designated campaign slot"]
        C -->|Load Game| G
        G -->|Chassis observation and autosave| X
    end
    subgraph Linux["Independent Linux Docker host"]
        S["World service<br/>Sessions, ownership and revisions"]
        W[("World volume<br/>SQLite registry and checkpoints")]
        K[("Config volume<br/>TLS identity and enrollments")]
        S --- W
        S --- K
    end
    X -->|Authenticated UDP pose and heartbeat| S
    X <-->|Pinned HTTPS admission, snapshots and checkpoints| S
```

The server arbitrates checkpoint revisions and retains vehicle records after a heartbeat lease ends. Clients load game assets, handle input, simulate terrain and suspension, and render the scene. A map snapshot describes the logical vehicles on that map. Rendering another owner's vehicle requires a corresponding entity in the receiving game's scene. [Architecture](ARCHITECTURE.md) · [World storage](docs/world-storage.md) · [Native client integration](docs/native-compatibility.md)

## Deploy on Linux

Install Git, Docker Engine and Docker Compose on a Linux host reachable by the players. Start from the tagged baseline on a new installation.

```sh
git clone --branch milestone-retail-park-and-return-0.2.9 https://github.com/mrgrosser/snowrunner-dedicate-server.git
cd snowrunner-dedicate-server
git switch -c main
umask 077
cp .env.example .env
```

Edit `.env` before starting the server.

| Setting | Purpose |
|---|---|
| `SR_PUBLIC_HOST`, `SR_GAME_BIND` | Set the hostname or address used for the player certificate and the private interface on which the game services listen. |
| `SR_WORLD` | Initial world identifier. |
| `SR_UDP_PORT`, `SR_HTTPS_PORT` | Player heartbeat and pose traffic defaults to UDP 37622. Player admission and checkpoints default to HTTPS 37623. |
| `SR_ADMIN_BIND`, `SR_ADMIN_PORT` | The management dashboard defaults to loopback on port 8080. Use an SSH tunnel for remote administration. |
| `SR_DATA_VOLUME`, `SR_CONFIG_VOLUME` | Keep both named volumes across restarts and image upgrades. Back up both to retain world state, enrollments and server identity. |

```sh
sh deployment/deploy.sh "$(git rev-parse HEAD)"
```

The script builds the specified revision, starts the service and checks TLS health. Use the private dashboard to enroll each PC separately, issue its world invitation and distribute the enrolled kit privately. The generic kit, public server certificate and per-player enrollment have separate distribution steps. [Deployment and administration guide](docs/docker-server.md) · [Client build and setup](client/poc/README.md)

## Join, park and return

1. With the game closed, extract the enrolled Windows kit and run **Setup.cmd** once. Enable Steam launch and designate an empty slot 2–4 when prompted. Setup can reuse an existing authorized disposable slot.
2. Launch SnowRunner through Steam. Press **Ctrl+Shift+F9** at the title, enter the server-issued invitation and choose **Join by code**. The picker confirms the assigned world.
3. Close the picker. Choose **Load Game** and the designated Black River slot. Drive the owned CK1500, park and exit normally. The client checks the truck identity and commits its supported saved transform.
4. Use the same enrollment, world and slot on return. Docker retains the record throughout the absence.

Project invitations use the extension's picker. Stock crossplay-code admission to an independent server remains a research objective. [Session codes](docs/project-session-codes.md)

## Roadmap and contributions

The next milestone is loading a stationary offline owner's truck during world entry. After that, two licensed clients must see the same parked vehicle and the returning owner must regain control. Storing an already registered truck and deploying it again can change its native ID. The candidate pauses registration when that change makes ownership ambiguous. Live movement synchronization, shared gameplay progression, fuel, damage, upgrades, add-ons and cargo require further verification. [Roadmap](ROADMAP.md) · [Current work](TASKS.md)

Run `python -m unittest discover -s tests -v` from the repository root. Use licensed test sessions, separate disposable campaigns and an isolated Compose project for native experiments. In contributions, identify the tested client build, commit, reproduction steps and evidence. Record snapshot receipt, map entry, vehicle ownership and visible game behavior independently. Keep private enrollments, codes, captures, saves, infrastructure details and proprietary binaries out of Git. [Development instructions](AGENTS.md) · [Environment checks](docs/environment.md) · [Research findings](research/FINDINGS.md)
