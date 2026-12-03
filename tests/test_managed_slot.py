"""Exercise reversible Steam slot exchange solely in a generated four-slot fixture."""
from contextlib import nullcontext
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / name) for name in ("client/poc", "client", "tools")]
import managed_slot as slot_io
from managed_steam_guard import _cloud_disabled


def filename(slot):
    return "CompleteSave" + (str(slot - 1) if slot > 1 else "") + ".cfg"


def campaign(slot, money):
    level = "level_us_02_01" if slot == 3 else "level_us_01_01"
    profile = {"rank":slot, "money":money, "ownedTrucks":{"stock_test_truck":1},
               "trucksInWarehouse":[{"type":"stock_test_truck","opaqueEquipment":[1,7]}],
               "customizationRefundMoney":0}
    save = {"lastLoadedLevel":level, "saveId":slot, "persistentProfileData":profile,
            "watchPointsData":{"data":{level:{"test_tower":True}}},
            "finishedObjs":["example_contract"], "opaque":{"array":[False, 123, "unknown"]}}
    return json.dumps({filename(slot)[:-4]:{"SslValue":save}}, indent=1).encode() + b"\0"


def contents(remote):
    return {p.name: p.read_bytes() for p in remote.iterdir() if p.is_file()}


class ManagedSlotTest(unittest.TestCase):
    def setUp(self):
        parent = tempfile.gettempdir()
        if os.name == "nt" and not parent.startswith("\\\\?\\"):
            parent = "\\\\?\\" + parent
        tmp = tempfile.TemporaryDirectory(dir=parent)
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.remote = root / "userdata/99/1465360/remote"
        self.remote.mkdir(parents=True)
        self.vault = root / "profile/campaigns/world"
        for slot in range(1, 5):
            prefix = str(slot - 1) + "_" if slot > 1 else ""
            (self.remote / filename(slot)).write_bytes(campaign(slot, 800 * slot))
            (self.remote / (prefix + "sts_level_us_01_01.cfg")).write_bytes(bytes([slot]) * 17)
            (self.remote / (prefix + "fog_level_us_01_01.cfg")).write_bytes(bytes([slot]) * 13)
        (self.remote / "user_settings.cfg").write_bytes(b"personal settings")
        (self.remote / "CommonSslSave.cfg").write_bytes(b"shared account metadata")
        self.before = contents(self.remote)
        guard = patch.object(slot_io, "_offline_guard", side_effect=lambda remote: nullcontext())
        self.guard = guard.start()
        self.addCleanup(guard.stop)

    def test_all_four_campaigns_and_opaque_gameplay_survive(self):
        self.assertEqual([r["state"] for r in slot_io.scan(self.remote)], ["occupied"] * 4)
        self.assertEqual(slot_io.scan(self.remote)[2]["level"], "level_us_02_01")
        for slot in range(1, 5):
            with self.subTest(slot=slot):
                args = self.vault, self.remote, slot
                self.assertEqual(slot_io.status(*args), "new")
                work = slot_io.import_slot(*args)
                self.assertEqual(slot_io.import_slot(*args),work)
                name = filename(slot)
                prefix = str(slot - 1) + "_" if slot > 1 else ""
                fog = prefix + "fog_level_us_01_01.cfg"
                new = prefix + "sts_new_mod_level.cfg"
                stamp = (self.remote / name).stat().st_mtime_ns
                with slot_io.edit_working(*args) as root:
                    (root / name).write_bytes(campaign(slot,906))
                slot_io.mount(*args,f"MOUNT {slot}")
                slot_io.mount(*args,f"MOUNT {slot}")
                self.assertEqual(slot_io.status(*args),"mounted")
                self.assertEqual(contents(self.remote),dict(self.before,**{name:campaign(slot,906)}))
                (self.remote / name).write_bytes(campaign(slot,774))
                (self.remote / fog).unlink()
                (self.remote / new).write_bytes(b"opaque newly visited level")
                slot_io.restore(*args,f"RESTORE {slot}")
                slot_io.restore(*args,f"RESTORE {slot}")
                self.assertEqual(slot_io.status(*args),"detached")
                self.assertEqual(contents(self.remote),self.before)
                self.assertEqual((self.remote / name).stat().st_mtime_ns,stamp)
                self.assertEqual((work / name).read_bytes(),campaign(slot,774))
                self.assertFalse((work / fog).exists())
                self.assertEqual((work / new).read_bytes(),b"opaque newly visited level")

    def test_slot_detection_and_refusal(self):
        (self.remote / filename(1)).unlink()
        (self.remote / filename(2)).write_bytes(b"truncated")
        (self.remote / filename(3)).write_bytes(campaign(1,100))
        for file in slot_io._files(self.remote,4).values():
            file.unlink()
        self.assertEqual([r["state"] for r in slot_io.scan(self.remote)],
                         ["inconsistent","inconsistent","inconsistent","empty"])
        for slot in range(1,5):
            with self.assertRaises(ValueError):
                slot_io.import_slot(self.vault,self.remote,slot)

    def test_conflicting_vault_refused_and_confirmation_required(self):
        args = self.vault,self.remote,1
        other = self.vault.parent/"other",self.remote,1
        slot_io.import_slot(*args)
        slot_io.import_slot(*other)
        with self.assertRaisesRegex(ValueError,"MOUNT 1"):
            slot_io.mount(*args,"MOUNT 4")
        slot_io.mount(*args,"MOUNT 1")
        self.assertEqual(slot_io.status(*other),"other-owner")
        for operation in (lambda:slot_io.mount(*other,"MOUNT 1"), lambda:slot_io.restore(*other,"RESTORE 1"),
                          lambda:slot_io.import_slot(*other)):
            with self.assertRaisesRegex(ValueError,"Another managed"):
                operation()
        with self.assertRaises(ValueError),slot_io.edit_working(*args):
            pass
        slot_io.restore(*args,"RESTORE 1")
        self.assertEqual(slot_io.status(*other),"detached")

    def test_save_drift_backup_damage_or_cloud_refusal_stops_before_writing(self):
        args = self.vault,self.remote,3
        work = slot_io.import_slot(*args)
        (work / filename(3)).write_bytes(campaign(3,45))
        self.guard.side_effect = ValueError("Cloud unavailable")
        with self.assertRaisesRegex(ValueError,"Cloud"):
            slot_io.mount(*args,"MOUNT 3")
        self.guard.side_effect = lambda remote:nullcontext()
        (self.remote / filename(3)).write_bytes(campaign(3,1))
        with self.assertRaisesRegex(ValueError,"changed"):
            slot_io.mount(*args,"MOUNT 3")
        (self.remote / filename(3)).write_bytes(self.before[filename(3)])
        import hashlib
        (work.parent/"blobs"/hashlib.sha256(self.before[filename(3)]).hexdigest()).write_bytes(b"damage")
        with self.assertRaisesRegex(ValueError,"corrupt"):
            slot_io.mount(*args,"MOUNT 3")
        self.assertEqual(contents(self.remote),self.before)

    def test_interruption_and_conflicting_bytes(self):
        for slot in (1,2):
            args = self.vault,self.remote,slot
            work = slot_io.import_slot(*args)
            name = filename(slot)
            fog = ("1_" if slot == 2 else "") + "fog_level_us_01_01.cfg"
            (work/name).write_bytes(campaign(slot,37))
            (work/fog).write_bytes(b"managed fog")
            write = slot_io._write
            def crash(path,data):
                if path == self.remote/name:
                    raise OSError("simulated interruption")
                write(path,data)
            with patch.object(slot_io,"_write",side_effect=crash),self.assertRaises(OSError):
                slot_io.mount(*args,f"MOUNT {slot}")
            self.assertEqual(slot_io.status(*args),"mounting")
            self.assertEqual((self.remote/fog).read_bytes(),b"managed fog")
            if slot == 1:
                # An externally changed file prevents resume without discarding it.
                (self.remote/name).write_bytes(b"external")
                with self.assertRaisesRegex(ValueError,"both journalled"):
                    slot_io.mount(*args,"MOUNT 1")
                self.assertEqual((self.remote/name).read_bytes(),b"external")
                (self.remote/name).write_bytes(self.before[name])
            else:
                slot_io.mount(*args,"MOUNT 2")
                (self.remote/name).write_bytes(campaign(slot,73))
                with patch.object(slot_io,"_write",side_effect=crash),self.assertRaises(OSError):
                    slot_io.restore(*args,"RESTORE 2")
                self.assertEqual(slot_io.status(*args),"restoring")
            slot_io.restore(*args,f"RESTORE {slot}")
            self.assertEqual(contents(self.remote),self.before)

    def test_cloud_guard_only_accepts_unique_app_and_account_setting(self):
        file = self.vault.parent/"sharedconfig.vdf"
        file.parent.mkdir(parents=True)
        start = '"UserRoamingConfigStore" { "Software" { "Valve" { "Steam" { "apps" { '
        for section,expected in [
                ('"1465360" { "cloudenabled" "0" }',True),
                ('"1465360" { "cloudenabled" "1" }',False),
                ('"99" { "cloudenabled" "0" }',False),
                ('"1465360" { "cloudenabled" "0" "CloudEnabled" "1" }',False),
                ('"1465360" { "cloud" { "enabled" "0" } }',False),
                ('"1465360" { "tags" { "nested" "cloudenabled" } }',False)]:
            file.write_text(start+section+' } } } } }')
            self.assertEqual(_cloud_disabled(file),expected)
        file.write_text(start)
        with self.assertRaises(ValueError):
            _cloud_disabled(file)

    def test_ordinary_launch_gate_rechecks_cloud_and_transaction_phase(self):
        args = self.vault, self.remote, 2
        self.assertIsNone(slot_io.launch_slot(self.remote))
        slot_io.import_slot(*args)
        slot_io.mount(*args, "MOUNT 2")
        with self.assertRaisesRegex(ValueError, "Cloud"):
            slot_io.launch_slot(self.remote)
        config = self.remote.parent.parent / "7/remote/sharedconfig.vdf"
        config.parent.mkdir(parents=True)
        config.write_text('"UserRoamingConfigStore" { "Software" { "Valve" { "Steam" { "apps" { '
                          '"1465360" { "cloudenabled" "0" } } } } } }')
        self.assertEqual(slot_io.launch_slot(self.remote), 2)
        slot_io._json(slot_io._lease_path(self.remote, 2), {"phase":"restoring"})
        with self.assertRaisesRegex(ValueError, "interrupted"):
            slot_io.launch_slot(self.remote)

    def test_ticketed_gameplay_receipt_and_cancel(self):
        args = self.vault, self.remote, 2
        work = slot_io.import_slot(*args)
        receipt = work.parent / "canonical-gameplay.json"
        for bad in ("", "z"*32, 1):
            with self.assertRaisesRegex(ValueError, "ticket"):
                slot_io.mount(*args,"MOUNT 2",ticket=bad)
        (work/filename(2)).write_bytes(campaign(2,701))
        ticket = "ab"*16
        book = work.parent / "canonical-sync.json"
        for approved in (dict(ticket="cd"*16,manifest=slot_io._hashes(work,2)),
                         dict(ticket=ticket,manifest={})):
            slot_io._json(book, {"mount":approved})
            with self.assertRaisesRegex(ValueError,"server preparation"):
                slot_io.mount(*args,"MOUNT 2",ticket=ticket)
            self.assertEqual(slot_io.status(*args),"detached")
        slot_io._json(book,{"mount":dict(ticket=ticket,manifest=slot_io._hashes(work,2))})
        with patch.object(slot_io,"_apply",side_effect=[None,OSError("interrupted")]),self.assertRaises(OSError):
            slot_io.mount(*args,"MOUNT 2",ticket=ticket)
        slot_io.restore(*args,"RESTORE 2")
        self.assertFalse(receipt.exists())
        slot_io.mount(*args,"MOUNT 2",ticket=ticket)
        with self.assertRaisesRegex(ValueError,"active gameplay ticket"):
            slot_io.launch_slot(self.remote,ticket="cd"*16)
        for wrong in (None, "cd"*16):
            with self.assertRaisesRegex(ValueError, "different gameplay ticket"):
                slot_io.mount(*args,"MOUNT 2",ticket=wrong)
        original_mounted = slot_io._hashes(self.remote,2)
        (self.remote/filename(2)).write_bytes(campaign(2,4900))
        captured = slot_io._hashes(self.remote,2)
        store = slot_io._json
        def interrupt(path,data):
            if path == receipt:
                raise OSError("crash immediately before receipt")
            store(path,data)
        with patch.object(slot_io,"_json",side_effect=interrupt),self.assertRaises(OSError):
            slot_io.restore(*args,"RESTORE 2")
        self.assertEqual(slot_io.status(*args),"restoring")
        self.assertFalse(receipt.exists())
        slot_io.restore(*args,"RESTORE 2")
        self.assertEqual(contents(self.remote),self.before)
        self.assertEqual(json.loads(receipt.read_bytes()),
                         dict(ticket=ticket,managed=original_mounted,captured=captured))

    def test_global_changes_preserved_across_leases_and_restore_retries(self):
        args = self.vault, self.remote, 2
        folder = slot_io.import_slot(*args).parent
        common, version, profile, social = (self.remote / n for n in slot_io._ACCOUNT_FILES)
        version.write_bytes(b"starting version")
        social.write_bytes(b"unchanged social")
        slot_io.mount(*args, "MOUNT 2")
        common.write_bytes(b"changed by retail")
        version.unlink()
        profile.write_bytes(b"created by retail")
        stamps = {p:p.stat().st_mtime_ns for p in (common, profile, social)}
        previous_json = slot_io._json

        def interrupt(path, data):
            if path == folder / "account-latest.json":
                raise OSError("interrupted after archiving")
            previous_json(path, data)

        with patch.object(slot_io, "_json", side_effect=interrupt), self.assertRaises(OSError):
            slot_io.restore(*args, "RESTORE 2")
        result = slot_io.restore(*args, "RESTORE 2")
        self.assertEqual(result, dict(status="changed", changed=[common.name],
                                     added=[profile.name], removed=[version.name]))
        self.assertEqual(slot_io.restore(*args, "RESTORE 2"), result)
        self.assertEqual(stamps, {p:p.stat().st_mtime_ns for p in stamps})
        self.assertFalse(version.exists())
        run = slot_io._read(folder / "account-latest.json")
        history = folder / "account-files" / run
        before = slot_io._read(history / "before.json")
        after = slot_io._read(next(history.glob("after-*.json")))["files"]
        self.assertEqual(set(before), {common.name, version.name, social.name})
        self.assertEqual(set(after), {common.name, profile.name, social.name})
        for name, expected in ((common.name, self.before[common.name]), (version.name, b"starting version")):
            self.assertEqual((folder / "blobs" / before[name]).read_bytes(), expected)
        for p in stamps:
            self.assertEqual((folder / "blobs" / after[p.name]).read_bytes(), p.read_bytes())
        slot_io.mount(*args, "MOUNT 2")
        self.assertEqual(slot_io.restore(*args, "RESTORE 2")["status"], "unchanged")
        self.assertNotEqual(slot_io._read(folder / "account-latest.json"), run)
        self.assertEqual(slot_io._read(history / "before.json"), before)

    def test_legacy_restore_reports_unavailable_and_archives_observation(self):
        args = self.vault, self.remote, 1
        folder = slot_io.import_slot(*args).parent
        self.assertEqual(slot_io.restore(*args, "RESTORE 1")["status"], "baseline_unavailable")
        slot_io.mount(*args, "MOUNT 1")
        path = slot_io._lease_path(self.remote, 1)
        old = slot_io._read(path)
        del old["account_history"]
        slot_io._json(path, old)
        result = slot_io.restore(*args, "RESTORE 1")
        self.assertEqual(result, dict(status="baseline_unavailable", changed=[], added=[], removed=[]))
        history = folder / "account-files" / slot_io._read(folder / "account-latest.json")
        self.assertIsNone(slot_io._read(history / "before.json"))
        after = slot_io._read(next(history.glob("after-*.json")))["files"]
        self.assertEqual((folder / "blobs" / after["CommonSslSave.cfg"]).read_bytes(),
                         self.before["CommonSslSave.cfg"])
