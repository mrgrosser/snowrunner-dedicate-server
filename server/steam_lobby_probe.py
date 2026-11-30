"""Private Steam lobby discovery experiment for the licensed Windows installation."""
import argparse
import ctypes as c
import os
import time
from pathlib import Path

APP_ID = 1465360
PRIVATE_LOBBY = 0
LOBBY_CREATED = 513


class LobbyCreated(c.Structure):
    _fields_ = [("result", c.c_int32), ("lobby", c.c_uint64)]


def run(bin_dir, seconds, invite_friend):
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
        create = bind("SteamAPI_ISteamMatchmaking_CreateLobby", u64, ptr, integer, integer)
        leave = bind("SteamAPI_ISteamMatchmaking_LeaveLobby", None, ptr, u64)
        members = bind("SteamAPI_ISteamMatchmaking_GetNumLobbyMembers", integer, ptr, u64)
        pump = bind("SteamAPI_RunCallbacks", None)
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
            pump()
            time.sleep(0.05)
        result = LobbyCreated()
        if failed.value or not get_result(utils, request, c.byref(result), c.sizeof(result),
                                          LOBBY_CREATED, c.byref(failed)) or failed.value:
            raise RuntimeError("Steam lobby callback retrieval failed")
        if result.result != 1 or not result.lobby:
            raise RuntimeError(f"Private lobby creation returned EResult {result.result}")
        lobby = result.lobby
        print("Steam confirmed private lobby creation for app 1465360", flush=True)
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
            invite = bind("SteamAPI_ISteamMatchmaking_InviteUserToLobby", c.c_bool, ptr, u64, u64)
            if not invite(mm, lobby, matches[0]):
                raise RuntimeError("Steam declined the invitation request")
            print("Steam accepted the invitation request", flush=True)
        deadline = time.monotonic() + seconds
        previous = None
        while time.monotonic() < deadline:
            pump()
            current = members(mm, lobby)
            if current != previous:
                print(f"Lobby member count: {current}", flush=True)
                previous = current
            time.sleep(0.05)
    finally:
        if lobby:
            leave(mm, lobby)
        bind("SteamAPI_Shutdown", None)()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bin_dir", type=Path, help="SnowRunner/Sources/Bin")
    parser.add_argument("--seconds", type=int, default=180)
    parser.add_argument("--invite-friend", help="Send one private invite to this exact display name")
    args = parser.parse_args()
    if args.seconds <= 0:
        parser.error("Duration must be positive")
    run(args.bin_dir, args.seconds, args.invite_friend)
