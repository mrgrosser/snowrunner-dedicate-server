"""Check the user-facing working-copy, Steam routing and offline recovery paths."""
from argparse import Namespace
from contextlib import nullcontext
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / name) for name in ("client/poc", "client", "tools")]
import canonical_client as client
from canonical_sync import inspect_source
import managed_slot
import managed_steam_guard


class CanonicalClientTest(unittest.TestCase):
    def setUp(self):
        parent = tempfile.gettempdir()
        if os.name == "nt" and not parent.startswith("\\\\?\\"):
            parent = "\\\\?\\" + parent
        tmp = tempfile.TemporaryDirectory(dir=parent)
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.home = root / "profile"
        self.home.mkdir()
        self.kit = root / "kit"
        self.kit.mkdir()
        self.remote = root / "userdata/99/1465360/remote"
        self.remote.mkdir(parents=True)
        self.file = self.remote / "CompleteSave1.cfg"
        profile = dict(rank=2, money=40, ownedTrucks={"example": 1})
        save = dict(saveId=2, lastLoadedLevel="level_us_01_01", persistentProfileData=profile,
                    watchPointsData={"data": {"level_us_01_01": {}}}, finishedObjs=["original"])
        self.original = json.dumps({"CompleteSave1": {"SslValue": save}}).encode() + b"\0"
        self.file.write_bytes(self.original)
        (self.remote / "1_sts_level_us_01_01.cfg").write_bytes(b"opaque map")
        self.other = self.remote / "CompleteSave3.cfg"
        self.other.write_bytes(b"unrelated")
        (self.home / "install.json").write_text(json.dumps(dict(version=client.VERSION, game=str(root))))
        cfg = dict(host="example.invalid", port="1234", https_port="1235", world="trial", player="driver", key="13"*32)
        (self.kit / "enrollment.json").write_text(json.dumps(cfg))
        (self.kit / "host.pem").write_text("-----BEGIN CERTIFICATE-----\nYQ==\n-----END CERTIFICATE-----\n")
        self.state = dict(world="trial", level="level_us_01_01", initialized=True, revision=3,
                          profile_revision=2, profile=dict(profile, money=25), towers=["US_01_01_W1"],
                          template_sha256=inspect_source(self.remote, 2)["template_sha256"])
        for stub in (patch.object(client, "manager_lock", return_value=nullcontext()),
                     patch.object(client, "verify_game", side_effect=lambda path: path),
                     patch.object(client, "exclude_game", return_value=nullcontext()),
                     patch.object(client, "require_launch_option"),
                     patch.object(client.world_connection, "remote_folder", return_value=self.remote),
                     patch.object(managed_slot, "_offline_guard", return_value=nullcontext()),
                     patch("managed_steam_guard.require_cloud_off")):
            stub.start()
            self.addCleanup(stub.stop)

    def command(self, op, confirm=None, workspace=None):
        client.run(Namespace(operation=op, slot=2, kit=self.kit, remote=None,
                             confirm=confirm, workspace=workspace), self.home)

    def test_reconstruct_launch_and_restore_even_without_kit_or_server(self):
        self.command("copy")
        self.command("copy", workspace="reconstruction")
        with patch.object(client, "request", return_value=self.state):
            self.command("pull", workspace="reconstruction")
            with self.assertRaisesRegex(ValueError, "explicit|requires"):
                self.command("mount", workspace="reconstruction")
            self.assertFalse((self.home / "canonical-active.json").exists())
            self.assertEqual(self.file.read_bytes(), self.original)
            self.command("mount", "MOUNT 2", "reconstruction")
        self.assertEqual(client.launch_scope(self.home), client.active(self.home)["scope"])
        info = json.loads(self.file.read_bytes().rstrip(b"\0"))["CompleteSave1"]["SslValue"]
        self.assertEqual(info["persistentProfileData"]["money"], 25)
        self.assertTrue(info["watchPointsData"]["data"]["level_us_01_01"]["US_01_01_W1"])
        self.assertEqual(info["finishedObjs"], ["original"])
        self.assertEqual(self.other.read_bytes(), b"unrelated")
        self.kit.rename(self.kit.with_name("offline"))
        self.command("restore", "RESTORE 2")
        self.assertIsNone(client.launch_scope(self.home))
        self.assertEqual(self.file.read_bytes(), self.original)
        self.assertEqual(self.other.read_bytes(), b"unrelated")

    def test_interrupted_handoff_blocks_legacy_and_supports_cancellation(self):
        self.command("copy")
        root, _ = client.enrollment(self.home, self.kit)
        record = dict(scope=root.name, remote=str(self.remote), slot=2)
        (self.home / "canonical-active.json").write_text(json.dumps(record))
        with self.assertRaisesRegex(ValueError, "recovery"):
            client.launch_scope(self.home)
        self.command("restore", "RESTORE 2")
        self.assertIsNone(client.launch_scope(self.home))
        self.assertEqual(hashlib.sha256(self.original).digest(), hashlib.sha256(self.file.read_bytes()).digest())

    def test_ordinary_mode_blocks_new_mount_and_preserves_original(self):
        self.command("copy")
        (self.home / "ordinary-play").write_bytes(b"ordinary\n")
        with self.assertRaisesRegex(ValueError, "play-mode managed"):
            self.command("mount", "MOUNT 2")
        self.assertIsNone(client.active(self.home))
        self.assertEqual(self.file.read_bytes(), self.original)

    def test_missing_first_save_distinguished_from_orphaned_slot_lease(self):
        remote = self.remote.parent.parent / "fresh" / "1465360" / "remote"
        self.assertIsNone(managed_slot.launch_slot(remote))
        self.assertFalse(remote.exists())
        remote.parent.mkdir(parents=True)
        (remote.parent / ".snowrunner-managed-slot-4.json").write_text("{}")
        with self.assertRaisesRegex(ValueError, "Restore"):
            managed_slot.launch_slot(remote)

    def test_persisted_app_launch_option_must_select_the_installed_helper(self):
        config = self.remote.parent.parent / "config/localconfig.vdf"
        config.parent.mkdir()
        game = Path("test-install") / "Sources" / "Bin"
        expected = f'"{game / "PickupWitness.exe"}" prepare-steam %command%'
        def options(value, appid):
            encoded = json.dumps(value)
            config.write_text('"UserLocalConfigStore" { "Software" { "Valve" { "Steam" { "apps" { '
                              + f'"{appid}" {{ "LaunchOptions" {encoded} }}' + ' } } } } }')
        options(expected, "1465360")
        managed_steam_guard.require_launch_option(self.remote, game)
        for alternative, appid in ((expected + " extra", "1465360"), (expected, "1234")):
            options(alternative, appid)
            with self.assertRaisesRegex(ValueError, "launch option"):
                managed_steam_guard.require_launch_option(self.remote, game)

    def test_failed_offline_preflight_leaves_personal_steam_launch_available(self):
        self.command("copy")
        with (patch.object(client, "request", return_value=self.state),
              patch.object(managed_slot, "_offline_guard", side_effect=ValueError("Exit Steam")),
              self.assertRaisesRegex(ValueError, "Exit Steam")):
            self.command("mount", "MOUNT 2")
        self.assertIsNone(client.active(self.home))
        self.assertEqual(self.file.read_bytes(), self.original)
