# Running the persistent world process

## Authenticated vehicle registry

An enrolled protocol-v2 session reads the currently assigned map with `GET /persistent-world`. The vehicle ID and public owner ID are opaque. Position is expressed in meters and orientation as nine row-major basis components, with the source identified in `pose_source`. `online_owners` is the complete set of managed heartbeat leases in the world, with the current map and bound vehicle per owner. Compute a vehicle's owner presence from this roster on each read, including empty deltas. A last-known transform does not prove the truck was parked or still exists in a game scene.

After a full read, send its `revision` in `X-After-Revision` and its `level` in `X-Registry-Map` to request current vehicle records changed since that revision. Upsert them by vehicle ID. On a new session, map change or `registry_snapshot_required` response, replace the cache from a full read. The cursor covers vehicle changes. World settings, including `world_state_revision`, and presence are sent in every response. Records remain in the registry across disconnects and have no deletion API.

`GET /vehicles` lists records owned by the caller in the assigned world, including the private binding and the last accepted checkpoint. Re-register the exact saved identity and anchor before writing a checkpoint. The shared pose can be newer than this restore checkpoint. Only the existing client restore path may apply a checkpoint, after verifying the saved vehicle binding. A model reported while the vehicle is bound is client-reported metadata. Unavailable fields are represented as null.

On the Docker host, run `sh deployment/native-lab.sh --persistence up` and `python3 deployment/verify_native_lab.py --persistence` to exercise the registry with two temporary enrollments and a real restart on a separate loopback-only stack.

## Private Black River descriptor provisioning

For the 0.2.11 experiment, the operator starts with a copy of the offline
owner's game-authored deployment in the designated test slot. Verify its unique
saved identity, anchor, position and orientation against that owner's accepted
checkpoint. `tools/black_river_projection.py` provides `extract_parked` for this
observed map format. It returns 4,639 bytes, including the native record, its
auxiliary data and a fingerprint of the map's original objects. Keep the native
bytes on the private data volume.

Under `/srv/data/campaign-entry/<world>/`, store the envelope as
`<descriptor_sha256>.bin`. Publish `manifest.json` by atomic replacement after
the file is complete. The manifest requires these fields.

| Field | Value |
|---|---|
| `world`, `level` | Assigned world and `level_us_01_01`. |
| `source_sha256`, `descriptor_sha256` | Hash of the exact approved receiving map file and hash of the donor envelope. |
| `recipients` | Allowed public enrollment owner IDs. |
| `bindings` | One object with `vehicle_id`, `owner_id`, `identity` and `checkpoint_revision`, taken from the offline owner's verified record. |

Place only `world`, `source_sha256` and `descriptor_sha256` in the receiving
player's private kit as `campaign-entry.json`. The player uses the normal Setup
and their own invitation. A code-authenticated v2 session requests
`GET /campaign-entry-map`. The service checks the current owner and recipient
enrollments, offline status, map, revision, native instance and saved pose before
serving that descriptor. SQLite reserves that native identity to the existing
owner even if the operator later retires the file. The ordinary map registry
continues to omit other players' private bindings. Extraction and provisioning
are operator steps for this experiment. Automatic publication of new parked
descriptors remains open.

## Internal snapshot store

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
