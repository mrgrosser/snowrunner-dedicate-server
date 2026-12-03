# Standalone server development

Develop the Docker service as the authority for persistent logical world state, admission, enrollment ownership, revisions and recovery. SnowRunner clients load maps, realize vehicles, run physics, render and report supported gameplay state. Prioritize the registry, zero-player recovery, reconnect and snapshots before native realization, two-player driving and offline vehicle visibility. Keep unsupported gameplay fields unknown. Use truck placement experiments only to answer a scoped client integration question.

Preserve Docker-issued session codes and the working production deployment. Build and restart-test candidates in a separate Compose project with separate volumes. Use the development PC for licensed retail checks and reserve the user's gaming PC for two-player acceptance.

Use [the native compatibility design](docs/native-compatibility.md) for the stock, install-once and companion paths. During joint testing, give one operator control of the retail desktop. Keep native protocol experiments in the separate Compose lab. Report Steam callback delivery, managed session entry, loaded map, attributed vehicle state and visible game-side movement as separate observations.

Use PROGRESS.md for current results and ROADMAP.md for acceptance criteria. Re-run the baseline after Steam updates. Inspect copied saves using the existing read-only tool. Keep captures, saves, accounts, session codes, addresses, local paths containing user names and proprietary binaries out of Git.

Start with stock clients. Develop independently using licensed test sessions and public interfaces. Preserve authentication and ownership checks. Record whether each finding came from a real session, static inspection, previous research or a hypothesis. A socket, lobby listing, synthetic client or telemetry sidecar alone cannot demonstrate a working game host. Commit tested increments and tag milestones only on meeting their exit criteria.

Update the public README at each significant milestone with the verified release, acceptance evidence, player workflow and remaining limitations.
