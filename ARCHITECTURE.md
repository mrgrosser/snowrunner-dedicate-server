# Architecture decisions

Keep game-compatible transport and world storage independent. Defer the implementation language and simulation ownership until a real-client handshake identifies the required host responsibilities. Retain the read-only Python save inspector. Use the licensed client to collect reference behavior. If the native host path stalls, evaluate a minimal PC plugin using SnowLoader game-state and level APIs, with a separate independent process. A successful telemetry exchange would validate an integration seam only. World loading, movement replication and server ownership require separate tests.

## World storage

The persistence component uses Python and SQLite through a local JSON-lines request interface. Atomic whole-world commits keep mission changes, inventory and vehicle placement at the same revision. A future transport can call this interface independently of its implementation language. Only a trusted writer may submit snapshots. Validating a player action against authenticated ownership is a responsibility of the gameplay server.
