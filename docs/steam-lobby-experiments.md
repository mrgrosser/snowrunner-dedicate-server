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

## Private game-server association control

Real Steam session on build 26218478. Run the probe with `--verify-association --seconds 8`. It checks ownership of its newly created private lobby, opens a UDP socket on loopback, calls the public game-server association API with its ephemeral port, and counts datagrams without persisting packet contents. No guest invitation is sent. The Steam game-server ID is zero because this is an IP/port association.

Before association, the four-seat lobby had zero fields. After association, the exact address and port were independently returned by `GetLobbyGameServer`, and the owning process received a matching `LobbyGameCreated_t`. Steam also exposed three new enumerable keys, `__gameserverIP`, `__gameserverPort` and `__gameserverSteamID`. The local account's rich-presence key names were unchanged. The UDP count was zero over eight seconds. The earlier North Port retail control exposed none of these three fields and returned no association. This difference gives us an observable discriminator between the Steam association route and that particular retail lobby. Valve describes the receiving game as responsible for acting on the event. [ISteamMatchmaking](https://partner.steamgames.com/doc/api/ISteamMatchmaking#LobbyGameCreated_t)

With retail closed, `--launch-own-lobby <steam.exe> --seconds 150` requested Steam launch with `+connect_lobby` for the dynamically created private lobby. Steam tracked the probe itself under SnowRunner's app ID. Its console logged the launch command, an unrecognized `connect_lobby` console command, `WaitingPrevProcess`, and `AppError_16`. No retail game window appeared. This measured the one-account launch conflict before a stock client could inspect the lobby.

For the running-game control, retail SnowRunner opened normally from Steam and reached its main menu. The local ASI loader was temporarily parked with the game closed. Windows module enumeration confirmed that the game had loaded neither a local DirectInput proxy nor any ASI module. With that stock game already open, the probe ran `--open-own-invite <steam.exe> --seconds 50`. It constructed the standard Steam join URL solely from its newly created private lobby and its authenticated owner's Steam ID. The Steam console confirmed URL handling. The probe received a matching `GameLobbyJoinRequested_t` as well as `LobbyGameCreated_t` and independently read back the exact endpoint. Retail was visibly at its main menu on both timed checks. The loopback socket received zero datagrams in 50 seconds. The game exited normally, and the loader was restored with its original SHA-256.

The observer and game shared the same Steam account. The observer's callbacks prove platform dispatch to that process. Delivery to the game's invite handler, native session acceptance, application handshake and independent world entry remain unverified. No third-party lobby or invitation was used. The next discriminating stock experiment requires two independently licensed identities. On the receiving PC, first reproduce a successful retail-to-retail private join as a control. Then offer the independently hosted private lobby and record local invite acceptance, guest membership, and traffic reaching the host in the same time window. Record world loading separately. The source of, and any requirement for, an authenticated Saber session association remain open questions. The compatibility extension's authenticated connection and save registration can be tested independently of Steam's lobby association.

### Two-PC test with the Docker endpoint

On the development PC, sign into the licensed host Steam account and close its retail game. On the gaming PC, use the separately licensed friend account and leave stock SnowRunner at the main menu. On the Docker host, start the approved UDP traffic observer for the server port before sending the invite. Replace all four placeholders below with the actual Python executable, game binary directory, friend's exact Steam display name, and the operator-controlled Docker host's guest-reachable LAN IPv4 address and published UDP port.

```powershell
& '<64-bit-python.exe>' .\server\steam_lobby_probe.py '<SnowRunner-Sources-Bin>' --invite-friend '<friend-display-name>' --associate-endpoint '<Docker-LAN-IPv4>:<published-UDP-port>' --seconds 180
```

The probe creates a private four-seat lobby and resolves a single matching Steam friend. Before sending that one invitation, it checks ownership, Steam's matching game-server-created callback, and the exact IP/port readback. A failed check aborts before the invitation. Only RFC 1918 addresses and ports 1 through 65535 are accepted. The observer closes the lobby when the timer expires.

Have the guest accept once through Steam. Record the guest's visible result and timestamp. The host reports Steam's acceptance of the invite request, observed guest membership events, legacy P2P requests and received packet sizes as separate observations. `udp_datagrams: null` means the advertised endpoint belongs to the external Docker host, so its count must come from the host-side observation. Compare the timestamps before crediting discovery, game recognition, handshake or world entry. No two-account run of this command has been credited.

### Direct Steam server-browser query

Real licensed Windows Steam client and isolated LAN Docker lab, December 2. This experiment uses the published `ISteamMatchmakingServers::PingServer` interface to query a single operator-supplied address. It creates no lobby, publishes no server listing, and sends no invitation. The private lobby controls above exercise a separate interface. The retail reference has yet to demonstrate that SnowRunner uses server-browser queries when joining a co-op lobby. [Valve's direct server-query API](https://partner.steamgames.com/doc/api/ISteamMatchmakingServers#PingServer)

Run `python3 deployment/verify_native_lab.py --traffic` in the lab VM checkout before and after this command with the lab idle. Replace the executable, game directory, and address/port placeholders.

```powershell
& '<64-bit-python.exe>' .\server\steam_lobby_probe.py '<SnowRunner-Sources-Bin>' --ping-private-server '<Docker-LAN-IPv4>:<published-UDP-port>'
```

The probe first passes an ephemeral loopback endpoint to the licensed Steam API and observes a 25-byte `A2S_INFO` query. Its socket intentionally remains silent. Steam returned `ServerFailedToRespond` for that control and independently for the Docker endpoint. Over the final run the Docker UDP count rose from 1 to 2, authenticated packets stayed at 0, and the container start time stayed fixed. An earlier run also produced a failed callback against the lab and an increase from 0 to 1. An experimental loopback reply in the earlier run failed to establish a positive success-callback control, so only the observed outgoing request and actual failure callback qualify as controls. The lab's current UDP game port is reachable but supplies no recognized Steam server-browser response. The distinct-account private-lobby experiment above remains the stock world-entry test.

### Stock main menu compared with a private host

Real licensed session on build 26218478, December 2. The development loader was temporarily parked, and Windows module enumeration confirmed that the main-menu and hosting samples had no loaded project ASIs or local DirectInput proxy. An observer called `GetFriendGamePlayed` for the signed-in account only, queried rich-presence key names without values, and enumerated lobby fields only after checking that the local user owned the reported lobby. To reproduce, run the probe from a separate console while retail is at the main menu:

```powershell
& '<64-bit-python.exe>' .\server\steam_lobby_probe.py '<SnowRunner-Sources-Bin>' --inspect-own-game --seconds 240
```

The watcher publishes changes only. It compares the lobby ID to its first sample in memory and emits an equality flag. No IDs, presence values or server addresses are written by this report. With the observer running, the operator selected Start Co-op, the disposable Black River slot, Create Game, Private, four players and Start Co-op. Crossplay was off and the actual private host reached its garage. A separate one-shot (`--seconds 1`) sample there reproduced the same fields.

| Public account or lobby observation | Retail main menu | Loaded private host |
|---|---|---|
| Current game is SnowRunner | Yes | Yes |
| Locally owned lobby with four seats | Yes | Yes |
| Enumerable lobby data fields | 0 | 0 |
| Associated Steam game server | No | No |
| Game IP, connection port, query port in the game record | All absent | All absent |
| Rich-presence key names | `hydraUID` | `hydraUID` |

During the observed menu-to-host transition, the watcher reported no change in lobby identity relative to its initial sample. After retail exited, the same observer saw the lobby disappear and then the presence key disappear approximately four seconds later. The probe itself was still running in SnowRunner's app context. Consequently, an owned four-seat lobby and the presence of this key can already exist before the player starts hosting a world. Those signals cannot distinguish these two phases on this build. Only the key name was compared. This run cannot establish whether its value or a private backend association changed. Retail's `BackendLog.txt` and `LegacyLog.txt` remained zero bytes in the loaded host, yielding no runtime counts for the host and guest state-machine names found in static assets. The host closed normally and the loader was restored byte-for-byte. [Valve's friends interface](https://partner.steamgames.com/doc/api/ISteamFriends#GetFriendGamePlayed)
