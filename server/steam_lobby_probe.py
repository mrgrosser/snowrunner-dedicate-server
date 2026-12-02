"""Private Steam lobby discovery experiment for the licensed Windows installation."""
import argparse
import ctypes as c
from contextlib import nullcontext
import ipaddress
import json
import os
import re
import socket
import subprocess
import time
from pathlib import Path

APP_ID = 1465360
PRIVATE_LOBBY = 0
LOBBY_CREATED = 513


class LobbyCreated(c.Structure):
    _fields_ = [("result", c.c_int32), ("lobby", c.c_uint64)]


class Callback(c.Structure):
    _fields_ = [("user", c.c_int), ("kind", c.c_int), ("data", c.c_void_p), ("size", c.c_int)]


class LobbyDataUpdate(c.Structure):
    _fields_ = [("lobby", c.c_uint64), ("member", c.c_uint64), ("success", c.c_uint8)]


class LobbyMemberChange(c.Structure):
    _fields_ = [("lobby", c.c_uint64), ("member", c.c_uint64),
                ("actor", c.c_uint64), ("flags", c.c_uint32)]


class LobbyGameCreated(c.Structure):
    _fields_ = [("lobby", c.c_uint64), ("server", c.c_uint64), ("ip", c.c_uint32), ("port", c.c_uint16)]


def private_endpoint(raw):
    try:
        host, port_text = raw.rsplit(":", 1)
        address = ipaddress.IPv4Address(host)
        if not re.fullmatch(r"[0-9]{1,5}", port_text):
            raise ValueError
        port = int(port_text)
        if not 1 <= port <= 65535 or not any(address in ipaddress.ip_network(block)
                for block in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")):
            raise ValueError
    except ValueError:
        raise argparse.ArgumentTypeError("Expected an RFC 1918 IPv4 address and UDP port 1..65535") from None
    return int(address), port


def association_control(bind, mm, lobby, seconds, steam_exe=None, open_invite=False, endpoint=None):
    """Set and verify an association in the probe's own newly created private lobby."""
    ptr, u64, integer = c.c_void_p, c.c_uint64, c.c_int
    user = bind("SteamAPI_SteamUser_v021", ptr)()
    if not user:
        raise RuntimeError("Steam user unavailable")
    self_id = bind("SteamAPI_ISteamUser_GetSteamID", u64, ptr)(user)
    owner = bind("SteamAPI_ISteamMatchmaking_GetLobbyOwner", u64, ptr, u64)(mm, lobby)
    if not self_id or owner != self_id:
        raise RuntimeError("Only the probe owner's private lobby can run this control")
    pipe = bind("SteamAPI_GetHSteamPipe", integer)()
    frame = bind("SteamAPI_ManualDispatch_RunFrame", None, integer)
    next_event = bind("SteamAPI_ManualDispatch_GetNextCallback", c.c_bool, integer, c.POINTER(Callback))
    free = bind("SteamAPI_ManualDispatch_FreeLastCallback", None, integer)
    set_server = bind("SteamAPI_ISteamMatchmaking_SetLobbyGameServer", None, ptr, u64, c.c_uint32, c.c_uint16, u64)
    get_server = bind("SteamAPI_ISteamMatchmaking_GetLobbyGameServer", c.c_bool, ptr, u64, ptr, ptr, ptr)
    before = presence_keys(bind, self_id)
    callback = Callback()
    observed = False
    join_requested = False
    packets = 0
    with (nullcontext() if endpoint else socket.socket(socket.AF_INET, socket.SOCK_DGRAM)) as listener:
        if listener is None:
            address, port = endpoint
        else:
            listener.bind(("127.0.0.1", 0))
            listener.setblocking(False)
            address, port = 0x7f000001, listener.getsockname()[1]
        set_server(mm, lobby, address, port, 0)
        if steam_exe:
            args = ([f"steam://joinlobby/{APP_ID}/{lobby}/{self_id}"] if open_invite else
                    ["-applaunch", str(APP_ID), "+connect_lobby", str(lobby)])
            subprocess.run([str(steam_exe.resolve(strict=True)), *args], timeout=10, check=True)
            print("Requested retail Steam launch for this private lobby", flush=True)
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            frame(pipe)
            while next_event(pipe, c.byref(callback)):
                try:
                    if callback.kind == 509 and callback.size >= LobbyGameCreated.port.offset + 2:
                        event = LobbyGameCreated.from_address(callback.data)
                        if (event.lobby, event.server, event.ip, event.port) == (lobby, 0, address, port):
                            observed = True
                    elif callback.kind == 333 and callback.size >= 16:
                        requested_lobby, _ = (u64 * 2).from_address(callback.data)
                        if requested_lobby == lobby:
                            join_requested = True
                finally:
                    free(pipe)
            if listener is not None:
                try:
                    listener.recvfrom(65535)
                    packets += 1
                except BlockingIOError:
                    pass
            elif observed:
                break
            time.sleep(.025)
        ip, numeric_port, server_id = c.c_uint32(), c.c_uint16(), u64()
        associated = get_server(mm, lobby, c.byref(ip), c.byref(numeric_port), c.byref(server_id))
        exact = associated and (ip.value, numeric_port.value, server_id.value) == (address, port, 0)
    print(json.dumps({"association_readback_exact": exact, "matching_lobby_game_created": observed,
                      "probe_received_matching_join_request": join_requested,
                      "local_presence_key_names_unchanged": before == presence_keys(bind, self_id),
                      "lobby_after": describe_lobby(bind, mm, lobby),
                      "udp_datagrams": None if endpoint else packets}), flush=True)
    if not exact or not observed:
        raise RuntimeError("Missing independent association readback or matching Steam callback")


def observe_peer(bind, mm, lobby, guest, seconds, verify):
    """Observe only the invitee's Steam P2P session and packets on channels 0..7."""
    ptr, u64, integer = c.c_void_p, c.c_uint64, c.c_int
    net = bind("SteamAPI_SteamNetworking_v006", ptr)()
    if not net:
        raise RuntimeError("Legacy Steam P2P interface unavailable")
    accept = bind("SteamAPI_ISteamNetworking_AcceptP2PSessionWithUser", c.c_bool, ptr, u64)
    close = bind("SteamAPI_ISteamNetworking_CloseP2PSessionWithUser", c.c_bool, ptr, u64)
    available = bind("SteamAPI_ISteamNetworking_IsP2PPacketAvailable", c.c_bool, ptr, ptr, integer)
    read = bind("SteamAPI_ISteamNetworking_ReadP2PPacket", c.c_bool, ptr, ptr, c.c_uint32, ptr, ptr, integer)
    members = bind("SteamAPI_ISteamMatchmaking_GetNumLobbyMembers", integer, ptr, u64)
    pipe = bind("SteamAPI_GetHSteamPipe", integer)()
    frame = bind("SteamAPI_ManualDispatch_RunFrame", None, integer)
    next_event = bind("SteamAPI_ManualDispatch_GetNextCallback", c.c_bool, integer, c.POINTER(Callback))
    free = bind("SteamAPI_ManualDispatch_FreeLastCallback", None, integer)
    if verify:
        send = bind("SteamAPI_ISteamMatchmaking_SendLobbyChatMsg", c.c_bool, ptr, u64, ptr, integer)
        if not send(mm, lobby, b"control", 7):
            raise RuntimeError("Local lobby callback control send failed")
    event = Callback()
    local_control = False
    connected = False
    member_entered = False
    p2p_requested = False
    previous = None
    deadline = time.monotonic() + seconds
    try:
        while time.monotonic() < deadline:
            frame(pipe)
            while next_event(pipe, c.byref(event)):
                try:
                    if event.kind == 1202 and event.size >= 8:
                        if c.c_uint64.from_address(event.data).value == guest:
                            p2p_requested = True
                            connected = accept(net, guest)
                            print(f"utc_ms={time.time_ns() // 1_000_000} Invited peer requested Steam P2P; accepted={connected}", flush=True)
                    elif event.kind == 506 and event.size >= 28:
                        change = LobbyMemberChange.from_address(event.data)
                        if change.lobby == lobby and change.member == guest:
                            member_entered |= bool(change.flags & 1)
                            print(f"utc_ms={time.time_ns() // 1_000_000} Invited lobby member state flags={change.flags}", flush=True)
                    elif event.kind == 507 and event.size >= 16:
                        target, author = (u64 * 2).from_address(event.data)
                        if target == lobby and author == guest:
                            print("Invited peer sent a lobby message", flush=True)
                        if verify and target == lobby:
                            local_control = True
                finally:
                    free(pipe)
            current = members(mm, lobby)
            if current != previous:
                print(f"Lobby member count: {current}", flush=True)
                previous = current
            if connected:
                for channel in range(8):
                    size = c.c_uint32()
                    if available(net, c.byref(size), channel) and size.value <= 1024 * 1024:
                        packet = c.create_string_buffer(max(1, size.value))
                        sender = u64()
                        if read(net, packet, len(packet), c.byref(size), c.byref(sender), channel) and sender.value == guest:
                            print(f"utc_ms={time.time_ns() // 1_000_000} Invited peer packet: channel={channel} bytes={size.value}", flush=True)
            time.sleep(0.05)
    finally:
        if connected:
            close(net, guest)
    if verify and not local_control:
        raise RuntimeError("Missing local lobby callback control")
    if verify:
        print("Local lobby message callback verified", flush=True)
    if guest:
        print(json.dumps({"observer_saw_guest_enter": member_entered,
                          "observer_saw_guest_legacy_p2p_request": p2p_requested}), flush=True)


def describe_lobby(bind, mm, lobby):
    ptr, u64, integer = c.c_void_p, c.c_uint64, c.c_int

    def method(name, result, *extra):
        return bind("SteamAPI_ISteamMatchmaking_" + name, result, ptr, u64, *extra)

    count = method("GetLobbyDataCount", integer)(mm, lobby)
    by_index = method("GetLobbyDataByIndex", c.c_bool, integer, ptr, integer, ptr, integer)
    fields = []
    for index in range(count):
        key, value = c.create_string_buffer(256), c.create_string_buffer(8192)
        if not by_index(mm, lobby, index, key, len(key), value, len(value)):
            raise RuntimeError("Lobby metadata enumeration failed")
        fields.append({"key": safe_label(key.value), "value_bytes": len(value.value)})
    ip, port, server = c.c_uint32(), c.c_uint16(), u64()
    associated = method("GetLobbyGameServer", c.c_bool, ptr, ptr, ptr)(
        mm, lobby, c.byref(ip), c.byref(port), c.byref(server))
    return {"fields": fields, "member_limit": method("GetLobbyMemberLimit", integer)(mm, lobby),
            "associated_game_server": associated}


def safe_label(raw):
    label = (raw or b"").decode("utf-8", "replace")
    if re.fullmatch(r"[A-Za-z_][A-Za-z_0-9.-]{0,63}", label) and not re.search(r"\d{6}", label):
        return label
    return "<opaque key>"


def presence_keys(bind, user):
    ptr, u64, integer = c.c_void_p, c.c_uint64, c.c_int
    friends = bind("SteamAPI_SteamFriends_v017", ptr)()
    if not friends:
        raise RuntimeError("Steam friends interface unavailable")
    count = bind("SteamAPI_ISteamFriends_GetFriendRichPresenceKeyCount", integer, ptr, u64)
    key_at = bind("SteamAPI_ISteamFriends_GetFriendRichPresenceKeyByIndex", c.c_char_p, ptr, u64, integer)
    keys = [key_at(friends, user, i) for i in range(count(friends, user))]
    return sorted(safe_label(key) for key in keys)


class FriendGameInfo(c.Structure):
    _fields_ = [("game", c.c_uint64), ("ip", c.c_uint32), ("port", c.c_uint16),
                ("query_port", c.c_uint16), ("lobby", c.c_uint64)]


def own_game_view(bind, mm, baseline_lobby=None):
    ptr, u64 = c.c_void_p, c.c_uint64
    user = bind("SteamAPI_SteamUser_v021", ptr)()
    friends = bind("SteamAPI_SteamFriends_v017", ptr)()
    if not user or not friends:
        raise RuntimeError("Steam user/friends interface unavailable")
    self_id = bind("SteamAPI_ISteamUser_GetSteamID", u64, ptr)(user)
    if not self_id:
        raise RuntimeError("Steam account unavailable")
    info = FriendGameInfo()
    pump = bind("SteamAPI_RunCallbacks", None)
    for _ in range(20):
        pump()
        time.sleep(.05)
    found = bind("SteamAPI_ISteamFriends_GetFriendGamePlayed", c.c_bool, ptr, u64,
                 c.POINTER(FriendGameInfo))(friends, self_id, c.byref(info))
    report = {"own_game_returned": bool(found), "own_presence_keys": presence_keys(bind, self_id)}
    if found:
        report.update(snowrunner_app=(info.game & 0xffffff) == APP_ID, lobby_exposed=bool(info.lobby),
                      game_ip_exposed=bool(info.ip), game_port_exposed=bool(info.port),
                      query_port_exposed=bool(info.query_port))
        if baseline_lobby is not None:
            report["same_as_initial_lobby"] = bool(baseline_lobby and info.lobby == baseline_lobby)
        if info.lobby and report["snowrunner_app"]:
            owner = bind("SteamAPI_ISteamMatchmaking_GetLobbyOwner", u64, ptr, u64)(mm, info.lobby)
            report["local_is_owner"] = owner == self_id
            if owner == self_id:
                report["owned_lobby"] = describe_lobby(bind, mm, info.lobby)
    return report, info.lobby if found else 0


def inspect_invited_lobby(bind, mm, console_log):
    # Use only the latest SnowRunner invite accepted on this PC. Never print the URL.
    matches = re.findall(r"ExecuteSteamURL: \"steam://joinlobby/1465360/(\d+)/(\d+)",
                         console_log.read_text(encoding="utf-8", errors="replace"))
    if not matches:
        raise RuntimeError("No accepted SnowRunner lobby invitation found")
    lobby, inviter = map(int, matches[-1])
    bind("SteamAPI_ManualDispatch_Init", None)()
    pipe = bind("SteamAPI_GetHSteamPipe", c.c_int)()
    frame = bind("SteamAPI_ManualDispatch_RunFrame", None, c.c_int)
    next_callback = bind("SteamAPI_ManualDispatch_GetNextCallback", c.c_bool, c.c_int, c.POINTER(Callback))
    free = bind("SteamAPI_ManualDispatch_FreeLastCallback", None, c.c_int)
    if not bind("SteamAPI_ISteamMatchmaking_RequestLobbyData", c.c_bool, c.c_void_p, c.c_uint64)(mm, lobby):
        raise RuntimeError("Steam declined the metadata request")
    deadline = time.monotonic() + 15
    callback = Callback()
    while time.monotonic() < deadline:
        frame(pipe)
        while next_callback(pipe, c.byref(callback)):
            try:
                if callback.kind == 505 and callback.size > LobbyDataUpdate.success.offset:
                    update = LobbyDataUpdate.from_address(callback.data)
                    if update.lobby == lobby == update.member:
                        if not update.success:
                            raise RuntimeError("Steam reported the invited lobby unavailable")
                        result = describe_lobby(bind, mm, lobby)
                        result["cached_inviter_presence_keys"] = presence_keys(bind, inviter)
                        return result
            finally:
                free(pipe)
        time.sleep(0.05)
    raise TimeoutError("No matching Steam lobby metadata update arrived")


def run(bin_dir, seconds, invite_friend, inspect_log=None, verify_reader=False, verify_association=False,
        launch_own_lobby=None, open_own_invite=None, associate_endpoint=None, ping_endpoint=None,
        inspect_own_game=False):
    if associate_endpoint and not invite_friend:
        raise ValueError("An associated endpoint requires one explicitly selected Steam friend")
    steam = c.CDLL(str((bin_dir / "steam_api64.dll").resolve()))

    def bind(name, result, *arguments):
        func = getattr(steam, name)
        func.restype = result
        func.argtypes = arguments
        return func

    ptr, u64, integer = c.c_void_p, c.c_uint64, c.c_int
    # This setting applies only to this test process. Steam verifies the license.
    os.environ["SteamAppId"] = str(APP_ID)
    if not bind("SteamAPI_Init", c.c_bool)():
        raise RuntimeError("Steam initialization failed. Check the signed-in Steam session.")
    lobby = None
    try:
        utils = bind("SteamAPI_SteamUtils_v010", ptr)()
        apps = bind("SteamAPI_SteamApps_v008", ptr)()
        mm = bind("SteamAPI_SteamMatchmaking_v009", ptr)()
        if not all((utils, apps, mm)):
            raise RuntimeError("Steam interface unavailable")
        if bind("SteamAPI_ISteamUtils_GetAppID", c.c_uint32, ptr)(utils) != APP_ID:
            raise RuntimeError("Unexpected Steam application context")
        if not bind("SteamAPI_ISteamApps_BIsSubscribedApp", c.c_bool, ptr, c.c_uint32)(apps, APP_ID):
            raise RuntimeError("Steam did not confirm the SnowRunner subscription")
        if ping_endpoint:
            if __package__:
                from .steam_server_query import verify_private_server
            else:
                from steam_server_query import verify_private_server
            verify_private_server(bind, ping_endpoint)
            return
        if inspect_own_game:
            baseline = None
            previous = None
            deadline = time.monotonic() + seconds
            while time.monotonic() < deadline:
                report, current = own_game_view(bind, mm, baseline)
                if baseline is None:
                    baseline = current
                if report != previous:
                    print(json.dumps(dict(utc_ms=time.time_ns() // 1_000_000, **report)), flush=True)
                    previous = report
            return
        if inspect_log:
            print(json.dumps(inspect_invited_lobby(bind, mm, inspect_log)), flush=True)
            return
        create = bind("SteamAPI_ISteamMatchmaking_CreateLobby", u64, ptr, integer, integer)
        leave = bind("SteamAPI_ISteamMatchmaking_LeaveLobby", None, ptr, u64)
        bind("SteamAPI_ManualDispatch_Init", None)()
        pipe = bind("SteamAPI_GetHSteamPipe", integer)()
        frame = bind("SteamAPI_ManualDispatch_RunFrame", None, integer)
        completed = bind("SteamAPI_ISteamUtils_IsAPICallCompleted", c.c_bool,
                         ptr, u64, c.POINTER(c.c_bool))
        get_result = bind("SteamAPI_ISteamUtils_GetAPICallResult", c.c_bool,
                          ptr, u64, ptr, integer, integer, c.POINTER(c.c_bool))
        request = create(mm, PRIVATE_LOBBY, 4)
        if not request:
            raise RuntimeError("Steam rejected the lobby request")
        failed = c.c_bool()
        deadline = time.monotonic() + 30
        while not completed(utils, request, c.byref(failed)):
            if time.monotonic() >= deadline:
                raise TimeoutError("No private lobby result within 30 seconds")
            frame(pipe)
            time.sleep(0.05)
        result = LobbyCreated()
        if failed.value or not get_result(utils, request, c.byref(result), c.sizeof(result),
                                          LOBBY_CREATED, c.byref(failed)) or failed.value:
            raise RuntimeError("Steam lobby callback retrieval failed")
        if result.result != 1 or not result.lobby:
            raise RuntimeError(f"Private lobby creation returned EResult {result.result}")
        lobby = result.lobby
        print("Steam confirmed private lobby creation for app 1465360", flush=True)
        print(json.dumps(describe_lobby(bind, mm, lobby)), flush=True)
        if verify_association or launch_own_lobby or open_own_invite:
            association_control(bind, mm, lobby, seconds, launch_own_lobby or open_own_invite,
                                open_invite=bool(open_own_invite))
            return
        if verify_reader:
            set_data = bind("SteamAPI_ISteamMatchmaking_SetLobbyData", c.c_bool, ptr, u64, c.c_char_p, c.c_char_p)
            if not set_data(mm, lobby, b"reader_control", b"ok"):
                raise RuntimeError("Steam declined the positive control field")
            expected = {"key": "reader_control", "value_bytes": 2}
            if expected not in describe_lobby(bind, mm, lobby)["fields"]:
                raise RuntimeError("Metadata reader missed the positive control")
            print("Positive control field verified", flush=True)
        guest = None
        if invite_friend:
            friends = bind("SteamAPI_SteamFriends_v017", ptr)()
            if not friends:
                raise RuntimeError("Steam friends interface unavailable")
            immediate = 4
            count = bind("SteamAPI_ISteamFriends_GetFriendCount", integer, ptr, integer)
            by_index = bind("SteamAPI_ISteamFriends_GetFriendByIndex", u64, ptr, integer, integer)
            name = bind("SteamAPI_ISteamFriends_GetFriendPersonaName", c.c_char_p, ptr, u64)
            ids = [by_index(friends, i, immediate) for i in range(count(friends, immediate))]
            matches = [uid for uid in ids if (name(friends, uid) or b"").decode("utf-8").casefold()
                       == invite_friend.casefold()]
            if len(matches) != 1:
                raise RuntimeError("Expected exactly one matching Steam friend")
            if associate_endpoint:
                association_control(bind, mm, lobby, 10, endpoint=associate_endpoint)
            invite = bind("SteamAPI_ISteamMatchmaking_InviteUserToLobby", c.c_bool, ptr, u64, u64)
            if not invite(mm, lobby, matches[0]):
                raise RuntimeError("Steam declined the invitation request")
            print(f"utc_ms={time.time_ns() // 1_000_000} Steam accepted the invitation request", flush=True)
            guest = matches[0]
        observe_peer(bind, mm, lobby, guest, seconds, verify_reader)
    finally:
        if lobby:
            leave(mm, lobby)
        bind("SteamAPI_Shutdown", None)()


def parse_arguments(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bin_dir", type=Path, help="SnowRunner/Sources/Bin")
    parser.add_argument("--seconds", type=int, default=180)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--inspect-own-game", action="store_true",
                      help="Read the local Steam account's current game endpoint flags and presence key names")
    mode.add_argument("--ping-private-server", type=private_endpoint, metavar="PRIVATE_IPV4:PORT",
                      help="Test the Steam server-browser query against an unlisted loopback control and the operator's LAN server")
    mode.add_argument("--invite-friend", action="append", help="Send one private invite to this exact display name")
    mode.add_argument("--inspect-invited", type=Path, help="Read latest accepted SnowRunner lobby from this Steam console log")
    mode.add_argument("--verify-reader", action="store_true", help="Set and read a diagnostic field on a disposable probe lobby")
    mode.add_argument("--verify-association", action="store_true", help="Verify an isolated loopback game-server association on an owned private lobby")
    mode.add_argument("--launch-own-lobby", type=Path, metavar="STEAM_EXE",
                      help="Run the association control and start retail with +connect_lobby for this newly created lobby")
    mode.add_argument("--open-own-invite", type=Path, metavar="STEAM_EXE",
                      help="Open the Steam join URL for this newly created private lobby on its owner's PC")
    parser.add_argument("--associate-endpoint", type=private_endpoint, metavar="PRIVATE_IPV4:PORT",
                        help="Verify the operator's private UDP server association before the single friend's invite")
    args = parser.parse_args(argv)
    if args.invite_friend:
        if len(args.invite_friend) != 1 or not args.invite_friend[0].strip():
            parser.error("Supply exactly one nonempty --invite-friend")
        args.invite_friend = args.invite_friend[0]
    if args.associate_endpoint and not args.invite_friend:
        parser.error("--associate-endpoint requires --invite-friend")
    if args.seconds <= 0:
        parser.error("Duration must be positive")
    return args


if __name__ == "__main__":
    args = parse_arguments()
    run(args.bin_dir, args.seconds, args.invite_friend, args.inspect_invited, args.verify_reader,
        args.verify_association, args.launch_own_lobby, args.open_own_invite, args.associate_endpoint,
        args.ping_private_server, args.inspect_own_game)
