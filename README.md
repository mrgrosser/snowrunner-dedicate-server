# SnowRunner Dedicated Server

A persistent Black River campaign for licensed SnowRunner players. The goal is for players to join independently, drive their own trucks, leave them parked, and return to the same world even after everyone disconnects. A Linux service keeps the world available. Each Windows game runs its own simulation.

**Windows client 0.2.11 passed the first shared-world visibility test.** A licensed Steam client loaded its own CK1500 and an offline owner's parked CK1500 together in Black River. Both appeared again on a fresh launch. The experiment uses one prepared campaign and one offline truck. Two-player driving remains under development. The tagged 0.2.9 release is the baseline for single-owner parking and recovery. [Acceptance record](PROGRESS.md)

**Two licensed PCs passed the parked-truck return test in Black River.** Each player parked a stock CK1500 and exited. On return, the development PC loaded the gaming player's truck within 0.60 m of its saved position. The gaming PC then saw the development player's pickup beside the garage doors while driving its own registered truck. The trial used clients 0.2.12 and 0.2.14 with designated campaign slots. Use Steam Play to prepare the campaign, press Play again if prompted, then join by code and load the designated slot. Simultaneous driving and importing progress from arbitrary campaigns remain open. [Player instructions](client/poc/README.md#automatic-shared-black-river-campaign)

## What works today

| Capability | Evidence |
|---|---|
| Normal Steam launch and admission | The installed extension redeemed a server-issued code at the title screen. The licensed game loaded its designated Black River campaign through Load Game. |
| Vehicle identity and ownership | The client matched the active chassis to a unique saved pickup. The server bound its persistent ID to the enrolled owner. After reconnect the owner still had exactly one registered vehicle. |
| Parking and recovery | In the retail trial the CK1500 moved about 7.56 m. A repeat trial committed the final parking checkpoint at revision 4. After a zero-player container restart, the saved position, orientation and ID matched on return. |
| Shared campaign entry | After an authorized one-time setup, SnowRunner's ordinary loader displayed two differently owned pickups parked 19.89 m apart. The receiving player retained control of their own. Reconnect produced one physical chassis per checkpoint. |
| Regression coverage | All 121 tests passed for 0.2.12, including interrupted publication, map replacement, Steam launch timing and lab volume selection. The 0.2.11 milestone passed 90 tests. |

The 0.2.9 trial started with a deployed, player-controlled pickup on Steam build 26218478, using a disposable Black River campaign and the install-once Windows extension.

In the 0.2.10 trial a licensed player deployed an owned CK1500 from garage storage, drove 17.94 m, parked and recovered it on reconnect. The 0.2.11 trial used that pickup's game-authored descriptor for the offline owner. Docker served the authorized descriptor to the receiving enrollment. Setup added it to the designated map with the game closed, preserving the receiving player's campaign profile and inventory. [Development results](PROGRESS.md) · [Earlier shared campaign setup](client/poc/README.md#earlier-0211-shared-campaign-experiment)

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
    S -->|Approved parked truck descriptor| X
    X -->|Prepare reserved map while game is closed| C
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

The next milestone is a second licensed player seeing the same parked trucks on another PC. Returning-owner handoff, simultaneous driving and shared-world restart follow. The current experiment needs an operator-approved descriptor and an exact receiving map from the tested campaign family. Wider map support, automatic publication of new descriptors, and identity across garage storage and redeployment remain open. [Roadmap](ROADMAP.md) · [Current work](TASKS.md)

Run `python -m unittest discover -s tests -v` from the repository root. Use licensed test sessions, separate disposable campaigns and an isolated Compose project for native experiments. In contributions, identify the tested client build, commit, reproduction steps and evidence. Record snapshot receipt, map entry, vehicle ownership and visible game behavior independently. Keep private enrollments, codes, captures, saves, infrastructure details and proprietary binaries out of Git. [Development instructions](AGENTS.md) · [Environment checks](docs/environment.md) · [Research findings](research/FINDINGS.md)
