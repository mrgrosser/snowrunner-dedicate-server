"""Prepare a generated disposable campaign using the real readers and mocked HTTP transport."""
import base64
from copy import deepcopy
import json
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zlib

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / p) for p in ("client/poc", "client", "tools", "tests")]
from black_river_projection import extract_parked
from campaign import BLACK_RIVER, scoped_record
from campaign_entry import prepare
from compare_truck_motion import candidates
from inspect_saves import decode_map
from test_black_river_projection import header, identity, sample
from witness_pickup import digest
from world_connection import saved_target


def map_with_pose(number, x):
    data = bytearray(decode_map(sample([number])))
    start = data.index(header(b"chevrolet_ck1500", number))
    for i in range(9):
        struct.pack_into("<16f", data, start+256+i*64, 1, 0, 0, 0, 0, 1, 0, 0,
                         0, 0, 1, 0, x+i/4, 20, 30, 1)
    return struct.pack("<I", len(data)) + zlib.compress(data) + data[:4]


class CampaignEntryTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.home = self.root / "client"
        self.home.mkdir()
        remote = self.root / "1465360" / "remote"
        remote.mkdir(parents=True)
        self.map = remote / f"1_sts_{BLACK_RIVER}.cfg"
        self.campaign = remote / "CompleteSave1.cfg"
        self.personal = remote / "CompleteSave.cfg"
        self.personal.write_bytes(b"separate campaign")
        self.cfg = dict(world="test", player="driver", key="12"*32, host="example.invalid", https_port=443)
        self.own, self.foreign = identity(100), identity(200)
        self.original = map_with_pose(100, 100)
        donor = map_with_pose(200, 125)
        descriptor = extract_parked(donor, self.foreign)
        self.approved = (digest(self.original), digest(descriptor))
        self.map.write_bytes(self.original)
        self.campaign.write_bytes(json.dumps({"CompleteSave1":{"SslValue":{
            "saveId":2, "lastLoadedLevel":BLACK_RIVER, "inventory":["unchanged"]}}}).encode())
        cert = b"temporary test certificate"
        (self.home / "host.pem").write_bytes(cert)
        registry = json.dumps(scoped_record(self.cfg, self.home, remote.resolve(), 2)).encode()
        (self.home / "disposable.json").write_bytes(registry)
        self.permit_path = self.home / "pickup-permit.json"
        self.permit = dict(level=BLACK_RIVER, slot=2, world="test", player="driver",
                           sourceRegistrationSha256=digest(registry), serverCertificateSha256=digest(cert),
                           campaignSha256=digest(self.campaign.read_bytes()))
        self.permit_path.write_text(json.dumps(self.permit))
        self.own_pose = saved_target(self.original, self.own, BLACK_RIVER)
        self.foreign_pose = saved_target(donor, self.foreign, BLACK_RIVER)
        base = dict(world="test", level=BLACK_RIVER)
        grant = dict(base, protocol_version=2, boot_id="boot", session="session", player_id="current_owner")
        binding = dict(self.foreign_pose, owner_id="former_owner", vehicle_id="parked", checkpoint_revision=4)
        own = dict(base, identity=self.own, owner_id="current_owner", vehicle_id="driven", checkpoint=self.own_pose)
        parked = dict(base, vehicle_id="parked", owner_id="former_owner",
                      position=list(binding["position"]), orientation=list(binding["orientation"]))
        self.responses = {
            "world-session/code": grant,
            "campaign-entry-map": dict(base, source_sha256=self.approved[0], descriptor_sha256=self.approved[1],
                                       descriptor_b64=base64.b64encode(descriptor).decode(), bindings=[binding]),
            "persistent-world": dict(base, boot_id="boot", full=True, vehicles=[parked, own], online_owners=[]),
            "vehicles": dict(base, boot_id="boot", full=True, vehicles=[own]),
            "world-session/leave": dict(base),
        }
        self.requests = []
        def http(args, **kwargs):
            endpoint = args[-1].split("/", 3)[-1]
            self.requests.append(endpoint)
            data = json.dumps(self.responses[endpoint]).encode() + b"\n200"
            return subprocess.CompletedProcess(args, 0, data, b"")
        for mocked in (patch("campaign_entry.game_closed"), patch.dict("os.environ", SystemRoot=str(self.root)),
                       patch("manager.subprocess.run", side_effect=http)):
            mocked.start()
            self.addCleanup(mocked.stop)

    def files(self):
        return {p.relative_to(self.root):p.read_bytes() for p in self.root.rglob("*") if p.is_file()}

    def enter(self):
        prepare(self.home, self.cfg, "generated-code", *self.approved)

    def assert_denied_untouched(self):
        previous = self.files()
        with self.assertRaises(ValueError):
            self.enter()
        self.assertEqual(self.files(), previous)

    def test_prepare_then_reconnect_without_rewriting_map_or_campaign(self):
        before = self.files()
        self.enter()
        result = self.map.read_bytes()
        self.assertEqual(set(candidates(result)), set(candidates(self.original)) | {self.foreign})
        self.assertEqual(saved_target(result, self.own, BLACK_RIVER), self.own_pose)
        self.assertEqual(saved_target(result, self.foreign, BLACK_RIVER), self.foreign_pose)
        self.assertEqual(self.campaign.read_bytes(), before[self.campaign.relative_to(self.root)])
        self.assertEqual(self.personal.read_bytes(), before[self.personal.relative_to(self.root)])
        backup, = (self.home / "backups").iterdir()
        self.assertEqual(backup.read_bytes(), self.original)
        self.assertEqual(self.requests[-1], "world-session/leave")
        after = self.files()
        with patch("campaign_entry.replace", side_effect=AssertionError("Duplicate write on reconnect")):
            self.enter()
        self.assertEqual(after, self.files())

    def test_refuses_wrong_disposable_permit_and_wrong_world(self):
        self.permit_path.write_text(json.dumps(dict(self.permit, slot=3)))
        self.assert_denied_untouched()
        self.assertEqual(self.requests, [])
        self.permit_path.write_text(json.dumps(self.permit))
        for endpoint in ("world-session/code", "campaign-entry-map", "persistent-world", "vehicles"):
            with self.subTest(endpoint=endpoint):
                self.responses[endpoint]["world"] = "elsewhere"
                self.assert_denied_untouched()
                self.responses[endpoint]["world"] = "test"

    def test_refuses_wrong_map_and_descriptor_digests(self):
        original = self.approved
        for pair in (("0"*64, original[1]), (original[0], "0"*64)):
            self.approved = pair
            self.assert_denied_untouched()
        self.approved = original
        self.responses["campaign-entry-map"]["descriptor_b64"] = base64.b64encode(b"invalid").decode()
        self.assert_denied_untouched()

    def test_refuses_wrong_checkpoint_and_snapshot_pose(self):
        fields = [(self.responses["vehicles"]["vehicles"][0]["checkpoint"], "position"),
                  (self.responses["persistent-world"]["vehicles"][0], "orientation")]
        for row, field in fields:
            old = deepcopy(row[field])
            row[field][0] += 5
            self.assert_denied_untouched()
            row[field] = old
        # Even when the snapshot and checkpoint agree, compare the decoded
        # donor body independently before creating any backup or map.
        self.responses["persistent-world"]["vehicles"][0]["position"][0] += 5
        self.responses["campaign-entry-map"]["bindings"][0]["position"][0] += 5
        self.assert_denied_untouched()

    def test_refuses_preexisting_projection_without_matching_receipt(self):
        self.enter()
        (self.home / "campaign-entry-receipt.json").unlink()
        self.assert_denied_untouched()
