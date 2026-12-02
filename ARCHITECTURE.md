# Architecture decisions

Client 0.2.6 selects worlds using a process-owned Win32 window at the SnowRunner title screen. Enrolled players fetch the pinned HTTPS catalog, then exchange their current title grant for the target world grant. The game stays at its title screen until a game-owned loading operation runs. A managed development driver can select an independently verified disposable campaign through the stock menus. The player ZIP and the development driver have separate execution and acceptance boundaries. [Deployment, trial and rollback](docs/entry-acceptance.md)

The native lab negotiates world protocol v2 independently of the player's transport. One snapshot contains the assigned world and leased players along with fresh, registered vehicle transforms on its active map. An opt-in installed extension can acquire an idle grant at ordinary Steam startup. The active game supplies the map observation. Loading a retail campaign and creating a remote vehicle remain separate game-owned operations. [Native compatibility and evidence](docs/native-compatibility.md)

## Deployable host

One non-root Linux process owns the authenticated UDP endpoint, pinned HTTPS checkpoint service and private HTTPS management dashboard. The application calls the existing world store and transport implementations. A Docker volume holds the SQLite world, telemetry and backups. A separate private volume holds the TLS identity, administration token, player enrollments and optional client archive. The same two volumes attach across image replacements. The game, Steam and the Windows client loader run exclusively on the player's PC.

The active world and vehicle reservations are durable. Live sessions expire on missing heartbeats and must authenticate again after a restart. The dashboard reports the running image's Git revision. Position telemetry and checkpoint restoration have distinct meanings: the first reports what the game did, and the second restores supported saved state when loading a designated test campaign. A live replica still requires a verified game-side movement callback.

## Earlier host investigation

Keep game-compatible transport and world storage independent. Defer the implementation language and simulation ownership until a real-client handshake identifies the required host responsibilities. Retain the read-only Python save inspector. Use the licensed client to collect reference behavior. If the native host path stalls, evaluate a minimal PC plugin using SnowLoader game-state and level APIs, with a separate independent process. A successful telemetry exchange would validate an integration seam only. World loading, movement replication and server ownership require separate tests.

## World storage

The persistence component uses Python and SQLite through a local JSON-lines request interface. Atomic whole-world commits keep mission changes, inventory and vehicle placement at the same revision. A future transport can call this interface independently of its implementation language. Only a trusted writer may submit snapshots. Validating a player action against authenticated ownership is a responsibility of the gameplay server.
