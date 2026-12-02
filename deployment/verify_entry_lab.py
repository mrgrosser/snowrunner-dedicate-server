"""Test the candidate title-screen world switch without a game or a container restart."""
import hashlib
import hmac
from pathlib import Path
import secrets
import socket
import ssl
import subprocess
import tempfile

from protocol_smoke import exchange, request, require


def verify(tls, token):
    admin = {"Authorization": "Bearer " + token, "Content-Type": "application/json"}
    player = "entrycheck_" + secrets.token_hex(5)

    def manage(path, body):
        return request(tls, "127.0.0.1", 8280, "/api/players/" + path, admin, body)

    config = manage("enroll", {"player": player})
    try:
        key = bytes.fromhex(config["key"])
        auth = {"X-Player":player, "Content-Type":"application/json",
                "Authorization":"Bearer " + hmac.digest(key, b"checkpoint-v1", hashlib.sha256).hex()}
        host, port = config["host"], int(config["https_port"])

        def api(path, body=None, grant=None, expected=200):
            headers = auth if grant is None else dict(auth, **{"X-World":grant["world"], "X-Session":grant["session"]})
            return request(tls, host, port, path, headers, body, expected)

        catalog, offset = request(tls,host,port,"/worlds",auth,sample_clock=True)
        require("title_world_switch_v1" in catalog["capabilities"], "Missing world switch capability")
        old = api("/world-session", dict(world=config["world"], if_idle=True,
                                         request_id=secrets.token_hex(16), protocol_versions=[2]))
        target = next((w for w in catalog["worlds"] if w["level"] != old["level"]), None)
        require(target is not None, "Configure a second candidate world on a different map")
        choice = dict(world=target["world"], request_id=secrets.token_hex(16))
        route = "/world-session/switch"
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as udp:
            udp.connect((host, int(config["port"])))
            udp.settimeout(1.5)
            def beat(grant, level):
                return exchange(udp, bytes.fromhex(grant["udp_key"]), "SRW1", player, level, "-1 0", offset)
            beat(old, old["level"])
            api(route, choice, old, 409)
            beat(old, "level_main_menu_us19")
            new = api(route, choice, old)
            require(new == api(route, choice, old), "Duplicate selection changed the receipt")
            require(new["world"] == target["world"] and new["level"] == target["level"]
                    and new["player_id"] == old["player_id"] and old["session"] != new["session"],
                    "Wrong player, assignment or session")
            api("/world-snapshot", grant=old, expected=401)
            require(beat(new, new["level"])[0].decode() == new["world"], "New world heartbeat failed")
            api("/world-session/leave", {}, new)
        print("Synthetic title-screen switch passed:", old["level"], "to", new["level"])
    finally:
        manage("revoke", {"player":player})


if __name__ == "__main__":
    docker = ["docker"]
    if subprocess.run([*docker,"info"],capture_output=True).returncode:
        docker = ["sudo","-n","docker"]
    inside = [*docker,"exec","snowrunner-entry-lab-server-1","cat"]
    with tempfile.TemporaryDirectory() as directory:
        ca = Path(directory) / "host.pem"
        ca.write_bytes(subprocess.check_output([*inside,"/srv/config/host.pem"]))
        token = subprocess.check_output([*inside,"/srv/config/admin.token"],text=True).strip()
        verify(ssl.create_default_context(cafile=str(ca)),token)
