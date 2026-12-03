import json
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/"client/poc"), str(ROOT/"client"), str(ROOT/"tools")]

from auto_lifecycle import scope
from black_river_projection import CONFIG_V1, LAYOUT_V1
from descriptor_publication import Publication, in_storage
from parked_truck import candidates
from test_world_connection import map_bytes
from witness_pickup import digest, enroll, entry_checkpoints, renew_permit, track_registry
from world_connection import saved_target


class DescriptorPublicationTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name)
        self.remote = self.home / "1465360/remote"
        self.remote.mkdir(parents=True)
        self.level = "level_us_01_01"
        self.cfg = dict(player="test", world="demo", key="11"*32, session="grant-one")
        self.vehicle = "a" * 32
        self.raw = map_bytes(100)
        self.identity, = candidates(self.raw)
        self.guid = "{00000000-0000-0000-0000-000000000001}"
        self.target = saved_target(self.raw,self.identity,self.level)
        self.cp = dict(revision=1,checkpoint=self.target)
        self.campaign = self.remote/"CompleteSave1.cfg"
        self.campaign.write_text(json.dumps({"CompleteSave1":{"SslValue":{"lastLoadedLevel":self.level}}}))
        self.map_file = self.remote/("1_sts_"+self.level+".cfg")
        self.map_file.write_bytes(self.raw)
        (self.home/"host.pem").write_bytes(b"test cert")
        cert = digest(b"test cert")
        registration = dict(slot=2,remote=str(self.remote),world="demo",player="test",server_cert=cert)
        registry = json.dumps(registration).encode()
        (self.home/"disposable.json").write_bytes(registry)
        self.permit = dict(world="demo",player="test",slot=2,level=self.level,
                           sourceRegistrationSha256=digest(registry),serverCertificateSha256=cert,
                           campaignSha256=digest(self.campaign.read_bytes()),mapSha256=digest(self.raw))
        self.permit_file = self.home/"pickup-permit.json"
        self.permit_file.write_text(json.dumps(self.permit))
        (self.home/"automatic-world.json").write_text(json.dumps(scope(self.permit)))
        self.publisher = self.reopen()
        self.calls = []
        def extract(raw, identity, target):
            self.assertEqual(identity,self.identity)
            return dict(version=1,model="chevrolet_ck1500",guid=self.guid,config_sha256=CONFIG_V1,
                        seed_sha256=LAYOUT_V1,anchor=target["anchor"],position=target["position"],
                        orientation=target["orientation"])
        self.extract = patch("black_river_projection.publication_descriptor",side_effect=extract).start()
        self.addCleanup(patch.stopall)

    def reopen(self, **overrides):
        return Publication(self.home,dict(self.cfg,**overrides),self.permit,self.vehicle,self.identity)

    def ack(self, home, cfg, route, raw):
        body = json.loads(raw)
        self.calls.append((route,body,cfg["session"]))
        self.assertEqual(cfg["vehicle"],self.vehicle)
        self.assertLess(len(raw),900)
        return dict(world=self.cfg["world"],owner_id=self.publisher.owner,vehicle_id=self.vehicle,
                    identity=self.identity,descriptor_version=1,checkpoint_revision=body["checkpoint_revision"],
                    descriptor_sha256=body["descriptor_sha256"],
                    state={"storage":"stored","unavailable":"unknown"}.get(body.get("reason"),"parked"))

    def test_request_loss_ack_mismatch_new_session_then_exact_deduplication(self):
        self.publisher.capture(self.raw,self.cp)
        with patch("descriptor_publication.request",side_effect=OSError("unreachable")):
            self.publisher.flush(1,force=True)
        retried = self.reopen(session="new-grant")
        def wrong(*args):
            return dict(self.ack(*args),owner_id="different")
        with patch("descriptor_publication.request",side_effect=wrong):
            retried.flush(1,force=True)
        with patch("descriptor_publication.request",side_effect=self.ack):
            self.reopen(player="another").flush(1,force=True)
            retried.flush(1,force=True)
            self.publisher.capture(self.raw,self.cp)
            self.publisher.flush(1,force=True)
        self.assertEqual(len(self.calls),2)
        self.assertEqual(self.calls[0],self.calls[1])
        self.assertEqual(self.calls[-1][-1],"new-grant")
        self.assertEqual(set(self.calls[-1][1]),{"descriptor","descriptor_sha256","checkpoint_revision"})
        self.assertNotIn(b"grant",self.publisher.path.read_bytes())

    def test_replacement_revision_and_ordered_withdrawal(self):
        self.publisher.capture(self.raw,self.cp)
        moved = map_bytes(130)
        new = dict(revision=2,checkpoint=saved_target(moved,self.identity,self.level))
        self.publisher.capture(moved,new)
        self.publisher.capture(self.raw,self.cp)
        self.publisher.retire(2)
        with patch("descriptor_publication.request",side_effect=self.ack):
            self.publisher.flush(1,force=True)
            self.publisher.flush(2,force=True)
            self.reopen().flush(2,force=True)
        self.assertEqual([c[0] for c in self.calls],["vehicles/descriptor","vehicles/descriptor/retire"])
        self.assertEqual([c[1]["checkpoint_revision"] for c in self.calls],[2,2])
        self.assertEqual(self.calls[-1][1]["reason"],"unavailable")

    def test_checkpoint_reply_lost_draft_recovers_only_after_matching_inventory_readback(self):
        self.publisher.stage_checkpoint(self.raw,self.target,2)
        self.publisher.recover(1,self.target)
        with patch("descriptor_publication.request",side_effect=self.ack):
            self.reopen().flush(2,force=True)
            self.assertFalse(self.calls)
            other = saved_target(map_bytes(105),self.identity,self.level)
            self.publisher.recover(2,other)
            self.publisher.flush(2,force=True)
            self.assertFalse(self.calls)
            self.publisher.stage_checkpoint(self.raw,self.target,3)
            row = dict(level=self.level,vehicle_id=self.vehicle,identity=self.identity,
                       checkpoint_revision=3,checkpoint=self.target)
            with (patch("manager.settings",return_value=self.cfg),
                  patch("manager.request",return_value={"vehicles":[row]})):
                entry_checkpoints(self.home,self.permit_file,"new-grant")
        self.assertEqual(len(self.calls),1)
        self.assertEqual(self.calls[0][1]["checkpoint_revision"],3)
        self.assertEqual(self.calls[0][2],"new-grant")

    def test_storage_requires_matching_unique_native_inventory_identity(self):
        truck = dict(type="chevrolet_ck1500",id=self.guid)
        def inventory(trucks,bay=None):
            return json.dumps({"CompleteSave1":{"SslValue":{"persistentProfileData":{"trucksInWarehouse":trucks},
                "garagesData":{"garage":{"slotsDatas":{"1":{"truckDesc":bay}}}}}}}).encode()
        self.assertFalse(in_storage(inventory([dict(truck,globalId="different")]),2,self.guid))
        self.assertFalse(in_storage(inventory([truck],truck),2,self.guid))
        self.assertTrue(in_storage(inventory([],truck),2,self.guid))
        self.publisher.capture(self.raw,self.cp)
        self.publisher.retire(1,inventory([truck]),2)
        with patch("descriptor_publication.request",side_effect=self.ack):
            self.publisher.flush(1,force=True)
        self.assertEqual(self.calls[-1][1]["reason"],"storage")

    def test_unmatched_checkpoint_and_unknown_layout(self):
        self.publisher.capture(map_bytes(120),self.cp)
        self.extract.assert_not_called()
        self.extract.side_effect = ValueError("unsupported")
        self.publisher.capture(self.raw,self.cp)
        with patch("descriptor_publication.request") as request:
            self.publisher.flush(1,force=True)
        request.assert_not_called()

    def test_unchanged_setup_and_unattributed_map_change(self):
        original = self.permit_file.read_bytes()
        changed = map_bytes(125)
        self.map_file.write_bytes(changed)
        enroll(self.home,None,self.cfg,["demo"])
        self.assertEqual(self.permit_file.read_bytes(),original)
        args = (self.home,self.permit_file,self.permit,self.campaign,self.campaign.read_bytes(),self.map_file,changed)
        with self.assertRaisesRegex(ValueError,"unattributed"):
            renew_permit(*args,witnessed=False)
        self.assertEqual(renew_permit(*args,witnessed=True)["mapSha256"],digest(changed))
        mutated = self.campaign.read_bytes()+b"\0"
        self.campaign.write_bytes(mutated)
        with self.assertRaisesRegex(ValueError,"Campaign differs"):
            enroll(self.home,None,self.cfg,["demo"])

    def test_autosave_and_exit_publish_after_each_server_checkpoint(self):
        events = []
        checkpoint = dict(checkpoint=None,revision=0)
        state = dict(position_m=self.target["position"],orientation=self.target["orientation"],
                     captured_at_ms=time.time_ns()//1000000,game_pid=123,binding=1,entry_session="entry",
                     authenticated=True,world="demo",level=self.level,assigned_level=self.level,
                     player="test",observation_id="",live_vehicle_identity_verified=True,vehicle=self.vehicle)
        def local_api(home,cfg,route,body=None):
            if route == "vehicles":
                row = dict(identity=self.identity,level=self.level,anchor=self.target["anchor"],
                           checkpoint=None,vehicle_id=self.vehicle)
                return {"vehicles":[row]}
            if route == "vehicles/checkpoint":
                if body is not None:
                    msg = json.loads(body)
                    self.assertEqual(msg["expected_revision"],checkpoint["revision"])
                    checkpoint.update(checkpoint=msg["target"],revision=checkpoint["revision"]+1)
                    events.append(("checkpoint",checkpoint["revision"]))
                return dict(checkpoint)
            self.assertEqual(route,"world-session/leave")
            events.append(("leave",None))
        def post(*args):
            result = self.ack(*args)
            events.append(("publish",result["checkpoint_revision"]))
            return result
        open_checks = iter([True,False])
        def check_closed():
            if next(open_checks):
                raise ValueError("game running")
            self.map_file.write_bytes(map_bytes(100.05))
        with (patch("manager.settings",return_value=self.cfg),patch("manager.request",side_effect=local_api),
              patch("manager.game_closed",side_effect=check_closed),patch("witness_pickup.time.sleep"),
              patch("witness_pickup.read_state",return_value=state),
              patch("descriptor_publication.request",side_effect=post)):
            track_registry(self.home,self.permit_file,"entry",123,"grant",self.identity,{})
        self.assertEqual(events,[("checkpoint",1),("publish",1),("checkpoint",2),("publish",2),("leave",None)])
        self.assertEqual(json.loads(self.permit_file.read_bytes())["mapSha256"],digest(self.map_file.read_bytes()))
