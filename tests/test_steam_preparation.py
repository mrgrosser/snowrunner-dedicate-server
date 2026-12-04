"""Exercise Setup and Steam preparation on a temporary installation and generated saves."""
from argparse import Namespace
from contextlib import contextmanager, redirect_stdout
import hmac
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / name) for name in ("client/poc", "client", "tools")]

import auto_lifecycle as lifecycle
import automatic_campaign
import black_river_projection as projection
from campaign import BLACK_RIVER
import manager
from test_automatic_campaign import generated, parked_row
import world_connection


class SetupSteamTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.kit = self.root / "kit"
        self.game = self.root / "game"
        self.remote = self.root / "1465360" / "remote"
        self.home = self.root / "appdata" / "SnowRunnerDedicatedPOC"
        payload = self.kit / "payload"
        for path in (payload, self.game, self.remote):
            path.mkdir(parents=True)
        self.exe = self.game / "SnowRunner.exe"
        self.exe.write_bytes(b"fixture game")
        hashes = {}
        for name in manager.FILES:
            path = self.kit / "SnowRunnerClient.exe" if name == "PickupWitness.exe" else payload / name
            path.write_bytes(name.encode())
            hashes[name] = manager.digest(path)
        (payload / "files.json").write_text(json.dumps(hashes))
        self.personal = self.remote / "CompleteSave.cfg"
        self.personal.write_text(json.dumps({"CompleteSave": {"SslValue": {
            "saveId": 1, "lastLoadedLevel": "level_us_02_01", "garagesData": {}, "gameTime": 2}}}))
        self.world = "invited_black_river"
        self.code = "SR" + "-TEST" * 4
        self.enrollment = dict(host="example.invalid", port=31000, https_port=31001,
                               world=self.world, player="guest", key="34" * 32)
        (self.kit / "host.pem").write_bytes(b"-----BEGIN CERTIFICATE-----\nZm9v\n-----END CERTIFICATE-----\n")
        (self.kit / "enrollment.json").write_text(json.dumps(self.enrollment))
        (self.kit / "automatic-world.json").write_text(json.dumps(dict(world=self.world, version=1)))
        owner = hmac.digest(bytes.fromhex(self.enrollment["key"]), b"snowrunner-public-player-id-v1\0guest",
                            "sha256")[:16].hex()
        self.catalog = dict(world=self.world, level=BLACK_RIVER, full=True, owner_id=owner,
                            revision=19, vehicles=[], boot_id="01" * 16)
        self.locked = False
        self.requests = []
        self.mock(patch.dict(os.environ, LOCALAPPDATA=str(self.home.parent), SteamAppId="1465360"))
        self.mock(patch.object(manager, "__file__", str(self.kit / "manager.py")))
        self.mock(patch.object(manager, "GAME_HASH", manager.digest(self.exe)))
        self.mock(patch.object(manager, "game_closed"))
        self.mock(patch.object(automatic_campaign, "game_closed"))
        self.mock(patch.object(world_connection, "remote_folder", return_value=self.remote))
        self.mock(patch.object(lifecycle, "exclude_game", self.exclusion))
        self.mock(patch.object(manager, "request", side_effect=self.response))
        self.http = self.mock(patch.object(lifecycle, "request", side_effect=self.response))
        self.win = self.mock(patch.object(lifecycle.ctypes, "windll", create=True))
        self.launch = self.mock(patch.object(subprocess, "run", side_effect=self.start_game))

    def mock(self, patcher):
        self.addCleanup(patcher.stop)
        return patcher.start()

    @contextmanager
    def exclusion(self, path):
        self.assertEqual(path, self.exe)
        self.assertFalse(self.locked)
        self.locked = True
        try:
            yield
        finally:
            self.locked = False

    def response(self, home, profile, endpoint, body=None, *, scoped):
        self.assertFalse(scoped)
        self.assertEqual(profile["world"], self.world)
        self.requests.append(endpoint)
        if endpoint == "worlds":
            return {"worlds": [dict(world="default", revision=3, level="level_us_02_01", hour=4),
                               dict(world=self.world, revision=19, level=BLACK_RIVER, hour=18)]}
        self.assertEqual(endpoint, "campaign/catalog")
        request = json.loads(body)
        self.assertEqual(request["world"], self.world)
        if request.get("code", self.code) != self.code:
            raise manager.ServiceError(403, "Invitation rejected by test server")
        if home == self.home:
            self.assertTrue(self.locked)
        return self.catalog.copy()

    def start_game(self, command, *, cwd, env):
        self.assertFalse(self.locked)
        self.assertEqual(command, [str(self.exe), "-fixture"])
        self.assertEqual(env["PYINSTALLER_RESET_ENVIRONMENT"], "1")
        self.assertEqual(cwd, Path.cwd())
        return subprocess.CompletedProcess(command, 23)

    def setup_client(self, code=None, answers=None):
        flags = Namespace(action="setup", game_bin=self.game, choose_launch=True, persistent_slot=True,
                          pickup_permit=None, enable_pickup=False)
        stage = manager.stage_world
        def checked_stage(*args):
            self.assertTrue(self.locked)
            return stage(*args)
        stdout = io.StringIO()
        with (patch.object(manager, "stage_world", side_effect=checked_stage),
              patch.object(sys, "stdin", io.StringIO((code or self.code) + "\n")),
              patch("builtins.input", side_effect=answers or ["Y", "3"]), redirect_stdout(stdout)):
            manager.run(flags)
        return stdout.getvalue()

    def prepare(self):
        return lifecycle.prepare_and_launch(self.home, [str(self.exe), "-fixture"])

    def test_ordinary_and_managed_play_with_retail_changed_campaign(self):
        self.setup_client(answers=["Y", "3"])
        save = self.remote / "CompleteSave2.cfg"
        modified = save.read_bytes().rstrip(b"\0") + b" \0"
        save.write_bytes(modified)
        permit = (self.home / "pickup-permit.json").read_bytes()
        manager.run(Namespace(action="play-mode", mode="ordinary"))
        self.requests.clear()
        self.assertEqual(self.prepare(), 23)
        self.assertEqual(self.launch.call_args.kwargs["env"]["SNOWRUNNER_ORDINARY_PLAY"], "1")
        self.assertEqual(self.requests, [])
        self.exe.write_bytes(b"updated retail executable")
        self.assertEqual(self.prepare(), 23)
        with self.assertRaisesRegex(ValueError, "Unsupported game executable"):
            manager.run(Namespace(action="play-mode", mode="managed"))
        self.exe.write_bytes(b"fixture game")
        manager.run(Namespace(action="play-mode", mode="managed"))
        with self.assertRaisesRegex(ValueError, "Campaign differs"):
            self.prepare()
        self.assertEqual((self.home / "pickup-permit.json").read_bytes(), permit)
        self.assertEqual(save.read_bytes(), modified)
        self.assertEqual(self.launch.call_count, 2)

    def test_slot_four_with_campaign_shows_reason_and_accepts_another_slot(self):
        names = ["CompleteSave3.cfg", "3_fog_level_us_01_01.cfg", "3_sts_level_us_01_01.cfg"]
        for name in names:
            (self.remote / name).write_bytes(b"existing data")
        output = io.StringIO()
        with patch("builtins.input", side_effect=["4", "3"]), redirect_stdout(output):
            self.assertEqual(manager.choose_setup_slot(self.remote), (3, None))
        self.assertIn("Slot 3: available", output.getvalue())
        self.assertIn("Slot 4: campaign file present", output.getvalue())
        for name in names:
            self.assertIn(name, output.getvalue())
            self.assertEqual((self.remote / name).read_bytes(), b"existing data")
        with self.assertRaises(ValueError):
            manager.stage_world(self.remote, b"{}", 4)

    def test_orphaned_map_blocks_slot_and_no_free_slot_does_not_prompt(self):
        for name in ("CompleteSave1.cfg", "CompleteSave2.cfg", "3_unknown.cfg"):
            (self.remote / name).write_bytes(b"existing data")
        output = io.StringIO()
        with (patch("builtins.input") as prompt, redirect_stdout(output),
              self.assertRaisesRegex(ValueError, "No unused slot")):
            manager.choose_setup_slot(self.remote)
        prompt.assert_not_called()
        self.assertIn("Slot 4: slot files present without a campaign", output.getvalue())

    def test_slot_four_backup_and_staging(self):
        other = {name: b"personal campaign" for name in ("CompleteSave1.cfg", "CompleteSave2.cfg")}
        old = {name: b"prior slot four " + name.encode() for name in
               ("CompleteSave3.cfg", "3_fog_level_us_01_01.cfg", "3_sts_level_us_01_01.cfg")}
        for name, data in (old | other).items():
            (self.remote / name).write_bytes(data)
        output = self.setup_client(answers=["Y", "BACK UP 4"])
        self.assertIn("Verified backup", output)
        backup, = (self.home / "backups").glob("slot-4-*")
        for name in old:
            self.assertEqual((backup / name).read_bytes(), old[name])
        for name in other:
            self.assertEqual((self.remote / name).read_bytes(), other[name])
        self.assertEqual(json.loads((self.remote / "CompleteSave3.cfg").read_bytes())["CompleteSave3"]["SslValue"]["saveId"], 4)
        self.assertEqual(json.loads((self.home / "disposable.json").read_bytes())["slot"], 4)

    def test_slot_four_change_and_failed_staging_preserve_original(self):
        file = self.remote / "CompleteSave3.cfg"
        file.write_bytes(b"original")
        expected = {file.name: manager.digest(file)}
        file.write_bytes(b"another version")
        with self.assertRaisesRegex(ValueError, "changed since selection"):
            manager.stage_recovered_slot(self.home, self.remote, b"{}", expected)
        self.assertEqual(file.read_bytes(), b"another version")
        file.write_bytes(b"original")
        with patch.object(manager, "stage_world", side_effect=ValueError("cannot stage")), self.assertRaisesRegex(ValueError, "cannot stage"):
            manager.stage_recovered_slot(self.home, self.remote, b"{}", expected)
        self.assertEqual(file.read_bytes(), b"original")

    def test_steam_account_lookup_does_not_borrow_another_players_saves(self):
        steam = self.root / "Steam"
        for account in (10, 20):
            path = steam / "userdata" / str(account) / "1465360/remote"
            path.mkdir(parents=True)
            (path / "CompleteSave.cfg").write_bytes(b"test")
        self.assertEqual(world_connection.steam_save_folder(steam, 20), path)
        with self.assertRaisesRegex(ValueError, "signed-in Steam account"):
            world_connection.steam_save_folder(steam, 30)
        with self.assertRaisesRegex(ValueError, "Sign in"):
            world_connection.steam_save_folder(steam, None)

    def test_bundled_invitation_does_not_consume_an_answer(self):
        (self.kit / "INVITATION.txt").write_text(self.code.lower() + "\n", encoding="utf-8-sig")
        output = self.setup_client("not an invitation")
        self.assertIn("Shared world invitation accepted.", output)
        self.assertNotIn(self.code, output)
        self.assertTrue((self.home / "install.json").is_file())

    def test_blank_invitation_is_rejected_locally(self):
        with self.assertRaisesRegex(ValueError, "complete SR invitation"):
            self.setup_client(" ")
        self.assertEqual(self.requests, ["worlds"])
        self.assertFalse(self.home.exists())

    def compatible_slot(self):
        source = self.remote / f"sts_{BLACK_RIVER}.cfg"
        raw = generated(100, 400)
        source.write_bytes(raw)
        # The generated map uses a synthetic equipment set and serialized layout.
        table = projection._read(raw)
        template = projection._record(table, table.driver)
        self.mock(patch.object(projection, "CONFIG_V1", projection._configuration(template)))
        self.mock(patch.object(projection, "LAYOUT_V1", table.layout))
        return raw, self.remote / f"2_sts_{BLACK_RIVER}.cfg", parked_row()

    def assert_projected(self, raw, staged, row):
        self.assertNotEqual(raw, staged)
        driver, vehicles, stock = projection.local_pickups(raw)
        self.assertEqual(projection.local_pickups(staged), (driver, vehicles | {row["identity"]}, stock))
        target = world_connection.saved_target(staged, row["identity"], BLACK_RIVER)
        self.assertEqual(target["position"], row["descriptor"]["position"])

    def test_closed_setup_projects_catalog_before_first_play(self):
        raw, staged, row = self.compatible_slot()
        self.catalog["vehicles"] = [row]
        self.setup_client()
        self.launch.assert_not_called()
        self.assert_projected(raw, staged.read_bytes(), row)
        ledger = json.loads((self.home / "automatic-map.json").read_bytes())
        self.assertEqual((ledger["revision"], ledger["mapSha256"]), (19, manager.digest(staged)))
        self.assertEqual([entry["vehicle_id"] for entry in ledger["vehicles"]], [row["vehicle_id"]])
        self.assertEqual(self.prepare(), 23)
        self.launch.assert_called_once()
        self.win.user32.MessageBoxW.assert_not_called()

    def test_changed_steam_map_requires_fresh_play_before_child_launch(self):
        raw, staged, row = self.compatible_slot()
        self.setup_client()
        self.assertEqual(staged.read_bytes(), raw)
        self.catalog.update(vehicles=[row], revision=20)
        status = self.home / "steam-preparation.json"
        def notification(parent, text, title, flags):
            self.assertFalse(self.locked)
            self.launch.assert_not_called()
            self.assertEqual(json.loads(status.read_bytes())["status"], "steam_refresh_required")
            self.assertIn("OK", text)
            self.assertIn("Play", text)
            self.assert_projected(raw, staged.read_bytes(), row)
            return 1
        notice = self.win.user32.MessageBoxW
        notice.side_effect = notification
        self.assertEqual(self.prepare(), 0)
        notice.assert_called_once()
        self.launch.assert_not_called()
        self.win.kernel32.SetDllDirectoryW.assert_not_called()
        map_bytes, write_time = staged.read_bytes(), staged.stat().st_mtime_ns

        self.assertEqual(self.prepare(), 23)
        self.launch.assert_called_once()
        notice.assert_called_once()
        self.assertEqual((staged.read_bytes(), staged.stat().st_mtime_ns), (map_bytes, write_time))
        receipt = json.loads(status.read_bytes())
        self.assertEqual((receipt["status"], receipt["revision"]), ("prepared", 20))

    def test_new_invited_slot_and_first_steam_bootstrap(self):
        original = self.personal.read_bytes()
        message = self.setup_client()
        self.assertNotIn(self.code, message)
        self.assertIn(f'"{self.game / "PickupWitness.exe"}" prepare-steam %command%', message)
        self.assertEqual(self.requests, ["worlds", "campaign/catalog", "campaign/catalog"])
        self.assertEqual(self.personal.read_bytes(), original)
        campaign = self.remote / "CompleteSave2.cfg"
        save = json.loads(campaign.read_bytes())["CompleteSave2"]["SslValue"]
        self.assertEqual((save["saveId"], save["lastLoadedLevel"], save["gameTime"]), (3, BLACK_RIVER, 18))
        self.assertEqual(set(self.remote.iterdir()), {self.personal, campaign})
        permit = json.loads((self.home / "pickup-permit.json").read_bytes())
        self.assertEqual((permit["world"], permit["slot"], permit["mapSha256"]), (self.world, 3, None))
        self.assertTrue(lifecycle.enabled(self.home, permit))
        self.assertEqual(self.prepare(), 23)
        self.launch.assert_called_once()
        status = json.loads((self.home / "steam-preparation.json").read_bytes())
        self.assertEqual((status["status"], status["revision"], status["world"]),
                         ("deploy_local_pickup", 19, self.world))
        call = self.http.call_args
        self.assertEqual(json.loads(call.args[3]), {"world": self.world})
        self.assertEqual(self.personal.read_bytes(), original)

    def test_invalid_invite_precedes_install_and_slot_mutation(self):
        before = {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        with self.assertRaises(manager.ServiceError):
            self.setup_client("SR" + "-AAAA" * 4)
        self.assertEqual(self.requests, ["worlds", "campaign/catalog"])
        self.assertFalse(self.home.exists())
        self.assertEqual(before, {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()})
        self.launch.assert_not_called()

    def test_catalog_mismatch_blocks_launch_even_before_first_map_exists(self):
        self.setup_client()
        for changes in (dict(world="another"), dict(level="level_us_02_01"), dict(full=False), dict(owner_id="00"*16)):
            with self.subTest(changes=changes), patch.dict(self.catalog, changes), self.assertRaises(ValueError):
                self.prepare()
        self.launch.assert_not_called()
        self.assertFalse((self.home / "steam-preparation.json").exists())
        self.assertFalse((self.home / "automatic-map.json").exists())

    def test_normal_prepared_steam_launch_commits_matching_catalog(self):
        source = self.remote / f"sts_{BLACK_RIVER}.cfg"
        source.write_bytes(b"unchanged unprojected map")
        self.setup_client()
        campaign = self.remote / "CompleteSave2.cfg"
        original = campaign.read_bytes()
        self.requests.clear()
        self.assertEqual(self.prepare(), 23)
        self.assertEqual(self.requests, ["campaign/catalog", "campaign/catalog"])
        self.launch.assert_called_once()
        status = json.loads((self.home / "steam-preparation.json").read_bytes())
        ledger = json.loads((self.home / "automatic-map.json").read_bytes())
        self.assertEqual((status["status"], status["revision"], ledger["revision"]), ("prepared", 19, 19))
        self.assertEqual(ledger["mapSha256"], manager.digest(source))
        self.assertEqual(campaign.read_bytes(), original)
        self.assertEqual((self.remote / f"2_sts_{BLACK_RIVER}.cfg").read_bytes(), source.read_bytes())

    def test_catalog_revision_change_or_edited_map_blocks_launch(self):
        (self.remote / f"sts_{BLACK_RIVER}.cfg").write_bytes(b"pinned local fixture")
        self.setup_client()
        path = self.remote / f"2_sts_{BLACK_RIVER}.cfg"
        original = path.read_bytes()
        self.http.side_effect = [self.catalog.copy(), dict(self.catalog, revision=20)]
        with self.assertRaisesRegex(ValueError, "snapshot changed"):
            self.prepare()
        self.assertEqual(path.read_bytes(), original)
        path.write_bytes(b"unwitnessed edit")
        self.http.side_effect = self.response
        with self.assertRaisesRegex(ValueError, "fingerprint"):
            self.prepare()
        self.assertEqual(path.read_bytes(), b"unwitnessed edit")
        self.launch.assert_not_called()
        self.assertFalse((self.home / "steam-preparation.json").exists())
        self.assertFalse((self.home / "automatic-map.json").exists())


@unittest.skipUnless(os.name == "nt", "Win32 image sharing semantics")
class WindowsExclusionTest(unittest.TestCase):
    def test_image_launch_and_conflicting_handle_excluded_until_cleanup(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(lifecycle, "game_closed"):
            program = Path(tmp) / "fixture.exe"
            shutil.copyfile(Path(os.environ["SystemRoot"]) / "System32/whoami.exe", program)
            with program.open("rb"), self.assertRaises(OSError) as conflict:
                with lifecycle.exclude_game(program):
                    self.fail("An incompatible open file should prevent preparation")
            self.assertEqual(conflict.exception.winerror, 32)
            with self.assertRaisesRegex(ValueError, "simulated preparation failure"):
                with lifecycle.exclude_game(program):
                    with self.assertRaises(PermissionError):
                        program.read_bytes()
                    with self.assertRaises(OSError) as launch_denied:
                        subprocess.run([program, "/?"], capture_output=True, timeout=5)
                    self.assertIn(launch_denied.exception.winerror, (5, 32))
                    raise ValueError("simulated preparation failure")
            self.assertEqual(subprocess.run([program, "/?"], capture_output=True, timeout=5).returncode, 0)
