"""Durable, owner-scoped publication of supported parked vehicle records."""
from contextlib import closing
import hashlib
import hmac
import json
import sqlite3
import time

from manager import request
from world_connection import same_pose, saved_target


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def sha(value):
    return hashlib.sha256(value.encode("ascii")).hexdigest()


def in_storage(campaign, slot, guid):
    save = json.loads(campaign.rstrip(b"\0"))[f"CompleteSave{slot-1}"]["SslValue"]
    trucks = list(save.get("persistentProfileData", {}).get("trucksInWarehouse", []))
    for garage in save.get("garagesData", {}).values():
        trucks.extend(bay.get("truckDesc") for bay in garage.get("slotsDatas", {}).values())
    matches = 0
    for truck in trucks:
        if isinstance(truck, dict) and truck.get("type") == "chevrolet_ck1500":
            ids = {truck.get(k) for k in ("id", "globalId") if truck.get(k)}
            if ids == {guid}:
                matches += 1
    return matches == 1


class Publication:
    """One server vehicle in one enrolled, certificate-pinned disposable campaign."""

    def __init__(self, home, cfg, permit, vehicle, identity):
        self.home = home
        self.cfg = dict(cfg, vehicle=vehicle)
        self.identity = identity
        self.level = permit["level"]
        subject = b"snowrunner-public-player-id-v1\0" + cfg["player"].encode("ascii")
        self.owner = hmac.digest(bytes.fromhex(cfg["key"]), subject, "sha256")[:16].hex()
        self.scope = sha(canonical([cfg["world"], self.level, self.owner, vehicle, identity,
                                    permit["sourceRegistrationSha256"], permit["serverCertificateSha256"]]))
        self.path = home / "descriptor-publications.sqlite"
        self.next_retry = 0
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("""CREATE TABLE IF NOT EXISTS outbox (
                scope TEXT NOT NULL, revision INTEGER NOT NULL, retirement INTEGER NOT NULL,
                body TEXT NOT NULL, acknowledged INTEGER NOT NULL DEFAULT 0, last_error TEXT,
                PRIMARY KEY(scope,revision,retirement)) WITHOUT ROWID""")
            db.execute("""CREATE TABLE IF NOT EXISTS checkpoint_drafts (
                scope TEXT PRIMARY KEY, revision INTEGER NOT NULL, body TEXT NOT NULL) WITHOUT ROWID""")

    def _queue(self, body, retirement=False):
        revision = body["checkpoint_revision"]
        encoded = canonical(body)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            newest, = db.execute("SELECT MAX(revision) FROM outbox WHERE scope=?", (self.scope,)).fetchone()
            if newest is not None and revision < newest:
                return
            db.execute("DELETE FROM outbox WHERE scope=? AND revision<?", (self.scope, revision))
            db.execute("""INSERT OR IGNORE INTO outbox(scope,revision,retirement,body)
                          VALUES(?,?,?,?)""", (self.scope,revision,int(retirement),encoded))

    def _from_save(self, raw, target, revision):
        from black_river_projection import descriptor_digest, publication_descriptor
        if not same_pose(saved_target(raw, self.identity, self.level), target):
            return None
        descriptor = publication_descriptor(raw, self.identity, target)
        # The native reader matched the same anchor within the supported save tolerance.
        # Preserve the exact representation already accepted in the server checkpoint.
        descriptor.update(position=target["position"], orientation=target["orientation"])
        return dict(checkpoint_revision=revision, descriptor=descriptor,
                    descriptor_sha256=descriptor_digest(descriptor))

    def stage_checkpoint(self, raw, target, next_revision):
        """Remember the typed save before a checkpoint request whose reply could be lost."""
        try:
            body = self._from_save(raw,target,next_revision)
        except ValueError:
            return
        if body:
            with closing(sqlite3.connect(self.path)) as db, db:
                db.execute("""INSERT INTO checkpoint_drafts VALUES(?,?,?) ON CONFLICT(scope) DO UPDATE
                    SET revision=excluded.revision,body=excluded.body
                    WHERE checkpoint_drafts.revision<=excluded.revision""",
                    (self.scope,next_revision,canonical(body)))

    def recover(self, revision, target):
        with closing(sqlite3.connect(self.path)) as db, db:
            row = db.execute("SELECT revision,body FROM checkpoint_drafts WHERE scope=?", (self.scope,)).fetchone()
            if not row or revision < row[0]:
                return
            body = json.loads(row[1])
            descriptor = body["descriptor"]
            if revision == row[0] and target == dict(identity=self.identity,map=self.level,
                    **{k:descriptor[k] for k in ("anchor","position","orientation")}):
                self._queue(body)
            db.execute("DELETE FROM checkpoint_drafts WHERE scope=? AND revision=? AND body=?",
                       (self.scope,*row))

    def capture(self, raw, checkpoint):
        try:
            body = self._from_save(raw,checkpoint["checkpoint"],checkpoint["revision"])
        except ValueError:
            self.retire(checkpoint["revision"])
            return
        if body:
            self._queue(body)

    def retire(self, revision, campaign=None, slot=None):
        with closing(sqlite3.connect(self.path)) as db:
            record = db.execute("""SELECT body FROM outbox WHERE scope=? AND retirement=0 AND revision<=?
                                   ORDER BY revision DESC LIMIT 1""", (self.scope,revision)).fetchone()
        if record:
            published = json.loads(record[0])
            guid = published["descriptor"]["guid"]
            stored = campaign is not None and in_storage(campaign, slot, guid)
            self._queue(dict(checkpoint_revision=revision, descriptor_sha256=published["descriptor_sha256"],
                             guid=guid, reason="storage" if stored else "unavailable"), retirement=True)

    def flush(self, revision, *, force=False):
        if not force and time.monotonic() < self.next_retry:
            return
        self.next_retry = time.monotonic() + 8
        with closing(sqlite3.connect(self.path)) as db:
            items = db.execute("""SELECT retirement,body FROM outbox WHERE scope=? AND revision=?
                                  AND acknowledged=0 ORDER BY retirement""", (self.scope,revision)).fetchall()
        for retiring, raw in items:
            body = json.loads(raw)
            state = ("stored" if body.get("reason") == "storage" else "unknown") if retiring else "parked"
            expected = dict(world=self.cfg["world"],owner_id=self.owner,vehicle_id=self.cfg["vehicle"],
                            identity=self.identity, descriptor_version=1, checkpoint_revision=revision,
                            descriptor_sha256=body["descriptor_sha256"],state=state)
            endpoint = "vehicles/descriptor/retire" if retiring else "vehicles/descriptor"
            try:
                ack = request(self.home, self.cfg, endpoint, raw)
                if any(ack.get(k) != v for k,v in expected.items()):
                    raise ValueError("Descriptor acknowledgment differs from the pending record")
            except (OSError, ValueError) as exc:
                error = str(getattr(exc, "status", type(exc).__name__))
            else:
                error = None
            with closing(sqlite3.connect(self.path)) as db, db:
                db.execute("""UPDATE outbox SET acknowledged=?, last_error=?
                    WHERE scope=? AND revision=? AND retirement=? AND body=? AND acknowledged=0""",
                    (int(error is None),error,self.scope,revision,retiring,raw))
            if error:
                break
