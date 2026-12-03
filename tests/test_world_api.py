import hashlib
import hmac
import http.client
import json
import secrets
import ssl
import struct
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
from contextlib import closing
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server"))
from checkpoint import make_checkpoint_server
from lan_world import change, signed
from runtime import Config, Runtime
import canonical_campaign


class WorldAPITest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.cfg = Config(root/"data",root/"config","first","localhost",0,0,0,root/"config"/"admin.token","test")
        self.start()
        self.addCleanup(self.stop)
        self.keys = {p: bytes.fromhex(self.runtime.enroll(p)["key"]) for p in ("driver","reader")}
        self.level = "level_us_01_01"
        change(self.runtime.db, "second", self.level, 5)
        self.native = dict(map=self.level, identity="0123456789abcdef", anchor="1488")
        self.target = dict(self.native, position=[1,2,3],orientation=[1,0,0,0,1,0,0,0,1])

    def start(self):
        self.runtime = Runtime(self.cfg)
        self.http = make_checkpoint_server("127.0.0.1",0,self.cfg.data,lambda:self.runtime.world,
            self.runtime.credential,self.cfg.config,world_api=self.runtime.world_api)
        self.thread = threading.Thread(target=self.http.serve_forever, kwargs={"poll_interval":.01})
        self.thread.start()
        self.tls = ssl.create_default_context(cafile=str(self.cfg.config/"host.pem"))

    def stop(self):
        self.http.shutdown()
        self.http.server_close()
        self.thread.join()
        self.runtime.db.close()

    def request(self, path, body=None, *, player="driver", session=None, world=None, vehicle=None, status=200):
        auth = hmac.digest(self.keys[player],b"checkpoint-v1",hashlib.sha256).hex()
        headers = {"X-Player":player,"Authorization":"Bearer "+auth}
        if session:
            headers.update({"X-Session":session["session"],"X-World": session["world"]})
        if world:
            headers["X-World"] = world
        if vehicle:
            headers["X-Vehicle"] = vehicle
        with closing(http.client.HTTPSConnection("127.0.0.1",self.http.server_port,context=self.tls,timeout=3)) as conn:
            conn.request("GET" if body is None else "POST",path,None if body is None else json.dumps(body),headers)
            res = conn.getresponse()
            data = res.read()
            if status is None:
                return res.status, json.loads(data)
            self.assertEqual(res.status,status)
            if status == 200:
                return json.loads(data)

    def campaign_invite(self, player):
        invite = self.runtime.world_api.codes.issue("second","private",player,600)
        self.request("/campaign/catalog",dict(world="second",code=invite["code"]),player=player)
        return invite

    def campaign_write(self, op, state, **payload):
        return dict(world="second", operation=op, transaction_id=secrets.token_hex(16),
                    expected_revision=state["revision"], expected_profile_revision=state["profile_revision"], **payload)

    def test_legacy_inventory_template_requires_exact_latest_source_and_revision(self):
        self.campaign_invite("driver")
        self.campaign_invite("reader")
        read = lambda: self.request("/campaign/state",{"world":"second"})
        post = lambda body, status=200: self.request("/campaign/commit",body,status=status)
        canonical_campaign.approve_seed(self.runtime,"second","driver","a"*64)
        profile = dict(rank=2,money=0,ownedTrucks={"chevrolet_ck1500":1})
        first = post(self.campaign_write("seed",read(),profile=profile,source_sha256="a"*64,towers=[]))
        sale = dict(profile,money=4900)
        # A pre-migration client reports only the supported personal values.
        accepted = post(self.campaign_write("profile",first,profile=sale,source_sha256="c"*64))
        self.assertIsNone(accepted["template_sha256"])
        # Recreate the previously released on-disk shape and migrate on restart.
        self.runtime.db.execute("ALTER TABLE campaign_profiles DROP COLUMN template_sha256")
        self.runtime.db.commit()
        self.stop()
        self.start()
        self.assertEqual(read(),{k:v for k,v in accepted.items() if k!="transaction_id"})
        attest = self.campaign_write("attest_template",read(),source_sha256="c"*64,template_sha256="d"*64)
        for invalid in [dict(source_sha256="a"*64),dict(expected_profile_revision=1),
                        dict(expected_revision=first["revision"]+1)]:
            post(dict(attest,transaction_id=secrets.token_hex(16),**invalid),409)
        post(dict(attest,template_sha256="invalid"),400)
        self.request("/campaign/commit",attest,player="reader",status=409)
        stamped = post(attest)
        self.assertEqual(post(attest),stamped)
        self.assertEqual((stamped["profile"],stamped["revision"],stamped["profile_revision"],
                          stamped["template_sha256"]),(sale,accepted["revision"],3,"d"*64))
        post(self.campaign_write("profile",stamped,profile=profile,source_sha256="a"*64),409)
        post(self.campaign_write("attest_template",stamped,source_sha256="c"*64,template_sha256="e"*64),409)
        discovered = post(self.campaign_write("discover",stamped,towers=["US_01_01_W4"]))
        self.assertEqual(discovered["template_sha256"],"d"*64)
        equipment = post(self.campaign_write("profile",discovered,profile=sale,source_sha256="e"*64,
                                              template_sha256="f"*64))
        self.assertEqual((equipment["profile_revision"],equipment["template_sha256"]),(4,"f"*64))

    def test_canonical_seed_authority_scope_legacy_and_restart(self):
        from checkpoint import discover
        w = {"world":"second"}
        self.request("/campaign/state",w,status=403)
        self.campaign_invite("driver")
        self.campaign_invite("reader")
        self.request("/campaign/state",{"world":"first"},status=403)
        discover(self.runtime.db,"second","US_01_01_W3")
        before = self.request("/campaign/state",w)
        self.assertFalse(before["initialized"])
        p = dict(rank=14,money=23000,ownedTrucks={"chevrolet_ck1500":1})
        seed = self.campaign_write("seed",before,profile=p,source_sha256="1"*64,towers=["US_01_01_W1"])
        self.request("/campaign/commit",seed,status=403)
        canonical_campaign.approve_seed(self.runtime,"second","driver","1"*64)
        self.request("/campaign/commit",seed,player="reader",status=403)
        self.request("/campaign/commit",dict(seed,source_sha256="2"*64),status=403)
        seeded = self.request("/campaign/commit",seed)
        self.assertEqual(seeded["towers"],["US_01_01_W1","US_01_01_W3"])
        self.assertEqual(seeded["profile"],p)
        self.assertEqual(seeded["reward_policy"],"none")
        with self.assertRaises(ValueError):
            discover(self.runtime.db,"second","US_01_01_W4")
        with self.assertRaises(FileExistsError):
            canonical_campaign.approve_seed(self.runtime,"second","reader","2"*64)
        self.assertIsNone(self.request("/campaign/state",w,player="reader")["profile"])
        newer = self.campaign_write("discover",seeded,towers=["US_01_01_W4"])
        self.request("/campaign/commit",newer)
        self.stop()
        self.start()
        self.assertEqual(self.request("/campaign/commit",seed),seeded)
        self.assertIn("US_01_01_W4",self.request("/campaign/state",w)["towers"])
        self.assertEqual(self.request("/campaign/commit",dict(seed,towers=[]),status=None),
                         (409,{"error":"transaction_id_reused"}))
        self.request("/campaign/commit",dict(seed,transaction_id=secrets.token_hex(16)),status=409)

    def test_canonical_competing_personal_updates_monotone_discovery_and_rewards(self):
        w = {"world":"second"}
        p = dict(rank=2,money=102,ownedTrucks={})
        invite = self.campaign_invite("reader")
        self.campaign_invite("driver")
        canonical_campaign.approve_seed(self.runtime,"second","driver","a"*64)
        seed = self.campaign_write("seed",self.request("/campaign/state",w),profile=p,source_sha256="a"*64,towers=[])
        base = self.request("/campaign/commit",seed)
        read = lambda: self.request("/campaign/state",w,player="reader")
        post = lambda req: self.request("/campaign/commit",req,player="reader",status=None)
        personal = self.campaign_write("import",read(),profile=dict(p,rank=9),source_sha256="b"*64)
        self.assertEqual(post(dict(personal,towers=["US_01_01_W1"]))[0],400)
        self.assertEqual(post(personal)[0],200)
        self.assertEqual(post(dict(personal,transaction_id=secrets.token_hex(16),expected_profile_revision=1))[0],409)
        before = read()
        changes = [self.campaign_write("profile",before,profile=dict(p,money=m),source_sha256="b"*64)
                   for m in (90,80)]
        with ThreadPoolExecutor(2) as pool:
            replies = list(pool.map(post,changes))
        self.assertEqual(sorted(code for code,_ in replies),[200,409])
        rejected = changes[next(i for i,(code,_) in enumerate(replies) if code==409)]
        self.assertEqual(post(rejected),(409,{"error":"profile_revision_conflict"}))
        self.assertEqual(self.runtime.db.execute("SELECT request FROM campaign_conflicts WHERE tx=?",
                         (rejected["transaction_id"],)).fetchone()[0],canonical_campaign.encode(rejected))
        self.assertEqual(self.request("/campaign/state",w)["profile"],p)
        canonical_campaign.configure_rewards(self.runtime,"second","record_only",base["revision"])
        added = self.campaign_write("discover",before,towers=["US_01_01_W3"])
        result = post(added)[1]
        self.assertEqual(result["reward_events"],["US_01_01_W3"])
        self.assertEqual(result["profile"],read()["profile"])
        same = self.request("/campaign/commit",self.campaign_write("discover",base,towers=added["towers"]))
        self.assertEqual(same["revision"],result["revision"])
        self.assertEqual(same["reward_events"],[])
        other = self.request("/campaign/commit",self.campaign_write("discover",base,towers=["US_01_01_W4"]))
        self.assertEqual(other["towers"],["US_01_01_W3","US_01_01_W4"])
        self.assertEqual(other["reward_events"],["US_01_01_W4"])
        self.runtime.world_api.codes.revoke(invite["code_id"])
        self.request("/campaign/state",w,player="reader",status=403)
        self.assertEqual(post(added)[0],403)

    def test_project_code_private_redemption_persistence_expiry_and_revocation(self):
        codes = self.runtime.world_api.codes
        private = codes.issue("second", "private", "driver", 600)
        public = codes.issue("second", "public", None, 600)
        route = "/world-session/code"
        def request(invite):
            return dict(code=invite["code"].lower(), request_id=secrets.token_hex(16))
        self.assertRegex(private["code"], r"^SR(?:-[A-Z2-7]{4}){4}$")
        with self.assertRaises(ValueError):
            codes.issue("second", "private", None, 600)
        with self.assertRaises(ValueError):
            codes.issue("second", "public", None, 0)
        self.assertNotIn(private["code"], " ".join(self.runtime.db.iterdump()))
        self.stop()
        self.start()
        body = request(private)
        self.request(route, body, player="reader", status=404)
        grant = self.request(route, body)
        self.assertEqual(grant, self.request(route, body))
        self.assertEqual((grant["world"], grant["protocol_version"]), ("second", 2))
        self.assertEqual(self.request("/world-snapshot", session=grant)["world"], "second")
        self.request(route, request(public), status=409)
        self.runtime.world_api.codes.revoke(private["code_id"])
        self.request(route, body, status=404)
        renewed = self.runtime.world_api.codes.issue("second", "private", "driver", 600)
        self.runtime.revoke("driver")
        self.keys["driver"] = bytes.fromhex(self.runtime.enroll("driver")["key"])
        self.request(route, request(renewed), status=404)
        self.assertEqual(self.request(route, request(public), player="reader")["world"], "second")
        with patch("session_codes.time.time", return_value=public["expires_at"]):
            self.request(route, request(public), status=404)

    def automatic_fixture(self):
        import campaign_descriptors as share
        codes = self.runtime.world_api.codes
        driver = codes.issue("second","private","driver",600)
        reader = codes.issue("second","private","reader",600)
        grant = self.request("/world-session/code",dict(code=driver["code"],request_id=secrets.token_hex(16)))
        guid = "{00000000-0000-0000-0000-0000000000aB}"
        native = dict(self.native,identity=share.guid_identity(guid),anchor="1472")
        vehicle = self.request("/vehicles/register",native,session=grant)["vehicle"]
        target = dict(self.target, **native)
        self.request("/vehicles/checkpoint",dict(expected_revision=0,target=target),session=grant,vehicle=vehicle)
        descriptor = dict(version=1,model="chevrolet_ck1500",guid=guid,seed_sha256=share.SEED_V1,
                          config_sha256=share.CONFIG_V1,anchor=native["anchor"],position=target["position"],
                          orientation=target["orientation"])
        return dict(grant=grant,invite=driver,reader=reader,vehicle=vehicle,native=native,target=target,
                    body=self.automatic_payload(descriptor))

    @staticmethod
    def automatic_payload(descriptor, revision=1):
        encoded = json.dumps(descriptor,sort_keys=True,separators=(",",":")).encode("ascii")
        return dict(checkpoint_revision=revision,descriptor=descriptor,
                    descriptor_sha256=hashlib.sha256(encoded).hexdigest())

    def test_automatic_catalog_permission_persists_without_occupying_game(self):
        f = self.automatic_fixture()
        route, caller = "/campaign/catalog", dict(player="reader")
        self.request(route,dict(world="second"),status=403,**caller)
        self.request(route,dict(world="second",code=f["invite"]["code"]),status=404,**caller)
        self.request(route,dict(world="first",code=f["reader"]["code"]),status=403,**caller)
        result = self.request(route,dict(world="second",code=f["reader"]["code"]),**caller)
        self.assertEqual(result["vehicles"][0]["state"], "unknown")
        self.assertIsNone(result["vehicles"][0]["identity"])
        self.assertNotIn("reader",self.runtime.world_api.selected)
        game = self.request("/world-session/code",dict(code=f["reader"]["code"],
                            request_id=secrets.token_hex(16)),**caller)
        self.request(route,dict(world="second"),**caller)
        self.request(route,session=game,**caller)
        self.assertEqual(self.runtime.world_api.selected["reader"]["session"],game["session"])
        self.stop()
        self.start()
        self.assertEqual(self.request(route,dict(world="second"),**caller)["level"],self.level)
        self.runtime.world_api.codes.revoke(f["reader"]["code_id"])
        self.request(route,dict(world="second"),status=403,**caller)

    def test_automatic_publication_idempotence_handoff_and_recovery(self):
        f = self.automatic_fixture()
        auth = dict(session=f["grant"], vehicle=f["vehicle"])
        read = lambda: self.request("/campaign/catalog",dict(world="second",code=f["reader"]["code"]),player="reader")
        ack = self.request("/vehicles/descriptor",f["body"],**auth)
        first = read()
        self.assertEqual(first["vehicles"][0]["state"],"online")
        self.assertIsNone(first["vehicles"][0]["descriptor"])
        self.assertEqual(self.request("/vehicles/descriptor",f["body"],**auth),ack)
        self.assertEqual(read()["revision"],first["revision"])
        self.request("/world-session/leave",{},session=f["grant"])
        row, = read()["vehicles"]
        self.assertEqual((row["vehicle_id"],row["owner_id"],row["state"],row["descriptor"]),
                         (f["vehicle"],ack["owner_id"],"parked",f["body"]["descriptor"]))
        self.stop()
        self.start()
        self.assertEqual(read()["vehicles"],[row])
        game = self.request("/world-session/code",dict(code=f["reader"]["code"],
                            request_id=secrets.token_hex(16)),player="reader")
        self.request("/vehicles/register",f["native"],session=game,player="reader",status=409)
        self.request("/vehicles/descriptor",f["body"],session=game,player="reader",vehicle=f["vehicle"],status=403)
        back = self.request("/world-session/code",dict(code=f["invite"]["code"],request_id=secrets.token_hex(16)))
        self.assertEqual(self.request("/vehicles/descriptor",f["body"],session=back,vehicle=f["vehicle"]),ack)
        self.assertNotIn("vehicle",self.runtime.world_api.selected["driver"])
        self.assertEqual(read()["vehicles"][0]["state"],"online")
        self.assertEqual(self.request("/vehicles/register",f["native"],session=back)["vehicle"],f["vehicle"])

    def test_automatic_invalid_payloads_and_stale_checkpoint_never_project(self):
        f = self.automatic_fixture()
        auth = dict(session=f["grant"], vehicle=f["vehicle"])
        route = "/vehicles/descriptor"
        for change in (dict(version=True),dict(anchor="1488"),dict(position=[2,3,4]),dict(guid="identity"),
                       dict(seed_sha256="0"*64),dict(config_sha256="f"*64),dict(raw="opaque"),
                       dict(orientation=[0]*9),dict(position=[float("nan"),0,0])):
            candidate = dict(f["body"]["descriptor"],**change)
            self.request(route,self.automatic_payload(candidate),status=400,**auth)
        self.request(route,dict(f["body"],checkpoint_revision=2),status=409,**auth)
        self.request(route,dict(f["body"],descriptor_sha256="0"*64),status=400,**auth)
        self.request(route,f["body"],**auth)
        update = dict(f["target"],position=[8,9,10])
        self.request("/vehicles/checkpoint",dict(expected_revision=1,target=update),**auth)
        self.request(route,f["body"],status=409,**auth)
        read = lambda: self.request("/campaign/catalog",dict(world="second",code=f["reader"]["code"]),player="reader")
        self.assertEqual((read()["vehicles"][0]["state"],read()["vehicles"][0]["descriptor"]),("stale",None))
        newer = self.automatic_payload(dict(f["body"]["descriptor"],position=update["position"]),2)
        self.request(route,newer,**auth)
        self.request("/world-session/leave",{},session=f["grant"])
        self.assertEqual(read()["vehicles"][0]["descriptor"],newer["descriptor"])

    def test_automatic_first_claim_reserved_and_later_live_motion_stales_the_copy(self):
        f = self.automatic_fixture()
        legacy = self.request("/world-session",dict(world="second",protocol_versions=[2]),player="reader")
        self.request("/vehicles/register",f["native"],session=legacy,player="reader",status=409)
        auth = dict(session=f["grant"], vehicle=f["vehicle"])
        pose = dict(position_mm=[1,2,3],basis_millionths=[1000000,0,0,0,1000000,0,0,0,1000000])
        with self.runtime.db:
            self.runtime.db.execute("UPDATE registered_vehicles SET pose=? WHERE vehicle=?",
                                    (json.dumps(pose),f["vehicle"]))
        self.request("/vehicles/descriptor",f["body"],**auth)
        pose["position_mm"][0] += 2000
        with self.runtime.db:
            self.runtime.db.execute("UPDATE registered_vehicles SET pose=? WHERE vehicle=?",
                                    (json.dumps(pose),f["vehicle"]))
        self.request("/world-session/leave",{},session=f["grant"])
        row, = self.request("/campaign/catalog",dict(world="second",code=f["reader"]["code"]),player="reader")["vehicles"]
        self.assertEqual((row["state"],row["descriptor"],row["owner_online"]),("stale",None,False))

    def test_automatic_retirement_and_reenrollment_do_not_reclaim_old_truck(self):
        f = self.automatic_fixture()
        auth = dict(session=f["grant"], vehicle=f["vehicle"])
        self.request("/vehicles/descriptor",f["body"],**auth)
        retirement = dict(guid=f["body"]["descriptor"]["guid"],reason="storage",
                          descriptor_sha256=f["body"]["descriptor_sha256"],checkpoint_revision=1)
        self.request("/vehicles/descriptor/retire",dict(retirement,descriptor_sha256="0"*64),status=409,**auth)
        self.request("/vehicles/descriptor/retire",dict(retirement,guid="{BAD}"),status=400,**auth)
        ack = self.request("/vehicles/descriptor/retire",retirement,**auth)
        self.assertEqual(ack["state"],"stored")
        self.assertEqual(self.request("/vehicles/descriptor/retire",retirement,**auth),ack)
        self.request("/vehicles/descriptor",f["body"],status=409,**auth)
        read = lambda: self.request("/campaign/catalog",dict(world="second",code=f["reader"]["code"]),player="reader")
        self.assertEqual(read()["vehicles"][0]["state"],"stored")
        self.runtime.revoke("driver")
        self.keys["driver"] = bytes.fromhex(self.runtime.enroll("driver")["key"])
        self.assertEqual(read()["vehicles"][0]["state"],"unknown")
        self.request("/campaign/catalog",dict(world="second"),status=403)
        grant = self.request("/world-session",dict(world="second",protocol_versions=[2]))
        self.request("/vehicles/register",f["native"],session=grant,status=409)
        self.request("/vehicles/descriptor",f["body"],session=grant,vehicle=f["vehicle"],status=403)

    def campaign_entry_fixture(self):
        guid = b"{00000000-0000-0000-0000-000000000001}\0"
        identity = hashlib.sha256(guid).hexdigest()[:16]
        native = dict(self.native, identity=identity)
        owner = self.request("/world-session", dict(world="second", protocol_versions=[2]))
        vehicle = self.request("/vehicles/register", native, session=owner)["vehicle"]
        target = dict(self.target, identity=identity)
        self.request("/vehicles/checkpoint", dict(expected_revision=0, target=target), session=owner, vehicle=vehicle)
        self.request("/world-session/leave", {}, session=owner)
        code = self.runtime.world_api.codes.issue("second", "private", "reader", 600)["code"]
        guest = self.request("/world-session/code", dict(code=code, request_id=secrets.token_hex(16)), player="reader")
        binding = dict(vehicle_id=vehicle, owner_id=owner["player_id"], identity=identity, checkpoint_revision=1)
        blob = bytearray(4639)
        blob[:8] = b"SRBRPK1\0"
        model = b"\x11\x00chevrolet_ck1500\0"
        prefix = model + b"\x01\x00\x00\x27\x00" + guid
        blob[40:40+len(prefix)] = prefix
        struct.pack_into("<16f", blob, 40+len(model)+int(target["anchor"]), 1,0,0,0,0,1,0,0,0,0,1,0,1,2,3,1)
        folder = self.cfg.data / "campaign-entry" / "second"
        folder.mkdir(parents=True)
        digest = hashlib.sha256(blob).hexdigest()
        (folder / (digest + ".bin")).write_bytes(blob)
        manifest = dict(world="second", level=self.level, source_sha256="c"*64, descriptor_sha256=digest,
                        recipients=[guest["player_id"]], bindings=[binding])
        manifest_path = folder / "manifest.json"
        manifest_path.write_text(json.dumps(manifest))
        return guest, manifest_path, manifest, native

    def test_campaign_entry_code_recipient_and_persistent_collision_guard(self):
        guest, manifest_path, manifest, native = self.campaign_entry_fixture()
        endpoint = "/campaign-entry-map"
        binding = manifest["bindings"][0]
        kwargs = dict(session=guest, player="reader")
        self.request(endpoint, status=401)
        self.request("/vehicles/register", native, status=409, **kwargs)
        record = self.request(endpoint, **kwargs)
        self.assertEqual(record["bindings"], [dict(binding, anchor="1488", position=[1,2,3],
                                                    orientation=self.target["orientation"])])
        self.assertEqual(record["descriptor_sha256"], manifest["descriptor_sha256"])
        self.assertNotIn("recipients", record)
        self.request("/world-session/leave", {}, **kwargs)
        regular = self.request("/world-session", dict(world="second", protocol_versions=[2]), player="reader")
        self.request(endpoint, session=regular, player="reader", status=403)
        invite = self.runtime.world_api.codes.issue("second", "private", "driver", 600)["code"]
        owner = self.request("/world-session/code", dict(code=invite, request_id=secrets.token_hex(16)))
        self.request(endpoint, session=owner, status=403)
        self.assertEqual(self.request("/vehicles/register", native, session=owner)["vehicle"], binding["vehicle_id"])
        manifest_path.unlink()
        self.stop()
        self.start()
        again = self.request("/world-session", dict(world="second", protocol_versions=[2]), player="reader")
        self.request("/vehicles/register", native, session=again, player="reader", status=409)
        count, = self.runtime.db.execute("SELECT COUNT(*) FROM registered_vehicles WHERE world='second'").fetchone()
        self.assertEqual(count,1)

    def test_campaign_entry_checks_revision_payload_and_ambiguity(self):
        guest, path, original, native = self.campaign_entry_fixture()
        ref = original["bindings"][0]
        kwargs = dict(session=guest, player="reader")
        endpoint = "/campaign-entry-map"
        for change in ({"bindings":[dict(ref,checkpoint_revision=2)]}, {"bindings":[ref,ref]},
                       {"bindings":[dict(ref,owner_id="a"*32)]}, {"world":"first"}, {"level":"wrong"},
                       {"recipients":original["recipients"]*2}, {"source_sha256":"../../secrets"}):
            path.write_text(json.dumps(dict(original, **change)))
            self.request(endpoint, status=400, **kwargs)
        blob_path = path.with_name(original["descriptor_sha256"]+".bin")
        raw = blob_path.read_bytes()
        for bad in (b"", raw[:-1], bytes(16385), raw[:-10] + b"corruption", raw[:1600]+bytes(64)+raw[1664:]):
            digest = hashlib.sha256(bad).hexdigest()
            # A wrong expected content hash must fail even when the header and anchor still match.
            expected = original["descriptor_sha256"] if bad.endswith(b"corruption") else digest
            path.with_name(expected+".bin").write_bytes(bad)
            path.write_text(json.dumps(dict(original,descriptor_sha256=expected)))
            self.request(endpoint,status=400,**kwargs)
        path.unlink()
        self.request(endpoint, status=404, **kwargs)
        self.request("/vehicles/register", native, **kwargs)
        blob_path.write_bytes(raw)
        path.write_text(json.dumps(original))
        self.request(endpoint, status=400, **kwargs)
        self.request("/vehicles/register", native, status=409, **kwargs)

    def test_campaign_entry_reenrollment_does_not_inherit_source_or_recipient_access(self):
        guest, path, manifest, native = self.campaign_entry_fixture()
        endpoint = "/campaign-entry-map"
        self.request(endpoint, session=guest, player="reader")
        self.runtime.revoke("reader")
        self.keys["reader"] = bytes.fromhex(self.runtime.enroll("reader")["key"])
        self.request(endpoint, session=guest, player="reader", status=401)
        code = self.runtime.world_api.codes.issue("second", "private", "reader", 60)["code"]
        new = self.request("/world-session/code", dict(code=code, request_id=secrets.token_hex(16)), player="reader")
        self.request(endpoint, session=new, player="reader", status=403)
        path.write_text(json.dumps(dict(manifest, recipients=[new["player_id"]])))
        self.runtime.revoke("driver")
        self.keys["driver"] = bytes.fromhex(self.runtime.enroll("driver")["key"])
        self.request(endpoint, session=new, player="reader", status=403)
        grant = self.request("/world-session", dict(world="second", protocol_versions=[2]))
        self.request("/vehicles/register", native, session=grant, status=409)

    def test_project_code_switch_requires_title_and_retries_with_predecessor(self):
        grant = self.request("/world-session", dict(world="first", if_idle=True,
            request_id=secrets.token_hex(16), protocol_versions=[2]))
        invite = self.runtime.world_api.codes.issue("second", "private", "driver", 600)
        body = dict(code=invite["code"], request_id=secrets.token_hex(16))
        route = "/world-session/code"
        self.request(route, body, session=grant, status=409)
        now = time.time()
        heartbeat = f"SRW2 driver {int(now)} {secrets.token_hex(16)} level_main_menu -1 0".encode()
        self.assertTrue(self.runtime.packet(signed(bytes.fromhex(grant["udp_key"]), heartbeat), now))
        second = self.request(route, body, session=grant)
        events = [e for e in self.runtime.metrics()["recent_events"] if e.get("player_id")==grant["player_id"]]
        self.assertEqual([(e["event"],e["world"]) for e in events],
                         [("session_left","first"),("session_authenticated","first")])
        self.assertEqual(self.request(route, body, status=None), (409, {"error":"session_occupied"}))
        self.assertEqual(self.request(route, body, session=grant), second)
        self.assertNotEqual(second["udp_key"], grant["udp_key"])
        self.assertEqual(self.request("/world-snapshot", session=second)["world"], "second")
        self.request("/world-snapshot", session=grant, status=401)
        heartbeat = f"SRW2 driver {int(now)} {secrets.token_hex(16)} level_main_menu -1 0".encode()
        self.assertTrue(self.runtime.packet(signed(bytes.fromhex(second["udp_key"]), heartbeat), now))
        fresh = dict(body, request_id=secrets.token_hex(16))
        same_world = self.request(route, fresh, session=second)
        self.assertEqual(same_world["world"], second["world"])
        self.assertNotEqual(same_world["session"], second["session"])
        self.assertEqual(same_world, self.request(route, fresh, session=second))

    def test_concurrent_conditional_joins(self):
        def offer():
            return dict(world="first", if_idle=True, request_id=secrets.token_hex(16), protocol_versions=[2])

        def race(bodies):
            barrier = threading.Barrier(len(bodies))
            def join(body):
                barrier.wait(timeout=3)
                return self.request("/world-session",body,status=None)
            with ThreadPoolExecutor(max_workers=len(bodies)) as pool:
                return list(pool.map(join,bodies))

        same = offer()
        results = race([same,same])
        self.assertEqual(results[0],results[1])
        self.assertEqual(results[0][0],200)
        saved = results[0][1]
        self.assertEqual(self.request("/world-session",dict(same,world="second"),status=None),
                         (409, {"error":"request_conflict"}))
        self.request("/world-session/leave",{},session=saved)
        self.assertEqual(self.request("/world-session",same,status=None), (409,{"error":"request_retired"}))
        a,b = offer(),offer()
        competing = race([a,b])
        self.assertEqual(sorted(code for code,_ in competing),[200,409])
        self.assertIn((409,{"error":"session_occupied"}),competing)
        self.stop()
        self.start()
        accepted = a if competing[0][0] == 200 else b
        self.assertEqual(self.request("/world-session",accepted,status=None), (409,{"error":"request_retired"}))

    def test_atomic_title_world_selection(self):
        offer = dict(world="first", if_idle=True, request_id=secrets.token_hex(16), protocol_versions=[2])
        old = self.request("/world-session",offer)
        choose = dict(world="second",request_id=secrets.token_hex(16))
        route = "/world-session/switch"
        def beat(grant, level):
            now = time.time()
            msg = f"SRW2 driver {int(now)} {secrets.token_hex(16)} {level} -1 0".encode()
            return self.runtime.packet(signed(bytes.fromhex(grant["udp_key"]),msg),now)
        self.request(route, choose, session=old, status=409)
        self.assertTrue(beat(old,self.level))
        self.request(route, choose, session=old, status=409)
        self.assertTrue(beat(old,"level_main_menuyard"))
        self.request(route, choose, session=old, status=409)
        self.assertTrue(beat(old,"level_main_menu_us19"))
        self.request(route, dict(choose,world="absent"), session=old, status=404)
        self.request(route, choose, session=old, player="reader", status=401)
        self.request(route, choose, session=old, world="second", status=409)
        self.assertEqual(self.request("/world-snapshot",session=old)["world"],"first")
        with ThreadPoolExecutor(max_workers=2) as pool:
            a,b = list(pool.map(lambda _:self.request(route,choose,session=old),range(2)))
        self.assertEqual(a,b)
        self.assertEqual((a["player_id"],a["world"],a["hour"]),(old["player_id"],"second",5))
        self.assertNotEqual(a["udp_key"],old["udp_key"])
        self.assertIsNone(beat(old,self.level))
        self.assertTrue(beat(a,self.level))
        self.request(route,dict(choose,request_id=secrets.token_hex(16)),session=old,status=401)
        self.assertEqual(self.request("/world-snapshot",session=a)["world"],"second")
        self.request("/world-session/leave",{},session=a)
        self.request(route,choose,session=old,status=401)

    def test_conditional_join_respects_manual_grants_and_legacy_heartbeat(self):
        offer = dict(world="second",if_idle=True,request_id=secrets.token_hex(16))
        manual = self.request("/world-session",{"world":"first"})
        self.assertEqual(self.request("/world-session",offer,status=None), (409,{"error":"session_occupied"}))
        self.request("/world-session/leave",{},session=manual)
        now = time.time()
        def heartbeat(key, when):
            body = f"SRW2 driver {int(when)} {secrets.token_hex(16)} {self.level} -1 0".encode()
            return self.runtime.packet(signed(key,body),when)
        self.assertTrue(heartbeat(self.keys["driver"],now))
        self.assertEqual(self.request("/world-session",offer,status=None), (409,{"error":"session_occupied"}))
        with patch("world_api.time.time",return_value=now+16):
            receipt = self.request("/world-session",offer)
        self.assertTrue(heartbeat(bytes.fromhex(receipt["udp_key"]),now+25))
        with patch("world_api.time.time",return_value=now+39):
            self.assertEqual(self.request("/world-session",offer),receipt)
        with patch("world_api.time.time",return_value=now+41):
            self.assertEqual(self.request("/world-session",offer,status=None),(409,{"error":"request_retired"}))
            fresh = dict(offer, request_id=secrets.token_hex(16))
            self.request("/world-session",fresh)
        with patch("world_api.time.time",return_value=now+72):
            self.assertEqual(self.request("/world-session",fresh,status=None),(409,{"error":"request_retired"}))
        for bad in (dict(offer,if_idle=False), dict(offer,request_id="x"), dict(offer,after_restart="a"*32)):
            self.request("/world-session",bad,status=400)

    def test_selection_ownership_revisions_and_restart(self):
        worlds = self.request("/worlds")
        self.assertEqual([w["world"] for w in worlds["worlds"]], ["first","second"])
        session = self.request("/world-session",{"world":"second"},world="second")
        self.assertEqual(session["hour"],5)
        self.assertEqual(self.request("/checkpoint",session=session)["world"],"second")
        first = self.request("/vehicles/register",self.native,session=session)
        vehicle = first["vehicle"]
        self.assertEqual(first,dict(world="second",vehicle=vehicle,revision=0,checkpoint=None))
        self.assertEqual(first,self.request("/vehicles/register",self.native,session=session))
        with_vehicle = dict(session=session,vehicle=vehicle)
        put = {"expected_revision":0,"target":self.target}
        captured = self.request("/vehicles/checkpoint",put,**with_vehicle)
        self.assertEqual(captured["revision"],1)
        self.assertEqual(self.request("/vehicles/checkpoint",put,**with_vehicle), captured)
        self.request("/vehicles/unbind",{},session=session)
        self.request("/vehicles/checkpoint",status=409,**with_vehicle)
        self.assertEqual(self.request("/vehicles/register",self.native,session=session),captured)
        stale = dict(put,target=dict(self.target,position=[4,5,6]))
        self.request("/vehicles/checkpoint",stale,status=409,**with_vehicle)
        self.request("/vehicles/checkpoint",dict(put,expected_revision=1,target=dict(self.target,anchor="42")),
                     status=409,**with_vehicle)
        other = self.request("/world-session",{"world":"second"},player="reader")
        other_vehicle = self.request("/vehicles/register",self.native,session=other,player="reader")
        self.assertNotEqual(other_vehicle["vehicle"],vehicle)
        self.request("/vehicles/checkpoint",session=other,vehicle=vehicle,player="reader",status=409)
        self.stop()
        self.start()
        self.request("/vehicles/checkpoint",status=401,**with_vehicle)
        renewal = {"world":"second", "after_restart":session["boot_id"]}
        self.request("/world-session",dict(renewal, after_restart=self.runtime.world_api.boot_id),status=409)
        again = self.request("/world-session",renewal)
        self.request("/world-session",renewal,status=409)
        self.assertNotEqual(again["boot_id"],session["boot_id"])
        self.assertEqual(captured,self.request("/vehicles/register",self.native,session=again))
        self.assertEqual(captured,self.request("/vehicles/checkpoint",session=again,vehicle=vehicle))
        self.request("/world-session/leave",{},session=again)
        self.request("/vehicles/checkpoint",session=again,vehicle=vehicle,status=401)
        self.runtime.revoke("driver")
        self.keys["driver"] = bytes.fromhex(self.runtime.enroll("driver")["key"])
        renewed = self.request("/world-session",{"world":"second"})
        clean = self.request("/vehicles/register",self.native,session=renewed)
        self.assertIsNone(clean["checkpoint"])
        self.assertNotEqual(clean["vehicle"],vehicle)

    def test_scoped_peer_visibility_and_replaced_session_keys(self):
        a = self.request("/world-session",{"world":"first"})
        b = self.request("/world-session",{"world":"second"},player="reader")
        now = time.time()

        def send(session, player, proto, args):
            stamp = int(now if proto=="SRW2" else now*1000)
            packet = f"{proto} {player} {stamp} {secrets.token_hex(16)} {self.level} {args}".encode()
            key = bytes.fromhex(session["udp_key"])
            reply = self.runtime.packet(signed(key,packet),now)
            if reply is not None:
                body = reply.rsplit(b" ",1)[0]
                self.assertEqual(signed(key,body),reply)
                return body.split()[2:]

        self.assertEqual(send(a,"driver","SRW2","-1 0")[0], b"first")
        self.assertEqual(send(a,"driver","SRP1","put 1 2 3 4"),[b"ok"])
        self.assertEqual(send(b,"reader","SRW2","-1 0")[0], b"second")
        self.assertEqual(send(b,"reader","SRP1","get driver"),[b"empty"])
        self.assertEqual(send(b,"reader","SRP1","peers"),[b"peers"])
        replacement = self.request("/world-session",{"world":"first"},player="reader")
        self.assertIsNone(send(b,"reader","SRW2","-1 0"))
        self.assertEqual(send(replacement,"reader","SRW2","-1 0")[0],b"first")
        self.assertEqual(send(replacement,"reader","SRP1","peers"),[b"peers",b"driver"])
        self.assertEqual(send(replacement,"reader","SRP1","get driver")[1:],[b"1",b"2",b"3",b"4"])
        self.assertEqual(self.request("/peers",session=replacement,player="reader")["players"],["driver"])
        legacy = self.runtime.enroll("legacy")
        self.keys["legacy"] = bytes.fromhex(legacy["key"])
        legacy_session = {"udp_key":legacy["key"]}
        self.assertEqual(send(legacy_session,"legacy","SRW2","-1 0")[0],b"first")
        self.assertEqual(send(legacy_session,"legacy","SRP1","put 4 3 2 1"),[b"ok"])
        self.assertEqual(send(legacy_session,"legacy","SRP1","get driver"),[b"empty"])
        self.assertEqual(send(replacement,"reader","SRP1","get legacy"),[b"empty"])
        self.assertNotIn("legacy",self.request("/peers",session=replacement,player="reader")["players"])
        self.runtime.select("second")
        self.assertEqual(send(a,"driver","SRW2","-1 0")[0],b"first")

    def test_full_vehicle_transform_ownership_scope_and_legacy_readers(self):
        a = self.request("/world-session",{"world":"first"})
        b = self.request("/world-session",{"world":"first"},player="reader")
        now = time.time()
        def send(session, who, proto, args, *, level=None, age=0, nonce=None):
            stamp = int(now if proto == "SRW2" else (now+age)*1000)
            nonce = nonce or secrets.token_hex(16)
            body = f"{proto} {who} {stamp} {nonce} {level or self.level} {args}".encode()
            key = bytes.fromhex(session["udp_key"])
            answer = self.runtime.packet(signed(key,body),now)
            if answer is None:
                return
            unsigned = answer.rsplit(b" ",1)[0]
            self.assertEqual(signed(key,unsigned),answer)
            self.assertEqual(unsigned.split()[:2],[proto.encode(),nonce.encode()])
            return unsigned.split()[2:]
        for session, who in ((a,"driver"),(b,"reader")):
            send(session,who,"SRW2","-1 0")
        self.assertEqual(send(a,"driver","SRM1","0.2.1 unknown 26218478"),[b"ok"])
        self.assertEqual(send(a,"driver","SRM1","0.2.2 unknown 26218478"),[b"ok",b"full_pose"])
        vehicle = self.request("/vehicles/register",self.native,session=a)["vehicle"]
        other = self.request("/vehicles/register",self.native,session=b,player="reader")["vehicle"]
        basis = "1000000 0 0 0 866025 500000 0 -500000 866025"
        def put(uid, rotation=basis):
            return f"put 12000 50000 -10000 1350 {uid} {rotation}"
        self.assertIsNone(send(a,"driver","SRP2",put(other)))
        self.assertIsNone(send(a,"driver","SRP2",put(vehicle,basis.replace("-500000","500000"))))
        self.assertIsNone(send(a,"driver","SRP2",put(vehicle),age=-4))
        self.assertIsNone(send(a,"driver","SRP2",put(vehicle),level="level_other"))
        nonce = secrets.token_hex(16)
        self.assertEqual(send(a,"driver","SRP2",put(vehicle),nonce=nonce),[b"ok"])
        self.assertIsNone(send(a,"driver","SRP2",put(vehicle),nonce=nonce))
        full = send(b,"reader","SRP2","get driver")
        self.assertEqual(full[1:],put(vehicle).encode().split()[1:])
        self.assertEqual(send(b,"reader","SRP1","get driver"),full[:5])
        now += 3
        self.assertEqual(send(b,"reader","SRP2","get driver"),[b"empty"])
        self.assertEqual(send(a,"driver","SRP2",put(vehicle)),[b"ok"])
        now += .1
        self.assertEqual(send(a,"driver","SRP1","put 0 0 0 0"),[b"ok"])
        self.assertEqual(len(send(b,"reader","SRP2","get driver")),5)
        now += .1
        self.assertEqual(send(a,"driver","SRP2",put(vehicle)),[b"ok"])
        self.request("/vehicles/unbind",{},session=a)
        self.assertEqual(send(b,"reader","SRP2","get driver"),[b"empty"])
        self.assertIsNone(send(a,"driver","SRP2",put(vehicle)))
        self.request("/world-session",{"world":"second"},player="reader")
        self.assertIsNone(send(b,"reader","SRP2","get driver"))

    def test_version_negotiation_and_snapshot_generation(self):
        self.assertEqual(self.request("/worlds")["protocol_versions"], [2, 1])
        legacy = self.request("/world-session", {"world":"first"})
        self.assertNotIn("protocol_version", legacy)
        self.request("/world-snapshot", session=legacy, status=409)
        offer = {"world":"first", "protocol_versions":[33, 1, 2]}
        first = self.request("/world-session", offer)
        self.assertEqual(first["protocol_version"], 2)
        self.request("/world-session", dict(offer, protocol_versions=[44]), status=409)
        for invalid in ([], [True], "2", [-1], [2]*17):
            self.request("/world-session", dict(offer, protocol_versions=invalid), status=400)
        snapshot = self.request("/world-snapshot", session=first)
        self.assertEqual((snapshot["entities"], snapshot["players"]), ([], []))
        self.assertEqual((snapshot["world"], snapshot["revision"], snapshot["boot_id"]),
                         ("first", first["revision"], first["boot_id"]))
        self.assertGreater(self.request("/world-snapshot",session=first)["sequence"], snapshot["sequence"])
        self.request("/world-snapshot", session=first, world="second", status=409)
        self.request("/world-snapshot", session=legacy, status=401)
        self.stop()
        self.start()
        self.request("/world-snapshot", session=first, status=401)
        again = self.request("/world-session", offer)
        self.assertEqual(again["player_id"], first["player_id"])
        self.assertNotEqual(again["boot_id"], first["boot_id"])
        self.runtime.revoke("driver")
        self.keys["driver"] = bytes.fromhex(self.runtime.enroll("driver")["key"])
        renewed = self.request("/world-session", offer)
        self.assertNotEqual(renewed["player_id"], first["player_id"])

    def test_entity_snapshot_follows_verified_transform_lifetime(self):
        offer = {"world":"first", "protocol_versions":[2]}
        sender = self.request("/world-session", offer)
        reader = self.request("/world-session", offer, player="reader")
        key = bytes.fromhex(sender["udp_key"])
        vehicle = self.request("/vehicles/register", self.native, session=sender)["vehicle"]
        basis = [1000000,0,0,0,0,1000000,0,-1000000,0]
        now = time.time()
        stamp = int(now*1000)

        def packet(kind, arguments, *, level=None, delta=0):
            ts = int(now) if kind=="SRW2" else stamp+delta
            raw = f"{kind} driver {ts} {secrets.token_hex(16)} {level or self.level} {arguments}".encode()
            return self.runtime.packet(signed(key,raw),now)

        def snap(session=reader):
            return self.request("/world-snapshot",session=session,player="reader")

        full = "put 1001 -2002 3003 9000 " + vehicle + " " + " ".join(map(str,basis))
        self.assertTrue(packet("SRW2","-1 0"))
        self.assertTrue(packet("SRP2",full))
        observed = snap()
        expected = dict(player="driver", player_id=sender["player_id"], level=self.level, vehicle_id=vehicle)
        self.assertEqual(observed["players"], [expected])
        self.assertEqual(observed["entities"], [dict(expected, sample_time_ms=stamp, position_mm=[1001,-2002,3003],
                                                     heading_centideg=9000,basis_millionths=basis)])
        self.assertFalse(any(s in json.dumps(observed) for s in (sender["session"],sender["udp_key"],self.native["identity"])))
        with patch("world_api.time.time", return_value=now+3):
            aged = snap()
        self.assertEqual(aged["players"], [expected])
        self.assertEqual(aged["entities"], [])
        other = self.request("/world-session",dict(offer,world="second"),player="reader")
        self.assertEqual(snap(other)["players"],[])
        reader = self.request("/world-session",offer,player="reader")
        self.assertIsNone(packet("SRP2",full,delta=-1))
        self.assertEqual(snap(reader)["entities"],observed["entities"])
        self.assertTrue(packet("SRP1","put 4 5 6 7",delta=1))
        self.assertEqual(snap(reader)["entities"],[])
        self.assertTrue(packet("SRP2",full,delta=2))
        self.request("/vehicles/unbind",{},session=sender)
        self.assertEqual(snap(reader)["entities"],[])
        self.assertIsNone(snap(reader)["players"][0]["vehicle_id"])
        self.request("/vehicles/register",self.native,session=sender)
        self.assertTrue(packet("SRP2",full,delta=3))
        self.assertTrue(packet("SRW2","-1 0",level="level_other"))
        self.assertEqual(snap(reader)["entities"],[])
        self.assertTrue(packet("SRW2","-1 0"))
        self.assertIsNone(packet("SRP2",full,delta=4))
        self.request("/vehicles/register",self.native,session=sender)
        self.assertTrue(packet("SRP2",full,delta=5))
        self.runtime.expire(now+16)
        self.assertEqual(snap(reader)["players"],[])
        self.assertTrue(packet("SRW2","-1 0"))
        self.assertIsNone(packet("SRP2",full,delta=6))
