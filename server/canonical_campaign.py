"""Revisioned Black River discovery and per-enrollment campaign imports."""
import hashlib
import json
import re

from checkpoint import BLACK_RIVER, TOWERS
from world_store import encode


class CampaignConflict(ValueError):
    pass


def schema(db):
    db.execute("""CREATE TABLE IF NOT EXISTS campaign_seed_approval (
        world TEXT PRIMARY KEY, owner TEXT NOT NULL, source TEXT NOT NULL)""")
    db.execute("""CREATE TABLE IF NOT EXISTS canonical_campaigns (
        world TEXT PRIMARY KEY, seed_revision INTEGER NOT NULL)""")
    db.execute("""CREATE TABLE IF NOT EXISTS campaign_profiles (
        world TEXT NOT NULL, owner TEXT NOT NULL, revision INTEGER NOT NULL,
        source TEXT NOT NULL, profile TEXT NOT NULL, template_sha256 TEXT,
        PRIMARY KEY(world,owner)) WITHOUT ROWID""")
    if "template_sha256" not in {row[1] for row in db.execute("PRAGMA table_info(campaign_profiles)")}:
        db.execute("ALTER TABLE campaign_profiles ADD COLUMN template_sha256 TEXT")
    db.execute("""CREATE TABLE IF NOT EXISTS campaign_transactions (
        world TEXT NOT NULL, owner TEXT NOT NULL, tx TEXT NOT NULL,
        request TEXT NOT NULL, response TEXT NOT NULL, PRIMARY KEY(world,owner,tx)) WITHOUT ROWID""")
    db.execute("""CREATE TABLE IF NOT EXISTS campaign_conflicts (
        world TEXT NOT NULL, owner TEXT NOT NULL, tx TEXT NOT NULL, digest TEXT NOT NULL,
        reason TEXT NOT NULL, request TEXT NOT NULL, world_revision INTEGER NOT NULL,
        profile_revision INTEGER NOT NULL, PRIMARY KEY(world,owner,tx,digest)) WITHOUT ROWID""")
    db.execute("""CREATE TABLE IF NOT EXISTS campaign_reward_policy (
        world TEXT PRIMARY KEY, policy TEXT NOT NULL CHECK(policy IN ('none','record_only')))""")
    db.execute("""CREATE TABLE IF NOT EXISTS campaign_reward_events (
        world TEXT NOT NULL, tower TEXT NOT NULL, owner TEXT NOT NULL,
        PRIMARY KEY(world,tower)) WITHOUT ROWID""")


def hex_id(value, size):
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]+", value) and len(value) == size


def approve_seed(runtime, world, player, source_sha256):
    if not hex_id(source_sha256, 64):
        raise ValueError("Invalid source digest")
    with runtime.lock, runtime.db as db:
        db.execute("BEGIN IMMEDIATE")
        owner = runtime.enrollment(player)
        if not owner:
            raise ValueError("Unknown enrollment")
        current = state(db, world, owner)
        if current["initialized"]:
            raise FileExistsError("World already seeded")
        db.execute("INSERT OR REPLACE INTO campaign_seed_approval VALUES(?,?,?)", (world,owner,source_sha256))
    return dict(world=world, approved=True)


def configure_rewards(runtime, world, policy, expected_revision):
    if policy not in ("none", "record_only") or type(expected_revision) != int or not 0 <= expected_revision < 2**63:
        raise ValueError("Unsupported reward policy or revision")
    with runtime.lock, runtime.db as db:
        db.execute("BEGIN IMMEDIATE")
        current = state(db,world,"")
        if not current["initialized"] or expected_revision != current["revision"]:
            raise FileExistsError("Campaign revision changed or campaign uninitialized")
        revision = current["revision"]
        if policy != current["reward_policy"]:
            db.execute("INSERT OR REPLACE INTO campaign_reward_policy VALUES(?,?)",(world,policy))
            db.execute("UPDATE worlds SET revision=revision+1 WHERE id=?",(world,))
            revision += 1
    return dict(world=world,revision=revision,reward_policy=policy)


def state(db, world, owner):
    row = db.execute("""SELECT w.revision,w.state,c.seed_revision,p.revision,p.profile,policy.policy,p.template_sha256
        FROM worlds w LEFT JOIN canonical_campaigns c ON w.id=c.world
        LEFT JOIN campaign_reward_policy policy ON w.id=policy.world
        LEFT JOIN campaign_profiles p ON w.id=p.world AND p.owner=? WHERE w.id=?""", (owner,world)).fetchone()
    if row is None:
        raise KeyError("Unknown world")
    revision, raw, seeded, profile_revision, profile, reward_policy, template = row
    world_state = json.loads(raw)
    if world_state["active_map"] != BLACK_RIVER:
        raise CampaignConflict("unsupported_campaign_map")
    flags = world_state["maps"][BLACK_RIVER]["discovery"]
    return dict(world=world, level=BLACK_RIVER, initialized=seeded is not None, revision=revision,
                profile_revision=profile_revision or 0, profile=json.loads(profile) if profile else None,
                template_sha256=template,
                towers=sorted(t for t in TOWERS if flags.get(t) is True), reward_policy=reward_policy or "none",
                reward_events=[r[0] for r in db.execute("""SELECT tower FROM campaign_reward_events
                    WHERE world=? AND owner=? ORDER BY tower""",(world,owner))])


def validate_commit(body):
    common = {"world","operation","transaction_id","expected_revision","expected_profile_revision"}
    extra = {"seed":{"profile","source_sha256","towers"}, "import":{"profile","source_sha256"},
             "profile":{"profile","source_sha256"}, "discover":{"towers"},
             "attest_template":{"source_sha256","template_sha256"}}
    op = body.get("operation")
    if isinstance(op,str) and op in ("seed","import","profile") and "template_sha256" in body:
        extra[op].add("template_sha256")
    if not isinstance(op,str) or op not in extra or set(body) != common | extra[op]:
        raise ValueError("Unsupported campaign operation or fields")
    if not hex_id(body["transaction_id"],32) or any(type(body[k]) != int or not 0 <= body[k] < 2**63
            for k in ("expected_revision","expected_profile_revision")):
        raise ValueError("Invalid transaction id or revision")
    if any(not hex_id(body[k],64) for k in ("template_sha256","source_sha256") if k in body):
        raise ValueError("Invalid campaign fingerprint")
    if "towers" in body:
        towers = body["towers"]
        if (not isinstance(towers,list) or len(towers)>len(TOWERS) or
                any(not isinstance(t,str) or t not in TOWERS for t in towers) or len(set(towers)) != len(towers)):
            raise ValueError("Unknown or duplicate Black River tower")
    if "profile" in body:
        p = body["profile"]
        if (not isinstance(p,dict) or set(p) != {"rank","money","ownedTrucks"}
                or type(p["rank"]) != int or not 0 <= p["rank"] < 2**31 or type(p["money"]) != int
                or not -2**31 <= p["money"] < 2**31):
            raise ValueError("Invalid supported profile")
        owned = p["ownedTrucks"]
        if (not isinstance(owned,dict) or len(owned) > 512 or
                any(not re.fullmatch(r"[a-zA-Z0-9_.-]{1,96}", k) or type(n) != int or not 0 <= n < 2**31
                    for k,n in owned.items())):
            raise ValueError("Invalid owned truck counts")


def apply(db, owner, body, current):
    op, world = body["operation"], current["world"]
    expected = body["expected_revision"]
    if op == "seed":
        if current["initialized"]:
            raise CampaignConflict("campaign_already_seeded")
        approved = db.execute("SELECT owner,source FROM campaign_seed_approval WHERE world=?", (world,)).fetchone()
        if approved != (owner,body["source_sha256"]):
            raise PermissionError("Campaign seed requires operator approval")
        if expected != current["revision"]:
            raise CampaignConflict("world_revision_conflict")
    else:
        if not current["initialized"]:
            raise CampaignConflict("campaign_requires_seed")
        # Only disjoint personal updates or verified, monotonic tower discoveries
        # may be reconciled against a stale shared revision within this campaign.
        first, = db.execute("SELECT seed_revision FROM canonical_campaigns WHERE world=?", (world,)).fetchone()
        if not first <= expected <= current["revision"]:
            raise CampaignConflict("world_revision_conflict")
    if op in ("seed","import","profile","attest_template"):
        if body["expected_profile_revision"] != current["profile_revision"]:
            raise CampaignConflict("profile_revision_conflict")
        if op == "import" and current["profile"] is not None:
            raise CampaignConflict("profile_already_imported")
        if op in ("profile","attest_template") and current["profile"] is None:
            raise CampaignConflict("profile_requires_import")
        if op == "profile" and current["template_sha256"] and "template_sha256" not in body:
            raise CampaignConflict("inventory_template_required")
    elif current["profile"] is None:
        raise CampaignConflict("profile_requires_import")
    if op in ("seed","discover"):
        added = set(body["towers"]).difference(current["towers"])
        if added or op == "seed":
            raw, = db.execute("SELECT state FROM worlds WHERE id=?", (world,)).fetchone()
            data = json.loads(raw)
            data["maps"][BLACK_RIVER]["discovery"].update(dict.fromkeys(added,True))
            db.execute("UPDATE worlds SET state=?,revision=revision+1 WHERE id=?", (encode(data),world))
            if op == "discover" and current["reward_policy"] == "record_only":
                db.executemany("INSERT INTO campaign_reward_events VALUES(?,?,?)",
                               [(world,tower,owner) for tower in sorted(added)])
    if op == "seed":
        db.execute("INSERT INTO canonical_campaigns VALUES(?,?)", (world,current["revision"]+1))
        db.execute("DELETE FROM campaign_seed_approval WHERE world=?", (world,))
    if "profile" in body:
        db.execute("""INSERT INTO campaign_profiles(world,owner,revision,source,profile,template_sha256)
            VALUES(?,?,1,?,?,?)
            ON CONFLICT(world,owner) DO UPDATE SET revision=revision+1,source=excluded.source,
            profile=excluded.profile,template_sha256=excluded.template_sha256""",
            (world,owner,body["source_sha256"],encode(body["profile"]),body.get("template_sha256")))
    if op == "attest_template":
        if expected != current["revision"]:
            raise CampaignConflict("world_revision_conflict")
        updated = db.execute("""UPDATE campaign_profiles SET template_sha256=?,revision=revision+1
            WHERE world=? AND owner=? AND source=? AND template_sha256 IS NULL""",
            (body["template_sha256"],world,owner,body["source_sha256"]))
        if not updated.rowcount:
            raise CampaignConflict("recorded_template_or_source_mismatch")


def commit(db, owner, body):
    validate_commit(body)
    world, tx = body["world"], body["transaction_id"]
    request = encode(body)
    digest = hashlib.sha256(request.encode()).hexdigest()
    key = (world,owner,tx)
    with db:
        db.execute("BEGIN IMMEDIATE")
        previous = db.execute("""SELECT request,response FROM campaign_transactions
            WHERE world=? AND owner=? AND tx=?""", key).fetchone()
        if previous and previous[0] == request:
            return json.loads(previous[1])
        prior_conflict = db.execute("""SELECT digest,reason FROM campaign_conflicts
            WHERE world=? AND owner=? AND tx=? ORDER BY (digest=?) DESC LIMIT 1""", (*key,digest)).fetchone()
        if prior_conflict and prior_conflict[0] == digest:
            raise CampaignConflict(prior_conflict[1])
        current = state(db,world,owner)
        try:
            if previous or prior_conflict:
                raise CampaignConflict("transaction_id_reused")
            apply(db,owner,body,current)
        except CampaignConflict as exc:
            reason = str(exc)
            db.execute("INSERT INTO campaign_conflicts VALUES(?,?,?,?,?,?,?,?)",
                       (*key,digest,reason,request,current["revision"],current["profile_revision"]))
        else:
            result = dict(state(db,world,owner),transaction_id=tx)
            db.execute("INSERT INTO campaign_transactions VALUES(?,?,?,?,?)", (*key,request,encode(result)))
            return result
    # The valid conflicting input remains available to the operator after the 409.
    raise CampaignConflict(reason)
