# Changelog

## Native entry candidate 0.2.6

Added a title-screen world picker, scoped and retry-safe world switching, and a development-only route through the stock campaign menus. Verified the switch and resulting Black River garage scene on the licensed development PC. Added stricter campaign change and player enrollment checks and separated neighboring truck records before reading or updating a saved pose. [Candidate acceptance](docs/entry-acceptance.md)

## December 2 native compatibility lab

Released Windows client 0.2.4 to the isolated lab. Setup can enable or disable managed connection on ordinary Steam launch. A licensed client loaded its designated Black River slot, received 101 recorded frames through Docker and reconnected during play after a container restart. Stable production continues to serve 0.2.1.

Added protocol v2 world and entity snapshots, stable enrollment-scoped player IDs, conditional startup grants and vehicle binding checks across map and garage transitions. Added isolated Compose deployment, restart and integrity verification, real-recording replay, and stock Steam association controls. [Results and deployed revisions](PROGRESS.md)

## Development baseline

Added reproducible Windows build validation, redacted live socket observations, static hosting-label diagnostics and first-run findings. Retained the existing save inspector and its regression tests.

## Milestone 3

Added a versioned world store, restart and conflicting-write tests, and a read-only verification tool for occupied garage slots in copied retail campaigns.

## Milestone 2

Verified real game-level exchange and automatic reconnection over loopback with a Windows client extension. Recorded the failed stock join and the four-file client installation used for the successful test.
