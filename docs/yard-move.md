# Development yard movement command

The local server operator can issue an absolute position for `yard_replica` on
`level_sr_center_yard`, Steam build 26218478. The operator needs an initialized
development world on this map, an enrolled receiving identity, and a fresh
binding nonce from the receiver. The receiver must generate a new 128-bit nonce
whenever the game session, chassis or map changes.

```text
python server/yard_move.py --directory <world-directory> --world <development-world> --player <receiving-player> --binding <binding-hex> --request-id <request-hex> --origin-mm -3657 20709 1000
```

Use the current independently measured chassis origin in millimetres. The
example corresponds to the first baseline. The two allowed origin regions are
within 100 mm of that baseline or its first target. Each command moves the
target one metre in positive world X and preserves the measured Y and Z.
Repeat an issuer request with the same request ID and parameters to retrieve
the original result, including its original expiry.

The existing checkpoint HTTPS service exposes `GET /yard-move`. Use the enrolled
`Authorization` and `X-Player` headers and verify the server certificate as for
checkpoint downloads. Also send `X-Yard-Binding`, `X-Steam-Build`, `X-Level`
and `X-Entity`. A successful response contains `world` and either a matching
`command` or `null`. A command expires 15 seconds after issue. Repeated polls
return the same absolute coordinates and ID.

The receiving transport is `client.yard_receiver.YardReceiver(kit, world)`.
Keep one instance for the lifetime of the verified non-player chassis. Give its
`nonce` to the issuer. Call `poll(sample_binding)` on a worker thread.
`sample_binding` must sample the actual game binding and return a `YardBinding`
with the attached lifetime's nonce, loaded level, verified entity, build and
current chassis coordinates in millimetres. It must raise if the truck is gone
or locally controlled. Never stamp the current nonce onto a replacement truck.

Polling checks the binding before the request and again after receipt, pins the
TLS certificate, limits the body to 4096 bytes and validates the absolute target
and lifetime. The first matching reply returns
`("validated_awaiting_simulation_dispatch", move)`. Repeated deliveries of the
same ID return `("already_validated", None)`. No pending command returns
`("no_pending_command", None)`.

The future simulation callback must recheck expiry, binding and position
immediately before applying the immutable target. The server records issuance
and the transport validates delivery. Movement evidence requires independent
readback and visual verification of the same live truck after settling.

The loopback HTTPS regression test uses a temporary certificate, enrolled
identity and SQLite world. Run `python -m unittest discover -s tests -p test_yard_move.py -v`
with the checkpoint service's `cryptography` dependency available.

### Real yard delivery check

With the centred yard open, both original pickups parked, and the local
`level_session` extension enabled, run
`python tools/verify_live_yard_delivery.py --reader-dir <local-reader-directory>`.
The tool creates a temporary world, certificate and enrolled test identity,
starts the ordinary HTTPS service on an ephemeral loopback port, and releases
them on exit. It also needs the local extension's normal UDP port available for
a short challenge. The exact SDK level reply is `mod_level_sr_center_yard`.
The challenge associates a local response with the request. It does not
authenticate the responding PID.

The adapter checks the image hash using the original process handle and binds
the player and the separate truck using their surveyed placement, controller,
actions, listeners, chassis and common physics world. The paired observations
remain tied to those original objects; a lost binding ends the trial. The
replica's map-authored ID is inferred from the known two-truck fixture and
placement. The one-second SDK report freshness window is an additional map
check. An SDK level report alone can persist while a menu is open.

On the locators-only yard in the retail client, the live receiver validated
origin `(-3657,20709,1000)` and target `(-2657,20709,1000)` in millimetres.
It then suppressed the duplicate delivery. The game-side movement dispatch
remained pending.
