"""Project-issued world invitations. All redemption requires a current enrollment."""
import base64
import hashlib
import re
import secrets
import time


class SessionCodes:
    def __init__(self, runtime):
        self.runtime = runtime
        with runtime.db:
            runtime.db.execute("""CREATE TABLE IF NOT EXISTS project_session_codes (
                code_id TEXT PRIMARY KEY, digest BLOB NOT NULL UNIQUE,
                world TEXT NOT NULL, enrollment TEXT, expires_at INTEGER NOT NULL)""")

    def issue(self, world, access, player, ttl_seconds):
        if type(ttl_seconds) is not int or not 1 <= ttl_seconds <= 604800:
            raise ValueError("Invalid lifetime")
        r = self.runtime
        with r.lock, r.db:
            if not r.db.execute("SELECT 1 FROM worlds WHERE id=?", (world,)).fetchone():
                raise ValueError("Unknown world")
            if access == "private" and isinstance(player, str) and r.enrollment(player):
                enrollment = r.enrollment(player)
            elif access == "public" and player is None:
                enrollment = None
            else:
                raise ValueError("Invalid access or enrollment")
            raw = base64.b32encode(secrets.token_bytes(10)).decode("ascii")
            code = "SR-" + "-".join(raw[i:i+4] for i in range(0, 16, 4))
            code_id = secrets.token_hex(16)
            now = int(time.time())
            expires = now + ttl_seconds
            r.db.execute("DELETE FROM project_session_codes WHERE expires_at<=?", (now,))
            r.db.execute("INSERT INTO project_session_codes VALUES(?,?,?,?,?)",
                         (code_id, hashlib.sha256(code.encode()).digest(), world, enrollment, expires))
            return dict(code=code, code_id=code_id, world=world, access=access, expires_at=expires)

    def revoke(self, code_id):
        if not isinstance(code_id, str) or not re.fullmatch("[0-9a-f]{32}", code_id):
            raise ValueError("Invalid code identifier")
        r = self.runtime
        with r.lock, r.db:
            r.db.execute("DELETE FROM project_session_codes WHERE code_id=?", (code_id,))
        return {"code_id": code_id}

    def redeem(self, code, player):
        # Called under the same runtime lock as grant/switch to serialize revocation.
        if not isinstance(code, str) or not re.fullmatch(r"SR(?:-[A-Z2-7]{4}){4}", code, re.I | re.ASCII):
            raise LookupError("Unavailable project code")
        digest = hashlib.sha256(code.upper().encode("ascii")).digest()
        r = self.runtime
        row = r.db.execute("""SELECT world FROM project_session_codes
            WHERE digest=? AND expires_at>? AND (enrollment IS NULL OR enrollment=?)""",
            (digest, int(time.time()), r.enrollment(player))).fetchone()
        if row is None:
            raise LookupError("Unavailable project code")
        return row[0], digest.hex()
