# Blockers

The 0.2.6 player package supports choosing another world at the title screen. Its remaining map-entry dependency is a supported player-side loader for the selected campaign; the successful automated route uses the managed development desktop. For stock retail, the lobby and presence key already exist at the main menu and persist while hosting, so neither marks session readiness. For remote trucks, the CK1500's co-op body settings identify two synchronized bodies. A supported way to create the peer-owned game entity and deliver simulation updates to it remains unverified. [Candidate results](PROGRESS.md)

## Current native gates, December 2

The stock game remained at its menu during the independent lobby test. Steam confirmed the association and delivered the join callback to the observer sharing that account. A separate licensed guest is needed to isolate callback delivery to retail. Its native application handshake and authoritative map initialization remain unknown.

The install-once path crossed the authentication boundary from the retail main menu. A game-side consumer for the assigned map, an owned native remote entity and a supported simulation callback remain open. Static inspection identified level-pool, ownership and replication callbacks, but supplied no public ingress to dispatch against a live target. Verified server-directed moves of the live replica remain zero. [Evidence and next experiments](docs/native-compatibility.md)

Two licensed Windows clients have authenticated to the Linux deployment and reported actual chassis samples. Vehicle model identification and game-side execution of a received movement command remain outstanding. A game-side simulation dispatch that moves the original remote truck remains open. A retail Steam client joining a shared running world and two-client live physics require separate acceptance. Previous investigations follow for reference.

A private reference join requires a second licensed account on a second client. Designate one side host and one guest. The native host interface remains unknown. Installed network DLLs and configuration labels have not yielded a callable server boot path. No stock join or compatibility extension has passed Milestone 2.

The current stock feasibility test uses the installed Steam client and Windows game SDK binary. Linux container operation has not been verified. The intended gameplay server can use a separate transport adapter. A fallback PC extension candidate is Ultimate ASI Loader, SnowLoader and a project-specific script DLL. At upstream SnowLoader revision 35151eb63c4fff2e4ad021e7afb734f13931f78b, the game-state service implements GetLevelName and IsInGame, and the overlay API offers ShowTransientMessage. Those APIs could demonstrate a game-level round trip. Gameplay session joining and replication would require additional integration. No loader is required for the stock-client experiment.

Update after the live extension test: local game-state exchange and reconnect passed on build 26218478. The stock-lobby failure, authenticated remote identity and server authority remain open. The tested Windows loader needed the startup adjustment in docs/level-session.md.
