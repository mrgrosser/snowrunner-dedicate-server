# Running the persistent world process

Run `python server/world_store.py world.sqlite` with Python 3. The process reads one JSON request per line on standard input and flushes one response per line. Closing the input shuts down the process. Start it again with the same database path to recover the world. This local interface is intended for a trusted server component.

Create a world, then read it by sending these lines.

```jsonl
{"op":"commit","world":"campaign","expected_revision":0,"state":{"maps":{"port":{"region":"alaska","discovery":{}}},"players":{},"entities":{},"missions":{}}}
{"op":"get","world":"campaign"}
```

A commit supplies the complete next snapshot. The first commit returns revision 1. Use the revision from the last read for each subsequent commit. A stale write returns `revision_conflict` and the current revision. After a lost acknowledgement, read back the snapshot before retrying. Omitting an existing entity in a successful replacement removes it from that world.

Maps, players, entities and missions use persistent string IDs as keys. Entity records identify the model, vehicle or trailer kind, owner (nullable), map, and location (world, garage or storage). World placement requires three position components and four orientation components in the server's coordinate convention. Retail coordinate conversion is pending. Fuel and per-component damage are persisted alongside cargo records. A null cargo value denotes unknown contents. Garage inventory is derived from entities with a garage location. Extra JSON fields round-trip, including configuration details for which a retail mapping has yet to be verified.

Schema version 1 stores a complete snapshot and revision in a single SQLite row per world. Startup migrates an empty database transactionally and rejects newer unknown versions. SQLite serializes writers. The process checks the expected revision while holding its write transaction and acknowledges after the transaction commits. This first implementation rewrites the whole world per commit. High-frequency physics updates will need separate performance testing.

Run `python -m unittest discover -s tests -v` for process restart, process termination, stale revisions, invalid entities, schema version and existing save-decoder tests. Run `python tools/verify_world_restart.py PATH_TO_COPIED_SAVE_DIRECTORY` to verify occupied garage descriptors from a licensed campaign through the same API. The latter uses a temporary database and reports only a count. The full retail descriptor is compared locally after restart. Player identities, world positions and cargo are not inferred from a garage slot.
