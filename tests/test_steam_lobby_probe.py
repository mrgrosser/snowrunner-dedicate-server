import argparse
import contextlib
import ctypes
import io
import unittest
from unittest.mock import patch

from server import steam_lobby_probe as probe


class AssociationTests(unittest.TestCase):
    def test_command_requires_one_named_friend_and_private_address(self):
        endpoint = ["--associate-endpoint", "172.16.4.2:38622"]
        args = probe.parse_arguments(["bin", "--invite-friend", "My Friend", *endpoint])
        self.assertEqual(args.invite_friend, "My Friend")
        self.assertEqual(args.associate_endpoint, (0xac100402, 38622))
        for flags in ([], ["--verify-association"], ["--invite-friend", " "],
                      ["--invite-friend", "one", "--invite-friend", "two"]):
            with self.subTest(flags=flags), contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                probe.parse_arguments(["bin", *endpoint, *flags])
        for bad in ("8.8.8.8:443", "127.0.0.1:12", "10.0.0.1:0", "10.0.0.1:65536",
                    "example.org:100", "[::1]:22", "172.32.0.5:1"):
            with self.subTest(bad=bad), self.assertRaises(argparse.ArgumentTypeError):
                probe.private_endpoint(bad)

    def test_remote_association_requires_owner_callback_and_exact_readback(self):
        endpoint = (0xac100402, 38622)
        lobby, owner = 123, 456
        for case in ("success", "foreign_owner", "wrong_port", "no_callback"):
            with self.subTest(case=case):
                event = probe.LobbyGameCreated(lobby, 0, *endpoint)
                calls = []

                def next_event(pipe, target):
                    if case == "no_callback" or "event" in calls:
                        return False
                    calls.append("event")
                    cb = target._obj
                    cb.kind, cb.size, cb.data = 509, ctypes.sizeof(event), ctypes.addressof(event)
                    return True

                def get_server(mm, lobby_id, ip, port, server_id):
                    ip._obj.value, port._obj.value = endpoint
                    if case == "wrong_port":
                        port._obj.value += 1
                    return True

                def bind(name, *signature):
                    return {
                        "SteamUser_v021": lambda: 1,
                        "ISteamUser_GetSteamID": lambda _: owner,
                        "ISteamMatchmaking_GetLobbyOwner": lambda *_: owner + (case == "foreign_owner"),
                        "GetHSteamPipe": lambda: 1,
                        "ManualDispatch_RunFrame": lambda _: None,
                        "ManualDispatch_GetNextCallback": next_event,
                        "ManualDispatch_FreeLastCallback": lambda _: None,
                        "ISteamMatchmaking_SetLobbyGameServer": lambda *args: calls.append(args),
                        "ISteamMatchmaking_GetLobbyGameServer": get_server,
                    }[name.removeprefix("SteamAPI_")]

                with patch.object(probe, "presence_keys", return_value=[]), \
                     patch.object(probe, "describe_lobby", return_value={}), \
                     contextlib.redirect_stdout(io.StringIO()):
                    if case == "success":
                        probe.association_control(bind, 1, lobby, .05, endpoint=endpoint)
                    else:
                        with self.assertRaises(RuntimeError):
                            probe.association_control(bind, 1, lobby, .05, endpoint=endpoint)
                if case == "foreign_owner":
                    self.assertEqual(calls, [])
                else:
                    self.assertIn((1, lobby, *endpoint, 0), calls)
