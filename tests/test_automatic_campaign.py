"""Generated maps exercise local template reconstruction and interrupted prelaunch commits."""
import hashlib
import hmac
import json
from pathlib import Path
import struct
import sys
import tempfile
import time
import unittest
from unittest.mock import patch
import zlib

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/p) for p in ("client/poc","client","tools","tests")]
import automatic_campaign as ac
import black_river_projection as fmt
import shared_world
from campaign import BLACK_RIVER, scoped_record
from test_black_river_projection import header, identity, sample
from witness_pickup import digest
from world_connection import saved_target


def generated(number, x):
    data = bytearray(fmt.decode_map(sample([number])))
    start = data.index(header(b"chevrolet_ck1500",number))
    for offset in fmt._EQUIPMENT:
        data[start+offset-2:start+offset+2] = b"\x02\x00A\x00"
    for i,offset in enumerate(fmt._BODIES):
        fmt.MATRIX.pack_into(data,start+offset,1,0,0,0,0,1,0,0,0,0,1,0,x+i*.05,30,-400,1)
    return struct.pack("<I",len(data)) + zlib.compress(data) + bytes(data[:4])


def parked_row(number=200, x=420, revision=1):
    raw = generated(number,x)
    native = identity(number)
    desc = fmt.publication_descriptor(raw,native,saved_target(raw,native,BLACK_RIVER))
    return dict(vehicle_id=f"{number:032x}",owner_id=f"{number+1:032x}",identity=native,
                checkpoint_revision=revision,state="parked",level=BLACK_RIVER,owner_online=False,
                descriptor_sha256=fmt.descriptor_digest(desc),descriptor=desc)


class AutomaticCampaignTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.home = root/"home"
        self.home.mkdir()
        remote = root/"1465360/remote"
        remote.mkdir(parents=True)
        self.path = remote/f"1_sts_{BLACK_RIVER}.cfg"
        self.raw = generated(100,400)
        self.path.write_bytes(self.raw)
        self.campaign = remote/"CompleteSave1.cfg"
        self.campaign.write_bytes(json.dumps({"CompleteSave1":{"SslValue":{"lastLoadedLevel":BLACK_RIVER}}}).encode())
        self.cfg = dict(player="driver",world="testing",key="12"*32)
        self.owner = hmac.digest(bytes.fromhex(self.cfg["key"]),b"snowrunner-public-player-id-v1\0driver","sha256")[:16].hex()
        (self.home/"host.pem").write_bytes(b"local test server")
        registry = scoped_record(self.cfg,self.home,remote.resolve(),2)
        (self.home/"disposable.json").write_text(json.dumps(registry))
        self.permit = dict(world="testing",player="driver",level=BLACK_RIVER,slot=2,
            sourceRegistrationSha256=digest((self.home/"disposable.json").read_bytes()),
            serverCertificateSha256=digest((self.home/"host.pem").read_bytes()),
            campaignSha256=digest(self.campaign.read_bytes()),mapSha256=digest(self.raw))
        (self.home/"pickup-permit.json").write_text(json.dumps(self.permit))
        (self.home/"automatic-world.json").write_text(json.dumps(dict(world="testing",player="driver",
            registration=self.permit["sourceRegistrationSha256"],server_cert=self.permit["serverCertificateSha256"])))
        table = fmt._read(self.raw)
        for mock in (patch.object(fmt,"CONFIG_V1",fmt._configuration(fmt._record(table,24))),
                     patch.object(fmt,"LAYOUT_V1",table.layout),patch.object(ac,"game_closed")):
            mock.start()
            self.addCleanup(mock.stop)

    def catalog(self, *rows, revision=1):
        return dict(world="testing",level=BLACK_RIVER,full=True,owner_id=self.owner,
                    boot_id="1"*32,revision=revision,vehicles=list(rows))

    def apply(self, catalog, **kwargs):
        pin = json.loads((self.home/"pickup-permit.json").read_bytes())["mapSha256"]
        return ac.reconcile(self.home,self.cfg,catalog,pin,**kwargs)

    def test_observer_identifies_preloaded_target_and_rejects_duplicate_physical_match(self):
        from identify_handoff_baseline import identify
        guest = parked_row()
        self.apply(self.catalog(guest))
        raw = self.path.read_bytes()
        ledger = json.loads((self.home / "automatic-map.json").read_bytes())
        rows = []
        for alias, local_driver, ident in [(12, True, identity(100)), (2, False, guest["identity"])]:
            saved = saved_target(raw, ident, BLACK_RIVER)
            rows.append(dict(actor=alias, player=local_driver, kind="baseline",
                             xyz=saved["position"], basis=saved["orientation"]))
        capture = [dict(source="chassis", events=rows)]
        self.assertEqual(identify(raw, ledger, capture), dict(local_actor=12, baseline_actor=2))
        with self.assertRaisesRegex(ValueError, "prelaunch parking ledger"):
            identify(raw, dict(ledger, mapSha256="0" * 64), capture)
        rows.append(dict(rows[1], actor=3))
        with self.assertRaisesRegex(ValueError, "uniquely identify"):
            identify(raw, ledger, capture)

    def test_projected_driver_claim_detects_local_takeover_and_duplicate_target(self):
        from experimental_driver_claim import claim_target, resolve_chassis
        guest = parked_row()
        self.apply(self.catalog(guest))
        ledger = json.loads((self.home / "automatic-map.json").read_bytes())
        raw = self.path.read_bytes()
        admitted = dict(guest, state="online", owner_online=True, descriptor=None, descriptor_sha256=None)
        catalog = self.catalog(admitted, revision=2)
        membership = [dict(owner_id=self.owner, vehicle_id=None, level=BLACK_RIVER),
                      dict(owner_id=guest["owner_id"], vehicle_id=guest["vehicle_id"], level=BLACK_RIVER)]
        snapshot = dict(catalog, online_owners=membership, vehicles=[dict(admitted, world=self.cfg["world"])])
        target = claim_target(self.cfg, ledger["scope"]["server_cert"], ledger, snapshot, catalog)
        rows = []
        for actor, native_id in enumerate((identity(100), guest["identity"]), 1):
            pose = saved_target(raw, native_id, BLACK_RIVER)
            rows.append(dict(kind="baseline", actor=actor, player=actor == 1, registered=True,
                             in_player_world=True, xyz=pose["position"], basis=pose["orientation"]))
        frame = dict(source="chassis", events=rows)
        self.assertEqual(resolve_chassis(raw, ledger, frame, target, target)["stage"],
                         "native_peer_and_entity_unresolved")
        rows[0]["player"], rows[1]["player"] = False, True
        self.assertEqual(resolve_chassis(raw, ledger, frame, target, target)["stage"], "receiver_already_drives_target")
        rows.append(dict(rows[1], actor=3, player=False))
        with self.assertRaisesRegex(ValueError, "unique physical match"):
            resolve_chassis(raw, ledger, frame, target, target)

    def test_two_remote_pickups_update_retire_and_returning_owner(self):
        rows = [parked_row(),parked_row(300,435)]
        c = self.catalog(*rows)
        self.assertTrue(ac.needs_preparation(self.home,self.cfg,c))
        self.assertTrue(self.apply(c)["changed"])
        old = self.path.read_bytes()
        self.assertFalse(ac.needs_preparation(self.home,self.cfg,c))
        self.assertFalse(self.apply(c)["changed"])
        self.assertEqual(self.path.read_bytes(),old)
        table = fmt._read(old)
        self.assertEqual(fmt._record(table,table.driver),fmt._record(fmt._read(self.raw),24))
        self.assertEqual(fmt.publication_descriptor(old,identity(100),saved_target(old,identity(100),BLACK_RIVER))["position"],[400,30,-400])
        # Legitimate owner return can alter presence without advancing the registry cursor.
        online = dict(rows[0],state="online",owner_online=True,descriptor=None,descriptor_sha256=None)
        self.apply(self.catalog(online,rows[1]))
        self.assertNotIn(identity(200),fmt.local_pickups(self.path.read_bytes())[1])
        moved = parked_row(300,464,2)
        self.apply(self.catalog(moved,revision=2))
        self.assertEqual(saved_target(self.path.read_bytes(),identity(300),BLACK_RIVER)["position"],[464,30,-400])
        stored = dict(moved,state="stored",descriptor=None,descriptor_sha256=None)
        self.apply(self.catalog(stored,revision=3))
        self.assertEqual(fmt.decode_map(self.path.read_bytes()),fmt.decode_map(self.raw))
        self.assertEqual(digest(self.campaign.read_bytes()),self.permit["campaignSha256"])

    def test_only_typed_fields_are_used_and_driver_cannot_be_replaced(self):
        row = parked_row()
        for desc in [dict(row["descriptor"],extra_native_bytes="input"),dict(row["descriptor"],guid="not-a-guid"),
                     dict(row["descriptor"],orientation=[0]*9),dict(row["descriptor"],position=[1e7,1,1]),
                     dict(row["descriptor"],config_sha256="0"*64),dict(row["descriptor"],seed_sha256="0"*64)]:
            with self.subTest(desc=desc), self.assertRaises(ValueError):
                self.apply(self.catalog(dict(row,descriptor=desc,descriptor_sha256=fmt.descriptor_digest(desc))))
        with self.assertRaises(ValueError):
            self.apply(self.catalog(parked_row(100,400)))
        self.assertEqual(self.path.read_bytes(),self.raw)

    def test_map_pin_catalog_recheck_and_stale_scope(self):
        c = self.catalog(parked_row())
        with self.assertRaises(ValueError):
            self.apply(c,check_catalog=lambda:self.catalog(revision=2))
        self.path.write_bytes(self.raw+b"changed")
        with self.assertRaisesRegex(ValueError,"fingerprint"):
            self.apply(c)
        self.path.write_bytes(self.raw)
        with self.assertRaises(ValueError):
            self.apply(dict(c,owner_id="b"*32))
        self.apply(c)
        with self.assertRaisesRegex(ValueError,"precedes"):
            self.apply(self.catalog(revision=0))

    def test_journal_recovers_before_or_after_atomic_map_replacement(self):
        c = self.catalog(parked_row())
        original = ac.replace
        for fail_at in (self.path,self.home/"automatic-map.json"):
            with self.subTest(fail_at=fail_at):
                def fail(path, data):
                    if path == fail_at:
                        raise OSError("simulated loss of power")
                    original(path,data)
                with patch.object(ac,"replace",side_effect=fail),self.assertRaises(OSError):
                    self.apply(c)
                self.assertTrue((self.home/"automatic-map-pending.json").is_file())
        self.apply(c)
        self.assertFalse((self.home/"automatic-map-pending.json").exists())
        self.assertEqual(fmt.local_pickups(self.path.read_bytes())[1],{identity(100),identity(200)})
        self.assertFalse(self.apply(c)["changed"])

    def test_absent_map_is_only_an_initial_template_exception(self):
        self.path.unlink()
        with self.assertRaises(ValueError) as err:
            self.apply(self.catalog(parked_row()))
        self.assertNotIsInstance(err.exception, ac.TemplateRequired)
        (self.home/"pickup-permit.json").write_text(json.dumps(dict(self.permit,mapSha256=None)))
        with self.assertRaises(ac.TemplateRequired):
            self.apply(self.catalog(parked_row()))

    def test_code_entry_rechecks_presence_without_writing_the_loaded_save(self):
        parked = parked_row()
        prepared = self.catalog(parked)
        self.apply(prepared)
        self.assertEqual(ac.title_preparation(self.home,self.cfg,prepared), "ready")
        original = self.path.read_bytes()
        returned = self.catalog(dict(parked,state="online",owner_online=True,descriptor=None,descriptor_sha256=None))
        state = dict(game_pid=36, entry_session="entry", world="testing", player="driver",
                     assigned_level=BLACK_RIVER, level="level_main_menu_test", authenticated=True,
                     captured_at_ms=time.time_ns()//1000000)
        snapshot = dict(returned,online_owners=[],vehicles=[])
        with (patch.object(shared_world,"settings",return_value=self.cfg),
              patch.object(shared_world,"read_state",side_effect=[state,state,{}]),
              patch.object(shared_world,"request",side_effect=[snapshot,snapshot,returned]),
              patch.object(shared_world.time,"sleep")):
            shared_world.observe(self.home,self.home/"pickup-permit.json","session","entry",36)
        entry,pid,stamp,slot,status = (self.home/"campaign-title.txt").read_text().split()
        self.assertEqual((entry,pid,slot,status),("entry","36","2","restart"))
        self.assertTrue(0 <= time.time_ns()//1000000-int(stamp) < 15000)
        self.assertEqual(self.path.read_bytes(),original)
        self.assertEqual(json.loads((self.home/"persistent-map.json").read_bytes())["campaign_preparation"],"restart")

    def test_bootstrap_title_requires_an_intact_unprojected_slot(self):
        c = self.catalog(parked_row())
        stock = sample([],active=-1)
        self.path.write_bytes(stock)
        with self.assertRaisesRegex(ValueError,"fingerprint"):
            ac.title_preparation(self.home,self.cfg,c)
        (self.home/"pickup-permit.json").write_text(json.dumps(dict(self.permit,mapSha256=digest(stock))))
        self.assertEqual(ac.title_preparation(self.home,self.cfg,c),"deploy")
        self.assertEqual(self.path.read_bytes(),stock)
        self.path.unlink()
        with self.assertRaisesRegex(ValueError,"missing"):
            ac.title_preparation(self.home,self.cfg,c)
        (self.home/"pickup-permit.json").write_text(json.dumps(dict(self.permit,mapSha256=None)))
        self.assertEqual(ac.title_preparation(self.home,self.cfg,c),"deploy")
