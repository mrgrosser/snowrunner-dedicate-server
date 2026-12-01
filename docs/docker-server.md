# Deploy the standalone server

Use a Linux VM with Docker Engine, Compose v2 or later, Git and a reachable private LAN address. The server image runs as UID 10001 on amd64 or arm64. The Dockerfile pins its Python base image and verifies hashes for its runtime wheels. The build context excludes credentials, saves, client binaries and captures.

## First launch and updates

Clone the project on the VM and create its local configuration:

```sh
git clone https://github.com/mrgrosser/snowrunner-dedicate-server.git snowrunner-server
cd snowrunner-server
umask 077
cp .env.example .env
```

Set `SR_PUBLIC_HOST` to the address players use. Set `SR_GAME_BIND` to the VM's LAN interface address. Keep `SR_ADMIN_BIND=127.0.0.1` for an SSH tunnel or set it to the trusted private management interface. Publish the management endpoint only on a private network. For the first deployment and subsequent updates, use the full tested commit from the project branch:

```sh
sh deployment/deploy.sh YOUR_TESTED_40_CHARACTER_COMMIT
```

The script fetches from origin, permits fast-forward updates, builds the exact revision, starts the stack and checks its certificate-verified health endpoint. It uses Docker directly or the account's existing noninteractive Docker sudo authorization. Docker Compose or Portainer can manage the running stack. For a Portainer Git stack use this repository, its `docker-compose.yml`, the same environment values and the exact deployed revision. Keep a single stack attached to these named volumes.

From the Windows development checkout, run `deployment/publish.ps1 -Server <VM> -Login <user> -IdentityFile <private-key-path> -KnownHostsFile <verified-host-pins>`. It verifies that local HEAD matches GitHub main and uses strict host-key checking for the remote deployment. The VM clone is `~/snowrunner-server`. Add `-CheckOnly` to check health and display the deployed revision without updating. Establish the host pin first using the fingerprint from the VM console.

| Default port | Protocol | Purpose |
|---|---|---|
| 37622 | UDP | Authenticated heartbeat, motion and polling |
| 37623 | HTTPS | Player-authenticated checkpoints and telemetry retrieval |
| 8080 | HTTPS | Admin dashboard/API and minimal public health status |

Configure the three ports with the matching `SR_*_PORT` variables in .env. The player configuration must match. `SR_DATA_VOLUME` controls world storage and `SR_CONFIG_VOLUME` controls persistent server identity. Back up both volumes privately. An in-app database backup is a consistent SQLite copy of world state. Enrollments, the private key and admin token are in the separate configuration volume.

## Administration and enrollment

The first startup creates a random admin token and TLS identity. On the dedicated host, use the following in a private interactive terminal to retrieve the token. Use account `admin` at the dashboard. Keep tokens outside tickets, logs and source control.

```sh
. ./deployment/compose.sh
compose exec -T server cat /srv/config/admin.token
compose exec -T server cat /srv/config/host.pem > host.pem
```

Transfer the public `host.pem` over the verified SSH connection. Use that certificate to verify HTTPS before entering credentials. For example, `curl --cacert host.pem https://YOUR_PRIVATE_HOST:8080/healthz` returns the health status. For browser access, trust that exact certificate in the management account's certificate store. For loopback-only management, forward port 8080 through SSH and open `https://127.0.0.1:8080/`.

Use the dashboard to enroll a different player ID for each PC. It returns the player's credential on enrollment. Transfer that credential privately to that player along with the public certificate, port numbers and selected world. Revocation invalidates the enrollment. The dashboard also lists worlds, settings, current sessions, recent events, vehicle reports and backups. The client download becomes available once the deployment has its versioned Windows archive.

Publish the release ZIP with `sh deployment/install-client.sh /path/to/generic.zip TRUSTED_SHA256`. In the dashboard, download the Windows kit and public certificate and use **Save enrollment.json** immediately after enrolling the player. Place the certificate and enrollment beside the extracted `Setup.cmd`, close SnowRunner, and run setup on the gaming PC. The initial connection can use an existing disposable campaign. For owned test-slot setup and checkpoint restoration, see the [Windows client guide](../client/poc/README.md).

The generated certificate lasts 365 days and includes the public host chosen on first launch. Before changing that address or renewing the certificate, stop the service, back up its configuration volume, archive the old key/certificate pair outside the active config directory, then restart and distribute the new public certificate privately. Preserve the enrollments and admin token.

## Verification and diagnosis

On initial deployment of an idle stack, `sh deployment/verify_restart.sh` creates a timestamped test world, verifies it via authenticated HTTPS, restarts the server and verifies its stored hour and revision again. Active players will briefly disconnect during this test.

Use `docker compose ps` and `docker compose logs --tail 100 server` (or the authorized sudo equivalent) to inspect health, revision and startup errors. A healthy dashboard with no heartbeat usually calls for checking the UDP port, player enrollment, private routing and clock synchronization. Checkpoint TLS failures call for checking the configured address and the pinned certificate. If the game build is unsupported, consult the client diagnostics before applying any checkpoint. A fresh heartbeat without valid truck telemetry should leave the corresponding dashboard fields unknown.

## Known-good Docker baseline

The VM retains the baseline image as `snowrunner-baseline:poc-initial-real-client`. Its private snapshot directory contains a SQLite online backup, a configuration volume archive with enrollments and the original client kit, and checksums. Keep this directory private. To verify recovery without interrupting players, run the following on the VM.

```sh
sh deployment/rehearse-restore.sh snowrunner-baseline:poc-initial-real-client /private/path/to/snapshot
```

The rehearsal starts the old image against ephemeral copies with external networking disabled. It verifies TLS health, database integrity and graceful shutdown while the live deployment continues.
