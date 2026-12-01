# SnowRunner persistent co-op research

The primary integration target is now the Linux Docker server. It hosts authenticated sessions, live telemetry and persistent world checkpoints independently of Steam and the game. The Windows extension connects from a licensed game. Rendering another player's truck inside the live simulation remains under development. See [deployment and administration](docs/docker-server.md) and [acceptance status](PROGRESS.md).

The goal is a persistent campaign for up to four human players, with a separate multiplayer fleet and no writes to original single-player saves. The repository includes a standalone world storage process, a Steam lobby probe and a read-only save inspector. Live gameplay connectivity remains under development.

## Start here

- Read research/FINDINGS.md for the save format, evidence, and open questions.
- Run `python -m unittest discover -s tests -v` from the repository root.
- Run `python tools/inspect_saves.py /path/to/copied/remote` against a separate copy of the Steam save files. The inspector prints JSON to stdout.

## Earlier retail comparison

Use dedicated test profiles on the host and guest. Start with North Port, Alaska, and use a guest-owned truck that is easy to distinguish from the host's fleet. Save and copy both profiles before joining, after the guest parks and while they remain connected, and after the guest leaves and the host saves again. Also capture after the host restarts if testing persistence across restarts. Record the truck model and whether it remains visible and drivable at each step. Compare the decompressed map files and check whether the host or guest saves the truck ID and position. Verify that the active profiles are separate from original campaigns before running the test.

An ordinary unattended client host occupies one slot, leaving three guest slots. Treat support for four humans on a non-player host as a separate research question.

## Standalone server development

See PROGRESS.md for the current handoff, ROADMAP.md for milestones and docs/environment.md for baseline validation.

## Persistent world process

Run `python server/world_store.py world.sqlite` for the local storage API. See [world storage](docs/world-storage.md) for the request format and restart acceptance tests.
