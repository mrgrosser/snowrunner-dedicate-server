# Steam private lobby experiments

## Retail host trace

On Windows with Steam signed in, exit SnowRunner and install frida==17.5.1 in the diagnostic Python environment. Run:

    python tools/trace_steam_calls.py "C:\Program Files (x86)\Steam\steam.exe" --seconds 240

The observer follows the normal Steam launch and counts entry to selected exports. Verify all four server hooks report as instrumented and the startup controls fire. Select Start Co-op, the Black River test slot, Create Game, Private, and Start Co-op. Check the host party in the garage before interpreting counts.

Build 26218478, crossplay off, fresh launch, one private lobby, zero guests. At 17:29:29 UTC both DLL observers were installed before the calls to SteamAPI_RestartAppIfNecessary and SteamAPI_Init. Each control fired once. At 17:31:44 UTC the party showed one host and three vacant slots and SteamAPI_RunCallbacks had fired 3,365 times. At the last five-second sample it had fired 4,165 times. The following counters stayed zero throughout observation:

- SteamInternal_GameServer_Init
- SteamGameServer_RunCallbacks
- SteamGameServer_GetHSteamUser
- SteamInternal_FindOrCreateGameServerInterface

EOS_Lobby_CreateLobby, EOS_Sessions_CreateSessionModification and EOS_Sessions_UpdateSession also stayed at zero. Other interfaces, crossplay and guest arrival remain outside this measurement. These counters cover the named export entry points from attachment through the last sample. The observer attaches to a process after creation and cannot measure execution before attachment.

## Independent lobby

With the retail game closed, use 64-bit Windows Python and the installed Steam library from the licensed game. Keep Steam signed in.

    python server/steam_lobby_probe.py "C:\Program Files (x86)\Steam\steamapps\common\SnowRunner\Sources\Bin" --seconds 3

In a live smoke test, Steam confirmed the app ID and subscription, returned a successful LobbyCreated result for a private four-member lobby, and reported one member (the probe account). The probe left the lobby and shut down. The account is required for this discovery experiment. The process has no simulation or persistent world.

For a coordinated stock guest test, add --invite-friend with the authorized Steam friend's exact display name and allow sufficient time with --seconds 600. Record the guest screen, any member-count change, departure and observed errors. A lobby join measures discovery only. A failure in this minimal lobby does not rule out native compatibility. No game-specific metadata or world protocol is implemented. Keep local Steam SDK diagnostic output private because the SDK may print account identifiers.

In the first stock guest test, Steam accepted the probe's invitation request. The guest reported clicking the invite from the retail main menu and did not enter the game. The probe observed only one lobby member through the post-click check. This establishes invite delivery. The guest-side invite handler and any attempted join were outside the probe's observation. For the control, reverse the PCs so the observable PC receives an invitation from a retail private host while at the main menu.

## Retail guest control in Alaska

With the PCs reversed and the receiving retail client at the main menu, the guest accepted a private retail invitation using Play Game in Steam chat. Steam chat confirmed acceptance. The local Steam console recorded a wrapped URL followed by a steam://joinlobby/ URL in the same second. Identifiers are omitted. The guest then displayed the North Port, Alaska loading screen and arrived in the garage. This establishes the Steam client URL route and a successful world load. The log does not identify the game's callback, lobby metadata or handshake. The earlier independent probe ran on the opposite PC, so its guest-side Steam URL was not measured.

## Reading lobby metadata

The probe reports the key names and value lengths returned by GetLobbyDataByIndex, the member limit, and whether GetLobbyGameServer finds a server association. A fresh independent private lobby reported zero metadata fields, a four-member limit and no associated game server.

To inspect the retail control, accept the private host's Steam invitation on this PC and keep the host online. Run the same probe with --inspect-invited followed by the path to Steam/logs/console_log.txt. This mode reads the latest accepted SnowRunner join URL locally, requests fresh data through Steam, and waits for a successful lobby-level LobbyDataUpdate callback before enumerating fields. It does not join, invite, or modify the lobby. An unavailable-lobby callback was observed for the previous Alaska invitation. This provides no measurement of that lobby's field count.

On the subsequent private North Port invitation, Steam chat confirmed acceptance and multiple fresh lobby-level refreshes succeeded while the host kept the session open. The retail lobby and the baseline probe each returned zero enumerable lobby metadata fields, a member limit of four and no associated Steam game server. On a separate disposable probe lobby, --verify-reader --seconds 2 verified that the same enumeration detected a deliberately set reader_control field with a two-byte value.

The inviter's cached Steam friend rich presence exposed one key, hydraUID. Friend rich presence belongs to the user and is queried separately from lobby metadata. The reader recorded only its name. This observation does not establish when the key was published or whether the guest uses it. The probe does not publish rich presence. Membership-specific data and subsequent game traffic remain unmeasured. A useful next comparison is the same retail account's presence at the main menu and while hosting, followed by observation of the guest's join sequence.

## Stock-client P2P test

The installed retail executable contains the interface labels SteamMatchMaking009 and SteamNetworking006. The probe now initializes manual dispatch before creating its lobby, records membership events even between member-count samples, and accepts legacy Steam P2P session requests only from the invited friend. It checks channels 0 through 7 for inbound data and logs sizes without recording payloads. A received packet still needs a verified application meaning and a valid reply to qualify for the connectivity milestone. This path does not cover EOS, modern Steam networking interfaces or other channels.

Run the probe with --verify-reader --seconds 6 to check local event delivery. The licensed test received its own lobby message callback as well as the expected metadata field. Switching from normal callbacks to manual dispatch after lobby creation failed this control. Use --invite-friend with the stock guest at the main menu for the real test. Only guest-specific observations during that run count toward the remote result.
